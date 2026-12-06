"""Runner for the V2 sentiment-only active path.

Commands: --self-test, --replay, --explain, --news-smoke and --evaluate.
Replay is a byte identical read of a stored session. Self-test uses fixed local
fixtures. --evaluate runs the pre-registered stored-news test. No order path,
provider call or exchange data path is present here.
"""

from __future__ import annotations

import argparse
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from lseg_client import LsegHostClient, require_health

from app.clock import market_instant, now_utc
from app.config import load_config
from app.news.ingest import Story, fetch_window
from app.v2 import RoutedStoryInput, canonical, load_v2_config, run_session
from app.v2.evaluation import (
    DEFAULT_DB,
    DEFAULT_PRICES,
    PREREG_PATH_NAME,
    build_report,
    render_markdown,
)

CONFIG_PATH = ROOT / "config" / "v2.toml"
SESSION_DIR = ROOT / "data" / "v2" / "sessions"
NEWS_QUERY = "(G:5B) AND source:RTRS"
PREREG_PATH = ROOT / PREREG_PATH_NAME
REPORT_JSON = ROOT / "reports" / "v2_stored_news_evaluation.json"
REPORT_MD = ROOT / "reports" / "v2_stored_news_evaluation.md"
CORE_PATH = ROOT / "src" / "app" / "v2" / "core.py"
RUNNER_PATH = Path(__file__).resolve()


def _sha256(path: Path) -> str:
    return __import__("hashlib").sha256(path.read_bytes()).hexdigest()


def _fixture_stories(boundary: datetime) -> list[RoutedStoryInput]:
    published = (boundary - timedelta(hours=2)).isoformat()
    resolved = (boundary - timedelta(minutes=30)).isoformat()
    headlines = (
        "HDFC Bank profit beats estimates and margins expand",
        "HDFC Bank loan growth climbs and upgrade follows",
        "HDFC Bank gains share as asset quality improves",
    )
    stories = [
        RoutedStoryInput(
            story_id=f"v2-fixture-accept-{number}",
            published_at_utc=published,
            resolved_at_utc=resolved,
            source_code="NS:RTRS",
            headline=headline,
            subject_codes=("P:4295873232", "M:3F"),
            permids=("4295873232",),
        )
        for number, headline in enumerate(headlines, start=1)
    ]
    stories.append(
        RoutedStoryInput(
            story_id="v2-fixture-reject-source",
            published_at_utc=published,
            resolved_at_utc=resolved,
            source_code="NS:OTHER",
            headline="HDFC Bank profit beats estimates",
            subject_codes=("P:4295873232",),
            permids=("4295873232",),
        )
    )
    return stories


def _session_path(session_id: str) -> Path:
    return SESSION_DIR / f"{session_id}.json"


def _read_session(session_id: str) -> dict[str, Any]:
    path = _session_path(session_id)
    if not path.exists():
        raise SystemExit(f"no stored V2 session {session_id}")
    return canonical(__import__("json").loads(path.read_text(encoding="utf-8")))


def _self_test() -> int:
    config = load_v2_config(CONFIG_PATH)
    market = load_config("paper").market
    boundary = market_instant(date(2026, 12, 3), "report", market)
    session = run_session(_fixture_stories(boundary), config, boundary, now_fn=now_utc)
    SESSION_DIR.mkdir(parents=True, exist_ok=True)
    _session_path(str(session["session_id"])).write_text(
        canonical(session) + "\n", encoding="utf-8"
    )
    accepted = sum(1 for row in session["verifications"] if row["result"]["accepted"])
    rejected = len(session["verifications"]) - accepted
    print(f"agents {len(session['agent_registry'])}")
    for address in session["agent_registry"]:
        print(f"  {address}")
    print(f"session {session['session_id']}")
    print(f"boundary_utc {session['boundary_utc']}")
    print(f"config_sha256 {session['config_sha256']}")
    print(f"input_stories {len(session['input_stories'])}")
    print(f"accepted {accepted}")
    print(f"rejected {rejected}")
    print(f"dry_run_executions {len(session['dry_run_executions'])}")
    print(f"latency_p50_ms {session['latency_p50_ms']}")
    print(f"latency_p95_ms {session['latency_p95_ms']}")
    return 0 if accepted == 3 and rejected == 1 and len(session["dry_run_executions"]) == 3 else 1


def _replay(session_id: str) -> int:
    print(_read_session(session_id))
    return 0


def _explain(session_id: str) -> int:
    import json

    session = json.loads(_read_session(session_id))
    print(f"session {session['session_id']}")
    for row in session["verifications"]:
        result = row["result"]
        status = "accept" if result["accepted"] else "reject"
        reasons = ",".join(result["reason_codes"]) or "-"
        print(f"story {result['story_id']} {status} {reasons}")
    for row in session["index_summaries"]:
        summary = row["summary"]
        result = row["result"]
        reasons = ",".join(result["reason_codes"]) or "-"
        print(
            f"index {summary['index']} count={summary['story_count']} "
            f"score={summary['score']} direction={summary['direction']} "
            f"result={'accept' if result['accepted'] else 'reject'} {reasons}"
        )
    return 0


def _news_smoke() -> int:
    try:
        require_health()
    except Exception as exc:  # noqa: BLE001 - one clear operational error
        print(f"LSEG session host unavailable: {exc}", file=sys.stderr)
        return 2
    end = now_utc()
    start = end - timedelta(hours=24)
    client = LsegHostClient()
    stories: list[Story]
    stories, coverage = fetch_window(
        client, NEWS_QUERY, start, end, None, page_size=250, max_pages=2
    )
    print(f"query {NEWS_QUERY}")
    print(f"window_utc {start.isoformat()} to {end.isoformat()}")
    print(f"stories {len(stories)}")
    print(f"covered {coverage.covered}")
    print(f"pages {coverage.pages}")
    return 0 if coverage.covered else 1


def _evaluate() -> int:
    report = build_report(
        root=ROOT,
        prereg_path=PREREG_PATH,
        db_path=ROOT / DEFAULT_DB,
        prices_path=ROOT / DEFAULT_PRICES,
        config_path=CONFIG_PATH,
        core_sha256=_sha256(CORE_PATH),
        runner_sha256=_sha256(RUNNER_PATH),
    )
    REPORT_JSON.write_text(canonical(report) + "\n", encoding="utf-8")
    REPORT_MD.write_text(render_markdown(report), encoding="utf-8")
    SESSION_DIR.mkdir(parents=True, exist_ok=True)
    _session_path(str(report["session_id"])).write_text(
        canonical(report) + "\n", encoding="utf-8"
    )
    print(f"report_id {report['report_id']}")
    print(f"session {report['session_id']}")
    print(f"sample_size {report['sample_size']}")
    print(f"hits {report['hits']}")
    print(f"hit_rate {report['hit_rate']:.6f}")
    print(
        f"wilson_95_interval {report['wilson_95_interval'][0]:.6f} "
        f"to {report['wilson_95_interval'][1]:.6f}"
    )
    print(f"majority_class_baseline {report['majority_class_baseline']:.6f}")
    print(f"net_edge_pct {report['net_edge_pct']:.6f}")
    print(f"latency_p50_ms {report['latency_p50_ms']}")
    print(f"latency_p95_ms {report['latency_p95_ms']}")
    print(report["gate_conclusion"])
    return 0


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="V2 sentiment-only runner")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--self-test", action="store_true")
    group.add_argument("--replay", action="store_true")
    group.add_argument("--explain", action="store_true")
    group.add_argument("--news-smoke", action="store_true")
    group.add_argument("--evaluate", action="store_true")
    parser.add_argument("session_id", nargs="?", help="session id for replay or explain")
    parser.add_argument("--session", help="session id for replay or explain")
    args = parser.parse_args(argv)
    if (args.replay or args.explain) and not (args.session or args.session_id):
        parser.error("replay and explain require a session id")
    return args


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    if args.self_test:
        return _self_test()
    session_id = str(args.session or args.session_id)
    if args.replay:
        return _replay(session_id)
    if args.explain:
        return _explain(session_id)
    if args.evaluate:
        return _evaluate()
    return _news_smoke()


if __name__ == "__main__":
    raise SystemExit(main())
