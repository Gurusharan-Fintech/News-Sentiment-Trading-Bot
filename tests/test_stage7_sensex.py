"""Stage 7D: SENSEX shadow-only enrichment and explainability.

The static constituent block is verified from the official BSE scrip-wise
weightage page. This test file checks provenance and behavior offline. It does
not call a broker, an LLM provider or a live option-chain source.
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

from app.clock import UTC
from app.config import load_config
from app.indexes import (
    BankniftyEnricher,
    FinniftyEnricher,
    NiftyEnricher,
    SensexChainAdapter,
    SensexConfigError,
    SensexEnricher,
    sync_static_constituents,
    validate_sensex_config,
)
from app.indexes.rsi import FixtureRsiProvider
from app.intraday import IntradaySession, LsegNewsPollSource
from app.news.ingest import Coverage, Story
from app.news.sentiment import LexiconClassifier

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 12, 3, 4, 0, tzinfo=UTC)
FACTSHEET_URL = (
    "https://www.bseindia.com/sensex/Indices_ScripWeightage?iname=SENSEX&index_code=16"
)
HDFC_DRIVER = "P:4295873232|M:3F"


def _fresh_stories(count: int = 5) -> list[dict[str, Any]]:
    permid = "4295873232"
    constituent = {
        "ric": "HDBK.NS",
        "name": "HDFC Bank Ltd.",
        "weight": 13.22,
        "permid": permid,
    }
    return [
        {
            "story_id": f"SX-FRESH-{number:03d}",
            "index": "sensex",
            "headline": "SYNTHETIC_FILL SENSEX constituent profit surge and margins expand",
            "published_at": (NOW - timedelta(seconds=10)).isoformat(),
            "source_code": "NS:RTRS/SYNTHETIC_FILL",
            "subject_codes": [f"P:{permid}", "M:3F", "G:5B"],
            "permids": [f"P:{permid}"],
            "weight": 13.22,
            "novelty": False,
            "event_code": "M:3F",
            "driver_key": HDFC_DRIVER,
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


def _seed_story(
    db: Any,
    story_id: str,
    headline: str,
    permid_code: str,
    ric: str = "HDBK.NS",
    weight: float = 13.22,
    route_index: str = "sensex",
) -> Story:
    moment = NOW - timedelta(minutes=5)
    db.upsert_news_item(story_id, moment, "NS:RTRS", headline, NOW)
    db.save_story_meta(story_id, [permid_code, "M:3F", "G:5B"], [permid_code[2:]], NOW)
    db.save_routing(story_id, route_index, "entity", ric, weight, NOW, permid_code)
    return Story(story_id, moment, "NS:RTRS", headline)


def _outputs(results: list[dict[str, Any]], output_type: str) -> list[dict[str, Any]]:
    return [row["output"] for row in results if row["output_type"] == output_type]


def _run_stories(session: IntradaySession, stories: list[dict[str, Any]]) -> list[dict[str, Any]]:
    async def run() -> list[dict[str, Any]]:
        for story in stories:
            await session.publish_story("sensex", story)
        return await session.process_stories()

    return asyncio.run(run())


def test_factsheet_provenance_and_static_constituents(paper_config: Any) -> None:
    spec = validate_sensex_config(paper_config)
    static = spec.static_constituents
    assert static.source == "bse_factsheet"
    assert static.source_url == FACTSHEET_URL
    assert static.as_of == "2026-11-30"
    assert static.last_verified == "2026-12-04"
    assert len(static.constituents) == 30
    assert len({item.oa_permid for item in static.constituents}) == 30
    assert len({item.ric for item in static.constituents}) == 30
    assert all(item.ric and item.ric.endswith(".NS") for item in static.constituents)
    assert all(item.weight > 0 for item in static.constituents)
    assert sum(item.weight for item in static.constituents) == pytest.approx(100.03, abs=0.01)


def test_sync_static_constituents_stores_verified_rows(db: Any, paper_config: Any) -> None:
    count = sync_static_constituents(db, paper_config)
    assert count == 30
    rows = db.get_constituents("sensex")
    assert len(rows) == 30
    assert all(row["source"] == "bse_factsheet" for row in rows)
    assert all(row["as_of"] == "2026-11-30" for row in rows)
    assert any(row["permid"] == "4295873232" and row["ric"] == "HDBK.NS" for row in rows)


def test_exact_permid_routing_and_no_false_route(db: Any, paper_config: Any) -> None:
    sync_static_constituents(db, paper_config)
    true_story = _seed_story(
        db,
        "urn:sensex:real:HDFC",
        "HDFC BANK LTD - PROFIT SURGE",
        "P:4295873232",
    )
    false_story = _seed_story(
        db,
        "urn:sensex:real:OTHER",
        "UNRELATED COMPANY - PROFIT SURGE",
        "P:9999999999",
        ric="UNKN.NS",
        weight=1.0,
        route_index="nifty",
    )
    result = SensexEnricher(db).enrich([true_story, false_story])

    assert len(result.stories) == 1
    assert result.counts["metadata_calls"] == 0
    item = result.stories[0]
    assert item.index == "sensex"
    assert item.driver_key == HDFC_DRIVER
    assert item.event_code == "M:3F"
    assert item.thin_evidence is True
    boundary = item.to_boundary()
    assert boundary["matched_constituents"][0]["permid"] == "4295873232"
    assert boundary["weight"] == pytest.approx(13.22)


def test_thin_sensex_cluster_writes_shadow_decision_without_proposal(
    db: Any, paper_config: Any
) -> None:
    sync_static_constituents(db, paper_config)
    result = SensexEnricher(db).enrich(
        [
            _seed_story(
                db,
                "urn:sensex:thin:1",
                "HDFC BANK LTD - PROFIT SURGE",
                "P:4295873232",
            )
        ]
    )
    session = IntradaySession(db, paper_config, now_fn=lambda: NOW)
    session.start()
    session.activate()
    results = _run_stories(session, [item.to_boundary() for item in result.stories])
    session.finish()

    assert len(session.registry) == 22
    assert not _outputs(results, "TradeProposal")
    assert not _outputs(results, "IndexDecision")
    assert not _outputs(results, "PortfolioClearance")
    assert db.execution_reports_for(session.session_id) == []
    assert _outputs(results, "SensexThinEvidence")
    shadow = db.sensex_shadow_decisions_for(session.session_id)
    assert len(shadow) == 1
    assert json.loads(shadow[0]["reason_codes_json"]) == ["SHADOW_INDEX", "THIN_EVIDENCE"]


def test_every_sensex_shadow_decision_is_explainable(db: Any, paper_config: Any) -> None:
    sync_static_constituents(db, paper_config)
    session = IntradaySession(db, paper_config, now_fn=lambda: NOW)
    session.start()
    session.activate()
    results = _run_stories(session, _fresh_stories())
    session.finish()

    assert not _outputs(results, "TradeProposal")
    assert not _outputs(results, "IndexDecision")
    assert db.execution_reports_for(session.session_id) == []
    rows = db.sensex_shadow_decisions_for(session.session_id)
    assert len(rows) == 1
    row = rows[0]
    assert row["event_code"] == "M:3F"
    assert row["driver_key"] == HDFC_DRIVER
    assert json.loads(row["story_ids_json"]) == [f"SX-FRESH-{n:03d}" for n in range(1, 6)]
    assert json.loads(row["permids_json"]) == ["P:4295873232"]
    assert json.loads(row["matched_constituents_json"])[0]["ric"] == "HDBK.NS"
    assert all(item["synthetic_fill"] for item in json.loads(row["sentiment_inputs_json"]))
    assert json.loads(row["rsi_json"])["source"] == "fixture"
    chain = json.loads(row["chain_json"])
    assert chain["source_label"] == "unavailable"
    assert chain["lot_size"] == 20
    for field in (
        "risk_reason_codes_json",
        "decision_reason_codes_json",
        "main_index_reason_codes_json",
        "reason_codes_json",
    ):
        assert isinstance(json.loads(row[field]), list)
    assert "SHADOW_INDEX" in json.loads(row["main_index_reason_codes_json"])


def test_sensex_rsi_veto_is_recorded_in_shadow_decision(db: Any, paper_config: Any) -> None:
    sync_static_constituents(db, paper_config)
    session = IntradaySession(
        db,
        paper_config,
        now_fn=lambda: NOW,
        rsi_provider=FixtureRsiProvider(90.0),
    )
    session.start()
    session.activate()
    _run_stories(session, _fresh_stories())
    session.finish()

    decision = _outputs(session.results, "OpportunityDecision")[0]
    assert "RSI_VETO" in decision["gates_failed"]
    assert not _outputs(session.results, "TradeProposal")
    row = db.sensex_shadow_decisions_for(session.session_id)[0]
    assert "RSI_VETO" in json.loads(row["decision_reason_codes_json"])
    assert json.loads(row["rsi_json"])["source"] == "fixture"


def test_sensex_shadow_config_is_isolated(config_dir: Path) -> None:
    config = load_config("paper", config_dir=config_dir)
    adapter = SensexChainAdapter(config)
    context = adapter.context(NOW.date())

    assert context["source_label"] == "unavailable"
    assert context["ric"] == ".BSESN"
    assert context["chain"] == "0#.BSESN"
    assert context["lot_size"] == 20
    assert context["weekly_expiry"] == "Thursday"
    assert context["expiry"] == "unavailable"

    indices_path = config_dir / "indices.toml"
    text = indices_path.read_text(encoding="utf-8")
    other_changed = text.replace("lot_size = 65", "lot_size = 66")
    other_changed = other_changed.replace("lot_size = 30", "lot_size = 31")
    other_changed = other_changed.replace("lot_size = 60", "lot_size = 61")
    indices_path.write_text(other_changed, encoding="utf-8")
    isolated = load_config("paper", config_dir=config_dir)
    assert SensexChainAdapter(isolated).context(NOW.date())["lot_size"] == 20

    sensex_changed = other_changed.replace("lot_size = 20", "lot_size = 21")
    indices_path.write_text(sensex_changed, encoding="utf-8")
    broken = load_config("paper", config_dir=config_dir)
    with pytest.raises(SensexConfigError):
        SensexChainAdapter(broken)


def test_enrichment_wrappers_stay_stable_and_sensex_is_supported(db: Any) -> None:
    assert NiftyEnricher(db).index == "nifty"
    assert BankniftyEnricher(db).index == "banknifty"
    assert FinniftyEnricher(db).index == "finnifty"
    assert SensexEnricher(db).index == "sensex"


def test_lseg_boundary_emits_only_exact_sensex_routes(
    db: Any, paper_config: Any
) -> None:
    sync_static_constituents(db, paper_config)
    true_story = _seed_story(
        db,
        "urn:sensex:boundary:HDFC",
        "HDFC BANK LTD - PROFIT SURGE",
        "P:4295873232",
    )
    false_story = _seed_story(
        db,
        "urn:sensex:boundary:OTHER",
        "UNRELATED COMPANY - PROFIT SURGE",
        "P:9999999999",
        ric="UNKN.NS",
        weight=1.0,
        route_index="nifty",
    )
    coverage = Coverage(
        requested_start=NOW - timedelta(minutes=1),
        requested_end=NOW,
        covered=True,
        pages=1,
        rows=2,
        first=true_story.published_at,
        last=false_story.published_at,
    )
    source = LsegNewsPollSource(
        object(), lambda *args: ([true_story, false_story], coverage),
        paper_config, db=db, index="sensex",
    )
    boundary = asyncio.run(source.poll())

    assert len(boundary) == 1
    assert boundary[0]["index"] == "sensex"
    assert boundary[0]["driver_key"] == HDFC_DRIVER
    assert source.last_result.counts["metadata_calls"] == 0


def test_replay_is_byte_identical_and_calls_no_classifier(
    db: Any, paper_config: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    sync_static_constituents(db, paper_config)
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
    assert any(row["output_type"] == "SensexShadowDecision" for row in stored_rows)
    assert not any(row["output_type"] == "TradeProposal" for row in stored_rows)


def test_runner_rejects_sensex_proposal_explain_and_missing_shadow_id() -> None:
    for args in (
        ["--index", "sensex", "--explain", "anything"],
        ["--index", "sensex", "--explain-shadow", "missing-shadow-id"],
    ):
        result = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "index_runner.py"), *args],
            capture_output=True,
            text=True,
            check=False,
        )
        assert result.returncode != 0
    result = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts" / "index_runner.py"),
            "--index",
            "sensex",
            "--explain",
            "anything",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert "shadow mode" in result.stderr
