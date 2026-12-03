"""The store: schema, idempotency, and the round trips the pipeline depends on."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

from app.store import Database

NOW = datetime(2026, 12, 2, 3, 30, tzinfo=UTC)


@pytest.fixture
def db(tmp_path: Path):
    database = Database(tmp_path / "test.db").connect()
    yield database
    database.close()


def test_schema_is_applied_and_wal_is_on(db: Database) -> None:
    mode = db._rows("PRAGMA journal_mode")[0][0]
    assert mode.lower() == "wal"


def test_applying_the_schema_twice_is_a_no_op(db: Database) -> None:
    before = db.run_count()
    db.apply_schema()
    db.apply_schema()
    assert db.run_count() == before


def test_news_item_upsert_is_idempotent(db: Database) -> None:
    for _ in range(3):
        db.upsert_news_item("S1", NOW, "NS:RTRS", "Headline", NOW)
    assert db.news_count() == 1


def test_story_meta_round_trip(db: Database) -> None:
    db.save_story_meta("S1", ["M:3F", "P:55837400214"], ["55837400214"], NOW)
    codes, permids = db.get_story_meta("S1")
    assert codes == ["M:3F", "P:55837400214"]
    assert permids == ["55837400214"]


def test_unknown_story_meta_is_none(db: Database) -> None:
    assert db.get_story_meta("missing") is None


def test_constituents_replace_and_read(db: Database) -> None:
    db.replace_constituents(
        "nifty",
        [("HDBK.NS", "HDFC Bank", 11.39, "55837400214", "B:3010")],
        as_of="2026-12-02",
        source="discovery",
    )
    rows = db.get_constituents("nifty")
    assert len(rows) == 1
    assert rows[0]["permid"] == "55837400214"
    assert db.constituents_as_of("nifty") == "2026-12-02"
    assert db.constituent_sources("nifty") == "discovery"


def test_constituents_replace_does_not_accumulate(db: Database) -> None:
    db.replace_constituents("nifty", [("A.NS", "A", 50.0, None, None)], "2026-12-01", "discovery")
    db.replace_constituents("nifty", [("B.NS", "B", 100.0, None, None)], "2026-12-02", "discovery")
    assert [row["ric"] for row in db.get_constituents("nifty")] == ["B.NS"]


def test_suppression_is_recorded_once(db: Database) -> None:
    db.save_suppression("S2", "S1", "brief_twin", 0.94, NOW)
    db.save_suppression("S2", "S1", "brief_twin", 0.94, NOW)
    assert db.suppressed_count() == 1
    assert db.suppressions()[0]["survivor_id"] == "S1"


def test_sentiment_cache_round_trip(db: Database) -> None:
    assert db.get_cached_sentiment("abc") is None
    db.save_cached_sentiment("abc", -1, 0.5, "lexicon-1", NOW)
    assert db.get_cached_sentiment("abc") == (-1, 0.5)


def test_run_lifecycle(db: Database) -> None:
    run_id = db.start_run("2026-12-02", NOW)
    db.finish_run(run_id, NOW, "ok")
    assert db.run_count() == 1
