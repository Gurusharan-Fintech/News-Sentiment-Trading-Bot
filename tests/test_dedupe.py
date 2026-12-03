"""Dedupe rules, one test per rule, plus the cases that must not suppress."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.news.dedupe import dedupe, normalise, similarity
from app.news.ingest import Story

BASE = datetime(2026, 12, 2, 1, 0, tzinfo=UTC)


def story(story_id: str, headline: str, minutes: int = 0, source: str = "NS:RTRS") -> Story:
    return Story(
        story_id=story_id,
        published_at=BASE + timedelta(minutes=minutes),
        source_code=source,
        headline=headline,
    )


def test_prefix_is_stripped_before_comparing() -> None:
    assert normalise("BRIEF-India stocks rise") == "india stocks rise"
    assert similarity("BRIEF-India stocks rise", "India stocks rise") > 0.95


def test_brief_twin_is_suppressed() -> None:
    stories = [
        story("S1", "India stocks rise as banks gain"),
        story("S2", "BRIEF-India stocks rise as banks gain", 2),
    ]
    survivors, suppressions = dedupe(stories, {"S1": {"M:3F"}, "S2": {"M:3F"}})
    assert [item.story_id for item in survivors] == ["S1"]
    assert suppressions[0].story_id == "S2"
    assert suppressions[0].survivor_id == "S1"
    assert suppressions[0].rule == "brief_twin"


def test_rpt_twin_is_suppressed() -> None:
    stories = [
        story("S1", "Rupee weakens against dollar"),
        story("S2", "RPT-Rupee weakens against dollar", 3),
    ]
    survivors, suppressions = dedupe(stories, {"S1": {"M:1"}, "S2": {"M:1"}})
    assert len(survivors) == 1
    assert suppressions[0].rule == "brief_twin"


CJK_CODES = {"M:3F", "A:C", "B:3010"}


def test_cjk_translation_is_suppressed() -> None:
    stories = [
        story("S1", "India stocks rise as banks gain"),
        story("S2", "印度股市上涨，银行股走高", 4),
    ]
    survivors, suppressions = dedupe(stories, {"S1": set(CJK_CODES), "S2": set(CJK_CODES)})
    assert len(survivors) == 1
    assert suppressions[0].rule == "cjk_translation"
    # The recorded figure is code-set overlap, not headline ratio: across scripts
    # a headline ratio is meaningless.
    assert suppressions[0].similarity == 1.0


def test_cjk_with_different_codes_is_not_suppressed() -> None:
    stories = [
        story("S1", "India stocks rise as banks gain"),
        story("S2", "印度股市上涨，银行股走高", 4),
    ]
    survivors, _ = dedupe(stories, {"S1": set(CJK_CODES), "S2": {"M:9Z", "A:C", "B:3010"}})
    assert len(survivors) == 2


def test_cjk_with_too_few_codes_is_not_suppressed() -> None:
    """A generic single code must not pair two unrelated stories."""
    stories = [
        story("S1", "India stocks rise as banks gain"),
        story("S2", "印度股市上涨，银行股走高", 4),
    ]
    survivors, _ = dedupe(stories, {"S1": {"M:3F"}, "S2": {"M:3F"}})
    assert len(survivors) == 2


def test_near_duplicate_inside_fifteen_minutes_is_suppressed() -> None:
    stories = [
        story("S1", "Reliance reports record quarterly profit"),
        story("S2", "Reliance reports record quarterly profits", 10),
    ]
    survivors, suppressions = dedupe(stories, {"S1": {"P:1"}, "S2": {"P:1"}})
    assert len(survivors) == 1
    assert suppressions[0].rule == "near_duplicate"


def test_near_duplicate_outside_fifteen_minutes_survives() -> None:
    stories = [
        story("S1", "Reliance reports record quarterly profit"),
        story("S2", "Reliance reports record quarterly profits", 20),
    ]
    survivors, suppressions = dedupe(stories, {"S1": {"P:1"}, "S2": {"P:1"}})
    assert len(survivors) == 2
    assert suppressions == []


def test_different_stories_are_both_kept() -> None:
    stories = [
        story("S1", "India stocks rise as banks gain"),
        story("S2", "Oil refiners cut output after fire"),
    ]
    survivors, suppressions = dedupe(stories, {"S1": {"M:3F"}, "S2": {"M:3D"}})
    assert len(survivors) == 2
    assert suppressions == []


def test_earliest_story_survives() -> None:
    stories = [
        story("S1", "BRIEF-Banks gain on rate hopes", 5),
        story("S2", "Banks gain on rate hopes", 0),
    ]
    survivors, suppressions = dedupe(
        [stories[1], stories[0]], {"S1": {"M:3F"}, "S2": {"M:3F"}}
    )
    assert survivors[0].story_id == "S2"
    assert suppressions[0].survivor_id == "S2"
