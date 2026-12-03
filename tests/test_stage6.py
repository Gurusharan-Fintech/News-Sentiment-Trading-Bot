"""Stage 6 gates: collapse, veto, health, recovery and the ledger."""

from __future__ import annotations

import ast
import asyncio
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from app.agents.base import canonical_json, contract_id
from app.agents.central import CentralAgent
from app.intraday import IntradaySession, build_registry
from app.ledger import Ledger
from app.monitor import CentralMonitor
from app.riskbook import PortfolioRiskBook
from app.session import HealthStatus

NOW = datetime(2026, 12, 3, 9, 0, tzinfo=UTC)
REPO_ROOT = Path(__file__).resolve().parents[1]


def _story(index: str, story_id: str, driver_key: str) -> dict[str, Any]:
    return {
        "story_id": story_id,
        "index": index,
        "headline": "Reliance Industries beats estimates as profits surge",
        "published_at": (NOW - timedelta(seconds=30)).isoformat(),
        "source_code": "NS:RTRS",
        "subject_codes": ["P:4295873232", "M:3F"],
        "permids": ["P:4295873232"],
        "weight": 1.0,
        "novelty": False,
        "event_code": "M:3F",
        "driver_key": driver_key,
        "source_quality": 1.0,
        "metadata_ok": True,
    }


def _stories(index: str, prefix: str, driver_key: str, count: int = 5) -> list[dict[str, Any]]:
    return [_story(index, f"{prefix}-{number}", driver_key) for number in range(1, count + 1)]


def _candidate(decision_id: str, index: str, sign: int, driver_key: str) -> dict[str, Any]:
    option_type = "CE" if sign > 0 else "PE"
    proposal = {
        "cluster_id": "fixture",
        "index": index,
        "instrument": f"{index.upper()}-{option_type}-24000",
        "expiry": "2026-12-10",
        "strike": 24000.0,
        "option_type": option_type,
        "delta_target": 0.55 if sign > 0 else -0.45,
        "lots": 1,
        "premium_outlay": 7800.0,
        "stop_level": 78.0,
        "target_level": 204.0,
        "time_stop_min": 90,
        "expected_slippage": 0.008,
        "created_at": NOW.isoformat(),
    }
    decision = {
        "proposal_id": decision_id,
        "verdict": "approve",
        "final_size": 1,
        "reason_codes": [],
        "book_context": {"open_positions": 0, "max_positions": 2},
        "created_at": NOW.isoformat(),
    }
    return {
        "decision_id": contract_id(decision),
        "index": index,
        "driver_key": driver_key,
        "sign": sign,
        "liquidity": 100.0,
        "sensitivity": 0.55,
        "decision": decision,
        "proposal": proposal,
    }


def _run(session: IntradaySession, stories: list[dict[str, Any]]) -> list[dict[str, Any]]:
    async def execute() -> list[dict[str, Any]]:
        for story in stories:
            await session.publish_story(str(story["index"]), story)
        return await session.process_stories()

    return asyncio.run(execute())


def _context() -> dict[str, Any]:
    return {
        "state": "ACTIVE",
        "entries_allowed": True,
        "halted": False,
        "flat": True,
        "open_positions": 0,
        "max_positions": 2,
        "daily_trades": 0,
        "max_trades": 4,
        "risk_multiplier": 1.0,
        "daily_loss_pct": 0.0,
        "daily_loss_halt_pct": 1.5,
    }


def test_registry_still_has_exactly_twenty_two_agents(paper_config: Any) -> None:
    registry = build_registry(paper_config)
    assert len(registry) == 22
    assert len(registry.addresses()) == 22


def test_three_same_sign_proposals_collapse_to_one_single_trade_size(
    db: Any, paper_config: Any
) -> None:
    session = IntradaySession(db, paper_config, now_fn=lambda: NOW)
    session.start()
    session.activate()
    results = _run(
        session,
        _stories("nifty", "COL-N", "shared-driver")
        + _stories("banknifty", "COL-B", "shared-driver")
        + _stories("finnifty", "COL-F", "shared-driver"),
    )
    session.finish()

    proposals = [row["output"] for row in results if row["output_type"] == "TradeProposal"]
    clearances = [row["output"] for row in results if row["output_type"] == "PortfolioClearance"]
    collapses = db.collapse_records_for(session.session_id)
    executions = db.execution_reports_for(session.session_id)

    assert len(proposals) == 3
    assert len(collapses) == 2
    assert all(str(row["reason_code"]).startswith("COLLAPSED_INTO:") for row in collapses)
    assert len(executions) == 1
    assert sum(1 for row in clearances if row["cleared"]) == 1
    survivor = next(row for row in clearances if row["cleared"])
    assert len(survivor["collapse_with"]) == 2
    index_rows = [row["output"] for row in results if row["output_type"] == "IndexDecision"]
    single_trade_size = max(int(row["lots"]) for row in proposals)
    assert max(int(row["final_size"]) for row in index_rows) <= single_trade_size


def test_opposite_signs_on_one_driver_reject_all(db: Any, paper_config: Any) -> None:
    del paper_config
    agent = CentralAgent()
    candidates = [
        _candidate("up", "nifty", 1, "conflict-driver"),
        _candidate("down", "banknifty", -1, "conflict-driver"),
    ]
    outcome = agent.collapse(candidates, NOW)
    assert len(outcome.conflicts) == 2
    for candidate in candidates:
        clearance = agent.compute(
            {
                "decision": candidate["decision"],
                "proposal": candidate["proposal"],
                "portfolio_context": _context(),
                "driver_key": "conflict-driver",
                "collapse": outcome.to_dict(),
            },
            NOW,
        )
        assert clearance.cleared is False
        assert "COLLAPSE_CONFLICT" in clearance.portfolio_context["veto_reason_codes"]


def test_portfolio_risk_and_central_only_resize_down() -> None:
    decision = {"verdict": "approve", "final_size": 4}
    proposal = {"lots": 1, "premium_outlay": 7800.0}
    verdict = PortfolioRiskBook({"capital_inr": 1500000, "max_premium_per_trade_pct": 2.0}).check(
        decision=decision,
        proposal=proposal,
        portfolio_context=dict(_context(), risk_multiplier=1.5),
    )
    assert verdict.size_multiplier <= 1.0
    assert verdict.cleared is True

    clearance = CentralAgent().compute(
        {"decision": decision, "proposal": proposal, "portfolio_context": _context()}, NOW
    )
    assert clearance.resize_factor <= 1.0


def test_portfolio_limit_breach_is_intercepted_before_place_trade(
    db: Any, paper_config: Any
) -> None:
    session = IntradaySession(db, paper_config, now_fn=lambda: NOW)
    session.start()
    session.activate()
    for number in (1, 2):
        db.save_execution_report(
            session.session_id,
            client_order_id=f"open-{number}",
            broker_order_id="NONE",
            state="dry_run",
            filled_qty=1,
            avg_price=100.0,
            slippage=0.0,
            created_at=NOW,
        )
    before = len(db.execution_reports_for(session.session_id))
    results = _run(session, _stories("nifty", "BLOCK", "blocked-driver"))
    session.finish()

    intercepted = db.intercepted_orders_for(session.session_id)
    after = len(db.execution_reports_for(session.session_id))
    assert len(intercepted) == 1
    assert "MAX_POSITIONS" in json.loads(str(intercepted[0]["reason_codes_json"]))
    assert intercepted[0]["state"] == "rejected"
    assert intercepted[0]["created_at"] == NOW.isoformat()
    assert before == after
    assert not any(row["output_type"] == "ExecutionReport" for row in results)


def test_health_classification_and_closed_keeps_exits(db: Any, paper_config: Any) -> None:
    session = IntradaySession(db, paper_config, now_fn=lambda: NOW)
    session.start()
    session.activate()
    monitor = CentralMonitor(session, db, now_fn=lambda: NOW, stale_latency_s=120)

    ok = monitor.check(HealthStatus.OK)
    assert ok.lseg is HealthStatus.OK
    assert not ok.halted
    slow = monitor.check(HealthStatus.SLOW)
    assert "LSEG_SLOW" in slow.reason_codes
    assert session.state == "ACTIVE"
    assert all(row["status"] != "closed" for row in db.health_events_for(session.session_id))

    closed = monitor.check(HealthStatus.CLOSED)
    assert "LSEG_CLOSED" in closed.reason_codes
    assert session.state == "RECOVERY"
    assert session.entries_allowed is False
    assert session.exit_handling is True
    assert session.record_exit("stop")["path"] == "EXIT_BYPASS_APPROVAL"
    assert any(row["reason_code"] == "LSEG_CLOSED" for row in db.alerts_for(session.session_id))


def test_stale_latency_and_invalid_contract_halt_entries(db: Any, paper_config: Any) -> None:
    session = IntradaySession(db, paper_config, now_fn=lambda: NOW)
    session.start()
    session.activate()
    db.save_latency(session.session_id, "old.hop", 1.0, NOW - timedelta(hours=1))
    monitor = CentralMonitor(session, db, now_fn=lambda: NOW, stale_latency_s=120)
    report = monitor.check(HealthStatus.OK)
    assert "STALE_LATENCY" in report.reason_codes
    assert session.state == "NO_TRADE"
    assert session.exit_handling is True

    session2 = IntradaySession(db, paper_config, now_fn=lambda: NOW)
    session2.start()
    session2.activate()
    session2.db.save_agent_output(
        cache_key="bad-output",
        session_id=session2.session_id,
        sequence=1,
        agent_name="nifty.sentiment",
        output_type="StorySentiment",
        prompt_version="stage5-1",
        model_id="lexicon-1",
        inputs_json=canonical_json({"x": 1}),
        output_json="{not json",
        created_at=NOW,
    )
    monitor2 = CentralMonitor(session2, db, now_fn=lambda: NOW, stale_latency_s=120)
    report2 = monitor2.check(HealthStatus.OK)
    assert "INVALID_CONTRACT" in report2.reason_codes
    assert session2.entries_allowed is False


def test_ledger_produces_per_agent_summary_from_seven_days(db: Any, paper_config: Any) -> None:
    session = IntradaySession(db, paper_config, now_fn=lambda: NOW)
    session.start()
    session.activate()
    results = _run(session, _stories("nifty", "LEDGER", "ledger-driver"))
    session.finish()

    decision_id = next(
        row["output"]["proposal_id"]
        for row in results
        if row["output_type"] == "IndexDecision"
    )
    ledger = Ledger(db, now_fn=lambda: NOW)
    ledger.record_outcome(
        session.session_id,
        decision_id=decision_id,
        realised_pnl=12.5,
        outcome_source="fixture",
        outcome_label="fixture",
        created_at=NOW,
    )
    rows = ledger.summary(days=7)
    assert rows
    assert any(row["agent_name"] == "central.central_main" for row in rows)
    assert any("dry_run" in row["outcome_labels"] for row in rows)
    assert any("fixture" in row["outcome_labels"] for row in rows)
    assert all("live" not in row["outcome_labels"] for row in rows)


def test_ledger_rejects_a_live_outcome_label(db: Any) -> None:
    ledger = Ledger(db, now_fn=lambda: NOW)
    try:
        ledger.record_outcome(
            "s-1",
            decision_id="d1",
            realised_pnl=1000.0,
            outcome_source="live",
            outcome_label="live",
            created_at=NOW,
        )
    except ValueError as exc:
        assert "fixture or dry_run" in str(exc)
    else:
        raise AssertionError("a live outcome label was accepted")


def test_new_stage6_modules_import_no_broker_or_llm_client() -> None:
    paths = [
        REPO_ROOT / "src" / "app" / "agents" / "central.py",
        REPO_ROOT / "src" / "app" / "monitor.py",
        REPO_ROOT / "src" / "app" / "riskbook.py",
        REPO_ROOT / "src" / "app" / "ledger.py",
        REPO_ROOT / "scripts" / "central_runner.py",
    ]
    forbidden = {"requests", "httpx", "dhan", "megabull", "socket", "urllib", "openai"}
    offenders: list[str] = []
    for path in paths:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names = [alias.name.split(".")[0].lower() for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module.split(".")[0].lower()]
            else:
                continue
            offenders.extend(
                f"{path.name}:{node.lineno}:{name}" for name in names if name in forbidden
            )
    assert offenders == []
