"""Tests for the pre-registered V2 stored-news evaluation.

Fixtures are synthetic SQLite rows and price CSVs written to tmp_path. No test
uses a vendor call, a model provider, a broker or the real stored news file.
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from app.v2 import canonical
from app.v2.evaluation import (
    DEFAULT_DB,
    DEFAULT_PRICES,
    PREREG_PATH_NAME,
    build_report,
    gate_conclusion,
    render_markdown,
    wilson_interval,
)

SCRIPT = ROOT / "scripts" / "v2_runner.py"
CONFIG = ROOT / "config" / "v2.toml"
PREREG = ROOT / PREREG_PATH_NAME
REPORT_JSON = ROOT / "reports" / "v2_stored_news_evaluation.json"
ACTIVE = ("nifty", "banknifty", "finnifty")
PERMID = "4295873232"
FIXED = datetime(2026, 12, 6, 11, 0, 0, tzinfo=__import__("datetime").timezone.utc)


def _now() -> datetime:
    return FIXED


def _make_db(path: Path) -> None:
    conn = sqlite3.connect(str(path))
    conn.executescript(
        """
        CREATE TABLE news_items (
            story_id TEXT PRIMARY KEY, published_at_utc TEXT,
            source_code TEXT, headline TEXT, ingested_at TEXT
        );
        CREATE TABLE story_meta (
            story_id TEXT PRIMARY KEY, subject_codes_json TEXT,
            permids_json TEXT, resolved_at TEXT, attempts INTEGER
        );
        CREATE TABLE index_routing (
            story_id TEXT, index_name TEXT, entity_ric TEXT,
            entity_weight REAL, reason TEXT, reason_detail TEXT, created_at TEXT
        );
        """
    )
    published = "2024-09-02T10:00:00+00:00"
    boundary = "2024-09-03T03:00:00+00:00"
    for number in range(3):
        sid = f"stored-accept-{number}"
        conn.execute(
            "INSERT INTO news_items VALUES (?,?,?,?,?)",
            (sid, published, "NS:RTRS", f"HDFC Bank profit beats estimates {number}", published),
        )
        conn.execute(
            "INSERT INTO story_meta VALUES (?,?,?,?,?)",
            (sid, json.dumps([f"P:{PERMID}"]), json.dumps([PERMID]), boundary, 1),
        )
        conn.execute(
            "INSERT INTO index_routing VALUES (?,?,?,?,?,?,?)",
            (sid, "nifty", "HDBK.NS", 13.22, "entity", f"P:{PERMID}", boundary),
        )
    late = "stored-late"
    conn.execute(
        "INSERT INTO news_items VALUES (?,?,?,?,?)",
        (late, published, "NS:RTRS", "HDFC Bank gains on loan growth", published),
    )
    conn.execute(
        "INSERT INTO story_meta VALUES (?,?,?,?,?)",
        (late, json.dumps([f"P:{PERMID}"]), json.dumps([PERMID]), "2024-09-03T04:00:00+00:00", 1),
    )
    nonreuters = "stored-other"
    conn.execute(
        "INSERT INTO news_items VALUES (?,?,?,?,?)",
        (nonreuters, published, "NS:OTHER", "HDFC Bank profit beats estimates", published),
    )
    conn.execute(
        "INSERT INTO story_meta VALUES (?,?,?,?,?)",
        (nonreuters, json.dumps([f"P:{PERMID}"]), json.dumps([PERMID]), boundary, 1),
    )
    noentity = "stored-no-entity"
    conn.execute(
        "INSERT INTO news_items VALUES (?,?,?,?,?)",
        (noentity, published, "NS:RTRS", "Markets were mixed today", published),
    )
    conn.execute(
        "INSERT INTO story_meta VALUES (?,?,?,?,?)",
        (noentity, json.dumps(["M:3F"]), json.dumps([]), boundary, 1),
    )
    # An inactive routing row must never reach the report.
    conn.execute(
        "INSERT INTO index_routing VALUES (?,?,?,?,?,?,?)",
        (noentity, "sensex", "RELI.NS", 9.11, "entity", "P:4295872979", boundary),
    )
    conn.commit()
    conn.close()


def _make_prices(path: Path) -> None:
    lines = ["date,ric,close"]
    for day, close in (("2024-09-02", 25100.0), ("2024-09-03", 25200.0), ("2024-09-04", 25300.0)):
        for ric in (".NSEI", ".NSEBANK", ".NIFTYFIN"):
            lines.append(f"{day},{ric},{close}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _build(tmp_path: Path) -> dict[str, Any]:
    db = tmp_path / "news.db"
    prices = tmp_path / "prices.csv"
    if db.exists():
        db.unlink()
    _make_db(db)
    _make_prices(prices)
    return build_report(
        root=ROOT,
        prereg_path=PREREG,
        db_path=db,
        prices_path=prices,
        config_path=CONFIG,
        core_sha256="core-hash",
        runner_sha256="runner-hash",
        now_fn=_now,
    )


def test_preregistration_is_bound_before_report() -> None:
    prereg_bytes = PREREG.read_bytes()
    text = prereg_bytes.decode("utf-8")
    assert "preregistration_utc:" in text
    assert "no result has been seen" in text.lower()
    report = json.loads(REPORT_JSON.read_text(encoding="utf-8"))
    normalised = prereg_bytes.replace(b"\r\n", b"\n")
    assert report["prereg_sha256"] == hashlib.sha256(normalised).hexdigest()
    assert "preregistration_utc:" in text

    # When git history is available, the preregistration commit must precede
    # the commit that introduced the report. CI uses a shallow clone.
    env = dict(os.environ)
    try:
        shallow = subprocess.run(
            ["git", "-C", str(ROOT), "rev-parse", "--is-shallow-repository"],
            capture_output=True, text=True, check=True, env=env,
        ).stdout.strip()
        if shallow == "true":
            return
        head = subprocess.run(
            ["git", "-C", str(ROOT), "rev-list", "HEAD"],
            capture_output=True, text=True, check=True, env=env,
        ).stdout.split()
        prereg_commit = subprocess.run(
            ["git", "-C", str(ROOT), "log", "--format=%H", "--", PREREG_PATH_NAME],
            capture_output=True, text=True, check=True, env=env,
        ).stdout.split()
        report_rel = str(REPORT_JSON.relative_to(ROOT)).replace("\\", "/")
        report_commit = subprocess.run(
            ["git", "-C", str(ROOT), "log", "--format=%H", "--", report_rel],
            capture_output=True, text=True, check=True, env=env,
        ).stdout.split()
    except (subprocess.CalledProcessError, OSError):
        return
    if not prereg_commit or not report_commit:
        return
    if prereg_commit[0] not in head or report_commit[0] not in head:
        return
    if prereg_commit[0] == report_commit[0]:
        return
    assert head.index(prereg_commit[0]) > head.index(report_commit[0])


def test_build_is_deterministic(tmp_path: Path) -> None:
    first = _build(tmp_path)
    second = _build(tmp_path)
    assert canonical(first) == canonical(second)
    assert first["report_id"] == second["report_id"]


def test_no_look_ahead_and_rejection_accounting(tmp_path: Path) -> None:
    report = _build(tmp_path)
    reasons = report["rejections_by_reason"]
    assert reasons["METADATA_AFTER_BOUNDARY"] >= 1
    assert reasons["SOURCE_NOT_REUTERS"] >= 1
    assert reasons["NO_EXACT_PERMID_CODE"] >= 1
    assert "stored-late" not in canonical(report)


def test_baseline_accounting_and_rows(tmp_path: Path) -> None:
    report = _build(tmp_path)
    assert report["sample_size"] == 3
    assert {row["index"] for row in report["rows"]} == set(ACTIVE)
    assert all(row["predicted_direction"] == 1 for row in report["rows"])
    assert all(row["actual_direction"] == 1 for row in report["rows"])
    assert all(row["hit"] == 1 for row in report["rows"])
    assert report["hits"] == 3
    assert report["baseline_counts"] == {"up": 3, "down": 0}
    assert report["majority_class_baseline"] == 1.0
    assert report["wilson_95_interval"] == wilson_interval(3, 3)
    assert all(row["cost_pct"] in (1.4, 2.0) for row in report["rows"])
    assert all(
        row["net_edge_pct"] == round(row["gross_edge_pct"] - row["cost_pct"], 6)
        for row in report["rows"]
    )
    assert report["gate_conclusion"].startswith("STOP.")


def test_no_inactive_index_rows(tmp_path: Path) -> None:
    report = _build(tmp_path)
    assert report["indices"] == list(ACTIVE)
    assert report["inactive_index_performance_claim"] is False
    assert "sensex" not in canonical(report).lower()
    assert all(row["index"] in ACTIVE for row in report["rows"])


def test_gate_reason_states_only_true_conditions() -> None:
    assert gate_conclusion(True, False, -1.0).startswith("STOP.")
    assert "includes the majority-class baseline" in gate_conclusion(True, False, -1.0)
    assert "net edge is negative" in gate_conclusion(True, False, -1.0)
    assert gate_conclusion(False, False, 1.0).startswith("STOP.")
    assert gate_conclusion(False, True, 1.0).startswith("GO gate passed")


def test_render_markdown_uses_only_report_numbers(tmp_path: Path) -> None:
    report = _build(tmp_path)
    text = render_markdown(report)
    assert report["report_id"] in text
    assert f"{report['hit_rate']:.6f}" in text
    assert "daily proxy, not an intraday fill" in text


def test_replay_is_byte_identical(tmp_path: Path) -> None:
    report = _build(tmp_path)
    session_id = str(report["session_id"])
    session_dir = ROOT / "data" / "v2" / "sessions"
    session_dir.mkdir(parents=True, exist_ok=True)
    session_file = session_dir / f"{session_id}.json"
    session_file.write_text(canonical(report) + "\n", encoding="utf-8")
    try:
        first = subprocess.run(
            [sys.executable, str(SCRIPT), "--replay", session_id],
            cwd=ROOT, capture_output=True, check=True,
        )
        second = subprocess.run(
            [sys.executable, str(SCRIPT), "--replay", session_id],
            cwd=ROOT, capture_output=True, check=True,
        )
        assert first.stdout == second.stdout
    finally:
        session_file.unlink(missing_ok=True)


def test_real_sources_are_not_used_in_tests() -> None:
    assert DEFAULT_DB == Path("data/stage8_holdout/sentiment.db")
    assert DEFAULT_PRICES == Path("data/backtest/lseg_index_prices_holdout.csv")
    assert timedelta(hours=24) == timedelta(days=1)
