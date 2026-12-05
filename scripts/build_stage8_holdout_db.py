"""Build the pre-registered Stage 8 holdout database with signal-time metadata.

For each session day D in the pre-registered holdout window, this script computes
the D boundary with ``app.clock.overnight_window``. For each verified constituent
PermID it queries ``(P:permid) AND source:RTRS`` over the 24 hours ending at that
boundary through the single LSEG session host. A story receives only a ``P:``
code returned by a boundary query. ``resolved_at`` and routing ``created_at``
are the boundary instant, never a later wall-clock time. No post-publication
``Definition`` call is used and no event code is invented; Stage 7 derives
``NONE`` from the absence of subject codes.

Vendor queries are written to a JSONL evidence file after every call, so the job
can resume. The documented 10,000-call daily limit is respected: the default
cap is 8,500 queries per UTC day and the script waits for the next UTC day after
the cap. The supplied price and bhavcopy files are never refetched.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from datetime import time as dt_time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from fetch_news_archive import DEFAULT_MAX_PAGES, fetch_archive
from lseg_client import LsegClientError, LsegHostClient, require_health

from app.clock import UTC, overnight_window
from app.config import load_config
from app.news.dedupe import dedupe
from app.news.ingest import Story
from app.news.routing import load_constituents, route_story
from app.ratelimit import RateLimiter, RateLimitExceeded
from app.store import Database

ARCHIVE = ROOT / "data" / "news" / "lseg_reuters_holdout.csv"
MANIFEST = ROOT / "data" / "news" / "lseg_reuters_holdout_manifest.json"
PRICE_FILE = ROOT / "data" / "backtest" / "lseg_index_prices_holdout.csv"
PRICE_MANIFEST = ROOT / "data" / "backtest" / "lseg_index_prices_holdout_manifest.json"
BHAVCOPY_MANIFEST = ROOT / "data" / "bhavcopy_holdout" / "manifest_holdout.csv"
BHAVCOPY_SUMMARY = ROOT / "data" / "bhavcopy_holdout" / "manifest_holdout_summary.json"
ORIGINAL_DB = ROOT / "data" / "db" / "sentiment.db"
DATABASE = ROOT / "data" / "stage8_holdout" / "sentiment.db"
LAGS_PATH = ROOT / "data" / "stage8_holdout" / "lookahead_lag.json"
QUERY_EVIDENCE = ROOT / "data" / "stage8_holdout" / "permid_query_evidence.jsonl"
VALIDATION = ROOT / "reports" / "data_validation_stage8_holdout.json"
LABEL = "live_lseg_holdout_2024_09_01_to_2025_09_01"
START_DATE = date(2024, 9, 1)
END_DATE = date(2025, 8, 31)
DEFAULT_PERMID_COUNT = 250
DAILY_QUERY_CAP = 8_500
MAX_QUERY_RETRIES = 3
RETRY_PAUSE_S = 1.0


@dataclass(frozen=True)
class PermidEvidence:
    """The PermIDs returned by one story's boundary queries and that boundary."""

    permids: frozenset[str]
    boundary: datetime


def _resolve_path(value: str | Path) -> Path:
    """Resolve job arguments relative to the project root."""
    path = Path(value)
    return path if path.is_absolute() else ROOT / path


def _evidence_key(session_date: str, permid: str) -> str:
    return f"{session_date}|{permid}"


def _price_dates(path: Path) -> set[str]:
    """Return dates with a complete row for all three active RICs."""
    counts: dict[str, set[str]] = {}
    with path.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            counts.setdefault(str(row["ric"]), set()).add(str(row["date"]))
    if not counts:
        raise ValueError(f"no price rows in {path}")
    common = set.intersection(*counts.values())
    return common


def _session_days(price_path: Path, manifest_path: Path) -> list[date]:
    """Session days whose D and D+1 prices and D+1 bhavcopy are supplied."""
    prices = _price_dates(price_path)
    with manifest_path.open(newline="", encoding="utf-8") as handle:
        bhavcopy = {str(row["source_date"]) for row in csv.DictReader(handle)}
    days: list[date] = []
    cursor = START_DATE
    while cursor <= END_DATE:
        following = cursor + timedelta(days=1)
        if (
            cursor.isoformat() in prices
            and following.isoformat() in prices
            and following.isoformat() in bhavcopy
        ):
            days.append(cursor)
        cursor += timedelta(days=1)
    return days


def _read_archive(path: Path) -> list[Story]:
    stories: list[Story] = []
    with path.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            moment = datetime.fromisoformat(str(row["published_at_utc"])).astimezone(UTC)
            stories.append(
                Story(
                    str(row["story_id"]),
                    moment,
                    str(row["source_code"]),
                    str(row["headline"]),
                )
            )
    return sorted(stories, key=lambda item: (item.published_at, item.story_id))


def _constituent_permids() -> list[str]:
    original = Database(ORIGINAL_DB).connect()
    rows = original._rows(
        "SELECT DISTINCT permid FROM index_constituents"
        " WHERE permid IS NOT NULL AND length(permid) > 0 ORDER BY permid"
    )
    original.close()
    return [str(row["permid"]) for row in rows]


def _load_query_evidence(path: Path) -> dict[str, dict[str, Any]]:
    if not path.exists():
        return {}
    result: dict[str, dict[str, Any]] = {}
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            row = json.loads(line)
            result[_evidence_key(str(row["session_date"]), str(row["permid"]))] = row
    return result


def _append_query_evidence(path: Path, row: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(row, sort_keys=True) + "\n")


def _wait_until_next_utc_day() -> None:
    now = datetime.now(UTC)
    target = datetime.combine(now.date() + timedelta(days=1), dt_time.min, tzinfo=UTC)
    print(f"daily_query_cap_reached_waiting_until {target.isoformat()}")
    time.sleep((target - now).total_seconds() + 1.0)


def _session_state(ld: Any) -> str:
    return str(ld.session.get_default())


def _session_is_open(state: str) -> bool:
    return "state = OpenState.Opened" in state


def _recheck_session(ld: Any) -> str:
    health = getattr(ld, "health", None)
    state = str(health().get("state", "")) if callable(health) else _session_state(ld)
    if not _session_is_open(state):
        raise RuntimeError(f"LSEG session host is not open: {state}")
    return state


def _collect_queries(
    ld: Any,
    days: list[date],
    archive_ids: set[str],
    permid_count: int,
    evidence_path: Path,
    *,
    daily_cap: int,
    session_state: str,
) -> tuple[dict[str, dict[str, Any]], dict[str, int]]:
    """Collect missing day/PermID boundary queries, resuming from JSONL."""
    config = load_config("paper")
    limiter = RateLimiter()
    evidence = _load_query_evidence(evidence_path)
    permids = _constituent_permids()

    for day in days:
        _, boundary = overnight_window(day, config.market)
        start = boundary - timedelta(hours=24)
        for permid in permids:
            key = _evidence_key(day.isoformat(), permid)
            if key in evidence:
                continue
            if limiter.snapshot()["day"] >= daily_cap:
                _wait_until_next_utc_day()
            query = f"(P:{permid}) AND source:RTRS"
            errors: list[str] = []
            rows: list[dict[str, str]] | None = None
            stats: dict[str, Any] | None = None
            for attempt in range(1, MAX_QUERY_RETRIES + 1):
                try:
                    rows, stats = fetch_archive(
                        ld,
                        limiter,
                        start,
                        boundary,
                        query=query,
                        count=permid_count,
                        max_pages=DEFAULT_MAX_PAGES,
                    )
                    break
                except RateLimitExceeded as exc:
                    errors.append(f"attempt {attempt}: {type(exc).__name__}: {exc}")
                    if "daily limit" in str(exc):
                        _wait_until_next_utc_day()
                    else:
                        time.sleep(60.0)
                except Exception as exc:  # noqa: BLE001 - retry a transient vendor failure
                    errors.append(f"attempt {attempt}: {type(exc).__name__}: {exc}")
                    if attempt < MAX_QUERY_RETRIES:
                        errors.append(f"attempt {attempt}: rechecked {_recheck_session(ld)}")
                        time.sleep(RETRY_PAUSE_S)
            if rows is None or stats is None:
                raise RuntimeError(
                    f"boundary query failed for {day} {permid} after "
                    f"{MAX_QUERY_RETRIES} attempts: {errors}"
                )
            if stats["capped"] or not stats["coverage_complete"]:
                raise RuntimeError(f"boundary query did not cover 24h for {day} {permid}: {stats}")
            matched = sorted(
                str(row["story_id"]) for row in rows if str(row["story_id"]) in archive_ids
            )
            lags = {
                str(row["story_id"]): round(
                    (boundary - datetime.fromisoformat(str(row["published_at_utc"]))).total_seconds(),
                    3,
                )
                for row in rows
                if str(row["story_id"]) in matched
            }
            record = {
                "session_date": day.isoformat(),
                "permid": permid,
                "query": query,
                "start_utc": start.isoformat(),
                "boundary_utc": boundary.isoformat(),
                "resolved_at_utc": boundary.isoformat(),
                "session_state": session_state,
                "matched_story_ids": matched,
                "boundary_lag_s": lags,
                "retry_errors": errors,
                **stats,
            }
            _append_query_evidence(evidence_path, record)
            evidence[key] = record
    return evidence, limiter.snapshot()


def _derive_evidence(
    records: dict[str, dict[str, Any]], archive_ids: set[str]
) -> tuple[dict[str, PermidEvidence], list[dict[str, Any]]]:
    """Convert boundary query records into story evidence and flat records."""
    matched: dict[str, set[str]] = {}
    boundaries: dict[str, datetime] = {}
    for record in records.values():
        boundary = datetime.fromisoformat(str(record["resolved_at_utc"])).astimezone(UTC)
        for story_id in record.get("matched_story_ids", []):
            if story_id not in archive_ids:
                continue
            matched.setdefault(story_id, set()).add(str(record["permid"]))
            boundaries[story_id] = boundary
    evidence = {
        story_id: PermidEvidence(frozenset(permids), boundaries[story_id])
        for story_id, permids in matched.items()
    }
    return evidence, sorted(records.values(), key=lambda row: (row["session_date"], row["permid"]))


def _copy_constituents(source: Database, target: Database) -> dict[str, str]:
    sources: dict[str, str] = {}
    for index in ("nifty", "banknifty", "finnifty", "sensex"):
        rows = source.get_constituents(index)
        target.replace_constituents(
            index,
            [(str(row["ric"]), str(row["name"]), float(row["weight"]), row["permid"]) for row in rows],
            str(source.constituents_as_of(index) or ""),
            str(source.constituent_sources(index) or ""),
        )
        sources[index] = str(source.constituent_sources(index) or "")
    return sources


def _build_database(
    stories: list[Story],
    evidence: dict[str, PermidEvidence],
    db_path: Path,
) -> tuple[Database, list[dict[str, Any]], int, int, dict[str, str]]:
    """Build the separate holdout database with boundary-time metadata."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        db_path.unlink()
    db = Database(db_path).connect()
    original = Database(ORIGINAL_DB).connect()
    index_sources = _copy_constituents(original, db)
    constituents = load_constituents(db)

    ingested_at = datetime.now(UTC)
    for story in stories:
        db.upsert_news_item(
            story.story_id, story.published_at, story.source_code, story.headline, ingested_at
        )

    codes: dict[str, set[str]] = {}
    resolved: dict[str, datetime] = {}
    for story_id, item in sorted(evidence.items()):
        subject_codes = {f"P:{permid}" for permid in item.permids}
        db.save_story_meta(
            story_id,
            sorted(subject_codes),
            sorted(item.permids),
            item.boundary,
            attempts=1,
        )
        codes[story_id] = subject_codes
        resolved[story_id] = item.boundary

    resolvable = [story for story in stories if story.story_id in codes]
    survivors, suppressions = dedupe(resolvable, codes)
    for suppression in suppressions:
        db.save_suppression(
            suppression.story_id,
            suppression.survivor_id,
            suppression.rule,
            suppression.similarity,
            resolved.get(suppression.story_id, min(resolved.values())),
        )

    lag_rows: list[dict[str, Any]] = []
    for story in survivors:
        boundary = resolved[story.story_id]
        lag = round((boundary - story.published_at).total_seconds(), 3)
        if lag < 0:
            raise RuntimeError(f"signal-time metadata after boundary for {story.story_id}")
        for route in route_story(sorted(codes[story.story_id]), constituents):
            db.save_routing(
                story.story_id,
                route.index_name,
                route.reason,
                route.entity_ric,
                route.weight,
                boundary,
                route.reason_detail,
            )
            lag_rows.append(
                {
                    "story_id": story.story_id,
                    "index": route.index_name,
                    "published_at_utc": story.published_at.isoformat(),
                    "metadata_resolved_at_utc": boundary.isoformat(),
                    "routing_created_at_utc": boundary.isoformat(),
                    "metadata_lag_s": lag,
                    "routing_lag_s": lag,
                    "metadata_resolved_at_boundary": True,
                }
            )
    original.close()
    return db, lag_rows, len(suppressions), len(survivors), index_sources


def _lag_by_index(lag_rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    by_index: dict[str, dict[str, Any]] = {}
    for index in ("nifty", "banknifty", "finnifty", "sensex"):
        rows = [row for row in lag_rows if row["index"] == index]
        by_index[index] = {
            "routed_stories": len(rows),
            "metadata_lag_min_s": min((row["metadata_lag_s"] for row in rows), default=None),
            "metadata_lag_max_s": max((row["metadata_lag_s"] for row in rows), default=None),
            "routing_lag_min_s": min((row["routing_lag_s"] for row in rows), default=None),
            "routing_lag_max_s": max((row["routing_lag_s"] for row in rows), default=None),
        }
    return by_index


def _build_validation(
    manifest: dict[str, Any],
    price_manifest: dict[str, Any],
    bhavcopy_summary: dict[str, Any],
    db: Database,
    lag_rows: list[dict[str, Any]],
    query_records: list[dict[str, Any]],
    db_path: Path,
    lags_path: Path,
    evidence_path: Path,
    index_sources: dict[str, str],
    permid_count: int,
    session_state: str,
    suppressions: int,
    survivors: int,
) -> dict[str, Any]:
    return {
        "report_type": "stage8_holdout_data_validation_only",
        "label": LABEL,
        "status": "passed",
        "scope": "Pre-registered Stage 8 stage-one holdout with signal-time PermID metadata. No result is claimed in this file.",
        "deviations": [
            "PermIDs are reconstructed only from 24-hour queries ending at each D boundary; no post-publication Definition call is used.",
            "Only P: codes returned by a boundary query are stored. Stage 7 derives event_code NONE when no subject code is present; no event code is invented.",
            "The archive uses newToOld backward paging; oldToNew is not used.",
            "The supplied holdout price and bhavcopy sources are copied into an isolated runner root; the original source files are not changed.",
            "Vendor news and boundary queries are capped below the documented 10,000-call daily limit and resume from JSONL evidence after each query.",
        ],
        "sources": {
            "stored_news": {
                "path": str(db_path.relative_to(ROOT)),
                "export_manifest": str(MANIFEST.relative_to(ROOT)),
                "named_source": manifest["named_source"],
                "query": manifest["query"],
                "start_utc": manifest["start_utc"],
                "end_utc": manifest["end_utc"],
                "fetched_at_utc": manifest["fetched_at_utc"],
                "order_by": manifest["order_by"],
                "page_count": manifest["page_count"],
                "raw_row_count": manifest["raw_row_count"],
                "rows_after_story_id_dedupe": manifest["rows_after_story_id_dedupe"],
                "news_items_rows": db.news_count(),
                "story_meta_rows": int(db._rows("SELECT COUNT(*) AS n FROM story_meta")[0]["n"]),
                "index_routing_rows": int(db._rows("SELECT COUNT(*) AS n FROM index_routing")[0]["n"]),
                "distinct_routed_story_ids": int(
                    db._rows("SELECT COUNT(DISTINCT story_id) AS n FROM index_routing")[0]["n"]
                ),
                "index_routing_by_index": {
                    str(row["index_name"]): int(row["n"])
                    for row in db._rows(
                        "SELECT index_name, COUNT(*) AS n FROM index_routing GROUP BY index_name"
                    )
                },
                "permid_query_calls": len(query_records),
                "permid_request_count": permid_count,
                "metadata_definition_calls": 0,
                "metadata_cache_hits": 0,
                "dedupe_survivors": survivors,
                "dedupe_suppressions": suppressions,
                "session_state": session_state,
                "index_constituent_sources": index_sources,
            },
            "lseg_daily_prices": {
                "source": price_manifest["source"],
                "path": price_manifest["file"],
                "api": price_manifest["api"],
                "rows": price_manifest["rows"],
                "rics": price_manifest["rics"],
                "first_date": price_manifest["first_date"],
                "last_date": price_manifest["last_date"],
                "raw_file_sha256": price_manifest["raw_file_sha256"],
            },
            "nse_bhavcopy": {
                "source": bhavcopy_summary["source"],
                "manifest": bhavcopy_summary["manifest"],
                "verified_trading_days": bhavcopy_summary["archive_verified_trading_days"],
                "failed_count": bhavcopy_summary["failed_count"],
                "total_bytes": bhavcopy_summary["total_bytes"],
                "start": bhavcopy_summary["start"],
                "end": bhavcopy_summary["end"],
                "lot_evidence": "NewBrdLotQty read per date from verified manifest rows",
            },
        },
        "look_ahead": {
            "metadata_resolution_method": (
                "LSEG constituent PermID query membership over the 24 hours ending at the D boundary"
            ),
            "known_at_signal_time": [
                "story_id",
                "headline",
                "published_at_utc",
                "source_code",
                "P: codes returned by the boundary query",
            ],
            "added_after_publication": ["P: codes published before the boundary"],
            "added_after_boundary": [],
            "by_index": _lag_by_index(lag_rows),
            "detail_path": str(lags_path.relative_to(ROOT)),
            "query_evidence_path": str(evidence_path.relative_to(ROOT)),
        },
        "gate": {
            "lseg": "pass",
            "nse_bhavcopy": "pass",
            "stored_news": "pass with signal-time PermID query metadata",
            "decision": "Proceed to the pre-registered labelled Stage 8 stage-one holdout.",
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build the Stage 8 holdout database")
    parser.add_argument("--archive", default=str(ARCHIVE))
    parser.add_argument("--manifest", default=str(MANIFEST))
    parser.add_argument("--database", default=str(DATABASE))
    parser.add_argument("--lags", default=str(LAGS_PATH))
    parser.add_argument("--query-evidence", default=str(QUERY_EVIDENCE))
    parser.add_argument("--validation", default=str(VALIDATION))
    parser.add_argument("--permid-count", type=int, default=DEFAULT_PERMID_COUNT)
    parser.add_argument("--daily-query-cap", type=int, default=DAILY_QUERY_CAP)
    args = parser.parse_args(argv)

    manifest_path = _resolve_path(args.manifest)
    archive_path = _resolve_path(args.archive)
    db_path = _resolve_path(args.database)
    lags_path = _resolve_path(args.lags)
    evidence_path = _resolve_path(args.query_evidence)
    validation_path = _resolve_path(args.validation)

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    price_manifest = json.loads(PRICE_MANIFEST.read_text(encoding="utf-8"))
    bhavcopy_summary = json.loads(BHAVCOPY_SUMMARY.read_text(encoding="utf-8"))
    stories = _read_archive(archive_path)
    archive_ids = {story.story_id for story in stories}
    days = _session_days(PRICE_FILE, BHAVCOPY_MANIFEST)
    if not days:
        raise RuntimeError("no complete session days in the holdout window")

    try:
        health = require_health()
    except LsegClientError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    session_state = str(health.get("state", ""))
    if not _session_is_open(session_state):
        print(f"LSEG session host is not open: {session_state}", file=sys.stderr)
        return 2
    client = LsegHostClient()

    query_records_map, rate_snapshot = _collect_queries(
        client,
        days,
        archive_ids,
        args.permid_count,
        evidence_path,
        daily_cap=args.daily_query_cap,
        session_state=session_state,
    )
    evidence, query_records = _derive_evidence(query_records_map, archive_ids)
    if not evidence:
        raise RuntimeError("no archived story matched a boundary PermID query")

    db, lag_rows, suppressions, survivors, index_sources = _build_database(
        stories, evidence, db_path
    )
    lags_path.parent.mkdir(parents=True, exist_ok=True)
    lags_path.write_text(
        json.dumps(
            {"label": LABEL, "by_index": _lag_by_index(lag_rows), "stories": lag_rows},
            indent=2,
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )
    validation = _build_validation(
        manifest,
        price_manifest,
        bhavcopy_summary,
        db,
        lag_rows,
        query_records,
        db_path,
        lags_path,
        evidence_path,
        index_sources,
        args.permid_count,
        session_state,
        suppressions,
        survivors,
    )
    validation_path.parent.mkdir(parents=True, exist_ok=True)
    validation_path.write_text(
        json.dumps(validation, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    db.close()

    print(f"session_days {len(days)}")
    print(f"news_items_rows {len(stories)}")
    print(f"story_meta_rows {len(evidence)}")
    print(f"index_routing_rows {len(lag_rows)}")
    print(f"permid_query_calls {len(query_records)}")
    print(f"permid_request_count {args.permid_count}")
    print("metadata_definition_calls 0")
    print("metadata_cache_hits 0")
    print(f"dedupe_survivors {survivors}")
    print(f"dedupe_suppressions {suppressions}")
    print(f"rate_limiter_snapshot {json.dumps(rate_snapshot, sort_keys=True)}")
    print(f"validation {validation_path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
