"""Central Main Agent, Stage 6 collapse and portfolio veto.

Central is still the required clearance gate. It now groups upstream
`IndexDecision` rows by `driver_key`, collapses same-sign duplicates into one
single-trade-size bet, rejects opposite-sign conflicts, and applies an
independent portfolio risk veto before Place Trade can run. Every reason code
is carried in the clearance context so the ledger can explain it.

What this module does not do: it does not classify, decide, size a new trade
upward, place an order, call a broker, build an LLM provider or change limits.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from ..riskbook import PortfolioRiskBook
from .base import BaseAgent, PortfolioClearance, contract_id

DEFAULT_LIMITS: dict[str, Any] = {
    "capital_inr": 1500000,
    "risk_per_trade_pct": 0.75,
    "max_premium_per_trade_pct": 2.0,
    "max_concurrent_positions": 2,
    "max_positions_per_cluster": 1,
    "max_trades_per_day": 4,
    "daily_loss_halt_pct": 1.5,
    "consecutive_loss_halt": 3,
    "consecutive_reject_halt": 2,
}


@dataclass(frozen=True)
class CollapsedProposal:
    """One proposal suppressed in favour of a survivor."""

    decision_id: str
    survivor_decision_id: str
    driver_key: str
    reason_code: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "decision_id": self.decision_id,
            "survivor_decision_id": self.survivor_decision_id,
            "driver_key": self.driver_key,
            "reason_code": self.reason_code,
        }


@dataclass(frozen=True)
class CollapseOutcome:
    """The deterministic result of collapsing all candidates."""

    survivors: tuple[str, ...]
    suppressed: tuple[CollapsedProposal, ...]
    conflicts: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "survivors": list(self.survivors),
            "suppressed": [item.to_dict() for item in self.suppressed],
            "conflicts": list(self.conflicts),
        }


def _candidate_sign(candidate: dict[str, Any]) -> int:
    """Derive a sign from explicit input, else the option type as a fixture."""
    if "sign" in candidate:
        return 1 if int(candidate["sign"]) >= 0 else -1
    option_type = str(candidate.get("proposal", {}).get("option_type", "")).upper()
    if option_type == "CE":
        return 1
    if option_type == "PE":
        return -1
    return 0


def _candidate_score(candidate: dict[str, Any]) -> float:
    """Fixture-supplied liquidity multiplied by signal sensitivity."""
    liquidity = max(0.0, float(candidate.get("liquidity", 1.0)))
    sensitivity = max(0.0, float(candidate.get("sensitivity", 1.0)))
    return liquidity * sensitivity


def _decision_id(candidate: dict[str, Any]) -> str:
    value = candidate.get("decision_id")
    return str(value) if value else contract_id(candidate["decision"])


class CentralAgent(BaseAgent):
    """Collapse correlated drivers, then veto what the book cannot accept."""

    output_type = "PortfolioClearance"

    def __init__(
        self,
        name: str = "central.central_main",
        *,
        limits: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(name, model_id="central-collapse-1")
        self.risk_book = PortfolioRiskBook(limits or DEFAULT_LIMITS)

    @property
    def contract_class(self) -> type[PortfolioClearance]:
        return PortfolioClearance

    def collapse(
        self, candidates: list[dict[str, Any]], created_at: datetime
    ) -> CollapseOutcome:
        """Return one survivor per same-sign driver and reject sign conflicts."""
        del created_at  # collapse is content-based; the timestamp is evidence only
        groups: dict[str, list[dict[str, Any]]] = {}
        for candidate in candidates:
            groups.setdefault(str(candidate.get("driver_key", "")), []).append(candidate)

        survivors: list[str] = []
        suppressed: list[CollapsedProposal] = []
        conflicts: list[str] = []

        for driver_key in sorted(groups):
            group = groups[driver_key]
            signs = {_candidate_sign(item) for item in group}
            if len(signs) > 1:
                conflicts.extend(_decision_id(item) for item in group)
                continue

            ordered = sorted(
                group,
                key=lambda item: (
                    -_candidate_score(item),
                    str(item.get("proposal", {}).get("instrument", "")),
                    _decision_id(item),
                ),
            )
            winner = ordered[0]
            winner_id = _decision_id(winner)
            survivors.append(winner_id)
            for loser in ordered[1:]:
                loser_id = _decision_id(loser)
                suppressed.append(
                    CollapsedProposal(
                        decision_id=loser_id,
                        survivor_decision_id=winner_id,
                        driver_key=driver_key,
                        reason_code=f"COLLAPSED_INTO:{winner_id}",
                    )
                )

        return CollapseOutcome(
            survivors=tuple(survivors),
            suppressed=tuple(suppressed),
            conflicts=tuple(conflicts),
        )

    @staticmethod
    def _outcome_from_inputs(
        inputs: dict[str, Any], created_at: datetime
    ) -> CollapseOutcome:
        value = inputs.get("collapse")
        if isinstance(value, CollapseOutcome):
            return value
        if isinstance(value, dict):
            return CollapseOutcome(
                survivors=tuple(str(item) for item in value.get("survivors", [])),
                suppressed=tuple(
                    CollapsedProposal(
                        decision_id=str(item["decision_id"]),
                        survivor_decision_id=str(item["survivor_decision_id"]),
                        driver_key=str(item.get("driver_key", "")),
                        reason_code=str(item.get("reason_code", "")),
                    )
                    for item in value.get("suppressed", [])
                ),
                conflicts=tuple(str(item) for item in value.get("conflicts", [])),
            )
        return CollapseOutcome((), (), ())

    def compute(self, inputs: dict[str, Any], created_at: datetime) -> PortfolioClearance:
        decision = inputs["decision"]
        proposal = inputs["proposal"]
        context = dict(inputs["portfolio_context"])
        decision_id = contract_id(decision)
        outcome = self._outcome_from_inputs(inputs, created_at)
        reasons: list[str] = []
        collapse_with: tuple[str, ...] = ()

        if decision_id in outcome.conflicts:
            reasons.append("COLLAPSE_CONFLICT")
        suppressed = next(
            (item for item in outcome.suppressed if item.decision_id == decision_id), None
        )
        if suppressed is not None:
            reasons.append(suppressed.reason_code)
            collapse_with = (suppressed.survivor_decision_id,)
        elif decision_id in outcome.survivors:
            collapse_with = tuple(
                item.decision_id
                for item in outcome.suppressed
                if item.survivor_decision_id == decision_id
            )

        risk = self.risk_book.check(
            decision=decision,
            proposal=proposal,
            portfolio_context=context,
            collapse_size=1,
        )
        reasons.extend(risk.reason_codes)
        unique_reasons = tuple(sorted(set(reasons)))
        cleared = decision_id in outcome.survivors and risk.cleared
        if not outcome.survivors and not outcome.conflicts and not outcome.suppressed:
            cleared = risk.cleared

        context["veto_reason_codes"] = list(unique_reasons)
        context["collapse_with"] = list(collapse_with)
        context["driver_key"] = str(inputs.get("driver_key", ""))

        return PortfolioClearance(
            decision_id=decision_id,
            cleared=cleared,
            resize_factor=round(min(1.0, max(0.0, risk.size_multiplier)), 4),
            collapse_with=collapse_with,
            portfolio_context=context,
            created_at=created_at,
        )


__all__ = [
    "DEFAULT_LIMITS",
    "CentralAgent",
    "CollapseOutcome",
    "CollapsedProposal",
]
