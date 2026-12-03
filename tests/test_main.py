"""Tests for the `--check` entry point. No session, no network."""

from __future__ import annotations

import pytest

from app import main as cli


def _index_rows(out: str) -> dict[str, list[str]]:
    """Parse the index table into {name: [name, ric, lot, tradable, shadow, weekly]}."""
    rows = {}
    for line in out.splitlines():
        parts = line.split()
        if len(parts) == 6 and parts[1].startswith("."):
            rows[parts[0]] = parts
    return rows


def test_check_exits_zero(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["--check"]) == 0
    assert capsys.readouterr().err == ""


def test_check_reports_the_gate_values(capsys: pytest.CaptureFixture[str]) -> None:
    cli.main(["--check"])
    out = capsys.readouterr().out
    assert "environment : paper" in out
    assert "timezone    : Asia/Kolkata" in out
    assert "capital_inr : 500000" in out


def test_check_marks_only_nifty_tradable(capsys: pytest.CaptureFixture[str]) -> None:
    cli.main(["--check"])
    rows = _index_rows(capsys.readouterr().out)
    assert set(rows) == {"nifty", "banknifty", "finnifty", "sensex"}
    assert rows["nifty"][3] == "yes"
    assert rows["nifty"][4] == "no"
    for name in ("banknifty", "finnifty", "sensex"):
        assert rows[name][3] == "no", name
        assert rows[name][4] == "yes", name


def test_unknown_argument_is_a_usage_error(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["--run"]) != 0
    assert "usage:" in capsys.readouterr().err


def test_no_argument_is_a_usage_error(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main([]) != 0
    assert "usage:" in capsys.readouterr().err
