"""Session behaviour that must hold without a vendor.

The live path is proven by `scripts/connectivity_report.py`. These tests cover
the parts that must never regress: a timeout actually releases the caller, and
health_check never raises.
"""

from __future__ import annotations

import time

import pytest

from app.session import LsegSession, SessionError, SessionTimeout, _call_with_timeout


def test_health_check_before_open_is_false() -> None:
    healthy, latency = LsegSession().health_check()
    assert healthy is False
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
