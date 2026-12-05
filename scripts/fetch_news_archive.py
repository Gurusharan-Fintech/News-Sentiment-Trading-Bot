"""Fetch a bounded LSEG Reuters news archive with backward cursor paging.

This script exists so the Stage 8 extension fetch is reproducible. It uses the
approved archive contract: ``order_by="newToOld"`` with a backward cursor. The
vendor rejects ``oldToNew`` for archive headlines with LDError 400.

The returned index is tz-naive but carries UTC instants. It is localised at the
fetch boundary. Page overlaps are collapsed by story id, never by timestamp.

This job checks the single-owner session host before any work and sends every
vendor call through that host. It never opens a Desktop session itself.

What this script does not do: it does not enrich metadata, route stories, score
news, trade, or call any broker or LLM provider.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from lseg_client import LsegClientError, LsegHostClient, require_health

from app.clock import UTC
from app.ratelimit import RateLimiter

QUERY = "(G:5B) AND source:RTRS"
DEFAULT_START = "2026-09-01T00:00:00+00:00"
DEFAULT_END = "2026-12-05T00:00:00+00:00"
DEFAULT_COUNT = 2500
DEFAULT_MAX_PAGES = 500
FIELDS = ("story_id", "published_at_utc", "source_code", "headline")


def _localise_index(frame: pd.DataFrame) -> pd.DataFrame:
    """Return a copy with an aware UTC index when the index is a datetime.

    An empty page crossing the host JSON boundary can decode with a plain
    RangeIndex. It carries no instants to localise, so it is passed through.
    """
    localised = frame.copy()
    if not isinstance(localised.index, pd.DatetimeIndex):
        if "versionCreated" in localised.columns:
            localised.index = pd.to_datetime(localised["versionCreated"], utc=True)
            localised = localised.drop(columns=["versionCreated"])
        return localised
    if localised.index.tz is None:
        localised.index = localised.index.tz_localize(UTC)
    else:
        localised.index = localised.index.tz_convert(UTC)
    return localised


def fetch_archive(
    ld: Any,
    limiter: RateLimiter,
    start: datetime,
    end: datetime,
    *,
    query: str = QUERY,
    count: int = DEFAULT_COUNT,
    max_pages: int = DEFAULT_MAX_PAGES,
) -> tuple[list[dict[str, str]], dict[str, Any]]:
    """Fetch ``[start, end)`` backwards and collapse overlaps by story id."""
    if start.tzinfo is None or end.tzinfo is None:
        raise ValueError("start and end must be aware UTC instants")
    if start >= end:
        raise ValueError("start must be before end")

    cursor = end
    pages = 0
    raw_rows = 0
    unbounded: list[dict[str, str]] = []
    exhausted = False
    capped = False

    while cursor > start:
        if pages >= max_pages:
            capped = True
            break
        limiter.acquire()
        frame = ld.news.get_headlines(
            query=query,
            start=start,
            end=cursor,
            count=count,
            order_by="newToOld",
        )
        pages += 1
        if frame is None or len(frame) == 0:
            exhausted = True
            break

        raw_rows += len(frame)
        localised = _localise_index(frame)
        for published_at, row in localised.iterrows():
            moment = published_at.to_pydatetime().astimezone(UTC)
            unbounded.append(
                {
                    "story_id": str(row["storyId"]),
                    "published_at_utc": moment.isoformat(),
                    "source_code": str(row["sourceCode"]),
                    "headline": str(row["headline"]).strip(),
                }
            )

        earliest = localised.index.min().to_pydatetime().astimezone(UTC)
        following = earliest - timedelta(seconds=1)
        if following >= cursor or following < start:
            exhausted = following < start
            break
        cursor = following

    in_window = [row for row in unbounded if start <= datetime.fromisoformat(row["published_at_utc"]) < end]

    exact: dict[tuple[str, str], dict[str, str]] = {}
    for row in in_window:
        key = (row["published_at_utc"], row["story_id"])
        exact.setdefault(key, row)
    after_timestamp = list(exact.values())

    unique: dict[str, dict[str, str]] = {}
    for row in sorted(after_timestamp, key=lambda item: (item["published_at_utc"], item["story_id"])):
        unique.setdefault(row["story_id"], row)
    rows = sorted(unique.values(), key=lambda item: (item["published_at_utc"], item["story_id"]))

    stats = {
        "page_count": pages,
        "raw_row_count": raw_rows,
        "rows_after_timestamp_dedupe": len(after_timestamp),
        "rows_after_story_id_dedupe": len(rows),
        "unique_story_ids": len(unique),
        "source_code_counts": dict(sorted(Counter(row["source_code"] for row in rows).items())),
        "coverage_complete": exhausted or cursor <= start,
        "capped": capped,
        "first_published_at_utc": rows[0]["published_at_utc"] if rows else None,
        "last_published_at_utc": rows[-1]["published_at_utc"] if rows else None,
    }
    return rows, stats


def write_csv(rows: list[dict[str, str]], path: Path) -> str:
    """Write the export and return its canonical content SHA256."""
    path.parent.mkdir(parents=True, exist_ok=True)
    text_lines = [",".join(FIELDS)]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(FIELDS))
        writer.writeheader()
        for row in rows:
            writer.writerow(row)
            text_lines.append(",".join(row[field] for field in FIELDS))
    return hashlib.sha256(("\n".join(text_lines) + "\n").encode("utf-8")).hexdigest()


def raw_file_sha256(path: Path) -> str:
    """Return SHA256 of the exact bytes written to disk."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Fetch a bounded LSEG Reuters archive")
    parser.add_argument("--start", default=DEFAULT_START)
    parser.add_argument("--end", default=DEFAULT_END)
    parser.add_argument("--count", type=int, default=DEFAULT_COUNT)
    parser.add_argument("--max-pages", type=int, default=DEFAULT_MAX_PAGES)
    parser.add_argument("--output", default=str(ROOT / "data" / "news" / "lseg_reuters_archive.csv"))
    parser.add_argument(
        "--manifest",
        default=str(ROOT / "data" / "news" / "lseg_reuters_archive_manifest.json"),
    )
    args = parser.parse_args(argv)

    start = datetime.fromisoformat(args.start).astimezone(UTC)
    end = datetime.fromisoformat(args.end).astimezone(UTC)

    try:
        health = require_health()
    except LsegClientError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    session_state = str(health.get("state", ""))
    if "state = OpenState.Opened" not in session_state:
        print(f"LSEG session host is not open: {session_state}", file=sys.stderr)
        return 2
    client = LsegHostClient()

    limiter = RateLimiter()
    rows, stats = fetch_archive(
        client,
        limiter,
        start,
        end,
        query=QUERY,
        count=args.count,
        max_pages=args.max_pages,
    )

    output = Path(args.output)
    canonical_sha256 = write_csv(rows, output)
    raw_sha256 = raw_file_sha256(output)
    fetched_at = datetime.now(UTC).isoformat()
    manifest = {
        "label": "live LSEG archive fetch, not stored history",
        "named_source": "LSEG Desktop news headlines, source:RTRS",
        "query": QUERY,
        "start_utc": start.isoformat(),
        "end_utc": end.isoformat(),
        "fetched_at_utc": fetched_at,
        "order_by": "newToOld",
        "cursor_rule": "cursor = min(localised index) - 1 second; stop on empty page or cursor <= start",
        "count": args.count,
        "max_pages": args.max_pages,
        "session_state": session_state,
        "csv_path": str(output.relative_to(ROOT)) if output.is_relative_to(ROOT) else str(output),
        "columns": list(FIELDS),
        "canonical_csv_sha256": canonical_sha256,
        "raw_file_sha256": raw_sha256,
        "dedupe_definitions": {
            "timestamp": (
                "Rows outside [start,end) are removed by UTC timestamp; exact repeats "
                "keyed by (published_at_utc, story_id) are collapsed. Timestamp is not "
                "used as the story key."
            ),
            "story_id": "Remaining page overlaps are collapsed by story id, keeping first in publication order.",
        },
        "rate_limiter_snapshot": limiter.snapshot(),
        **stats,
    }
    manifest_path = Path(args.manifest)
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    print(f"label {manifest['label']}")
    print(f"query {QUERY}")
    print(f"bounds_utc {start.isoformat()} to {end.isoformat()}")
    print(f"fetched_at_utc {fetched_at}")
    print(f"order_by {manifest['order_by']}")
    print(f"page_count {stats['page_count']}")
    print(f"raw_row_count {stats['raw_row_count']}")
    print(f"rows_after_timestamp_dedupe {stats['rows_after_timestamp_dedupe']}")
    print(f"rows_after_story_id_dedupe {stats['rows_after_story_id_dedupe']}")
    print(f"unique_story_ids {stats['unique_story_ids']}")
    print(f"coverage_complete {stats['coverage_complete']}")
    print(f"canonical_csv_sha256 {canonical_sha256}")
    print(f"raw_file_sha256 {raw_sha256}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
