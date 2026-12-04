"""SENSEX shadow configuration, static constituents and chain provenance.

`config/indices.toml [indices.sensex]` is the source of truth. SENSEX remains
`tradable = false` and `shadow = true`. This module never activates it.

The 30 constituents come from the official BSE scrip-wise weightage page:
https://www.bseindia.com/sensex/Indices_ScripWeightage?iname=SENSEX&index_code=16
That page was verified as of 30 November 2026. RICs were resolved with LSEG
`discovery.search`, and the OA PermIDs used for news routing were resolved from
those RICs with `content.symbol_conversion`. No RIC, PermID or weight is
constructed here.

`0#.BSESN` is NotEntitled PE(9223), and the BSE options bhavcopy is an anti-bot
page. There is no live chain. Any SENSEX chain context is labelled
`unavailable`, and no trade proposal is built.

What this module does not do: it does not classify, approve, clear, place an
order or call a broker.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any

SENSEX_RIC = ".BSESN"
SENSEX_CHAIN = "0#.BSESN"
SENSEX_LOT = 20
SENSEX_WEEKLY = "Thursday"
CHAIN_SOURCE_LABEL = "unavailable"
EXPECTED_CONSTITUENTS = 30
STATIC_SOURCE = "bse_factsheet"


class SensexConfigError(ValueError):
    """SENSEX config does not match the verified shadow contract."""


@dataclass(frozen=True)
class SensexShadowDecision:
    """One explainable SENSEX shadow decision. It is not a trade proposal."""

    shadow_decision_id: str
    decision_id: str
    session_id: str
    driver_key: str
    event_code: str
    story_ids: tuple[str, ...]
    permids: tuple[str, ...]
    matched_constituents: tuple[dict[str, Any], ...]
    sentiment_inputs: tuple[dict[str, Any], ...]
    rsi: dict[str, Any]
    chain: dict[str, Any]
    risk_reason_codes: tuple[str, ...]
    decision_reason_codes: tuple[str, ...]
    main_index_reason_codes: tuple[str, ...]
    reason_codes: tuple[str, ...]
    thin_evidence: bool
    created_at: Any

    def to_dict(self) -> dict[str, Any]:
        """JSON-safe evidence for storage and replay."""
        return {
            "shadow_decision_id": self.shadow_decision_id,
            "decision_id": self.decision_id,
            "session_id": self.session_id,
            "driver_key": self.driver_key,
            "event_code": self.event_code,
            "story_ids": list(self.story_ids),
            "permids": list(self.permids),
            "matched_constituents": list(self.matched_constituents),
            "sentiment_inputs": list(self.sentiment_inputs),
            "rsi": dict(self.rsi),
            "chain": dict(self.chain),
            "risk_reason_codes": list(self.risk_reason_codes),
            "decision_reason_codes": list(self.decision_reason_codes),
            "main_index_reason_codes": list(self.main_index_reason_codes),
            "reason_codes": list(self.reason_codes),
            "thin_evidence": bool(self.thin_evidence),
            "created_at": self.created_at.isoformat(),
        }


def validate_sensex_config(config: Any) -> Any:
    """Return the SENSEX spec or raise. No other index is read."""
    spec = config.indices["sensex"]
    if spec.ric != SENSEX_RIC:
        raise SensexConfigError(f"SENSEX RIC must be {SENSEX_RIC}, got {spec.ric!r}")
    if spec.chain != SENSEX_CHAIN:
        raise SensexConfigError(f"SENSEX chain must be {SENSEX_CHAIN}, got {spec.chain!r}")
    if int(spec.lot_size) != SENSEX_LOT:
        raise SensexConfigError(f"SENSEX lot must be {SENSEX_LOT}, got {spec.lot_size}")
    if spec.weekly != SENSEX_WEEKLY:
        raise SensexConfigError(f"SENSEX weekly expiry must be {SENSEX_WEEKLY}, got {spec.weekly!r}")
    if spec.tradable is not False or spec.shadow is not True:
        raise SensexConfigError("SENSEX must remain tradable=false and shadow=true")
    static = spec.static_constituents
    if static is None:
        raise SensexConfigError("SENSEX static_constituents block is missing")
    if len(static.constituents) != EXPECTED_CONSTITUENTS:
        raise SensexConfigError(
            f"SENSEX needs {EXPECTED_CONSTITUENTS} verified constituents, "
            f"got {len(static.constituents)}"
        )
    if static.source != STATIC_SOURCE:
        raise SensexConfigError(f"SENSEX source must be {STATIC_SOURCE}, got {static.source!r}")
    if "bseindia.com" not in static.source_url:
        raise SensexConfigError("SENSEX source_url must be an official bseindia.com URL")
    permids = [item.oa_permid for item in static.constituents]
    if len(set(permids)) != EXPECTED_CONSTITUENTS:
        raise SensexConfigError("SENSEX static constituents contain duplicate OA PermIDs")
    return spec


def verified_rows(config: Any) -> tuple[tuple[str, str, float, str], ...]:
    """Return rows for `index_constituents` using the routed OA PermID."""
    spec = validate_sensex_config(config)
    return tuple(
        (
            item.ric,
            item.name,
            float(item.weight),
            item.oa_permid,
        )
        for item in spec.static_constituents.constituents
    )


def sync_static_constituents(db: Any, config: Any) -> int:
    """Store the verified static list in Stage 4's constituent table."""
    spec = validate_sensex_config(config)
    rows = verified_rows(config)
    db.replace_constituents("sensex", list(rows), spec.static_constituents.as_of, STATIC_SOURCE)
    return len(rows)


@dataclass(frozen=True)
class SensexChainAdapter:
    """SENSEX config validator and unavailable chain provenance."""

    config: Any

    def __post_init__(self) -> None:
        validate_sensex_config(self.config)

    def context(self, trade_date: date) -> dict[str, Any]:
        """A labelled unavailable context. No option chain is built."""
        spec = validate_sensex_config(self.config)
        return {
            "source_label": CHAIN_SOURCE_LABEL,
            "index": "sensex",
            "ric": spec.ric,
            "chain": spec.chain,
            "lot_size": int(spec.lot_size),
            "weekly_expiry": spec.weekly,
            "expiry": "unavailable",
            "liquidity_ok": False,
            "reason": "BSE index chain not entitled and BSE bhavcopy not fetchable",
            "trade_date": trade_date.isoformat(),
        }


__all__ = [
    "CHAIN_SOURCE_LABEL",
    "EXPECTED_CONSTITUENTS",
    "SENSEX_CHAIN",
    "SENSEX_LOT",
    "SENSEX_RIC",
    "SENSEX_WEEKLY",
    "STATIC_SOURCE",
    "SensexChainAdapter",
    "SensexConfigError",
    "SensexShadowDecision",
    "sync_static_constituents",
    "validate_sensex_config",
    "verified_rows",
]
