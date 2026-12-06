"""Stage 8 stage-one tests.

Everything here is offline. LSEG closes are read from the cached history file
and NSE evidence comes from the audited manifest and local bhavcopy files. No
test calls a broker, an LLM provider or a live vendor.
"""

from __future__ import annotations

import json
import sqlite3
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import pytest

from app.backtest import (
    ACTIVE_INDICES,
    DAILY_COST_PROXY,
    INDEX_RICS,
    build_report,
    canonical,
    gate_conclusion,
    load_manifest,
    load_prices,
    localise_utc,
    wilson_interval,
)
from app.config import load_config
from app.intraday import build_registry
from app.store import Database

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "data" / "db" / "sentiment.db"
VALIDATION_PATH = ROOT / "reports" / "data_validation_stage1.json"
REPORT_JSON = ROOT / "reports" / "backtest_stage1.json"
REPORT_MD = ROOT / "reports" / "backtest_stage1.md"
SEED_SQL = ROOT / "tests" / "fixtures" / "stage8_seed.sql"


@pytest.fixture
def stage8_db(tmp_path: Path) -> Path:
    """Build a tracked-fixture database so CI does not need the gitignored DB."""
    path = tmp_path / "stage8.db"
    Database(path).connect().close()
    connection = sqlite3.connect(path)
    connection.executescript(SEED_SQL.read_text(encoding="utf-8"))
    connection.commit()
    connection.close()
    return path


def _report() -> dict:
    return json.loads(REPORT_JSON.read_text(encoding="utf-8"))


def test_data_validation_report_gate_passed() -> None:
    validation = json.loads(VALIDATION_PATH.read_text(encoding="utf-8"))
    assert validation["status"] == "passed"
    assert validation["gate"]["lseg"] == "pass"
    assert validation["gate"]["nse_bhavcopy"] == "pass"
    nse = validation["sources"]["nse_bhavcopy"]
    assert nse["files_validated"] == 311
    assert nse["validation_errors"] == 0
    assert nse["required_columns_present"] is True
    assert nse["trad_dt_matches_source_date"] is True
    lseg = validation["sources"]["lseg_daily_prices"]
    assert lseg["open_session_state"] == "OpenState.Opened"
    assert "ld.get_history" in lseg["working_call"]


def test_lseg_history_cache_coverage() -> None:
    prices = load_prices(ROOT / "data" / "backtest" / "lseg_index_prices.csv")
    assert len(prices) == 938
    assert len({ric for _, ric in prices}) == 3
    assert len({day for day, _ in prices}) == 313
    for ric in INDEX_RICS.values():
        dates = sorted(day for day, item_ric in prices if item_ric == ric)
        assert dates
        assert len(dates) == len(set(dates))
    assert ("2025-09-01", ".NSEI") not in prices
    assert ("2025-09-01", ".NSEBANK") in prices
    assert ("2025-09-01", ".NIFTYFIN") in prices


def test_no_lookahead_and_full_traceability() -> None:
    report = _report()
    assert report["rows"]
    for row in report["rows"]:
        boundary = localise_utc(datetime.fromisoformat(row["news_window_utc"][1]))
        signals = row["prediction"]["signal_inputs"]
        story_ids = [str(item["story_id"]) for item in signals]
        assert sorted(story_ids) == row["prediction"]["story_ids"]
        for item in signals:
            published = localise_utc(datetime.fromisoformat(item["published_at"]))
            assert published <= boundary
            assert item["classifier_version"] == "lexicon-1"
            assert item["permids"]
            assert item["matched_constituents"]
        for item in row["look_ahead"]["stories"]:
            assert item["metadata_added_after_boundary"] is True
            assert item["routing_added_after_boundary"] is True
            assert item["metadata_lag_s"] is not None
            assert item["routing_lag_s"] is not None
        assert row["price_source"]["path"] == "data/backtest/lseg_index_prices.csv"
        assert row["price_source"]["sha256"]
        assert row["bhavcopy_source"]["d1_manifest"]["sha256"]
        assert row["bhavcopy_source"]["d1_manifest"]["observed_lots"]
        assert row["bhavcopy_source"]["d1_manifest"]["option_rows"] > 0


def test_result_baseline_and_costs() -> None:
    report = _report()
    assert report["sample_size"] == 2
    assert report["hits"] == 1
    assert report["hit_rate"] == 0.5
    assert report["wilson_95_interval"] == [0.094531, 0.905469]
    assert report["majority_class_baseline"] == 0.5
    assert report["gross_edge_pct"] == 0.056374
    assert report["cost_pct"] == 1.4
    assert report["net_edge_pct"] == -1.343626
    assert report["cost_share_of_gross_edge"] == 24.834143
    assert "STOP" in report["gate_conclusion"]
    assert DAILY_COST_PROXY["label"] == "daily proxy, not an intraday fill"
    assert DAILY_COST_PROXY["slippage_per_side_pct"]["nifty"] == 0.3
    assert wilson_interval(1, 2) == [0.094531, 0.905469]


def test_gate_conclusion_states_only_true_reasons() -> None:
    both = gate_conclusion(True, -1.0)
    assert "Wilson interval includes the majority-class baseline" in both
    assert "net edge is negative" in both

    net_only = gate_conclusion(False, -1.0)
    assert "net edge is negative" in net_only
    assert "Wilson interval" not in net_only

    baseline_only = gate_conclusion(True, 0.5)
    assert "Wilson interval includes the majority-class baseline" in baseline_only
    assert "net edge" not in baseline_only

    assert gate_conclusion(False, 0.5) == "Result survives the stated gate."


def test_deterministic_build_and_replay(stage8_db: Path) -> None:
    first = build_report(root=ROOT, db_path=stage8_db, validation_path=VALIDATION_PATH)
    second = build_report(root=ROOT, db_path=stage8_db, validation_path=VALIDATION_PATH)
    assert canonical(first) == canonical(second)
    assert first["report_id"] == _report()["report_id"]

    outputs = []
    for _ in range(2):
        result = subprocess.run(
            [
                sys.executable,
                str(ROOT / "scripts" / "backtest_runner.py"),
                "--replay",
                first["report_id"],
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        assert result.returncode == 0
        outputs.append(result.stdout)
    assert outputs[0] == outputs[1]
    assert json.loads(outputs[0])["report_id"] == first["report_id"]


def test_stage4_to7_regression_safety(stage8_db: Path) -> None:
    config = load_config("paper")
    db = Database(stage8_db).connect()
    try:
        assert len(build_registry(config)) == 17
    finally:
        db.close()
    assert ACTIVE_INDICES == ("nifty", "banknifty", "finnifty")
    assert (ROOT / "scripts" / "index_runner.py").is_file()
    assert (ROOT / "scripts" / "intraday_runner.py").is_file()
    report = _report()
    assert all(row["index"] in ACTIVE_INDICES for row in report["rows"])
    assert report["sensex_performance_claim"] is False
    assert REPORT_MD.is_file()
    manifest = load_manifest(ROOT / "data" / "bhavcopy" / "manifest.csv")
    assert len(manifest) == 311
