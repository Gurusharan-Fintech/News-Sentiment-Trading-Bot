"""Sentiment: deterministic, cached, and honest about what it cannot do."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

from app.news.sentiment import (
    LexiconClassifier,
    LlmClassifier,
    SentimentScorer,
    build_classifier,
    cache_key,
)
from app.store import Database

NOW = datetime(2026, 12, 2, 3, 30, tzinfo=UTC)


def test_positive_headline_is_positive() -> None:
    direction, confidence = LexiconClassifier().classify("Banks surge as profits beat estimates")
    assert direction == 1
    assert confidence > 0


def test_negative_headline_is_negative() -> None:
    direction, _ = LexiconClassifier().classify("Shares plunge after fraud probe and downgrade")
    assert direction == -1


def test_neutral_headline_scores_zero_with_no_confidence() -> None:
    assert LexiconClassifier().classify("Board meeting scheduled for Thursday") == (0, 0.0)


def test_scoring_is_deterministic() -> None:
    classifier = LexiconClassifier()
    first = classifier.classify("Rupee falls to record low against dollar")
    second = classifier.classify("Rupee falls to record low against dollar")
    assert first == second


def test_version_is_stable_and_named() -> None:
    assert LexiconClassifier.version == "lexicon-1"


def test_cache_key_depends_on_version_and_text() -> None:
    base = cache_key("lexicon-1", "headline", "")
    assert base == cache_key("lexicon-1", "headline", "")
    assert base != cache_key("lexicon-2", "headline", "")
    assert base != cache_key("lexicon-1", "headline", "body")


def test_unknown_provider_raises() -> None:
    with pytest.raises(ValueError, match="unknown sentiment provider"):
        build_classifier("magic")


def test_llm_stub_raises_rather_than_pretending() -> None:
    with pytest.raises(NotImplementedError, match="provider"):
        LlmClassifier().classify("anything")


class CountingClassifier:
    version = "counting-1"

    def __init__(self) -> None:
        self.calls = 0

    def classify(self, headline: str, body_excerpt: str = "") -> tuple[int, float]:
        self.calls += 1
        return 1, 0.5


@pytest.fixture
def db(tmp_path: Path):
    database = Database(tmp_path / "s.db").connect()
    yield database
    database.close()


def test_scorer_calls_the_classifier_once_per_story(db: Database) -> None:
    classifier = CountingClassifier()
    scorer = SentimentScorer(classifier, db)
    scorer.score("S1", "Banks gain", "", NOW)
    scorer.score("S1", "Banks gain", "", NOW)
    assert classifier.calls == 1


def test_scorer_reports_a_cache_hit(db: Database) -> None:
    scorer = SentimentScorer(CountingClassifier(), db)
    _, _, cached_first = scorer.score("S1", "Banks gain", "", NOW)
    _, _, cached_second = scorer.score("S2", "Banks gain", "", NOW)
    assert cached_first is False
    assert cached_second is True


def test_two_identical_headlines_share_one_cache_entry(db: Database) -> None:
    scorer = SentimentScorer(CountingClassifier(), db)
    scorer.score("S1", "Banks gain", "", NOW)
    scorer.score("S2", "Banks gain", "", NOW)
    rows = db._rows("SELECT COUNT(*) AS n FROM sentiment_cache")
    assert rows[0]["n"] == 1
