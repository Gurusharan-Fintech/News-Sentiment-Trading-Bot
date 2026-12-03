"""Routing: entity beats sector, sector weight is the sum, and no match is no route."""

from __future__ import annotations

from app.news.routing import Constituent, route_story, sector_weights

HDFC = Constituent("HDBK.NS", "HDFC Bank", 11.39, permid="55837400214", sector="B:3010")
ICICI = Constituent("ICBK.NS", "ICICI Bank", 9.85, permid="55837400215", sector="B:3010")
RELIANCE = Constituent("RELI.NS", "Reliance", 7.58, permid="55837400216", sector="B:2010")

NIFTY = [HDFC, ICICI, RELIANCE]


def test_entity_route_uses_the_constituent_weight() -> None:
    routes = route_story(["M:3F", "P:55837400214"], {"nifty": NIFTY})
    assert len(routes) == 1
    route = routes[0]
    assert route.index_name == "nifty"
    assert route.reason == "entity"
    assert route.entity_ric == "HDBK.NS"
    assert route.entity_code == "P:55837400214"
    assert route.weight == 11.39


def test_strongest_entity_wins_when_several_match() -> None:
    routes = route_story(["P:55837400215", "P:55837400214"], {"nifty": NIFTY})
    assert routes[0].entity_ric == "HDBK.NS"
    assert routes[0].weight == 11.39


def test_entity_beats_sector() -> None:
    routes = route_story(["B:3010", "P:55837400216"], {"nifty": NIFTY})
    assert routes[0].reason == "entity"
    assert routes[0].entity_ric == "RELI.NS"


def test_sector_route_sums_the_sector() -> None:
    routes = route_story(["B:3010"], {"nifty": NIFTY})
    assert routes[0].reason == "sector"
    assert routes[0].entity_code == "B:3010"
    assert routes[0].weight == 21.24  # HDFC 11.39 + ICICI 9.85


def test_no_match_is_no_route() -> None:
    assert route_story(["M:3F"], {"nifty": NIFTY}) == []


def test_empty_constituents_route_nothing() -> None:
    assert route_story(["P:55837400214", "B:3010"], {"sensex": []}) == []


def test_a_story_can_route_to_more_than_one_index() -> None:
    bank = Constituent("BANK.NS", "A bank", 40.0, permid="55837400214", sector="B:3010")
    routes = route_story(["P:55837400214"], {"nifty": NIFTY, "banknifty": [bank]})
    assert [route.index_name for route in routes] == ["banknifty", "nifty"]
    assert routes[0].weight == 40.0


def test_sector_weights_ignore_constituents_without_a_sector() -> None:
    totals = sector_weights([HDFC, Constituent("X.NS", "X", 5.0)])
    assert totals == {"B:3010": 11.39}
