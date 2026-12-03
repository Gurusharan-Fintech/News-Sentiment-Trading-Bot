"""Vendor call accounting.

Tracks calls per rolling minute and per UTC day, warns once at 80% of the daily
limit, and refuses the call at 100%. The point is to stop before the vendor
stops us: a silent truncation looks like a quiet news day, and a quiet news day
is a trading decision.

What this module does not do: it does not queue, retry or smooth. A refused call
is refused, and the caller decides what that means.

Limits are the verified ones in `rules.md` 4: about 5 requests per second and
10,000 per day.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from datetime import date, datetime

import structlog

from .clock import now_utc

log = structlog.get_logger(__name__)


class RateLimitExceeded(RuntimeError):
    """The call would exceed a configured vendor limit."""


@dataclass
class RateLimiter:
    """Rolling-minute and per-day counters for one vendor."""

    per_minute: int = 300
    per_day: int = 10_000
    warn_at: float = 0.8
    _minute: deque[float] = field(default_factory=deque, repr=False)
    _day: date | None = field(default=None, repr=False)
    _day_count: int = field(default=0, repr=False)
    _warned: bool = field(default=False, repr=False)

    def _roll(self, moment: datetime) -> None:
        cutoff = moment.timestamp() - 60.0
        while self._minute and self._minute[0] < cutoff:
            self._minute.popleft()
        today = moment.date()
        if self._day != today:
            self._day = today
            self._day_count = 0
            self._warned = False

    def acquire(self, moment: datetime | None = None) -> None:
        """Count one call, or raise RateLimitExceeded if it would break a limit."""
        when = moment if moment is not None else now_utc()
        self._roll(when)

        if self._day_count >= self.per_day:
            raise RateLimitExceeded(
                f"daily limit reached: {self._day_count}/{self.per_day} calls on {self._day}"
            )
        if len(self._minute) >= self.per_minute:
            raise RateLimitExceeded(
                f"per-minute limit reached: {len(self._minute)}/{self.per_minute} in the last 60s"
            )

        self._minute.append(when.timestamp())
        self._day_count += 1

        threshold = int(self.per_day * self.warn_at)
        if not self._warned and self._day_count >= threshold:
            self._warned = True
            log.warning(
                "ratelimit.warning",
                used=self._day_count,
                limit=self.per_day,
                percent=round(100 * self._day_count / self.per_day, 1),
            )

    def snapshot(self) -> dict[str, int]:
        """Current counters, for a status line or a test assertion."""
        return {
            "minute": len(self._minute),
            "day": self._day_count,
            "per_minute": self.per_minute,
            "per_day": self.per_day,
            "warned": int(self._warned),
        }
