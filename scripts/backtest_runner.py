"""Stage 8 stage-one daily-resolution backtest runner.

`--report` builds a deterministic JSON and Markdown report from stored news,
cached LSEG daily closes and the audited NSE bhavcopy manifest. `--replay` prints
a stored report by id and never calls a classifier, model, broker or live vendor.

This is daily resolution only. It does not simulate an option fill and does not
claim a live session.

Usage:
    python scripts/backtest_runner.py --report
    python scripts/backtest_runner.py --replay <report_id>
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from app.backtest import build_report, canonical, render_markdown

DB_PATH = ROOT / "data" / "db" / "sentiment.db"
VALIDATION_PATH = ROOT / "reports" / "data_validation_stage1.json"
REPORT_JSON = ROOT / "reports" / "backtest_stage1.json"
REPORT_MD = ROOT / "reports" / "backtest_stage1.md"


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Stage 8 stage-one backtest runner")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--report", action="store_true", help="build the deterministic report")
    group.add_argument("--replay", metavar="REPORT_ID", help="print one stored report")
    return parser.parse_args(argv)


def _report() -> int:
    report = build_report(
        root=ROOT,
        db_path=DB_PATH,
        validation_path=VALIDATION_PATH,
    )
    text = canonical(report) + "\n"
    REPORT_JSON.write_text(text, encoding="utf-8")
    REPORT_MD.write_text(render_markdown(report), encoding="utf-8")
    print(f"report_id {report['report_id']}")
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
    return 0


def _replay(report_id: str) -> int:
    if not REPORT_JSON.exists():
        print("no stored Stage 8 report", file=sys.stderr)
        return 2
    report = json.loads(REPORT_JSON.read_text(encoding="utf-8"))
    if str(report.get("report_id")) != report_id:
        print(f"no stored Stage 8 report {report_id}", file=sys.stderr)
        return 2
    print(canonical(report))
    return 0


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    if args.report:
        return _report()
    return _replay(str(args.replay))


if __name__ == "__main__":
    raise SystemExit(main())
