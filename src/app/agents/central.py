"""Central Main Agent, Stage 5 clearance gate only.

The full design gives central collapse and a performance ledger. Both are Stage
6. This implementation clears or blocks one index decision against portfolio
state, resizes only downward, and records an empty `collapse_with` so the
contract is present without pretending the Stage 6 work exists.

What this module does not do: it does not collapse correlated drivers, keep a
ledger, classify or call a broker.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from .base import BaseAgent, PortfolioClearance, contract_id


class CentralAgent(BaseAgent):
    """The required clearance gate. Default answer is NO_TRADE."""

    output_type = "PortfolioClearance"

    def __init__(self, name: str = "central.central_main") -> None:
        super().__init__(name, model_id="central-clearance-1")

    @property
    def contract_class(self) -> type[PortfolioClearance]:
        return PortfolioClearance

    def compute(self, inputs: dict[str, Any], created_at: datetime) -> PortfolioClearance:
        decision = inputs["decision"]
        proposal = inputs["proposal"]
        context = inputs["portfolio_context"]
        reasons: list[str] = []

        if str(decision["verdict"]) == "reject" or int(decision["final_size"]) <= 0:
            reasons.append("INDEX_REJECT")
        if context.get("halted") or not context.get("entries_allowed", False):
            reasons.append("NO_TRADE")
        if str(context.get("state", "NO_TRADE")) == "RECOVERY":
            reasons.append("RECOVERY_BLOCK")
        if not context.get("flat", False):
            reasons.append("NOT_FLAT")
        if float(context.get("daily_loss_pct", 0.0)) >= float(
            context.get("daily_loss_halt_pct", 100.0)
        ):
            reasons.append("DAILY_LOSS_HALT")
        if int(context.get("open_positions", 0)) >= int(context.get("max_positions", 1)):
            reasons.append("MAX_POSITIONS")

        proposal_lots = int(proposal["lots"])
        resize = (
            min(1.0, max(0.0, int(decision["final_size"]) / proposal_lots))
            if proposal_lots
            else 0.0
        )
        cleared = not reasons and resize > 0
        return PortfolioClearance(
            decision_id=contract_id(decision),
            cleared=cleared,
            resize_factor=round(min(1.0, resize), 4),
            collapse_with=(),
            portfolio_context=dict(context),
            created_at=created_at,
        )


__all__ = ["CentralAgent"]
