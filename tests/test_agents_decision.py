"""Decision gates: thresholds, RSI veto only, and stale rejection."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest

from app.agents.decision import DecisionAgent

NOW = datetime(2026, 12, 3, 8, 0, tzinfo=UTC)


def _inputs(**overrides: Any) -> dict[str, Any]:
    cluster = {
        "purity": 1.0,
        "intensity": 0.6,
        "breadth": 5,
        "centroid_age_s": 30.0,
    }
    risk = {"verdict": "pass", "size_multiplier": 1.0}
    signals = [
        {"direction": 1, "confidence": 0.6, "weight": 1.0} for _ in range(5)
    ]
    data = {
        "cluster_id": "c1",
        "cluster": cluster,
        "risk": risk,
        "signals": signals,
        "rsi": 50.0,
        "max_signal_age_s": 120,
    }
    data.update(overrides)
    return data


def test_clean_cluster_proceeds() -> None:
    decision = DecisionAgent("nifty.decision").compute(_inputs(), NOW)
    assert decision.proceed is True
    assert decision.gates_failed == ()
    assert decision.technical_context == {"rsi": 50.0, "vwap": None, "atr": None}
    assert decision.conviction == pytest.approx(0.6)


def test_risk_block_is_not_overridden() -> None:
    data = _inputs(risk={"verdict": "block", "size_multiplier": 0.0})
    decision = DecisionAgent("nifty.decision").compute(data, NOW)
    assert decision.proceed is False
    assert "RISK_BLOCK" in decision.gates_failed


def test_thin_evidence_fails_the_gate() -> None:
    data = _inputs(cluster={"purity": 1.0, "intensity": 0.6, "breadth": 1,
                            "centroid_age_s": 30.0})
    decision = DecisionAgent("nifty.decision").compute(data, NOW)
    assert "NOT_THIN" in decision.gates_failed


@pytest.mark.parametrize(
    "direction,rsi",
    [(1, 85.0), (-1, 15.0)],
    ids=["long_above_78", "short_below_22"],
)
def test_rsi_is_the_only_technical_veto(direction: int, rsi: float) -> None:
    data = _inputs(
        rsi=rsi,
        signals=[{"direction": direction, "confidence": 0.6, "weight": 1.0} for _ in range(5)],
    )
    decision = DecisionAgent("nifty.decision").compute(data, NOW)
    assert "RSI_VETO" in decision.gates_failed
    assert decision.technical_context["vwap"] is None
    assert decision.technical_context["atr"] is None


def test_frozen_clock_stale_signal_has_the_exact_reason_code() -> None:
    data = _inputs(cluster={"purity": 1.0, "intensity": 0.6, "breadth": 5,
                            "centroid_age_s": 121.0})
    decision = DecisionAgent("nifty.decision").compute(data, NOW)
    assert "STALE_SIGNAL" in decision.gates_failed
    assert decision.proceed is False
