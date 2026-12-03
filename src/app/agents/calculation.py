"""Position Calculation: arithmetic over an injected option chain.

No broker call exists here. The chain is a fixture supplied by the caller, and
the sizing arithmetic uses the validated risk config. A contract that fails the
liquidity or delta filter produces a zero-lot proposal, which is a veto rather
than an invented trade.

What this module does not do: it does not decide direction, approve size or
place an order.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from .base import BaseAgent, TradeProposal


@dataclass(frozen=True)
class OptionQuote:
    instrument: str
    expiry: str
    strike: float
    option_type: str
    delta: float
    premium: float
    bid: float
    ask: float
    lot_size: int
    liquidity_ok: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "instrument": self.instrument,
            "expiry": self.expiry,
            "strike": self.strike,
            "option_type": self.option_type,
            "delta": self.delta,
            "premium": self.premium,
            "bid": self.bid,
            "ask": self.ask,
            "lot_size": self.lot_size,
            "liquidity_ok": self.liquidity_ok,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> OptionQuote:
        return cls(
            instrument=str(data["instrument"]),
            expiry=str(data["expiry"]),
            strike=float(data["strike"]),
            option_type=str(data["option_type"]),
            delta=float(data["delta"]),
            premium=float(data["premium"]),
            bid=float(data["bid"]),
            ask=float(data["ask"]),
            lot_size=int(data["lot_size"]),
            liquidity_ok=bool(data["liquidity_ok"]),
        )


@dataclass(frozen=True)
class ChainFixture:
    index: str
    quotes: tuple[OptionQuote, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "index": self.index,
            "quotes": [quote.to_dict() for quote in self.quotes],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ChainFixture:
        return cls(
            index=str(data["index"]),
            quotes=tuple(OptionQuote.from_dict(item) for item in data["quotes"]),
        )


class CalculationAgent(BaseAgent):
    """Select one contract and compute a complete dry-run proposal."""

    output_type = "TradeProposal"

    def __init__(self, name: str) -> None:
        super().__init__(name, model_id="calculation-arithmetic-1")

    @property
    def contract_class(self) -> type[TradeProposal]:
        return TradeProposal

    def compute(self, inputs: dict[str, Any], created_at: datetime) -> TradeProposal:
        decision = inputs["decision"]
        risk = inputs["risk"]
        chain = ChainFixture.from_dict(inputs["chain"])
        config = inputs["config"]
        index = str(chain.index)
        cluster_id = str(decision["cluster_id"])
        time_stop = int(config["stops"]["time_stop_min"])
        target_delta = 0.5

        signals = inputs["signals"]
        net = sum(
            int(item["direction"]) * float(item["confidence"]) * float(item["weight"])
            for item in signals
        )
        direction = (net > 0) - (net < 0)
        if direction < 0:
            target_delta = -0.5

        def empty() -> TradeProposal:
            return TradeProposal(
                cluster_id=cluster_id,
                index=index,
                instrument="NONE",
                expiry="",
                strike=0.0,
                option_type="NONE",
                delta_target=target_delta,
                lots=0,
                premium_outlay=0.0,
                stop_level=0.0,
                target_level=0.0,
                time_stop_min=time_stop,
                expected_slippage=0.0,
                created_at=created_at,
            )

        if not decision["proceed"] or str(risk["verdict"]) == "block":
            return empty()

        max_spread = float(config.get("max_spread_pct", 0.15))
        candidates = []
        for quote in chain.quotes:
            if not quote.liquidity_ok or quote.premium <= 0:
                continue
            spread = (quote.ask - quote.bid) / quote.premium
            if spread < 0 or spread > max_spread:
                continue
            distance = abs(quote.delta - target_delta)
            candidates.append((distance, quote, spread))
        if not candidates:
            return empty()

        _, quote, spread = min(candidates, key=lambda item: (item[0], item[1].instrument))
        limits = config["limits"]
        stops = config["stops"]
        risk_budget = (
            float(limits["capital_inr"])
            * float(limits["risk_per_trade_pct"])
            / 100
            * min(1.0, max(0.0, float(risk["size_multiplier"])))
        )
        per_lot = quote.premium * quote.lot_size
        lots = math.floor(risk_budget / per_lot) if per_lot else 0
        lots = min(lots, int(limits["max_concurrent_positions"]))
        if lots <= 0:
            return empty()

        return TradeProposal(
            cluster_id=cluster_id,
            index=index,
            instrument=quote.instrument,
            expiry=quote.expiry,
            strike=quote.strike,
            option_type=quote.option_type,
            delta_target=quote.delta,
            lots=lots,
            premium_outlay=round(quote.premium * quote.lot_size * lots, 2),
            stop_level=round(quote.premium * (1 - float(stops["premium_stop_pct"]) / 100), 4),
            target_level=round(quote.premium * (1 + float(stops["target_pct"]) / 100), 4),
            time_stop_min=time_stop,
            expected_slippage=round(spread, 4),
            created_at=created_at,
        )


__all__ = ["CalculationAgent", "ChainFixture", "OptionQuote"]
