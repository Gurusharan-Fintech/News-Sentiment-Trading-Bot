"""Deterministic stored-news evaluation of the V2 sentiment-only rule.

One question only: does the V2 sentiment score on day D predict the sign of the
D+1 index close move for the three active indices? This module reads stored
news and verified daily closes. It makes no vendor call, opens no session,
uses no model provider, has no order path and does not tune the rule.

The four-agent path in ``core.py`` is called unchanged. Main verification is
not modified. Metadata resolved after a boundary is rejected by Main and is
never used as signal-time knowledge.
"""

from __future__ import annotations

import csv
import hashlib
import json
import re
import sqlite3
from collections.abc import Callable
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from ..clock import UTC, market_instant, now_utc
from ..config import load_config
from .core import (
    ACTIVE_INDEXES,
    ANALYZER_VERSION,
    RoutedStoryInput,
    content_id,
    load_v2_config,
    run_session,
)

INDEX_RICS = {
    "nifty": ".NSEI",
    "banknifty": ".NSEBANK",
    "finnifty": ".NIFTYFIN",
}
WINDOW_HOURS = 24
PREREG_PATH_NAME = "docs/V2_STORED_NEWS_EVAL_PREREG.md"
DEFAULT_DB = Path("data/stage8_holdout/sentiment.db")
DEFAULT_PRICES = Path("data/backtest/lseg_index_prices_holdout.csv")
DAILY_COST_PROXY = {
    "label": "daily proxy, not an intraday fill",
    "source": "docs/ARCHITECTURE.md 6.6 and docs/MARKET-DATA.md 3.1",
    "other_round_trip_pct": 0.8,
    "slippage_per_side_pct": {
        "nifty": 0.3,
        "banknifty": 0.6,
        "finnifty": 0.6,
    },
    "components_covered": [
        "brokerage",
        "STT",
        "exchange charges",
        "GST",
        "stamp",
        "slippage",
    ],
}


def sha256_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def sign(value: float) -> int:
    return (value > 0) - (value < 0)


def wilson_interval(hits: int, total: int, z: float = 1.959963984540054) -> list[float]:
    """95 percent Wilson score interval. Same formula as the Stage 8 reports."""
    if total <= 0:
        return [0.0, 0.0]
    rate = hits / total
    denom = 1 + z * z / total
    centre = (rate + z * z / (2 * total)) / denom
    margin = z * ((rate * (1 - rate) + z * z / (4 * total)) / total) ** 0.5 / denom
    return [round(max(0.0, centre - margin), 6), round(min(1.0, centre + margin), 6)]


def gate_conclusion(includes_baseline: bool, wholly_above_baseline: bool, net_edge: float) -> str:
    """State only the GO conditions that failed for this evaluation."""
    reasons: list[str] = []
    if not wholly_above_baseline:
        if includes_baseline:
            reasons.append("the Wilson interval includes the majority-class baseline")
        else:
            reasons.append("the Wilson interval does not lie wholly above the majority-class baseline")
    if net_edge < 0:
        reasons.append("net edge is negative")
    if not reasons:
        return "GO gate passed on the measured interval and net edge."
    return f"STOP. {' and '.join(reasons)}. No dashboard, forward test or trading discussion follows."


def load_prices(path: Path) -> dict[tuple[str, str], float]:
    """Verified LSEG daily closes keyed by (date, RIC)."""
    prices: dict[tuple[str, str], float] = {}
    with path.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            key = (str(row["date"]), str(row["ric"]))
            if key in prices:
                raise ValueError(f"duplicate stored price row {key}")
            prices[key] = float(row["close"])
    return prices


def load_stored_news(db_path: Path) -> tuple[list[dict[str, Any]], int, int]:
    """Return signal-time stored rows, total row count and raw row count.

    Only rows with boundary-resolved metadata are eligible inputs. A story
    without stored metadata cannot route by exact PermID, so it is counted as
    an excluded input, not fed to the agents. Routing rows for inactive indexes
    are dropped here; the active V2 registry never sees them.
    """
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    try:
        total_rows = int(conn.execute("SELECT COUNT(*) FROM news_items").fetchone()[0])
        metadata_rows = int(conn.execute("SELECT COUNT(*) FROM story_meta").fetchone()[0])
        routing: dict[str, set[str]] = {}
        for row in conn.execute(
            "SELECT story_id, index_name FROM index_routing WHERE reason = 'entity'"
        ):
            index = str(row["index_name"])
            if index in ACTIVE_INDEXES:
                routing.setdefault(str(row["story_id"]), set()).add(index)
        query = (
            "SELECT n.story_id, n.published_at_utc, n.source_code, n.headline,"
            " m.subject_codes_json, m.permids_json, m.resolved_at"
            " FROM news_items n JOIN story_meta m ON m.story_id = n.story_id"
            " ORDER BY n.published_at_utc, n.story_id"
        )
        rows: list[dict[str, Any]] = []
        for item in conn.execute(query):
            resolved = str(item["resolved_at"])
            rows.append(
                {
                    "story_id": str(item["story_id"]),
                    "published_at_utc": str(item["published_at_utc"]),
                    "source_code": str(item["source_code"]),
                    "headline": str(item["headline"]),
                    "subject_codes": tuple(json.loads(str(item["subject_codes_json"]))),
                    "permids": tuple(json.loads(str(item["permids_json"]))),
                    "resolved_at_utc": resolved,
                    "routed_indexes": tuple(sorted(routing.get(str(item["story_id"]), set()))),
                }
            )
    finally:
        conn.close()
    return rows, total_rows, metadata_rows


def _to_input(row: dict[str, Any]) -> RoutedStoryInput:
    return RoutedStoryInput(
        story_id=row["story_id"],
        published_at_utc=row["published_at_utc"],
        resolved_at_utc=row["resolved_at_utc"],
        source_code=row["source_code"],
        headline=row["headline"],
        subject_codes=tuple(row["subject_codes"]),
        permids=tuple(row["permids"]),
    )


def _reasons(session: dict[str, Any]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for row in session["verifications"]:
        for code in row["result"]["reason_codes"]:
            counts[code] = counts.get(code, 0) + 1
    for row in session["index_summaries"]:
        for code in row["result"]["reason_codes"]:
            counts[code] = counts.get(code, 0) + 1
    for row in session["dry_run_executions"]:
        for code in row["reason_codes"]:
            counts[code] = counts.get(code, 0) + 1
    return dict(sorted(counts.items()))


def build_report(
    *,
    root: Path,
    prereg_path: Path,
    db_path: Path,
    prices_path: Path,
    config_path: Path,
    core_sha256: str,
    runner_sha256: str,
    now_fn: Callable[[], datetime] = now_utc,
) -> dict[str, Any]:
    """Build one deterministic report from stored inputs. No vendor access."""
    prereg_raw = prereg_path.read_bytes()
    prices_raw = prices_path.read_bytes()
    config_raw = config_path.read_bytes()
    config = load_v2_config(config_path)
    market = load_config("paper").market
    prices = load_prices(prices_path)
    rows, total_rows, metadata_rows = load_stored_news(db_path)

    first_news = date.fromisoformat(min(row["published_at_utc"][:10] for row in rows))
    price_dates = sorted({day for day, _ in prices})
    last_price = date.fromisoformat(price_dates[-1])
    first_candidate = first_news + timedelta(days=1)
    last_candidate = last_price - timedelta(days=1)

    stored_rows: list[dict[str, Any]] = []
    data_rows: list[dict[str, Any]] = []
    reasons: dict[str, int] = {}
    latency: list[float] = []
    no_input_days = 0
    no_d1_price = 0

    cursor = first_candidate
    while cursor <= last_candidate:
        boundary = market_instant(cursor, "report", market)
        window_start = boundary - timedelta(hours=WINDOW_HOURS)
        in_window = [
            row
            for row in rows
            if window_start
            <= datetime.fromisoformat(row["published_at_utc"]).astimezone(UTC)
            < boundary
        ]
        if not in_window:
            no_input_days += 1
            cursor += timedelta(days=1)
            continue
        session = run_session(
            [_to_input(row) for row in in_window], config, boundary, now_fn=now_fn
        )
        stored_rows.append(
            {
                "signal_date": cursor.isoformat(),
                "boundary_utc": boundary.isoformat(),
                "window_utc": [window_start.isoformat(), boundary.isoformat()],
                "input_stories": len(in_window),
                "rejections_by_reason": _reasons(session),
            }
        )
        for code, count in _reasons(session).items():
            reasons[code] = reasons.get(code, 0) + count
        latency.extend(item["elapsed_ms"] for item in session["latency_records"])
        accepted = {
            row["summary"]["index"]
            for row in session["index_summaries"]
            if row["result"]["accepted"]
        }
        execution_by_index = {
            row["index"]: row for row in session["dry_run_executions"]
        }
        for index in ACTIVE_INDEXES:
            if index not in accepted:
                continue
            ric = INDEX_RICS[index]
            d1 = cursor + timedelta(days=1)
            key_d = (cursor.isoformat(), ric)
            key_d1 = (d1.isoformat(), ric)
            if key_d not in prices or key_d1 not in prices:
                no_d1_price += 1
                continue
            close_d = prices[key_d]
            close_d1 = prices[key_d1]
            move_pct = round((close_d1 / close_d - 1) * 100, 6)
            actual = sign(move_pct)
            execution = execution_by_index.get(index, {})
            predicted = int(execution.get("direction", 0))
            cost_pct = round(
                2 * float(DAILY_COST_PROXY["slippage_per_side_pct"][index])
                + float(DAILY_COST_PROXY["other_round_trip_pct"]),
                6,
            )
            gross_edge = round(predicted * move_pct, 6)
            data_rows.append(
                {
                    "row_id": content_id([index, cursor.isoformat(), predicted]),
                    "index": index,
                    "signal_date": cursor.isoformat(),
                    "d1_date": d1.isoformat(),
                    "ric": ric,
                    "predicted_direction": predicted,
                    "actual_direction": actual,
                    "hit": int(predicted == actual),
                    "score": execution.get("score"),
                    "story_count": execution.get("story_count"),
                    "close_d": close_d,
                    "close_d1": close_d1,
                    "move_pct": move_pct,
                    "gross_edge_pct": gross_edge,
                    "cost_pct": cost_pct,
                    "net_edge_pct": round(gross_edge - cost_pct, 6),
                    "source": {
                        "prices_sha256": sha256_bytes(prices_raw),
                        "price_fields": ["date", "ric", "close"],
                        "row_keys": [ric, cursor.isoformat(), d1.isoformat()],
                    },
                }
            )
        cursor += timedelta(days=1)

    total = len(data_rows)
    hits = sum(int(row["hit"]) for row in data_rows)
    hit_rate = round(hits / total, 6) if total else 0.0
    interval = wilson_interval(hits, total)
    up = sum(1 for row in data_rows if row["actual_direction"] == 1)
    down = sum(1 for row in data_rows if row["actual_direction"] == -1)
    baseline = round(max(up, down) / total, 6) if total else 0.0
    gross = round(sum(row["gross_edge_pct"] for row in data_rows) / total, 6) if total else 0.0
    cost = round(sum(row["cost_pct"] for row in data_rows) / total, 6) if total else 0.0
    net = round(gross - cost, 6)
    includes = interval[0] <= baseline <= interval[1]
    wholly_above = interval[0] > baseline

    match = re.search(
        r"^preregistration_utc:\s*(\S+)\s*$", prereg_raw.decode("utf-8"), re.MULTILINE
    )
    prereg_utc = str(match.group(1)) if match else ""
    ordered = sorted(latency)
    p50 = ordered[max(0, min(len(ordered) - 1, -(-len(ordered) // 2) - 1))] if ordered else 0.0
    p95 = ordered[max(0, min(len(ordered) - 1, -(-95 * len(ordered) // 100) - 1))] if ordered else 0.0

    payload = {
        "stage": "v2_stored_news_evaluation",
        "branch": "v2_sentiment_only",
        "question": (
            "Does the V2 sentiment score on day D predict the sign of the D+1 "
            "index move for NIFTY, BANKNIFTY and FINNIFTY?"
        ),
        "indices": list(ACTIVE_INDEXES),
        "inactive_index_performance_claim": False,
        "decision_core_sha256": core_sha256,
        "runner_sha256_at_evaluation": runner_sha256,
        "config_sha256": sha256_bytes(config_raw),
        "analyzer_version": ANALYZER_VERSION,
        "prereg_path": PREREG_PATH_NAME,
        "prereg_sha256": sha256_bytes(prereg_raw),
        "prereg_utc": prereg_utc,
        "sources": {
            "stored_news": {
                "path": str(db_path),
                "total_rows": total_rows,
                "boundary_resolved_rows": metadata_rows,
                "first_published_at_utc": min(row["published_at_utc"] for row in rows),
                "last_published_at_utc": max(row["published_at_utc"] for row in rows),
                "metadata_resolution": "at or before the D boundary; late metadata rejected by Main",
            },
            "prices": {
                "path": str(prices_path),
                "rows": len(prices),
                "first_date": price_dates[0],
                "last_date": price_dates[-1],
                "sha256": sha256_bytes(prices_raw),
            },
        },
        "rule": {
            "min_stories": config.min_stories,
            "min_abs_score": config.min_abs_score,
            "window_hours": WINDOW_HOURS,
            "boundary": "market_instant(D, 'report') computed from config/base.toml",
            "direction": "sign of the mean signed confidence over distinct routed stories",
            "tuned_after_results": False,
        },
        "sample_size": total,
        "hits": hits,
        "hit_rate": hit_rate,
        "wilson_95_interval": interval,
        "majority_class_baseline": baseline,
        "baseline_counts": {"up": up, "down": down},
        "gross_edge_pct": gross,
        "cost_pct": cost,
        "net_edge_pct": net,
        "cost_share_of_gross_edge": round(cost / gross, 6) if gross > 0 else None,
        "cost_proxy": DAILY_COST_PROXY,
        "rejections_by_reason": dict(sorted(reasons.items())),
        "excluded_without_metadata": total_rows - metadata_rows,
        "days_without_input": no_input_days,
        "proposals_without_d1_price": no_d1_price,
        "latency_p50_ms": round(p50, 3),
        "latency_p95_ms": round(p95, 3),
        "session_days": stored_rows,
        "rows": data_rows,
        "gate_conclusion": gate_conclusion(includes, wholly_above, net),
    }
    payload["session_id"] = content_id(
        {key: value for key, value in payload.items() if key != "session_id"}
    )[:20]
    payload["report_id"] = content_id(
        {key: value for key, value in payload.items() if key != "report_id"}
    )
    return payload


def render_markdown(report: dict[str, Any]) -> str:
    """Render the report without adding any number that is not in the payload."""
    interval = report["wilson_95_interval"]
    lines = [
        "# V2 stored-news evaluation",
        "",
        f"Report id: `{report['report_id']}`",
        "",
        "Question: does the V2 sentiment score on day D predict the sign of the D+1 index move?",
        "",
        f"- Sample size: {report['sample_size']}",
        f"- Hits: {report['hits']}",
        f"- Hit rate: {report['hit_rate']:.6f}",
        f"- Wilson 95 percent interval: {interval[0]:.6f} to {interval[1]:.6f}",
        f"- Majority-class baseline: {report['majority_class_baseline']:.6f}",
        f"- Gross edge: {report['gross_edge_pct']:.6f} percent",
        f"- Modelled cost: {report['cost_pct']:.6f} percent",
        f"- Net edge: {report['net_edge_pct']:.6f} percent",
        f"- Cost share of gross edge: {report['cost_share_of_gross_edge']}",
        f"- Latency p50: {report['latency_p50_ms']} ms",
        f"- Latency p95: {report['latency_p95_ms']} ms",
        "",
        report["gate_conclusion"],
        "",
        "Costs are a daily proxy, not an intraday fill. Only the three active indices are scored.",
        "",
        "## Rejections by reason",
        "",
    ]
    if report["rejections_by_reason"]:
        for reason, count in report["rejections_by_reason"].items():
            lines.append(f"- {reason}: {count}")
    else:
        lines.append("- none")
    lines.extend(["", "## Scored rows", ""])
    for row in report["rows"]:
        lines.append(
            f"- {row['index']} {row['signal_date']} to {row['d1_date']} "
            f"predicted={row['predicted_direction']} actual={row['actual_direction']} "
            f"hit={row['hit']} move={row['move_pct']:.6f} percent"
        )
    return "\n".join(lines) + "\n"


__all__ = [
    "DAILY_COST_PROXY",
    "INDEX_RICS",
    "PREREG_PATH_NAME",
    "WINDOW_HOURS",
    "build_report",
    "gate_conclusion",
    "load_prices",
    "load_stored_news",
    "render_markdown",
    "sha256_bytes",
    "sign",
    "wilson_interval",
]
