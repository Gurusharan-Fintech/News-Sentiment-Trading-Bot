"""Main Index Agent: stateful approval for one index.

The index agent approves a fully specified proposal, or reduces it. It can
never increase size. SENSEX is shadow: it runs the same code and records a
rejection with `SHADOW_INDEX`, so the group is present without an invented
position.

What this module does not do: it does not classify, clear portfolio limits or
call a broker.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from .base import BaseAgent, IndexDecision, contract_id


class IndexMainAgent(BaseAgent):
    """One stateful approval policy, instantiated once per index."""

    output_type = "IndexDecision"

    def __init__(self, name: str, index: str, *, enabled: bool, shadow: bool) -> None:
        super().__init__(name, model_id="index-policy-1")
        self.index = index
        self.enabled = enabled
        self.shadow = shadow
        self.approvals = 0
        self.rejections = 0

    @property
    def contract_class(self) -> type[IndexDecision]:
        return IndexDecision

    def compute(self, inputs: dict[str, Any], created_at: datetime) -> IndexDecision:
        proposal = inputs["proposal"]
        book = inputs["book_context"]
        reason_codes: list[str] = []
        lots = int(proposal["lots"])
        final_size = 0

        if self.shadow:
            reason_codes.append("SHADOW_INDEX")
        elif not self.enabled:
            reason_codes.append("INDEX_DISABLED")
        elif lots <= 0 or proposal["instrument"] == "NONE":
            reason_codes.append("NO_PROPOSAL")
        else:
            remaining_positions = max(0, int(book["max_positions"]) - int(book["open_positions"]))
            remaining_trades = max(0, int(book["max_trades"]) - int(book["daily_trades"]))
            multiplier = min(1.0, max(0.0, float(book.get("risk_multiplier", 1.0))))
            final_size = min(
                lots,
                remaining_positions,
                remaining_trades,
                int(lots * multiplier),
            )
            if final_size <= 0:
                reason_codes.append("BOOK_LIMIT")

        verdict = "reject"
        if not reason_codes:
            verdict = "modify" if final_size < lots else "approve"
        return IndexDecision(
            proposal_id=contract_id(proposal),
            verdict=verdict,
            final_size=final_size,
            reason_codes=tuple(sorted(reason_codes)),
            book_context=dict(book),
            created_at=created_at,
        )

    def record(self, decision: IndexDecision) -> None:
        """Update local counters after a decision has been stored."""
        if decision.verdict == "reject":
            self.rejections += 1
        else:
            self.approvals += 1


__all__ = ["IndexMainAgent"]
