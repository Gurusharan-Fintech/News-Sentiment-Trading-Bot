"""Mechanical risk analysis: eight checks, one verdict, no model.

A risk agent asked to "assess risk" in prose produces a paragraph that agrees
with whoever spoke last. This one enumerates the eight failure conditions from
AGENT-ARCHITECTURE.md section 3. Six are hard blocks, two are flags with a
down-only size reduction. `STALE_SIGNAL` is a block.

What this module does not do: it does not decide direction, size an option or
call a broker.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from .base import BaseAgent, RiskAssessment, RiskCheck

HARD_BLOCKS = frozenset(
    {
        "conflicting_codes",
        "metadata_integrity",
        "regime_conflict",
        "correlation_conflict",
        "signal_decay",
        "liquidity_preview",
    }
)
FLAG_ONLY = frozenset({"novelty", "source_quality"})


class RiskAgent(BaseAgent):
    """The eight boolean checks and the hard veto."""

    output_type = "RiskAssessment"

    def __init__(self, name: str) -> None:
        super().__init__(name, model_id="risk-rules-1")

    @property
    def contract_class(self) -> type[RiskAssessment]:
        return RiskAssessment

    def compute(self, inputs: dict[str, Any], created_at: datetime) -> RiskAssessment:
        cluster = inputs["cluster"]
        context = inputs["context"]
        max_age = float(context["max_signal_age_s"])
        values: dict[str, tuple[bool, str]] = {
            "conflicting_codes": (
                not bool(context["conflicting_codes"]),
                "CONFLICTING_CODES",
            ),
            "novelty": (
                float(context["novelty_weight_share"]) <= 0.5,
                "NOVELTY_HIGH",
            ),
            "metadata_integrity": (
                int(context["metadata_unresolved"]) == 0,
                "METADATA_UNRESOLVED",
            ),
            "source_quality": (
                float(context["source_quality"]) >= 0.6,
                "SOURCE_QUALITY_LOW",
            ),
            "regime_conflict": (
                not bool(context["regime_conflict"]),
                "REGIME_CONFLICT",
            ),
            "correlation_conflict": (
                not bool(context["correlation_conflict"]),
                "CORRELATION_CONFLICT",
            ),
            "signal_decay": (
                float(cluster["centroid_age_s"]) <= max_age,
                "STALE_SIGNAL",
            ),
            "liquidity_preview": (
                bool(context["liquidity_preview"]),
                "LIQUIDITY_FAIL",
            ),
        }
        checks = tuple(
            RiskCheck(name=name, passed=passed, reason_code="OK" if passed else code)
            for name, (passed, code) in values.items()
        )
        failed = [check for check in checks if not check.passed]
        if any(check.name in HARD_BLOCKS for check in failed):
            verdict = "block"
            size_multiplier = 0.0
        elif failed:
            verdict = "flag"
            size_multiplier = 0.5
        else:
            verdict = "pass"
            size_multiplier = 1.0
        reason_codes = tuple(
            sorted(check.reason_code for check in failed)
        )
        return RiskAssessment(
            cluster_id=str(inputs["cluster_id"]),
            verdict=verdict,
            checks=checks,
            reason_codes=reason_codes,
            size_multiplier=min(1.0, max(0.0, size_multiplier)),
            created_at=created_at,
        )


__all__ = ["FLAG_ONLY", "HARD_BLOCKS", "RiskAgent"]
