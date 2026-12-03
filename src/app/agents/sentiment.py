"""The only agent allowed to classify a story.

Stage 5 pins the classifier to the deterministic cached lexicon from Stage 4.
One logical Sentiment Agent per index has two cached steps: classify a story
into `StorySentiment`, then aggregate direct signals into `ClusterSignal`. The
aggregation helper is internal to that agent, so the registry still has exactly
twenty-two logical agents.

What this module does not do: it does not decide, size or execute.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from ..clock import to_utc
from ..news.sentiment import Classifier
from .base import BaseAgent, ClusterSignal, StorySentiment


class SentimentAggregator(BaseAgent):
    """Internal cached step that aggregates signals. No classification here."""

    output_type = "ClusterSignal"

    def __init__(self, name: str) -> None:
        super().__init__(name, model_id="cluster-aggregate-1")

    @property
    def contract_class(self) -> type[ClusterSignal]:
        return ClusterSignal

    def compute(self, inputs: dict[str, Any], created_at: datetime) -> ClusterSignal:
        signals = list(inputs["signals"])
        as_of = to_utc(datetime.fromisoformat(str(inputs["as_of"])))
        total_weight = sum(float(item["weight"]) for item in signals)
        direct_weight = sum(
            float(item["weight"]) for item in signals if not bool(item["novelty"])
        )
        purity = round(direct_weight / total_weight, 4) if total_weight else 0.0
        net = sum(
            int(item["direction"]) * float(item["confidence"]) * float(item["weight"])
            for item in signals
        )
        intensity = round(abs(net) / total_weight, 4) if total_weight else 0.0
        published = [
            to_utc(datetime.fromisoformat(str(item["published_at"]))) for item in signals
        ]
        centroid_age_s = (
            round(sum((as_of - item).total_seconds() for item in published) / len(published), 3)
            if published
            else 0.0
        )
        return ClusterSignal(
            index=str(inputs["index"]),
            driver_key=str(inputs["driver_key"]),
            purity=purity,
            intensity=intensity,
            breadth=len(signals),
            supporting_story_ids=tuple(sorted(str(item["story_id"]) for item in signals)),
            centroid_age_s=max(0.0, centroid_age_s),
            created_at=created_at,
        )


class SentimentAgent(BaseAgent):
    """Classify one story. The only call site of `Classifier.classify`."""

    output_type = "StorySentiment"

    def __init__(self, name: str, classifier: Classifier) -> None:
        super().__init__(name, model_id=classifier.version)
        self.classifier = classifier
        self.aggregator = SentimentAggregator(f"{name}.cluster")

    @property
    def contract_class(self) -> type[StorySentiment]:
        return StorySentiment

    def compute(self, inputs: dict[str, Any], created_at: datetime) -> StorySentiment:
        story = inputs["story"]
        direction, confidence = self.classifier.classify(str(story["headline"]), "")
        permids = tuple(
            str(code) for code in story.get("permids", []) if str(code).startswith("P:")
        )
        return StorySentiment(
            story_id=str(story["story_id"]),
            index=str(story["index"]),
            direction=int(direction),
            confidence=float(confidence),
            weight=float(story.get("weight", 1.0)),
            source_type=str(story.get("source_code", "")),
            novelty=bool(story.get("novelty", False)),
            event_code=str(story.get("event_code", "")),
            entity_permids=permids,
            model_version=self.classifier.version,
            created_at=created_at,
        )

    def aggregate(
        self, inputs: dict[str, Any], **kwargs: Any
    ) -> tuple[ClusterSignal, bool]:
        """Run the internal cluster step with the same cache and latency rules."""
        return self.aggregator.run(inputs, **kwargs)


__all__ = ["SentimentAgent", "SentimentAggregator"]
