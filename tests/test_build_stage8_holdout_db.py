"""Mock-only tests for the pre-registered Stage 8 holdout builder."""

from __future__ import annotations

import csv
import importlib.util
import sys
from datetime import date
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]


def _load(name: str, relative: str) -> Any:
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


build_stage8_holdout_db = _load(
    "build_stage8_holdout_db", "scripts/build_stage8_holdout_db.py"
)


def test_resolve_path_makes_relative_job_paths_project_relative() -> None:
    assert build_stage8_holdout_db._resolve_path("data/stage8_holdout/sentiment.db") == (
        ROOT / "data/stage8_holdout/sentiment.db"
    )
    absolute = ROOT / "reports/absolute.json"
    assert build_stage8_holdout_db._resolve_path(absolute) == absolute


def test_evidence_key_is_stable() -> None:
    assert build_stage8_holdout_db._evidence_key("2024-09-02", "123") == "2024-09-02|123"


def test_session_days_require_d_and_d1_inputs(tmp_path: Path) -> None:
    prices = tmp_path / "prices.csv"
    with prices.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["date", "ric", "close"])
        writer.writeheader()
        for day in ("2024-09-01", "2024-09-02", "2024-09-03"):
            for ric in (".NSEI", ".NSEBANK", ".NIFTYFIN"):
                writer.writerow({"date": day, "ric": ric, "close": "100.0"})
    manifest = tmp_path / "manifest.csv"
    with manifest.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["source_date"])
        writer.writeheader()
        for day in ("2024-09-02", "2024-09-03"):
            writer.writerow({"source_date": day})

    days = build_stage8_holdout_db._session_days(prices, manifest)

    assert days == [date(2024, 9, 1), date(2024, 9, 2)]


def test_builder_does_not_open_a_session() -> None:
    source = (ROOT / "scripts/build_stage8_holdout_db.py").read_text(encoding="utf-8")
    assert "open_session" not in source
    assert "get_historical_price_summaries" not in source
    assert "Definition(" not in source
