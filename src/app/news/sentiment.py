"""Turn a headline into a direction and a confidence.

The shipped classifier is a lexicon, and it is crude on purpose. It counts
financial words with an obvious sign and divides the difference by the total.
It cannot read negation, it cannot read context, and it will be wrong often. Its
job in Stage 4 is to be deterministic and cheap so that the plumbing around it
can be proven: the gate is reproducibility, not accuracy. Tuning it now would
make the gate untestable.

A model-based classifier is where this ends up (AGENT-ARCHITECTURE.md section 3:
one model call per story, nothing else calls a model). It is not written in this
stage. `LlmClassifier` is a typed stub that raises, so nothing can accidentally
depend on it.

Every result is cached by sha256 of the classifier version, the headline and the
excerpt. A re-run of the same day therefore recomputes nothing and cannot drift.

What this module does not do: it does not route, aggregate or decide.
"""

from __future__ import annotations

import hashlib
import re
from datetime import datetime
from typing import Any, Protocol

import structlog

log = structlog.get_logger(__name__)

WORD = re.compile(r"[a-z']+")

POSITIVE = frozenset(
    {
        "beat", "beats", "boost", "boosts", "climb", "climbs", "expand", "expands",
        "expansion", "gain", "gains", "grow", "grows", "growth", "jump", "jumps",
        "profit", "profits", "rally", "rallies", "rebound", "rebounds", "record",
        "rise", "rises", "rose", "soar", "soars", "strong", "stronger", "surge",
        "surges", "upbeat", "upgrade", "upgraded", "wins", "won", "approves",
        "approved", "buyback", "dividend", "exceeds", "outperform", "higher",
        "improve", "improves", "improved", "recovery", "recovers", "tops",
    }
)

NEGATIVE = frozenset(
    {
        "cut", "cuts", "decline", "declines", "default", "defaults", "deficit",
        "delay", "delays", "downgrade", "downgraded", "drop", "drops", "fall",
        "falls", "fell", "fraud", "halt", "halts", "lawsuit", "layoff", "layoffs",
        "loss", "losses", "lower", "miss", "misses", "penalty", "plunge",
        "plunges", "probe", "recall", "resign", "resigns", "slump", "slumps",
        "strike", "tumble", "tumbles", "warning", "warns", "weak", "weaker",
        "writedown", "downturn", "slowing", "shrink", "shrinks", "sinks",
    }
)


class Classifier(Protocol):
    """Direction in {-1, 0, 1} and confidence in [0, 1]."""

    version: str

    def classify(self, headline: str, body_excerpt: str = "") -> tuple[int, float]: ...


def _tokens(text: str) -> list[str]:
    return WORD.findall(text.lower())


class LexiconClassifier:
    """Deterministic word counting. Crude, and honest about it."""

    version = "lexicon-1"

    def classify(self, headline: str, body_excerpt: str = "") -> tuple[int, float]:
        tokens = _tokens(headline) + _tokens(body_excerpt)
        positive = sum(1 for token in tokens if token in POSITIVE)
        negative = sum(1 for token in tokens if token in NEGATIVE)
        total = positive + negative
        if total == 0:
            return 0, 0.0
        net = positive - negative
        direction = (net > 0) - (net < 0)
        confidence = round(abs(net) / total, 4)
        return int(direction), confidence


class LlmClassifier:
    """Not implemented. Names what it needs so the next stage cannot guess.

    To build it: a provider client and key, a model name, a prompt that returns a
    signed direction and a confidence, a timeout, a retry policy, and a cost
    ceiling per day. Until those exist this raises rather than pretending.
    """

    version = "llm-unbuilt"

    def classify(self, headline: str, body_excerpt: str = "") -> tuple[int, float]:
        raise NotImplementedError(
            "LlmClassifier needs a provider, key, model name, prompt, timeout and "
            "daily call cap. Stage 4 ships the lexicon only."
        )


def build_classifier(provider: str) -> Classifier:
    """Return the configured classifier. Unknown providers are an error, not a default."""
    if provider == "lexicon":
        return LexiconClassifier()
    if provider == "llm":
        return LlmClassifier()
    raise ValueError(f"unknown sentiment provider {provider!r}; expected 'lexicon' or 'llm'")


def cache_key(version: str, headline: str, body_excerpt: str = "") -> str:
    """Content hash. Same text and same classifier version gives the same key."""
    payload = f"{version}\x1f{headline}\x1f{body_excerpt}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class SentimentScorer:
    """Classifier plus the content-hash cache. One call per story, never per index."""

    def __init__(self, classifier: Classifier, db: Any) -> None:
        self.classifier = classifier
        self.db = db

    def score(
        self, story_id: str, headline: str, body_excerpt: str, now: datetime
    ) -> tuple[int, float, bool]:
        """Return (direction, confidence, was_cached)."""
        key = cache_key(self.classifier.version, headline, body_excerpt)
        cached = self.db.get_cached_sentiment(key)
        if cached is not None:
            direction, confidence = cached
            self.db.save_sentiment(
                story_id, direction, confidence, self.classifier.version, now
            )
            return direction, confidence, True

        direction, confidence = self.classifier.classify(headline, body_excerpt)
        self.db.save_cached_sentiment(key, direction, confidence, self.classifier.version, now)
        self.db.save_sentiment(story_id, direction, confidence, self.classifier.version, now)
        log.info(
            "sentiment.scored",
            story_id=story_id,
            direction=direction,
            confidence=confidence,
            version=self.classifier.version,
        )
        return direction, confidence, False
