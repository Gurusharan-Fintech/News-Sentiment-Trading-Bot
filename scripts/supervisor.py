"""Execution-plane entry point. Task Scheduler runs this every five minutes.

It decides from UTC and IST only. The machine's local timezone is never read, so
a laptop that wakes in Hong Kong, Delhi or anywhere else makes the same decision
at the same instant.

Behaviour on one tick, against the active window (pre_open to close):
  outside the window            -> write a heartbeat, exit
  inside the window, no session -> start the session runner, exit
  inside the window, session up -> write a heartbeat, exit

The session runner is spawned detached. This process never waits for it and
never owns the session.

What this module does not do: it does not trade, does not read news, and does
not restart a session that is alive but unhealthy. The runner health-checks
itself; a supervisor that also restarts would fight it.
"""

from __future__ import annotations

import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import structlog

from app.clock import IST, active_window, now_utc, to_ist
from app.config import MarketSection, load_config
from app.logging_setup import close_logging, configure_logging

PROJECT_ROOT = Path(__file__).resolve().parents[1]
HEARTBEAT_LOG = PROJECT_ROOT / "logs" / "heartbeat.log"
SESSION_PID = PROJECT_ROOT / "logs" / "session.pid"
RUNNER = PROJECT_ROOT / "scripts" / "session_runner.py"

STILL_ACTIVE = 259
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000


def pid_alive(pid: int) -> bool:
    """True if `pid` is a live process. Never raises."""
    if pid <= 0:
        return False
    if os.name == "nt":
        import ctypes

        kernel32 = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not handle:
            return False
        try:
            code = ctypes.c_ulong()
            if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
                return False
            return code.value == STILL_ACTIVE
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def running_session(pid_path: Path = SESSION_PID) -> int | None:
    """The pid of a live session runner, or None."""
    try:
        pid = int(pid_path.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return None
    return pid if pid_alive(pid) else None


def evaluate(now: datetime, market: MarketSection, pid_path: Path | None = None) -> tuple[str, int | None]:
    """Decide one tick. Returns (state, session_pid).

    States: outside_window, already_running, start_session.
    """
    trade_date = to_ist(now).date()
    opens_at, closes_at = active_window(trade_date, market)
    if not opens_at <= now <= closes_at:
        return "outside_window", None
    pid = running_session(pid_path if pid_path is not None else SESSION_PID)
    if pid is not None:
        return "already_running", pid
    return "start_session", None


def spawn_runner() -> int:
    """Start the session runner detached and return its pid."""
    flags = 0
    if os.name == "nt":
        flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    process = subprocess.Popen(
        [sys.executable, str(RUNNER)],
        cwd=str(PROJECT_ROOT),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=flags,
        close_fds=True,
    )
    return process.pid


def main(argv: list[str] | None = None, *, now: datetime | None = None, spawn: bool = True) -> int:
    """Run one supervisor tick. `now` and `spawn` exist for tests."""
    configure_logging(log_path=HEARTBEAT_LOG)
    log = structlog.get_logger("supervisor")
    moment = now if now is not None else now_utc()
    config = load_config("paper")

    state, pid = evaluate(moment, config.market)
    if state == "start_session" and spawn:
        try:
            pid = spawn_runner()
            state = "started_session"
        except OSError as exc:
            state = "spawn_failed"
            log.error("supervisor.spawn_failed", error=str(exc))

    trade_date = to_ist(moment).date()
    opens_at, closes_at = active_window(trade_date, config.market)
    log.info(
        "supervisor",
        state=state,
        pid=os.getpid(),
        session_pid=pid or "-",
        trade_date=trade_date.isoformat(),
        window_ist=f"{opens_at.astimezone(IST):%H:%M}-{closes_at.astimezone(IST):%H:%M}",
        window_utc=f"{opens_at:%H:%M}-{closes_at:%H:%M}",
    )
    close_logging()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
