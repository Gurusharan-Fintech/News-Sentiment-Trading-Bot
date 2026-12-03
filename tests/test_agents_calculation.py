"""Position Calculation arithmetic over an injected chain fixture."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from app.agents.calculation import CalculationAgent, ChainFixture, OptionQuote

NOW = datetime(2026, 12, 3, 8, 0, tzinfo=UTC)

CONFIG = {
    "limits": {
        "capital_inr": 1500000,
        "risk_per_trade_pct": 0.75,
        "max_concurrent_positions": 2,
        "max_trades_per_day": 4,
    },
    "stops": {"time_stop_min": 90, "premium_stop_pct": 35.0, "target_pct": 70.0},
    "max_spread_pct": 0.15,
}


def _chain(liquid: bool = True) -> dict[str, Any]:
    return ChainFixture(
        "nifty",
        (
            OptionQuote("NIFTY-CE-24000", "2026-12-10", 24000.0, "CE", 0.55,
                        120.0, 119.5, 120.5, 65, liquid),
            OptionQuote("NIFTY-PE-24000", "2026-12-10", 24000.0, "PE", -0.45,
                        110.0, 109.5, 110.5, 65, liquid),
        ),
    ).to_dict()


def _inputs(**overrides: Any) -> dict[str, Any]:
    data = {
        "decision": {"cluster_id": "c1", "proceed": True},
        "risk": {"verdict": "pass", "size_multiplier": 1.0},
        "signals": [{"direction": 1, "confidence": 0.6, "weight": 1.0} for _ in range(5)],
        "chain": _chain(),
        "config": CONFIG,
    }
    data.update(overrides)
    return data


def test_position_calculation_returns_a_complete_proposal() -> None:
    proposal = CalculationAgent("nifty.position_calculation").compute(_inputs(), NOW)
    assert proposal.instrument == "NIFTY-CE-24000"
    assert proposal.option_type == "CE"
    assert proposal.lots == 1
    assert proposal.premium_outlay == 7800.0
    assert proposal.stop_level == 78.0
    assert proposal.target_level == 204.0
    assert proposal.time_stop_min == 90
    assert proposal.created_at == NOW


def test_short_signal_selects_the_put() -> None:
    data = _inputs(
        signals=[{"direction": -1, "confidence": 0.6, "weight": 1.0} for _ in range(5)]
    )
    proposal = CalculationAgent("nifty.position_calculation").compute(data, NOW)
    assert proposal.option_type == "PE"
    assert proposal.delta_target == -0.45


def test_no_qualifying_contract_is_a_zero_lot_veto() -> None:
    data = _inputs(chain=_chain(liquid=False))
    proposal = CalculationAgent("nifty.position_calculation").compute(data, NOW)
    assert proposal.instrument == "NONE"
    assert proposal.lots == 0


def test_risk_multiplier_can_only_reduce_lots() -> None:
    data = _inputs(risk={"verdict": "flag", "size_multiplier": 0.5})
    proposal = CalculationAgent("nifty.position_calculation").compute(data, NOW)
    assert proposal.lots <= 1


def test_no_proposal_when_decision_did_not_proceed() -> None:
    data = _inputs(decision={"cluster_id": "c1", "proceed": False})
    proposal = CalculationAgent("nifty.position_calculation").compute(data, NOW)
    assert proposal.lots == 0
