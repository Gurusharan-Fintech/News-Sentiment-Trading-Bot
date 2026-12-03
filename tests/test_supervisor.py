"""The supervisor decides from instants, never from local wall-clock.

These tests pin the decision at fixed UTC instants, so they hold on a laptop in
Hong Kong, a runner in UTC, or anywhere else.
"""

from __future__ import annotations

import importlib.util
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest

from app.config import load_config

REPO_ROOT = Path(__file__).resolve().parents[1]
SUPERVISOR = REPO_ROOT / "scripts" / "supervisor.py"

TRADE_DATE = "2026-12-04"
INSIDE = datetime(2026, 12, 4, 4, 0, tzinfo=UTC)      # 09:30 IST
PRE_OPEN = datetime(2026, 12, 4, 3, 20, tzinfo=UTC)   # 08:50 IST, after pre_open
BEFORE = datetime(2026, 12, 4, 3, 0, tzinfo=UTC)      # 08:30 IST, before pre_open
AFTER = datetime(2026, 12, 4, 11, 0, tzinfo=UTC)      # 16:30 IST


@pytest.fixture(scope="module")
def supervisor():
    spec = importlib.util.spec_from_file_location("supervisor_probe", SUPERVISOR)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def market():
    return load_config("paper").market


def test_before_open_is_outside(supervisor, market) -> None:
    assert supervisor.evaluate(BEFORE, market, pid_path=Path("unused"))[0] == "outside_window"


def test_after_pre_open_starts_the_session(supervisor, market, tmp_path: Path) -> None:
    """The session must be up before the report, not at the open."""
    pid_path = tmp_path / "session.pid"
    pid_path.write_text("999999", encoding="utf-8")
    assert supervisor.evaluate(PRE_OPEN, market, pid_path=pid_path)[0] == "start_session"


def test_after_close_is_outside(supervisor, market) -> None:
    assert supervisor.evaluate(AFTER, market, pid_path=Path("unused"))[0] == "outside_window"


def test_inside_without_a_session_starts_one(supervisor, market, tmp_path: Path) -> None:
    pid_path = tmp_path / "session.pid"
    pid_path.write_text("999999", encoding="utf-8")
    assert supervisor.evaluate(INSIDE, market, pid_path=pid_path)[0] == "start_session"


def test_inside_with_a_live_session_does_nothing(supervisor, market, tmp_path: Path) -> None:
    pid_path = tmp_path / "session.pid"
    pid_path.write_text(str(os.getpid()), encoding="utf-8")
    state, pid = supervisor.evaluate(INSIDE, market, pid_path=pid_path)
    assert state == "already_running"
    assert pid == os.getpid()


def test_pid_alive_rejects_nonsense() -> None:
    spec = importlib.util.spec_from_file_location("supervisor_probe2", SUPERVISOR)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.pid_alive(0) is False
    assert module.pid_alive(-1) is False
