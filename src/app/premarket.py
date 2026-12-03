"""The 09:00 IST pre-market report.

Window: the previous session close to the report time, which for a normal day is
15:30 IST yesterday to 09:00 IST today, or 10:00Z to 03:30Z. Computed from the
config, never written down.

Pipeline: refresh constituents once a day, ingest the Reuters feed for the
window, resolve metadata for stories that survive the source filter, suppress
duplicates, score survivors once each, route them, then aggregate per index.

Determinism is a property of the output, not a hope. The report carries the
scheduled report instant rather than the wall clock, every list is sorted, every
float is rounded, and the JSON is written with sorted keys. Two runs on the same
day therefore produce byte-identical files.

What this module does not do: no trading, no proposals, no thresholds. It reads
news and describes it.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any

import structlog

from .clock import market_instant, now_utc, overnight_window, to_ist
from .news.dedupe import dedupe
from .news.ingest import Coverage, Story, fetch_metadata, fetch_window, is_reuters
from .news.routing import Constituent, Route, load_constituents, refresh_constituents, route_story
from .news.sentiment import SentimentScorer, build_classifier
from .ratelimit import RateLimiter
from .store import Database

log = structlog.get_logger(__name__)

TOP_DRIVERS = 5
THIN_EVIDENCE_THRESHOLD = 5
INDEX_ORDER = ("nifty", "banknifty", "finnifty", "sensex")


@dataclass(frozen=True)
class ScoredStory:
    story: Story
    direction: int
    confidence: float
    routes: tuple[Route, ...]


def _round(value: float) -> float:
    return round(value, 4)


def build_report(
    trade_date: date,
    report_at: datetime,
    coverage: Coverage,
    scored: list[ScoredStory],
    counts: dict[str, int],
    constituents: dict[str, list[Constituent]],
    constituents_as_of: dict[str, str | None],
    provider: str,
    version: str,
    warnings: list[str],
) -> dict[str, Any]:
    """Assemble the report document. Pure: same inputs, same bytes."""
    indices: list[dict[str, Any]] = []

    for index_name in INDEX_ORDER:
        routed = [
            (item, route)
            for item in scored
            for route in item.routes
            if route.index_name == index_name
        ]
        weight_sum = sum(route.weight for _, route in routed)
        contribution = sum(
            item.direction * item.confidence * route.weight for item, route in routed
        )
        net = (contribution / weight_sum * 100) if weight_sum else 0.0
        story_count = len({item.story.story_id for item, _ in routed})

        drivers = sorted(
            (
                {
                    "entity": route.entity_ric or route.entity_code or "",
                    "reason": route.reason,
                    "direction": item.direction,
                    "weight": _round(route.weight),
                    "headline": item.story.headline,
                    "story_id": item.story.story_id,
                }
                for item, route in routed
            ),
            key=lambda row: (-abs(row["direction"] * row["weight"]), row["story_id"]),
        )[:TOP_DRIVERS]

        indices.append(
            {
                "name": index_name,
                # `stories` is kept as the original field name; `story_count`
                # is the explicit name used by the thin-evidence rule.
                "stories": story_count,
                "story_count": story_count,
                "thin_evidence": story_count < THIN_EVIDENCE_THRESHOLD,
                "weighted_net_sentiment": _round(net),
                "routing": {
                    "entity": sum(1 for _, route in routed if route.reason == "entity"),
                    "sector": sum(1 for _, route in routed if route.reason == "sector"),
                },
                "constituents_as_of": constituents_as_of.get(index_name),
                "constituents_available": len(constituents.get(index_name, [])) > 0,
                "top_drivers": drivers,
            }
        )

    return {
        "trade_date": trade_date.isoformat(),
        "generated_for_utc": report_at.isoformat(),
        "classifier": {"provider": provider, "version": version},
        "window": {
            "start_utc": coverage.requested_start.isoformat(),
            "end_utc": coverage.requested_end.isoformat(),
            "covered": coverage.covered,
            "min_published_utc": coverage.first.isoformat() if coverage.first else None,
            "max_published_utc": coverage.last.isoformat() if coverage.last else None,
            "pages": coverage.pages,
        },
        "counts": {
            "seen": counts["seen"],
            "suppressed": counts["suppressed"],
            "scored": counts["scored"],
            "unresolved": counts["unresolved"],
            "metadata_calls": counts.get("metadata_calls", 0),
        },
        "indices": indices,
        "warnings": sorted(warnings),
    }


def render_markdown(report: dict[str, Any]) -> str:
    """The same data as the JSON, for a human at 09:00."""
    window = report["window"]
    counts = report["counts"]
    lines = [
        f"# Pre-market report, {report['trade_date']}",
        "",
        (
            f"Window {window['start_utc']} to {window['end_utc']}"
            f" ({'covered' if window['covered'] else 'NOT COVERED'})"
        ),
        (
            f"Stories seen {counts['seen']}, suppressed {counts['suppressed']}, "
            f"scored {counts['scored']}, unresolved {counts['unresolved']}"
        ),
        f"Classifier {report['classifier']['provider']} {report['classifier']['version']}",
        "",
    ]
    for index in report["indices"]:
        lines.append(f"## {index['name']}")
        if not index["constituents_available"]:
            lines.append("No constituents available: nothing can be routed to this index.")
            lines.append(f"story_count {index['story_count']}, thin evidence "
                         f"{str(index['thin_evidence']).lower()}")
            lines.append("")
            continue
        lines.append(
            f"story_count {index['story_count']}, weighted net sentiment "
            f"{index['weighted_net_sentiment']:+.2f}, "
            f"routing entity {index['routing']['entity']} / sector {index['routing']['sector']}"
        )
        if index["thin_evidence"]:
            lines.append(
                f"Thin evidence (story_count < {THIN_EVIDENCE_THRESHOLD}): "
                "the weighted net sentiment is not a signal."
            )
        if index["top_drivers"]:
            lines.append("")
            lines.append("| entity | reason | dir | weight | headline |")
            lines.append("|---|---|---|---|---|")
            for driver in index["top_drivers"]:
                headline = driver["headline"].replace("|", "/")
                lines.append(
                    f"| {driver['entity']} | {driver['reason']} | {driver['direction']:+d} "
                    f"| {driver['weight']:.2f} | {headline} |"
                )
        lines.append("")
    if report["warnings"]:
        lines.append("## Warnings")
        for warning in report["warnings"]:
            lines.append(f"- {warning}")
        lines.append("")
    return "\n".join(lines)


def write_report(report: dict[str, Any], out_dir: Path) -> tuple[Path, Path]:
    """Write the JSON and the markdown. Same data, two views."""
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = f"premarket_{report['trade_date']}"
    json_path = out_dir / f"{stem}.json"
    md_path = out_dir / f"{stem}.md"
    json_path.write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    md_path.write_text(render_markdown(report), encoding="utf-8")
    return json_path, md_path


def run_premarket(
    trade_date: date,
    config: Any,
    ld: Any,
    db: Database,
    out_dir: Path,
    limiter: RateLimiter | None = None,
    replay: bool = False,
) -> dict[str, Any]:
    """Run the whole pipeline for one trade date and write the report."""
    limiter = limiter or RateLimiter()
    started = now_utc()
    run_id = db.start_run(trade_date.isoformat(), started)
    report_at = market_instant(trade_date, "report", config.market)
    window_start, window_end = overnight_window(trade_date, config.market)
    warnings: list[str] = []

    if config.routing.sector_enabled:
        raise NotImplementedError(
            "sector routing needs a B: code to TRBC mapping, which does not exist; "
            "see PROJECT_STATE.md. Set routing.sector_enabled = false."
        )

    as_of = trade_date.isoformat()
    if db.constituents_as_of("nifty") != as_of:
        refresh_constituents(ld, db, as_of, limiter)
    constituents = load_constituents(db)
    constituents_as_of = {name: db.constituents_as_of(name) for name in INDEX_ORDER}

    for name in INDEX_ORDER:
        if not constituents.get(name):
            warnings.append(
                f"{name}: no constituents available, nothing can be routed to this index"
            )
    if not config.routing.sector_enabled:
        warnings.append(
            "sector routing disabled: news carries B: codes, the vendor returns TRBC "
            "industry names, and no field maps one to the other"
        )

    if replay:
        # Determinism is a property of the pipeline given fixed input. The live
        # vendor is not fixed: identical requests for a past window returned 283,
        # 284 and 283 stories. Replay reads what is already stored, so a re-run
        # tests this code and nothing else.
        rows = db.news_in_window(window_start, window_end)
        stories = [
            Story(
                story_id=row["story_id"],
                published_at=datetime.fromisoformat(row["published_at_utc"]),
                source_code=row["source_code"],
                headline=row["headline"],
            )
            for row in rows
        ]
        coverage = Coverage(
            requested_start=window_start,
            requested_end=window_end,
            covered=True,
            pages=0,
            rows=len(stories),
            first=stories[0].published_at if stories else None,
            last=stories[-1].published_at if stories else None,
        )
        warnings.append("replayed from stored news_items: the vendor was not queried")
    else:
        stories, coverage = fetch_window(
            ld, config.news.query_base, window_start, window_end, limiter
        )
    if not coverage.covered:
        warnings.append(
            f"window not covered: stopped at {coverage.last} before {coverage.requested_end}"
        )
    if coverage.duplicate_rows:
        warnings.append(
            f"{coverage.duplicate_rows} overlapping rows from page boundaries, collapsed by story id"
        )

    reuters = [story for story in stories if is_reuters(story)]
    dropped = len(stories) - len(reuters)
    if dropped:
        warnings.append(f"{dropped} stories dropped before metadata: source is not Reuters")
    ingested_at = now_utc()
    for story in reuters:
        db.upsert_news_item(
            story.story_id, story.published_at, story.source_code, story.headline, ingested_at
        )

    codes: dict[str, set[str]] = {}
    unresolved = 0
    metadata_calls = 0
    cache_hits = 0
    for story in reuters:
        cached = db.get_story_meta(story.story_id)
        if cached is not None:
            codes[story.story_id] = set(cached[0])
            cache_hits += 1
            continue
        # Page overlaps were collapsed in fetch_window, before this loop and
        # therefore before any call reaches the vendor. One call here is one
        # unique Reuters story that had no cached metadata.
        metadata_calls += 1
        try:
            subject_codes, permids = fetch_metadata(ld, story.story_id, limiter)
        except Exception as exc:  # noqa: BLE001 - one bad story is not a failed run
            log.warning("premarket.metadata_failed", story_id=story.story_id, error=str(exc))
            unresolved += 1
            continue
        if not subject_codes:
            unresolved += 1
            continue
        db.save_story_meta(story.story_id, subject_codes, permids, now_utc())
        codes[story.story_id] = set(subject_codes)

    log.info(
        "premarket.metadata_calls",
        calls=metadata_calls,
        cache_hits=cache_hits,
        reuters_stories=len(reuters),
        raw_rows=coverage.rows + coverage.duplicate_rows,
        duplicate_rows=coverage.duplicate_rows,
    )
    resolvable = [story for story in reuters if story.story_id in codes]
    survivors, suppressions = dedupe(resolvable, codes)
    for suppression in suppressions:
        db.save_suppression(
            suppression.story_id,
            suppression.survivor_id,
            suppression.rule,
            suppression.similarity,
            now_utc(),
        )

    classifier = build_classifier(config.sentiment.provider)
    scorer = SentimentScorer(classifier, db)
    scored: list[ScoredStory] = []
    for story in survivors:
        direction, confidence, _ = scorer.score(story.story_id, story.headline, "", now_utc())
        routes = route_story(sorted(codes[story.story_id]), constituents)
        for route in routes:
            db.save_routing(
                story.story_id,
                route.index_name,
                route.reason,
                route.entity_ric,
                route.weight,
                now_utc(),
                route.reason_detail,
            )
        scored.append(ScoredStory(story, direction, confidence, tuple(routes)))

    report = build_report(
        trade_date=trade_date,
        report_at=report_at,
        coverage=coverage,
        scored=scored,
        counts={
            "seen": len(stories),
            "suppressed": len(suppressions),
            "scored": len(scored),
            "unresolved": unresolved,
            "metadata_calls": metadata_calls,
        },
        constituents=constituents,
        constituents_as_of=constituents_as_of,
        provider=config.sentiment.provider,
        version=classifier.version,
        warnings=warnings,
    )
    json_path, md_path = write_report(report, out_dir)
    db.finish_run(run_id, now_utc(), "ok")
    log.info(
        "premarket.built",
        trade_date=trade_date.isoformat(),
        json=str(json_path),
        md=str(md_path),
        scored=len(scored),
        suppressed=len(suppressions),
    )
    return report


def report_time_ist(trade_date: date, config: Any) -> str:
    """The IST label for the report instant, for logging."""
    return to_ist(market_instant(trade_date, "report", config.market)).strftime("%H:%M IST")
