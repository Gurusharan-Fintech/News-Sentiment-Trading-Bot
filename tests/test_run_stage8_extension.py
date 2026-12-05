"""Tests for the isolated Stage 8 extension runner root."""

from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "run_stage8_extension", ROOT / "scripts" / "run_stage8_extension.py"
)
assert SPEC is not None and SPEC.loader is not None
run_stage8_extension = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(run_stage8_extension)


def test_resolve_path_makes_relative_job_paths_project_relative() -> None:
    assert run_stage8_extension._resolve_path("reports/backtest_stage1_earlier.json") == (
        ROOT / "reports/backtest_stage1_earlier.json"
    )
    absolute = ROOT / "reports/absolute.json"
    assert run_stage8_extension._resolve_path(absolute) == absolute


def test_build_run_root_copies_unchanged_runner_and_inputs(tmp_path: Path) -> None:
    source = tmp_path / "source"
    (source / "scripts").mkdir(parents=True)
    (source / "src" / "app").mkdir(parents=True)
    (source / "config").mkdir()
    (source / "data" / "backtest").mkdir(parents=True)
    (source / "data" / "bhavcopy").mkdir(parents=True)

    runner = source / "scripts" / "backtest_runner.py"
    runner.write_text("print('runner')\n", encoding="utf-8")
    (source / "src" / "app" / "backtest.py").write_text("STUB = 1\n", encoding="utf-8")
    (source / "config" / "indices.toml").write_text("[indices]\n", encoding="utf-8")
    prices = source / "data" / "backtest" / "lseg_index_prices.csv"
    prices.write_text("date,ric,close\n", encoding="utf-8")
    manifest = source / "data" / "bhavcopy" / "manifest.csv"
    manifest.write_text("source_date\n", encoding="utf-8")
    db = tmp_path / "extension.db"
    db.write_bytes(b"database")
    validation = tmp_path / "validation.json"
    validation.write_text("{}\n", encoding="utf-8")

    destination = tmp_path / "runner_root"
    result = run_stage8_extension.build_run_root(source, destination, db, validation)

    assert result == destination
    assert (destination / "scripts" / "backtest_runner.py").read_bytes() == runner.read_bytes()
    assert (destination / "src" / "app" / "backtest.py").read_text(encoding="utf-8") == "STUB = 1\n"
    assert (destination / "data" / "db" / "sentiment.db").read_bytes() == b"database"
    assert (destination / "reports" / "data_validation_stage1.json").read_bytes() == validation.read_bytes()
