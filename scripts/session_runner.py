"""Hold the LSEG session for one trading day.

Started detached by `scripts/supervisor.py`. Opens the session, records its pid,
health-checks on the configured interval, reconnects when a check fails, and
exits at the session close time. Stage 5 replaces this with the trading process;
for now it exists so that "start a session" means something real.

Single-instance guarding is the supervisor's job, not this script's: it only
starts a runner when the recorded pid is dead. Run this by hand and you can
start a second session.

What this module does not do: no news, no signals, no orders.
"""

from __future__ import annotations

import os
import time
from pathlib import Path

import structlog

from app.clock import now_utc, session_window, to_ist
from app.config import load_config
from app.logging_setup import close_logging, configure_logging
from app.session import LsegSession, SessionError

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SESSION_LOG = PROJECT_ROOT / "logs" / "session.log"
SESSION_PID = PROJECT_ROOT / "logs" / "session.pid"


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
    _, closes_at = session_window(trade_date, config.market)
    log.info("runner.started", pid=os.getpid(), closes_utc=f"{closes_at:%H:%M}")

    try:
        while now_utc() < closes_at:
            healthy, latency = session.health_check()
            log.info("runner.health", healthy=healthy, latency_ms=round(latency * 1000, 1))
            if not healthy and not session.reconnect():
                log.error("runner.giving_up")
                break
            time.sleep(config.session.health_check_interval_s)
    finally:
        session.close()
        SESSION_PID.unlink(missing_ok=True)
        log.info("runner.stopped", pid=os.getpid())
        close_logging()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
