"""Tests for the reproducible LSEG archive fetch."""

from __future__ import annotations

import hashlib
import importlib.util
from datetime import datetime
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "fetch_news_archive", ROOT / "scripts" / "fetch_news_archive.py"
)
assert SPEC is not None and SPEC.loader is not None
fetch_news_archive = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(fetch_news_archive)

from app.ratelimit import RateLimiter


class FakeNews:
    def __init__(self, frames: list[pd.DataFrame]) -> None:
        self.frames = frames
        self.calls: list[dict[str, object]] = []

    def get_headlines(self, **kwargs: object) -> pd.DataFrame:
        self.calls.append(kwargs)
        return self.frames.pop(0)


class FakeLD:
    def __init__(self, frames: list[pd.DataFrame]) -> None:
        self.news = FakeNews(frames)


def _frame(rows: list[tuple[str, str, str, str]]) -> pd.DataFrame:
    index = pd.DatetimeIndex([row[0] for row in rows])
    frame = pd.DataFrame(
        {
            "headline": [row[1] for row in rows],
            "storyId": [row[2] for row in rows],
            "sourceCode": [row[3] for row in rows],
        },
        index=index,
    )
    frame.index.name = "versionCreated"
    return frame


def test_localise_index_passes_through_a_range_index() -> None:
    frame = pd.DataFrame(columns=["headline", "storyId", "sourceCode"])
    result = fetch_news_archive._localise_index(frame)
    assert isinstance(result.index, pd.RangeIndex)
    assert list(result.columns) == ["headline", "storyId", "sourceCode"]


def test_localise_index_restores_version_created_column() -> None:
    frame = pd.DataFrame(
        {
            "versionCreated": ["2026-09-01T00:00:10+00:00", "2026-09-01T00:00:10+00:00"],
            "storyId": ["S:1", "S:2"],
        }
    )
    result = fetch_news_archive._localise_index(frame)
    assert isinstance(result.index, pd.DatetimeIndex)
    assert str(result.index.tz) == "UTC"
    assert "versionCreated" not in result.columns


def test_backward_paging_localises_utc_and_dedupes_by_story_id() -> None:
    start = datetime.fromisoformat("2026-09-01T00:00:00+00:00")
    end = datetime.fromisoformat("2026-09-01T00:01:00+00:00")
    page2 = _frame(
        [
            ("2026-09-01 00:00:40", "newer", "S:2", "NS:GLORDP"),
            ("2026-09-01 00:00:30", "shared", "S:1", "NS:RTRS"),
        ]
    )
    page1 = _frame(
        [
            ("2026-09-01 00:00:30", "shared", "S:1", "NS:RTRS"),
            ("2026-09-01 00:00:10", "older", "S:0", "NS:RTRS"),
        ]
    )
    empty = _frame([])
    ld = FakeLD([page2, page1, empty])

    rows, stats = fetch_news_archive.fetch_archive(
        ld, RateLimiter(per_day=100), start, end, count=2, max_pages=10
    )

    assert [row["story_id"] for row in rows] == ["S:0", "S:1", "S:2"]
    assert all(row["published_at_utc"].endswith("+00:00") for row in rows)
    assert stats["raw_row_count"] == 4
    assert stats["rows_after_timestamp_dedupe"] == 3
    assert stats["rows_after_story_id_dedupe"] == 3
    assert stats["unique_story_ids"] == 3
    assert stats["source_code_counts"] == {"NS:GLORDP": 1, "NS:RTRS": 2}
    assert stats["coverage_complete"] is True
    assert stats["capped"] is False

    first, second, third = ld.news.calls
    assert first["order_by"] == "newToOld"
    assert first["end"] == end
    assert second["end"] == datetime.fromisoformat("2026-09-01T00:00:29+00:00")
    assert third["end"] == datetime.fromisoformat("2026-09-01T00:00:09+00:00")


def test_write_csv_is_stable_and_hashes_content(tmp_path: Path) -> None:
    rows = [
        {
            "story_id": "S:1",
            "published_at_utc": "2026-09-01T00:00:10+00:00",
            "source_code": "NS:RTRS",
            "headline": "one",
        }
    ]
    path = tmp_path / "archive.csv"
    first = fetch_news_archive.write_csv(rows, path)
    second = fetch_news_archive.write_csv(rows, path)
    assert first == second
    expected_canonical = hashlib.sha256(
        b"story_id,published_at_utc,source_code,headline\n"
        b"S:1,2026-09-01T00:00:10+00:00,NS:RTRS,one\n"
    ).hexdigest()
    assert first == expected_canonical
    raw = fetch_news_archive.raw_file_sha256(path)
    assert raw == hashlib.sha256(path.read_bytes()).hexdigest()
    assert raw != expected_canonical
    assert path.read_text(encoding="utf-8").splitlines()[0] == (
        "story_id,published_at_utc,source_code,headline"
    )
