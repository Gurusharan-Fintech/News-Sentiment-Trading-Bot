"""The heartbeat line carries both zones, and they must agree.

The line is the only liveness evidence there is, so the format is asserted here
rather than eyeballed in a log.
"""

from __future__ import annotations

import importlib.util
import os
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
HEARTBEAT = REPO_ROOT / "scripts" / "heartbeat.py"


@pytest.fixture(scope="module")
def heartbeat():
    spec = importlib.util.spec_from_file_location("heartbeat_probe", HEARTBEAT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _fields(line: str) -> dict[str, str]:
    return dict(part.split("=", 1) for part in line.split() if "=" in part)


def test_line_carries_both_zones_and_the_pid(heartbeat, tmp_path: Path) -> None:
    log_path = tmp_path / "logs" / "heartbeat.log"
    heartbeat.emit("test", log_path)

    fields = _fields(log_path.read_text(encoding="utf-8").strip())

    assert fields["pid"] == str(os.getpid())
    assert fields["source"] == "test"

    utc = datetime.strptime(fields["ts_utc"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
    ist = datetime.fromisoformat(fields["ts_ist"])
    # Both fields describe the same instant, so compare wall-clock readings:
    # the printed values must differ by exactly the IST offset.
    assert ist.replace(tzinfo=None) - utc.replace(tzinfo=None) == timedelta(hours=5, minutes=30)
    assert ist.utcoffset() == timedelta(hours=5, minutes=30)


def test_lines_append(heartbeat, tmp_path: Path) -> None:
    log_path = tmp_path / "logs" / "heartbeat.log"
    heartbeat.emit("one", log_path)
    heartbeat.emit("two", log_path)
    assert len(log_path.read_text(encoding="utf-8").splitlines()) == 2
