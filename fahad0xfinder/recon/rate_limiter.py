"""Adaptive, per-target rate limiting for recon.

A "target" is a host (e.g. ``example.com``). Each target gets independent
spacing (``requests_per_second``) and a concurrency cap. Limits are read from a
provider on every acquisition, so the web UI can change the rate of a *running*
scan live.

Adaptive behaviour: when a response is ``429``/``503`` the host enters a
cooldown (honouring ``Retry-After`` when present) and a penalty is recorded;
successive successes decay the penalty and clear the cooldown. Every request is
``GET``/``HEAD`` — the limiter never changes request semantics, only pacing.
"""

from __future__ import annotations

import contextlib
import threading
import time
from dataclasses import dataclass
from typing import Callable, Iterator

_RATE_LIMIT_STATUSES = (429, 503)


@dataclass
class TargetLimit:
    requests_per_second: float = 1.0
    max_concurrency: int = 1


def _coerce(limit: TargetLimit | None) -> TargetLimit:
    if limit is None:
        return TargetLimit()
    rps = limit.requests_per_second
    if rps <= 0:
        rps = 0.1
    return TargetLimit(requests_per_second=rps, max_concurrency=max(1, int(limit.max_concurrency)))


class TargetRateLimiter:
    def __init__(self, limit_provider: Callable[[str], TargetLimit] | None = None):
        self._limit_provider = limit_provider or (lambda _target: TargetLimit())
        self._lock = threading.Lock()
        self._next_allowed: dict[str, float] = {}
        self._semaphores: dict[str, threading.Semaphore] = {}
        self._sem_sizes: dict[str, int] = {}
        self._min_intervals: dict[str, float] = {}
        self._cooldown_until: dict[str, float] = {}
        self._penalty: dict[str, int] = {}
        self._last_status: dict[str, int] = {}
        self._rate_limited: dict[str, bool] = {}

    # ------------------------------------------------------------------ config
    def set_min_interval(self, target: str, seconds: float) -> None:
        """Raise the minimum spacing for a target (e.g. robots Crawl-delay)."""
        with self._lock:
            self._min_intervals[target] = max(0.0, float(seconds))

    def limit_for(self, target: str) -> TargetLimit:
        return _coerce(self._limit_provider(target))

    def effective_interval(self, target: str) -> float:
        limit = self.limit_for(target)
        with self._lock:
            floor = self._min_intervals.get(target, 0.0)
        return max(1.0 / limit.requests_per_second, floor)

    # ------------------------------------------------------------------ adapt
    def record(self, target: str, status_code: int, retry_after: float | None = None) -> None:
        """Feed a response status back so the limiter can adapt."""
        now = time.monotonic()
        with self._lock:
            if status_code in _RATE_LIMIT_STATUSES:
                count = min(self._penalty.get(target, 0) + 1, 10)
                self._penalty[target] = count
                delay = retry_after if retry_after else min(60.0, 5.0 * (2 ** (count - 1)))
                self._cooldown_until[target] = now + max(0.0, delay)
                self._rate_limited[target] = True
            elif 200 <= status_code < 400:
                count = max(0, self._penalty.get(target, 0) - 1)
                self._penalty[target] = count
                if count == 0:
                    self._cooldown_until[target] = 0.0
                    self._rate_limited[target] = False
            self._last_status[target] = status_code

    def cooldown_remaining(self, target: str) -> float:
        with self._lock:
            return max(0.0, self._cooldown_until.get(target, 0.0) - time.monotonic())

    def is_rate_limited(self, target: str) -> bool:
        with self._lock:
            return bool(self._rate_limited.get(target, False))

    def snapshot(self, target: str) -> dict:
        limit = self.limit_for(target)
        return {
            "requests_per_second": limit.requests_per_second,
            "max_concurrency": limit.max_concurrency,
            "interval_seconds": round(self.effective_interval(target), 3),
            "cooldown_remaining": round(self.cooldown_remaining(target), 1),
            "rate_limited": self.is_rate_limited(target),
            "last_status": self._last_status.get(target, 0),
        }

    # ------------------------------------------------------------------ sync
    def _semaphore_for(self, target: str, size: int) -> threading.Semaphore:
        with self._lock:
            sem = self._semaphores.get(target)
            if sem is None:
                sem = threading.Semaphore(size)
                self._semaphores[target] = sem
                self._sem_sizes[target] = size
            elif size > self._sem_sizes[target]:
                for _ in range(size - self._sem_sizes[target]):
                    sem.release()
                self._sem_sizes[target] = size
            return sem

    def _wait_cooldown(self, target: str) -> None:
        while True:
            remaining = self.cooldown_remaining(target)
            if remaining <= 0:
                return
            time.sleep(min(remaining, 1.0))

    @contextlib.contextmanager
    def acquire(self, target: str) -> Iterator[None]:
        limit = self.limit_for(target)
        sem = self._semaphore_for(target, limit.max_concurrency)
        self._wait_cooldown(target)
        sem.acquire()
        try:
            while True:
                self._wait_cooldown(target)
                limit = self.limit_for(target)
                with self._lock:
                    floor = self._min_intervals.get(target, 0.0)
                    interval = max(1.0 / limit.requests_per_second, floor)
                    now = time.monotonic()
                    nxt = self._next_allowed.get(target, 0.0)
                    if now >= nxt:
                        self._next_allowed[target] = now + interval
                        break
                    wait = nxt - now
                time.sleep(min(wait, 0.5))
            yield
        finally:
            sem.release()
