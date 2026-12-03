"""The 09:00 timer and the typed health gate, without a vendor or a calendar.

`--report-at HH:MM` moves the report instant inside one session. These tests
drive the real runner with a stepping clock and a scripted session, so the four
F1 behaviours are proven from log lines, not from a wait until tomorrow.
"""

from __future__ import annotations

import importlib.util
import sys
from datetime import UTC, date, datetime
from pathlib import Path

import pytest
import structlog

from app.config import load_config
from app.logging_setup import close_logging, configure_logging
from app.session import HealthStatus

REPO_ROOT = Path(__file__).resolve().parents[1]
RUNNER = REPO_ROOT / "scripts" / "session_runner.py"


@pytest.fixture(scope="module")
def runner():
    spec = importlib.util.spec_from_file_location("session_runner_probe", RUNNER)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


class StepClock:
    """A clock that advances one moment per sleep and clamps at the end."""

    def __init__(self, moments: list[datetime]) -> None:
        self.moments = moments
        self.index = 0
        self.sleeps: list[float] = []

    def __call__(self) -> datetime:
        return self.moments[min(self.index, len(self.moments) - 1)]

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.index += 1


class FakeSession:
    def __init__(self, statuses: list[HealthStatus] | None = None) -> None:
        self.statuses = statuses or [HealthStatus.OK]
        self.health_calls = 0
        self.reconnects = 0
        self.opened = False

    def open(self) -> None:
        self.opened = True

    def health_check(self) -> tuple[HealthStatus, float]:
        index = min(self.health_calls, len(self.statuses) - 1)
        self.health_calls += 1
        return self.statuses[index], 0.25

    def reconnect(self) -> bool:
        self.reconnects += 1
        return True

    def close(self) -> None:
        self.opened = False


class FakeDatabase:
    def close(self) -> None:
        return None


def _run(
    runner,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    *,
    argv: list[str],
    moments: list[datetime],
    statuses: list[HealthStatus] | None = None,
) -> tuple[int, FakeSession, list[date], str]:
    log_path = tmp_path / "session.log"
    monkeypatch.setattr(runner, "SESSION_LOG", log_path)
    monkeypatch.setattr(runner, "SESSION_PID", tmp_path / "session.pid")
    monkeypatch.setattr(runner, "DB_PATH", tmp_path / "db.sqlite")
    monkeypatch.setattr(runner, "REPORTS_DIR", tmp_path / "reports")

    clock = StepClock(moments)
    session = FakeSession(statuses)
    produced: list[date] = []

    def produce(trade_date, config, database, log) -> bool:
        produced.append(trade_date)
        out = tmp_path / "reports"
        out.mkdir(exist_ok=True)
        (out / f"premarket_{trade_date.isoformat()}.json").write_text("{}", encoding="utf-8")
        return True

    code = runner.main(
        argv,
        now_fn=clock,
        sleep_fn=clock.sleep,
        session_factory=lambda config: session,
        database_factory=lambda path: FakeDatabase(),
        produce_report=produce,
        closes_at=moments[-1],
    )
    return code, session, produced, log_path.read_text(encoding="utf-8")


def test_no_override_uses_the_config_report_time(runner) -> None:
    config = load_config("paper")
    assert runner.parse_args([]).report_at is None
    assert runner.report_instant(date(2026, 12, 4), config.market).isoformat() == (
        "2026-12-04T03:30:00+00:00"
    )


def test_report_fires_once_inside_the_window(runner, monkeypatch, tmp_path) -> None:
    """F1a and F1b: two minutes ahead, then no second fire."""
    moments = [
        datetime(2026, 12, 4, 3, 28, tzinfo=UTC),  # 08:58 IST
        datetime(2026, 12, 4, 3, 30, tzinfo=UTC),  # 09:00 IST, due
        datetime(2026, 12, 4, 3, 31, tzinfo=UTC),
        datetime(2026, 12, 4, 3, 32, tzinfo=UTC),
    ]
    code, session, produced, text = _run(
        runner, monkeypatch, tmp_path, argv=["--report-at", "09:00"], moments=moments
    )

    assert code == 0
    assert produced == [date(2026, 12, 4)]
    assert text.count("event=premarket.due") == 1
    assert text.count("event=premarket.written") == 1
    assert "event=premarket.armed trade_date=2026-12-04 report_at_utc=2026-12-04T03:30:00+00:00" in text
    assert "override=true" in text
    assert "event=premarket.due trade_date=2026-12-04 at_utc=2026-12-04T03:30:00+00:00" in text
    assert session.reconnects == 0


def test_real_path_is_armed_without_an_override(runner, monkeypatch, tmp_path) -> None:
    """The production 09:00 path, log-proven before tomorrow's live run."""
    moments = [
        datetime(2026, 12, 4, 3, 28, tzinfo=UTC),
        datetime(2026, 12, 4, 3, 30, tzinfo=UTC),
        datetime(2026, 12, 4, 3, 31, tzinfo=UTC),
        datetime(2026, 12, 4, 3, 32, tzinfo=UTC),
    ]
    _, _, produced, text = _run(runner, monkeypatch, tmp_path, argv=[], moments=moments)

    assert produced == [date(2026, 12, 4)]
    assert "override=false" in text
    assert "report_at_utc=2026-12-04T03:30:00+00:00" in text


def test_trade_date_comes_from_the_session_not_the_wall_clock(
    runner, monkeypatch, tmp_path
) -> None:
    """F1c: 22:40 IST on 3 Dec is 01:10 on 4 Dec in UTC+8, but the date stays 3 Dec."""
    moments = [
        datetime(2026, 12, 3, 17, 10, tzinfo=UTC),  # 22:40 IST, 01:10 local next day
        datetime(2026, 12, 3, 17, 15, tzinfo=UTC),  # 22:45 IST override
        datetime(2026, 12, 3, 17, 16, tzinfo=UTC),
        datetime(2026, 12, 3, 17, 20, tzinfo=UTC),
    ]
    _, _, produced, text = _run(
        runner, monkeypatch, tmp_path, argv=["--report-at", "22:45"], moments=moments
    )

    assert produced == [date(2026, 12, 3)]
    assert "event=premarket.armed trade_date=2026-12-03 report_at_utc=2026-12-03T17:15:00+00:00" in text
    assert "event=premarket.due trade_date=2026-12-03" in text


def test_late_start_fires_once_and_logs_the_delay(runner, monkeypatch, tmp_path) -> None:
    """F1d: a laptop waking at 09:10 still gets the 09:00 report."""
    moments = [
        datetime(2026, 12, 4, 3, 40, tzinfo=UTC),  # 09:10 IST
        datetime(2026, 12, 4, 3, 41, tzinfo=UTC),
        datetime(2026, 12, 4, 3, 42, tzinfo=UTC),
    ]
    _, _, produced, text = _run(
        runner, monkeypatch, tmp_path, argv=["--report-at", "09:00"], moments=moments
    )

    assert produced == [date(2026, 12, 4)]
    assert text.count("event=premarket.due") == 1
    assert text.count("event=premarket.written") == 1
    assert "event=premarket.late trade_date=2026-12-04 late_s=600.0" in text


def test_slow_health_does_not_reconnect(runner, monkeypatch, tmp_path) -> None:
    path = tmp_path / "health.log"
    configure_logging(log_path=path)
    try:
        session = FakeSession([HealthStatus.SLOW])
        assert runner.check_health(session, structlog.get_logger("probe")) is True
    finally:
        close_logging()
    text = path.read_text(encoding="utf-8")

    assert session.reconnects == 0
    assert "event=runner.health_slow" in text
    assert "event=runner.health_closed" not in text
    assert "event=session.health_check_failed" not in text


def test_closed_health_reconnects(runner, monkeypatch, tmp_path) -> None:
    path = tmp_path / "health.log"
    configure_logging(log_path=path)
    try:
        session = FakeSession([HealthStatus.CLOSED])
        log = structlog.get_logger("probe")
        assert runner.check_health(session, log) is True
        log.warning("session.reconnect", attempt=1)
    finally:
        close_logging()
    text = path.read_text(encoding="utf-8")

    assert session.reconnects == 1
    assert "event=runner.health_closed" in text
    assert "event=session.reconnect" in text


def test_one_hour_of_slow_probes_triggers_no_reconnect(runner, tmp_path) -> None:
    """90 probes at 40 s, with 30 slow, in the shape of the old bad hour."""
    path = tmp_path / "hour.log"
    statuses = [HealthStatus.SLOW if i % 3 == 0 else HealthStatus.OK for i in range(90)]
    configure_logging(log_path=path)
    try:
        session = FakeSession(statuses)
        log = structlog.get_logger("probe")
        for _ in range(90):
            assert runner.check_health(session, log) is True
    finally:
        close_logging()
    text = path.read_text(encoding="utf-8")

    assert session.reconnects == 0
    assert text.count("event=runner.health_slow") == 30
    assert text.count("event=session.health_check_failed") == 0
