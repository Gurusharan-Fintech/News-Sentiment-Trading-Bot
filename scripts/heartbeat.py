"""Append one heartbeat line, then exit.

The line carries both zone stamps because that is the only way to tell a wrong
clock from a wrong timezone at a glance. It is written through the shared
structlog processor, so this module never formats a time itself.

Called by the supervisor every five minutes, and usable standalone to prove the
scheduler is alive.

Not a trading process. No session, no network, no LSEG import.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import structlog

from app.logging_setup import close_logging, configure_logging

PROJECT_ROOT = Path(__file__).resolve().parents[1]
LOG_PATH = PROJECT_ROOT / "logs" / "heartbeat.log"


def emit(source: str = "heartbeat", log_path: Path = LOG_PATH) -> None:
    """Write one heartbeat line tagged with `source`."""
    configure_logging(log_path=log_path)
    structlog.get_logger("heartbeat").info("heartbeat", pid=os.getpid(), source=source)
    close_logging()


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    emit(args[0] if args else "heartbeat")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
