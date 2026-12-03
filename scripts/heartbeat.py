"""Append one timestamped line to logs/heartbeat.log, then exit.

Exists only to prove the scheduler works before the bot does. The Stage 2 gate
is a task that fires with the lid closed and no console window, and this line is
the only evidence that it did. If the line is missing, the scheduler is not
working, whatever the task says.

Not a trading process. No session, no network, no LSEG import.
"""

from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")
PROJECT_ROOT = Path(__file__).resolve().parents[1]
LOG_PATH = PROJECT_ROOT / "logs" / "heartbeat.log"


def append_heartbeat(log_path: Path = LOG_PATH) -> str:
    """Write one IST-stamped line to `log_path` and return it."""
    log_path.parent.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(IST).isoformat(timespec="seconds")
    line = f"{stamp} pid={os.getpid()}"
    with log_path.open("a", encoding="utf-8") as handle:
        handle.write(line + "\n")
    return line


def main() -> int:
    append_heartbeat()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
