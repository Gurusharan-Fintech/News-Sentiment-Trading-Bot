"""Time invariance and the naive-time guard.

The five-zone test does not merely compare numbers: it first proves the process
timezone actually changed, then proves the computed UTC instants did not. On
Windows a bare IANA name is not understood by the C runtime, so each case
carries the POSIX equivalent that the CRT does accept.
"""

from __future__ import annotations

import ast
import json
import os
import subprocess
import sys
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest

from app.clock import (
    NaiveDatetimeError,
    active_window,
    market_instant,
    now_utc,
    overnight_window,
    session_window,
    to_ist,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
TRADE_DATE = date(2026, 12, 4)

EXPECTED = {
    "pre_open": "2026-12-04T03:15:00+00:00",
    "report": "2026-12-04T03:30:00+00:00",
    "open": "2026-12-04T03:45:00+00:00",
    "last_entry": "2026-12-04T08:45:00+00:00",
    "square_off": "2026-12-04T09:42:00+00:00",
    "close": "2026-12-04T10:00:00+00:00",
}

# (IANA name, POSIX TZ string the Windows CRT understands, expected offset seconds)
ZONES = [
    ("Asia/Hong_Kong", "HKT-8", 8 * 3600),
    ("America/New_York", "EST5EDT", -5 * 3600),
    ("UTC", "UTC0", 0),
    ("Asia/Kolkata", "IST-5:30", 5 * 3600 + 1800),
    ("Pacific/Kiritimati", "XXX-14", 14 * 3600),
]

CHILD = """
import json
from datetime import date, datetime
from app.clock import market_instant

trade_date = date(2026, 12, 4)
result = {key: market_instant(trade_date, key).isoformat()
          for key in ("pre_open", "report", "open", "last_entry", "square_off", "close")}
result["local_offset_s"] = datetime.now().astimezone().utcoffset().total_seconds()
print(json.dumps(result))
"""


def test_instants_are_the_expected_utc_values() -> None:
    for key, expected in EXPECTED.items():
        assert market_instant(TRADE_DATE, key).isoformat() == expected, key


def test_session_window_spans_open_to_close() -> None:
    opens_at, closes_at = session_window(TRADE_DATE)
    assert opens_at.isoformat() == EXPECTED["open"]
    assert closes_at.isoformat() == EXPECTED["close"]
    assert opens_at < closes_at


def test_pre_open_and_report_time_resolve_to_utc() -> None:
    """The supervisor starts at pre_open; the report fires at report_time."""
    assert market_instant(TRADE_DATE, "pre_open").isoformat() == "2026-12-04T03:15:00+00:00"
    assert market_instant(TRADE_DATE, "report").isoformat() == "2026-12-04T03:30:00+00:00"


def test_active_window_starts_before_the_open() -> None:
    opens_at, closes_at = active_window(TRADE_DATE)
    assert opens_at.isoformat() == "2026-12-04T03:15:00+00:00"
    assert opens_at < market_instant(TRADE_DATE, "open") < closes_at


def test_overnight_window_runs_from_previous_close_to_report_time() -> None:
    starts, ends = overnight_window(TRADE_DATE)
    assert starts.isoformat() == "2026-12-03T10:00:00+00:00"
    assert ends.isoformat() == "2026-12-04T03:30:00+00:00"
    assert ends - starts == timedelta(hours=17, minutes=30)


@pytest.mark.parametrize("zone,posix,offset_s", ZONES, ids=[z[0] for z in ZONES])
def test_utc_results_do_not_move_with_the_process_timezone(
    zone: str, posix: str, offset_s: int
) -> None:
    env = dict(os.environ)
    env["TZ"] = posix if sys.platform == "win32" else zone

    completed = subprocess.run(
        [sys.executable, "-c", CHILD],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    )
    result = json.loads(completed.stdout)

    # The environment really did change the process zone...
    assert result.pop("local_offset_s") == offset_s, f"{zone} did not take effect"
    # ...and the market instants did not move.
    assert result == EXPECTED, zone


def test_naive_datetime_is_rejected() -> None:
    with pytest.raises(TypeError):
        to_ist(datetime(2026, 12, 4, 9, 15))


def test_naive_datetime_error_is_a_type_error() -> None:
    assert issubclass(NaiveDatetimeError, TypeError)


def test_aware_datetime_is_accepted() -> None:
    assert to_ist(datetime(2026, 12, 4, 3, 45, tzinfo=UTC)).hour == 9


def test_now_utc_is_aware_and_utc() -> None:
    moment = now_utc()
    assert moment.tzinfo is not None
    assert moment.utcoffset().total_seconds() == 0


def test_unknown_market_key_is_rejected() -> None:
    with pytest.raises(ValueError, match="unknown market key"):
        market_instant(TRADE_DATE, "lunch")  # type: ignore[arg-type]


# --- the guard -------------------------------------------------------------

DATETIME_ATTRS = {"now", "today", "utcnow"}


def _is_datetime_ref(node: ast.expr) -> bool:
    if isinstance(node, ast.Name):
        return node.id == "datetime"
    if isinstance(node, ast.Attribute):
        return node.attr == "datetime"
    return False


def find_naive_time_calls(source: str, filename: str = "<string>") -> list[str]:
    """Return one message per local-time read found in `source`."""
    problems: list[str] = []
    for node in ast.walk(ast.parse(source, filename=filename)):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if isinstance(func, ast.Attribute) and _is_datetime_ref(func.value):
            if func.attr in {"today", "utcnow"}:
                problems.append(f"{filename}:{node.lineno}: datetime.{func.attr}() is naive")
            elif func.attr == "now":
                tz_kw = next((kw.value for kw in node.keywords if kw.arg == "tz"), None)
                tz_is_none = isinstance(tz_kw, ast.Constant) and tz_kw.value is None
                if not node.args and (tz_kw is None or tz_is_none):
                    problems.append(f"{filename}:{node.lineno}: datetime.now() without tz")
        if isinstance(func, ast.Attribute) and func.attr == "localtime":
            problems.append(f"{filename}:{node.lineno}: localtime reads the machine zone")
        if isinstance(func, ast.Name) and func.id == "localtime":
            problems.append(f"{filename}:{node.lineno}: localtime reads the machine zone")
    return problems


def test_no_module_reads_local_time() -> None:
    offenders: list[str] = []
    for directory in ("src", "scripts"):
        for path in sorted((REPO_ROOT / directory).rglob("*.py")):
            offenders.extend(
                find_naive_time_calls(path.read_text(encoding="utf-8"), str(path.relative_to(REPO_ROOT)))
            )
    assert offenders == [], "local time read outside clock.py:\n" + "\n".join(offenders)


def test_guard_catches_a_deliberate_violation(tmp_path: Path) -> None:
    bad = tmp_path / "bad.py"
    bad.write_text("from datetime import datetime\nstamp = datetime.now()\n", encoding="utf-8")
    problems = find_naive_time_calls(bad.read_text(encoding="utf-8"), str(bad))
    assert len(problems) == 1
    assert "without tz" in problems[0]


def test_guard_accepts_an_explicit_timezone() -> None:
    good = "from datetime import datetime, timezone\nstamp = datetime.now(timezone.utc)\n"
    assert find_naive_time_calls(good) == []


def test_guard_catches_localtime() -> None:
    assert find_naive_time_calls("import time\ntime.localtime()\n")
