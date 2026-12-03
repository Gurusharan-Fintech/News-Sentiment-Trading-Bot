"""BANKNIFTY configuration and monthly option-chain fixture adapter.

`config/indices.toml [indices.banknifty]` is the source of truth. The adapter
validates the verified BANKNIFTY contract before it builds a chain. Wrong RIC,
wrong chain, wrong lot size or any weekly expiry fails loudly. No NIFTY value is
borrowed.

The monthly expiry is the last Tuesday of the month. That rule is recorded in
`docs/ARCHITECTURE.md` section 6.1 and confirmed from the NSE bhavcopy of
1 December 2026, which listed BANKNIFTY monthly expiries only. This module does
not guess an expiry from market folklore.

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

BANKNIFTY_RIC = ".NSEBANK"
BANKNIFTY_CHAIN = "0#.NSEBANK"
BANKNIFTY_LOT = 30
BANKNIFTY_WEEKLY = "none"
MONTHLY_EXPIRY_RULE = "last Tuesday"
MONTHLY_EXPIRY_WEEKDAY = 1
CHAIN_SOURCE_LABEL = "fixture"
STRIKE = 63000.0
CE_DELTA = 0.52
PE_DELTA = -0.48
CE_PREMIUM = 250.0
PE_PREMIUM = 240.0
SPREAD = 2.0


class BankniftyConfigError(ValueError):
    """BANKNIFTY config does not match the verified monthly contract."""


def validate_banknifty_config(config: Any) -> Any:
    """Return the BANKNIFTY spec or raise. No other index is read."""
    spec = config.indices["banknifty"]
    if spec.ric != BANKNIFTY_RIC:
        raise BankniftyConfigError(f"BANKNIFTY RIC must be {BANKNIFTY_RIC}, got {spec.ric!r}")
    if spec.chain != BANKNIFTY_CHAIN:
        raise BankniftyConfigError(
            f"BANKNIFTY chain must be {BANKNIFTY_CHAIN}, got {spec.chain!r}"
        )
    if int(spec.lot_size) != BANKNIFTY_LOT:
        raise BankniftyConfigError(f"BANKNIFTY lot must be {BANKNIFTY_LOT}, got {spec.lot_size}")
    if spec.weekly != BANKNIFTY_WEEKLY:
        raise BankniftyConfigError(
            f"BANKNIFTY must be monthly only, got weekly={spec.weekly!r}"
        )
    return spec


def monthly_expiry(trade_date: date) -> date:
    """The last Tuesday of the trade month, from the recorded exchange rule."""
    last_day = calendar.monthrange(trade_date.year, trade_date.month)[1]
    month_end = date(trade_date.year, trade_date.month, last_day)
    return month_end - timedelta(days=(month_end.weekday() - MONTHLY_EXPIRY_WEEKDAY) % 7)


@dataclass(frozen=True)
class BankniftyChainAdapter:
    """Build a labelled BANKNIFTY monthly chain fixture from validated config."""

    config: Any

    def __post_init__(self) -> None:
        validate_banknifty_config(self.config)

    def chain(self, trade_date: date) -> ChainFixture:
        """A two-strike fixture with the configured lot and monthly expiry."""
        spec = validate_banknifty_config(self.config)
        lot = int(spec.lot_size)
        expiry = monthly_expiry(trade_date).isoformat()
        return ChainFixture(
            index="banknifty",
            quotes=(
                OptionQuote(
                    "BANKNIFTY-CE-63000", expiry, STRIKE, "CE", CE_DELTA,
                    CE_PREMIUM, CE_PREMIUM - SPREAD / 2, CE_PREMIUM + SPREAD / 2, lot,
                ),
                OptionQuote(
                    "BANKNIFTY-PE-63000", expiry, STRIKE, "PE", PE_DELTA,
                    PE_PREMIUM, PE_PREMIUM - SPREAD / 2, PE_PREMIUM + SPREAD / 2, lot,
                ),
            ),
        )

    def context(self, trade_date: date) -> dict[str, Any]:
        """The chain provenance stored with every BANKNIFTY context and explanation."""
        spec = validate_banknifty_config(self.config)
        chain = self.chain(trade_date)
        return {
            "source_label": CHAIN_SOURCE_LABEL,
            "index": "banknifty",
            "ric": spec.ric,
            "chain": spec.chain,
            "lot_size": int(spec.lot_size),
            "weekly_expiry": spec.weekly,
            "monthly_expiry_rule": MONTHLY_EXPIRY_RULE,
            "expiry": chain.quotes[0].expiry,
            "liquidity_ok": all(quote.liquidity_ok for quote in chain.quotes),
        }


__all__ = [
    "BANKNIFTY_CHAIN",
    "BANKNIFTY_LOT",
    "BANKNIFTY_RIC",
    "BANKNIFTY_WEEKLY",
    "CHAIN_SOURCE_LABEL",
    "MONTHLY_EXPIRY_RULE",
    "BankniftyChainAdapter",
    "BankniftyConfigError",
    "monthly_expiry",
    "validate_banknifty_config",
]
