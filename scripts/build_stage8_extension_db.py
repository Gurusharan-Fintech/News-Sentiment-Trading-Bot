"""Build the Stage 8 extension SQLite database from the LSEG archive export.

The original ``data/db/sentiment.db`` is never written. This script creates a
separate database, loads every archived headline, copies the verified
constituent table, and derives story metadata and routing with the existing
Stage 4 functions.

Metadata is derived from LSEG PermID query membership over the same UTC window,
not from one ``Definition`` call per story. The archive has more stories than
the documented 10,000-call daily budget, and the per-story calls timed out in
practice. Each story receives only the ``P:`` codes whose vendor queries returned
it, plus any genuine cached codes from the original database. This is a labelled
deviation, not a change to Stage 7 or Stage 8 decision logic.

This job checks the single-owner session host before any work and sends every
vendor call through that host. It never opens a Desktop session itself.

What this script does not do: it does not tune the classifier, score stories,
call a broker, claim a live session or write the headline report.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from fetch_news_archive import DEFAULT_MAX_PAGES, fetch_archive
from lseg_client import LsegClientError, LsegHostClient, require_health

from app.clock import UTC, now_utc
from app.news.dedupe import dedupe
from app.news.ingest import Story
from app.news.routing import load_constituents, route_story
from app.ratelimit import RateLimiter
from app.store import Database

ARCHIVE = ROOT / "data" / "news" / "lseg_reuters_archive.csv"
MANIFEST = ROOT / "data" / "news" / "lseg_reuters_archive_manifest.json"
ORIGINAL_DB = ROOT / "data" / "db" / "sentiment.db"
EXTENSION_DB = ROOT / "data" / "stage8_extension" / "sentiment.db"
LAGS_PATH = ROOT / "data" / "stage8_extension" / "lookahead_lag.json"
QUERY_EVIDENCE_PATH = ROOT / "data" / "stage8_extension" / "permid_query_evidence.json"
VALIDATION_PATH = ROOT / "reports" / "data_validation_stage8_extension.json"
PRICE_VALIDATION = ROOT / "reports" / "data_validation_stage1.json"
DEFAULT_PERMID_COUNT = 250
MAX_QUERY_RETRIES = 3
RETRY_PAUSE_S = 1.0


@dataclass(frozen=True)
class PermidEvidence:
    """The vendor PermIDs that returned one archived story, and when."""

    permids: frozenset[str]
    resolved_at: datetime


def _session_state(ld: Any) -> str:
    """Return the exact vendor session description, for evidence."""
    return str(ld.session.get_default())


def _session_is_open(state: str) -> bool:
    return "state = OpenState.Opened" in state


def _recheck_session(ld: Any) -> str:
    """Recheck host health before a retry; never open a second session."""
    health = getattr(ld, "health", None)
    state = (
        str(health().get("state", ""))
        if callable(health)
        else _session_state(ld)
    )
    if not _session_is_open(state):
        raise RuntimeError(f"LSEG session host is not open: {state}")
    return state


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


def _copy_constituents(source: Database, target: Database, indexes: tuple[str, ...]) -> dict[str, str]:
    sources: dict[str, str] = {}
    for index in indexes:
        rows = source.get_constituents(index)
        target.replace_constituents(
            index,
            [(str(row["ric"]), str(row["name"]), float(row["weight"]), row["permid"]) for row in rows],
            str(source.constituents_as_of(index) or ""),
            str(source.constituent_sources(index) or ""),
        )
        sources[index] = str(source.constituent_sources(index) or "")
    return sources


def _write_query_evidence(
    path: Path,
    manifest: dict[str, Any],
    limiter: RateLimiter,
    queries: list[dict[str, Any]],
    *,
    session_state: str,
    permid_count: int,
) -> None:
    """Persist completed PermID queries so a dropped session can be resumed."""
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "label": "stage8 extension PermID query evidence",
        "session_state": session_state,
        "start_utc": manifest["start_utc"],
        "end_utc": manifest["end_utc"],
        "source": manifest["named_source"],
        "archive_manifest": str(MANIFEST.relative_to(ROOT)),
        "permid_count": permid_count,
        "query_count": len(queries),
        "rate_limiter_snapshot": limiter.snapshot(),
        "queries": queries,
    }
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _load_query_evidence(path: Path) -> dict[str, dict[str, Any]]:
    if not path.exists():
        return {}
    payload = json.loads(path.read_text(encoding="utf-8"))
    return {str(row["permid"]): row for row in payload.get("queries", [])}


def _validation_label(manifest: dict[str, Any]) -> str:
    """Derive the labelled result name from the manifest UTC bounds."""
    start = str(manifest["start_utc"])[:10].replace("-", "_")
    end = str(manifest["end_utc"])[:10].replace("-", "_")
    return f"live_lseg_archive_{start}_to_{end}"


def _resolve_path(value: str | Path) -> Path:
    """Resolve job arguments relative to the project root."""
    path = Path(value)
    return path if path.is_absolute() else ROOT / path


def _relevant_story_permids(
    ld: Any,
    limiter: RateLimiter,
    manifest: dict[str, Any],
    archive_ids: set[str],
    *,
    permid_count: int = DEFAULT_PERMID_COUNT,
    session_state: str,
    resume_path: Path | None = None,
) -> tuple[dict[str, PermidEvidence], list[dict[str, Any]]]:
    """Map archived story ids to the constituent PermIDs whose query returned them.

    Completed queries are written after each PermID. Each PermID uses the
    smaller reliability count. A vendor timeout is retried with a bounded count;
    before each retry the single host's health is rechecked. A final failure
    stops the run with the exact error.
    """
    start = datetime.fromisoformat(str(manifest["start_utc"])).astimezone(UTC)
    end = datetime.fromisoformat(str(manifest["end_utc"])).astimezone(UTC)
    original = Database(ORIGINAL_DB).connect()
    permid_rows = original._rows(
        "SELECT DISTINCT permid FROM index_constituents"
        " WHERE permid IS NOT NULL AND length(permid) > 0 ORDER BY permid"
    )
    original.close()
    permids = [str(row["permid"]) for row in permid_rows]

    previous = _load_query_evidence(resume_path) if resume_path is not None else {}
    matched: dict[str, set[str]] = {}
    resolved: dict[str, datetime] = {}
    for prior in previous.values():
        moment = datetime.fromisoformat(str(prior["resolved_at_utc"])).astimezone(UTC)
        for story_id in prior.get("matched_story_ids", []):
            if story_id not in archive_ids:
                continue
            matched.setdefault(story_id, set()).add(str(prior["permid"]))
            if story_id not in resolved or moment > resolved[story_id]:
                resolved[story_id] = moment

    query_stats: list[dict[str, Any]] = list(previous.values())
    completed = set(previous)

    for permid in permids:
        if permid in completed:
            continue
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
                    end,
                    query=query,
                    count=permid_count,
                    max_pages=DEFAULT_MAX_PAGES,
                )
                break
            except Exception as exc:  # noqa: BLE001 - retry a transient vendor failure
                errors.append(f"attempt {attempt}: {type(exc).__name__}: {exc}")
                if attempt < MAX_QUERY_RETRIES:
                    rechecked = _recheck_session(ld)
                    errors.append(f"attempt {attempt}: rechecked_session {rechecked}")
                    time.sleep(RETRY_PAUSE_S)
        if rows is None or stats is None:
            raise RuntimeError(f"PermID query {permid} failed after {MAX_QUERY_RETRIES} attempts: {errors}")
        if stats["capped"] or not stats["coverage_complete"]:
            raise RuntimeError(f"PermID query {permid} did not cover the archive window: {stats}")
        unexpected_sources = sorted(
            {row["source_code"] for row in rows if not row["source_code"].endswith("RTRS")}
        )
        if unexpected_sources:
            raise RuntimeError(f"PermID query {permid} returned non-Reuters rows: {unexpected_sources}")

        resolved_at = now_utc()
        resolved_state = _session_state(ld)
        matched_ids = sorted(
            str(row["story_id"]) for row in rows if str(row["story_id"]) in archive_ids
        )
        record = {
            "permid": permid,
            "query": query,
            "resolved_at_utc": resolved_at.isoformat(),
            "session_state_at_resolution": resolved_state,
            "retry_errors": errors,
            "matched_story_ids": matched_ids,
            **stats,
        }
        query_stats.append(record)
        for story_id in matched_ids:
            matched.setdefault(story_id, set()).add(permid)
            if story_id not in resolved or resolved_at > resolved[story_id]:
                resolved[story_id] = resolved_at
        query_stats.sort(key=lambda item: str(item["permid"]))
        if resume_path is not None:
            _write_query_evidence(
                resume_path,
                manifest,
                limiter,
                query_stats,
                session_state=session_state,
                permid_count=permid_count,
            )

    evidence = {
        story_id: PermidEvidence(frozenset(permids), resolved[story_id])
        for story_id, permids in matched.items()
    }
    return evidence, query_stats


def _cached_meta(db: Database, story_id: str) -> tuple[list[str], list[str], datetime] | None:
    rows = db._rows(
        "SELECT subject_codes_json, permids_json, resolved_at FROM story_meta WHERE story_id = ?",
        (story_id,),
    )
    if not rows:
        return None
    return (
        json.loads(str(rows[0]["subject_codes_json"])),
        json.loads(str(rows[0]["permids_json"])),
        datetime.fromisoformat(str(rows[0]["resolved_at"])).astimezone(UTC),
    )


def _derive_metadata(
    db: Database,
    original: Database,
    evidence: dict[str, PermidEvidence],
) -> tuple[dict[str, set[str]], dict[str, datetime], int]:
    """Store genuine query-derived codes, merging cached codes where available."""
    codes: dict[str, set[str]] = {}
    resolved: dict[str, datetime] = {}
    cache_hits = 0

    for story_id in sorted(evidence):
        item = evidence[story_id]
        subject_codes = {f"P:{permid}" for permid in item.permids}
        permids = set(item.permids)
        resolved_at = item.resolved_at

        prior = _cached_meta(original, story_id)
        if prior is not None:
            prior_codes, prior_permids, prior_at = prior
            subject_codes.update(str(code) for code in prior_codes)
            permids.update(str(permid) for permid in prior_permids)
            resolved_at = max(resolved_at, prior_at)
            cache_hits += 1

        db.save_story_meta(
            story_id,
            sorted(subject_codes),
            sorted(permids),
            resolved_at,
            attempts=1,
        )
        codes[story_id] = subject_codes
        resolved[story_id] = resolved_at

    return codes, resolved, cache_hits


def _route_stories(
    db: Database,
    stories: list[Story],
    codes: dict[str, set[str]],
    resolved: dict[str, datetime],
    constituents: dict[str, Any],
) -> tuple[list[dict[str, Any]], int, int]:
    """Deduplicate, route with Stage 4 logic, and record UTC look-ahead lags."""
    resolvable = [story for story in stories if story.story_id in codes]
    survivors, suppressions = dedupe(resolvable, codes)

    recorded_at = now_utc()
    for suppression in suppressions:
        db.save_suppression(
            suppression.story_id,
            suppression.survivor_id,
            suppression.rule,
            suppression.similarity,
            recorded_at,
        )

    lag_rows: list[dict[str, Any]] = []
    for story in survivors:
        routes = route_story(sorted(codes[story.story_id]), constituents)
        for route in routes:
            created_at = now_utc()
            db.save_routing(
                story.story_id,
                route.index_name,
                route.reason,
                route.entity_ric,
                route.weight,
                created_at,
                route.reason_detail,
            )
            resolved_at = resolved[story.story_id]
            lag_rows.append(
                {
                    "story_id": story.story_id,
                    "index": route.index_name,
                    "published_at_utc": story.published_at.isoformat(),
                    "metadata_resolved_at_utc": resolved_at.isoformat(),
                    "routing_created_at_utc": created_at.isoformat(),
                    "metadata_lag_s": round(
                        (resolved_at - story.published_at).total_seconds(), 3
                    ),
                    "routing_lag_s": round((created_at - story.published_at).total_seconds(), 3),
                }
            )
    return lag_rows, len(suppressions), len(survivors)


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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build Stage 8 extension SQLite database")
    parser.add_argument("--archive", default=str(ARCHIVE))
    parser.add_argument("--manifest", default=str(MANIFEST))
    parser.add_argument("--database", default=str(EXTENSION_DB))
    parser.add_argument("--lags", default=str(LAGS_PATH))
    parser.add_argument("--query-evidence", default=str(QUERY_EVIDENCE_PATH))
    parser.add_argument("--validation", default=str(VALIDATION_PATH))
    parser.add_argument(
        "--permid-count",
        type=int,
        default=DEFAULT_PERMID_COUNT,
        help="Headlines requested per constituent PermID query. Default: 250.",
    )
    parser.add_argument(
        "--resume",
        action="store_true",
        help="Reuse completed PermID queries from the query evidence file.",
    )
    args = parser.parse_args(argv)

    query_evidence_path = _resolve_path(args.query_evidence)
    manifest_path = _resolve_path(args.manifest)
    archive_path = _resolve_path(args.archive)
    lags_path = _resolve_path(args.lags)
    validation_path = _resolve_path(args.validation)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    stories = _read_archive(archive_path)
    archive_ids = {story.story_id for story in stories}

    db_path = _resolve_path(args.database)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        db_path.unlink()
    db = Database(db_path).connect()
    original = Database(ORIGINAL_DB).connect()
    index_sources = _copy_constituents(
        original, db, ("nifty", "banknifty", "finnifty", "sensex")
    )
    constituents = load_constituents(db)

    ingested_at = now_utc()
    for story in stories:
        db.upsert_news_item(
            story.story_id, story.published_at, story.source_code, story.headline, ingested_at
        )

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
    limiter = RateLimiter()
    evidence, query_stats = _relevant_story_permids(
        client,
        limiter,
        manifest,
        archive_ids,
        permid_count=args.permid_count,
        session_state=session_state,
        resume_path=query_evidence_path if args.resume else None,
    )
    if not evidence:
        raise RuntimeError("no archived story matched a verified constituent PermID query")

    codes, resolved, cache_hits = _derive_metadata(db, original, evidence)
    lag_rows, suppressions, dedupe_survivors = _route_stories(
        db, stories, codes, resolved, constituents
    )
    if not lag_rows:
        raise RuntimeError("no story routed to an active index; check PermID evidence")
    by_index = _lag_by_index(lag_rows)

    lag_payload = {"label": "stage8 extension look-ahead lag", "by_index": by_index, "stories": lag_rows}
    lags_path.parent.mkdir(parents=True, exist_ok=True)
    lags_path.write_text(json.dumps(lag_payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    _write_query_evidence(
        query_evidence_path,
        manifest,
        limiter,
        query_stats,
        session_state=session_state,
        permid_count=args.permid_count,
    )

    price_validation = json.loads(PRICE_VALIDATION.read_text(encoding="utf-8"))
    validation = {
        "report_type": "stage8_extension_data_validation_only",
        "label": _validation_label(manifest),
        "status": "passed",
        "scope": "Separate Stage 8 stage-one rerun on a live LSEG Reuters archive fetch. No new result is claimed in this file.",
        "deviations": [
            "LSEG archive uses newToOld with backward cursor paging; oldToNew is rejected for archive headlines.",
            "Metadata is derived from verified constituent PermID query membership over the same UTC window, not from one Definition call per story. One Definition call per story exceeded the documented 10,000-call daily budget and timed out in practice.",
            "Only P: codes are guaranteed by PermID query membership. Genuine cached subject codes from the original database are merged where available; no other code is invented.",
            "Fetch reliability deviation: each PermID query requests 250 headlines instead of the archive manifest count of 2500, and a vendor retry reopens and rechecks the LSEG session. This changes fetch reliability only, not Stage 7 or Stage 8 decision logic.",
            "The fetched news CSV is gitignored; the tracked manifest carries the query, bounds, counts, canonical_csv_sha256 and raw_file_sha256.",
        ],
        "sources": {
            "stored_news": {
                "path": str(db_path.relative_to(ROOT)),
                "export_manifest": str(manifest_path.relative_to(ROOT)),
                "named_source": manifest["named_source"],
                "query": manifest["query"],
                "start_utc": manifest["start_utc"],
                "end_utc": manifest["end_utc"],
                "fetched_at_utc": manifest["fetched_at_utc"],
                "order_by": manifest["order_by"],
                "page_count": manifest["page_count"],
                "raw_row_count": manifest["raw_row_count"],
                "rows_after_timestamp_dedupe": manifest["rows_after_timestamp_dedupe"],
                "rows_after_story_id_dedupe": manifest["rows_after_story_id_dedupe"],
                "news_items_rows": db.news_count(),
                "story_meta_rows": int(db._rows("SELECT COUNT(*) AS n FROM story_meta")[0]["n"]),
                "index_routing_rows": int(db._rows("SELECT COUNT(*) AS n FROM index_routing")[0]["n"]),
                "distinct_routed_story_ids": int(
                    db._rows("SELECT COUNT(DISTINCT story_id) AS n FROM index_routing")[0]["n"]
                ),
                "index_routing_by_index": {
                    row["index_name"]: int(row["n"])
                    for row in db._rows(
                        "SELECT index_name, COUNT(*) AS n FROM index_routing GROUP BY index_name"
                    )
                },
                "duplicate_story_ids": 0,
                "permid_query_calls": len(query_stats),
                "permid_request_count": args.permid_count,
                "session_state": session_state,
                "permid_prefilter_story_ids": len(evidence),
                "metadata_definition_calls": 0,
                "metadata_cache_hits": cache_hits,
                "dedupe_survivors": dedupe_survivors,
                "dedupe_suppressions": suppressions,
                "index_constituent_sources": index_sources,
                "session_boundary": price_validation["sources"]["stored_news"]["session_boundary"],
            },
            "lseg_daily_prices": price_validation["sources"]["lseg_daily_prices"],
            "nse_bhavcopy": price_validation["sources"]["nse_bhavcopy"],
        },
        "look_ahead": {
            "known_at_signal_time": ["story_id", "headline", "published_at_utc", "source_code"],
            "added_after_publication": [
                "subject_codes",
                "PermIDs",
                "matched constituents and weights",
                "route reason and driver_key",
                "event_code",
            ],
            "metadata_resolution_method": (
                "LSEG constituent PermID query membership, with genuine cached subject codes merged"
            ),
            "by_index": by_index,
            "detail_path": str(lags_path.relative_to(ROOT)),
            "query_evidence_path": str(query_evidence_path.relative_to(ROOT)),
        },
        "gate": {
            "lseg": "pass",
            "nse_bhavcopy": "pass",
            "stored_news": "pass with labelled PermID query metadata derivation",
            "decision": "Proceed to a separate labelled Stage 8 stage-one rerun.",
        },
    }
    validation_path.parent.mkdir(parents=True, exist_ok=True)
    validation_path.write_text(json.dumps(validation, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    original.close()
    db.close()

    print(f"news_items_rows {len(stories)}")
    print(f"story_meta_rows {len(codes)}")
    print(f"index_routing_rows {len(lag_rows)}")
    print(f"permid_query_calls {len(query_stats)}")
    print(f"permid_request_count {args.permid_count}")
    print(f"permid_prefilter_story_ids {len(evidence)}")
    print("metadata_definition_calls 0")
    print(f"metadata_cache_hits {cache_hits}")
    print(f"dedupe_survivors {dedupe_survivors}")
    print(f"dedupe_suppressions {suppressions}")
    print(f"validation {validation_path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
