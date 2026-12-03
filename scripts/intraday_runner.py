"""Stage 5 intraday runner. Dry run only.

Two commands exist. `--self-test` injects five synthetic Reuters-shaped stories
into the bus and runs the full 22-agent chain for one index. `--replay` rebuilds
a stored session from agent outputs without calling a classifier, a model or a
broker.

No live order, broker API call or forward test is available from this script.

Usage:
    python scripts/intraday_runner.py --self-test --index nifty
    python scripts/intraday_runner.py --replay --session <session_id>
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from app.config import load_config
from app.intraday import ALL_INDICES, IntradaySession, SyntheticNewsSource
from app.logging_setup import close_logging, configure_logging
from app.store import Database

DB_PATH = ROOT / "data" / "db" / "sentiment.db"
LOG_PATH = ROOT / "logs" / "intraday.log"


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Stage 5 intraday dry-run runner")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--self-test", action="store_true", help="inject synthetic stories")
    group.add_argument("--replay", action="store_true", help="rebuild a stored session")
    parser.add_argument("--index", default="nifty", choices=ALL_INDICES)
    parser.add_argument("--session", help="session id for --replay")
    args = parser.parse_args(argv)
    if args.replay and not args.session:
        parser.error("--replay requires --session")
    return args


def _self_test(index: str) -> int:
    configure_logging(log_path=LOG_PATH)
    db = Database(DB_PATH).connect()
    config = load_config("paper")
    session = IntradaySession(db, config)
    try:
        session.start()
        session.activate()
        source = SyntheticNewsSource(index, count=5, now_fn=session.now_fn)

        async def run() -> list[dict[str, object]]:
            stories = await source.poll()
            for story in stories:
                await session.publish_story(index, story)
            return await session.process_stories()

        results = asyncio.run(run())
        proposal = next((row["output"] for row in results if row["output_type"] == "TradeProposal"), None)
        decision = next((row["output"] for row in results if row["output_type"] == "IndexDecision"), None)
        latencies = db.latency_for(session.session_id)

        print(f"agents  {len(session.registry)}")
        for address in session.registry.addresses():
            print(f"  {address}")
        print(f"session {session.session_id}")
        print(f"index   {index}")
        print("stories 5")
        if proposal:
            print(
                f"proposal {proposal['instrument']} {proposal['option_type']} "
                f"strike={proposal['strike']} lots={proposal['lots']} "
                f"premium_outlay={proposal['premium_outlay']}"
            )
        else:
            print("proposal NONE")
        if decision:
            print(
                f"index_decision verdict={decision['verdict']} "
                f"final_size={decision['final_size']} "
                f"reasons={','.join(decision['reason_codes']) or '-'}"
            )
        print(f"latency {len(latencies)} records")
        session.finish()
        return 0 if proposal and decision else 1
    finally:
        db.close()
        close_logging()


def _replay(session_id: str) -> int:
    configure_logging(log_path=LOG_PATH)
    db = Database(DB_PATH).connect()
    config = load_config("paper")
    session = IntradaySession(db, config, session_id=session_id, replay=True)
    try:
        rows = session.replay(session_id)
        print(f"session {session_id}")
        print(f"rows    {len(rows)}")
        for row in rows:
            print(f"{row['output_type']} {row['output']}")
        return 0
    finally:
        db.close()
        close_logging()


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    if args.self_test:
        return _self_test(args.index)
    return _replay(str(args.session))


if __name__ == "__main__":
    raise SystemExit(main())
