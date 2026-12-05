"""Mock-only tests for the labelled Stage 8 holdout runner wrapper."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("run_stage8_holdout", ROOT / "scripts/run_stage8_holdout.py")
assert SPEC is not None and SPEC.loader is not None
run_stage8_holdout = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = run_stage8_holdout
SPEC.loader.exec_module(run_stage8_holdout)


def test_build_run_root_copies_holdout_sources_to_runner_paths(tmp_path: Path) -> None:
    root = tmp_path / "project"
    (root / "scripts").mkdir(parents=True)
    (root / "src" / "app").mkdir(parents=True)
    (root / "config").mkdir()
    (root / "data" / "backtest").mkdir(parents=True)
    (root / "data" / "bhavcopy").mkdir(parents=True)
    (root / "scripts" / "backtest_runner.py").write_text("print('runner')\n", encoding="utf-8")
    (root / "src" / "app" / "__init__.py").write_text("", encoding="utf-8")
    price = root / "data" / "backtest" / "lseg_index_prices_holdout.csv"
    bhavcopy = root / "data" / "bhavcopy" / "manifest_holdout.csv"
    db = root / "sentiment.db"
    validation = root / "validation.json"
    price.write_text("date,ric,close\n", encoding="utf-8")
    bhavcopy.write_text("source_date\n", encoding="utf-8")
    db.write_bytes(b"db")
    validation.write_text("{}\n", encoding="utf-8")
    destination = root / "data" / "stage8_holdout" / "runner_root_test"

    run_stage8_holdout.build_run_root(root, destination, db, validation, price, bhavcopy)

    assert (destination / "data" / "backtest" / "lseg_index_prices.csv").read_text(encoding="utf-8") == (
        "date,ric,close\n"
    )
    assert (destination / "data" / "bhavcopy" / "manifest.csv").read_text(encoding="utf-8") == (
        "source_date\n"
    )
    assert (destination / "data" / "db" / "sentiment.db").read_bytes() == b"db"
    assert (destination / "reports" / "data_validation_stage1.json").exists()


def test_old_report_ids_are_all_guarded() -> None:
    assert len(run_stage8_holdout.OLD_REPORT_IDS) == 3
    assert "57388a269cae9ded16be51564b823685b0f2167e946a6cab03d1b84884562bfc" in (
        run_stage8_holdout.OLD_REPORT_IDS
    )
