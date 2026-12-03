"""Route a story to an index, and say why.

Two ways in, and the reason is recorded with the route:

  entity  a `P:` PermID on the story belongs to a constituent of that index.
          The weight is that constituent's weight, because the story is about
          that company.
  sector  a `B:` TRBC sector code matches the index's sector composition.
          The weight is the summed weight of that sector inside the index,
          because the story moves the whole sector rather than one name.

Entity beats sector when both fire: a story about HDFC Bank is more specific
than a story about banks. One route per (story, index), the strongest match,
so a story that names three constituents is not counted three times.

SENSEX has no constituent source. `0#.BSESN` returns NotEntitled (rules.md 3.8)
and no verified static list exists, so none is invented: SENSEX routes nothing
and the report says so.

What this module does not do: it does not score, store or fetch. It is a pure
function over codes and a constituent table.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import structlog

from ..ratelimit import RateLimiter

log = structlog.get_logger(__name__)

NSE_CHAINS = {
    "nifty": "0#.NSEI",
    "banknifty": "0#.NSEBANK",
    "finnifty": "0#.NIFTYFIN",
}


@dataclass(frozen=True)
class Constituent:
    ric: str
    name: str
    weight: float
    permid: str | None = None
    sector: str | None = None
    source: str = "discovery"


@dataclass(frozen=True)
class Route:
    index_name: str
    reason: str
    weight: float
    entity_ric: str | None = None
    entity_code: str | None = None


def sector_weights(constituents: list[Constituent]) -> dict[str, float]:
    """Sum of constituent weights per sector code."""
    totals: dict[str, float] = {}
    for constituent in constituents:
        if constituent.sector:
            totals[constituent.sector] = totals.get(constituent.sector, 0.0) + constituent.weight
    return totals


def route_story(
    subject_codes: list[str], constituents_by_index: dict[str, list[Constituent]]
) -> list[Route]:
    """Return one route per index the story touches, strongest match only."""
    permids = {code.split(":", 1)[1] for code in subject_codes if code.startswith("P:")}
    sectors = {code for code in subject_codes if code.startswith("B:")}
    routes: list[Route] = []

    for index_name in sorted(constituents_by_index):
        constituents = constituents_by_index[index_name]
        if not constituents:
            continue

        entity_matches = [
            constituent
            for constituent in constituents
            if constituent.permid and constituent.permid in permids
        ]
        if entity_matches:
            best = max(entity_matches, key=lambda item: (item.weight, item.ric))
            routes.append(
                Route(
                    index_name=index_name,
                    reason="entity",
                    weight=round(best.weight, 4),
                    entity_ric=best.ric,
                    entity_code=f"P:{best.permid}",
                )
            )
            continue

        totals = sector_weights(constituents)
        sector_matches = [(code, totals[code]) for code in sorted(sectors) if code in totals]
        if sector_matches:
            code, weight = max(sector_matches, key=lambda item: (item[1], item[0]))
            routes.append(
                Route(
                    index_name=index_name,
                    reason="sector",
                    weight=round(weight, 4),
                    entity_ric=None,
                    entity_code=code,
                )
            )

    return routes


def _column(frame: Any, prefix: str) -> list[Any] | None:
    for name in frame.columns:
        if str(name).lower().startswith(prefix.lower()):
            return list(frame[name])
    return None


def refresh_constituents(
    ld: Any, db: Any, as_of: str, limiter: RateLimiter | None = None
) -> dict[str, int]:
    """Rebuild the constituent cache for the three NSE indices.

    Three calls per index, not one per constituent: prices and names, then
    PermID, then sector. Each is attempted separately so a missing field costs
    that field rather than the whole refresh.
    """
    written: dict[str, int] = {}
    for index_name, chain in NSE_CHAINS.items():
        if limiter is not None:
            limiter.acquire()
        try:
            rics = list(ld.discovery.Chain(chain).constituents)
        except Exception as exc:  # noqa: BLE001 - reported, not hidden
            log.error("routing.chain_failed", index=index_name, chain=chain, error=str(exc))
            continue

        if limiter is not None:
            limiter.acquire()
        prices = ld.get_data(rics, fields=["TR.CommonName", "TR.PriceClose", "TR.FreeFloat"])
        names = _column(prices, "Company Common Name") or ["" for _ in rics]
        closes = _column(prices, "Price Close") or [None for _ in rics]
        floats = _column(prices, "Free Float") or [None for _ in rics]

        permids = _try_field(ld, rics, "TR.PermID", limiter)
        sectors = _try_field(ld, rics, "TR.TRBCIndustryGroup", limiter)

        rows: list[tuple[str, str, float, str | None, str | None]] = []
        ffmc = [
            (close or 0.0) * (free_float or 0.0)
            for close, free_float in zip(closes, floats, strict=False)
        ]
        total = sum(ffmc)
        for position, ric in enumerate(rics):
            weight = (ffmc[position] / total * 100) if total else 0.0
            rows.append(
                (
                    ric,
                    str(names[position]),
                    round(weight, 6),
                    permids[position] if permids else None,
                    sectors[position] if sectors else None,
                )
            )

        written[index_name] = db.replace_constituents(index_name, rows, as_of, "discovery")
        log.info("routing.constituents", index=index_name, count=written[index_name], as_of=as_of)

    return written


def _try_field(
    ld: Any, rics: list[str], field: str, limiter: RateLimiter | None
) -> list[str | None] | None:
    """Fetch one optional field, or None if the vendor will not give it.

    Exactly one field is requested, so the frame is [Instrument, <field>] and the
    last column is the answer whatever the vendor calls it.
    """
    if limiter is not None:
        limiter.acquire()
    try:
        frame = ld.get_data(rics, fields=[field])
    except Exception as exc:  # noqa: BLE001 - an optional field may not exist
        log.warning("routing.field_unavailable", field=field, error=str(exc))
        return None
    values = list(frame.iloc[:, -1])
    return [str(value) if value not in (None, "") else None for value in values]


def load_constituents(db: Any) -> dict[str, list[Constituent]]:
    """Read the cached constituents into routing form."""
    table: dict[str, list[Constituent]] = {}
    for index_name in ("nifty", "banknifty", "finnifty", "sensex"):
        rows = db.get_constituents(index_name)
        table[index_name] = [
            Constituent(
                ric=row["ric"],
                name=row["name"],
                weight=float(row["weight"]),
                permid=row["permid"],
                sector=row["sector"],
                source=row["source"],
            )
            for row in rows
        ]
    return table
