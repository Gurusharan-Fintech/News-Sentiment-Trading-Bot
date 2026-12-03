"""Sentiment classification and aggregation."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from app.agents.sentiment import SentimentAgent

NOW = datetime(2026, 12, 3, 8, 0, tzinfo=UTC)


class CountingClassifier:
    version = "counter-1"

    def __init__(self) -> None:
        self.calls = 0

    def classify(self, headline: str, body_excerpt: str = "") -> tuple[int, float]:
        self.calls += 1
        return (1, 0.75) if "beat" in headline.lower() else (-1, 0.5)


def _story() -> dict[str, Any]:
    return {
        "story_id": "S1",
        "index": "nifty",
        "headline": "Reliance beats estimates",
        "published_at": "2026-12-03T07:59:30+00:00",
        "source_code": "NS:RTRS",
        "subject_codes": ["P:4295873232", "M:3F"],
        "permids": ["P:4295873232"],
        "weight": 2.0,
        "novelty": False,
        "event_code": "M:3F",
        "driver_key": "reliance-profit",
    }


def test_sentiment_contract_and_cache(db: Any) -> None:
    classifier = CountingClassifier()
    agent = SentimentAgent("nifty.sentiment", classifier)
    kwargs = {"db": db, "session_id": "s-1", "sequence": 1, "now_fn": lambda: NOW}
    first, cached = agent.run({"story": _story()}, **kwargs)
    _second, cached_again = agent.run({"story": _story()}, **kwargs)

    assert cached is False and cached_again is True
    assert classifier.calls == 1
    assert first.story_id == "S1"
    assert first.direction == 1 and first.confidence == 0.75
    assert first.weight == 2.0
    assert first.entity_permids == ("P:4295873232",)
    assert first.model_version == "counter-1"
    assert first.created_at == NOW


def test_cluster_aggregation_is_deterministic(db: Any) -> None:
    agent = SentimentAgent("nifty.sentiment", CountingClassifier())
    signals = [
        {
            "story_id": f"S{i}",
            "direction": 1,
            "confidence": 0.5,
            "weight": 1.0,
            "novelty": False,
            "published_at": "2026-12-03T07:59:00+00:00",
        }
        for i in range(5)
    ]
    inputs = {
        "index": "nifty",
        "driver_key": "reliance-profit",
        "signals": signals,
        "as_of": "2026-12-03T08:00:30+00:00",
    }
    cluster, cached = agent.aggregate(
        inputs, db=db, session_id="s-2", sequence=1, now_fn=lambda: NOW
    )
    assert cached is False
    assert cluster.breadth == 5
    assert cluster.purity == 1.0
    assert cluster.intensity == 0.5
    assert cluster.centroid_age_s == 90.0
    assert cluster.supporting_story_ids == ("S0", "S1", "S2", "S3", "S4")
