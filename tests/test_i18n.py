from __future__ import annotations

from types import SimpleNamespace

from plugin import i18n, usage
from plugin.hooks import footer_hook


def _sample_usage():
    return {
        "provider": "Codex",
        "plan_type": "pro",
        "reset_credits_available": 3,
        "windows": {
            "5h": {
                "used_percent": 42,
                "remaining_percent": 58,
                "reset_in_min": 137,
            },
            "weekly": {
                "used_percent": 10,
                "remaining_percent": 90,
                "reset_in_min": 8880,
            },
        },
    }


def test_default_language_stays_english():
    assert i18n.resolve_language(env={}, config={}) == "en"


def test_russian_from_plugin_config():
    config = {
        "plugins": {"entries": {"hermes-usage-hook": {"language": "ru"}}}
    }
    assert i18n.resolve_language(env={}, config=config) == "ru"


def test_environment_overrides_plugin_config():
    config = {
        "plugins": {"entries": {"hermes-usage-hook": {"language": "ru"}}}
    }
    assert (
        i18n.resolve_language(
            env={"HERMES_USAGE_HOOK_LANGUAGE": "de"}, config=config
        )
        == "de"
    )


def test_auto_uses_process_locale():
    assert (
        i18n.resolve_language(
            env={"HERMES_USAGE_HOOK_LANGUAGE": "auto", "LANG": "ru_RU.UTF-8"},
            config={},
        )
        == "ru"
    )


def test_locale_aliases_and_unknown_fallback():
    assert i18n.normalize_language("ru-RU") == "ru"
    assert i18n.normalize_language("pt_BR.UTF-8") == "pt-BR"
    assert i18n.normalize_language("zh_Hant") == "zh-TW"
    assert (
        i18n.resolve_language(
            env={"HERMES_USAGE_HOOK_LANGUAGE": "xx-YY"}, config={}
        )
        == "en"
    )


def test_translation_catalogs_have_the_same_keys():
    english_keys = set(i18n._STRINGS["en"])
    assert set(i18n._STRINGS) == set(i18n.SUPPORTED_LANGUAGES)
    for catalog in i18n._STRINGS.values():
        assert set(catalog) == english_keys


def test_english_summary_is_backward_compatible():
    assert usage.format_summary(_sample_usage(), "en") == (
        "Codex 5h | used 42%, left 58% (resets in 2h17m) | plan pro | "
        "reset credits 3\n"
        "Codex weekly | used 10%, left 90% (resets in 6d4h)"
    )


def test_russian_summary_localizes_labels_and_duration_units():
    assert usage.format_summary(_sample_usage(), "ru") == (
        "Codex 5 ч | использовано 42%, осталось 58% (сброс через 2ч17м) | "
        "план pro | кредиты сброса 3\n"
        "Codex неделя | использовано 10%, осталось 90% (сброс через 6д4ч)"
    )


def test_chinese_summary_uses_localized_reset_clause():
    result = usage.format_summary(_sample_usage(), "zh-CN")
    assert "Codex 5小时 | 已用 42%, 剩余 58% (2小时17分后重置)" in result
    assert "Codex 每周 | 已用 10%, 剩余 90% (6天4小时后重置)" in result


def test_persisted_autoreset_notice_is_localized_at_render_time():
    message = "Codex auto reset | weekly 0% → 100% | reset credits 3 → 2"
    assert i18n.localize_autoreset_notice(message, "ru") == (
        "Автосброс Codex | неделя 0% → 100% | кредиты сброса 3 → 2"
    )
    assert i18n.localize_autoreset_notice(message, "en") == message


def test_usagehook_empty_history_uses_russian(monkeypatch):
    monkeypatch.setattr(i18n, "resolve_language", lambda: "ru")
    monkeypatch.setattr(footer_hook.autoreset_audit, "read_events", lambda: [])

    assert footer_hook.usagehook_command("history") == (
        "История автосброса Codex пока пуста."
    )


def test_footer_uses_configured_russian(monkeypatch):
    monkeypatch.setattr(i18n, "resolve_language", lambda: "ru")
    monkeypatch.setattr(
        footer_hook, "get_usage_for_model", lambda _model: _sample_usage()
    )
    monkeypatch.setattr(
        footer_hook,
        "maybe_autoreset",
        lambda **_kwargs: SimpleNamespace(
            after_usage=None,
            status="disabled",
            notice_persisted=False,
            message=None,
        ),
    )

    result = footer_hook.append_usage_footer("Ответ", model="gpt-5-codex")
    assert result is not None
    assert "Codex 5 ч | использовано 42%, осталось 58%" in result
    assert "Codex неделя | использовано 10%, осталось 90%" in result
