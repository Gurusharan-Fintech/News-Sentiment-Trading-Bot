"""Stage 7A: NIFTY-only enrichment, explainability and config isolation.

Every test is offline. The "real stored stories" are exact ids, headlines,
PermIDs and weights copied from the Stage 4 SQLite rows for 2026-12-03; they are
seeded into an isolated database so CI does not depend on the local gitignored
file.

What this file does not test: live trading, broker calls or an LLM provider.
"""

from __future__ import annotations

import asyncio
import json
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from app.agents.base import contract_id
from app.clock import UTC
from app.config import load_config
from app.indexes import NiftyChainAdapter, NiftyConfigError, NiftyEnricher
from app.indexes.nifty import weekly_expiry
from app.indexes.rsi import FixtureRsiProvider
from app.intraday import IntradaySession, LsegNewsPollSource
from app.news.ingest import Coverage, Story
from app.news.sentiment import LexiconClassifier

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 12, 3, 4, 0, tzinfo=UTC)
SESSION_DATE = NOW.date()
DRIVER = "P:4295872420|NONE"
FRESH_DRIVER = "P:4295873232|M:3F"
REAL_CONSTITUENT = (
    "TISC.NS",
    "Tata Steel Ltd",
    1.1198,
    "4295872420",
)
REAL_STORIES = (
    (
        "urn:newsml:reuters.com:20261201:nFWN47C0D5:1",
        "TATA STEEL LTD -   TERMINATION OF THE SHARE PURCHASE AGREEMENT",
        "2026-12-01T12:05:45.225000+00:00",
        ("P:4295872420", "P:4295872380", "M:2CR", "G:5B"),
    ),
    (
        "urn:newsml:reuters.com:20261201:nFWN47C0SD:1",
        "TATA STEEL LTD -  APPROVED TERMINATION OF BUSINESS TRANSFER AGREEMENT",
        "2026-12-01T12:06:09.342000+00:00",
        ("P:4295872420", "M:2CR", "G:5B"),
    ),
    (
        "urn:newsml:reuters.com:20261201:nFWN47C0D5:2",
        "TATA STEEL LTD - AGGREGATE NUMBER OF SHARES HAS BEEN REDUCED",
        "2026-12-01T12:06:48.183000+00:00",
        ("P:4295872420", "P:4295872380", "M:2CR", "G:5B"),
    ),
    (
        "urn:newsml:reuters.com:20261201:nFWN47C0G4:1",
        "TATA STEEL LTD - PROPOSED TRANSFER WILL NOT BE CONSUMMATED",
        "2026-12-01T12:07:01.684000+00:00",
        ("P:4295872420", "P:4295872380", "M:2CR", "G:5B"),
    ),
    (
        "urn:newsml:reuters.com:20261201:nFWN47C0KA:1",
        "TATA STEEL - TERMINATES TUBES BUSINESS TRANSFER AGREEMENT",
        "2026-12-01T12:07:03.702000+00:00",
        ("P:4295872420", "P:4295872380", "M:2CR", "G:5B"),
    ),
)


def _seed_real_stories(db: Any, count: int = 5) -> list[Story]:
    db.replace_constituents("nifty", [REAL_CONSTITUENT], "2026-12-03", "discovery")
    stories: list[Story] = []
    for story_id, headline, published, codes in REAL_STORIES[:count]:
        moment = datetime.fromisoformat(published)
        db.upsert_news_item(story_id, moment, "NS:RTRS", headline, NOW)
        db.save_story_meta(story_id, codes, [code[2:] for code in codes if code.startswith("P:")], NOW)
        db.save_routing(
            story_id,
            "nifty",
            "entity",
            REAL_CONSTITUENT[0],
            REAL_CONSTITUENT[2],
            NOW,
            "P:4295872420",
        )
        stories.append(Story(story_id, moment, "NS:RTRS", headline))
    return stories


def _fresh_stories(count: int = 5, *, value: float = 50.0) -> list[dict[str, Any]]:
    permid = "4295873232"
    constituent = {
        "ric": "HDBK.NS",
        "name": "HDFC Bank Limited",
        "weight": 11.391418,
        "permid": permid,
    }
    return [
        {
            "story_id": f"FRESH-{number:03d}",
            "index": "nifty",
            "headline": "SYNTHETIC_FILL NIFTY constituent profit surge and revenues expand",
            "published_at": (NOW - timedelta(seconds=10)).isoformat(),
            "source_code": "NS:RTRS/SYNTHETIC_FILL",
            "subject_codes": [f"P:{permid}", "M:3F", "G:5B"],
            "permids": [f"P:{permid}"],
            "weight": 11.391418,
            "novelty": False,
            "event_code": "M:3F",
            "driver_key": FRESH_DRIVER,
            "source_quality": 1.0,
            "metadata_ok": True,
            "metadata_source": "synthetic_fill",
            "matched_constituents": [constituent],
            "route_reason": "entity",
            "route_reason_detail": f"P:{permid}",
            "thin_evidence": False,
            "synthetic_fill": True,
        }
        for number in range(1, count + 1)
    ]


def _outputs(results: list[dict[str, Any]], output_type: str) -> list[dict[str, Any]]:
    return [row["output"] for row in results if row["output_type"] == output_type]


def _assert_every_proposal_explained(
    db: Any, session: IntradaySession, results: list[dict[str, Any]]
) -> dict[str, Any]:
    proposal_ids = [contract_id(row) for row in _outputs(results, "TradeProposal")]
    rows = {
        str(row["proposal_id"]): row
        for row in db.proposal_explanations_for(session.session_id)
    }
    assert set(proposal_ids) == set(rows)
    return rows


def _run_stories(session: IntradaySession, stories: list[dict[str, Any]]) -> list[dict[str, Any]]:
    async def run() -> list[dict[str, Any]]:
        for story in stories:
            await session.publish_story("nifty", story)
        return await session.process_stories()

    return asyncio.run(run())


def test_real_stored_stories_route_by_exact_permid_with_stage4_context(
    db: Any, paper_config: Any
) -> None:
    stories = _seed_real_stories(db)
    result = NiftyEnricher(db).enrich(stories)

    assert len(result.stories) == 5
    assert result.counts["metadata_calls"] == 0
    assert result.counts["suppressed"] == 0
    assert result.drivers == {DRIVER: 5}
    for item in result.stories:
        assert item.driver_key == DRIVER
        assert item.weight == pytest.approx(1.1198)
        assert item.reason_detail == "P:4295872420"
        assert item.matched_constituents[0]["ric"] == "TISC.NS"
        assert item.matched_constituents[0]["permid"] == "4295872420"
        assert item.thin_evidence is False
        assert item.metadata_source == "stored_context"
        boundary = item.to_boundary()
        assert boundary["index"] == "nifty"
        assert "P:4295872420" in boundary["permids"]


def test_thin_cluster_never_produces_a_trade_proposal(db: Any, paper_config: Any) -> None:
    stories = _seed_real_stories(db, count=4)
    enriched = NiftyEnricher(db).enrich(stories)
    assert all(item.thin_evidence for item in enriched.stories)

    session = IntradaySession(db, paper_config, now_fn=lambda: NOW)
    session.start()
    session.activate()
    results = _run_stories(session, [item.to_boundary() for item in enriched.stories])
    session.finish()

    assert len(session.registry) == 17
    assert not _outputs(results, "TradeProposal")
    thin = _outputs(results, "NiftyThinEvidence")
    assert len(thin) == 1
    assert thin[0]["reason_code"] == "THIN_EVIDENCE"
    assert db.proposal_explanations_for(session.session_id) == []


def test_explanation_contains_all_required_nifty_inputs(db: Any, paper_config: Any) -> None:
    session = IntradaySession(db, paper_config, now_fn=lambda: NOW)
    session.start()
    session.activate()
    results = _run_stories(session, _fresh_stories())
    session.finish()

    proposals = [
        row for row in _outputs(results, "TradeProposal")
        if int(row["lots"]) > 0 and row["instrument"] != "NONE"
    ]
    assert len(proposals) == 1
    rows = _assert_every_proposal_explained(db, session, results)
    explanation = rows[contract_id(proposals[0])]
    payload = json.loads(explanation["sentiment_inputs_json"])
    assert len(json.loads(explanation["story_ids_json"])) == 5
    assert json.loads(explanation["permids_json"]) == ["P:4295873232"]
    assert json.loads(explanation["matched_constituents_json"])[0]["ric"] == "HDBK.NS"
    assert all(row["synthetic_fill"] for row in payload)
    assert all(row["direction"] == 1 for row in payload)
    rsi = json.loads(explanation["rsi_json"])
    assert rsi["source"] == "fixture"
    assert rsi["value"] == 50.0
    chain = json.loads(explanation["chain_json"])
    assert chain["source_label"] == "fixture"
    assert chain["lot_size"] == 65
    assert chain["expiry"] == "2026-12-08"
    assert datetime.fromisoformat(chain["expiry"]).weekday() == 1
    assert explanation["event_code"] == "M:3F"
    assert isinstance(json.loads(explanation["risk_reason_codes_json"]), list)
    assert isinstance(json.loads(explanation["decision_reason_codes_json"]), list)
    assert isinstance(json.loads(explanation["main_index_reason_codes_json"]), list)
    assert isinstance(json.loads(explanation["central_reason_codes_json"]), list)
    assert isinstance(json.loads(explanation["reason_codes_json"]), list)


def test_rsi_is_veto_only_and_labelled(db: Any, paper_config: Any) -> None:
    session = IntradaySession(
        db,
        paper_config,
        now_fn=lambda: NOW,
        rsi_provider=FixtureRsiProvider(90.0),
    )
    session.start()
    session.activate()
    results = _run_stories(session, _fresh_stories())
    session.finish()

    decision = _outputs(results, "OpportunityDecision")[0]
    assert "RSI_VETO" in decision["gates_failed"]
    proposal = _outputs(results, "TradeProposal")[0]
    assert int(proposal["lots"]) == 0
    assert proposal["instrument"] == "NONE"
    assert db.execution_reports_for(session.session_id) == []
    rows = _assert_every_proposal_explained(db, session, results)
    explanation = rows[contract_id(proposal)]
    assert "RSI_VETO" in json.loads(explanation["decision_reason_codes_json"])
    assert json.loads(explanation["central_reason_codes_json"])
    assert json.loads(explanation["rsi_json"])["source"] == "fixture"
    assert explanation["event_code"] == "M:3F"
    context = db.nifty_contexts_for(session.session_id)[0]
    assert json.loads(context["rsi_json"])["source"] == "fixture"


def test_stale_zero_lot_proposal_is_explained(db: Any, paper_config: Any) -> None:
    stories = _seed_real_stories(db)
    enriched = NiftyEnricher(db).enrich(stories)
    session = IntradaySession(db, paper_config, now_fn=lambda: NOW)
    session.start()
    session.activate()
    results = _run_stories(session, [item.to_boundary() for item in enriched.stories])
    session.finish()

    risk = _outputs(results, "RiskAssessment")[0]
    decision = _outputs(results, "OpportunityDecision")[0]
    proposal = _outputs(results, "TradeProposal")[0]
    assert "STALE_SIGNAL" in risk["reason_codes"]
    assert "STALE_SIGNAL" in decision["gates_failed"]
    assert int(proposal["lots"]) == 0
    assert proposal["instrument"] == "NONE"
    rows = _assert_every_proposal_explained(db, session, results)
    explanation = rows[contract_id(proposal)]
    assert "STALE_SIGNAL" in json.loads(explanation["risk_reason_codes_json"])
    assert "STALE_SIGNAL" in json.loads(explanation["decision_reason_codes_json"])
    assert json.loads(explanation["central_reason_codes_json"])
    assert explanation["event_code"] == "NONE"
    assert explanation["driver_key"] == DRIVER


def test_explain_missing_id_exits_nonzero() -> None:
    result = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts" / "index_runner.py"),
            "--index",
            "nifty",
            "--explain",
            "definitely-missing-proposal-id",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode != 0
    assert "no stored NIFTY proposal" in result.stderr


def test_chain_rules_follow_nifty_config_and_do_not_leak(config_dir: Path) -> None:
    config = load_config("paper", config_dir=config_dir)
    adapter = NiftyChainAdapter(config)
    chain = adapter.chain(SESSION_DATE)

    assert len(chain.quotes) == 2
    assert all(quote.lot_size == 65 for quote in chain.quotes)
    assert all(quote.expiry == "2026-12-08" for quote in chain.quotes)
    assert weekly_expiry(SESSION_DATE).weekday() == 1
    assert adapter.context(SESSION_DATE)["source_label"] == "fixture"
    assert adapter.context(SESSION_DATE)["chain"] == "0#.NSEI"

    indices_path = config_dir / "indices.toml"
    text = indices_path.read_text(encoding="utf-8")
    other_changed = text.replace("lot_size = 30", "lot_size = 31")
    indices_path.write_text(other_changed, encoding="utf-8")
    isolated = load_config("paper", config_dir=config_dir)
    assert NiftyChainAdapter(isolated).chain(SESSION_DATE).quotes[0].lot_size == 65

    nifty_changed = other_changed.replace("lot_size = 65", "lot_size = 60")
    indices_path.write_text(nifty_changed, encoding="utf-8")
    broken = load_config("paper", config_dir=config_dir)
    with pytest.raises(NiftyConfigError):
        NiftyChainAdapter(broken)


def test_replay_is_byte_identical_and_never_calls_a_classifier(
    db: Any, paper_config: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    session = IntradaySession(db, paper_config, now_fn=lambda: NOW)
    session.start()
    session.activate()
    _run_stories(session, _fresh_stories())
    session.finish()

    def forbidden(self: Any, headline: str, body_excerpt: str = "") -> tuple[int, float]:
        raise AssertionError("classifier called during replay")

    monkeypatch.setattr(LexiconClassifier, "classify", forbidden)
    replay_session = IntradaySession(
        db, paper_config, session_id=session.session_id, now_fn=lambda: NOW, replay=True
    )
    stored_rows = replay_session.replay(session.session_id)
    first = [row["output"] for row in stored_rows]
    second = [row["output"] for row in replay_session.replay(session.session_id)]
    assert first == second
    assert any(row["output_type"] == "NiftyProposalExplanation" for row in stored_rows)


def test_lseg_boundary_reuses_enrichment_and_refuses_legacy_emission(
    db: Any, paper_config: Any
) -> None:
    stories = _seed_real_stories(db)
    coverage = Coverage(
        requested_start=NOW - timedelta(minutes=1),
        requested_end=NOW,
        covered=True,
        pages=1,
        rows=len(stories),
        first=stories[0].published_at,
        last=stories[-1].published_at,
    )
    source = LsegNewsPollSource(
        object(), lambda *args: (stories, coverage), paper_config, db=db
    )
    boundary = asyncio.run(source.poll())

    assert len(boundary) == 5
    assert source.last_result.counts["metadata_calls"] == 0
    for story in boundary:
        assert story["index"] == "nifty"
        assert story["driver_key"] == DRIVER
        assert story["weight"] == pytest.approx(1.1198)
        assert story["metadata_source"] == "stored_context"
        assert story["thin_evidence"] is False

    legacy = LsegNewsPollSource(
        object(), lambda *args: ([], None), paper_config
    )
    with pytest.raises(RuntimeError):
        asyncio.run(legacy.poll())
