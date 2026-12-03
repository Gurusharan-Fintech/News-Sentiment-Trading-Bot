"""Fetch stories for a window, and metadata for the ones worth resolving.

Two rules shape this module.

The vendor filters on DATE, not on an instant, so a request for "the overnight
window" is really a request for the previous calendar date, filtered on
`published_at_utc` afterwards. The coverage check exists because the returned
window is not guaranteed to be the requested one.

Metadata is one story per call and there is a daily budget. The full India feed
is thousands of stories; the Reuters filter is hundreds. So the source filter is
applied before any metadata call, and anything that does not end in `:RTRS` is
dropped before it can cost a call.

What this module does not do: it does not deduplicate, route, score or store.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

import pandas as pd

from ..clock import UTC
from ..ratelimit import RateLimiter

PAGE_SIZE = 800
MAX_PAGES = 40
RTRS_SUFFIX = ":RTRS"


@dataclass(frozen=True)
class Story:
    """One headline, with the instant it was published."""

    story_id: str
    published_at: datetime
    source_code: str
    headline: str


@dataclass(frozen=True)
class Coverage:
    """What the vendor actually returned, against what was asked for."""

    requested_start: datetime
    requested_end: datetime
    covered: bool
    pages: int
    rows: int
    first: datetime | None
    last: datetime | None
    duplicate_rows: int = 0

    @property
    def complete(self) -> bool:
        return self.covered


def _utc_index(frame: pd.DataFrame) -> pd.DataFrame:
    """The vendor index is tz-naive but the values are UTC (rules.md 3.3)."""
    if frame.index.tz is None:
        frame.index = frame.index.tz_localize("UTC")
    return frame


def fetch_window(
    ld: Any,
    query: str,
    start: datetime,
    end: datetime,
    limiter: RateLimiter | None = None,
    *,
    page_size: int = PAGE_SIZE,
    max_pages: int = MAX_PAGES,
) -> tuple[list[Story], Coverage]:
    """Page from `start` to `end` and return the stories inside the window.

    Paging keys off the cursor, not off an assumed page size: it stops on an
    empty page and reports a window it could not cover.
    """
    frames: list[pd.DataFrame] = []
    cursor = start
    pages = 0
    exhausted = False
    capped = False

    while cursor < end:
        if pages >= max_pages:
            capped = True
            break
        if limiter is not None:
            limiter.acquire()
        frame = ld.news.get_headlines(
            query=query, start=cursor, end=end, count=page_size, order_by="oldToNew"
        )
        pages += 1
        if frame is None or len(frame) == 0:
            exhausted = True
            break
        frame = _utc_index(frame)
        frames.append(frame)
        following = frame.index.max() + pd.Timedelta(seconds=1)
        if following <= cursor:
            capped = True
            break
        cursor = following

    combined = (
        pd.concat(frames)
        if frames
        else pd.DataFrame(columns=["headline", "storyId", "sourceCode"])
    )
    combined = _utc_index(combined) if len(combined) else combined

    # Cursor paging overlaps at page boundaries: the same story can arrive twice.
    # One story is one story, so the id is the key and repeats are counted, not
    # scored. Without this, a duplicated row is scored twice and routed twice.
    unique: dict[str, Story] = {}
    duplicate_rows = 0
    if len(combined):
        # The vendor filters on date, so trim to the window we asked for.
        inside = combined[(combined.index >= start) & (combined.index < end)]
        for published_at, row in inside.iterrows():
            story_id = str(row["storyId"])
            if story_id in unique:
                duplicate_rows += 1
                continue
            unique[story_id] = Story(
                story_id=story_id,
                published_at=published_at.to_pydatetime().astimezone(UTC),
                source_code=str(row["sourceCode"]),
                headline=str(row["headline"]).strip(),
            )
    stories = sorted(unique.values(), key=lambda story: (story.published_at, story.story_id))

    coverage = Coverage(
        requested_start=start,
        requested_end=end,
        covered=exhausted or cursor >= end,
        pages=pages,
        rows=len(stories),
        first=stories[0].published_at if stories else None,
        last=stories[-1].published_at if stories else None,
        duplicate_rows=duplicate_rows,
    )
    _ = capped  # reported through `covered`; kept named for readability
    return stories, coverage


def is_reuters(story: Story) -> bool:
    """True when the source code ends in `:RTRS`. The filter is a suffix, not equality."""
    return story.source_code.endswith(RTRS_SUFFIX)


def fetch_metadata(
    ld: Any, story_id: str, limiter: RateLimiter | None = None
) -> tuple[list[str], list[str]]:
    """Return (subject_codes, permids) for one story. One story per call.

    Raises whatever the vendor raises. The caller decides whether a failure is a
    skipped story or a broken run; this function does not hide it.
    """
    if limiter is not None:
        limiter.acquire()
    response = ld.content.news.story.Definition(story_id).get_data()
    codes = [str(code) for code in response.data.story.subject_codes]
    permids = [code.split(":", 1)[1] for code in codes if code.startswith("P:")]
    return codes, permids
