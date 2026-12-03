"""Hold the LSEG session for one trading day, and produce the 09:00 report.

Started detached by `scripts/supervisor.py` at pre_open (08:45 IST), so it is
already up when the report is due. The report is an internal timer at
report_time (09:00 IST), not a supervisor tick: the supervisor runs every five
minutes, and a five-minute tick cannot produce a nine o'clock report.

The report is written once per trade date. A restart after the report time finds
the file and skips it, rather than overwriting a report somebody has already read.
A session that starts after the report time still produces that day's report once,
and logs how late it was. That is the laptop-woke-at-09:20 case.

`--report-at HH:MM` is a test-only override. It moves the report instant inside
the session so the timer can be proved without waiting for the next 09:00. It
never changes the trade date: that is fixed from the IST date at session start.

Single-instance guarding is the supervisor's job, not this script's: it only
starts a runner when the recorded pid is dead. Run this by hand and you can start
a second session.

What this module does not do: no trading, no proposals, no orders.
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from collections.abc import Callable, Sequence
from datetime import UTC, date, datetime
from datetime import time as day_time
from pathlib import Path
from typing import Any

import structlog

from app.clock import IST, market_instant, now_utc, session_window, to_ist
from app.config import load_config
from app.logging_setup import close_logging, configure_logging
from app.premarket import run_premarket
from app.ratelimit import RateLimiter
from app.session import HealthStatus, LsegSession, SessionError
from app.store import Database

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SESSION_LOG = PROJECT_ROOT / "logs" / "session.log"
SESSION_PID = PROJECT_ROOT / "logs" / "session.pid"
DB_PATH = PROJECT_ROOT / "data" / "db" / "sentiment.db"
REPORTS_DIR = PROJECT_ROOT / "reports"


def parse_report_at(value: str) -> day_time:
    """Parse an IST HH:MM override. Not a timestamp: the date comes from the session."""
    try:
        return day_time.fromisoformat(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(
            f"report time must be HH:MM in IST, got {value!r}"
        ) from exc


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """CLI arguments. The only override is the test-only report instant."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--report-at",
        type=parse_report_at,
        default=None,
        metavar="HH:MM",
        help="test-only: move the report instant inside the session, in IST",
    )
    return parser.parse_args(argv)


def report_instant(
    trade_date: date, market: Any, override: day_time | None = None
) -> datetime:
    """The UTC report instant, from config or from the test-only override."""
    if override is None:
        return market_instant(trade_date, "report", market)
    return datetime.combine(trade_date, override, tzinfo=IST).astimezone(UTC)


def _produce_report(trade_date, config, database: Database, log) -> bool:
    """Generate the pre-market report once. True when it exists afterwards."""
    target = REPORTS_DIR / f"premarket_{trade_date.isoformat()}.json"
    if target.exists():
        log.info("premarket.skipped", reason="already written", path=str(target))
        return True
    try:
        import lseg.data as ld

        run_premarket(
            trade_date=trade_date,
            config=config,
            ld=ld,
            db=database,
            out_dir=REPORTS_DIR,
            limiter=RateLimiter(),
        )
    except Exception as exc:  # noqa: BLE001 - a failed report must not kill the session
        log.error("premarket.failed", error=f"{type(exc).__name__}: {exc}")
        return False
    log.info("premarket.stored", path=str(target))
    return True


def check_health(session: Any, log: Any) -> bool:
    """Handle one typed health result. Returns False only when the run must stop.

    SLOW means the probe exceeded its timeout while the vendor still reports an
    opened session. It is logged at warning and the session continues: reconnect
    at 09:15 on a live day costs more than the slow call did. CLOSED means the
    link is gone, so a reconnect is attempted once here.
    """
    status, latency = session.health_check()
    latency_ms = round(latency * 1000, 1)
    if status is HealthStatus.OK:
        log.info("runner.health", status=status.value, latency_ms=latency_ms)
        return True
    if status is HealthStatus.SLOW:
        log.warning("runner.health_slow", latency_ms=latency_ms, reconnect=False)
        return True

    log.error("runner.health_closed", latency_ms=latency_ms, reconnect=True)
    if not session.reconnect():
        log.error("runner.giving_up", reason="reconnect_failed")
        return False
    return True


def main(
    argv: Sequence[str] | None = None,
    *,
    now_fn: Callable[[], datetime] | None = None,
    sleep_fn: Callable[[float], None] | None = None,
    session_factory: Callable[[Any], Any] | None = None,
    database_factory: Callable[[Path], Any] | None = None,
    produce_report: Callable[..., bool] | None = None,
    closes_at: datetime | None = None,
    log_path: Path | None = None,
) -> int:
    """Run one session. Keyword hooks exist so the timer needs no vendor or day."""
    args = parse_args(argv)
    clock = now_fn or now_utc
    sleeper = sleep_fn or time.sleep
    configure_logging(log_path=log_path or SESSION_LOG)
    log = structlog.get_logger("session_runner")
    config = load_config("paper")

    make_session = session_factory or (
        lambda cfg: LsegSession(
            call_timeout_s=cfg.session.call_timeout_s,
            backoff=cfg.session.reconnect_backoff_s,
        )
    )
    session = make_session(config)
    try:
        session.open()
    except SessionError as exc:
        log.error("runner.open_failed", error=str(exc))
        close_logging()
        return 1

    SESSION_PID.write_text(str(os.getpid()), encoding="utf-8")

    started_at = clock()
    trade_date = to_ist(started_at).date()
    report_at = report_instant(trade_date, config.market, args.report_at)
    _, market_close = session_window(trade_date, config.market)
    end_at = closes_at if closes_at is not None else market_close
    log.info(
        "runner.started",
        pid=os.getpid(),
        trade_date=trade_date.isoformat(),
        report_at_utc=report_at.isoformat(),
        closes_utc=end_at.isoformat(),
    )
    log.info(
        "premarket.armed",
        trade_date=trade_date.isoformat(),
        report_at_utc=report_at.isoformat(),
        report_at_ist=to_ist(report_at).strftime("%H:%M IST"),
        override="true" if args.report_at is not None else "false",
    )

    make_database = database_factory or (lambda path: Database(path).connect())
    database = make_database(DB_PATH)
    producer = produce_report or _produce_report
    report_done = False
    try:
        current = started_at
        while current < end_at:
            if not report_done and current >= report_at:
                late_s = max(0.0, (current - report_at).total_seconds())
                if late_s:
                    log.warning(
                        "premarket.late",
                        trade_date=trade_date.isoformat(),
                        late_s=round(late_s, 1),
                    )
                log.info(
                    "premarket.due",
                    trade_date=trade_date.isoformat(),
                    at_utc=current.isoformat(),
                )
                report_done = producer(trade_date, config, database, log)
                log.info(
                    "premarket.written",
                    trade_date=trade_date.isoformat(),
                    ok=report_done,
                )

            if not check_health(session, log):
                break

            pause = float(config.session.health_check_interval_s)
            if not report_done:
                pause = min(pause, max(1.0, (report_at - current).total_seconds()))
            sleeper(pause)
            current = clock()
    finally:
        database.close()
        session.close()
        SESSION_PID.unlink(missing_ok=True)
        log.info("runner.stopped", pid=os.getpid())
        close_logging()
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
