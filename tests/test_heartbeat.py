"""Tests for the heartbeat probe.

The real proof of `scripts/heartbeat.py` is the scheduled fire in the Stage 2
gate. This test only guards the line format, so a broken timestamp is caught
before it is mistaken for a broken scheduler.
"""

from __future__ import annotations

import importlib.util
import os
import sys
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


def test_appends_one_ist_stamped_line(heartbeat, tmp_path: Path) -> None:
    log_path = tmp_path / "logs" / "heartbeat.log"
    line = heartbeat.append_heartbeat(log_path)

    assert log_path.read_text(encoding="utf-8") == line + "\n"
    assert line.endswith(f"pid={os.getpid()}")
    # IST is UTC+05:30 and has no daylight saving, so the offset is constant.
    assert "+05:30" in line


def test_appends_rather_than_truncates(heartbeat, tmp_path: Path) -> None:
    log_path = tmp_path / "logs" / "heartbeat.log"
    heartbeat.append_heartbeat(log_path)
    heartbeat.append_heartbeat(log_path)
    assert len(log_path.read_text(encoding="utf-8").splitlines()) == 2
