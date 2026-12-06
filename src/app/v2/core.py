"""V2 sentiment-only active path with four agents.

This module owns the V2 registry, the local deterministic analyzer, the three
index sentiment agents and the Main verification and execution agent. It reuses
Stage 4 exact PermID routing and the Stage 3 UTC clock. It has no network call,
model provider, analytical limits layer, exchange data component or order path.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import tomllib
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from ..clock import to_utc
from ..news.routing import Constituent, route_story

ACTIVE_AGENTS: tuple[str, ...] = (
    "nifty.sentiment",
    "banknifty.sentiment",
    "finnifty.sentiment",
    "main.verification_execution",
)
ACTIVE_INDEXES: tuple[str, ...] = ("nifty", "banknifty", "finnifty")
ANALYZER_VERSION = "v2-local-lexicon-1"
WINDOW_HOURS = 24

POSITIVE = frozenset(
    {
        "beat", "beats", "boost", "boosts", "climb", "climbs", "expand", "expands",
        "gain", "gains", "grow", "grows", "growth", "jump", "jumps", "profit",
        "profits", "rally", "rallies", "rebound", "rebounds", "rise", "rises",
        "rose", "soar", "soars", "strong", "stronger", "surge", "surges",
        "upgrade", "upgraded", "wins", "won", "approves", "approved", "dividend",
        "exceeds", "higher", "improve", "improves", "improved", "recovery",
        "recovers", "tops",
    }
)
NEGATIVE = frozenset(
    {
        "cut", "cuts", "decline", "declines", "default", "defaults", "deficit",
        "delay", "delays", "downgrade", "downgraded", "drop", "drops", "fall",
        "falls", "fell", "fraud", "halt", "halts", "lawsuit", "layoff", "layoffs",
        "loss", "losses", "lower", "miss", "misses", "penalty", "plunge",
        "plunges", "probe", "recall", "resign", "resigns", "slump", "slumps",
        "tumble", "tumbles", "warning", "warns", "weak", "weaker", "writedown",
        "downturn", "slowing", "shrink", "shrinks", "sinks",
    }
)
WORD = re.compile(r"[a-z']+")


def canonical(payload: Any) -> str:
    """Stable JSON for session storage and replay."""
    return json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False)


def content_id(payload: Any) -> str:
    return hashlib.sha256(canonical(payload).encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class V2Config:
    """Parsed config/v2.toml. Only three active indexes are accepted."""

    constituents: dict[str, tuple[Constituent, ...]]
    min_stories: int
    min_abs_score: float
    capital_inr: float
    max_capital_per_trade_pct: float
    daily_loss_stop_pct: float
    max_open_positions: int
    no_trade_after_hard_stop: bool
    config_sha256: str

    @property
    def max_capital_per_trade(self) -> float:
        return self.capital_inr * self.max_capital_per_trade_pct / 100.0


def load_v2_config(path: Path) -> V2Config:
    """Load and validate the active V2 config. Unknown indexes are rejected."""
    raw = path.read_bytes()
    data = tomllib.loads(raw.decode("utf-8"))
    indices = data.get("indices", {})
    if set(indices) != set(ACTIVE_INDEXES):
        raise ValueError("V2 config must contain exactly nifty, banknifty and finnifty")
    constituents: dict[str, tuple[Constituent, ...]] = {}
    for index in ACTIVE_INDEXES:
        rows = indices[index].get("constituents", [])
        if not rows:
            raise ValueError(f"{index} has no exact PermID constituents")
        constituents[index] = tuple(
            Constituent(
                ric=str(row["ric"]),
                name=str(row["name"]),
                weight=float(row["weight"]),
                permid=str(row["permid"]),
                source="v2_config",
            )
            for row in rows
        )
    rule = data["rule"]
    execution = data["execution"]
    return V2Config(
        constituents=constituents,
        min_stories=int(rule["min_stories"]),
        min_abs_score=float(rule["min_abs_score"]),
        capital_inr=float(execution["capital_inr"]),
        max_capital_per_trade_pct=float(execution["max_capital_per_trade_pct"]),
        daily_loss_stop_pct=float(execution["daily_loss_stop_pct"]),
        max_open_positions=int(execution["max_open_positions"]),
        no_trade_after_hard_stop=bool(execution["no_trade_after_hard_stop"]),
        config_sha256=hashlib.sha256(raw).hexdigest(),
    )


@dataclass(frozen=True)
class RoutedStoryInput:
    """One routed Reuters story with its boundary-time metadata."""

    story_id: str
    published_at_utc: str
    resolved_at_utc: str
    source_code: str
    headline: str
    subject_codes: tuple[str, ...]
    permids: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        value = asdict(self)
        value["subject_codes"] = list(self.subject_codes)
        value["permids"] = list(self.permids)
        return value


@dataclass(frozen=True)
class StorySentiment:
    story_id: str
    index: str
    permid: str
    direction: int
    confidence: float
    analyzer_version: str


@dataclass(frozen=True)
class IndexSummary:
    index: str
    story_count: int
    score: float
    direction: int
    proposal_allowed: bool
    reason_codes: tuple[str, ...]


@dataclass(frozen=True)
class VerificationResult:
    story_id: str
    accepted: bool
    reason_codes: tuple[str, ...]


@dataclass(frozen=True)
class ExecutionReport:
    client_order_id: str
    index: str
    direction: int
    story_count: int
    score: float
    capital_inr: float
    state: str
    reason_codes: tuple[str, ...]
    created_at_utc: str


@dataclass(frozen=True)
class LatencyRecord:
    stage: str
    started_at_utc: str
    ended_at_utc: str
    elapsed_ms: float


def _percentile(values: list[float], fraction: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    position = max(0, min(len(ordered) - 1, math.ceil(fraction * len(ordered)) - 1))
    return round(ordered[position], 3)


def _tokens(text: str) -> list[str]:
    return WORD.findall(text.lower())


class LocalSentimentAnalyzer:
    """Local deterministic lexicon. No model, network or provider call."""

    version = ANALYZER_VERSION

    def score(self, headline: str) -> tuple[int, float]:
        tokens = _tokens(headline)
        positive = sum(1 for token in tokens if token in POSITIVE)
        negative = sum(1 for token in tokens if token in NEGATIVE)
        total = positive + negative
        if total == 0:
            return 0, 0.0
        net = positive - negative
        return (net > 0) - (net < 0), round(abs(net) / total, 6)


class IndexSentimentAgent:
    """One index sentiment agent. It scores exact routed stories only."""

    def __init__(self, index: str, config: V2Config, analyzer: LocalSentimentAnalyzer) -> None:
        if index not in ACTIVE_INDEXES:
            raise ValueError(f"V2 has no active agent for {index!r}")
        self.index = index
        self.config = config
        self.analyzer = analyzer

    def score(self, story: RoutedStoryInput) -> StorySentiment | None:
        routes = route_story(list(story.subject_codes), {self.index: self.config.constituents[self.index]})
        exact = [
            route
            for route in routes
            if route.index_name == self.index
            and route.reason == "entity"
            and str(route.reason_detail or "").startswith("P:")
            and str(route.reason_detail or "")[2:] in story.permids
        ]
        if not exact:
            return None
        direction, confidence = self.analyzer.score(story.headline)
        return StorySentiment(
            story_id=story.story_id,
            index=self.index,
            permid=str(exact[0].reason_detail),
            direction=direction,
            confidence=confidence,
            analyzer_version=self.analyzer.version,
        )

    def summary(self, scored: list[StorySentiment]) -> IndexSummary:
        count = len({item.story_id for item in scored})
        if count == 0:
            return IndexSummary(self.index, 0, 0.0, 0, False, ("NO_ROUTED_STORIES",))
        score = round(sum(item.direction * item.confidence for item in scored) / count, 6)
        direction = (score > 0) - (score < 0)
        reasons: list[str] = []
        if count < self.config.min_stories:
            reasons.append("BELOW_MIN_STORIES")
        if abs(score) < self.config.min_abs_score:
            reasons.append("BELOW_MIN_SCORE")
        if direction == 0:
            reasons.append("NO_DIRECTION")
        return IndexSummary(self.index, count, score, direction, not reasons, tuple(reasons))


class MainAgent:
    """Main verification and deterministic dry-run execution agent."""

    def __init__(self, config: V2Config) -> None:
        self.config = config

    def verify_story(
        self, story: RoutedStoryInput, boundary: datetime, seen_ids: set[str]
    ) -> VerificationResult:
        reasons: list[str] = []
        if not story.source_code.endswith(":RTRS"):
            reasons.append("SOURCE_NOT_REUTERS")
        if story.story_id in seen_ids:
            reasons.append("DUPLICATE_STORY_ID")
        published = datetime.fromisoformat(story.published_at_utc)
        resolved = datetime.fromisoformat(story.resolved_at_utc)
        boundary = to_utc(boundary)
        if published.tzinfo is None or resolved.tzinfo is None:
            reasons.append("NAIVE_UTC")
        else:
            published = to_utc(published)
            resolved = to_utc(resolved)
            if not (boundary - timedelta(hours=WINDOW_HOURS) <= published < boundary):
                reasons.append("OUTSIDE_UTC_WINDOW")
            if resolved > boundary:
                reasons.append("METADATA_AFTER_BOUNDARY")
        permids = set(story.permids)
        if not any(code.startswith("P:") and code[2:] in permids for code in story.subject_codes):
            reasons.append("NO_EXACT_PERMID_CODE")
        if not reasons:
            seen_ids.add(story.story_id)
        return VerificationResult(story.story_id, not reasons, tuple(reasons))

    def verify_summary(self, summary: IndexSummary) -> VerificationResult:
        reasons = list(summary.reason_codes)
        if not summary.proposal_allowed:
            reasons.append("RULE_NOT_PASSED")
        return VerificationResult(f"summary:{summary.index}", not reasons, tuple(sorted(set(reasons))))

    def execute(
        self,
        summary: IndexSummary,
        *,
        hard_stop: bool,
        daily_loss_pct: float,
        open_positions: int,
        created_at: datetime,
    ) -> ExecutionReport:
        reasons: list[str] = []
        if hard_stop and self.config.no_trade_after_hard_stop:
            reasons.append("HARD_STOP")
        if daily_loss_pct >= self.config.daily_loss_stop_pct:
            reasons.append("DAILY_LOSS_STOP")
        if open_positions >= self.config.max_open_positions:
            reasons.append("MAX_OPEN_POSITIONS")
        state = "dry_run" if not reasons else "blocked"
        payload = {
            "index": summary.index,
            "direction": summary.direction,
            "story_count": summary.story_count,
            "score": summary.score,
            "boundary_rule": [self.config.min_stories, self.config.min_abs_score],
        }
        return ExecutionReport(
            client_order_id="v2-" + content_id(payload)[:20],
            index=summary.index,
            direction=summary.direction,
            story_count=summary.story_count,
            score=summary.score,
            capital_inr=round(min(self.config.max_capital_per_trade, self.config.capital_inr), 2),
            state=state,
            reason_codes=tuple(reasons),
            created_at_utc=to_utc(created_at).isoformat(),
        )


def build_registry(config: V2Config) -> dict[str, Any]:
    """Return exactly four active agents."""
    analyzer = LocalSentimentAnalyzer()
    registry: dict[str, Any] = {
        "nifty.sentiment": IndexSentimentAgent("nifty", config, analyzer),
        "banknifty.sentiment": IndexSentimentAgent("banknifty", config, analyzer),
        "finnifty.sentiment": IndexSentimentAgent("finnifty", config, analyzer),
        "main.verification_execution": MainAgent(config),
    }
    if tuple(registry) != ACTIVE_AGENTS:
        raise RuntimeError("V2 registry does not match the four-agent contract")
    return registry


def run_session(
    stories: list[RoutedStoryInput],
    config: V2Config,
    boundary: datetime,
    *,
    hard_stop: bool = False,
    daily_loss_pct: float = 0.0,
    open_positions: int = 0,
    now_fn: Callable[[], datetime] = datetime.now,
) -> dict[str, Any]:
    """Run one deterministic V2 session and return a replayable record."""
    boundary = to_utc(boundary)
    started = to_utc(now_fn())
    registry = build_registry(config)
    seen: set[str] = set()

    verification_rows: list[dict[str, Any]] = []
    verification_started = to_utc(now_fn())
    accepted: list[RoutedStoryInput] = []
    for story in stories:
        result = registry["main.verification_execution"].verify_story(story, boundary, seen)
        verification_rows.append({"story": story.to_dict(), "result": asdict(result)})
        if result.accepted:
            accepted.append(story)
    verification_ended = to_utc(now_fn())

    scoring_started = to_utc(now_fn())
    sentiments: list[StorySentiment] = []
    for story in accepted:
        for index in ACTIVE_INDEXES:
            scored = registry[f"{index}.sentiment"].score(story)
            if scored is not None:
                sentiments.append(scored)
    summaries = [
        registry[f"{index}.sentiment"].summary(
            [item for item in sentiments if item.index == index]
        )
        for index in ACTIVE_INDEXES
    ]
    scoring_ended = to_utc(now_fn())

    summary_rows: list[dict[str, Any]] = []
    executions: list[dict[str, Any]] = []
    for summary in summaries:
        verified = registry["main.verification_execution"].verify_summary(summary)
        summary_rows.append({"summary": asdict(summary), "result": asdict(verified)})
        if not verified.accepted:
            continue
        execution = registry["main.verification_execution"].execute(
            summary,
            hard_stop=hard_stop,
            daily_loss_pct=daily_loss_pct,
            open_positions=open_positions,
            created_at=to_utc(now_fn()),
        )
        executions.append(asdict(execution))

    finished = to_utc(now_fn())
    latency = [
        LatencyRecord("receipt", started.isoformat(), started.isoformat(), 0.0),
        LatencyRecord(
            "scoring", scoring_started.isoformat(), scoring_ended.isoformat(),
            round((scoring_ended - scoring_started).total_seconds() * 1000, 3),
        ),
        LatencyRecord(
            "verification", verification_started.isoformat(), verification_ended.isoformat(),
            round((verification_ended - verification_started).total_seconds() * 1000, 3),
        ),
        LatencyRecord(
            "dry_run_execution", verification_ended.isoformat(), finished.isoformat(),
            round((finished - verification_ended).total_seconds() * 1000, 3),
        ),
    ]
    latencies = [asdict(item) for item in latency]
    values = [item.elapsed_ms for item in latency]
    payload = {
        "branch": "v2_sentiment_only",
        "agent_registry": list(ACTIVE_AGENTS),
        "config_sha256": config.config_sha256,
        "boundary_utc": boundary.isoformat(),
        "input_stories": [story.to_dict() for story in stories],
        "verifications": verification_rows,
        "story_sentiments": [asdict(item) for item in sentiments],
        "index_summaries": summary_rows,
        "dry_run_executions": executions,
        "latency_records": latencies,
        "latency_p50_ms": _percentile(values, 0.5),
        "latency_p95_ms": _percentile(values, 0.95),
        "hard_stop": bool(hard_stop),
        "daily_loss_pct": daily_loss_pct,
        "open_positions": open_positions,
    }
    payload["session_id"] = content_id({key: value for key, value in payload.items() if key != "session_id"})[:20]
    return payload


__all__ = [
    "ACTIVE_AGENTS",
    "ACTIVE_INDEXES",
    "ANALYZER_VERSION",
    "ExecutionReport",
    "IndexSentimentAgent",
    "IndexSummary",
    "LatencyRecord",
    "LocalSentimentAnalyzer",
    "MainAgent",
    "RoutedStoryInput",
    "StorySentiment",
    "V2Config",
    "VerificationResult",
    "build_registry",
    "canonical",
    "content_id",
    "load_v2_config",
    "run_session",
]
