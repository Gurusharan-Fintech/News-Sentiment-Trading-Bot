"""Time. One zone in, one zone out, and no local time anywhere.

All internal instants are UTC. Market times are IST wall-clock constants from
`config/base.toml`, combined with a trade date *in IST* and converted to UTC at
load. The machine's own timezone is never read, so a Windows clock set to UTC+8,
or flipped to another zone by a VPN, cannot move a market instant. Windows stores
time as UTC internally, and a zone change does not move that instant; code that
converts explicitly is immune to it.

What this module does not do: it does not schedule, sleep, or retry. It does not
know about trading sessions beyond the four times in the config.

Every function rejects naive datetimes. There is no "assume local" fallback,
because that fallback is the defect this module exists to remove.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from functools import lru_cache
from typing import Literal
from zoneinfo import ZoneInfo

from .config import MarketSection, load_config

IST = ZoneInfo("Asia/Kolkata")

MarketKey = Literal["open", "last_entry", "square_off", "close"]
MARKET_KEYS: tuple[MarketKey, ...] = ("open", "last_entry", "square_off", "close")


class NaiveDatetimeError(TypeError):
    """A datetime with no timezone was passed where an instant was required."""


def _require_aware(value: datetime) -> datetime:
    """Raise if `value` has no timezone. A date is not an instant."""
    if not isinstance(value, datetime):
        raise TypeError(f"expected datetime, got {type(value).__name__}")
    if value.tzinfo is None or value.tzinfo.utcoffset(value) is None:
        raise NaiveDatetimeError(
            "naive datetime rejected: pass a timezone-aware instant, never local wall-clock"
        )
    return value


def now_utc() -> datetime:
    """The current instant, always tz-aware and always UTC."""
    return datetime.now(UTC)


def to_ist(value: datetime) -> datetime:
    """Convert an instant to IST. Raises NaiveDatetimeError on naive input."""
    return _require_aware(value).astimezone(IST)


def to_utc(value: datetime) -> datetime:
    """Convert an instant to UTC. Raises NaiveDatetimeError on naive input."""
    return _require_aware(value).astimezone(UTC)


@lru_cache(maxsize=1)
def _default_market() -> MarketSection:
    """The paper market section, used when a caller does not pass one."""
    return load_config("paper").market


def market_instant(
    trade_date: date, key: MarketKey, market: MarketSection | None = None
) -> datetime:
    """The UTC instant of one market time on one trade date.

    The trade date is read as an IST calendar date: `2026-12-04` with `open`
    means 09:15 IST on 4 December, which is 03:45 UTC the same day.
    """
    if key not in MARKET_KEYS:
        raise ValueError(f"unknown market key {key!r}; expected one of {MARKET_KEYS}")
    section = market if market is not None else _default_market()
    wall_clock = getattr(section, f"{key}_time")
    return datetime.combine(trade_date, wall_clock, tzinfo=IST).astimezone(UTC)


def session_window(
    trade_date: date, market: MarketSection | None = None
) -> tuple[datetime, datetime]:
    """The (open, close) UTC instants for one trade date."""
    return (
        market_instant(trade_date, "open", market),
        market_instant(trade_date, "close", market),
    )
