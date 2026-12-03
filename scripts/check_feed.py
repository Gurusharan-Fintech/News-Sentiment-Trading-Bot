"""Feed density and source mix for one calendar day.

Answers the questions a quiet trading day hides: how many stories arrived, when
they arrived, who published them, and whether the window we asked for is the
window we got.

Two queries, because one cannot answer both questions:
  `(G:5B) AND source:RTRS` is the feed the pipeline consumes. It is paged to the
  end and its coverage is reported first.
  `(G:5B)` alone is the whole India-weighted firehose, dominated by BSE filings
  and machine-generated peer comparisons. It is sampled, not exhausted, purely
  to show the source mix and the Reuters share. Filtering by source first would
  make that share 100% by construction.

Paging keys off the cursor, not off a page count. `count` is honoured exactly:
re-measured 2026-12-03 against the live feed, counts of 100, 200, 700, 800, 900
and 2500 each returned that many rows. A dated window returns everything it
contains, which may be fewer than asked, and that is not the count being ignored.
The cursor is used for a different reason: it terminates on an empty page,
detects a window that was not covered, and never depends on the response
matching the requested count.

Usage: python scripts/check_feed.py 2026-12-01
"""

from __future__ import annotations

import sys
from datetime import date, datetime, time, timedelta
from typing import Any

import pandas as pd
import structlog

from app.clock import UTC
from app.config import load_config
from app.logging_setup import close_logging, configure_logging
from app.ratelimit import RateLimiter
from app.session import LsegSession, SessionError

CJK = r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]"
PAGE_SIZE = 800
MAX_PAGES_FEED = 30
MAX_PAGES_MIX = 40


def window_for(day: date) -> tuple[datetime, datetime]:
    """The [start, end) UTC window covering one calendar date."""
    return (
        datetime.combine(day, time.min, tzinfo=UTC),
        datetime.combine(day + timedelta(days=1), time.min, tzinfo=UTC),
    )


def utc_index(frame: pd.DataFrame) -> pd.DataFrame:
    """Localise the news index to UTC.

    `get_headlines` returns a tz-naive index whose values are UTC (rules.md 3.3),
    which raises on comparison with an aware bound. Made explicit once here.
    """
    if frame.index.tz is None:
        frame.index = frame.index.tz_localize("UTC")
    return frame


def fetch_window(
    ld: Any,
    query: str,
    start: datetime,
    end: datetime,
    *,
    limiter: RateLimiter | None = None,
    max_pages: int = MAX_PAGES_FEED,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Page forward from `start` to `end`.

    Returns the frame and a meta dict. `covered` is True when the cursor reached
    the end of the window or the vendor returned an empty page, which means
    there is nothing left to fetch. `truncated` is True only when the page cap
    stopped a run that still had data to give.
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
            query=query, start=cursor, end=end, count=PAGE_SIZE, order_by="oldToNew"
        )
        pages += 1
        if frame is None or len(frame) == 0:
            exhausted = True
            break
        frame = utc_index(frame)
        frames.append(frame)
        following = frame.index.max() + pd.Timedelta(seconds=1)
        if following <= cursor:
            # No forward progress: stop rather than loop forever.
            capped = True
            break
        cursor = following

    covered = exhausted or cursor >= end
    data = pd.concat(frames) if frames else pd.DataFrame(
        columns=["headline", "storyId", "sourceCode"]
    )
    return data, {
        "pages": pages,
        "rows": len(data),
        "covered": covered,
        "exhausted": exhausted,
        "truncated": capped,
        "reached": data.index.max() if len(data) else None,
    }


def summarise(frame: pd.DataFrame) -> dict[str, Any]:
    """Counts and shares for one window."""
    total = len(frame)
    if total == 0:
        return {"total": 0, "hours": {}, "sources": {}, "reuters": 0, "reuters_share": 0.0,
                "brief": 0, "brief_share": 0.0, "cjk": 0, "cjk_share": 0.0}

    hours = frame.index.floor("h").value_counts().sort_index()
    sources = frame["sourceCode"].value_counts()
    # Observed form is `NS:RTRS`, not `RTRS` (rules.md 3.6 lists the prefixes).
    reuters = int(sum(count for name, count in sources.items() if str(name).endswith("RTRS")))
    brief = int(frame["headline"].str.startswith("BRIEF-").sum())
    cjk = int(frame["headline"].str.contains(CJK, regex=True).sum())
    return {
        "total": total,
        "hours": {stamp.strftime("%H"): int(count) for stamp, count in hours.items()},
        "sources": {str(name): int(count) for name, count in sources.items()},
        "reuters": reuters,
        "reuters_share": 100 * reuters / total,
        "brief": brief,
        "brief_share": 100 * brief / total,
        "cjk": cjk,
        "cjk_share": 100 * cjk / total,
    }


def print_report(
    day: date,
    start: datetime,
    end: datetime,
    feed: dict[str, Any],
    feed_meta: dict[str, Any],
    mix: dict[str, Any],
    mix_meta: dict[str, Any],
) -> None:
    print(f"feed window    {start:%Y-%m-%dT%H:%MZ} .. {end:%Y-%m-%dT%H:%MZ}   ({day})")
    print()
    print("REUTERS FEED   (G:5B) AND source:RTRS")
    print(f"  pages {feed_meta['pages']}   rows {feed_meta['rows']}   covered {feed_meta['covered']}")
    print(f"  last story {feed_meta['reached']}")
    print()
    print("  hour (UTC)  stories")
    for hour in sorted(feed["hours"]):
        print(f"    {hour}         {feed['hours'][hour]:>4}")
    print()
    print(f"  BRIEF- share  {feed['brief_share']:5.1f}%   ({feed['brief']}/{feed['total']})")
    print(f"  CJK share     {feed['cjk_share']:5.1f}%   ({feed['cjk']}/{feed['total']})")
    print()
    print("ALL SOURCES    (G:5B)")
    label = "complete" if mix_meta["covered"] else "SAMPLE, NOT COMPLETE"
    print(f"  pages {mix_meta['pages']}   rows {mix_meta['rows']}   {label}")
    print()
    for name, count in sorted(mix["sources"].items(), key=lambda item: -item[1])[:10]:
        print(f"    {name:<12} {count:>5}  {100 * count / max(mix['total'], 1):5.1f}%")
    print()
    print(f"  Reuters share {mix['reuters_share']:5.1f}%   ({mix['reuters']}/{mix['total']})")
    print()
    verdict = "complete" if not feed_meta["truncated"] else "TRUNCATED"
    print(f"truncation     {verdict}   (Reuters feed)")


def main(argv: list[str] | None = None) -> int:
    configure_logging()
    log = structlog.get_logger("check_feed")
    args = sys.argv[1:] if argv is None else argv

    if len(args) != 1:
        print("usage: python scripts/check_feed.py YYYY-MM-DD", file=sys.stderr)
        close_logging()
        return 2
    try:
        day = date.fromisoformat(args[0])
    except ValueError:
        print(f"not a date: {args[0]}", file=sys.stderr)
        close_logging()
        return 2

    config = load_config("paper")
    limiter = RateLimiter()
    session = LsegSession(
        call_timeout_s=config.session.call_timeout_s,
        backoff=config.session.reconnect_backoff_s,
    )
    start, end = window_for(day)

    try:
        session.open()
        import lseg.data as ld

        feed_frame, feed_meta = fetch_window(
            ld, config.news.query_base, start, end, limiter=limiter, max_pages=MAX_PAGES_FEED
        )
        mix_frame, mix_meta = fetch_window(
            ld, "(G:5B)", start, end, limiter=limiter, max_pages=MAX_PAGES_MIX
        )
    except SessionError as exc:
        print(f"session error: {exc}", file=sys.stderr)
        close_logging()
        return 3
    finally:
        session.close()

    feed = summarise(feed_frame)
    mix = summarise(mix_frame)
    print_report(day, start, end, feed, feed_meta, mix, mix_meta)
    log.info(
        "feed.summary",
        day=day.isoformat(),
        reuters_rows=feed["total"],
        reuters_covered=feed_meta["covered"],
        reuters_truncated=feed_meta["truncated"],
        mix_rows=mix["total"],
        mix_reuters_share=round(mix["reuters_share"], 1),
    )
    close_logging()

    if feed["total"] == 0:
        print("no Reuters stories for this date: treating it as a feed failure", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
