"""Tests for the recon rate limiter (adaptive, per-target)."""

from fahad0xfinder.recon.rate_limiter import TargetLimit, TargetRateLimiter


def test_effective_interval():
    limiter = TargetRateLimiter(limit_provider=lambda _t: TargetLimit(requests_per_second=10, max_concurrency=1))
    assert abs(limiter.effective_interval("example.com") - 0.1) < 1e-6


def test_min_interval_floor():
    limiter = TargetRateLimiter(limit_provider=lambda _t: TargetLimit(requests_per_second=1000, max_concurrency=1))
    limiter.set_min_interval("example.com", 2.0)
    assert limiter.effective_interval("example.com") == 2.0


def test_acquire_is_fast_for_high_rps():
    limiter = TargetRateLimiter(limit_provider=lambda _t: TargetLimit(requests_per_second=1000, max_concurrency=4))
    with limiter.acquire("example.com"):
        pass


def test_record_429_sets_cooldown_and_recovers():
    limiter = TargetRateLimiter(limit_provider=lambda _t: TargetLimit(requests_per_second=10, max_concurrency=1))
    limiter.record("example.com", 429, retry_after=30)
    assert limiter.is_rate_limited("example.com")
    assert limiter.cooldown_remaining("example.com") > 0
    snap = limiter.snapshot("example.com")
    assert snap["rate_limited"] is True
    assert snap["last_status"] == 429


def test_record_success_decays():
    limiter = TargetRateLimiter(limit_provider=lambda _t: TargetLimit(requests_per_second=10, max_concurrency=1))
    limiter.record("example.com", 503)
    limiter.record("example.com", 200)
    assert limiter.is_rate_limited("example.com") is False


def test_limit_clamped_to_sane_values():
    limiter = TargetRateLimiter(limit_provider=lambda _t: TargetLimit(requests_per_second=0, max_concurrency=0))
    limit = limiter.limit_for("example.com")
    assert limit.requests_per_second >= 0.1
    assert limit.max_concurrency >= 1
