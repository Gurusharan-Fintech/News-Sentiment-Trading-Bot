"""Generate the pre-market report for one trade date.

Usage: python scripts/premarket_report.py --date 2026-12-02 [--out DIR]

Exit codes: 0 written, 2 bad arguments, 3 no session, 4 pipeline failed.
"""

from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

import structlog

from app.clock import now_utc, to_ist
from app.config import load_config
from app.logging_setup import close_logging, configure_logging
from app.premarket import run_premarket
from app.ratelimit import RateLimiter
from app.session import LsegSession, SessionError
from app.store import Database

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DB_PATH = PROJECT_ROOT / "data" / "db" / "sentiment.db"
REPORTS_DIR = PROJECT_ROOT / "reports"


def main(argv: list[str] | None = None) -> int:
    configure_logging()
    log = structlog.get_logger("premarket_cli")

    parser = argparse.ArgumentParser(description="Pre-market news report")
    parser.add_argument("--date", required=True, help="trade date, YYYY-MM-DD")
    parser.add_argument("--out", default=str(REPORTS_DIR), help="output directory")
    parser.add_argument(
        "--replay",
        action="store_true",
        help="rebuild from stored news_items instead of querying the vendor",
    )
    args = parser.parse_args(argv)

    try:
        trade_date = date.fromisoformat(args.date)
    except ValueError:
        print(f"not a date: {args.date}", file=sys.stderr)
        close_logging()
        return 2

    config = load_config("paper")
    session = LsegSession(
        call_timeout_s=config.session.call_timeout_s,
        backoff=config.session.reconnect_backoff_s,
    )
    database = Database(DB_PATH)

    try:
        session.open()
    except SessionError as exc:
        print(f"session error: {exc}", file=sys.stderr)
        close_logging()
        return 3

    try:
        database.connect()
        report = run_premarket(
            trade_date=trade_date,
            config=config,
            ld=__import__("lseg.data", fromlist=["data"]),
            db=database,
            out_dir=Path(args.out),
            limiter=RateLimiter(),
            replay=args.replay,
        )
    except Exception as exc:  # noqa: BLE001 - reported with a traceback-free message
        log.error("premarket.failed", error=f"{type(exc).__name__}: {exc}")
        print(f"pipeline failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        close_logging()
        return 4
    finally:
        database.close()
        session.close()

    counts = report["counts"]
    print(f"report   {args.out}/premarket_{trade_date.isoformat()}.json")
    print(f"window   {report['window']['start_utc']} .. {report['window']['end_utc']}"
          f"  covered={report['window']['covered']}")
    print(f"stories  seen {counts['seen']}  suppressed {counts['suppressed']}"
          f"  scored {counts['scored']}  unresolved {counts['unresolved']}")
    for index in report["indices"]:
        if not index["constituents_available"]:
            print(f"{index['name']:<10} no constituents, nothing routed")
            continue
        print(f"{index['name']:<10} stories {index['stories']:<4} "
              f"net {index['weighted_net_sentiment']:+7.2f}  "
              f"entity {index['routing']['entity']} / sector {index['routing']['sector']}")
    for warning in report["warnings"]:
        print(f"warning  {warning}")
    log.info(
        "premarket.done",
        trade_date=trade_date.isoformat(),
        ist=to_ist(now_utc()).strftime("%H:%M"),
        **counts,
    )
    close_logging()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
