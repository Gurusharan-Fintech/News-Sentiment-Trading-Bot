"""FINNIFTY configuration and monthly option-chain fixture adapter.

`config/indices.toml [indices.finnifty]` is the source of truth. The adapter
validates the verified FINNIFTY contract before it builds a chain. Wrong RIC,
wrong chain, wrong lot size or any weekly expiry fails loudly. No NIFTY or
BANKNIFTY value is borrowed.

The recorded monthly rule is last Tuesday, from `docs/ARCHITECTURE.md` section
6.1. That section also records the exchange dates 29 Dec, 25 Jan and 23 Feb from
the NSE bhavcopy of 1 December 2026. The 25 Jan 2027 date is a Monday, so it is
a holiday-shifted expiry. No general holiday rule is recorded. This adapter
uses the last-Tuesday rule only where it agrees with a documented date and
raises for a documented month where they disagree. It does not invent a rule.

The chain is a labelled fixture. No broker, live quote or market-data call
exists here.

What this module does not do: it does not enrich news, decide, apply weekly
expiry behaviour, size a live trade or place an order.
"""

from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from ..agents.calculation import ChainFixture, OptionQuote

FINNIFTY_RIC = ".NIFTYFIN"
FINNIFTY_CHAIN = "0#.NIFTYFIN"
FINNIFTY_LOT = 60
FINNIFTY_WEEKLY = "none"
MONTHLY_EXPIRY_RULE = "last Tuesday"
MONTHLY_EXPIRY_WEEKDAY = 1
RECORDED_EXPIRIES = (date(2026, 12, 29), date(2027, 1, 25), date(2027, 2, 23))
CHAIN_SOURCE_LABEL = "fixture"
STRIKE = 28500.0
CE_DELTA = 0.52
PE_DELTA = -0.48
CE_PREMIUM = 150.0
PE_PREMIUM = 140.0
SPREAD = 1.5


class FinniftyConfigError(ValueError):
    """FINNIFTY config does not match the verified monthly contract."""


class FinniftyExpiryError(ValueError):
    """A documented expiry disagrees with the recorded last-Tuesday rule."""


def validate_finnifty_config(config: Any) -> Any:
    """Return the FINNIFTY spec or raise. No other index is read."""
    spec = config.indices["finnifty"]
    if spec.ric != FINNIFTY_RIC:
        raise FinniftyConfigError(f"FINNIFTY RIC must be {FINNIFTY_RIC}, got {spec.ric!r}")
    if spec.chain != FINNIFTY_CHAIN:
        raise FinniftyConfigError(
            f"FINNIFTY chain must be {FINNIFTY_CHAIN}, got {spec.chain!r}"
        )
    if int(spec.lot_size) != FINNIFTY_LOT:
        raise FinniftyConfigError(f"FINNIFTY lot must be {FINNIFTY_LOT}, got {spec.lot_size}")
    if spec.weekly != FINNIFTY_WEEKLY:
        raise FinniftyConfigError(
            f"FINNIFTY must be monthly only, got weekly={spec.weekly!r}"
        )
    return spec


def monthly_expiry(trade_date: date) -> date:
    """Last Tuesday, guarded by the exchange dates recorded in the repo."""
    last_day = calendar.monthrange(trade_date.year, trade_date.month)[1]
    month_end = date(trade_date.year, trade_date.month, last_day)
    computed = month_end - timedelta(days=(month_end.weekday() - MONTHLY_EXPIRY_WEEKDAY) % 7)
    for documented in RECORDED_EXPIRIES:
        if (documented.year, documented.month) != (trade_date.year, trade_date.month):
            continue
        if documented != computed:
            raise FinniftyExpiryError(
                f"documented FINNIFTY expiry {documented.isoformat()} disagrees with "
                f"{MONTHLY_EXPIRY_RULE} {computed.isoformat()}; no holiday rule is recorded"
            )
        return documented
    return computed


@dataclass(frozen=True)
class FinniftyChainAdapter:
    """Build a labelled FINNIFTY monthly chain fixture from validated config."""

    config: Any

    def __post_init__(self) -> None:
        validate_finnifty_config(self.config)

    def chain(self, trade_date: date) -> ChainFixture:
        """A two-strike fixture with the configured lot and monthly expiry."""
        spec = validate_finnifty_config(self.config)
        lot = int(spec.lot_size)
        expiry = monthly_expiry(trade_date).isoformat()
        return ChainFixture(
            index="finnifty",
            quotes=(
                OptionQuote(
                    "FINNIFTY-CE-28500", expiry, STRIKE, "CE", CE_DELTA,
                    CE_PREMIUM, CE_PREMIUM - SPREAD / 2, CE_PREMIUM + SPREAD / 2, lot,
                ),
                OptionQuote(
                    "FINNIFTY-PE-28500", expiry, STRIKE, "PE", PE_DELTA,
                    PE_PREMIUM, PE_PREMIUM - SPREAD / 2, PE_PREMIUM + SPREAD / 2, lot,
                ),
            ),
        )

    def context(self, trade_date: date) -> dict[str, Any]:
        """The chain provenance stored with every FINNIFTY context and explanation."""
        spec = validate_finnifty_config(self.config)
        chain = self.chain(trade_date)
        return {
            "source_label": CHAIN_SOURCE_LABEL,
            "index": "finnifty",
            "ric": spec.ric,
            "chain": spec.chain,
            "lot_size": int(spec.lot_size),
            "weekly_expiry": spec.weekly,
            "monthly_expiry_rule": MONTHLY_EXPIRY_RULE,
            "documented_expiries": [item.isoformat() for item in RECORDED_EXPIRIES],
            "expiry": chain.quotes[0].expiry,
            "liquidity_ok": all(quote.liquidity_ok for quote in chain.quotes),
        }


__all__ = [
    "CHAIN_SOURCE_LABEL",
    "FINNIFTY_CHAIN",
    "FINNIFTY_LOT",
    "FINNIFTY_RIC",
    "FINNIFTY_WEEKLY",
    "MONTHLY_EXPIRY_RULE",
    "RECORDED_EXPIRIES",
    "FinniftyChainAdapter",
    "FinniftyConfigError",
    "FinniftyExpiryError",
    "monthly_expiry",
    "validate_finnifty_config",
]
