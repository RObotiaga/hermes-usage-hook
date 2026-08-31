"""Hermes plugin hooks for usage footers and opt-in Codex auto reset.

Detects the provider from the reply's ``model`` (Codex or MiniMax) and appends
that provider's usage — a ``5h`` line plus a ``weekly`` line when available; an
unrecognized model leaves the reply unchanged. User-facing labels are localized
without changing provider names or normalized usage data.

Registers exactly two synchronous hooks plus one in-session slash command:

* ``transform_llm_output`` replaces the final response text just before Hermes
  delivers it, so usage and auto-reset audit lines ride the normal platform
  delivery path with no per-platform API code, bot tokens, or chat_id handling.
* ``pre_llm_call`` invokes the same Codex auto-reset coordinator before a model
  request, then returns ``None`` so it never injects prompt context.
* ``/usagehook`` (registered via the host ``register_command`` API when present)
  lets users query the local Codex auto-reset history from any chat platform.

Both hook handlers are synchronous on purpose: Hermes consumes hook return
values directly and does not await coroutine results.

Auto reset is optional and disabled by default. The preflight hook performs no
network work while disabled; when enabled, the footer passes its already-fetched
usage to the coordinator, renders refreshed usage after a reset, and appends one
matching one-shot notice below the normal usage summary.

Caveat: in streaming deployments the response body is already sent before this
hook runs, so the rewrite may not take effect, and the footer may not appear.
"""

from __future__ import annotations

import logging
import sys
import unicodedata

from .. import autoreset_audit, i18n
from ..autoreset import AutoResetStateStore, maybe_autoreset
from ..usage import format_summary, get_usage_for_model
from ..usage_cache import UsageCache

# Coordinator statuses that do no filesystem work and never persist a notice, so
# the footer can skip the locked notice-store reads entirely for these.
_NO_NOTICE_STATUSES = frozenset({"disabled", "not_codex", "invalid_config"})

# Preserve the historical English constants for callers/tests that import them.
_USAGEHOOK_USAGE = i18n.tr("usagehook_usage", "en")
_USAGEHOOK_UNAVAILABLE = i18n.tr("history_unavailable", "en")
_USAGEHOOK_EMPTY = i18n.tr("history_empty", "en")
_HISTORY_DEFAULT_COUNT = 5
_HISTORY_MAX_COUNT = 100

# Keep this small and explicit to mirror the host's intentional-silence filter.
# Importing the host helper would couple the standalone plugin to host internals.
_SILENCE_MARKERS = frozenset({"[SILENT]", "SILENT", "NO_REPLY", "NO REPLY"})
_SILENCE_MARKER_MAX_LENGTH = 64

logger = logging.getLogger(__name__)
_usage_cache = UsageCache()


def _canonical_silence_marker(text: str) -> str:
    return " ".join(text.strip().upper().split())


def _strip_edge_silence_punctuation(text: str) -> str:
    """Strip stray edge punctuation while preserving square brackets."""
    start = 0
    end = len(text)
    while (
        start < end
        and text[start] not in "[]"
        and unicodedata.category(text[start]).startswith("P")
    ):
        start += 1
    while (
        end > start
        and text[end - 1] not in "[]"
        and unicodedata.category(text[end - 1]).startswith("P")
    ):
        end -= 1
    return text[start:end].strip()


def _is_silence_marker(text: object) -> bool:
    """Return whether the whole reply is a host intentional-silence marker."""
    if not isinstance(text, str):
        return False
    stripped = text.strip()
    if not stripped or len(stripped) > _SILENCE_MARKER_MAX_LENGTH:
        return False
    exact = _canonical_silence_marker(stripped)
    without_edge_punctuation = _strip_edge_silence_punctuation(stripped)
    if exact in _SILENCE_MARKERS:
        return True
    return (
        without_edge_punctuation != stripped
        and _canonical_silence_marker(without_edge_punctuation) in _SILENCE_MARKERS
    )


def register(ctx):
    """Hermes plugin entry point."""
    ctx.register_hook("transform_llm_output", append_usage_footer)
    ctx.register_hook("pre_llm_call", codex_autoreset_preflight)
    register_command = getattr(ctx, "register_command", None)
    if register_command is None:
        logger.warning(
            "host context lacks register_command; skipping /usagehook command"
        )
        return
    register_command("usagehook", usagehook_command)


def _format_snapshot(value: object) -> str:
    """Render a usage snapshot value; a null snapshot shows as ``?``."""
    if value is None:
        return "?"
    if isinstance(value, float):
        return f"{value:g}"
    return str(value)


def _format_status(value: object) -> str:
    """Render backend_status defensively; read validation does not check it.

    ``_parse_event_line`` only validates ``event_id`` and ``observed_at`` (per the
    read-lenient spec), so a hand-edited or partially-written line could carry a
    missing or arbitrary ``backend_status``. Coerce anything outside the known
    write-side values to ``?`` for the same defensiveness as the snapshot fields.
    """
    if value in autoreset_audit.VALID_BACKEND_STATUSES:
        return str(value)
    return "?"


def _render_event_line(event: dict, language: str | None = None) -> str:
    resolved = language or i18n.resolve_language()
    moment = autoreset_audit.parse_rfc3339(event.get("observed_at"))
    # read_events only yields events whose observed_at parses, so moment is set;
    # the guard keeps the renderer total for the type checker and defense in depth.
    timestamp = moment.strftime("%Y-%m-%d %H:%M UTC") if moment is not None else "?"
    status = _format_status(event.get("backend_status"))
    weekly_before = _format_snapshot(event.get("weekly_before"))
    weekly_after = _format_snapshot(event.get("weekly_after"))
    credits_before = _format_snapshot(event.get("credits_before"))
    credits_after = _format_snapshot(event.get("credits_after"))
    return (
        f"{timestamp} | {status} | "
        f"{i18n.tr('history_weekly', resolved)} {weekly_before}% → {weekly_after}% | "
        f"{i18n.tr('history_credits', resolved)} {credits_before} → {credits_after}"
    )


def _parse_history_count(tokens: list[str]) -> int | None:
    """Return the requested event count, or None when the arguments are invalid.

    Accepts exactly ``history`` (default count) or ``history <N>`` where N is a
    decimal integer in ``1..100``; every other shape returns None.
    """
    if not tokens or tokens[0] != "history" or len(tokens) > 2:
        return None
    if len(tokens) == 1:
        return _HISTORY_DEFAULT_COUNT
    token = tokens[1]
    # isdecimal() alone accepts non-ASCII digits (full-width, Arabic-Indic, …);
    # the spec requires a plain ASCII decimal integer.
    if not (token.isascii() and token.isdecimal()):
        return None
    count = int(token)
    if not 1 <= count <= _HISTORY_MAX_COUNT:
        return None
    return count


def usagehook_command(args: str = "", **_kwargs) -> str:
    """Answer the localized in-session ``/usagehook history [N]`` query.

    Reads the append-only history file lock-free and renders the newest N events
    in append order. Any malformed argument yields the localized usage message
    and any internal failure degrades to a localized unavailable message.
    ``**_kwargs`` absorbs extra keyword arguments from host command dispatch.
    """
    language = i18n.resolve_language()
    try:
        count = _parse_history_count(args.split() if args else [])
        if count is None:
            return i18n.tr("usagehook_usage", language)
        # Read and write both resolve through the one profile-safe resolver, so
        # the default resolution here lands on the same home the coordinator
        # wrote to; no injected store home is needed to force agreement.
        events = autoreset_audit.read_events()
        if not events:
            return i18n.tr("history_empty", language)
        selected = events[-count:]
        header = i18n.tr("history_header", language, count=len(selected))
        return "\n".join(
            [header, *(_render_event_line(e, language) for e in selected)]
        )
    except Exception:  # noqa: BLE001 - never surface an exception to the host
        return i18n.tr("history_unavailable", language)


def codex_autoreset_preflight(**kwargs) -> None:
    """Run opt-in Codex auto reset before a request without prompt injection."""
    try:
        maybe_autoreset(
            model=kwargs.get("model"),
            session_id=kwargs.get("session_id") or "",
            turn_id=kwargs.get("turn_id") or "",
        )
    except Exception as exc:  # noqa: BLE001 - never break the provider request
        print(f"[hermes-usage-hook] auto reset skipped: {exc}", file=sys.stderr)
    return None


def _pop_notice(session_id: str) -> str | None:
    if not session_id:
        return None
    try:
        store = AutoResetStateStore()
        notice = store.pop_notice(session_id)
        return notice if notice is not None else store.pop_fallback_notice(session_id)
    except Exception as exc:  # noqa: BLE001 - footer must remain best-effort
        print(f"[hermes-usage-hook] auto reset notice skipped: {exc}", file=sys.stderr)
        return None


def _usage_cache_key(model: object) -> str:
    """Return a stable cache key for the reply model."""
    return model.casefold() if isinstance(model, str) else ""


def append_usage_footer(response_text: str, **kwargs) -> str | None:
    """Append localized usage, preserve silence markers, or return None.

    Detects the provider from the current reply's ``model`` and fetches that
    provider's usage, rendering its ``5h`` and ``weekly`` windows. Footer reads
    use a short in-memory cache; auto-reset verification remains live.
    Intentional silence markers are returned unchanged to stop subsequent
    transform hooks; an unrecognized model or fetch failure returns None.
    """
    if not response_text:
        return None
    if _is_silence_marker(response_text):
        # A non-empty string wins the host's transform hook chain. Returning the
        # marker unchanged prevents a later transformer from appending content
        # that would make the host's intentional-silence filter miss it.
        return response_text
    try:
        model = kwargs.get("model")
        session_id = kwargs.get("session_id") or ""
        language = i18n.resolve_language()
        cache_key = _usage_cache_key(model)
        usage = _usage_cache.get(cache_key, lambda: get_usage_for_model(model))
        if usage is None:
            return None
        notice = None
        try:
            reset_result = maybe_autoreset(
                model=model,
                usage=usage,
                session_id=session_id,
            )
            if reset_result.after_usage is not None:
                usage = reset_result.after_usage
                _usage_cache.put(cache_key, usage)
            # Skip the locked notice-store reads when auto reset never ran: these
            # states persist no notice, so polling would only add filesystem I/O
            # to every reply for deployments that never enabled the feature.
            if reset_result.status not in _NO_NOTICE_STATUSES:
                notice = _pop_notice(session_id)
            if (
                notice is None
                and reset_result.status in {"reset", "already_redeemed"}
                and not reset_result.notice_persisted
            ):
                notice = reset_result.message
        except Exception as exc:  # noqa: BLE001 - preserve normal footer behavior
            print(f"[hermes-usage-hook] auto reset skipped: {exc}", file=sys.stderr)
        footer = format_summary(usage, language=language)
        localized_notice = i18n.localize_autoreset_notice(notice, language)
        if localized_notice:
            footer = f"{footer}\n{localized_notice}"
    except Exception as exc:  # noqa: BLE001 - never break the reply
        print(f"[hermes-usage-hook] skipped: {exc}", file=sys.stderr)
        return None
    return f"{response_text}\n\n───\n{footer}"
