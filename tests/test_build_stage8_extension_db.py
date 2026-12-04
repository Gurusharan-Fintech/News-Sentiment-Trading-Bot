"""Tests for Stage 8 extension metadata derivation."""

from __future__ import annotations

import importlib.util
import json
import sqlite3
import sys
from datetime import UTC, datetime
from pathlib import Path

from app.ratelimit import RateLimiter
from app.store import Database

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "build_stage8_extension_db", ROOT / "scripts" / "build_stage8_extension_db.py"
)
assert SPEC is not None and SPEC.loader is not None
build_stage8_extension_db = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = build_stage8_extension_db
SPEC.loader.exec_module(build_stage8_extension_db)


def test_relevant_story_permids_uses_verified_query_and_marks_utc_resolution(
    tmp_path: Path, monkeypatch
) -> None:
    original = tmp_path / "original.db"
    original_db = Database(original).connect()
    for position, permid in enumerate(("1", "2")):
        original_db._write(
            "INSERT INTO index_constituents"
            " (index_name, ric, name, weight, as_of, permid, source)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("nifty", f"RIC{position}", f"name{position}", 1.0, "2026-09-01", permid, "discovery"),
        )
    original_db.close()
    monkeypatch.setattr(build_stage8_extension_db, "ORIGINAL_DB", original)

    queries: list[str] = []

    def fake_fetch_archive(ld, limiter, start, end, *, query, count, max_pages):
        del ld, limiter, start, end, count, max_pages
        queries.append(query)
        if "P:1" in query:
            rows = [
                {"story_id": "S:1", "source_code": "NS:RTRS"},
                {"story_id": "S:2", "source_code": "NS:RTRS"},
            ]
        else:
            rows = [{"story_id": "S:2", "source_code": "NS:RTRS"}]
        return rows, {"coverage_complete": True, "capped": False, "page_count": 1}

    monkeypatch.setattr(build_stage8_extension_db, "fetch_archive", fake_fetch_archive)
    manifest = {
        "start_utc": "2026-09-01T00:00:00+00:00",
        "end_utc": "2026-12-05T00:00:00+00:00",
        "count": 2500,
    }

    evidence, stats = build_stage8_extension_db._relevant_story_permids(
        object(), RateLimiter(per_day=100), manifest, {"S:1", "S:2", "S:3"}
    )

    assert queries == ["(P:1) AND source:RTRS", "(P:2) AND source:RTRS"]
    assert evidence["S:1"].permids == frozenset({"1"})
    assert evidence["S:2"].permids == frozenset({"1", "2"})
    assert "S:3" not in evidence
    assert all(item.resolved_at.tzinfo is not None for item in evidence.values())
    assert len(stats) == 2


def test_derive_metadata_merges_cached_codes_without_inventing_any(tmp_path: Path) -> None:
    original = tmp_path / "original.db"
    connection = sqlite3.connect(original)
    connection.execute(
        "CREATE TABLE story_meta ("
        " story_id TEXT PRIMARY KEY, subject_codes_json TEXT, permids_json TEXT,"
        " resolved_at TEXT, attempts INTEGER)"
    )
    old = datetime(2026, 9, 1, tzinfo=UTC)
    connection.execute(
        "INSERT INTO story_meta VALUES (?, ?, ?, ?, ?)",
        ("S:1", '["M:1", "P:9"]', '["9"]', old.isoformat(), 1),
    )
    connection.commit()
    connection.close()

    target = Database(tmp_path / "extension.db").connect()
    later = datetime(2026, 10, 1, tzinfo=UTC)
    evidence = {
        "S:1": build_stage8_extension_db.PermidEvidence(frozenset({"1"}), later),
        "S:2": build_stage8_extension_db.PermidEvidence(frozenset({"2"}), later),
    }

    codes, resolved, cache_hits = build_stage8_extension_db._derive_metadata(
        target, Database(original).connect(), evidence
    )

    assert codes["S:1"] == {"P:1", "P:9", "M:1"}
    assert codes["S:2"] == {"P:2"}
    assert resolved["S:1"] == later
    assert cache_hits == 1
    stored = target._rows("SELECT subject_codes_json, permids_json FROM story_meta WHERE story_id = 'S:1'")
    assert stored[0]["subject_codes_json"] == '["M:1", "P:1", "P:9"]'
    assert stored[0]["permids_json"] == '["1", "9"]'
    target.close()


def test_relevant_story_permids_resumes_completed_queries(tmp_path: Path, monkeypatch) -> None:
    original = tmp_path / "original.db"
    original_db = Database(original).connect()
    for position, permid in enumerate(("1", "2")):
        original_db._write(
            "INSERT INTO index_constituents"
            " (index_name, ric, name, weight, as_of, permid, source)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("nifty", f"RIC{position}", f"name{position}", 1.0, "2026-09-01", permid, "discovery"),
        )
    original_db.close()
    monkeypatch.setattr(build_stage8_extension_db, "ORIGINAL_DB", original)

    evidence_path = tmp_path / "query_evidence.json"
    evidence_path.write_text(
        json.dumps(
            {
                "queries": [
                    {
                        "permid": "1",
                        "query": "(P:1) AND source:RTRS",
                        "resolved_at_utc": "2026-09-02T00:00:00+00:00",
                        "matched_story_ids": ["S:1"],
                        "coverage_complete": True,
                        "capped": False,
                    }
                ]
            }
        ),
        encoding="utf-8",
    )

    queries: list[str] = []

    def fake_fetch_archive(ld, limiter, start, end, *, query, count, max_pages):
        del ld, limiter, start, end, count, max_pages
        queries.append(query)
        return (
            [{"story_id": "S:2", "source_code": "NS:RTRS"}],
            {"coverage_complete": True, "capped": False, "page_count": 1},
        )

    monkeypatch.setattr(build_stage8_extension_db, "fetch_archive", fake_fetch_archive)
    manifest = {
        "start_utc": "2026-09-01T00:00:00+00:00",
        "end_utc": "2026-12-05T00:00:00+00:00",
        "count": 2500,
        "named_source": "LSEG Desktop news headlines, source:RTRS",
    }

    evidence, stats = build_stage8_extension_db._relevant_story_permids(
        object(),
        RateLimiter(per_day=100),
        manifest,
        {"S:1", "S:2"},
        resume_path=evidence_path,
    )

    assert queries == ["(P:2) AND source:RTRS"]
    assert evidence["S:1"].permids == frozenset({"1"})
    assert evidence["S:2"].permids == frozenset({"2"})
    assert len(stats) == 2


def test_relevant_story_permids_retries_transient_vendor_error(tmp_path: Path, monkeypatch) -> None:
    original = tmp_path / "original.db"
    original_db = Database(original).connect()
    original_db._write(
        "INSERT INTO index_constituents"
        " (index_name, ric, name, weight, as_of, permid, source)"
        " VALUES (?, ?, ?, ?, ?, ?, ?)",
        ("nifty", "RIC", "name", 1.0, "2026-09-01", "1", "discovery"),
    )
    original_db.close()
    monkeypatch.setattr(build_stage8_extension_db, "ORIGINAL_DB", original)
    monkeypatch.setattr(build_stage8_extension_db.time, "sleep", lambda seconds: None)

    attempts = 0

    def fake_fetch_archive(ld, limiter, start, end, *, query, count, max_pages):
        del ld, limiter, start, end, query, count, max_pages
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise RuntimeError("ReadTimeout('timed out')")
        return (
            [{"story_id": "S:1", "source_code": "NS:RTRS"}],
            {"coverage_complete": True, "capped": False, "page_count": 1},
        )

    monkeypatch.setattr(build_stage8_extension_db, "fetch_archive", fake_fetch_archive)
    manifest = {
        "start_utc": "2026-09-01T00:00:00+00:00",
        "end_utc": "2026-12-05T00:00:00+00:00",
        "count": 2500,
        "named_source": "LSEG Desktop news headlines, source:RTRS",
    }

    evidence, stats = build_stage8_extension_db._relevant_story_permids(
        object(), RateLimiter(per_day=100), manifest, {"S:1"}
    )

    assert attempts == 2
    assert evidence["S:1"].permids == frozenset({"1"})
    assert stats[0]["retry_errors"] == ["attempt 1: RuntimeError: ReadTimeout('timed out')"]
