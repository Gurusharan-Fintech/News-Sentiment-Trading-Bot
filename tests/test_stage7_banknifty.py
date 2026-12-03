"""Stage 7B: BANKNIFTY-only enrichment, explainability and config isolation.

Every test is offline. The "real stored stories" are exact ids, headlines,
PermIDs and weights copied from the Stage 4 SQLite rows for 2026-12-03; they are
seeded into an isolated database so CI does not depend on the local gitignored
file.

What this file does not test: live trading, broker calls, an LLM provider,
FINNIFTY or SENSEX.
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
from app.indexes import (
    BankniftyChainAdapter,
    BankniftyConfigError,
    BankniftyEnricher,
    EnrichmentError,
    IndexEnricher,
    NiftyEnricher,
)
from app.indexes.banknifty import monthly_expiry
from app.indexes.rsi import FixtureRsiProvider
from app.intraday import IntradaySession, LsegNewsPollSource
from app.news.ingest import Coverage, Story
from app.news.sentiment import LexiconClassifier

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 12, 3, 4, 0, tzinfo=UTC)
SESSION_DATE = NOW.date()
FRESH_DRIVER = "P:4295873232|M:3F"
REAL_CONSTITUENTS = (
    ("HDBK.NS", "HDFC Bank Limited", 31.713677, "4295873232"),
    ("ICBK.NS", "ICICI Bank Limited", 27.427442, "4295873612"),
    ("KTKM.NS", "Kotak Mahindra Bank Ltd", 8.892126, "4295872395"),
    ("CNBK.NS", "Canara Bank", 1.017597, "4295872650"),
)
REAL_STORIES = (
    (
        "urn:newsml:reuters.com:20261201:nFWN47C0PE:1",
        "CANARA BANK - UNIONS TO GO ON STRIKE ON DECEMBER 3, 2026",
        "2026-12-01T11:37:05.105000+00:00",
        ("P:4295872650", "B:127", "M:2CR", "G:5B"),
        "CNBK.NS",
        1.0176,
        "P:4295872650",
    ),
    (
        "urn:newsml:reuters.com:20261203:nL6N47E01X:6",
        "RPT-BREAKINGVIEWS-Tata Steel deal exposes go-it-alone adviser hubris",
        "2026-12-03T00:42:14+00:00",
        ("P:4295872395", "P:4295872420", "M:3DC", "M:NP", "G:5B"),
        "KTKM.NS",
        8.8921,
        "P:4295872395",
    ),
)


def _seed_banknifty_stories(db: Any, count: int = 2) -> list[Story]:
    db.replace_constituents("banknifty", REAL_CONSTITUENTS, "2026-12-03", "discovery")
    stories: list[Story] = []
    for story_id, headline, published, codes, ric, weight, reason_detail in REAL_STORIES[:count]:
        moment = datetime.fromisoformat(published)
        db.upsert_news_item(story_id, moment, "NS:RTRS", headline, NOW)
        db.save_story_meta(
            story_id, codes, [code[2:] for code in codes if code.startswith("P:")], NOW
        )
        db.save_routing(
            story_id, "banknifty", "entity", ric, weight, NOW, reason_detail
        )
        stories.append(Story(story_id, moment, "NS:RTRS", headline))
    return stories


def _fresh_stories(count: int = 5) -> list[dict[str, Any]]:
    permid = "4295873232"
    constituent = {
        "ric": "HDBK.NS",
        "name": "HDFC Bank Limited",
        "weight": 31.713677,
        "permid": permid,
    }
    return [
        {
            "story_id": f"BNK-FRESH-{number:03d}",
            "index": "banknifty",
            "headline": "SYNTHETIC_FILL BANKNIFTY constituent profit surge and margins expand",
            "published_at": (NOW - timedelta(seconds=10)).isoformat(),
            "source_code": "NS:RTRS/SYNTHETIC_FILL",
            "subject_codes": [f"P:{permid}", "M:3F", "G:5B"],
            "permids": [f"P:{permid}"],
            "weight": 31.713677,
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


def _run_stories(session: IntradaySession, stories: list[dict[str, Any]]) -> list[dict[str, Any]]:
    async def run() -> list[dict[str, Any]]:
        for story in stories:
            await session.publish_story("banknifty", story)
        return await session.process_stories()

    return asyncio.run(run())


def _assert_every_proposal_explained(
    db: Any, session: IntradaySession, results: list[dict[str, Any]]
) -> dict[str, Any]:
    proposal_ids = [contract_id(row) for row in _outputs(results, "TradeProposal")]
    rows = {
        str(row["proposal_id"]): row
        for row in db.banknifty_proposal_explanations_for(session.session_id)
    }
    assert set(proposal_ids) == set(rows)
    return rows


def test_real_stored_banknifty_stories_route_by_exact_permid(db: Any, paper_config: Any) -> None:
    stories = _seed_banknifty_stories(db)
    result = BankniftyEnricher(db).enrich(stories)

    assert len(result.stories) == 2
    assert result.counts["metadata_calls"] == 0
    assert result.counts["suppressed"] == 0
    assert result.drivers == {
        "P:4295872650|NONE": 1,
        "P:4295872395|NONE": 1,
    }
    for item in result.stories:
        assert item.index == "banknifty"
        assert item.event_code == "NONE"
        assert item.thin_evidence is True
        assert item.metadata_source == "stored_context"
        boundary = item.to_boundary()
        assert boundary["index"] == "banknifty"
        assert boundary["route_reason_detail"] in {"P:4295872650", "P:4295872395"}
        assert any(
            boundary["weight"] == pytest.approx(weight) for weight in (1.0176, 8.8921)
        )
        assert boundary["matched_constituents"][0]["permid"] in {"4295872650", "4295872395"}


def test_banknifty_thin_cluster_produces_no_proposal(db: Any, paper_config: Any) -> None:
    stories = _seed_banknifty_stories(db)
    enriched = BankniftyEnricher(db).enrich(stories)
    assert all(item.thin_evidence for item in enriched.stories)

    session = IntradaySession(db, paper_config, now_fn=lambda: NOW)
    session.start()
    session.activate()
    results = _run_stories(session, [item.to_boundary() for item in enriched.stories])
    session.finish()

    assert len(session.registry) == 22
    assert not _outputs(results, "TradeProposal")
    thin = _outputs(results, "BankniftyThinEvidence")
    assert len(thin) == 2
    assert all(row["reason_code"] == "THIN_EVIDENCE" for row in thin)
    assert db.banknifty_proposal_explanations_for(session.session_id) == []
    contexts = db.banknifty_contexts_for(session.session_id)
    assert contexts
    assert all(row["thin_evidence"] == 1 for row in contexts)


def test_banknifty_explanation_contains_required_inputs(db: Any, paper_config: Any) -> None:
    session = IntradaySession(db, paper_config, now_fn=lambda: NOW)
    session.start()
    session.activate()
    results = _run_stories(session, _fresh_stories())
    session.finish()

    proposals = [
        row
        for row in _outputs(results, "TradeProposal")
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
    assert explanation["event_code"] == "M:3F"
    assert explanation["driver_key"] == FRESH_DRIVER
    rsi = json.loads(explanation["rsi_json"])
    assert rsi["source"] == "fixture"
    chain = json.loads(explanation["chain_json"])
    assert chain["source_label"] == "fixture"
    assert chain["lot_size"] == 30
    assert chain["ric"] == ".NSEBANK"
    assert chain["weekly_expiry"] == "none"
    assert chain["monthly_expiry_rule"] == "last Tuesday"
    assert chain["expiry"] == "2026-12-29"
    for field in (
        "risk_reason_codes_json",
        "decision_reason_codes_json",
        "main_index_reason_codes_json",
        "central_reason_codes_json",
        "reason_codes_json",
    ):
        assert isinstance(json.loads(explanation[field]), list)


def test_banknifty_rsi_veto_zero_lot_is_explained(db: Any, paper_config: Any) -> None:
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


def test_banknifty_monthly_chain_rules_and_config_isolation(config_dir: Path) -> None:
    config = load_config("paper", config_dir=config_dir)
    adapter = BankniftyChainAdapter(config)
    chain = adapter.chain(SESSION_DATE)

    assert len(chain.quotes) == 2
    assert all(quote.lot_size == 30 for quote in chain.quotes)
    assert all(quote.expiry == "2026-12-29" for quote in chain.quotes)
    assert monthly_expiry(SESSION_DATE).weekday() == 1
    assert adapter.context(SESSION_DATE)["weekly_expiry"] == "none"
    assert adapter.context(SESSION_DATE)["monthly_expiry_rule"] == "last Tuesday"
    assert adapter.context(SESSION_DATE)["source_label"] == "fixture"
    assert adapter.context(SESSION_DATE)["chain"] == "0#.NSEBANK"

    indices_path = config_dir / "indices.toml"
    text = indices_path.read_text(encoding="utf-8")
    nifty_changed = text.replace("lot_size = 65", "lot_size = 66")
    indices_path.write_text(nifty_changed, encoding="utf-8")
    isolated = load_config("paper", config_dir=config_dir)
    assert BankniftyChainAdapter(isolated).chain(SESSION_DATE).quotes[0].lot_size == 30

    bank_changed = nifty_changed.replace("lot_size = 30", "lot_size = 31")
    indices_path.write_text(bank_changed, encoding="utf-8")
    broken = load_config("paper", config_dir=config_dir)
    with pytest.raises(BankniftyConfigError):
        BankniftyChainAdapter(broken)


def test_enrichment_rejects_unsupported_or_missing_index(db: Any) -> None:
    with pytest.raises(EnrichmentError):
        IndexEnricher(db, "finnifty")
    with pytest.raises(EnrichmentError):
        IndexEnricher(db, "sensex")
    wrapper = NiftyEnricher(db)
    assert wrapper.index == "nifty"


def test_lseg_boundary_emits_banknifty_stories_only(
    db: Any, paper_config: Any
) -> None:
    stories = _seed_banknifty_stories(db)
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
        object(), lambda *args: (stories, coverage), paper_config, db=db, index="banknifty"
    )
    boundary = asyncio.run(source.poll())

    assert len(boundary) == 2
    assert source.last_result.counts["metadata_calls"] == 0
    for story in boundary:
        assert story["index"] == "banknifty"
        assert story["thin_evidence"] is True
        assert story["metadata_source"] == "stored_context"
        assert story["driver_key"].endswith("|NONE")

    with pytest.raises(ValueError):
        LsegNewsPollSource(
            object(), lambda *args: ([], None), paper_config, db=db, index="finnifty"
        )


def test_replay_is_byte_identical_and_calls_no_classifier(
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
    assert any(row["output_type"] == "BankniftyProposalExplanation" for row in stored_rows)


def test_explain_missing_banknifty_id_exits_nonzero() -> None:
    result = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts" / "index_runner.py"),
            "--index",
            "banknifty",
            "--explain",
            "definitely-missing-proposal-id",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode != 0
    assert "no stored BANKNIFTY proposal" in result.stderr


def test_runner_rejects_finnifty_and_sensex() -> None:
    for index in ("finnifty", "sensex"):
        result = subprocess.run(
            [
                sys.executable,
                str(ROOT / "scripts" / "index_runner.py"),
                "--index",
                index,
                "--self-test",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        assert result.returncode != 0
        assert "invalid choice" in result.stderr
