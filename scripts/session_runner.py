"""Hold the LSEG session for one trading day, and produce the 09:00 report.

Started detached by `scripts/supervisor.py` at pre_open (08:45 IST), so it is
already up when the report is due. The report is an internal timer at
report_time (09:00 IST), not a supervisor tick: the supervisor runs every five
minutes, and a five-minute tick cannot produce a nine o'clock report.

The report is written once per trade date. A restart after the report time finds
the file and skips it, rather than overwriting a report somebody has already read.

Single-instance guarding is the supervisor's job, not this script's: it only
starts a runner when the recorded pid is dead. Run this by hand and you can start
a second session.

What this module does not do: no trading, no proposals, no orders.
"""

from __future__ import annotations

import os
import time
from pathlib import Path

import structlog

from app.clock import market_instant, now_utc, session_window, to_ist
from app.config import load_config
from app.logging_setup import close_logging, configure_logging
from app.premarket import run_premarket
from app.ratelimit import RateLimiter
from app.session import LsegSession, SessionError
from app.store import Database

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SESSION_LOG = PROJECT_ROOT / "logs" / "session.log"
SESSION_PID = PROJECT_ROOT / "logs" / "session.pid"
DB_PATH = PROJECT_ROOT / "data" / "db" / "sentiment.db"
REPORTS_DIR = PROJECT_ROOT / "reports"


def _produce_report(trade_date, config, database: Database, log) -> bool:
    """Generate the pre-market report once. True when it exists afterwards."""
    target = REPORTS_DIR / f"premarket_{trade_date.isoformat()}.json"
    if target.exists():
        log.info("runner.report_skipped", reason="already written", path=str(target))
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
        log.error("runner.report_failed", error=f"{type(exc).__name__}: {exc}")
        return False
    log.info("runner.report_written", path=str(target))
    return True


def main() -> int:
    configure_logging(log_path=SESSION_LOG)
    log = structlog.get_logger("session_runner")
    config = load_config("paper")

    session = LsegSession(
        call_timeout_s=config.session.call_timeout_s,
        backoff=config.session.reconnect_backoff_s,
    )
    try:
        session.open()
    except SessionError as exc:
        log.error("runner.open_failed", error=str(exc))
        close_logging()
        return 1

    SESSION_PID.write_text(str(os.getpid()), encoding="utf-8")
    trade_date = to_ist(now_utc()).date()
    report_at = market_instant(trade_date, "report", config.market)
    _, closes_at = session_window(trade_date, config.market)
    log.info(
        "runner.started",
        pid=os.getpid(),
        report_at_ist=to_ist(report_at).strftime("%H:%M"),
        closes_utc=f"{closes_at:%H:%M}",
    )

    database = Database(DB_PATH).connect()
    report_done = False
    try:
        while now_utc() < closes_at:
            if not report_done and now_utc() >= report_at:
                report_done = _produce_report(trade_date, config, database, log)

            healthy, latency = session.health_check()
            log.info("runner.health", healthy=healthy, latency_ms=round(latency * 1000, 1))
            if not healthy and not session.reconnect():
                log.error("runner.giving_up")
                break

            pause = float(config.session.health_check_interval_s)
            if not report_done:
                pause = min(pause, max(1.0, (report_at - now_utc()).total_seconds()))
            time.sleep(pause)
    finally:
        database.close()
        session.close()
        SESSION_PID.unlink(missing_ok=True)
        log.info("runner.stopped", pid=os.getpid())
        close_logging()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
