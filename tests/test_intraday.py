"""The full Stage 5 skeleton: bus, 22 agents, latency, replay and recovery."""

from __future__ import annotations

import ast
import asyncio
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from app.agents.base import canonical_json
from app.agents.index_main import IndexMainAgent
from app.clock import to_utc
from app.intraday import (
    ACTIVE_INDICES,
    ALL_INDICES,
    IntradaySession,
    LsegNewsPollSource,
    build_registry,
)
from app.news.sentiment import LexiconClassifier

NOW = datetime(2026, 12, 3, 8, 0, tzinfo=UTC)
REPO_ROOT = Path(__file__).resolve().parents[1]


def _stories(count: int = 5, *, published: datetime | None = None) -> list[dict[str, Any]]:
    moment = (published or NOW - timedelta(seconds=30)).isoformat()
    return [
        {
            "story_id": f"SYN-{index:03d}",
            "index": "nifty",
            "headline": "Reliance Industries beats estimates as profits surge",
            "published_at": moment,
            "source_code": "NS:RTRS",
            "subject_codes": ["P:4295873232", "M:3F"],
            "permids": ["P:4295873232"],
            "weight": 1.0,
            "novelty": False,
            "event_code": "M:3F",
            "driver_key": "reliance-profit",
            "source_quality": 1.0,
            "metadata_ok": True,
        }
        for index in range(1, count + 1)
    ]


def _run(session: IntradaySession, stories: list[dict[str, Any]]) -> list[dict[str, Any]]:
    async def execute() -> list[dict[str, Any]]:
        for story in stories:
            await session.publish_story("nifty", story)
        return await session.process_stories()

    return asyncio.run(execute())


def _result(results: list[dict[str, Any]], output_type: str) -> dict[str, Any]:
    return next(row["output"] for row in results if row["output_type"] == output_type)


def test_registry_has_exactly_twenty_two_addressable_agents(paper_config: Any) -> None:
    registry = build_registry(paper_config)
    assert len(registry) == 22
    assert len(registry.addresses()) == 22
    assert "central.central_main" in registry.addresses()
    assert "place_trade.place_trade" in registry.addresses()
    for index in ALL_INDICES:
        for kind in ("sentiment", "risk_analysis", "decision",
                     "position_calculation", "main_index"):
            assert f"{index}.{kind}" in registry.addresses()


def test_active_groups_and_sensex_shadow(paper_config: Any) -> None:
    registry = build_registry(paper_config)
    for index in ACTIVE_INDICES:
        agent = registry.agents[f"{index}.main_index"]
        assert isinstance(agent, IndexMainAgent)
        assert agent.enabled is True
        assert agent.shadow is False
    sensex = registry.agents["sensex.main_index"]
    assert isinstance(sensex, IndexMainAgent)
    assert sensex.shadow is True


def test_external_boundary_polls_every_twenty_seconds(paper_config: Any) -> None:
    source = LsegNewsPollSource(object(), lambda *args: ([], None), paper_config)
    assert source.interval_s == paper_config.news.poll_interval_s == 20


def test_synthetic_bus_story_produces_proposal_and_index_decision(
    db: Any, paper_config: Any
) -> None:
    session = IntradaySession(db, paper_config, now_fn=lambda: NOW)
    session.start()
    session.activate()
    results = _run(session, _stories())
    session.finish()

    proposal = _result(results, "TradeProposal")
    decision = _result(results, "IndexDecision")
    assert proposal["lots"] > 0
    assert proposal["instrument"] != "NONE"
    assert decision["verdict"] in {"approve", "modify"}
    assert decision["final_size"] > 0


def test_every_hop_writes_a_utc_latency_record(db: Any, paper_config: Any) -> None:
    session = IntradaySession(db, paper_config, now_fn=lambda: NOW)
    session.start()
    session.activate()
    _run(session, _stories())
    hops = {row["hop"] for row in db.latency_for(session.session_id)}
    expected = {
        "bus.story",
        "nifty.sentiment",
        "nifty.sentiment.cluster",
        "bus.cluster",
        "nifty.risk_analysis",
        "bus.risk",
        "nifty.decision",
        "bus.decision",
        "nifty.position_calculation",
        "bus.proposal",
        "nifty.main_index",
        "bus.index_decision",
        "central.central_main",
        "bus.clearance",
        "place_trade.place_trade",
        "bus.execution",
    }
    assert expected <= hops
    for row in db.latency_for(session.session_id):
        moment = datetime.fromisoformat(row["created_at"])
        assert moment.tzinfo is not None
        assert moment.utcoffset().total_seconds() == 0


def test_replay_is_byte_identical_and_never_classifies(
    db: Any, paper_config: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    session = IntradaySession(db, paper_config, now_fn=lambda: NOW)
    session.start()
    session.activate()
    _run(session, _stories())
    session.finish()

    def forbidden(*args: Any, **kwargs: Any) -> None:
        raise AssertionError("replay called a classifier")

    monkeypatch.setattr(LexiconClassifier, "classify", forbidden)
    replay = IntradaySession(db, paper_config, session_id=session.session_id, replay=True)
    first = canonical_json(replay.replay(session.session_id))
    second = canonical_json(replay.replay(session.session_id))
    assert first == second
    assert '"output_type":"TradeProposal"' in first


def test_frozen_clock_stale_signal_is_rejected(db: Any, paper_config: Any) -> None:
    old = NOW - timedelta(seconds=300)
    session = IntradaySession(db, paper_config, now_fn=lambda: NOW)
    session.start()
    session.activate()
    results = _run(session, _stories(published=old))

    risk = _result(results, "RiskAssessment")
    decision = _result(results, "OpportunityDecision")
    assert "STALE_SIGNAL" in risk["reason_codes"]
    assert "STALE_SIGNAL" in decision["gates_failed"]
    assert _result(results, "TradeProposal")["lots"] == 0
    assert _result(results, "IndexDecision")["verdict"] == "reject"


def test_restart_enters_recovery_and_blocks_entries_until_flat(
    db: Any, paper_config: Any
) -> None:
    first = IntradaySession(db, paper_config, now_fn=lambda: NOW)
    first.start()
    first.activate()
    db.save_execution_report(
        first.session_id,
        client_order_id="dry-open",
        broker_order_id="NONE",
        state="dry_run",
        filled_qty=1,
        avg_price=100.0,
        slippage=0.0,
        created_at=NOW,
    )

    later = NOW + timedelta(minutes=1)
    restarted = IntradaySession(db, paper_config, now_fn=lambda: later)
    assert restarted.recover() is True
    assert restarted.state == "RECOVERY"
    assert restarted.entries_allowed is False
    assert restarted.flat is False
    with pytest.raises(RuntimeError, match="recovering"):
        restarted.activate()

    restarted.mark_flat()
    restarted.activate()
    assert restarted.entries_allowed is True
    assert restarted.flat is True


def test_unhandled_exception_fails_closed_but_keeps_exit_handling(
    db: Any, paper_config: Any
) -> None:
    session = IntradaySession(db, paper_config, now_fn=lambda: NOW)
    session.start()
    session.activate()
    broken = _stories(1)
    broken[0].pop("headline")
    results = _run(session, broken)

    assert results == []
    assert session.state == "NO_TRADE"
    assert session.entries_allowed is False
    assert session.exit_handling is True
    assert session.record_exit("stop")["path"] == "EXIT_BYPASS_APPROVAL"


def test_utc_creation_is_enforced_on_bus_events(db: Any, paper_config: Any) -> None:
    session = IntradaySession(db, paper_config, now_fn=lambda: NOW)
    session.start()
    event = asyncio.run(session.publish_story("nifty", _stories(1)[0]))
    created = to_utc(event.created_at)
    assert created == NOW
    assert event.to_dict()["session_id"] == session.session_id


def test_only_the_sentiment_agent_calls_a_classifier() -> None:
    offenders: list[str] = []
    for path in sorted((REPO_ROOT / "src" / "app" / "agents").glob("*.py")):
        if path.name == "sentiment.py":
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == "classify"
            ):
                offenders.append(f"{path.name}:{node.lineno}")
    assert offenders == []


def test_stage5_modules_import_no_broker_or_http_client() -> None:
    paths = sorted((REPO_ROOT / "src" / "app" / "agents").glob("*.py"))
    paths += [
        REPO_ROOT / "src" / "app" / "eventbus.py",
        REPO_ROOT / "src" / "app" / "latency.py",
        REPO_ROOT / "src" / "app" / "intraday.py",
        REPO_ROOT / "scripts" / "intraday_runner.py",
    ]
    forbidden = {"requests", "httpx", "dhan", "megabull", "socket", "urllib"}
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
            for name in names:
                if name in forbidden:
                    offenders.append(f"{path.name}:{node.lineno}:{name}")
    assert offenders == []
