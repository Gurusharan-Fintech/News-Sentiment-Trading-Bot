"""Contract round trips and the content-addressed cache."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest

from app.agents.base import (
    BaseAgent,
    CacheMiss,
    ClusterSignal,
    ExecutionReport,
    IndexDecision,
    OpportunityDecision,
    PortfolioClearance,
    RiskAssessment,
    RiskCheck,
    StorySentiment,
    TradeProposal,
    canonical_json,
    content_key,
)
from app.store import Database

CREATED = datetime(2026, 12, 3, 8, 0, tzinfo=UTC)


def _contracts() -> list[Any]:
    return [
        StorySentiment("S1", "nifty", 1, 0.6, 2.0, "NS:RTRS", False, "M:3F",
                       ("P:1",), "lexicon-1", CREATED),
        ClusterSignal("nifty", "key", 0.8, 0.5, 5, ("S1",), 30.0, CREATED),
        RiskAssessment("c1", "pass", (RiskCheck("novelty", True, "OK"),), (), 1.0, CREATED),
        OpportunityDecision("c1", True, 0.5, ("A",), (), {"rsi": 50.0}, CREATED),
        TradeProposal("c1", "nifty", "N-C-E", "2026-12-10", 24000.0, "CE", 0.5,
                      1, 7800.0, 78.0, 204.0, 90, 0.01, CREATED),
        IndexDecision("p1", "approve", 1, (), {"open_positions": 0}, CREATED),
        PortfolioClearance("d1", True, 1.0, (), {"flat": True}, CREATED),
        ExecutionReport("dry-1", "NONE", "dry_run", 0, 0.0, 0.01, CREATED),
    ]


@pytest.mark.parametrize("contract", _contracts(), ids=lambda item: type(item).__name__)
def test_contract_round_trip_keeps_utc_created_at(contract: Any) -> None:
    restored = type(contract).from_dict(contract.to_dict())
    assert restored == contract
    assert restored.created_at.tzinfo is not None
    assert restored.created_at.utcoffset().total_seconds() == 0


def test_naive_created_at_is_rejected() -> None:
    with pytest.raises(TypeError):
        ExecutionReport("a", "NONE", "dry_run", 0, 0.0, 0.0, datetime(2026, 12, 3, 8))


def test_canonical_json_is_sorted_and_compact() -> None:
    assert canonical_json({"b": 2, "a": 1}) == '{"a":1,"b":2}'


def test_content_key_ignores_created_at() -> None:
    first = {"decision": {"created_at": CREATED.isoformat(), "proceed": True}}
    second = {"decision": {"created_at": "2026-12-04T09:00:00+00:00", "proceed": True}}
    assert content_key("v1", "m1", first) == content_key("v1", "m1", second)


def test_content_key_changes_with_content() -> None:
    assert content_key("v1", "m1", {"a": 1}) != content_key("v1", "m1", {"a": 2})


class _FakeAgent(BaseAgent):
    output_type = "ExecutionReport"

    def __init__(self) -> None:
        super().__init__("fake.agent", model_id="fake-1")
        self.calls = 0

    @property
    def contract_class(self) -> type[ExecutionReport]:
        return ExecutionReport

    def compute(self, inputs: dict[str, Any], created_at: datetime) -> ExecutionReport:
        self.calls += 1
        return ExecutionReport("dry-fake", "NONE", "dry_run", 0, 0.0, 0.0, created_at)


def test_agent_output_is_cached_by_content(db: Database) -> None:
    agent = _FakeAgent()
    kwargs = {
        "db": db,
        "session_id": "sess-1",
        "sequence": 1,
        "now_fn": lambda: CREATED,
    }
    first, cached = agent.run({"x": 1}, **kwargs)
    second, cached_again = agent.run({"x": 1}, **kwargs)
    assert cached is False
    assert cached_again is True
    assert first == second
    assert agent.calls == 1


def test_replay_uses_cache_and_never_computes(db: Database) -> None:
    agent = _FakeAgent()
    kwargs = {
        "db": db,
        "session_id": "sess-1",
        "sequence": 1,
        "now_fn": lambda: CREATED,
    }
    agent.run({"x": 1}, **kwargs)
    with pytest.raises(CacheMiss):
        agent.run({"x": 2}, **kwargs, cache_only=True)
    assert agent.calls == 1
