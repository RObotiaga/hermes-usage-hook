"""Localization helpers for Hermes Usage Hook user-facing text."""

from __future__ import annotations

import os
import re
from importlib import import_module
from typing import Mapping

PLUGIN_ID = "hermes-usage-hook"
ENV_LANGUAGE = "HERMES_USAGE_HOOK_LANGUAGE"
DEFAULT_LANGUAGE = "en"
SUPPORTED_LANGUAGES = (
    "en",
    "ru",
    "de",
    "es",
    "fr",
    "pt-BR",
    "zh-CN",
    "zh-TW",
    "ja",
    "ko",
)

_STRINGS = {
    "en": {
        "window_5h": "5h",
        "window_weekly": "weekly",
        "used": "used",
        "left": "left",
        "resets_in": "resets in {duration}",
        "plan": "plan",
        "reset_credits": "reset credits",
        "usage_unavailable": "usage: windows unavailable",
        "unit_minute": "m",
        "unit_hour": "h",
        "unit_day": "d",
        "usagehook_usage": "Usage: /usagehook history [N]",
        "history_unavailable": "Codex auto-reset history is unavailable.",
        "history_empty": "No Codex auto-reset history yet.",
        "history_header": "Codex auto-reset history (last {count})",
        "history_weekly": "weekly",
        "history_credits": "credits",
        "autoreset_changed": (
            "Codex auto reset | weekly {before}% → {after}% | "
            "reset credits {credits_before} → {credits_after}"
        ),
        "autoreset_reset_unavailable": (
            "Codex auto reset | reset accepted; usage refresh unavailable"
        ),
        "autoreset_already_unavailable": (
            "Codex auto reset | reset already redeemed; usage refresh unavailable"
        ),
    },
    "ru": {
        "window_5h": "5 ч",
        "window_weekly": "неделя",
        "used": "использовано",
        "left": "осталось",
        "resets_in": "сброс через {duration}",
        "plan": "план",
        "reset_credits": "кредиты сброса",
        "usage_unavailable": "лимиты недоступны",
        "unit_minute": "м",
        "unit_hour": "ч",
        "unit_day": "д",
        "usagehook_usage": "Использование: /usagehook history [N]",
        "history_unavailable": "История автосброса Codex недоступна.",
        "history_empty": "История автосброса Codex пока пуста.",
        "history_header": "История автосброса Codex (последние: {count})",
        "history_weekly": "неделя",
        "history_credits": "кредиты",
        "autoreset_changed": (
            "Автосброс Codex | неделя {before}% → {after}% | "
            "кредиты сброса {credits_before} → {credits_after}"
        ),
        "autoreset_reset_unavailable": (
            "Автосброс Codex | сброс принят; не удалось обновить лимиты"
        ),
        "autoreset_already_unavailable": (
            "Автосброс Codex | сброс уже применён; не удалось обновить лимиты"
        ),
    },
    "de": {
        "window_5h": "5 Std",
        "window_weekly": "Woche",
        "used": "verwendet",
        "left": "verbleibend",
        "resets_in": "Reset in {duration}",
        "plan": "Plan",
        "reset_credits": "Reset-Credits",
        "usage_unavailable": "Nutzung: Zeitfenster nicht verfügbar",
        "unit_minute": "Min",
        "unit_hour": "Std",
        "unit_day": "T",
        "usagehook_usage": "Verwendung: /usagehook history [N]",
        "history_unavailable": "Codex-Auto-Reset-Verlauf ist nicht verfügbar.",
        "history_empty": "Noch kein Codex-Auto-Reset-Verlauf.",
        "history_header": "Codex-Auto-Reset-Verlauf (letzte {count})",
        "history_weekly": "Woche",
        "history_credits": "Credits",
        "autoreset_changed": (
            "Codex Auto-Reset | Woche {before}% → {after}% | "
            "Reset-Credits {credits_before} → {credits_after}"
        ),
        "autoreset_reset_unavailable": (
            "Codex Auto-Reset | Reset akzeptiert; Nutzung konnte nicht aktualisiert werden"
        ),
        "autoreset_already_unavailable": (
            "Codex Auto-Reset | Reset bereits eingelöst; Nutzung konnte nicht aktualisiert werden"
        ),
    },
    "es": {
        "window_5h": "5 h",
        "window_weekly": "semanal",
        "used": "usado",
        "left": "restante",
        "resets_in": "se reinicia en {duration}",
        "plan": "plan",
        "reset_credits": "créditos de reinicio",
        "usage_unavailable": "uso: ventanas no disponibles",
        "unit_minute": "min",
        "unit_hour": "h",
        "unit_day": "d",
        "usagehook_usage": "Uso: /usagehook history [N]",
        "history_unavailable": "El historial de reinicio automático de Codex no está disponible.",
        "history_empty": "Aún no hay historial de reinicio automático de Codex.",
        "history_header": "Historial de reinicio automático de Codex (últimos {count})",
        "history_weekly": "semanal",
        "history_credits": "créditos",
        "autoreset_changed": (
            "Reinicio automático de Codex | semanal {before}% → {after}% | "
            "créditos {credits_before} → {credits_after}"
        ),
        "autoreset_reset_unavailable": (
            "Reinicio automático de Codex | reinicio aceptado; no se pudo actualizar el uso"
        ),
        "autoreset_already_unavailable": (
            "Reinicio automático de Codex | reinicio ya canjeado; no se pudo actualizar el uso"
        ),
    },
    "fr": {
        "window_5h": "5 h",
        "window_weekly": "hebdo",
        "used": "utilisé",
        "left": "restant",
        "resets_in": "réinitialisation dans {duration}",
        "plan": "forfait",
        "reset_credits": "crédits de réinitialisation",
        "usage_unavailable": "utilisation : fenêtres indisponibles",
        "unit_minute": "min",
        "unit_hour": "h",
        "unit_day": "j",
        "usagehook_usage": "Utilisation : /usagehook history [N]",
        "history_unavailable": "L’historique de réinitialisation automatique Codex est indisponible.",
        "history_empty": "Aucun historique de réinitialisation automatique Codex pour le moment.",
        "history_header": "Historique de réinitialisation automatique Codex (derniers {count})",
        "history_weekly": "hebdo",
        "history_credits": "crédits",
        "autoreset_changed": (
            "Réinitialisation auto Codex | hebdo {before}% → {after}% | "
            "crédits {credits_before} → {credits_after}"
        ),
        "autoreset_reset_unavailable": (
            "Réinitialisation auto Codex | réinitialisation acceptée ; utilisation non actualisée"
        ),
        "autoreset_already_unavailable": (
            "Réinitialisation auto Codex | réinitialisation déjà utilisée ; utilisation non actualisée"
        ),
    },
    "pt-BR": {
        "window_5h": "5 h",
        "window_weekly": "semanal",
        "used": "usado",
        "left": "restante",
        "resets_in": "reinicia em {duration}",
        "plan": "plano",
        "reset_credits": "créditos de redefinição",
        "usage_unavailable": "uso: janelas indisponíveis",
        "unit_minute": "min",
        "unit_hour": "h",
        "unit_day": "d",
        "usagehook_usage": "Uso: /usagehook history [N]",
        "history_unavailable": "O histórico de redefinição automática do Codex está indisponível.",
        "history_empty": "Ainda não há histórico de redefinição automática do Codex.",
        "history_header": "Histórico de redefinição automática do Codex (últimos {count})",
        "history_weekly": "semanal",
        "history_credits": "créditos",
        "autoreset_changed": (
            "Redefinição automática do Codex | semanal {before}% → {after}% | "
            "créditos {credits_before} → {credits_after}"
        ),
        "autoreset_reset_unavailable": (
            "Redefinição automática do Codex | redefinição aceita; não foi possível atualizar o uso"
        ),
        "autoreset_already_unavailable": (
            "Redefinição automática do Codex | redefinição já utilizada; não foi possível atualizar o uso"
        ),
    },
    "zh-CN": {
        "window_5h": "5小时",
        "window_weekly": "每周",
        "used": "已用",
        "left": "剩余",
        "resets_in": "{duration}后重置",
        "plan": "方案",
        "reset_credits": "重置额度",
        "usage_unavailable": "用量窗口不可用",
        "unit_minute": "分",
        "unit_hour": "小时",
        "unit_day": "天",
        "usagehook_usage": "用法：/usagehook history [N]",
        "history_unavailable": "Codex 自动重置历史不可用。",
        "history_empty": "暂无 Codex 自动重置历史。",
        "history_header": "Codex 自动重置历史（最近 {count} 条）",
        "history_weekly": "每周",
        "history_credits": "额度",
        "autoreset_changed": (
            "Codex 自动重置 | 每周 {before}% → {after}% | "
            "重置额度 {credits_before} → {credits_after}"
        ),
        "autoreset_reset_unavailable": "Codex 自动重置 | 已接受重置；无法刷新用量",
        "autoreset_already_unavailable": "Codex 自动重置 | 重置额度已使用；无法刷新用量",
    },
    "zh-TW": {
        "window_5h": "5小時",
        "window_weekly": "每週",
        "used": "已用",
        "left": "剩餘",
        "resets_in": "{duration}後重置",
        "plan": "方案",
        "reset_credits": "重置額度",
        "usage_unavailable": "用量視窗不可用",
        "unit_minute": "分",
        "unit_hour": "小時",
        "unit_day": "天",
        "usagehook_usage": "用法：/usagehook history [N]",
        "history_unavailable": "Codex 自動重置歷史無法使用。",
        "history_empty": "目前沒有 Codex 自動重置歷史。",
        "history_header": "Codex 自動重置歷史（最近 {count} 筆）",
        "history_weekly": "每週",
        "history_credits": "額度",
        "autoreset_changed": (
            "Codex 自動重置 | 每週 {before}% → {after}% | "
            "重置額度 {credits_before} → {credits_after}"
        ),
        "autoreset_reset_unavailable": "Codex 自動重置 | 已接受重置；無法更新用量",
        "autoreset_already_unavailable": "Codex 自動重置 | 重置額度已使用；無法更新用量",
    },
    "ja": {
        "window_5h": "5時間",
        "window_weekly": "週間",
        "used": "使用",
        "left": "残り",
        "resets_in": "{duration}後にリセット",
        "plan": "プラン",
        "reset_credits": "リセットクレジット",
        "usage_unavailable": "使用量ウィンドウを取得できません",
        "unit_minute": "分",
        "unit_hour": "時間",
        "unit_day": "日",
        "usagehook_usage": "使用方法: /usagehook history [N]",
        "history_unavailable": "Codex 自動リセット履歴を取得できません。",
        "history_empty": "Codex 自動リセット履歴はまだありません。",
        "history_header": "Codex 自動リセット履歴（最新 {count} 件）",
        "history_weekly": "週間",
        "history_credits": "クレジット",
        "autoreset_changed": (
            "Codex 自動リセット | 週間 {before}% → {after}% | "
            "リセットクレジット {credits_before} → {credits_after}"
        ),
        "autoreset_reset_unavailable": "Codex 自動リセット | リセット受付済み；使用量を更新できません",
        "autoreset_already_unavailable": "Codex 自動リセット | リセット済み；使用量を更新できません",
    },
    "ko": {
        "window_5h": "5시간",
        "window_weekly": "주간",
        "used": "사용",
        "left": "남음",
        "resets_in": "{duration} 후 초기화",
        "plan": "플랜",
        "reset_credits": "리셋 크레딧",
        "usage_unavailable": "사용량 창을 사용할 수 없음",
        "unit_minute": "분",
        "unit_hour": "시간",
        "unit_day": "일",
        "usagehook_usage": "사용법: /usagehook history [N]",
        "history_unavailable": "Codex 자동 리셋 기록을 사용할 수 없습니다.",
        "history_empty": "아직 Codex 자동 리셋 기록이 없습니다.",
        "history_header": "Codex 자동 리셋 기록 (최근 {count}개)",
        "history_weekly": "주간",
        "history_credits": "크레딧",
        "autoreset_changed": (
            "Codex 자동 리셋 | 주간 {before}% → {after}% | "
            "리셋 크레딧 {credits_before} → {credits_after}"
        ),
        "autoreset_reset_unavailable": "Codex 자동 리셋 | 리셋 승인됨; 사용량을 갱신할 수 없음",
        "autoreset_already_unavailable": "Codex 자동 리셋 | 이미 리셋됨; 사용량을 갱신할 수 없음",
    },
}

_ALIASES = {
    "english": "en",
    "russian": "ru",
    "русский": "ru",
    "german": "de",
    "deutsch": "de",
    "spanish": "es",
    "español": "es",
    "french": "fr",
    "français": "fr",
    "portuguese": "pt-BR",
    "pt": "pt-BR",
    "pt-br": "pt-BR",
    "chinese": "zh-CN",
    "zh": "zh-CN",
    "zh-cn": "zh-CN",
    "zh-hans": "zh-CN",
    "zh-tw": "zh-TW",
    "zh-hant": "zh-TW",
    "japanese": "ja",
    "korean": "ko",
}


def normalize_language(value: object) -> str | None:
    """Normalize language/locale input to one supported language identifier."""
    if not isinstance(value, str):
        return None
    raw = value.strip()
    if not raw:
        return None
    raw = raw.split("@", 1)[0].split(".", 1)[0].replace("_", "-")
    lowered = raw.casefold()
    if lowered in _ALIASES:
        return _ALIASES[lowered]
    for supported in SUPPORTED_LANGUAGES:
        if lowered == supported.casefold():
            return supported
    primary = lowered.split("-", 1)[0]
    if primary in _ALIASES:
        return _ALIASES[primary]
    for supported in SUPPORTED_LANGUAGES:
        if primary == supported.casefold():
            return supported
    return None


def _load_hermes_config() -> dict:
    try:
        module = import_module("hermes_cli.config")
        loaded = module.load_config() or {}
    except (ImportError, AttributeError, TypeError, ValueError):
        return {}
    return loaded if isinstance(loaded, dict) else {}


def _configured_language(config: dict) -> object:
    plugins = config.get("plugins")
    if not isinstance(plugins, dict):
        return None
    entries = plugins.get("entries")
    if not isinstance(entries, dict):
        return None
    entry = entries.get(PLUGIN_ID)
    if not isinstance(entry, dict):
        return None
    return entry.get("language")


def resolve_language(
    *,
    env: Mapping[str, str] | None = None,
    config: dict | None = None,
) -> str:
    """Resolve env override, plugin config, then the backward-compatible default.

    ``auto`` explicitly opts into the process locale. Without an explicit
    language setting the plugin stays in English to preserve existing output.
    """
    source_env: Mapping[str, str] = os.environ if env is None else env
    source_config = _load_hermes_config() if config is None else config

    raw = source_env.get(ENV_LANGUAGE)
    if raw is None:
        raw = _configured_language(source_config)
    if raw is None:
        return DEFAULT_LANGUAGE

    if isinstance(raw, str) and raw.strip().casefold() == "auto":
        for name in ("LC_ALL", "LC_MESSAGES", "LANG"):
            detected = normalize_language(source_env.get(name))
            if detected:
                return detected
        return DEFAULT_LANGUAGE

    return normalize_language(raw) or DEFAULT_LANGUAGE


def tr(key: str, language: str | None = None, **values: object) -> str:
    """Translate one message key, falling back to English for missing entries."""
    resolved = normalize_language(language) if language is not None else None
    resolved = resolved or DEFAULT_LANGUAGE
    template = _STRINGS.get(resolved, {}).get(key) or _STRINGS[DEFAULT_LANGUAGE][key]
    return template.format(**values)


def format_duration(minutes: int, language: str | None = None) -> str:
    """Render a compact localized whole-minute duration."""
    resolved = normalize_language(language) if language is not None else DEFAULT_LANGUAGE
    resolved = resolved or DEFAULT_LANGUAGE
    minute = tr("unit_minute", resolved)
    hour = tr("unit_hour", resolved)
    day = tr("unit_day", resolved)
    if minutes < 60:
        return f"{minutes}{minute}"
    if minutes < 60 * 24:
        hours, mins = divmod(minutes, 60)
        return f"{hours}{hour}{mins}{minute}"
    days, remainder = divmod(minutes, 60 * 24)
    hours = remainder // 60
    return f"{days}{day}{hours}{hour}" if hours else f"{days}{day}"


_AUTORESET_CHANGED_RE = re.compile(
    r"^Codex auto reset \| weekly (?P<before>[^%|]+)% → (?P<after>[^%|]+)% "
    r"\| reset credits (?P<credits_before>[^|]+) → (?P<credits_after>.+)$"
)


def localize_autoreset_notice(message: str | None, language: str | None = None) -> str | None:
    """Translate deterministic persisted auto-reset notices at display time."""
    if not message:
        return message
    resolved = normalize_language(language) if language is not None else DEFAULT_LANGUAGE
    resolved = resolved or DEFAULT_LANGUAGE
    if resolved == DEFAULT_LANGUAGE:
        return message

    match = _AUTORESET_CHANGED_RE.match(message)
    if match:
        return tr("autoreset_changed", resolved, **match.groupdict())
    if message == _STRINGS[DEFAULT_LANGUAGE]["autoreset_reset_unavailable"]:
        return tr("autoreset_reset_unavailable", resolved)
    if message == _STRINGS[DEFAULT_LANGUAGE]["autoreset_already_unavailable"]:
        return tr("autoreset_already_unavailable", resolved)
    return message
