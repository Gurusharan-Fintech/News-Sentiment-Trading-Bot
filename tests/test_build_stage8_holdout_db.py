"""Mock-only tests for the bounded Stage 8 holdout builder."""

from __future__ import annotations

import csv
import importlib.util
import sys
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load(name: str, relative: str) -> Any:
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


build_stage8_holdout_db = _load(
    "build_stage8_holdout_db", "scripts/build_stage8_holdout_db.py"
)
lseg_client = sys.modules["lseg_client"]


def test_resolve_path_makes_relative_job_paths_project_relative() -> None:
    assert build_stage8_holdout_db._resolve_path("data/stage8_holdout/sentiment.db") == (
        ROOT / "data/stage8_holdout/sentiment.db"
    )
    absolute = ROOT / "reports/absolute.json"
    assert build_stage8_holdout_db._resolve_path(absolute) == absolute


def test_evidence_key_is_stable() -> None:
    assert build_stage8_holdout_db._evidence_key("2024-09-02", "123") == "2024-09-02|123"


def test_normalise_text_and_candidate_rule() -> None:
    from app.news.ingest import Story

    assert build_stage8_holdout_db._normalise_text("HDFC Bank, Limited!") == "HDFC BANK LIMITED"
    stories = [
        Story("S:1", datetime.now(UTC), "NS:RTRS", "HDFC Bank Limited reports a result"),
        Story("S:2", datetime.now(UTC), "NS:RTRS", "Markets open steady"),
    ]
    names = [("P:1", "HDFC Bank Limited"), ("P:2", "ICICI Bank Limited")]

    matches = build_stage8_holdout_db._candidate_matches(stories, names)

    assert matches == {"P:1": ["S:1"]}


def test_derive_evidence_uses_only_allowed_candidate_keys() -> None:
    boundary = datetime(2024, 9, 2, 3, 30, tzinfo=UTC)
    published = datetime(2024, 9, 2, 1, 0, tzinfo=UTC)
    records = {
        "2024-09-02|P:1": {
            "session_date": "2024-09-02",
            "permid": "P:1",
            "resolved_at_utc": boundary.isoformat(),
            "matched_story_ids": ["S:1"],
        },
        "2024-09-02|P:2": {
            "session_date": "2024-09-02",
            "permid": "P:2",
            "resolved_at_utc": boundary.isoformat(),
            "matched_story_ids": ["S:2"],
        },
    }

    evidence, used = build_stage8_holdout_db._derive_evidence(
        records, {"S:1", "S:2"}, {"2024-09-02|P:1"}
    )

    assert set(evidence) == {"S:1"}
    assert [row["permid"] for row in used] == ["P:1"]
    assert evidence["S:1"].boundary == boundary
    assert published < boundary


def _plan(day: date, permids: tuple[str, ...]) -> Any:
    boundary = datetime.combine(day, datetime.min.time(), tzinfo=UTC) + timedelta(
        hours=3, minutes=30
    )
    return build_stage8_holdout_db.DayPlan(
        day=day,
        window_start=boundary - timedelta(hours=24),
        boundary=boundary,
        window_story_ids=("S:1",),
        matches={permid: ["S:1"] for permid in permids},
        candidates=permids,
        skipped=(),
    )


def test_bounded_stop_after_max_queries_is_resumable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[dict[str, Any]] = []

    def fake_fetch(
        ld: Any,
        limiter: Any,
        start: Any,
        end: Any,
        **kwargs: Any,
    ) -> tuple[list[dict[str, str]], dict[str, Any]]:
        calls.append(kwargs)
        return [], {"capped": False, "coverage_complete": True}

    monkeypatch.setattr(build_stage8_holdout_db, "fetch_archive", fake_fetch)
    result = build_stage8_holdout_db._collect_queries(
        object(),
        [_plan(date(2024, 9, 2), ("P:1", "P:2"))],
        {"S:1"},
        {},
        tmp_path / "evidence.jsonl",
        permid_count=250,
        daily_cap=100,
        max_queries=1,
        max_runtime_minutes=30,
        session_state="OpenState.Opened",
    )

    assert result.new_queries == 1
    assert result.stop_reason == "max_queries"
    assert len(calls) == 1
    assert result.day_records[0]["queried_permids"] == ["P:1"]
    assert (tmp_path / "evidence.jsonl").exists()


def test_host_absent_stops_immediately_without_retry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[int] = []

    def fail_fetch(*args: Any, **kwargs: Any) -> None:
        calls.append(1)
        raise lseg_client.LsegClientError("host absent")

    monkeypatch.setattr(build_stage8_holdout_db, "fetch_archive", fail_fetch)

    with pytest.raises(build_stage8_holdout_db.HostUnavailable, match="host outside the builder"):
        build_stage8_holdout_db._collect_queries(
            object(),
            [_plan(date(2024, 9, 2), ("P:1",))],
            {"S:1"},
            {},
            tmp_path / "evidence.jsonl",
            permid_count=250,
            daily_cap=100,
            max_queries=10,
            max_runtime_minutes=30,
            session_state="OpenState.Opened",
        )

    assert len(calls) == 1


def test_builder_has_no_automatic_overnight_wait_or_retry_loop() -> None:
    source = (ROOT / "scripts/build_stage8_holdout_db.py").read_text(encoding="utf-8")
    assert "_wait_until_next_utc_day" not in source
    assert "time.sleep" not in source
    assert "import time" not in source
    assert "for attempt in" not in source
    assert "open_session" not in source
    assert "get_historical_price_summaries" not in source
    assert "Definition(" not in source


def test_resume_flag_is_required() -> None:
    assert build_stage8_holdout_db.main([]) == 2


def test_session_days_require_d_and_d1_inputs(tmp_path: Path) -> None:
    prices = tmp_path / "prices.csv"
    with prices.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["date", "ric", "close"])
        writer.writeheader()
        for day in ("2024-09-01", "2024-09-02", "2024-09-03"):
            for ric in (".NSEI", ".NSEBANK", ".NIFTYFIN"):
                writer.writerow({"date": day, "ric": ric, "close": "100.0"})
    manifest = tmp_path / "manifest.csv"
    with manifest.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["source_date"])
        writer.writeheader()
        for day in ("2024-09-02", "2024-09-03"):
            writer.writerow({"source_date": day})

    days = build_stage8_holdout_db._session_days(prices, manifest)

    assert days == [date(2024, 9, 1), date(2024, 9, 2)]
