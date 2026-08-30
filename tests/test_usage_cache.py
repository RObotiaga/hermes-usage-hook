from __future__ import annotations

import threading
import time

import pytest

from plugin import autoreset
from plugin.hooks import footer_hook
from plugin.usage_cache import UsageCache


class Clock:
    def __init__(self, value=100.0):
        self.value = float(value)

    def __call__(self):
        return self.value


def _codex_usage(*, remaining: int, credits: int = 3) -> dict:
    return {
        "provider": "Codex",
        "plan_type": "plus",
        "reset_credits_available": credits,
        "windows": {
            "weekly": {
                "used_percent": 100 - remaining,
                "remaining_percent": remaining,
            }
        },
    }


def test_reuses_fresh_value_within_ttl():
    clock = Clock()
    cache = UsageCache(clock=clock)
    calls = 0

    def load():
        nonlocal calls
        calls += 1
        return {"remaining": 80}

    assert cache.get("codex", load) == {"remaining": 80}
    clock.value += 59
    assert cache.get("codex", load) == {"remaining": 80}
    assert calls == 1


def test_refreshes_after_ttl():
    clock = Clock()
    cache = UsageCache(clock=clock)
    values = iter(({"remaining": 80}, {"remaining": 70}))

    assert cache.get("codex", lambda: next(values)) == {"remaining": 80}
    clock.value += 61
    assert cache.get("codex", lambda: next(values)) == {"remaining": 70}


def test_uses_stale_success_when_refresh_fails():
    clock = Clock()
    cache = UsageCache(clock=clock)
    calls = 0

    def load():
        nonlocal calls
        calls += 1
        if calls == 1:
            return {"remaining": 80}
        raise RuntimeError("backend unavailable")

    assert cache.get("codex", load) == {"remaining": 80}
    clock.value += 61
    assert cache.get("codex", load) == {"remaining": 80}
    clock.value += 20
    assert cache.get("codex", load) == {"remaining": 80}
    assert calls == 2


def test_stale_fallback_expires_after_ten_minutes():
    clock = Clock()
    cache = UsageCache(clock=clock)
    calls = 0

    def load():
        nonlocal calls
        calls += 1
        if calls == 1:
            return {"remaining": 80}
        raise RuntimeError("backend unavailable")

    assert cache.get("codex", load) == {"remaining": 80}
    clock.value += 601
    with pytest.raises(RuntimeError, match="backend unavailable"):
        cache.get("codex", load)


def test_failure_backoff_suppresses_repeated_fetches_without_stale_data():
    clock = Clock()
    cache = UsageCache(clock=clock)
    calls = 0

    def fail():
        nonlocal calls
        calls += 1
        raise RuntimeError("no auth")

    with pytest.raises(RuntimeError, match="no auth"):
        cache.get("codex", fail)
    clock.value += 20
    assert cache.get("codex", fail) is None
    assert calls == 1
    clock.value += 41
    with pytest.raises(RuntimeError, match="no auth"):
        cache.get("codex", fail)
    assert calls == 2


def test_put_replaces_stale_value_and_clears_failure_backoff():
    clock = Clock()
    cache = UsageCache(clock=clock)
    cache.put("codex", {"remaining": 0})
    clock.value += 61

    def fail():
        raise RuntimeError("temporary")

    assert cache.get("codex", fail) == {"remaining": 0}
    cache.put("codex", {"remaining": 100})
    assert cache.get("codex", fail) == {"remaining": 100}


def test_same_key_refresh_is_single_flight():
    clock = Clock()
    cache = UsageCache(fresh_seconds=0.0, clock=clock)
    entered = threading.Event()
    release = threading.Event()
    calls = 0
    results = []

    def load():
        nonlocal calls
        calls += 1
        entered.set()
        release.wait(timeout=2)
        return {"remaining": 50}

    def worker():
        results.append(cache.get("codex", load))

    first = threading.Thread(target=worker)
    second = threading.Thread(target=worker)
    first.start()
    assert entered.wait(timeout=1)
    second.start()
    time.sleep(0.02)
    release.set()
    first.join(timeout=1)
    second.join(timeout=1)

    assert results == [{"remaining": 50}, {"remaining": 50}]
    assert calls == 1


def test_footer_reuses_cached_usage_within_ttl(monkeypatch):
    calls = 0
    snapshot = _codex_usage(remaining=80)

    def load(_model):
        nonlocal calls
        calls += 1
        return snapshot

    monkeypatch.setattr(footer_hook, "get_usage_for_model", load)
    monkeypatch.setattr(
        footer_hook,
        "maybe_autoreset",
        lambda **_kwargs: autoreset.AutoResetResult("disabled"),
    )

    first = footer_hook.append_usage_footer("first", model="gpt-5-codex")
    second = footer_hook.append_usage_footer("second", model="gpt-5-codex")

    assert calls == 1
    assert first is not None and "left 80%" in first
    assert second is not None and "left 80%" in second


def test_successful_reset_replaces_cached_footer_snapshot(monkeypatch):
    calls = 0
    before = _codex_usage(remaining=0, credits=3)
    after = _codex_usage(remaining=100, credits=2)
    reset_results = iter(
        (
            autoreset.AutoResetResult(
                "reset",
                after_usage=after,
                notice_persisted=True,
            ),
            autoreset.AutoResetResult("disabled"),
        )
    )

    def load(_model):
        nonlocal calls
        calls += 1
        return before

    monkeypatch.setattr(footer_hook, "get_usage_for_model", load)
    monkeypatch.setattr(
        footer_hook,
        "maybe_autoreset",
        lambda **_kwargs: next(reset_results),
    )

    first = footer_hook.append_usage_footer("first", model="gpt-5-codex")
    second = footer_hook.append_usage_footer("second", model="gpt-5-codex")

    assert calls == 1
    assert first is not None and "left 100%" in first
    assert second is not None and "left 100%" in second
    assert "reset credits 2" in second
