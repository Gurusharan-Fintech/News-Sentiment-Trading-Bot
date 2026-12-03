"""Stage 7A NIFTY runner. Dry run only.

Four commands exist. `--self-test` runs one complete synthetic session from
09:15 to 15:30 IST on 2026-12-03, using stored Stage 4 stories and explicitly
labelled synthetic fills where no stored intraday news exists. `--replay`
rebuilds a stored session from content-addressed outputs without a classifier,
model or broker. `--explain` prints the stored evidence behind one proposal.
`--news-smoke` performs one real LSEG poll and records a routed story or a
documented no-story result. It never fabricates a story.

Only `--index nifty` is accepted in this stage.

Usage:
    python scripts/index_runner.py --index nifty --self-test
    python scripts/index_runner.py --index nifty --replay --session <id>
    python scripts/index_runner.py --index nifty --explain <proposal_id>
    python scripts/index_runner.py --index nifty --news-smoke
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from app.agents.base import contract_id
from app.clock import (
    market_instant,
    now_utc,
    overnight_window,
    to_ist,
    to_utc,
)
from app.config import load_config
from app.indexes.enrichment import NiftyEnricher
from app.intraday import IntradaySession, LsegNewsPollSource
from app.logging_setup import close_logging, configure_logging
from app.news.ingest import Story, fetch_window
from app.ratelimit import RateLimiter
from app.session import LsegSession, SessionError
from app.store import Database

DB_PATH = ROOT / "data" / "db" / "sentiment.db"
LOG_PATH = ROOT / "logs" / "index.log"
SESSION_DATE = date(2026, 12, 3)
POLL_INTERVAL_S = 20
FILL_EVERY_POLLS = 60
FILL_HEADLINES = (
    "SYNTHETIC_FILL NIFTY constituent profit surge and revenue guidance beats estimates",
    "SYNTHETIC_FILL NIFTY constituent margins expand and order book climbs",
    "SYNTHETIC_FILL NIFTY constituent upgrade follows stronger revenues",
    "SYNTHETIC_FILL NIFTY constituent gains share as outlook improves",
    "SYNTHETIC_FILL NIFTY constituent wins approval and raises dividend",
)


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Stage 7A NIFTY dry-run runner")
    parser.add_argument("--index", required=True, choices=("nifty",))
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--self-test", action="store_true", help="run one synthetic session")
    group.add_argument("--replay", action="store_true", help="rebuild a stored session")
    group.add_argument("--explain", metavar="PROPOSAL_ID", help="explain one stored proposal")
    group.add_argument("--news-smoke", action="store_true", help="one real LSEG poll")
    parser.add_argument("--session", help="session id for --replay or --explain")
    args = parser.parse_args(argv)
    if args.replay and not args.session:
        parser.error("--replay requires --session")
    return args


def _stored_stories(db: Any, config: Any) -> list[Story]:
    start, end = overnight_window(SESSION_DATE, config.market)
    return [
        Story(
            story_id=str(row["story_id"]),
            published_at=datetime.fromisoformat(str(row["published_at_utc"])),
            source_code=str(row["source_code"]),
            headline=str(row["headline"]),
        )
        for row in db.news_in_window(start, end)
    ]


def _synthetic_fill_stories(db: Any, at: datetime, sequence: int) -> list[dict[str, Any]]:
    """Five labelled fills using one exact stored NIFTY constituent PermID."""
    rows = db.get_constituents("nifty")
    if not rows or not rows[0]["permid"]:
        raise RuntimeError("NIFTY synthetic fills need a stored constituent PermID")
    permid_code = f"P:{rows[0]['permid']}"
    weight = float(rows[0]["weight"])
    constituent = {
        "ric": str(rows[0]["ric"]),
        "name": str(rows[0]["name"]),
        "weight": round(weight, 6),
        "permid": str(rows[0]["permid"]),
    }
    driver_key = f"{permid_code}|M:3F"
    return [
        {
            "story_id": f"SYN-FILL-{sequence:04d}-{number}",
            "index": "nifty",
            "headline": FILL_HEADLINES[number - 1],
            "published_at": at.isoformat(),
            "source_code": "NS:RTRS/SYNTHETIC_FILL",
            "subject_codes": [permid_code, "M:3F", "G:5B"],
            "permids": [permid_code],
            "weight": weight,
            "novelty": False,
            "event_code": "M:3F",
            "driver_key": driver_key,
            "source_quality": 1.0,
            "metadata_ok": True,
            "metadata_source": "synthetic_fill",
            "matched_constituents": [constituent],
            "route_reason": "entity",
            "route_reason_detail": permid_code,
            "thin_evidence": False,
            "synthetic_fill": True,
        }
        for number in range(1, 6)
    ]


def _run_synthetic_session(db: Any, config: Any) -> tuple[IntradaySession, dict[str, Any]]:
    start = market_instant(SESSION_DATE, "open", config.market)
    close = market_instant(SESSION_DATE, "close", config.market)
    square_off = market_instant(SESSION_DATE, "square_off", config.market)
    last_entry = market_instant(SESSION_DATE, "last_entry", config.market)
    clock = {"now": start}
    session = IntradaySession(db, config, now_fn=lambda: clock["now"])
    session.start()
    session.activate()

    async def run() -> dict[str, Any]:
        stored = _stored_stories(db, config)
        enriched = NiftyEnricher(db).enrich(stored)
        boundary = [story.to_boundary() for story in enriched.stories]
        processed: set[str] = set()
        ticks = 0
        batches = 0
        real_stories = 0
        synthetic_stories = 0
        exit_recorded = False
        fill_interval_s = POLL_INTERVAL_S * FILL_EVERY_POLLS

        while clock["now"] <= close:
            moment = clock["now"]
            batch: list[dict[str, Any]] = []
            if ticks == 0:
                batch.extend(boundary)
                real_stories = len(boundary)
            elapsed = (moment - start).total_seconds()
            if start < moment <= last_entry and elapsed > 0 and int(elapsed) % fill_interval_s == 0:
                sequence = int(elapsed // fill_interval_s)
                fills = _synthetic_fill_stories(db, moment, sequence)
                batch.extend(fills)
                synthetic_stories += len(fills)
            new = [story for story in batch if story["story_id"] not in processed]
            for story in new:
                processed.add(str(story["story_id"]))
                await session.publish_story("nifty", story)
            if new:
                batches += 1
            await session.process_stories()
            if moment >= square_off and not exit_recorded:
                session.record_exit("SQUARE_OFF")
                exit_recorded = True
            ticks += 1
            clock["now"] = moment + timedelta(seconds=POLL_INTERVAL_S)

        return {
            "ticks": ticks,
            "batches": batches,
            "real_stored_stories": real_stories,
            "synthetic_fill_stories": synthetic_stories,
            "stored_enrichment": enriched.counts,
            "stored_drivers": enriched.drivers,
            "exit_recorded": exit_recorded,
            "start_utc": start.isoformat(),
            "end_utc": close.isoformat(),
            "start_ist": to_ist(start).isoformat(),
            "end_ist": to_ist(close).isoformat(),
        }

    stats = asyncio.run(run())
    session.finish()
    return session, stats


def _self_test() -> int:
    configure_logging(log_path=LOG_PATH)
    db = Database(DB_PATH).connect()
    try:
        config = load_config("paper")
        session, stats = _run_synthetic_session(db, config)
        proposals = [
            row["output"] for row in session.results if row["output_type"] == "TradeProposal"
        ]
        proposal_ids = [contract_id(row) for row in proposals]
        explanations = db.proposal_explanations_for(session.session_id)
        explanation_ids = {str(row["proposal_id"]) for row in explanations}
        missing = sorted(set(proposal_ids) - explanation_ids)
        executions = db.execution_reports_for(session.session_id)
        contexts = db.nifty_contexts_for(session.session_id)
        print(f"agents  {len(session.registry)}")
        print(f"session {session.session_id}")
        print(f"window  {stats['start_utc']} .. {stats['end_utc']}")
        print(f"ist     {stats['start_ist']} .. {stats['end_ist']}")
        print(f"ticks   {stats['ticks']} batches {stats['batches']}")
        print(
            f"stored  routed {stats['real_stored_stories']} "
            f"metadata_calls {stats['stored_enrichment']['metadata_calls']}"
        )
        print(f"fills   {stats['synthetic_fill_stories']} labelled synthetic_fill")
        print(f"context {len(contexts)} rows")
        print(
            f"proposals {len(proposals)} explanations {len(explanations)} "
            f"missing {len(missing)}"
        )
        print(f"executions {len(executions)} exit_recorded {stats['exit_recorded']}")
        for proposal_id, proposal in zip(proposal_ids, proposals, strict=True):
            print(
                f"  {proposal_id} {proposal['instrument']} {proposal['option_type']} "
                f"strike={proposal['strike']} lots={proposal['lots']}"
            )
        return 0 if (
            proposals
            and len(proposals) == len(explanations)
            and not missing
            and stats["exit_recorded"]
        ) else 1
    finally:
        db.close()
        close_logging()


def _replay(session_id: str) -> int:
    configure_logging(log_path=LOG_PATH)
    db = Database(DB_PATH).connect()
    try:
        config = load_config("paper")
        session = IntradaySession(db, config, session_id=session_id, replay=True)
        rows = session.replay(session_id)
        print(f"session {session_id}")
        print(f"rows    {len(rows)}")
        for row in rows:
            print(f"{row['output_type']} {row['output']}")
        return 0
    finally:
        db.close()
        close_logging()


def _explain(proposal_id: str, session_id: str | None) -> int:
    configure_logging(log_path=LOG_PATH)
    db = Database(DB_PATH).connect()
    try:
        row = db.proposal_explanation(proposal_id, session_id)
        if row is None:
            print(f"no stored NIFTY proposal {proposal_id}", file=sys.stderr)
            return 2
        stored_session = str(row["session_id"])
        decision_id = str(row["decision_id"])
        context_rows = [
            dict(item)
            for item in db.nifty_contexts_for(stored_session)
            if str(item["driver_key"]) == str(row["driver_key"])
        ]
        portfolio = [
            {
                "cleared": bool(item["cleared"]),
                "reason_codes": json.loads(item["reason_codes_json"]),
                "size_multiplier": item["size_multiplier"],
                "created_at": item["created_at"],
            }
            for item in db.portfolio_limit_decisions_for(stored_session)
            if str(item["decision_id"]) == decision_id
        ]
        intercepted = [
            {
                "state": item["state"],
                "reason_codes": json.loads(item["reason_codes_json"]),
                "created_at": item["created_at"],
            }
            for item in db.intercepted_orders_for(stored_session)
            if str(item["decision_id"]) == decision_id
        ]
        executions = [
            {
                "client_order_id": item["client_order_id"],
                "state": item["state"],
                "created_at": item["created_at"],
            }
            for item in db.execution_reports_for(stored_session)
        ]
        payload = {
            "proposal_id": proposal_id,
            "decision_id": decision_id,
            "session_id": stored_session,
            "driver_key": row["driver_key"],
            "event_code": row["event_code"],
            "story_ids": json.loads(row["story_ids_json"]),
            "permids": json.loads(row["permids_json"]),
            "matched_constituents": json.loads(row["matched_constituents_json"]),
            "sentiment_inputs": json.loads(row["sentiment_inputs_json"]),
            "rsi": json.loads(row["rsi_json"]),
            "chain": json.loads(row["chain_json"]),
            "risk_reason_codes": json.loads(row["risk_reason_codes_json"]),
            "decision_reason_codes": json.loads(row["decision_reason_codes_json"]),
            "main_index_reason_codes": json.loads(row["main_index_reason_codes_json"]),
            "central_reason_codes": json.loads(row["central_reason_codes_json"]),
            "reason_codes": json.loads(row["reason_codes_json"]),
            "nifty_context": context_rows,
            "portfolio_decisions": portfolio,
            "intercepted_orders": intercepted,
            "session_execution_reports": executions,
            "created_at": row["created_at"],
        }
        print(json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False))
        return 0
    finally:
        db.close()
        close_logging()


def _news_smoke() -> int:
    configure_logging(log_path=LOG_PATH)
    db = Database(DB_PATH).connect()
    config = load_config("paper")
    started = to_utc(now_utc())
    session_id = "smoke-" + hashlib.sha256(
        f"{started.isoformat()}|{config.indices['nifty'].model_dump(mode='json')}".encode()
    ).hexdigest()[:16]
    session = LsegSession(
        call_timeout_s=config.session.call_timeout_s,
        backoff=config.session.reconnect_backoff_s,
    )
    try:
        try:
            session.open()
        except SessionError as exc:
            db.save_nifty_news_smoke(
                session_id,
                start=started,
                end=to_utc(now_utc()),
                raw_stories=0,
                routed_stories=0,
                result="session_error",
                story_ids=[],
                created_at=to_utc(now_utc()),
            )
            print(f"news_smoke session_error: {exc}", file=sys.stderr)
            return 3
        ld = __import__("lseg.data", fromlist=["data"])
        source = LsegNewsPollSource(ld, fetch_window, config, db, RateLimiter())
        try:
            stories = asyncio.run(source.poll())
            ended = to_utc(now_utc())
            counts = source.last_result.counts if source.last_result else {}
            result = "routed" if stories else "no_story"
            db.save_nifty_news_smoke(
                session_id,
                start=started,
                end=ended,
                raw_stories=int(counts.get("seen", 0)),
                routed_stories=len(stories),
                result=result,
                story_ids=[str(story["story_id"]) for story in stories],
                created_at=ended,
            )
            print(f"news_smoke {result} raw={counts.get('seen', 0)} routed={len(stories)}")
            for story in stories[:3]:
                print(f"  {story['story_id']} {story['driver_key']} weight={story['weight']}")
            return 0
        except Exception as exc:  # noqa: BLE001 - a poll failure is a result, not a crash
            db.save_nifty_news_smoke(
                session_id,
                start=started,
                end=to_utc(now_utc()),
                raw_stories=0,
                routed_stories=0,
                result="poll_error",
                story_ids=[],
                created_at=to_utc(now_utc()),
            )
            print(f"news_smoke poll_error: {type(exc).__name__}: {exc}", file=sys.stderr)
            return 4
    finally:
        session.close()
        db.close()
        close_logging()


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    if args.self_test:
        return _self_test()
    if args.replay:
        return _replay(str(args.session))
    if args.explain:
        return _explain(str(args.explain), args.session)
    return _news_smoke()


if __name__ == "__main__":
    raise SystemExit(main())
