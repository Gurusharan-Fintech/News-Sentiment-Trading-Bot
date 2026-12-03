"""NIFTY-specific configuration and option-chain fixture adapter.

`config/indices.toml [indices.nifty]` is the source of truth. The adapter
validates the verified NIFTY contract before it builds a chain, so a wrong RIC,
a wrong lot size or a wrong weekly expiry fails loudly instead of leaking into
another index. Constituent weights are not here; they come from Stage 4 stored
data through the enrichment module.

The chain is a labelled fixture. No broker, live quote or market-data call
exists in this module.

What this module does not do: it does not enrich news, decide, size a live trade
or place an order.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from ..agents.calculation import ChainFixture, OptionQuote

NIFTY_RIC = ".NSEI"
NIFTY_CHAIN = "0#.NSEI"
NIFTY_LOT = 65
NIFTY_WEEKLY = "Tuesday"
NIFTY_WEEKDAY = 1
CHAIN_SOURCE_LABEL = "fixture"
STRIKE = 24000.0
CE_DELTA = 0.55
PE_DELTA = -0.45
CE_PREMIUM = 120.0
PE_PREMIUM = 110.0
SPREAD = 1.0


class NiftyConfigError(ValueError):
    """NIFTY config does not match the verified contract."""


def validate_nifty_config(config: Any) -> Any:
    """Return the NIFTY spec or raise. No other index is read."""
    spec = config.indices["nifty"]
    if spec.ric != NIFTY_RIC:
        raise NiftyConfigError(f"NIFTY RIC must be {NIFTY_RIC}, got {spec.ric!r}")
    if spec.chain != NIFTY_CHAIN:
        raise NiftyConfigError(f"NIFTY chain must be {NIFTY_CHAIN}, got {spec.chain!r}")
    if int(spec.lot_size) != NIFTY_LOT:
        raise NiftyConfigError(f"NIFTY lot must be {NIFTY_LOT}, got {spec.lot_size}")
    if spec.weekly != NIFTY_WEEKLY:
        raise NiftyConfigError(f"NIFTY weekly expiry must be {NIFTY_WEEKLY}, got {spec.weekly!r}")
    return spec


def weekly_expiry(trade_date: date) -> date:
    """The next Tuesday on or after the trade date, computed, not hand-written."""
    return trade_date + timedelta(days=(NIFTY_WEEKDAY - trade_date.weekday()) % 7)


@dataclass(frozen=True)
class NiftyChainAdapter:
    """Build a labelled NIFTY chain fixture from validated config."""

    config: Any

    def __post_init__(self) -> None:
        validate_nifty_config(self.config)

    def chain(self, trade_date: date) -> ChainFixture:
        """A two-strike fixture with the configured lot and Tuesday expiry."""
        spec = validate_nifty_config(self.config)
        lot = int(spec.lot_size)
        expiry = weekly_expiry(trade_date).isoformat()
        return ChainFixture(
            index="nifty",
            quotes=(
                OptionQuote(
                    "NIFTY-CE-24000", expiry, STRIKE, "CE", CE_DELTA,
                    CE_PREMIUM, CE_PREMIUM - SPREAD / 2, CE_PREMIUM + SPREAD / 2, lot,
                ),
                OptionQuote(
                    "NIFTY-PE-24000", expiry, STRIKE, "PE", PE_DELTA,
                    PE_PREMIUM, PE_PREMIUM - SPREAD / 2, PE_PREMIUM + SPREAD / 2, lot,
                ),
            ),
        )

    def context(self, trade_date: date) -> dict[str, Any]:
        """The chain provenance stored with every NIFTY context and explanation."""
        spec = validate_nifty_config(self.config)
        chain = self.chain(trade_date)
        return {
            "source_label": CHAIN_SOURCE_LABEL,
            "index": "nifty",
            "ric": spec.ric,
            "chain": spec.chain,
            "lot_size": int(spec.lot_size),
            "weekly_expiry": spec.weekly,
            "expiry": chain.quotes[0].expiry,
            "liquidity_ok": all(quote.liquidity_ok for quote in chain.quotes),
        }


__all__ = [
    "CHAIN_SOURCE_LABEL",
    "NIFTY_CHAIN",
    "NIFTY_LOT",
    "NIFTY_RIC",
    "NIFTY_WEEKLY",
    "NiftyChainAdapter",
    "NiftyConfigError",
    "validate_nifty_config",
    "weekly_expiry",
]
