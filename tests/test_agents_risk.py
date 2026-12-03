"""Every mechanical risk check, including the hard veto paths."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest

from app.agents.risk import FLAG_ONLY, HARD_BLOCKS, RiskAgent

NOW = datetime(2026, 12, 3, 8, 0, tzinfo=UTC)


def _inputs(override: dict[str, Any] | None = None) -> dict[str, Any]:
    context = {
        "conflicting_codes": False,
        "novelty_weight_share": 0.0,
        "metadata_unresolved": 0,
        "source_quality": 1.0,
        "regime_conflict": False,
        "correlation_conflict": False,
        "liquidity_preview": True,
        "max_signal_age_s": 120,
    }
    context.update(override or {})
    return {
        "cluster_id": "c1",
        "cluster": {"centroid_age_s": 30.0},
        "context": context,
    }


FAILURES = {
    "conflicting_codes": {"conflicting_codes": True},
    "novelty": {"novelty_weight_share": 0.8},
    "metadata_integrity": {"metadata_unresolved": 1},
    "source_quality": {"source_quality": 0.2},
    "regime_conflict": {"regime_conflict": True},
    "correlation_conflict": {"correlation_conflict": True},
    "signal_decay": {"max_signal_age_s": 10},
    "liquidity_preview": {"liquidity_preview": False},
}
REASON = {
    "conflicting_codes": "CONFLICTING_CODES",
    "novelty": "NOVELTY_HIGH",
    "metadata_integrity": "METADATA_UNRESOLVED",
    "source_quality": "SOURCE_QUALITY_LOW",
    "regime_conflict": "REGIME_CONFLICT",
    "correlation_conflict": "CORRELATION_CONFLICT",
    "signal_decay": "STALE_SIGNAL",
    "liquidity_preview": "LIQUIDITY_FAIL",
}


def test_risk_has_eight_checks_and_passes_a_clean_cluster() -> None:
    assessment = RiskAgent("nifty.risk_analysis").compute(_inputs(), NOW)
    assert len(assessment.checks) == 8
    assert assessment.verdict == "pass"
    assert assessment.size_multiplier == 1.0
    assert assessment.reason_codes == ()


@pytest.mark.parametrize("name", sorted(FAILURES))
def test_every_risk_check_can_fail_with_its_reason_code(name: str) -> None:
    assessment = RiskAgent("nifty.risk_analysis").compute(_inputs(FAILURES[name]), NOW)
    check = next(item for item in assessment.checks if item.name == name)
    assert check.passed is False
    assert check.reason_code == REASON[name]
    assert REASON[name] in assessment.reason_codes
    if name in HARD_BLOCKS:
        assert assessment.verdict == "block"
        assert assessment.size_multiplier == 0.0
    else:
        assert name in FLAG_ONLY
        assert assessment.verdict == "flag"
        assert assessment.size_multiplier <= 1.0


def test_size_multiplier_never_exceeds_one() -> None:
    inputs = _inputs({"max_signal_age_s": 120})
    assessment = RiskAgent("nifty.risk_analysis").compute(inputs, NOW)
    assert assessment.size_multiplier <= 1.0
