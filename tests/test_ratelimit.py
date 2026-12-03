"""Vendor call accounting. The limit must bite before the vendor does."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from app.ratelimit import RateLimiter, RateLimitExceeded

BASE = datetime(2026, 12, 4, 3, 45, tzinfo=UTC)


def test_counts_calls() -> None:
    limiter = RateLimiter(per_minute=10, per_day=100)
    for offset in range(5):
        limiter.acquire(BASE + timedelta(seconds=offset))
    assert limiter.snapshot()["day"] == 5


def test_minute_window_rolls_forward() -> None:
    limiter = RateLimiter(per_minute=2, per_day=100)
    limiter.acquire(BASE)
    limiter.acquire(BASE)
    with pytest.raises(RateLimitExceeded, match="per-minute"):
        limiter.acquire(BASE)
    limiter.acquire(BASE + timedelta(seconds=61))
    assert limiter.snapshot()["minute"] == 1


def test_daily_limit_stops_the_call() -> None:
    limiter = RateLimiter(per_minute=1000, per_day=3)
    for _ in range(3):
        limiter.acquire(BASE)
    with pytest.raises(RateLimitExceeded, match="daily"):
        limiter.acquire(BASE)


def test_day_rollover_resets_the_counter() -> None:
    limiter = RateLimiter(per_minute=1000, per_day=2)
    limiter.acquire(BASE)
    limiter.acquire(BASE)
    limiter.acquire(BASE + timedelta(days=1))
    assert limiter.snapshot()["day"] == 1


def test_warning_fires_once_at_eighty_percent() -> None:
    limiter = RateLimiter(per_minute=1000, per_day=10, warn_at=0.8)
    for _ in range(8):
        limiter.acquire(BASE)
    assert limiter.snapshot()["warned"] == 1
