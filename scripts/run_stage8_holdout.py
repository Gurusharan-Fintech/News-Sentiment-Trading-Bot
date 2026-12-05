"""Run the unchanged Stage 8 runner against the pre-registered holdout inputs.

The runner in ``scripts/backtest_runner.py`` is unchanged. This wrapper creates
an isolated root, copies the supplied holdout price and bhavcopy manifests into
the runner's expected paths, copies the holdout database and validation, runs
the original runner twice, checks replay twice, and writes labelled reports.
No original report or validation file is overwritten.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
OLD_REPORT_IDS = frozenset(
    {
        "57388a269cae9ded16be51564b823685b0f2167e946a6cab03d1b84884562bfc",
        "78989b3aa5ea179a08280d40090cf53df1d28cbe2ae250eb173f88008f864bc3",
        "7ff6ccf73e19d9198a0adbcc08872b95600184d4c39d3a59b138a779567c99cf",
    }
)
HOLDOUT_PRICES = ROOT / "data" / "backtest" / "lseg_index_prices_holdout.csv"
HOLDOUT_BHAVCOPY = ROOT / "data" / "bhavcopy_holdout" / "manifest_holdout.csv"
DATABASE = ROOT / "data" / "stage8_holdout" / "sentiment.db"
VALIDATION = ROOT / "reports" / "data_validation_stage8_holdout.json"
REPORT_JSON = ROOT / "reports" / "backtest_stage1_holdout.json"
REPORT_MD = ROOT / "reports" / "backtest_stage1_holdout.md"
EVIDENCE = ROOT / "data" / "stage8_holdout" / "report_run_evidence.json"


def _resolve_path(value: str | Path) -> Path:
    path = Path(value)
    return path if path.is_absolute() else ROOT / path


def build_run_root(
    root: Path,
    destination: Path,
    db_path: Path,
    validation_path: Path,
    price_path: Path,
    bhavcopy_path: Path,
) -> Path:
    """Copy unchanged code and isolated holdout inputs into a fresh runner root."""
    destination.mkdir(parents=True, exist_ok=False)
    (destination / "scripts").mkdir()
    (destination / "src").mkdir()
    (destination / "config").mkdir()
    (destination / "data" / "backtest").mkdir(parents=True)
    (destination / "data" / "bhavcopy").mkdir(parents=True)
    (destination / "data" / "db").mkdir(parents=True)
    (destination / "reports").mkdir()

    shutil.copy2(root / "scripts" / "backtest_runner.py", destination / "scripts" / "backtest_runner.py")
    shutil.copytree(root / "src", destination / "src", dirs_exist_ok=True)
    shutil.copytree(root / "config", destination / "config", dirs_exist_ok=True)
    shutil.copy2(price_path, destination / "data" / "backtest" / "lseg_index_prices.csv")
    shutil.copy2(bhavcopy_path, destination / "data" / "bhavcopy" / "manifest.csv")
    shutil.copy2(db_path, destination / "data" / "db" / "sentiment.db")
    shutil.copy2(validation_path, destination / "reports" / "data_validation_stage1.json")
    return destination


def _run(destination: Path, *args: str) -> str:
    result = subprocess.run(
        [sys.executable, "scripts/backtest_runner.py", *args],
        cwd=destination,
        capture_output=True,
        text=True,
        check=True,
    )
    return result.stdout


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the Stage 8 holdout report")
    parser.add_argument("--database", default=str(DATABASE))
    parser.add_argument("--validation", default=str(VALIDATION))
    parser.add_argument("--report-json", default=str(REPORT_JSON))
    parser.add_argument("--report-md", default=str(REPORT_MD))
    parser.add_argument("--evidence", default=str(EVIDENCE))
    args = parser.parse_args(argv)

    validation_path = _resolve_path(args.validation)
    db_path = _resolve_path(args.database)
    report_json_path = _resolve_path(args.report_json)
    report_md_path = _resolve_path(args.report_md)
    evidence_path = _resolve_path(args.evidence)
    validation = json.loads(validation_path.read_text(encoding="utf-8"))
    if validation.get("label") != "live_lseg_holdout_2024_09_01_to_2025_09_01":
        raise ValueError("holdout validation label is not the pre-registered label")
    if validation.get("gate", {}).get("lseg") != "pass":
        raise ValueError("holdout validation gate lseg is not pass")
    if validation.get("gate", {}).get("nse_bhavcopy") != "pass":
        raise ValueError("holdout validation gate nse_bhavcopy is not pass")

    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    destination = ROOT / "data" / "stage8_holdout" / f"runner_root_{stamp}"
    build_run_root(ROOT, destination, db_path, validation_path, HOLDOUT_PRICES, HOLDOUT_BHAVCOPY)

    stdout_a = _run(destination, "--report")
    json_a = (destination / "reports" / "backtest_stage1.json").read_bytes()
    md_a = (destination / "reports" / "backtest_stage1.md").read_bytes()
    stdout_b = _run(destination, "--report")
    json_b = (destination / "reports" / "backtest_stage1.json").read_bytes()
    md_b = (destination / "reports" / "backtest_stage1.md").read_bytes()
    if stdout_a != stdout_b or json_a != json_b or md_a != md_b:
        raise RuntimeError("--report was not byte-identical across two runs")

    report = json.loads(json_a.decode("utf-8"))
    report_id = str(report["report_id"])
    if report_id in OLD_REPORT_IDS:
        raise RuntimeError("holdout report id equals an existing report id")

    shutil.copy2(destination / "reports" / "backtest_stage1.json", report_json_path)
    shutil.copy2(destination / "reports" / "backtest_stage1.md", report_md_path)

    replay_a = _run(destination, "--replay", report_id)
    replay_b = _run(destination, "--replay", report_id)
    if replay_a != replay_b:
        raise RuntimeError("--replay was not byte-identical across two runs")

    evidence: dict[str, Any] = {
        "label": validation["label"],
        "runner_root": str(destination.relative_to(ROOT)),
        "report_id": report_id,
        "old_report_ids": sorted(OLD_REPORT_IDS),
        "report_bytes_sha256": hashlib.sha256(json_a).hexdigest(),
        "report_md_sha256": hashlib.sha256(md_a).hexdigest(),
        "replay_stdout_sha256": hashlib.sha256(replay_a.encode("utf-8")).hexdigest(),
        "report_twice_byte_identical": True,
        "replay_twice_byte_identical": True,
        "sample_size": report["sample_size"],
        "hits": report["hits"],
        "hit_rate": report["hit_rate"],
        "wilson_95_interval": report["wilson_95_interval"],
        "majority_class_baseline": report["majority_class_baseline"],
        "gross_edge_pct": report["gross_edge_pct"],
        "cost_pct": report["cost_pct"],
        "net_edge_pct": report["net_edge_pct"],
        "cost_share_of_gross_edge": report["cost_share_of_gross_edge"],
        "gate_conclusion": report["gate_conclusion"],
    }
    evidence_path.parent.mkdir(parents=True, exist_ok=True)
    evidence_path.write_text(json.dumps(evidence, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    print(f"report_id {report_id}")
    print(f"sample_size {report['sample_size']}")
    print(f"hits {report['hits']}")
    print(f"hit_rate {report['hit_rate']:.6f}")
    print(
        f"wilson_95 {report['wilson_95_interval'][0]:.6f} "
        f"{report['wilson_95_interval'][1]:.6f}"
    )
    print(f"baseline {report['majority_class_baseline']:.6f}")
    print(f"gross_edge_pct {report['gross_edge_pct']:.6f}")
    print(f"cost_pct {report['cost_pct']:.6f}")
    print(f"net_edge_pct {report['net_edge_pct']:.6f}")
    print(f"cost_share {report['cost_share_of_gross_edge']}")
    print(report["gate_conclusion"])
    print("report_twice_byte_identical True")
    print("replay_twice_byte_identical True")
    print(f"evidence {evidence_path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
