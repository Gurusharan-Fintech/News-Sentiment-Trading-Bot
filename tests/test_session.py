"""Session behaviour that must hold without a vendor.

The live path is proven by `scripts/connectivity_report.py`. These tests cover
the parts that must never regress: a timeout actually releases the caller, a
slow probe is re-probed before it is believed, and health_check never raises.
"""

from __future__ import annotations

import time
from collections.abc import Callable

import pytest

from app.session import HealthStatus, LsegSession, SessionError, SessionTimeout, _call_with_timeout


def test_health_check_before_open_is_closed() -> None:
    status, latency = LsegSession().health_check()
    assert status is HealthStatus.CLOSED
    assert latency == 0.0


def test_close_is_safe_when_never_opened() -> None:
    LsegSession().close()


def test_call_returns_the_value() -> None:
    value, elapsed = _call_with_timeout(lambda: 42, 1.0, "fast")
    assert value == 42
    assert elapsed >= 0.0


def test_call_raises_a_timeout_rather_than_hanging() -> None:
    started = time.perf_counter()
    with pytest.raises(SessionTimeout, match="exceeded"):
        _call_with_timeout(lambda: time.sleep(2), 0.05, "slow")
    assert time.perf_counter() - started < 1.0


def test_call_reraises_the_underlying_error() -> None:
    def boom() -> None:
        raise ValueError("vendor said no")

    with pytest.raises(ValueError, match="vendor said no"):
        _call_with_timeout(boom, 1.0, "boom")


def test_session_timeout_is_a_session_error() -> None:
    assert issubclass(SessionTimeout, SessionError)


def _probes(
    monkeypatch: pytest.MonkeyPatch, results: list[tuple[HealthStatus, float]]
) -> tuple[LsegSession, list[int]]:
    """Replace one probe with a fixed sequence and record how often it ran."""
    session = LsegSession(slow_reprobe_delay_s=0.0)
    calls: list[int] = []

    def fake_probe() -> tuple[HealthStatus, float]:
        calls.append(len(calls) + 1)
        return results[min(len(calls) - 1, len(results) - 1)]

    probe: Callable[[], tuple[HealthStatus, float]] = fake_probe
    monkeypatch.setattr(session, "_probe", probe)
    return session, calls


def test_one_slow_probe_is_reprobed_and_can_recover(monkeypatch: pytest.MonkeyPatch) -> None:
    session = LsegSession(slow_reprobe_delay_s=0.0)
    results = iter([(HealthStatus.SLOW, 6.0), (HealthStatus.OK, 0.7)])
    calls: list[int] = []

    def fake_probe() -> tuple[HealthStatus, float]:
        calls.append(len(calls) + 1)
        return next(results)

    monkeypatch.setattr(session, "_probe", fake_probe)
    status, latency = session.health_check()
    assert status is HealthStatus.OK
    assert latency == pytest.approx(6.7)
    assert calls == [1, 2]


def test_two_slow_probes_stay_slow(monkeypatch: pytest.MonkeyPatch) -> None:
    session = LsegSession(slow_reprobe_delay_s=0.0)
    session, calls = _probes(monkeypatch, [(HealthStatus.SLOW, 6.0)])
    status, _ = session.health_check()
    assert status is HealthStatus.SLOW
    assert len(calls) == 2


def test_closed_probe_is_believed_immediately(monkeypatch: pytest.MonkeyPatch) -> None:
    session = LsegSession(slow_reprobe_delay_s=0.0)
    session, calls = _probes(monkeypatch, [(HealthStatus.CLOSED, 0.0)])
    status, _ = session.health_check()
    assert status is HealthStatus.CLOSED
    assert len(calls) == 1
