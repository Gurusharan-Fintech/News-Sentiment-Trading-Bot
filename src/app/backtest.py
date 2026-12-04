"""Stage 8 stage-one daily-resolution backtest.

One question only: does a stored news cluster before the D session boundary
predict the sign of the D to D+1 index close move? NIFTY, BANKNIFTY and FINNIFTY
only. SENSEX has no performance claim.

This module reads stored news, cached LSEG daily closes and the audited NSE
bhavcopy manifest. It does not call a broker, an LLM provider or a live vendor.
It does not simulate an option fill. Costs are a daily proxy from the documented
ranges, not an intraday execution model.

What this module does not do: it does not tune Stage 7 logic, buy data, claim a
live session or produce a Stage 9 or Stage 10 artefact.
"""

from __future__ import annotations

import csv
import hashlib
import json
import math
import zipfile
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from .agents.sentiment import SentimentAggregator
from .clock import UTC, overnight_window
from .config import load_config
from .indexes.enrichment import THIN_EVIDENCE_THRESHOLD, IndexEnricher
from .news.ingest import Story
from .news.sentiment import LexiconClassifier
from .store import Database

ACTIVE_INDICES = ("nifty", "banknifty", "finnifty")
INDEX_RICS = {
    "nifty": ".NSEI",
    "banknifty": ".NSEBANK",
    "finnifty": ".NIFTYFIN",
}
INDEX_TICKERS = {
    "nifty": "NIFTY",
    "banknifty": "BANKNIFTY",
    "finnifty": "FINNIFTY",
}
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
LOOK_AHEAD_FIELDS_KNOWN_AT_SIGNAL_TIME = (
    "story_id",
    "headline",
    "published_at_utc",
    "source_code",
)
LOOK_AHEAD_FIELDS_ADDED_LATER = (
    "subject_codes",
    "PermIDs",
    "matched constituents and weights",
    "route reason and driver_key",
    "event_code",
)


def canonical(payload: Any) -> str:
    """Stable JSON for files, hashes and replay."""
    return json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False)


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def localise_utc(value: datetime) -> datetime:
    """Localise a tz-naive vendor stamp as UTC, or normalise an aware stamp."""
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def sign(value: float) -> int:
    return (value > 0) - (value < 0)


def wilson_interval(hits: int, total: int, z: float = 1.959963984540054) -> list[float]:
    """95 percent Wilson score interval for a binomial hit rate."""
    if total <= 0:
        return [0.0, 0.0]
    p = hits / total
    denom = 1 + z * z / total
    centre = (p + z * z / (2 * total)) / denom
    margin = (
        z
        * math.sqrt((p * (1 - p) + z * z / (4 * total)) / total)
        / denom
    )
    return [round(max(0.0, centre - margin), 6), round(min(1.0, centre + margin), 6)]


def load_prices(path: Path) -> dict[tuple[str, str], float]:
    """Load cached LSEG closes as (date, RIC) to close."""
    prices: dict[tuple[str, str], float] = {}
    with path.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            day = str(row["date"])
            ric = str(row["ric"])
            close = float(row["close"])
            if (day, ric) in prices:
                raise ValueError(f"duplicate LSEG price row for {day} {ric}")
            prices[(day, ric)] = close
    return prices


def load_manifest(path: Path) -> dict[str, dict[str, str]]:
    """Load bhavcopy manifest keyed by source date."""
    rows: dict[str, dict[str, str]] = {}
    with path.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            day = str(row["source_date"])
            if day in rows:
                raise ValueError(f"duplicate bhavcopy manifest date {day}")
            rows[day] = row
    return rows


def bhavcopy_lot_evidence(
    directory: Path, manifest_row: dict[str, str], index: str
) -> dict[str, Any]:
    """Return the exact file and rows used to read NewBrdLotQty on one date."""
    file_name = str(manifest_row["file_name"])
    path = directory / file_name
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    if sha != str(manifest_row["sha256"]):
        raise ValueError(f"bhavcopy sha256 mismatch for {file_name}")
    ticker = INDEX_TICKERS[index]
    matched: list[tuple[int, str]] = []
    with zipfile.ZipFile(path) as archive:
        members = archive.namelist()
        if members != [str(manifest_row["csv_member"])]:
            raise ValueError(f"bhavcopy member mismatch for {file_name}")
        with archive.open(str(manifest_row["csv_member"])) as raw:
            reader = csv.DictReader(__import__("io").TextIOWrapper(raw, encoding="utf-8"))
            for number, row in enumerate(reader, start=2):
                if (
                    str(row.get("TckrSymb", "")) == ticker
                    and str(row.get("OptnTp", "")) in ("CE", "PE")
                ):
                    matched.append((number, str(row.get("NewBrdLotQty", ""))))
    if not matched:
        raise ValueError(f"no option rows for {ticker} in {file_name}")
    lots = sorted({lot for _, lot in matched})
    return {
        "file_name": file_name,
        "sha256": sha,
        "csv_member": str(manifest_row["csv_member"]),
        "ticker": ticker,
        "option_rows": len(matched),
        "observed_lots": lots,
        "sample_csv_row_numbers": [number for number, _ in matched[:5]],
    }


def story_rows_in_window(db: Database, start: datetime, end: datetime) -> list[Story]:
    """Stored news rows inside an aware UTC window, localised explicitly."""
    rows = db.news_in_window(start, end)
    stories: list[Story] = []
    for row in rows:
        published = localise_utc(datetime.fromisoformat(str(row["published_at_utc"])))
        if start <= published < end:
            stories.append(
                Story(
                    str(row["story_id"]),
                    published,
                    str(row["source_code"]),
                    str(row["headline"]),
                )
            )
    return sorted(stories, key=lambda item: (item.published_at, item.story_id))


def _elapsed_seconds(later: str, earlier: datetime) -> float | None:
    try:
        moment = localise_utc(datetime.fromisoformat(later))
    except (TypeError, ValueError):
        return None
    return round((moment - earlier).total_seconds(), 3)


def _added_after(value: str, boundary: datetime) -> bool:
    delta = _elapsed_seconds(value, boundary)
    return bool(delta is not None and delta > 0)


def _cluster_direction(signals: list[dict[str, Any]]) -> int:
    """The Stage 7 signed net formula, unchanged."""
    net = sum(
        int(item["direction"]) * float(item["confidence"]) * float(item["weight"])
        for item in signals
    )
    return sign(net)


def _build_signals(
    db: Database,
    index: str,
    stories: list[Story],
    boundary: datetime,
    aggregator: SentimentAggregator,
    classifier: LexiconClassifier,
) -> list[tuple[dict[str, Any], dict[str, Any], dict[str, Any]]]:
    """Return (signal, cluster input, look-ahead) for one routed story."""
    enriched = IndexEnricher(db, index).enrich(stories)
    signals: list[tuple[dict[str, Any], dict[str, Any], dict[str, Any]]] = []
    for item in enriched.stories:
        direction, confidence = classifier.classify(item.headline, "")
        meta_rows = db._rows(
            "SELECT resolved_at FROM story_meta WHERE story_id = ?", (item.story_id,)
        )
        route_rows = db._rows(
            "SELECT created_at FROM index_routing"
            " WHERE story_id = ? AND index_name = ? AND reason = 'entity'"
            " ORDER BY created_at LIMIT 1",
            (item.story_id, index),
        )
        resolved_at = str(meta_rows[0]["resolved_at"]) if meta_rows else ""
        routing_at = str(route_rows[0]["created_at"]) if route_rows else ""
        signal = {
            "story_id": item.story_id,
            "index": index,
            "direction": direction,
            "confidence": confidence,
            "weight": round(item.weight, 6),
            "source_type": item.source_code,
            "novelty": False,
            "event_code": item.event_code,
            "driver_key": item.driver_key,
            "published_at": item.published_at.isoformat(),
            "permids": list(item.permids),
            "headline": item.headline,
            "matched_constituents": [dict(row) for row in item.matched_constituents],
            "metadata_source": item.metadata_source,
            "classifier_version": classifier.version,
        }
        cluster_input = {
            "story_id": item.story_id,
            "direction": direction,
            "confidence": confidence,
            "weight": round(item.weight, 6),
            "novelty": False,
            "published_at": item.published_at.isoformat(),
        }
        look_ahead = {
            "story_id": item.story_id,
            "published_at_utc": item.published_at.isoformat(),
            "metadata_resolved_at_utc": resolved_at,
            "routing_created_at_utc": routing_at,
            "metadata_lag_s": _elapsed_seconds(resolved_at, item.published_at),
            "routing_lag_s": _elapsed_seconds(routing_at, item.published_at),
            "metadata_added_after_boundary": _added_after(resolved_at, boundary),
            "routing_added_after_boundary": _added_after(routing_at, boundary),
        }
        signals.append((signal, cluster_input, look_ahead))
    del aggregator
    return signals


def build_report(
    *,
    root: Path,
    db_path: Path,
    validation_path: Path,
    verbose: bool = False,
) -> dict[str, Any]:
    """Build the deterministic Stage 8 stage-one report from stored inputs."""
    validation_text = validation_path.read_text(encoding="utf-8")
    validation = json.loads(validation_text)
    if validation.get("gate", {}).get("lseg") != "pass":
        raise ValueError("LSEG data gate is not pass")
    if validation.get("gate", {}).get("nse_bhavcopy") != "pass":
        raise ValueError("NSE bhavcopy data gate is not pass")

    config = load_config("paper")
    db = Database(db_path).connect()
    prices_path = root / "data" / "backtest" / "lseg_index_prices.csv"
    manifest_path = root / "data" / "bhavcopy" / "manifest.csv"
    bhavcopy_dir = root / "data" / "bhavcopy"
    prices = load_prices(prices_path)
    manifest = load_manifest(manifest_path)
    price_text = prices_path.read_text(encoding="utf-8")
    manifest_text = manifest_path.read_text(encoding="utf-8")

    classifier = LexiconClassifier()
    aggregator = SentimentAggregator("stage8.cluster")
    news_rows = db._rows("SELECT published_at_utc FROM news_items")
    news_dates = sorted({str(row["published_at_utc"])[:10] for row in news_rows})
    price_dates = sorted({day for day, _ in prices})
    first_candidate = date.fromisoformat(news_dates[0]) + timedelta(days=1)
    last_candidate = date.fromisoformat(price_dates[-1]) - timedelta(days=1)
    candidates: list[date] = []
    cursor = first_candidate
    while cursor <= last_candidate:
        candidates.append(cursor)
        cursor += timedelta(days=1)

    rows: list[dict[str, Any]] = []
    for day in candidates:
        start, end = overnight_window(day, config.market)
        stories = story_rows_in_window(db, start, end)
        if not stories:
            continue
        for index in ACTIVE_INDICES:
            signals = _build_signals(db, index, stories, end, aggregator, classifier)
            clusters: dict[str, list[dict[str, Any]]] = {}
            for signal, _, _ in signals:
                clusters.setdefault(str(signal["driver_key"]), []).append(signal)
            eligible: list[dict[str, Any]] = []
            for driver_key in sorted(clusters):
                cluster_signals = clusters[driver_key]
                if len(cluster_signals) < THIN_EVIDENCE_THRESHOLD:
                    continue
                net = sum(
                    int(item["direction"]) * float(item["confidence"]) * float(item["weight"])
                    for item in cluster_signals
                )
                cluster_inputs = [input_map for _, input_map, _ in signals if str(input_map.get("story_id")) in {item["story_id"] for item in cluster_signals}]
                aggregate = aggregator.compute(
                    {
                        "index": index,
                        "driver_key": driver_key,
                        "signals": cluster_inputs,
                        "as_of": end.isoformat(),
                    },
                    end,
                )
                eligible.append(
                    {
                        "driver_key": driver_key,
                        "direction": _cluster_direction(cluster_signals),
                        "net": net,
                        "aggregate": aggregate.to_dict(),
                        "signals": cluster_signals,
                        "look_ahead": [
                            look for _, _, look in signals
                            if look["story_id"] in {item["story_id"] for item in cluster_signals}
                        ],
                    }
                )
            if not eligible:
                continue
            chosen = min(
                eligible,
                key=lambda item: (-abs(item["net"]), str(item["driver_key"])),
            )
            d1 = day + timedelta(days=1)
            ric = INDEX_RICS[index]
            key_d = (day.isoformat(), ric)
            key_d1 = (d1.isoformat(), ric)
            if key_d not in prices or key_d1 not in prices:
                continue
            close_d = prices[key_d]
            close_d1 = prices[key_d1]
            move_pct = (close_d1 / close_d - 1) * 100
            actual_direction = sign(move_pct)
            predicted_direction = int(chosen["direction"])
            hits = int(predicted_direction == actual_direction)
            slippage = float(DAILY_COST_PROXY["slippage_per_side_pct"][index])
            cost_pct = round(2 * slippage + float(DAILY_COST_PROXY["other_round_trip_pct"]), 6)
            gross_edge = round(predicted_direction * move_pct, 6)
            net_edge = round(gross_edge - cost_pct, 6)
            d1_manifest = manifest.get(d1.isoformat())
            if d1_manifest is None:
                raise ValueError(f"no bhavcopy manifest row for D+1 {d1.isoformat()}")
            lot_evidence = bhavcopy_lot_evidence(bhavcopy_dir, d1_manifest, index)
            row = {
                "row_id": sha256_text(canonical([index, day.isoformat(), chosen["driver_key"]])),
                "index": index,
                "signal_date": day.isoformat(),
                "news_window_utc": [start.isoformat(), end.isoformat()],
                "news_window_ist": [
                    start.astimezone(__import__("zoneinfo").ZoneInfo("Asia/Kolkata")).isoformat(),
                    end.astimezone(__import__("zoneinfo").ZoneInfo("Asia/Kolkata")).isoformat(),
                ],
                "d1_date": d1.isoformat(),
                "ric": ric,
                "driver_key": chosen["driver_key"],
                "prediction": {
                    "direction": predicted_direction,
                    "net": round(chosen["net"], 6),
                    "cluster": chosen["aggregate"],
                    "story_ids": sorted(item["story_id"] for item in chosen["signals"]),
                    "signal_inputs": chosen["signals"],
                },
                "outcome": {
                    "close_d": close_d,
                    "close_d1": close_d1,
                    "move_pct": round(move_pct, 6),
                    "direction": actual_direction,
                    "hit": hits,
                    "gross_edge_pct": gross_edge,
                    "cost_pct": cost_pct,
                    "net_edge_pct": net_edge,
                },
                "look_ahead": {
                    "known_at_signal_time": list(LOOK_AHEAD_FIELDS_KNOWN_AT_SIGNAL_TIME),
                    "added_after_publication": list(LOOK_AHEAD_FIELDS_ADDED_LATER),
                    "stories": chosen["look_ahead"],
                },
                "price_source": {
                    "path": "data/backtest/lseg_index_prices.csv",
                    "sha256": sha256_text(price_text),
                    "row_keys": [key_d[1], key_d[0], key_d1[0]],
                    "fields": ["date", "ric", "close"],
                },
                "bhavcopy_source": {
                    "path": "data/bhavcopy/manifest.csv",
                    "sha256": sha256_text(manifest_text),
                    "d1_manifest": lot_evidence,
                    "usage": "lot-size evidence and cost mapping only; no option price or intraday fill",
                },
            }
            rows.append(row)
    db.close()

    total = len(rows)
    hits = sum(int(row["outcome"]["hit"]) for row in rows)
    hit_rate = round(hits / total, 6) if total else 0.0
    interval = wilson_interval(hits, total)
    up = sum(1 for row in rows if row["outcome"]["direction"] == 1)
    down = sum(1 for row in rows if row["outcome"]["direction"] == -1)
    baseline = round(max(up, down) / total, 6) if total else 0.0
    gross_edge = round(sum(row["outcome"]["gross_edge_pct"] for row in rows) / total, 6) if total else 0.0
    cost_pct = round(sum(row["outcome"]["cost_pct"] for row in rows) / total, 6) if total else 0.0
    net_edge = round(gross_edge - cost_pct, 6)
    cost_share = round(cost_pct / gross_edge, 6) if gross_edge > 0 else None
    includes_baseline = interval[0] <= baseline <= interval[1]

    payload = {
        "stage": "stage8_stage1_daily_resolution",
        "question": "Does a stored news cluster on day D predict the sign of the D+1 index move?",
        "indices": list(ACTIVE_INDICES),
        "sensex_performance_claim": False,
        "sample_size": total,
        "hits": hits,
        "hit_rate": hit_rate,
        "wilson_95_interval": interval,
        "majority_class_baseline": baseline,
        "baseline_counts": {"up": up, "down": down},
        "gross_edge_pct": gross_edge,
        "cost_pct": cost_pct,
        "net_edge_pct": net_edge,
        "cost_share_of_gross_edge": cost_share,
        "cost_proxy": DAILY_COST_PROXY,
        "gate_conclusion": (
            "STOP. The Wilson interval includes the majority-class baseline and net edge is negative. "
            "No intraday data purchase and no Stage 9 work."
            if includes_baseline or net_edge < 0
            else "Result survives the stated gate."
        ),
        "data_validation": validation,
        "data_validation_sha256": sha256_text(validation_text),
        "prices_sha256": sha256_text(price_text),
        "manifest_sha256": sha256_text(manifest_text),
        "decision_logic": {
            "classifier": classifier.version,
            "thin_evidence_threshold": THIN_EVIDENCE_THRESHOLD,
            "cluster_net_formula": "sum(direction * confidence * weight)",
            "selection_rule": "highest absolute net, then driver_key ascending",
            "tuned_after_results": False,
        },
        "rows": rows,
    }
    report_id = sha256_text(canonical({key: value for key, value in payload.items() if key != "report_id"}))
    payload["report_id"] = report_id
    if verbose:
        for row in rows:
            print(row["row_id"], row["index"], row["driver_key"], row["outcome"]["hit"])
    return payload


def render_markdown(report: dict[str, Any]) -> str:
    """Render the report without adding any new number."""
    lines = [
        "# Stage 8 stage one: daily-resolution backtest",
        "",
        f"Report id: `{report['report_id']}`",
        "",
        "Question: does a stored news cluster on day D predict the sign of the D+1 index move?",
        "",
        f"- Sample size: {report['sample_size']}",
        f"- Hits: {report['hits']}",
        f"- Hit rate: {report['hit_rate']:.6f}",
        f"- Wilson 95 percent interval: {report['wilson_95_interval'][0]:.6f} to {report['wilson_95_interval'][1]:.6f}",
        f"- Majority-class baseline: {report['majority_class_baseline']:.6f}",
        f"- Gross edge: {report['gross_edge_pct']:.6f} percent",
        f"- Modelled cost: {report['cost_pct']:.6f} percent",
        f"- Net edge: {report['net_edge_pct']:.6f} percent",
        f"- Cost share of gross edge: {report['cost_share_of_gross_edge']}",
        "",
        report["gate_conclusion"],
        "",
        "Costs are a daily proxy, not an intraday fill. No option price or broker fill is simulated.",
        "SENSEX has no performance claim in this report.",
        "",
        "## Rows",
        "",
    ]
    for row in report["rows"]:
        outcome = row["outcome"]
        lines.append(
            f"- {row['index']} {row['signal_date']} to {row['d1_date']} "
            f"driver={row['driver_key']} predicted={row['prediction']['direction']} "
            f"actual={outcome['direction']} hit={outcome['hit']} "
            f"move={outcome['move_pct']:.6f} percent"
        )
    return "\n".join(lines) + "\n"


__all__ = [
    "ACTIVE_INDICES",
    "DAILY_COST_PROXY",
    "INDEX_RICS",
    "LOOK_AHEAD_FIELDS_ADDED_LATER",
    "LOOK_AHEAD_FIELDS_KNOWN_AT_SIGNAL_TIME",
    "bhavcopy_lot_evidence",
    "build_report",
    "canonical",
    "load_manifest",
    "load_prices",
    "localise_utc",
    "render_markdown",
    "sha256_text",
    "sign",
    "story_rows_in_window",
    "wilson_interval",
]
