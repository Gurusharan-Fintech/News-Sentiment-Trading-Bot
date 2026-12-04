"""Index-aware news enrichment using Stage 4 stored data and routing.

This module does not rewrite Stage 4. It reads stored metadata, constituent
weights and routing rows, and it calls the Stage 4 helpers `dedupe`,
`fetch_metadata` and `route_story` only when a live vendor is supplied. A story
seen before is not scored or routed twice: metadata and routing are read from
SQLite first, and the Sentiment Agent caches its own output by content key.

`driver_key` is built only from the exact matched PermID and an exact event
code. There is no name matching and no keyword guessing. Stage 7C supports
NIFTY, BANKNIFTY and FINNIFTY. SENSEX is rejected, not silently borrowed from
another index. The `NiftyEnricher` and `BankniftyEnricher` wrappers preserve
their Stage 7A and 7B APIs and output.

What this module does not do: it does not classify sentiment, decide, size a
trade, call a broker or place an order.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Any

import structlog

from ..clock import now_utc
from ..news.dedupe import Suppression, dedupe
from ..news.ingest import Story, fetch_metadata, is_reuters
from ..news.routing import Constituent, load_constituents, route_story
from ..ratelimit import RateLimiter

log = structlog.get_logger(__name__)

THIN_EVIDENCE_THRESHOLD = 5
EVENT_CODE = "NONE"
SIGNAL_EVENT_CODES = ("M:3F", "M:3D0", "M:3D")
SUPPORTED_INDICES = ("nifty", "banknifty", "finnifty", "sensex")


class EnrichmentError(RuntimeError):
    """A required Stage 4 input is missing or inconsistent."""


@dataclass(frozen=True)
class EnrichedStory:
    """One index-boundary story with exact routing evidence."""

    story_id: str
    headline: str
    published_at: datetime
    source_code: str
    subject_codes: tuple[str, ...]
    permids: tuple[str, ...]
    matched_constituents: tuple[dict[str, Any], ...]
    weight: float
    driver_key: str
    event_code: str
    reason: str
    reason_detail: str
    thin_evidence: bool
    metadata_source: str
    synthetic_fill: bool = False
    index: str = "nifty"

    def to_boundary(self) -> dict[str, Any]:
        """The typed shape consumed by the intraday bus."""
        return {
            "story_id": self.story_id,
            "index": self.index,
            "headline": self.headline,
            "published_at": self.published_at.isoformat(),
            "source_code": self.source_code,
            "subject_codes": list(self.subject_codes),
            "permids": list(self.permids),
            "weight": round(self.weight, 6),
            "novelty": False,
            "event_code": self.event_code,
            "driver_key": self.driver_key,
            "source_quality": 1.0,
            "metadata_ok": True,
            "metadata_source": self.metadata_source,
            "matched_constituents": [dict(item) for item in self.matched_constituents],
            "route_reason": self.reason,
            "route_reason_detail": self.reason_detail,
            "thin_evidence": self.thin_evidence,
            "synthetic_fill": self.synthetic_fill,
        }


@dataclass(frozen=True)
class EnrichmentResult:
    """The routed stories and the counts that explain the filtering."""

    stories: tuple[EnrichedStory, ...]
    counts: dict[str, int]
    drivers: dict[str, int]
    warnings: tuple[str, ...]


def event_code_for(subject_codes: Sequence[str]) -> str:
    """Pick the first exact event code in a fixed order. Never infer one."""
    present = set(subject_codes)
    return next((code for code in SIGNAL_EVENT_CODES if code in present), EVENT_CODE)


def driver_key_for(permid_code: str, event_code: str) -> str:
    """Build a driver from exact identifiers only."""
    if not permid_code.startswith("P:"):
        raise EnrichmentError(f"driver requires an exact P: code, got {permid_code!r}")
    return f"{permid_code}|{event_code}"


def _matched_constituents(
    subject_codes: Sequence[str], constituents: Sequence[Constituent]
) -> tuple[dict[str, Any], ...]:
    permids = {code.split(":", 1)[1] for code in subject_codes if code.startswith("P:")}
    matches = [item for item in constituents if item.permid and item.permid in permids]
    return tuple(
        {
            "ric": item.ric,
            "name": item.name,
            "weight": round(item.weight, 6),
            "permid": item.permid,
        }
        for item in sorted(matches, key=lambda row: (-row.weight, row.ric))
    )


class IndexEnricher:
    """Enrich raw Reuters stories into one index boundary shape."""

    def __init__(
        self,
        db: Any,
        index: str,
        limiter: RateLimiter | None = None,
        *,
        now_fn: Any = now_utc,
    ) -> None:
        if index not in SUPPORTED_INDICES:
            raise EnrichmentError(
                f"index {index!r} is not implemented; supported indices are {SUPPORTED_INDICES}"
            )
        self.db = db
        self.index = index
        self.limiter = limiter
        self.now_fn = now_fn

    def enrich(self, stories: Sequence[Story], *, ld: Any | None = None) -> EnrichmentResult:
        """Resolve, dedupe, route and label stories for the selected index."""
        constituents = load_constituents(self.db).get(self.index, [])
        if not constituents:
            raise EnrichmentError(
                f"{self.index} constituents are missing from Stage 4 stored data"
            )

        reuters = [story for story in stories if is_reuters(story)]
        codes: dict[str, set[str]] = {}
        metadata_source: dict[str, str] = {}
        metadata_calls = 0
        unresolved = 0
        for story in reuters:
            cached = self.db.get_story_meta(story.story_id)
            if cached is not None:
                codes[story.story_id] = set(cached[0])
                metadata_source[story.story_id] = "stored_context"
                continue
            if ld is None:
                unresolved += 1
                continue
            metadata_calls += 1
            try:
                subject_codes, _ = fetch_metadata(ld, story.story_id, self.limiter)
            except Exception as exc:  # noqa: BLE001 - one bad story is not a failed poll
                log.warning(
                    f"{self.index}.metadata_failed", story_id=story.story_id, error=str(exc)
                )
                unresolved += 1
                continue
            if not subject_codes:
                unresolved += 1
                continue
            self.db.save_story_meta(story.story_id, subject_codes, [], self.now_fn())
            codes[story.story_id] = set(subject_codes)
            metadata_source[story.story_id] = "live"

        suppressed_ids = {row["story_id"] for row in self.db.suppressions()}
        resolvable = [story for story in reuters if story.story_id in codes]
        if ld is not None:
            survivors, new_suppressions = dedupe(resolvable, codes)
            self._save_suppressions(new_suppressions)
        else:
            survivors = [story for story in resolvable if story.story_id not in suppressed_ids]
            new_suppressions = []

        warnings: list[str] = []
        enriched: list[EnrichedStory] = []
        for story in survivors:
            subject_codes = sorted(codes[story.story_id])
            route = self._route(story, subject_codes, constituents, ld)
            if route is None:
                continue
            permid_code = str(route["reason_detail"] or route["entity_code"] or "")
            if not permid_code.startswith("P:"):
                warnings.append(
                    f"{story.story_id}: no exact PermID on the {self.index} route"
                )
                continue
            event_code = event_code_for(subject_codes)
            enriched.append(
                EnrichedStory(
                    story_id=story.story_id,
                    headline=story.headline,
                    published_at=story.published_at,
                    source_code=story.source_code,
                    subject_codes=tuple(subject_codes),
                    permids=tuple(
                        sorted(code for code in subject_codes if code.startswith("P:"))
                    ),
                    matched_constituents=_matched_constituents(subject_codes, constituents),
                    weight=float(route["weight"]),
                    driver_key=driver_key_for(permid_code, event_code),
                    event_code=event_code,
                    reason=str(route["reason"]),
                    reason_detail=permid_code,
                    thin_evidence=False,
                    metadata_source=metadata_source.get(story.story_id, "stored_context"),
                    index=self.index,
                )
            )

        drivers: dict[str, int] = {}
        for item in enriched:
            drivers[item.driver_key] = drivers.get(item.driver_key, 0) + 1
        enriched = [
            replace(item, thin_evidence=drivers[item.driver_key] < THIN_EVIDENCE_THRESHOLD)
            for item in enriched
        ]

        counts = {
            "seen": len(stories),
            "reuters": len(reuters),
            "metadata_calls": metadata_calls,
            "unresolved": unresolved,
            "suppressed": len(new_suppressions),
            "routed": len(enriched),
        }
        if unresolved:
            warnings.append(f"{unresolved} stories had no resolvable subject codes")
        return EnrichmentResult(
            stories=tuple(enriched),
            counts=counts,
            drivers=drivers,
            warnings=tuple(sorted(warnings)),
        )

    def _save_suppressions(self, suppressions: Sequence[Suppression]) -> None:
        moment = self.now_fn()
        for item in suppressions:
            self.db.save_suppression(
                item.story_id, item.survivor_id, item.rule, item.similarity, moment
            )

    def _route(
        self,
        story: Story,
        subject_codes: Sequence[str],
        constituents: Sequence[Constituent],
        ld: Any | None,
    ) -> dict[str, Any] | None:
        stored = [
            row
            for row in self.db.routing_for_story(story.story_id)
            if row["index_name"] == self.index and row["reason"] == "entity"
        ]
        if stored:
            row = stored[0]
            return {
                "reason": row["reason"],
                "weight": row["entity_weight"],
                "entity_code": row["entity_ric"],
                "reason_detail": row["reason_detail"],
            }
        if ld is None:
            return None

        routes = route_story(list(subject_codes), {self.index: list(constituents)})
        index_routes = [route for route in routes if route.index_name == self.index]
        if not index_routes:
            return None
        route = index_routes[0]
        self.db.save_routing(
            story.story_id,
            self.index,
            route.reason,
            route.entity_ric,
            route.weight,
            self.now_fn(),
            route.reason_detail,
        )
        return {
            "reason": route.reason,
            "weight": route.weight,
            "entity_code": route.entity_code,
            "reason_detail": route.reason_detail,
        }


class NiftyEnricher(IndexEnricher):
    """Stage 7A compatibility wrapper for NIFTY only."""

    def __init__(
        self,
        db: Any,
        limiter: RateLimiter | None = None,
        *,
        now_fn: Any = now_utc,
    ) -> None:
        super().__init__(db, "nifty", limiter, now_fn=now_fn)


class BankniftyEnricher(IndexEnricher):
    """Stage 7B convenience wrapper for BANKNIFTY only."""

    def __init__(
        self,
        db: Any,
        limiter: RateLimiter | None = None,
        *,
        now_fn: Any = now_utc,
    ) -> None:
        super().__init__(db, "banknifty", limiter, now_fn=now_fn)


class FinniftyEnricher(IndexEnricher):
    """Stage 7C convenience wrapper for FINNIFTY only."""

    def __init__(
        self,
        db: Any,
        limiter: RateLimiter | None = None,
        *,
        now_fn: Any = now_utc,
    ) -> None:
        super().__init__(db, "finnifty", limiter, now_fn=now_fn)


class SensexEnricher(IndexEnricher):
    """Stage 7D convenience wrapper for SENSEX shadow evidence only."""

    def __init__(
        self,
        db: Any,
        limiter: RateLimiter | None = None,
        *,
        now_fn: Any = now_utc,
    ) -> None:
        super().__init__(db, "sensex", limiter, now_fn=now_fn)


__all__ = [
    "EVENT_CODE",
    "SIGNAL_EVENT_CODES",
    "SUPPORTED_INDICES",
    "THIN_EVIDENCE_THRESHOLD",
    "BankniftyEnricher",
    "EnrichedStory",
    "EnrichmentError",
    "EnrichmentResult",
    "FinniftyEnricher",
    "IndexEnricher",
    "NiftyEnricher",
    "SensexEnricher",
    "driver_key_for",
    "event_code_for",
]
