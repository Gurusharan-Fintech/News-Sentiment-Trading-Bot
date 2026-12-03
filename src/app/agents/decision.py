"""Decision Agent: deterministic thresholds and one RSI veto.

The contract keeps the architecture's `technical_context` with rsi, vwap and
atr fields. Stage 5 reads only rsi. The other two are recorded as None because
adding an indicator as a gate is explicitly out of scope.

What this module does not do: it does not classify, size or place an order.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from .base import BaseAgent, OpportunityDecision

MIN_INTENSITY = 0.25
MIN_PURITY = 0.6
MIN_CONVICTION = 0.15
THIN_EVIDENCE_N = 5
RSI_OVERBOUGHT = 78.0
RSI_OVERSOLD = 22.0


class DecisionAgent(BaseAgent):
    """Apply the gates in a fixed order and fail closed."""

    output_type = "OpportunityDecision"

    def __init__(self, name: str) -> None:
        super().__init__(name, model_id="decision-rules-1")

    @property
    def contract_class(self) -> type[OpportunityDecision]:
        return OpportunityDecision

    def compute(self, inputs: dict[str, Any], created_at: datetime) -> OpportunityDecision:
        cluster = inputs["cluster"]
        risk = inputs["risk"]
        signals = inputs["signals"]
        rsi = float(inputs["rsi"])
        max_age = float(inputs["max_signal_age_s"])

        net = sum(
            int(item["direction"]) * float(item["confidence"]) * float(item["weight"])
            for item in signals
        )
        direction = (net > 0) - (net < 0)
        conviction = round(
            float(cluster["purity"]) * float(cluster["intensity"]) * float(risk["size_multiplier"]),
            4,
        )

        passed: list[str] = []
        failed: list[str] = []

        def gate(name: str, ok: bool) -> None:
            (passed if ok else failed).append(name)

        gate("RISK_CLEAR", str(risk["verdict"]) != "block")
        gate("NOT_THIN", int(cluster["breadth"]) >= THIN_EVIDENCE_N)
        gate("MIN_INTENSITY", float(cluster["intensity"]) >= MIN_INTENSITY)
        gate("MIN_PURITY", float(cluster["purity"]) >= MIN_PURITY)
        gate("MIN_CONVICTION", conviction >= MIN_CONVICTION)
        if float(cluster["centroid_age_s"]) > max_age:
            failed.append("STALE_SIGNAL")
        else:
            passed.append("FRESH_SIGNAL")
        rsi_veto = (direction > 0 and rsi > RSI_OVERBOUGHT) or (
            direction < 0 and rsi < RSI_OVERSOLD
        )
        gate("RSI_VETO", not rsi_veto)

        if "RISK_CLEAR" in failed:
            failed.append("RISK_BLOCK")

        return OpportunityDecision(
            cluster_id=str(inputs["cluster_id"]),
            proceed=not failed,
            conviction=conviction,
            gates_passed=tuple(sorted(passed)),
            gates_failed=tuple(sorted(set(failed))),
            technical_context={"rsi": rsi, "vwap": None, "atr": None},
            created_at=created_at,
        )


__all__ = ["DecisionAgent"]
