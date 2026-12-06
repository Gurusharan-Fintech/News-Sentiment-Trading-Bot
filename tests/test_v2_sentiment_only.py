"""Tests for the V2 sentiment-only active path."""

from __future__ import annotations

import json
import re
import subprocess
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
SCRIPT = ROOT / "scripts" / "v2_runner.py"
CONFIG = ROOT / "config" / "v2.toml"

from app.clock import now_utc
from app.v2 import core


def _boundary() -> datetime:
    from app.clock import market_instant
    from app.config import load_config

    return market_instant(date(2026, 12, 3), "report", load_config("paper").market)


def _story(
    story_id: str,
    *,
    source: str = "NS:RTRS",
    permid: str = "4295873232",
    direction_word: str = "profit beats estimates and margins expand",
    published: datetime | None = None,
    resolved: datetime | None = None,
) -> core.RoutedStoryInput:
    boundary = _boundary()
    published = published or boundary - timedelta(hours=2)
    resolved = resolved or boundary - timedelta(minutes=30)
    return core.RoutedStoryInput(
        story_id=story_id,
        published_at_utc=published.isoformat(),
        resolved_at_utc=resolved.isoformat(),
        source_code=source,
        headline=f"HDFC Bank {direction_word}",
        subject_codes=(f"P:{permid}", "M:3F"),
        permids=(permid,),
    )


def _config() -> core.V2Config:
    return core.load_v2_config(CONFIG)


def test_registry_has_exactly_four_active_agents() -> None:
    registry = core.build_registry(_config())
    assert tuple(registry) == core.ACTIVE_AGENTS
    assert len(registry) == 4


def test_no_active_sensex_in_config_runtime_or_script() -> None:
    paths = [CONFIG, ROOT / "scripts" / "v2_runner.py", ROOT / "config" / "indices.toml"]
    paths.extend((ROOT / "src" / "app" / "v2").glob("*.py"))
    for path in paths:
        text = path.read_text(encoding="utf-8").lower()
        assert "sensex" not in text, path


def test_no_forbidden_imports_in_active_v2_path() -> None:
    forbidden = ("fundamental", "risk", "llm", "broker", "dhan", "rsi", "option_chain")
    pattern = re.compile(
        r"^(?:\s*from\s+[^\n]*(?:" + "|".join(forbidden) + r")[^\n]*"
        r"|\s*import\s+[^\n]*(?:" + "|".join(forbidden) + r")[^\n]*)",
        re.IGNORECASE | re.MULTILINE,
    )
    paths = [ROOT / "scripts" / "v2_runner.py"]
    paths.extend((ROOT / "src" / "app" / "v2").glob("*.py"))
    for path in paths:
        match = pattern.search(path.read_text(encoding="utf-8"))
        assert match is None, (path, match.group(0) if match else "")


def test_local_scoring_is_deterministic() -> None:
    analyzer = core.LocalSentimentAnalyzer()
    first = analyzer.score("HDFC Bank profit beats estimates and margins expand")
    second = analyzer.score("HDFC Bank profit beats estimates and margins expand")
    assert first == second == (1, 1.0)


def test_main_verification_records_failures() -> None:
    config = _config()
    main = core.MainAgent(config)
    boundary = _boundary()
    seen: set[str] = set()

    bad_source = main.verify_story(_story("bad-source", source="NS:OTHER"), boundary, seen)
    assert not bad_source.accepted
    assert "SOURCE_NOT_REUTERS" in bad_source.reason_codes

    good = _story("good")
    assert main.verify_story(good, boundary, seen).accepted
    duplicate = main.verify_story(good, boundary, seen)
    assert not duplicate.accepted
    assert "DUPLICATE_STORY_ID" in duplicate.reason_codes

    late = _story("late", resolved=boundary + timedelta(minutes=1))
    assert "METADATA_AFTER_BOUNDARY" in main.verify_story(late, boundary, set()).reason_codes

    naive = core.RoutedStoryInput(
        story_id="naive",
        published_at_utc="2026-12-03T01:00:00",
        resolved_at_utc="2026-12-03T03:00:00",
        source_code="NS:RTRS",
        headline="HDFC Bank profit beats estimates",
        subject_codes=("P:4295873232",),
        permids=("4295873232",),
    )
    assert "NAIVE_UTC" in main.verify_story(naive, boundary, set()).reason_codes


def test_three_story_threshold_and_dry_run_execution() -> None:
    config = _config()
    boundary = _boundary()
    stories = [
        _story("three-1"),
        _story("three-2", direction_word="loan growth climbs and upgrade follows"),
        _story("three-3", direction_word="gains share as asset quality improves"),
    ]
    session = core.run_session(stories, config, boundary, now_fn=now_utc)
    accepted_summaries = [
        row["summary"] for row in session["index_summaries"] if row["result"]["accepted"]
    ]
    assert len(accepted_summaries) >= 1
    assert accepted_summaries[0]["story_count"] >= 3
    assert abs(accepted_summaries[0]["score"]) >= config.min_abs_score
    assert len(session["dry_run_executions"]) == 3
    assert all(row["state"] == "dry_run" for row in session["dry_run_executions"])
    assert session["dry_run_executions"][0]["capital_inr"] == 30000.0


def test_two_stories_do_not_produce_execution() -> None:
    config = _config()
    boundary = _boundary()
    stories = [_story("two-1"), _story("two-2", direction_word="loan growth climbs")]
    session = core.run_session(stories, config, boundary, now_fn=now_utc)
    assert session["dry_run_executions"] == []
    reasons = [
        code
        for row in session["index_summaries"]
        for code in row["result"]["reason_codes"]
    ]
    assert "BELOW_MIN_STORIES" in reasons


def test_hard_stop_and_loss_stop_block_execution() -> None:
    config = _config()
    boundary = _boundary()
    stories = [
        _story("stop-1"),
        _story("stop-2", direction_word="loan growth climbs"),
        _story("stop-3", direction_word="gains share as asset quality improves"),
    ]
    stopped = core.run_session(
        stories, config, boundary, hard_stop=True, now_fn=now_utc
    )
    assert stopped["dry_run_executions"]
    assert all("HARD_STOP" in row["reason_codes"] for row in stopped["dry_run_executions"])
    assert all(row["state"] == "blocked" for row in stopped["dry_run_executions"])

    loss = core.run_session(
        stories, config, boundary, daily_loss_pct=1.5, now_fn=now_utc
    )
    assert all("DAILY_LOSS_STOP" in row["reason_codes"] for row in loss["dry_run_executions"])


def test_utc_boundary_and_latency_records() -> None:
    config = _config()
    boundary = _boundary()
    session = core.run_session([_story("utc-1")], config, boundary, now_fn=now_utc)
    assert session["boundary_utc"].endswith("+00:00")
    stages = [row["stage"] for row in session["latency_records"]]
    assert stages == ["receipt", "scoring", "verification", "dry_run_execution"]
    assert session["latency_p50_ms"] >= 0
    assert session["latency_p95_ms"] >= session["latency_p50_ms"]


def test_replay_is_byte_identical() -> None:
    self_test = subprocess.run(
        [sys.executable, str(SCRIPT), "--self-test"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    session_id = next(
        line.split(" ", 1)[1] for line in self_test.stdout.splitlines() if line.startswith("session ")
    )
    first = subprocess.run(
        [sys.executable, str(SCRIPT), "--replay", session_id],
        cwd=ROOT,
        capture_output=True,
        check=True,
    )
    second = subprocess.run(
        [sys.executable, str(SCRIPT), "--replay", session_id],
        cwd=ROOT,
        capture_output=True,
        check=True,
    )
    assert first.stdout == second.stdout


def test_explain_covers_accepted_and_rejected_inputs() -> None:
    self_test = subprocess.run(
        [sys.executable, str(SCRIPT), "--self-test"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    session_id = next(
        line.split(" ", 1)[1] for line in self_test.stdout.splitlines() if line.startswith("session ")
    )
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--explain", session_id],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    assert "accept" in result.stdout
    assert "reject" in result.stdout


def test_stage3_to_stage8_report_evidence_is_unchanged() -> None:
    expected = {
        "backtest_stage1.json": "57388a269cae9ded16be51564b823685b0f2167e946a6cab03d1b84884562bfc",
        "backtest_stage1_extension.json": "78989b3aa5ea179a08280d40090cf53df1d28cbe2ae250eb173f88008f864bc3",
        "backtest_stage1_earlier.json": "7ff6ccf73e19d9198a0adbcc08872b95600184d4c39d3a59b138a779567c99cf",
        "backtest_stage1_holdout.json": "88c0b112527605d8872141ba2cc77a0b32b62944b9fb5bdcd15a97d7494ca92a",
    }
    for name, report_id in expected.items():
        payload = json.loads((ROOT / "reports" / name).read_text(encoding="utf-8"))
        assert payload["report_id"] == report_id
