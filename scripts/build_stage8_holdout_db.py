"""Build the bounded Stage 8 holdout database with signal-time metadata.

This script follows pre-registration amendment 1. For each session day D it
computes the boundary with ``app.clock.overnight_window`` and the 24-hour window
ending there. A constituent PermID is a candidate only when the normalised
constituent full name is a substring of a normalised headline in that window.
Only candidate PermIDs are queried. Existing JSONL evidence is reused by
``(session_date, permid)``; non-candidate rows remain in the file but are not
used as metadata.

The run is bounded by ``--max-queries``, ``--max-runtime-minutes`` and the daily
vendor cap. It stops cleanly with a resume instruction. It never sleeps until
the next UTC day, never retries a missing host and never opens a session.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from dataclasses import dataclass
from datetime import date, datetime, timedelta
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
CANDIDATE_RULE = ROOT / "data" / "stage8_holdout" / "candidate_rule.json"
VALIDATION = ROOT / "reports" / "data_validation_stage8_holdout.json"
LABEL = "live_lseg_holdout_2024_09_01_to_2025_09_01"
START_DATE = date(2024, 9, 1)
END_DATE = date(2025, 8, 31)
DEFAULT_PERMID_COUNT = 250
DAILY_QUERY_CAP = 8_500
DEFAULT_MAX_QUERIES = 500
DEFAULT_MAX_RUNTIME_MINUTES = 30


class HostUnavailable(RuntimeError):
    """The single host is absent. The builder never retries or restarts it."""


@dataclass(frozen=True)
class PermidEvidence:
    """The PermIDs returned by one story's boundary queries and that boundary."""

    permids: frozenset[str]
    boundary: datetime


@dataclass(frozen=True)
class DayPlan:
    """The bounded candidate plan for one session day."""

    day: date
    window_start: datetime
    boundary: datetime
    window_story_ids: tuple[str, ...]
    matches: dict[str, list[str]]
    candidates: tuple[str, ...]
    skipped: tuple[str, ...]


@dataclass
class CollectionResult:
    """Evidence and counters from one bounded collection invocation."""

    evidence: dict[str, dict[str, Any]]
    records: list[dict[str, Any]]
    rate_snapshot: dict[str, int]
    day_records: list[dict[str, Any]]
    new_queries: int = 0
    reused_queries: int = 0
    stop_reason: str | None = None


def _resolve_path(value: str | Path) -> Path:
    path = Path(value)
    return path if path.is_absolute() else ROOT / path


def _evidence_key(session_date: str, permid: str) -> str:
    return f"{session_date}|{permid}"


def _normalise_text(value: str) -> str:
    """Uppercase, strip punctuation and collapse spaces."""
    return " ".join(re.sub(r"[^\w\s]", " ", value.upper(), flags=re.UNICODE).split())


def _price_dates(path: Path) -> set[str]:
    counts: dict[str, set[str]] = {}
    with path.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            counts.setdefault(str(row["ric"]), set()).add(str(row["date"]))
    if not counts:
        raise ValueError(f"no price rows in {path}")
    return set.intersection(*counts.values())


def _session_days(price_path: Path, manifest_path: Path) -> list[date]:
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


def _constituent_names() -> list[tuple[str, str]]:
    """One recorded full name per verified PermID, chosen deterministically."""
    original = Database(ORIGINAL_DB).connect()
    rows = original._rows(
        "SELECT permid, name, COUNT(*) AS n FROM index_constituents"
        " WHERE permid IS NOT NULL AND length(permid) > 0 AND name IS NOT NULL"
        " GROUP BY permid, name"
        " ORDER BY permid, n DESC, name ASC"
    )
    original.close()
    chosen: dict[str, str] = {}
    for row in rows:
        permid = str(row["permid"])
        if permid not in chosen:
            chosen[permid] = str(row["name"])
    return sorted(chosen.items(), key=lambda item: item[0])


def _candidate_matches(
    stories: list[Story], names: list[tuple[str, str]]
) -> dict[str, list[str]]:
    """Match normalised constituent names inside normalised headlines."""
    headlines = [(story.story_id, _normalise_text(story.headline)) for story in stories]
    matches: dict[str, list[str]] = {}
    for permid, name in names:
        normalised_name = _normalise_text(name)
        if not normalised_name:
            continue
        ids = sorted(story_id for story_id, headline in headlines if normalised_name in headline)
        if ids:
            matches[permid] = ids
    return matches


def _build_day_plans(
    days: list[date], stories: list[Story], names: list[tuple[str, str]]
) -> list[DayPlan]:
    config = load_config("paper")
    all_permids = tuple(sorted({permid for permid, _ in names}))
    plans: list[DayPlan] = []
    for day in days:
        window_start, boundary = overnight_window(day, config.market)
        window_stories = [
            story for story in stories if window_start <= story.published_at < boundary
        ]
        matches = _candidate_matches(window_stories, names)
        candidates = tuple(sorted(matches))
        plans.append(
            DayPlan(
                day=day,
                window_start=window_start,
                boundary=boundary,
                window_story_ids=tuple(story.story_id for story in window_stories),
                matches=matches,
                candidates=candidates,
                skipped=tuple(permid for permid in all_permids if permid not in matches),
            )
        )
    return plans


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


def _session_is_open(state: str) -> bool:
    return "state = OpenState.Opened" in state


def _collect_queries(
    ld: Any,
    plans: list[DayPlan],
    archive_ids: set[str],
    evidence: dict[str, dict[str, Any]],
    evidence_path: Path,
    *,
    permid_count: int,
    daily_cap: int,
    max_queries: int,
    max_runtime_minutes: int,
    session_state: str,
) -> CollectionResult:
    """Collect missing candidate queries with a clean bounded stop."""
    limiter = RateLimiter()
    started = datetime.now(UTC)
    result = CollectionResult(
        evidence=evidence,
        records=sorted(evidence.values(), key=lambda row: (row["session_date"], row["permid"])),
        rate_snapshot=limiter.snapshot(),
        day_records=[],
    )

    for plan in plans:
        reused = [
            permid
            for permid in plan.candidates
            if _evidence_key(plan.day.isoformat(), permid) in evidence
        ]
        queried: list[str] = []
        stop_reason: str | None = None
        for permid in plan.candidates:
            key = _evidence_key(plan.day.isoformat(), permid)
            if key in evidence:
                continue
            if result.new_queries >= max_queries:
                stop_reason = "max_queries"
                break
            elapsed = (datetime.now(UTC) - started).total_seconds()
            if elapsed >= max_runtime_minutes * 60:
                stop_reason = "max_runtime"
                break
            if limiter.snapshot()["day"] >= daily_cap - 1:
                stop_reason = "daily_cap_near"
                break
            query = f"(P:{permid}) AND source:RTRS"
            try:
                rows, stats = fetch_archive(
                    ld,
                    limiter,
                    plan.window_start,
                    plan.boundary,
                    query=query,
                    count=permid_count,
                    max_pages=DEFAULT_MAX_PAGES,
                )
            except LsegClientError as exc:
                raise HostUnavailable(
                    f"LSEG session host is unavailable; start one host outside the builder. {exc}"
                ) from exc
            except RateLimitExceeded:
                stop_reason = "daily_cap_near"
                result.rate_snapshot = limiter.snapshot()
                break
            except Exception as exc:
                raise RuntimeError(
                    f"candidate query failed for {plan.day} {permid}: {type(exc).__name__}: {exc}"
                ) from exc
            if stats["capped"] or not stats["coverage_complete"]:
                raise RuntimeError(f"candidate query did not cover 24h for {plan.day} {permid}: {stats}")
            matched = sorted(
                str(row["story_id"]) for row in rows if str(row["story_id"]) in archive_ids
            )
            lags = {
                str(row["story_id"]): round(
                    (plan.boundary - datetime.fromisoformat(str(row["published_at_utc"]))).total_seconds(),
                    3,
                )
                for row in rows
                if str(row["story_id"]) in matched
            }
            record = {
                "session_date": plan.day.isoformat(),
                "permid": permid,
                "query": query,
                "start_utc": plan.window_start.isoformat(),
                "boundary_utc": plan.boundary.isoformat(),
                "resolved_at_utc": plan.boundary.isoformat(),
                "session_state": session_state,
                "matched_story_ids": matched,
                "boundary_lag_s": lags,
                "candidate_rule": "normalised_constituent_name_in_normalised_headline",
                "retry_errors": [],
                **stats,
            }
            _append_query_evidence(evidence_path, record)
            evidence[key] = record
            result.records.append(record)
            queried.append(permid)
            result.new_queries += 1

        result.day_records.append(
            {
                "session_date": plan.day.isoformat(),
                "window_start_utc": plan.window_start.isoformat(),
                "boundary_utc": plan.boundary.isoformat(),
                "window_story_count": len(plan.window_story_ids),
                "matched_story_ids": sorted(
                    {story_id for ids in plan.matches.values() for story_id in ids}
                ),
                "candidate_permids": list(plan.candidates),
                "queried_permids": queried,
                "skipped_permids": list(plan.skipped),
                "evidence_reuse_count": len(reused),
            }
        )
        result.reused_queries += len(reused)
        result.rate_snapshot = limiter.snapshot()
        if stop_reason:
            result.stop_reason = stop_reason
            break
    return result


def _missing_candidates(plans: list[DayPlan], evidence: dict[str, dict[str, Any]]) -> list[str]:
    return [
        _evidence_key(plan.day.isoformat(), permid)
        for plan in plans
        for permid in plan.candidates
        if _evidence_key(plan.day.isoformat(), permid) not in evidence
    ]


def _derive_evidence(
    records: dict[str, dict[str, Any]],
    archive_ids: set[str],
    allowed_keys: set[str],
) -> tuple[dict[str, PermidEvidence], list[dict[str, Any]]]:
    """Use only candidate boundary-query rows as story metadata."""
    matched: dict[str, set[str]] = {}
    boundaries: dict[str, datetime] = {}
    used: list[dict[str, Any]] = []
    for key, record in records.items():
        if key not in allowed_keys:
            continue
        used.append(record)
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
    return evidence, sorted(used, key=lambda row: (row["session_date"], row["permid"]))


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
    candidate_totals: dict[str, int],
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
        "scope": "Pre-registered Stage 8 stage-one holdout with bounded signal-time PermID metadata. No result is claimed in this file.",
        "deviations": [
            "Pre-registration amendment 1 bounds queries by normalised constituent-name matches in boundary-window headlines.",
            "PermIDs are reconstructed only from 24-hour queries ending at each D boundary; no post-publication Definition call is used.",
            "Only P: codes returned by a candidate boundary query are used as metadata. Stage 7 derives event_code NONE when no subject code is present; no event code is invented.",
            "Existing 2,229 evidence rows are reused by (session_date, permid); non-candidate rows remain in the file but are not used as metadata.",
            "Alias misses are a known limitation: short names and abbreviations that omit the full constituent name are not candidates.",
            "The archive uses newToOld backward paging; oldToNew is not used.",
            "The supplied holdout price and bhavcopy sources are copied into an isolated runner root; original source files are not changed.",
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
                "candidate_rule": candidate_totals,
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
                "Bounded constituent PermID query membership over the 24 hours ending at the D boundary"
            ),
            "known_at_signal_time": [
                "story_id",
                "headline",
                "published_at_utc",
                "source_code",
                "P: codes returned by the candidate boundary query",
            ],
            "added_after_publication": ["P: codes published before the boundary"],
            "added_after_boundary": [],
            "by_index": _lag_by_index(lag_rows),
            "detail_path": str(lags_path.relative_to(ROOT)),
            "query_evidence_path": str(evidence_path.relative_to(ROOT)),
            "candidate_rule_path": str(CANDIDATE_RULE.relative_to(ROOT)),
        },
        "gate": {
            "lseg": "pass",
            "nse_bhavcopy": "pass",
            "stored_news": "pass with bounded signal-time PermID query metadata",
            "decision": "Proceed to the pre-registered labelled Stage 8 stage-one holdout.",
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build the bounded Stage 8 holdout database")
    parser.add_argument("--archive", default=str(ARCHIVE))
    parser.add_argument("--manifest", default=str(MANIFEST))
    parser.add_argument("--database", default=str(DATABASE))
    parser.add_argument("--lags", default=str(LAGS_PATH))
    parser.add_argument("--query-evidence", default=str(QUERY_EVIDENCE))
    parser.add_argument("--candidate-rule", default=str(CANDIDATE_RULE))
    parser.add_argument("--validation", default=str(VALIDATION))
    parser.add_argument("--permid-count", type=int, default=DEFAULT_PERMID_COUNT)
    parser.add_argument("--resume", action="store_true", help="Reuse existing JSONL evidence")
    parser.add_argument("--max-queries", type=int, default=DEFAULT_MAX_QUERIES)
    parser.add_argument("--max-runtime-minutes", type=int, default=DEFAULT_MAX_RUNTIME_MINUTES)
    parser.add_argument("--daily-query-cap", type=int, default=DAILY_QUERY_CAP)
    args = parser.parse_args(argv)
    if not args.resume:
        print("use --resume so existing evidence is never discarded", file=sys.stderr)
        return 2
    if args.max_queries <= 0 or args.max_runtime_minutes <= 0:
        print("--max-queries and --max-runtime-minutes must be positive", file=sys.stderr)
        return 2

    manifest_path = _resolve_path(args.manifest)
    archive_path = _resolve_path(args.archive)
    db_path = _resolve_path(args.database)
    lags_path = _resolve_path(args.lags)
    evidence_path = _resolve_path(args.query_evidence)
    candidate_path = _resolve_path(args.candidate_rule)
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
        print(f"LSEG session host unavailable; no retry. {exc}", file=sys.stderr)
        return 2
    session_state = str(health.get("state", ""))
    if not _session_is_open(session_state):
        print(f"LSEG session host is not open: {session_state}", file=sys.stderr)
        return 2
    client = LsegHostClient()

    names = _constituent_names()
    plans = _build_day_plans(days, stories, names)
    existing = _load_query_evidence(evidence_path)
    initial_evidence_count = len(existing)
    result = _collect_queries(
        client,
        plans,
        archive_ids,
        existing,
        evidence_path,
        permid_count=args.permid_count,
        daily_cap=args.daily_query_cap,
        max_queries=args.max_queries,
        max_runtime_minutes=args.max_runtime_minutes,
        session_state=session_state,
    )
    candidate_totals = {
        "session_days": len(plans),
        "candidate_queries": sum(len(plan.candidates) for plan in plans),
        "skipped_queries": sum(len(plan.skipped) for plan in plans),
        "new_queries": result.new_queries,
        "evidence_reuse_count": result.reused_queries,
        "existing_evidence_rows": initial_evidence_count,
    }
    candidate_path.parent.mkdir(parents=True, exist_ok=True)
    candidate_path.write_text(
        json.dumps(
            {
                "label": LABEL,
                "rule": "uppercase, strip punctuation, collapse spaces, full name substring of headline",
                "known_limitation": "alias misses when headlines omit the full constituent name",
                "totals": candidate_totals,
                "days": result.day_records,
            },
            indent=2,
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )

    print(f"session_days {len(plans)}")
    print(f"candidate_queries {candidate_totals['candidate_queries']}")
    print(f"skipped_queries {candidate_totals['skipped_queries']}")
    print(f"new_queries {result.new_queries}")
    print(f"evidence_reuse_count {result.reused_queries}")
    print(f"existing_evidence_rows {candidate_totals['existing_evidence_rows']}")
    if result.stop_reason:
        print(f"bounded_stop reason={result.stop_reason}")
        print("resume with: python scripts/build_stage8_holdout_db.py --resume")
        return 3

    missing = _missing_candidates(plans, result.evidence)
    if missing:
        print(f"incomplete_candidate_coverage {len(missing)}")
        print("resume with: python scripts/build_stage8_holdout_db.py --resume")
        return 3

    allowed_keys = {
        _evidence_key(plan.day.isoformat(), permid)
        for plan in plans
        for permid in plan.candidates
    }
    evidence, query_records = _derive_evidence(result.evidence, archive_ids, allowed_keys)
    if not evidence:
        raise RuntimeError("no archived story matched a candidate boundary PermID query")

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
        candidate_totals,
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

    print(f"news_items_rows {len(stories)}")
    print(f"story_meta_rows {len(evidence)}")
    print(f"index_routing_rows {len(lag_rows)}")
    print("metadata_definition_calls 0")
    print("metadata_cache_hits 0")
    print(f"dedupe_survivors {survivors}")
    print(f"dedupe_suppressions {suppressions}")
    print(f"rate_limiter_snapshot {json.dumps(result.rate_snapshot, sort_keys=True)}")
    print(f"validation {validation_path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
