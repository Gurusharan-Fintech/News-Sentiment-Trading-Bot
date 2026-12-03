"""Tests for the session stubs.

The point of these is that nothing pretends to work. When Stage 3 lands, these
tests are deleted and replaced by real ones.
"""

from __future__ import annotations

import pytest

from app.session import LsegSession


@pytest.fixture
def session() -> LsegSession:
    return LsegSession()


def test_open_is_not_implemented(session: LsegSession) -> None:
    with pytest.raises(NotImplementedError, match="Stage 3"):
        session.open()


def test_health_check_is_not_implemented(session: LsegSession) -> None:
    with pytest.raises(NotImplementedError, match="Stage 3"):
        session.health_check()


def test_close_is_not_implemented(session: LsegSession) -> None:
    with pytest.raises(NotImplementedError, match="Stage 3"):
        session.close()
