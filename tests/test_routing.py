"""Routing: exact by PermID, loud on failure, and no collision between names.

The collision test is the one that matters. "HDFC Bank" and "HDFC Life" are both
NIFTY constituents and both start with HDFC. Because routing compares Open
PermIDs rather than strings, a story about HDFC Life cannot reach a bank index by
sharing a word.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.news.routing import (
    Constituent,
    RoutingError,
    required_column,
    resolve_permids,
    route_story,
)

HDFC_BANK = Constituent("HDBK.NS", "HDFC Bank", 11.39, permid="4295873232")
ICICI = Constituent("ICBK.NS", "ICICI Bank", 9.85, permid="4295873233")
HDFC_LIFE = Constituent("HDFL.NS", "HDFC Life Insurance", 1.2, permid="4295879999")
RELIANCE = Constituent("RELI.NS", "Reliance Industries", 7.58, permid="4295873234")

NIFTY = [HDFC_BANK, ICICI, RELIANCE, HDFC_LIFE]
BANKNIFTY = [HDFC_BANK, ICICI]


def test_entity_route_uses_the_constituent_weight() -> None:
    routes = route_story(["M:3F", "P:4295873232"], {"nifty": NIFTY})
    assert len(routes) == 1
    route = routes[0]
    assert route.index_name == "nifty"
    assert route.reason == "entity"
    assert route.entity_ric == "HDBK.NS"
    assert route.entity_code == "P:4295873232"
    assert route.reason_detail == "P:4295873232"
    assert route.weight == 11.39


def test_strongest_constituent_wins_when_several_match() -> None:
    routes = route_story(["P:4295873233", "P:4295873232"], {"nifty": NIFTY})
    assert routes[0].entity_ric == "HDBK.NS"
    assert routes[0].weight == 11.39


def test_a_story_can_route_to_more_than_one_index() -> None:
    routes = route_story(["P:4295873232"], {"nifty": NIFTY, "banknifty": BANKNIFTY})
    assert [route.index_name for route in routes] == ["banknifty", "nifty"]
    assert routes[0].weight == 11.39


def test_no_permids_is_no_route() -> None:
    assert route_story(["M:3F", "B:3010"], {"nifty": NIFTY}) == []


def test_empty_constituents_route_nothing() -> None:
    assert route_story(["P:4295873232"], {"banknifty": []}) == []


def test_sector_codes_alone_route_nothing() -> None:
    """Sector routing is disabled: a B: code must not produce a route."""
    assert route_story(["B:3010", "B:219"], {"nifty": NIFTY}) == []


def test_hdfc_life_does_not_collide_with_hdfc_bank() -> None:
    routes = route_story(["P:4295879999"], {"nifty": NIFTY, "banknifty": BANKNIFTY})
    assert [route.index_name for route in routes] == ["nifty"]
    assert routes[0].entity_ric == "HDFL.NS"


def test_constituent_without_a_permid_never_matches() -> None:
    blind = Constituent("X.NS", "X Ltd", 5.0, permid=None)
    assert route_story(["P:4295873232"], {"nifty": [blind]}) == []


# --- failures must be loud -------------------------------------------------


class _BoomConversion:
    class SymbolTypes:
        RIC = "RIC"
        OA_PERM_ID = "OA"

    class Definition:
        def __init__(self, **kwargs: object) -> None:
            pass

        def get_data(self) -> None:
            raise RuntimeError("Unable to resolve all requested fields")


class _GoodConversion:
    class SymbolTypes:
        RIC = "RIC"
        OA_PERM_ID = "OA"

    class Definition:
        def __init__(self, **kwargs: object) -> None:
            pass

        def get_data(self) -> object:
            frame = _FakeFrame(
                ["DocumentTitle", "IssuerOAPermID"],
                ["HDBK.NS", "ICBK.NS"],
                {"IssuerOAPermID": ["4295873232", "<NA>"]},
            )
            return SimpleNamespace(data=SimpleNamespace(df=frame))


class _FakeFrame:
    def __init__(self, columns: list[str], index: list[str], values: dict[str, list[object]]) -> None:
        self.columns = columns
        self.index = index
        self._values = values

    def __getitem__(self, key: str) -> list[object]:
        return self._values[key]


def test_a_failed_conversion_raises_rather_than_returning_nothing() -> None:
    ld = SimpleNamespace(content=SimpleNamespace(symbol_conversion=_BoomConversion()))
    with pytest.raises(RoutingError, match="symbol_conversion"):
        resolve_permids(ld, ["HDBK.NS"])


def test_missing_permids_are_dropped_from_the_map() -> None:
    ld = SimpleNamespace(content=SimpleNamespace(symbol_conversion=_GoodConversion()))
    assert resolve_permids(ld, ["HDBK.NS", "ICBK.NS"]) == {"HDBK.NS": "4295873232"}


def test_a_missing_column_raises_with_the_field_name() -> None:
    frame = _FakeFrame(["Instrument", "Something Else"], ["HDBK.NS"], {})
    with pytest.raises(RoutingError, match="TR.NotAField"):
        required_column(frame, "Company Common Name", "TR.NotAField")


def test_a_present_column_is_returned() -> None:
    frame = _FakeFrame(
        ["Company Common Name"], ["HDBK.NS"], {"Company Common Name": ["HDFC Bank"]}
    )
    assert required_column(frame, "Company Common Name", "TR.CommonName") == ["HDFC Bank"]
