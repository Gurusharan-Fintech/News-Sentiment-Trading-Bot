"""Ingest: window trimming, overlap collapse, and the Reuters filter.

Cursor paging overlaps at page boundaries. A duplicated row used to be scored and
routed twice, which is why these tests exist.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pandas as pd

from app.news.ingest import Story, fetch_window, is_reuters

START = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)
END = datetime(2026, 12, 2, 3, 30, tzinfo=UTC)


def _frame(rows: list[tuple[str, str, str, datetime]]) -> pd.DataFrame:
    index = pd.DatetimeIndex([row[3] for row in rows])
    return pd.DataFrame(
        {
            "headline": [row[0] for row in rows],
            "storyId": [row[1] for row in rows],
            "sourceCode": [row[2] for row in rows],
        },
        index=index,
    )


class _FakeNews:
    def __init__(self, pages: list[pd.DataFrame]) -> None:
        self.pages = pages
        self.calls = 0

    def get_headlines(self, **kwargs: object) -> pd.DataFrame:
        self.calls += 1
        return self.pages.pop(0) if self.pages else pd.DataFrame()


def test_overlapping_pages_are_collapsed_by_story_id() -> None:
    first = _frame(
        [
            ("A story", "S1", "NS:RTRS", START + timedelta(minutes=10)),
            ("B story", "S2", "NS:RTRS", START + timedelta(minutes=20)),
        ]
    )
    second = _frame(
        [
            ("B story", "S2", "NS:RTRS", START + timedelta(minutes=20)),
            ("C story", "S3", "NS:RTRS", START + timedelta(minutes=30)),
        ]
    )
    third = pd.DataFrame()
    ld = SimpleNamespace(news=_FakeNews([first, second, third]))

    stories, coverage = fetch_window(ld, "(G:5B) AND source:RTRS", START, END)

    assert [story.story_id for story in stories] == ["S1", "S2", "S3"]
    assert coverage.rows == 3
    assert coverage.duplicate_rows == 1


def test_stories_outside_the_window_are_trimmed() -> None:
    frame = _frame(
        [
            ("Before", "S0", "NS:RTRS", START - timedelta(hours=1)),
            ("Inside", "S1", "NS:RTRS", START + timedelta(minutes=5)),
            ("After", "S2", "NS:RTRS", END + timedelta(hours=1)),
        ]
    )
    ld = SimpleNamespace(news=_FakeNews([frame, pd.DataFrame()]))

    stories, coverage = fetch_window(ld, "(G:5B) AND source:RTRS", START, END)

    assert [story.story_id for story in stories] == ["S1"]
    assert coverage.covered is True


def test_an_empty_page_means_the_data_is_exhausted_not_truncated() -> None:
    frame = _frame([("Only", "S1", "NS:RTRS", START + timedelta(minutes=5))])
    ld = SimpleNamespace(news=_FakeNews([frame, pd.DataFrame()]))

    _, coverage = fetch_window(ld, "(G:5B) AND source:RTRS", START, END)

    assert coverage.covered is True


def test_reuters_filter_is_a_suffix_not_an_equality() -> None:
    reuters = Story("S1", START, "NS:RTRS", "x")
    other = Story("S2", START, "NS:BSE", "y")
    assert is_reuters(reuters) is True
    assert is_reuters(other) is False
