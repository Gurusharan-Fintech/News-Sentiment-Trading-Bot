"""Stage 7C: FINNIFTY-only enrichment, explainability and config isolation.

Every test is offline. The "real stored stories" are exact ids, headlines,
PermIDs and weights copied from the Stage 4 SQLite rows for 2026-12-03; they are
seeded into an isolated database so CI does not depend on the local gitignored
file.

What this file does not test: live trading, broker calls, an LLM provider or
SENSEX.
"""

from __future__ import annotations

import asyncio
import json
import subprocess
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from app.agents.base import contract_id
from app.clock import UTC
from app.config import load_config
from app.indexes import (
    BankniftyEnricher,
    FinniftyChainAdapter,
    FinniftyConfigError,
    FinniftyEnricher,
    IndexEnricher,
    NiftyEnricher,
)
from app.indexes.enrichment import EnrichmentError
from app.indexes.finnifty import FinniftyExpiryError, monthly_expiry
from app.indexes.rsi import FixtureRsiProvider
from app.intraday import IntradaySession, LsegNewsPollSource
from app.news.ingest import Coverage, Story
from app.news.sentiment import LexiconClassifier

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 12, 3, 4, 0, tzinfo=UTC)
SESSION_DATE = NOW.date()
FRESH_DRIVER = "P:4295873232|M:3F"
REAL_CONSTITUENTS = (
    ("HDBK.NS", "HDFC Bank Limited", 26.684496, "4295873232"),
    ("ICBK.NS", "ICICI Bank Limited", 23.077976, "4295873612"),
    ("SBI.NS", "State Bank of India", 9.03385, "4295873809"),
    ("AXBK.NS", "Axis Bank Limited", 8.554169, "4295873131"),
    ("KTKM.NS", "Kotak Mahindra Bank Ltd", 7.482005, "4295872395"),
    ("BJFN.NS", "Bajaj Finance Limited", 6.015428, "4295872608"),
    ("SHMF.NS", "Shriram Finance Limited", 3.413286, "4295873624"),
    ("BSEL.NS", "BSE Ltd", 3.273718, "4298008022"),
    ("BJFS.NS", "Bajaj Finserv Ltd", 2.11996, "4298008737"),
    ("JIOF.NS", "Jio Financial Services Limited", 1.569533, "5000065333"),
    ("SBIL.NS", "SBI Life Insurance Company Ltd", 1.527062, "5000057319"),
    ("CHLA.NS", "Cholamandalam Investment and Finance Company Ltd", 1.487454, "4295872567"),
    ("HDFL.NS", "HDFC Life Insurance Company Ltd", 1.092005, "4295994245"),
    ("MAXI.NS", "Max Financial Services Ltd", 0.94765, "4295873797"),
    ("PWFC.NS", "Power Finance Corporation Ltd", 0.945288, "4295873483"),
    ("ICIL.NS", "ICICI Lombard General Insurance Company Ltd", 0.794193, "4298490816"),
    ("RECM.NS", "REC Limited", 0.743676, "4295873659"),
    ("MUTT.NS", "Muthoot Finance Ltd", 0.537716, "4298355438"),
    ("LICH.NS", "LIC Housing Finance Ltd", 0.350875, "4295874120"),
    ("SBIC.NS", "SBI Cards and Payment Services Ltd", 0.349659, "5000608755"),
)
REAL_STORIES = (
    (
        "urn:newsml:reuters.com:20261202:nL6N47D06J:1",
        "India Morning Newsletter, December 2",
        "2026-12-02T02:50:56+00:00",
        ("P:4298008022", "M:NP", "G:5B"),
        "BSEL.NS",
        3.2737,
        "P:4298008022",
    ),
    (
        "urn:newsml:reuters.com:20261202:nL4N47D0B5:4",
        "India's IIFCL accepts bids for 5-year debut dollar debt sale, bankers say",
        "2026-12-02T03:29:35+00:00",
        ("P:4295873483", "P:4297944877", "M:3EL", "G:5B"),
        "PWFC.NS",
        0.9453,
        "P:4295873483",
    ),
    (
        "urn:newsml:reuters.com:20261202:nFWN47D0AJ:1",
        "BSE - APPROVAL FROM SEBI FOR DERIVATIVE CONTRACTS ON MSCI BSE INDIA INDEX",
        "2026-12-02T12:00:29.318000+00:00",
        ("P:4298008022", "M:2D0", "G:5B"),
        "BSEL.NS",
        3.2737,
        "P:4298008022",
    ),
    (
        "urn:newsml:reuters.com:20261203:nL6N47E01X:6",
        "RPT-BREAKINGVIEWS-Tata Steel deal exposes go-it-alone adviser hubris",
        "2026-12-03T00:42:14+00:00",
        ("P:4295872395", "P:4295872420", "M:3DC", "M:NP", "G:5B"),
        "KTKM.NS",
        7.482,
        "P:4295872395",
    ),
)


def _seed_finnifty_stories(db: Any, count: int = 4) -> list[Story]:
    db.replace_constituents("finnifty", REAL_CONSTITUENTS, "2026-12-03", "discovery")
    stories: list[Story] = []
    for story_id, headline, published, codes, ric, weight, reason_detail in REAL_STORIES[:count]:
        moment = datetime.fromisoformat(published)
        db.upsert_news_item(story_id, moment, "NS:RTRS", headline, NOW)
        db.save_story_meta(
            story_id, codes, [code[2:] for code in codes if code.startswith("P:")], NOW
        )
        db.save_routing(story_id, "finnifty", "entity", ric, weight, NOW, reason_detail)
        stories.append(Story(story_id, moment, "NS:RTRS", headline))
    return stories


def _fresh_stories(count: int = 5) -> list[dict[str, Any]]:
    permid = "4295873232"
    constituent = {
        "ric": "HDBK.NS",
        "name": "HDFC Bank Limited",
        "weight": 26.684496,
        "permid": permid,
    }
    return [
        {
            "story_id": f"FIN-FRESH-{number:03d}",
            "index": "finnifty",
            "headline": "SYNTHETIC_FILL FINNIFTY constituent profit surge and margins expand",
            "published_at": (NOW - timedelta(seconds=10)).isoformat(),
            "source_code": "NS:RTRS/SYNTHETIC_FILL",
            "subject_codes": [f"P:{permid}", "M:3F", "G:5B"],
            "permids": [f"P:{permid}"],
            "weight": 26.684496,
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
            await session.publish_story("finnifty", story)
        return await session.process_stories()

    return asyncio.run(run())


def _assert_every_proposal_explained(
    db: Any, session: IntradaySession, results: list[dict[str, Any]]
) -> dict[str, Any]:
    proposal_ids = [contract_id(row) for row in _outputs(results, "TradeProposal")]
    rows = {
        str(row["proposal_id"]): row
        for row in db.finnifty_proposal_explanations_for(session.session_id)
    }
    assert set(proposal_ids) == set(rows)
    return rows


def test_real_stored_finnifty_stories_route_by_exact_permid(db: Any) -> None:
    stories = _seed_finnifty_stories(db)
    result = FinniftyEnricher(db).enrich(stories)

    assert len(result.stories) == 4
    assert result.counts["metadata_calls"] == 0
    assert result.counts["suppressed"] == 0
    assert result.drivers == {
        "P:4298008022|NONE": 2,
        "P:4295873483|NONE": 1,
        "P:4295872395|NONE": 1,
    }
    for item in result.stories:
        assert item.index == "finnifty"
        assert item.event_code == "NONE"
        assert item.thin_evidence is True
        assert item.metadata_source == "stored_context"
        boundary = item.to_boundary()
        assert boundary["index"] == "finnifty"
        assert boundary["route_reason_detail"] in {
            "P:4298008022",
            "P:4295873483",
            "P:4295872395",
        }
        assert boundary["matched_constituents"][0]["permid"] in {
            "4298008022",
            "4295873483",
            "4295872395",
        }


def test_finnifty_thin_cluster_produces_no_proposal(db: Any, paper_config: Any) -> None:
    stories = _seed_finnifty_stories(db)
    enriched = FinniftyEnricher(db).enrich(stories)
    assert all(item.thin_evidence for item in enriched.stories)

    session = IntradaySession(db, paper_config, now_fn=lambda: NOW)
    session.start()
    session.activate()
    results = _run_stories(session, [item.to_boundary() for item in enriched.stories])
    session.finish()

    assert len(session.registry) == 22
    assert not _outputs(results, "TradeProposal")
    thin = _outputs(results, "FinniftyThinEvidence")
    assert len(thin) == 3
    assert all(row["reason_code"] == "THIN_EVIDENCE" for row in thin)
    assert db.finnifty_proposal_explanations_for(session.session_id) == []
    contexts = db.finnifty_contexts_for(session.session_id)
    assert contexts
    assert all(row["thin_evidence"] == 1 for row in contexts)


def test_finnifty_explanation_contains_required_inputs(db: Any, paper_config: Any) -> None:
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
    assert chain["lot_size"] == 60
    assert chain["ric"] == ".NIFTYFIN"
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


def test_finnifty_rsi_veto_zero_lot_is_explained(db: Any, paper_config: Any) -> None:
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


def test_finnifty_monthly_chain_rules_and_config_isolation(config_dir: Path) -> None:
    config = load_config("paper", config_dir=config_dir)
    adapter = FinniftyChainAdapter(config)
    chain = adapter.chain(SESSION_DATE)

    assert len(chain.quotes) == 2
    assert all(quote.lot_size == 60 for quote in chain.quotes)
    assert all(quote.expiry == "2026-12-29" for quote in chain.quotes)
    assert monthly_expiry(date(2026, 12, 3)).isoformat() == "2026-12-29"
    assert monthly_expiry(date(2027, 2, 1)).isoformat() == "2027-02-23"
    with pytest.raises(FinniftyExpiryError):
        monthly_expiry(date(2027, 1, 4))

    context = adapter.context(SESSION_DATE)
    assert context["weekly_expiry"] == "none"
    assert context["monthly_expiry_rule"] == "last Tuesday"
    assert context["source_label"] == "fixture"
    assert context["chain"] == "0#.NIFTYFIN"
    assert context["documented_expiries"] == ["2026-12-29", "2027-01-25", "2027-02-23"]

    indices_path = config_dir / "indices.toml"
    text = indices_path.read_text(encoding="utf-8")
    other_changed = text.replace("lot_size = 65", "lot_size = 66")
    other_changed = other_changed.replace("lot_size = 30", "lot_size = 31")
    indices_path.write_text(other_changed, encoding="utf-8")
    isolated = load_config("paper", config_dir=config_dir)
    assert FinniftyChainAdapter(isolated).chain(SESSION_DATE).quotes[0].lot_size == 60

    finnifty_changed = other_changed.replace("lot_size = 60", "lot_size = 61")
    indices_path.write_text(finnifty_changed, encoding="utf-8")
    broken = load_config("paper", config_dir=config_dir)
    with pytest.raises(FinniftyConfigError):
        FinniftyChainAdapter(broken)


def test_enrichment_keeps_earlier_wrappers_and_rejects_sensex(db: Any) -> None:
    assert NiftyEnricher(db).index == "nifty"
    assert BankniftyEnricher(db).index == "banknifty"
    assert FinniftyEnricher(db).index == "finnifty"
    assert IndexEnricher(db, "sensex").index == "sensex"
    with pytest.raises(EnrichmentError):
        IndexEnricher(db, "unknown-index")


def test_lseg_boundary_emits_finnifty_stories_only(
    db: Any, paper_config: Any
) -> None:
    stories = _seed_finnifty_stories(db)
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
        object(), lambda *args: (stories, coverage), paper_config, db=db, index="finnifty"
    )
    boundary = asyncio.run(source.poll())

    assert len(boundary) == 4
    assert source.last_result.counts["metadata_calls"] == 0
    for story in boundary:
        assert story["index"] == "finnifty"
        assert story["thin_evidence"] is True
        assert story["metadata_source"] == "stored_context"
        assert story["driver_key"].endswith("|NONE")

    with pytest.raises(ValueError):
        LsegNewsPollSource(
            object(), lambda *args: ([], None), paper_config, db=db, index="unknown-index"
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
    assert any(row["output_type"] == "FinniftyProposalExplanation" for row in stored_rows)


def test_explain_missing_finnifty_id_exits_nonzero() -> None:
    result = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts" / "index_runner.py"),
            "--index",
            "finnifty",
            "--explain",
            "definitely-missing-proposal-id",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode != 0
    assert "no stored FINNIFTY proposal" in result.stderr


def test_runner_accepts_sensex_shadow_only() -> None:
    result = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts" / "index_runner.py"),
            "--index",
            "sensex",
            "--self-test",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0
    assert "sensex (shadow)" in result.stdout
    assert "proposals 0" in result.stdout
