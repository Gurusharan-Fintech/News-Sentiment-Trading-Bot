"""Route a story to an index, and say why.

Entity routing is exact. A `P:` code on a story is an Open PermID, and a
constituent's IssuerOAPermID comes from `content.symbol_conversion`. Those two
are the same identifier family. The 11-digit PermIDs returned by
`discovery.search` are not, and `TR.PermID` does not exist as a field at all.
That mismatch is what made an earlier version of this module produce nothing
while appearing to work.

Sector routing is not implemented. News carries `B:` codes such as `B:219`; the
vendor returns TRBC industry names such as "Chemicals". No field returns the
news-style code, so a name-to-code comparison can never match, and inventing a
mapping would be worse than not routing. `routing.sector_enabled` is false, and
setting it true raises rather than quietly routing nothing.

Nothing here swallows a vendor failure. A field or conversion that cannot be
fetched raises with the name of what failed, because the previous version's
silent `None` cost a stage of verification.

What this module does not do: it does not score, store or fetch news.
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


class RoutingError(RuntimeError):
    """A field or conversion needed for routing could not be fetched."""


@dataclass(frozen=True)
class Constituent:
    ric: str
    name: str
    weight: float
    permid: str | None = None
    source: str = "discovery"


@dataclass(frozen=True)
class Route:
    index_name: str
    reason: str
    weight: float
    entity_ric: str | None = None
    entity_code: str | None = None
    reason_detail: str = ""


def route_story(
    subject_codes: list[str], constituents_by_index: dict[str, list[Constituent]]
) -> list[Route]:
    """Return one route per index the story touches, strongest match only.

    A story naming three banks is not counted three times: the heaviest matching
    constituent wins, because that is the name the story is most about.
    """
    permids = {code.split(":", 1)[1] for code in subject_codes if code.startswith("P:")}
    routes: list[Route] = []

    for index_name in sorted(constituents_by_index):
        constituents = constituents_by_index[index_name]
        if not constituents:
            continue

        matches = [
            constituent
            for constituent in constituents
            if constituent.permid and constituent.permid in permids
        ]
        if matches:
            best = max(matches, key=lambda item: (item.weight, item.ric))
            routes.append(
                Route(
                    index_name=index_name,
                    reason="entity",
                    weight=round(best.weight, 4),
                    entity_ric=best.ric,
                    entity_code=f"P:{best.permid}",
                    reason_detail=f"P:{best.permid}",
                )
            )

    return routes


def resolve_permids(
    ld: Any, rics: list[str], limiter: RateLimiter | None = None
) -> dict[str, str]:
    """Map RIC to IssuerOAPermID. Raises RoutingError if the conversion fails.

    A constituent without a PermID is reported at ERROR with its RIC, because a
    silent gap here is a story that never routes.
    """
    if limiter is not None:
        limiter.acquire()
    conversion = ld.content.symbol_conversion
    try:
        definition = conversion.Definition(
            symbols=rics,
            from_symbol_type=conversion.SymbolTypes.RIC,
            to_symbol_types=[conversion.SymbolTypes.OA_PERM_ID],
        )
        frame = definition.get_data().data.df
    except Exception as exc:
        raise RoutingError(f"symbol_conversion RIC->OA_PERM_ID failed: {exc}") from exc

    column = next((name for name in frame.columns if str(name).lower().endswith("permid")), None)
    if column is None:
        raise RoutingError(
            f"symbol_conversion returned no PermID column; columns were {list(frame.columns)}"
        )

    mapping: dict[str, str] = {}
    missing: list[str] = []
    for symbol, value in zip(frame.index, frame[column], strict=False):
        text = str(value)
        if text in ("<NA>", "None", "nan", ""):
            missing.append(str(symbol))
        else:
            mapping[str(symbol)] = text
    if missing:
        log.error("routing.permid_missing", count=len(missing), rics=missing[:10])
    return mapping


def required_column(frame: Any, prefix: str, field: str) -> list[Any]:
    """Fetch a column by prefix, or raise naming the field that failed.

    This is the opposite of the silent lookup that broke Stage 4: a field the
    vendor will not return is an error, not an empty column.
    """
    for name in frame.columns:
        if str(name).lower().startswith(prefix.lower()):
            return list(frame[name])
    raise RoutingError(
        f"field {field} returned no column starting {prefix!r}; got {list(frame.columns)}"
    )


def refresh_constituents(
    ld: Any, db: Any, as_of: str, limiter: RateLimiter | None = None
) -> dict[str, int]:
    """Rebuild the constituent cache for the three NSE indices.

    Three calls per index: the chain, prices and names, and the PermID
    conversion. Everything fetched is required, so a vendor refusal raises rather
    than caching a table full of nulls.
    """
    written: dict[str, int] = {}
    for index_name, chain in NSE_CHAINS.items():
        if limiter is not None:
            limiter.acquire()
        try:
            rics = list(ld.discovery.Chain(chain).constituents)
        except Exception as exc:
            raise RoutingError(f"chain {chain} failed for {index_name}: {exc}") from exc

        if limiter is not None:
            limiter.acquire()
        prices = ld.get_data(rics, fields=["TR.CommonName", "TR.PriceClose", "TR.FreeFloat"])
        names = required_column(prices, "Company Common Name", "TR.CommonName")
        closes = required_column(prices, "Price Close", "TR.PriceClose")
        floats = required_column(prices, "Free Float", "TR.FreeFloat")

        permids = resolve_permids(ld, rics, limiter)

        ffmc = [
            (close or 0.0) * (free_float or 0.0)
            for close, free_float in zip(closes, floats, strict=False)
        ]
        total = sum(ffmc)
        rows = [
            (
                ric,
                str(names[position]),
                round((ffmc[position] / total * 100) if total else 0.0, 6),
                permids.get(ric),
            )
            for position, ric in enumerate(rics)
        ]

        written[index_name] = db.replace_constituents(index_name, rows, as_of, "discovery")
        log.info(
            "routing.constituents",
            index=index_name,
            count=written[index_name],
            with_permid=sum(1 for row in rows if row[3]),
            as_of=as_of,
        )

    return written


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
                source=row["source"],
            )
            for row in rows
        ]
    return table
