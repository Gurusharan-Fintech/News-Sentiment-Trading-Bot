"""Typed contracts and the content-addressed cache shared by all agents.

The eight contracts are the message vocabulary from
`docs/AGENT-ARCHITECTURE.md` section 4. Every one carries a UTC `created_at`,
and every agent output is cached by `sha256(prompt_version + model_id +
canonical_json(inputs))`. Volatile `created_at` fields are stripped from inputs
before hashing, so a later hop does not inherit a new key from an earlier hop's
timestamp.

What this module does not do: it does not classify, decide, size or execute.
"""

from __future__ import annotations

import hashlib
import json
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Protocol

from ..clock import now_utc, to_utc


def _jsonable(value: Any) -> Any:
    """Convert datetimes and contract objects into plain JSON values."""
    if isinstance(value, datetime):
        return to_utc(value).isoformat()
    if hasattr(value, "to_dict"):
        return value.to_dict()
    if isinstance(value, dict):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    return value


def _strip_created(value: Any) -> Any:
    """Remove created_at recursively. It is evidence, not input content."""
    if isinstance(value, dict):
        return {
            key: _strip_created(item) for key, item in value.items() if key != "created_at"
        }
    if isinstance(value, (list, tuple)):
        return [_strip_created(item) for item in value]
    return value


def canonical_json(value: Any) -> str:
    """One byte string for one input. Sorted keys, no whitespace, UTF-8."""
    return json.dumps(
        _jsonable(value), sort_keys=True, separators=(",", ":"), ensure_ascii=False
    )


def content_key(prompt_version: str, model_id: str, inputs: dict[str, Any]) -> str:
    """The cache key required by AGENT-ARCHITECTURE.md section 9."""
    payload = f"{prompt_version}\x1f{model_id}\x1f{canonical_json(_strip_created(inputs))}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def contract_id(value: Any) -> str:
    """Stable id for a contract, independent of when it was created."""
    return hashlib.sha256(canonical_json(_strip_created(value)).encode("utf-8")).hexdigest()


def _parse_created(value: str | datetime) -> datetime:
    """Parse a stored or injected instant and always return UTC-aware."""
    parsed = datetime.fromisoformat(value) if isinstance(value, str) else value
    return to_utc(parsed)


class AgentContract(Protocol):
    """The minimum an agent output must provide for caching and replay."""

    def to_dict(self) -> dict[str, Any]: ...

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Any: ...


@dataclass(frozen=True)
class StorySentiment:
    story_id: str
    index: str
    direction: int
    confidence: float
    weight: float
    source_type: str
    novelty: bool
    event_code: str
    entity_permids: tuple[str, ...]
    model_version: str
    created_at: datetime

    def __post_init__(self) -> None:
        object.__setattr__(self, "created_at", _parse_created(self.created_at))

    def to_dict(self) -> dict[str, Any]:
        return {
            "story_id": self.story_id,
            "index": self.index,
            "direction": self.direction,
            "confidence": self.confidence,
            "weight": self.weight,
            "source_type": self.source_type,
            "novelty": self.novelty,
            "event_code": self.event_code,
            "entity_permids": list(self.entity_permids),
            "model_version": self.model_version,
            "created_at": self.created_at.isoformat(),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> StorySentiment:
        return cls(
            story_id=str(data["story_id"]),
            index=str(data["index"]),
            direction=int(data["direction"]),
            confidence=float(data["confidence"]),
            weight=float(data["weight"]),
            source_type=str(data["source_type"]),
            novelty=bool(data["novelty"]),
            event_code=str(data["event_code"]),
            entity_permids=tuple(str(item) for item in data["entity_permids"]),
            model_version=str(data["model_version"]),
            created_at=_parse_created(data["created_at"]),
        )


@dataclass(frozen=True)
class ClusterSignal:
    index: str
    driver_key: str
    purity: float
    intensity: float
    breadth: int
    supporting_story_ids: tuple[str, ...]
    centroid_age_s: float
    created_at: datetime

    def __post_init__(self) -> None:
        object.__setattr__(self, "created_at", _parse_created(self.created_at))

    def to_dict(self) -> dict[str, Any]:
        return {
            "index": self.index,
            "driver_key": self.driver_key,
            "purity": self.purity,
            "intensity": self.intensity,
            "breadth": self.breadth,
            "supporting_story_ids": list(self.supporting_story_ids),
            "centroid_age_s": self.centroid_age_s,
            "created_at": self.created_at.isoformat(),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ClusterSignal:
        return cls(
            index=str(data["index"]),
            driver_key=str(data["driver_key"]),
            purity=float(data["purity"]),
            intensity=float(data["intensity"]),
            breadth=int(data["breadth"]),
            supporting_story_ids=tuple(str(item) for item in data["supporting_story_ids"]),
            centroid_age_s=float(data["centroid_age_s"]),
            created_at=_parse_created(data["created_at"]),
        )


@dataclass(frozen=True)
class RiskCheck:
    name: str
    passed: bool
    reason_code: str

    def to_dict(self) -> dict[str, Any]:
        return {"name": self.name, "passed": self.passed, "reason_code": self.reason_code}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> RiskCheck:
        return cls(
            name=str(data["name"]),
            passed=bool(data["passed"]),
            reason_code=str(data["reason_code"]),
        )


@dataclass(frozen=True)
class RiskAssessment:
    cluster_id: str
    verdict: str
    checks: tuple[RiskCheck, ...]
    reason_codes: tuple[str, ...]
    size_multiplier: float
    created_at: datetime

    def __post_init__(self) -> None:
        object.__setattr__(self, "created_at", _parse_created(self.created_at))

    def to_dict(self) -> dict[str, Any]:
        return {
            "cluster_id": self.cluster_id,
            "verdict": self.verdict,
            "checks": [check.to_dict() for check in self.checks],
            "reason_codes": list(self.reason_codes),
            "size_multiplier": self.size_multiplier,
            "created_at": self.created_at.isoformat(),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> RiskAssessment:
        return cls(
            cluster_id=str(data["cluster_id"]),
            verdict=str(data["verdict"]),
            checks=tuple(RiskCheck.from_dict(item) for item in data["checks"]),
            reason_codes=tuple(str(item) for item in data["reason_codes"]),
            size_multiplier=float(data["size_multiplier"]),
            created_at=_parse_created(data["created_at"]),
        )


@dataclass(frozen=True)
class OpportunityDecision:
    cluster_id: str
    proceed: bool
    conviction: float
    gates_passed: tuple[str, ...]
    gates_failed: tuple[str, ...]
    technical_context: dict[str, Any]
    created_at: datetime

    def __post_init__(self) -> None:
        object.__setattr__(self, "created_at", _parse_created(self.created_at))

    def to_dict(self) -> dict[str, Any]:
        return {
            "cluster_id": self.cluster_id,
            "proceed": self.proceed,
            "conviction": self.conviction,
            "gates_passed": list(self.gates_passed),
            "gates_failed": list(self.gates_failed),
            "technical_context": dict(self.technical_context),
            "created_at": self.created_at.isoformat(),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> OpportunityDecision:
        return cls(
            cluster_id=str(data["cluster_id"]),
            proceed=bool(data["proceed"]),
            conviction=float(data["conviction"]),
            gates_passed=tuple(str(item) for item in data["gates_passed"]),
            gates_failed=tuple(str(item) for item in data["gates_failed"]),
            technical_context=dict(data["technical_context"]),
            created_at=_parse_created(data["created_at"]),
        )


@dataclass(frozen=True)
class TradeProposal:
    cluster_id: str
    index: str
    instrument: str
    expiry: str
    strike: float
    option_type: str
    delta_target: float
    lots: int
    premium_outlay: float
    stop_level: float
    target_level: float
    time_stop_min: int
    expected_slippage: float
    created_at: datetime

    def __post_init__(self) -> None:
        object.__setattr__(self, "created_at", _parse_created(self.created_at))

    def to_dict(self) -> dict[str, Any]:
        return {
            "cluster_id": self.cluster_id,
            "index": self.index,
            "instrument": self.instrument,
            "expiry": self.expiry,
            "strike": self.strike,
            "option_type": self.option_type,
            "delta_target": self.delta_target,
            "lots": self.lots,
            "premium_outlay": self.premium_outlay,
            "stop_level": self.stop_level,
            "target_level": self.target_level,
            "time_stop_min": self.time_stop_min,
            "expected_slippage": self.expected_slippage,
            "created_at": self.created_at.isoformat(),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TradeProposal:
        return cls(
            cluster_id=str(data["cluster_id"]),
            index=str(data["index"]),
            instrument=str(data["instrument"]),
            expiry=str(data["expiry"]),
            strike=float(data["strike"]),
            option_type=str(data["option_type"]),
            delta_target=float(data["delta_target"]),
            lots=int(data["lots"]),
            premium_outlay=float(data["premium_outlay"]),
            stop_level=float(data["stop_level"]),
            target_level=float(data["target_level"]),
            time_stop_min=int(data["time_stop_min"]),
            expected_slippage=float(data["expected_slippage"]),
            created_at=_parse_created(data["created_at"]),
        )


@dataclass(frozen=True)
class IndexDecision:
    proposal_id: str
    verdict: str
    final_size: int
    reason_codes: tuple[str, ...]
    book_context: dict[str, Any]
    created_at: datetime

    def __post_init__(self) -> None:
        object.__setattr__(self, "created_at", _parse_created(self.created_at))

    def to_dict(self) -> dict[str, Any]:
        return {
            "proposal_id": self.proposal_id,
            "verdict": self.verdict,
            "final_size": self.final_size,
            "reason_codes": list(self.reason_codes),
            "book_context": dict(self.book_context),
            "created_at": self.created_at.isoformat(),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> IndexDecision:
        return cls(
            proposal_id=str(data["proposal_id"]),
            verdict=str(data["verdict"]),
            final_size=int(data["final_size"]),
            reason_codes=tuple(str(item) for item in data["reason_codes"]),
            book_context=dict(data["book_context"]),
            created_at=_parse_created(data["created_at"]),
        )


@dataclass(frozen=True)
class PortfolioClearance:
    decision_id: str
    cleared: bool
    resize_factor: float
    collapse_with: tuple[str, ...]
    portfolio_context: dict[str, Any]
    created_at: datetime

    def __post_init__(self) -> None:
        object.__setattr__(self, "created_at", _parse_created(self.created_at))

    def to_dict(self) -> dict[str, Any]:
        return {
            "decision_id": self.decision_id,
            "cleared": self.cleared,
            "resize_factor": self.resize_factor,
            "collapse_with": list(self.collapse_with),
            "portfolio_context": dict(self.portfolio_context),
            "created_at": self.created_at.isoformat(),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PortfolioClearance:
        return cls(
            decision_id=str(data["decision_id"]),
            cleared=bool(data["cleared"]),
            resize_factor=float(data["resize_factor"]),
            collapse_with=tuple(str(item) for item in data["collapse_with"]),
            portfolio_context=dict(data["portfolio_context"]),
            created_at=_parse_created(data["created_at"]),
        )


@dataclass(frozen=True)
class ExecutionReport:
    client_order_id: str
    broker_order_id: str
    state: str
    filled_qty: int
    avg_price: float
    slippage: float
    created_at: datetime

    def __post_init__(self) -> None:
        object.__setattr__(self, "created_at", _parse_created(self.created_at))

    def to_dict(self) -> dict[str, Any]:
        return {
            "client_order_id": self.client_order_id,
            "broker_order_id": self.broker_order_id,
            "state": self.state,
            "filled_qty": self.filled_qty,
            "avg_price": self.avg_price,
            "slippage": self.slippage,
            "created_at": self.created_at.isoformat(),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ExecutionReport:
        return cls(
            client_order_id=str(data["client_order_id"]),
            broker_order_id=str(data["broker_order_id"]),
            state=str(data["state"]),
            filled_qty=int(data["filled_qty"]),
            avg_price=float(data["avg_price"]),
            slippage=float(data["slippage"]),
            created_at=_parse_created(data["created_at"]),
        )


class CacheMiss(RuntimeError):
    """Replay was asked for an output that was never stored."""


class BaseAgent(ABC):
    """One typed agent, cached by content and timed at every invocation."""

    output_type: str = ""
    prompt_version: str = "stage5-1"

    def __init__(self, name: str, *, model_id: str = "deterministic") -> None:
        self.name = name
        self.model_id = model_id

    @abstractmethod
    def compute(self, inputs: dict[str, Any], created_at: datetime) -> AgentContract:
        """Produce one contract from fixed inputs. No I/O and no wall clock."""

    @property
    @abstractmethod
    def contract_class(self) -> type[AgentContract]:
        """The class used to parse a cached output."""

    def run(
        self,
        inputs: dict[str, Any],
        *,
        db: Any,
        session_id: str,
        sequence: int,
        now_fn: Any = now_utc,
        cache_only: bool = False,
        record_latency: bool = True,
    ) -> tuple[AgentContract, bool]:
        """Return (output, was_cached). Replay uses cache_only and never computes."""
        key = content_key(self.prompt_version, self.model_id, inputs)
        row = db.get_agent_output(key, session_id)
        if row is None:
            shared = db.get_agent_output(key)
            if shared is not None:
                output = self.contract_class.from_dict(json.loads(shared["output_json"]))
                db.save_agent_output(
                    cache_key=key,
                    session_id=session_id,
                    sequence=sequence,
                    agent_name=self.name,
                    output_type=self.output_type,
                    prompt_version=self.prompt_version,
                    model_id=self.model_id,
                    inputs_json=canonical_json(_strip_created(inputs)),
                    output_json=shared["output_json"],
                    created_at=to_utc(now_fn()),
                )
                row = db.get_agent_output(key, session_id)
        if row is not None:
            output = self.contract_class.from_dict(json.loads(row["output_json"]))
            if record_latency:
                ended = to_utc(now_fn())
                db.save_latency(
                    session_id,
                    self.name,
                    0.0,
                    ended,
                    {"cached": True, "cache_key": key},
                )
            return output, True
        if cache_only:
            raise CacheMiss(f"{self.name}: no stored output for {key}")

        started = to_utc(now_fn())
        output = self.compute(inputs, started)
        ended = to_utc(now_fn())
        stored = output.to_dict()
        db.save_agent_output(
            cache_key=key,
            session_id=session_id,
            sequence=sequence,
            agent_name=self.name,
            output_type=self.output_type,
            prompt_version=self.prompt_version,
            model_id=self.model_id,
            inputs_json=canonical_json(_strip_created(inputs)),
            output_json=canonical_json(stored),
            created_at=started,
        )
        if record_latency:
            db.save_latency(
                session_id,
                self.name,
                (ended - started).total_seconds() * 1000,
                ended,
                {"cached": False, "cache_key": key},
            )
        return output, False
