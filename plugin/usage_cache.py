"""Small in-memory cache for footer usage snapshots.

The cache is intentionally scoped to the footer path. Auto-reset performs its
own live usage reads and must never reuse this cache for the pre-consume or
post-consume verification calls.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from typing import Callable

DEFAULT_FRESH_SECONDS = 60.0
DEFAULT_STALE_IF_ERROR_SECONDS = 10 * 60.0
DEFAULT_FAILURE_BACKOFF_SECONDS = 60.0


@dataclass(frozen=True)
class _Entry:
    value: dict
    fetched_at: float


class UsageCache:
    """Thread-safe per-key TTL cache with stale-if-error fallback.

    Successful values are fresh for ``fresh_seconds``. Once stale, one caller
    refreshes the key while concurrent callers wait on that key's lock. If the
    refresh fails, the last successful value may be reused until
    ``stale_if_error_seconds`` after its original fetch. A failed refresh also
    starts a short backoff so repeated replies do not hammer the provider.
    """

    def __init__(
        self,
        *,
        fresh_seconds: float = DEFAULT_FRESH_SECONDS,
        stale_if_error_seconds: float = DEFAULT_STALE_IF_ERROR_SECONDS,
        failure_backoff_seconds: float = DEFAULT_FAILURE_BACKOFF_SECONDS,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if fresh_seconds < 0:
            raise ValueError("fresh_seconds must be non-negative")
        if stale_if_error_seconds < fresh_seconds:
            raise ValueError("stale_if_error_seconds must be >= fresh_seconds")
        if failure_backoff_seconds < 0:
            raise ValueError("failure_backoff_seconds must be non-negative")

        self.fresh_seconds = fresh_seconds
        self.stale_if_error_seconds = stale_if_error_seconds
        self.failure_backoff_seconds = failure_backoff_seconds
        self._clock = clock
        self._guard = threading.Lock()
        self._entries: dict[str, _Entry] = {}
        self._failure_until: dict[str, float] = {}
        self._key_locks: dict[str, threading.Lock] = {}

    def clear(self) -> None:
        """Drop cached values and failure backoff state."""
        with self._guard:
            self._entries.clear()
            self._failure_until.clear()
            self._key_locks.clear()

    def put(self, key: str, value: dict) -> None:
        """Store a fresh successful value and clear failure backoff for *key*."""
        now = self._clock()
        with self._guard:
            self._entries[key] = _Entry(value=value, fetched_at=now)
            self._failure_until.pop(key, None)

    def get(self, key: str, loader: Callable[[], dict | None]) -> dict | None:
        """Return fresh usage, refresh it, or fall back to bounded stale data."""
        now = self._clock()
        cached = self._read_without_refresh(key, now)
        if not isinstance(cached, _NeedsRefresh):
            return cached

        key_lock = self._key_lock(key)
        with key_lock:
            now = self._clock()
            cached = self._read_without_refresh(key, now)
            if not isinstance(cached, _NeedsRefresh):
                return cached

            with self._guard:
                prior = self._entries.get(key)

            try:
                value = loader()
            except Exception:
                now = self._clock()
                with self._guard:
                    self._failure_until[key] = now + self.failure_backoff_seconds
                    prior = self._entries.get(key)
                if (
                    prior is not None
                    and now - prior.fetched_at <= self.stale_if_error_seconds
                ):
                    return prior.value
                raise

            if value is None:
                return None

            self.put(key, value)
            return value

    def _key_lock(self, key: str) -> threading.Lock:
        with self._guard:
            lock = self._key_locks.get(key)
            if lock is None:
                lock = threading.Lock()
                self._key_locks[key] = lock
            return lock

    def _read_without_refresh(
        self, key: str, now: float
    ) -> dict | None | "_NeedsRefresh":
        with self._guard:
            entry = self._entries.get(key)
            failure_until = self._failure_until.get(key, 0.0)

        if entry is not None and now - entry.fetched_at <= self.fresh_seconds:
            return entry.value

        if now < failure_until:
            if (
                entry is not None
                and now - entry.fetched_at <= self.stale_if_error_seconds
            ):
                return entry.value
            return None

        return _NEEDS_REFRESH


class _NeedsRefresh:
    __slots__ = ()


_NEEDS_REFRESH = _NeedsRefresh()
