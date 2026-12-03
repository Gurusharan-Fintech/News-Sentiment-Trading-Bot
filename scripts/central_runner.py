"""Stage 6 central runner. Dry run only.

--self-test injects fixture decisions through the real 22-agent registry. It
proves collapse, opposite-sign conflict, an intercepted limit breach and a
CLOSED health event. --ledger prints a per-agent summary for a UTC window.

No broker call, live order, LLM provider or fabricated live result exists here.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys_path = str(ROOT / "src")
if sys_path not in sys.path:
    sys.path.insert(0, sys_path)

from app.agents.base import contract_id
from app.agents.central import CentralAgent
from app.clock import now_utc, to_utc
from app.config import load_config
from app.intraday import IntradaySession
from app.ledger import Ledger
from app.logging_setup import close_logging, configure_logging
from app.session import HealthStatus
from app.store import Database

DB_PATH = ROOT / "data" / "db" / "sentiment.db"
LOG_PATH = ROOT / "logs" / "intraday.log"


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Stage 6 central runner")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--self-test", action="store_true")
    group.add_argument("--ledger", action="store_true")
    parser.add_argument("--days", type=int, default=7)
    args = parser.parse_args(argv)
    if args.ledger and args.days <= 0:
        parser.error("--days must be positive")
    return args


def _story(
    index: str,
    story_id: str,
    driver_key: str,
    headline: str = "Reliance Industries beats estimates as profits surge",
) -> dict[str, Any]:
    return {
        "story_id": story_id,
        "index": index,
        "headline": headline,
        "published_at": to_utc(now_utc()).isoformat(),
        "source_code": "NS:RTRS",
        "subject_codes": ["P:4295873232", "M:3F"],
        "permids": ["P:4295873232"],
        "weight": 1.0,
        "novelty": False,
        "event_code": "M:3F",
        "driver_key": driver_key,
        "source_quality": 1.0,
        "metadata_ok": True,
    }


def _stories(index: str, prefix: str, driver_key: str, count: int = 5) -> list[dict[str, Any]]:
    """Five stories clear the thin-evidence gate without claiming real evidence."""
    return [
        _story(index, f"{prefix}-{number}", driver_key) for number in range(1, count + 1)
    ]


def _fixture_candidate(
    decision_id: str,
    index: str,
    sign: int,
    driver_key: str,
    *,
    created_at: datetime,
) -> dict[str, Any]:
    """A labelled fixture. No broker quote or live result is implied."""
    option_type = "CE" if sign > 0 else "PE"
    proposal = {
        "cluster_id": "fixture-cluster",
        "index": index,
        "instrument": f"{index.upper()}-{option_type}-24000",
        "expiry": "2026-12-10",
        "strike": 24000.0,
        "option_type": option_type,
        "delta_target": 0.55 if sign > 0 else -0.45,
        "lots": 1,
        "premium_outlay": 7800.0,
        "stop_level": 78.0,
        "target_level": 204.0,
        "time_stop_min": 90,
        "expected_slippage": 0.008,
        "created_at": created_at.isoformat(),
    }
    decision = {
        "proposal_id": decision_id,
        "verdict": "approve",
        "final_size": 1,
        "reason_codes": [],
        "book_context": {"open_positions": 0, "max_positions": 2},
        "created_at": created_at.isoformat(),
    }
    return {
        "decision_id": contract_id(decision),
        "index": index,
        "driver_key": driver_key,
        "sign": sign,
        "liquidity": 100.0,
        "sensitivity": 0.55,
        "decision": decision,
        "proposal": proposal,
    }


def _self_test() -> int:
    configure_logging(log_path=LOG_PATH)
    db = Database(DB_PATH).connect()
    config = load_config("paper")
    session = IntradaySession(db, config)
    now = to_utc(now_utc())
    try:
        session.start()
        session.activate()
        central = session.registry.agents["central.central_main"]
        assert isinstance(central, CentralAgent)

        async def run() -> None:
            for story in (
                _stories("nifty", "COL-N", "collapse-driver")
                + _stories("banknifty", "COL-B", "collapse-driver")
                + _stories("finnifty", "COL-F", "collapse-driver")
            ):
                await session.publish_story(str(story["index"]), story)
            await session.process_stories()

        asyncio.run(run())

        collapse_rows = db.collapse_records_for(session.session_id)
        executions = db.execution_reports_for(session.session_id)
        decisions = [
            row["output"] for row in session.results if row["output_type"] == "IndexDecision"
        ]
        proposals = [
            row["output"] for row in session.results if row["output_type"] == "TradeProposal"
        ]

        conflict_candidates = [
            _fixture_candidate("conflict-up", "nifty", 1, "conflict-driver", created_at=now),
            _fixture_candidate("conflict-down", "banknifty", -1, "conflict-driver", created_at=now),
        ]
        conflict = central.collapse(conflict_candidates, now)
        conflict_contexts = [
            central.compute(
                {
                    "decision": item["decision"],
                    "proposal": item["proposal"],
                    "portfolio_context": {
                        "state": "ACTIVE",
                        "entries_allowed": True,
                        "halted": False,
                        "flat": True,
                        "open_positions": 0,
                        "max_positions": 2,
                        "daily_loss_pct": 0.0,
                        "daily_loss_halt_pct": 1.5,
                    },
                    "driver_key": "conflict-driver",
                    "collapse": conflict.to_dict(),
                },
                now,
            ).portfolio_context["veto_reason_codes"]
            for item in conflict_candidates
        ]

        for number in (1, 2):
            db.save_execution_report(
                session.session_id,
                client_order_id=f"fixture-open-{session.session_id}-{number}",
                broker_order_id="NONE",
                state="dry_run",
                filled_qty=1,
                avg_price=100.0,
                slippage=0.0,
                created_at=now,
            )

        async def run_blocked() -> None:
            for story in _stories("nifty", "BLOCK", "blocked-driver"):
                await session.publish_story("nifty", story)
            await session.process_stories()

        before_block = len(db.execution_reports_for(session.session_id))
        asyncio.run(run_blocked())
        after_block = len(db.execution_reports_for(session.session_id))
        intercepted = db.intercepted_orders_for(session.session_id)

        report = session.monitor.check(HealthStatus.CLOSED)
        exit_path = session.record_exit("stage6-self-test")

        print(f"agents  {len(session.registry)}")
        print(f"session {session.session_id}")
        print(f"collapse_suppressed {len(collapse_rows)}")
        print(f"collapse_survivors  {len([d for d in decisions if d['verdict'] != 'reject'])}")
        print(f"collapse_final_size {max(int(d['final_size']) for d in decisions)}")
        print(f"collapse_single_trade_size {max(int(p['lots']) for p in proposals)}")
        print(f"execution_reports_collapse {len(executions)}")
        conflict_reasons = sorted({code for codes in conflict_contexts for code in codes})
        print(f"conflict_rejected {len(conflict.conflicts)}")
        print(f"conflict_reason {','.join(conflict_reasons)}")
        print(f"limit_intercepted {len(intercepted)}")
        limit_reasons = json.loads(str(intercepted[-1]["reason_codes_json"]))
        print(f"limit_reason {','.join(sorted(set(limit_reasons)))}")
        print(f"limit_execution_reports_before {before_block}")
        print(f"limit_execution_reports_after {after_block}")
        print(f"health_lseg {report.lseg.value} state {session.state}")
        print(f"entries_allowed {session.entries_allowed} exit_handling {session.exit_handling}")
        print(f"exit_path {exit_path['path']}")

        ok = (
            len(session.registry) == 22
            and len(collapse_rows) == 2
            and len(executions) == 1
            and len(conflict.conflicts) == 2
            and all("COLLAPSE_CONFLICT" in codes for codes in conflict_contexts)
            and len(intercepted) >= 1
            and before_block == after_block
            and session.state == "RECOVERY"
            and not session.entries_allowed
            and session.exit_handling
            and exit_path["path"] == "EXIT_BYPASS_APPROVAL"
        )
        session.finish()
        return 0 if ok else 1
    finally:
        db.close()
        close_logging()


def _ledger(days: int) -> int:
    db = Database(DB_PATH).connect()
    try:
        rows = Ledger(db, now_fn=now_utc).summary(days=days)
        print(f"window_days {days}")
        print(f"rows {len(rows)}")
        if rows:
            print("agent_name proposals approvals rejections vetoes collapses "
                  "avg_latency_ms realised_pnl outcome_labels")
            for row in rows:
                print(
                    f"{row['agent_name']} {row['proposals']} {row['approvals']} "
                    f"{row['rejections']} {row['vetoes']} {row['collapses']} "
                    f"{row['avg_latency_ms']} {row['realised_pnl']} "
                    f"{','.join(row['outcome_labels']) or '-'}"
                )
        return 0
    finally:
        db.close()


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    if args.self_test:
        return _self_test()
    return _ledger(args.days)


if __name__ == "__main__":
    raise SystemExit(main())
