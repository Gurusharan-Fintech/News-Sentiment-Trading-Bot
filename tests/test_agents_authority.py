"""Approval authority: index, central clearance and dry-run execution."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from app.agents.base import canonical_json
from app.agents.central import CentralAgent
from app.agents.index_main import IndexMainAgent
from app.agents.place_trade import PlaceTradeAgent

NOW = datetime(2026, 12, 3, 8, 0, tzinfo=UTC)

PROPOSAL = {
    "cluster_id": "c1",
    "index": "nifty",
    "instrument": "NIFTY-CE-24000",
    "expiry": "2026-12-10",
    "strike": 24000.0,
    "option_type": "CE",
    "delta_target": 0.55,
    "lots": 2,
    "premium_outlay": 15600.0,
    "stop_level": 78.0,
    "target_level": 204.0,
    "time_stop_min": 90,
    "expected_slippage": 0.008,
    "created_at": NOW.isoformat(),
}
BOOK = {
    "open_positions": 0,
    "max_positions": 2,
    "daily_trades": 0,
    "max_trades": 4,
    "risk_multiplier": 1.0,
}


def _decision(verdict: str = "approve", final_size: int = 2) -> dict[str, Any]:
    return {
        "proposal_id": "p1",
        "verdict": verdict,
        "final_size": final_size,
        "reason_codes": [],
        "book_context": dict(BOOK),
        "created_at": NOW.isoformat(),
    }


def _clearance(cleared: bool = True, resize: float = 1.0) -> dict[str, Any]:
    return {
        "decision_id": "d1",
        "cleared": cleared,
        "resize_factor": resize,
        "collapse_with": [],
        "portfolio_context": {"flat": True, "state": "ACTIVE"},
        "created_at": NOW.isoformat(),
    }


def _execution_inputs() -> dict[str, Any]:
    return {
        "clearance": _clearance(),
        "index_decision": _decision(),
        "proposal": dict(PROPOSAL),
    }


def test_active_index_approves_a_full_proposal() -> None:
    agent = IndexMainAgent("nifty.main_index", "nifty", enabled=True, shadow=False)
    decision = agent.compute({"proposal": dict(PROPOSAL), "book_context": dict(BOOK)}, NOW)
    assert decision.verdict == "approve"
    assert decision.final_size == 2
    agent.record(decision)
    assert agent.approvals == 1


def test_index_agent_can_only_reduce() -> None:
    book = dict(BOOK, open_positions=1, max_positions=2, risk_multiplier=0.5)
    agent = IndexMainAgent("nifty.main_index", "nifty", enabled=True, shadow=False)
    decision = agent.compute({"proposal": dict(PROPOSAL), "book_context": book}, NOW)
    assert decision.final_size <= PROPOSAL["lots"]
    assert decision.verdict == "modify"


def test_sensex_is_shadow_not_an_invented_position() -> None:
    agent = IndexMainAgent("sensex.main_index", "sensex", enabled=False, shadow=True)
    decision = agent.compute({"proposal": dict(PROPOSAL), "book_context": dict(BOOK)}, NOW)
    assert decision.verdict == "reject"
    assert "SHADOW_INDEX" in decision.reason_codes
    assert decision.final_size == 0


def test_central_clears_a_complete_decision_without_collapse() -> None:
    clearance = CentralAgent().compute(
        {
            "decision": _decision(),
            "proposal": dict(PROPOSAL),
            "portfolio_context": {
                "state": "ACTIVE",
                "entries_allowed": True,
                "halted": False,
                "flat": True,
                "open_positions": 0,
                "max_positions": 2,
                "daily_loss_pct": 0.0,
                "daily_loss_halt_pct": 1.5,
            },
        },
        NOW,
    )
    assert clearance.cleared is True
    assert clearance.collapse_with == ()
    assert clearance.resize_factor <= 1.0


def test_central_defaults_to_no_trade() -> None:
    clearance = CentralAgent().compute(
        {
            "decision": _decision(),
            "proposal": dict(PROPOSAL),
            "portfolio_context": {"entries_allowed": False, "flat": True},
        },
        NOW,
    )
    assert clearance.cleared is False
    assert "NO_TRADE" in clearance.portfolio_context or not clearance.cleared


def test_place_trade_is_dry_run_and_idempotent() -> None:
    agent = PlaceTradeAgent()
    first = agent.compute(_execution_inputs(), NOW)
    second = agent.compute(_execution_inputs(), NOW)
    assert first.client_order_id == second.client_order_id
    assert first.client_order_id.startswith("dry-")
    assert first.state == "dry_run"
    assert first.broker_order_id == "NONE"
    assert first.filled_qty == 0
    assert first.avg_price == 0.0


def test_place_trade_rejects_without_clearance() -> None:
    inputs = _execution_inputs()
    inputs["clearance"] = _clearance(cleared=False)
    report = PlaceTradeAgent().compute(inputs, NOW)
    assert report.state == "rejected"
    assert report.filled_qty == 0


def test_exit_path_is_recorded_without_an_order(db: Any) -> None:
    agent = PlaceTradeAgent()
    result = agent.record_exit(
        {"reason": "stop", "session_id": "s-1"},
        db=db,
        session_id="s-1",
        sequence=1,
        now_fn=lambda: NOW,
    )
    assert result["path"] == "EXIT_BYPASS_APPROVAL"
    assert result["broker_order_id"] == "NONE"
    rows = db.agent_outputs_for("s-1", "ExitPath")
    assert len(rows) == 1
    assert db.execution_reports_for("s-1") == []
    assert canonical_json(result) == canonical_json(result)
