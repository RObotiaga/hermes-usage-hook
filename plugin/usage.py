"""Provider detection, dispatch, and summary formatting for usage footers.

Holds the ordered provider registry: each entry pairs a case-insensitive
matcher against the response ``model`` name with a fetcher that returns the
shared normalized usage structure

    {"provider": str, "plan_type": str | None,
     "windows": {"5h": {"used_percent", "remaining_percent", "reset_in_min"},
                 "weekly": {...}}}

``get_usage_for_model`` returns the first matching provider's usage, or ``None``
when no provider matches. ``format_summary`` renders that structure into a
provider-labeled footer: one line for the ``5h`` window and, when present, a
second line for the ``weekly`` window, with localized reset times produced by
the shared ``_format_duration`` formatter.
"""

from __future__ import annotations

from . import i18n
from .providers import codex_usage, minimax_usage

# Model-name prefixes that identify Codex even without the literal "codex".
_CODEX_PREFIXES = ("gpt-", "o1", "o3", "o4")


def matches_codex_model(model: str | None) -> bool:
    """Return whether ``model`` is handled by the Codex usage provider."""
    if not model:
        return False
    lowered = model.lower()
    return "codex" in lowered or lowered.startswith(_CODEX_PREFIXES)


def _matches_minimax(model: str) -> bool:
    return "minimax" in model or "abab" in model


# Ordered registry: (provider name, matcher, fetcher). Fetchers are looked up
# on the module at call time so tests can monkeypatch them. Adding a provider is
# one new module plus one line here.
_REGISTRY = (
    ("Codex", matches_codex_model, lambda: codex_usage.get_codex_usage()),
    ("MiniMax", _matches_minimax, lambda: minimax_usage.get_minimax_usage()),
)


def _lookup(model: str | None):
    """Return the registry entry matching ``model`` (case-insensitive), or None."""
    if not model:
        return None
    lowered = model.lower()
    for entry in _REGISTRY:
        _name, matches, _fetch = entry
        if matches(lowered):
            return entry
    return None


def _match_provider(model: str | None) -> str | None:
    """Return the provider name matching ``model`` (case-insensitive), or None."""
    entry = _lookup(model)
    return entry[0] if entry else None


def get_usage_for_model(model: str | None) -> dict | None:
    """Fetch normalized usage for ``model``'s provider, or None when unmatched."""
    entry = _lookup(model)
    return entry[2]() if entry else None


_MINUTES_PER_HOUR = 60
_MINUTES_PER_DAY = 60 * 24


def _format_duration(minutes: int, language: str | None = None) -> str:
    """Render a whole-minute count as a compact localized duration.

    Shared by every window so reset times format identically. English remains
    backward-compatible: ``<60`` -> ``<m>m``, ``60..<1440`` -> ``<h>h<m>m``,
    and ``>=1440`` -> ``<d>d<h>h`` with a zero residual-hour segment omitted.
    """
    resolved = language or i18n.resolve_language()
    return i18n.format_duration(minutes, resolved)


def _format_window(
    provider: str | None,
    label_key: str,
    window: dict,
    *,
    language: str,
) -> str:
    """Render one localized provider/window usage line."""
    reset_in_min = window.get("reset_in_min")
    reset_clause = ""
    if reset_in_min is not None:
        duration = _format_duration(reset_in_min, language)
        reset_clause = f" ({i18n.tr('resets_in', language, duration=duration)})"
    label = i18n.tr(label_key, language)
    return (
        f"{provider} {label} | {i18n.tr('used', language)} "
        f"{window.get('used_percent')}%, {i18n.tr('left', language)} "
        f"{window.get('remaining_percent')}%{reset_clause}"
    )


def format_summary(usage: dict, language: str | None = None) -> str:
    """Build a localized provider-labeled, multi-line summary.

    Consumes only the normalized structure. The ``5h`` window renders first; a
    ``weekly`` window, when present, renders as a second line joined by a
    newline. If the provider omits ``5h`` but still returns ``weekly``, the
    weekly window is rendered as the available fallback. Reset times use the
    shared :func:`_format_duration` formatter. The plan and reset-credit labels
    are localized while provider and plan names remain unchanged.
    """
    resolved = language or i18n.resolve_language()
    provider = usage.get("provider")
    windows = usage.get("windows", {})
    lines = []

    window_5h = windows.get("5h", {})
    if window_5h:
        lines.append(
            _format_window(provider, "window_5h", window_5h, language=resolved)
        )

    window_weekly = windows.get("weekly", {})
    if window_weekly:
        lines.append(
            _format_window(
                provider, "window_weekly", window_weekly, language=resolved
            )
        )

    if not lines:
        return f"{provider} {i18n.tr('usage_unavailable', resolved)}"

    plan_type = usage.get("plan_type")
    if plan_type:
        lines[0] += f" | {i18n.tr('plan', resolved)} {plan_type}"
    reset_credits_available = usage.get("reset_credits_available")
    if reset_credits_available is not None:
        lines[0] += (
            f" | {i18n.tr('reset_credits', resolved)} {reset_credits_available}"
        )
    return "\n".join(lines)
