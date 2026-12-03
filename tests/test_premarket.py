"""The report: byte-identical across runs, and honest about what it cannot route."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest

from app.news.ingest import Coverage, Story
from app.news.routing import Constituent, Route
from app.premarket import ScoredStory, build_report, render_markdown, write_report

TRADE_DATE = date(2026, 12, 2)
START = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)
END = datetime(2026, 12, 2, 3, 30, tzinfo=UTC)
REPORT_AT = datetime(2026, 12, 2, 3, 30, tzinfo=UTC)

NIFTY = [
    Constituent("HDBK.NS", "HDFC Bank", 11.39, permid="55837400214", sector="B:3010"),
    Constituent("ICBK.NS", "ICICI Bank", 9.85, permid="55837400215", sector="B:3010"),
]


def _story(story_id: str, headline: str, minutes: int) -> Story:
    return Story(story_id, START + timedelta(minutes=minutes), "NS:RTRS", headline)


def _scored() -> list[ScoredStory]:
    return [
        ScoredStory(
            _story("S1", "HDFC Bank beats estimates as profits surge", 30),
            1,
            0.5,
            (Route("nifty", "entity", 11.39, "HDBK.NS", "P:55837400214"),),
        ),
        ScoredStory(
            _story("S2", "ICICI Bank falls after downgrade", 60),
            -1,
            0.5,
            (Route("nifty", "entity", 9.85, "ICBK.NS", "P:55837400215"),),
        ),
    ]


def _coverage() -> Coverage:
    return Coverage(START, END, covered=True, pages=2, rows=2,
                    first=START + timedelta(minutes=30), last=START + timedelta(minutes=60))


def _build():
    return build_report(
        trade_date=TRADE_DATE,
        report_at=REPORT_AT,
        coverage=_coverage(),
        scored=_scored(),
        counts={"seen": 5, "suppressed": 2, "scored": 2, "unresolved": 1},
        constituents={"nifty": NIFTY, "banknifty": [], "finnifty": [], "sensex": []},
        constituents_as_of={"nifty": "2026-12-02", "banknifty": None,
                            "finnifty": None, "sensex": None},
        provider="lexicon",
        version="lexicon-1",
        warnings=["sensex: no constituents available, nothing can be routed to this index"],
    )


def test_two_runs_are_byte_identical(tmp_path: Path) -> None:
    first_json, first_md = write_report(_build(), tmp_path / "run1")
    second_json, second_md = write_report(_build(), tmp_path / "run2")
    assert first_json.read_bytes() == second_json.read_bytes()
    assert first_md.read_bytes() == second_md.read_bytes()


def test_report_carries_the_scheduled_instant_not_the_wall_clock() -> None:
    report = _build()
    assert report["generated_for_utc"] == "2026-12-02T03:30:00+00:00"


def test_window_reports_the_actual_min_and_max() -> None:
    window = _build()["window"]
    assert window["min_published_utc"] == "2026-12-01T10:30:00+00:00"
    assert window["max_published_utc"] == "2026-12-01T11:00:00+00:00"
    assert window["covered"] is True


def test_weighted_net_sentiment_is_the_weighted_average() -> None:
    nifty = next(item for item in _build()["indices"] if item["name"] == "nifty")
    # (1*0.5*11.39 + -1*0.5*9.85) / 21.24 * 100
    assert nifty["weighted_net_sentiment"] == pytest.approx(3.6252, abs=1e-4)
    assert nifty["stories"] == 2
    assert nifty["routing"] == {"entity": 2, "sector": 0}


def test_unresolved_is_counted_separately() -> None:
    counts = _build()["counts"]
    assert counts["unresolved"] == 1
    assert counts["scored"] == 2


def test_index_without_constituents_routes_nothing_and_says_so() -> None:
    sensex = next(item for item in _build()["indices"] if item["name"] == "sensex")
    assert sensex["constituents_available"] is False
    assert sensex["stories"] == 0
    assert sensex["top_drivers"] == []


def test_top_drivers_are_ordered_by_influence() -> None:
    drivers = next(item for item in _build()["indices"] if item["name"] == "nifty")["top_drivers"]
    assert [driver["entity"] for driver in drivers] == ["HDBK.NS", "ICBK.NS"]


def test_markdown_and_json_describe_the_same_report() -> None:
    report = _build()
    markdown = render_markdown(report)
    assert "Pre-market report, 2026-12-02" in markdown
    assert "HDFC Bank beats estimates" in markdown
    assert "No constituents available" in markdown
