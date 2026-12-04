"""Intraday orchestration: one process, one bus, twenty-two agents.

The external news boundary is a 20 second poll because LSEG has no push feed.
Inside the process every hand-off is an asyncio event. SQLite is the durable
boundary: agent outputs, latency, execution reports, collapse records, health
events and the ledger are written before the next hop is taken.

Stage 6 adds central collapse, the independent portfolio veto, interception
before Place Trade, and the performance ledger. Stage 7A wires the NIFTY
boundary to Stage 4 enrichment and stores NIFTY context and proposal
explanations. It remains dry run. There is no broker call and no live order
anywhere in this module.

What this module does not do: it does not tune sentiment, build an LLM provider,
change risk limits or place a real order.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any, Protocol

import structlog

from .agents.base import BaseAgent, canonical_json, content_key, contract_id
from .agents.calculation import CalculationAgent, ChainFixture, OptionQuote
from .agents.central import CentralAgent
from .agents.decision import DecisionAgent
from .agents.index_main import IndexMainAgent
from .agents.place_trade import PlaceTradeAgent
from .agents.risk import RiskAgent
from .agents.sentiment import SentimentAgent
from .clock import now_utc, to_utc
from .eventbus import BusEvent, EventBus
from .indexes.banknifty import BankniftyChainAdapter
from .indexes.enrichment import THIN_EVIDENCE_THRESHOLD, IndexEnricher
from .indexes.finnifty import FinniftyChainAdapter
from .indexes.nifty import NiftyChainAdapter
from .indexes.rsi import FixtureRsiProvider, RsiProvider, RsiSnapshot
from .indexes.sensex import SensexChainAdapter, SensexShadowDecision
from .latency import LatencyRecorder
from .ledger import Ledger
from .monitor import CentralMonitor, DryRunBrokerStub
from .news.sentiment import LexiconClassifier

log = structlog.get_logger(__name__)

ALL_INDICES = ("nifty", "banknifty", "finnifty", "sensex")
ACTIVE_INDICES = ("nifty", "banknifty", "finnifty")
SHADOW_INDICES = ("sensex",)
STAGE7_INDICES = ("nifty", "banknifty", "finnifty", "sensex")
THIN_OUTPUT_TYPES = {
    "nifty": "NiftyThinEvidence",
    "banknifty": "BankniftyThinEvidence",
    "finnifty": "FinniftyThinEvidence",
    "sensex": "SensexThinEvidence",
}
DEFAULT_MAX_SPREAD_PCT = 0.15


class ReplayMismatch(RuntimeError):
    """A stored decision did not reproduce from its stored inputs."""


class NewsPollSource(Protocol):
    """External boundary. LSEG has no push, so this is always a poll."""

    interval_s: int

    async def poll(self) -> list[dict[str, Any]]: ...


class LsegNewsPollSource:
    """Poll LSEG headlines and reuse Stage 4 enrichment for one index boundary.

    The old metadata-free emission is deliberately gone. A poll without a
    database or an enricher raises rather than pretending an unrouted story is a
    signal. NIFTY stays the default so Stage 7A callers do not change.
    """

    def __init__(
        self,
        ld: Any,
        fetch_window: Any,
        config: Any,
        db: Any | None = None,
        limiter: Any | None = None,
        enricher: IndexEnricher | None = None,
        index: str = "nifty",
    ) -> None:
        if index not in STAGE7_INDICES:
            raise ValueError(
                f"LSEG boundary supports {STAGE7_INDICES} only, got {index!r}"
            )
        self.ld = ld
        self.fetch_window = fetch_window
        self.interval_s = int(config.news.poll_interval_s)
        self.query = str(config.news.query_base)
        self.config = config
        self.index = index
        self.enricher = enricher or (
            IndexEnricher(db, index, limiter) if db is not None else None
        )
        self.last_result: Any = None

    async def poll(self) -> list[dict[str, Any]]:
        if self.enricher is None:
            raise RuntimeError(
                "LsegNewsPollSource needs a database or an enricher; "
                "metadata-free index emission is disabled"
            )
        end = to_utc(now_utc())
        start = end - timedelta(seconds=self.interval_s)
        stories, coverage = self.fetch_window(self.ld, self.query, start, end)
        if coverage is not None and not getattr(coverage, "covered", True):
            log.warning("intraday.poll_window_not_covered", last=str(getattr(coverage, "last", None)))
        result = self.enricher.enrich(stories, ld=self.ld)
        self.last_result = result
        log.info(
            "intraday.poll_enriched",
            seen=result.counts["seen"],
            reuters=result.counts["reuters"],
            routed=result.counts["routed"],
            metadata_calls=result.counts["metadata_calls"],
        )
        return [story.to_boundary() for story in result.stories]


class SyntheticNewsSource:
    """A fixed-source poll used by --self-test. No vendor call."""

    def __init__(self, index: str, count: int = 5, *, now_fn: Any = now_utc) -> None:
        self.index = index
        self.count = count
        self.now_fn = now_fn
        self.interval_s = 20

    async def poll(self) -> list[dict[str, Any]]:
        published = to_utc(self.now_fn()) - timedelta(seconds=30)
        return [
            {
                "story_id": f"SYN-{number:03d}",
                "index": self.index,
                "headline": "Reliance Industries beats estimates as profits surge",
                "published_at": published.isoformat(),
                "source_code": "NS:RTRS",
                "subject_codes": ["P:4295873232", "M:3F"],
                "permids": ["P:4295873232"],
                "weight": 1.0,
                "novelty": False,
                "event_code": "M:3F",
                "driver_key": "reliance-profit",
                "source_quality": 1.0,
                "metadata_ok": True,
            }
            for number in range(1, self.count + 1)
        ]


@dataclass(frozen=True)
class AgentRegistry:
    """The 22 logical agents, addressable by a stable name."""

    agents: dict[str, BaseAgent]

    def addresses(self) -> tuple[str, ...]:
        return tuple(sorted(self.agents))

    def __len__(self) -> int:
        return len(self.agents)


def default_chain(index: str) -> ChainFixture:
    """A small injected chain fixture. It is not broker data."""
    lot = {"nifty": 65, "banknifty": 30, "finnifty": 60, "sensex": 20}[index]
    return ChainFixture(
        index=index,
        quotes=(
            OptionQuote(f"{index.upper()}-CE-24000", "2026-12-10", 24000.0, "CE",
                        0.55, 120.0, 119.5, 120.5, lot),
            OptionQuote(f"{index.upper()}-PE-24000", "2026-12-10", 24000.0, "PE",
                        -0.45, 110.0, 109.5, 110.5, lot),
        ),
    )


def config_digest(config: Any) -> str:
    """Hash decision config only. Static provenance does not move market instants."""
    specs: dict[str, Any] = {}
    for name, spec in config.indices.items():
        data = spec.model_dump(mode="json")
        data.pop("static_constituents", None)
        if name == "sensex":
            # The old digest carried false. Static provenance is evidence, not
            # decision config, so pin the historical value and keep earlier
            # deterministic session ids stable.
            data["constituents_available"] = False
        specs[name] = data
    payload = {
        "news": config.news.model_dump(mode="json"),
        "risk": config.risk.model_dump(mode="json"),
        "indices": specs,
    }
    return hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()


def build_registry(config: Any) -> AgentRegistry:
    """Instantiate exactly twenty-two logical agents."""
    classifier = LexiconClassifier()
    central_limits = config.risk.limits.model_dump(mode="json")
    agents: dict[str, BaseAgent] = {
        "central.central_main": CentralAgent(limits=central_limits)
    }
    for index in ALL_INDICES:
        spec = config.indices[index]
        agents[f"{index}.sentiment"] = SentimentAgent(f"{index}.sentiment", classifier)
        agents[f"{index}.risk_analysis"] = RiskAgent(f"{index}.risk_analysis")
        agents[f"{index}.decision"] = DecisionAgent(f"{index}.decision")
        agents[f"{index}.position_calculation"] = CalculationAgent(f"{index}.position_calculation")
        agents[f"{index}.main_index"] = IndexMainAgent(
            f"{index}.main_index",
            index,
            enabled=bool(spec.tradable) and index in ACTIVE_INDICES,
            shadow=bool(spec.shadow),
        )
    agents["place_trade.place_trade"] = PlaceTradeAgent()
    return AgentRegistry(agents)


class IntradaySession:
    """One dry-run session with fail-closed state and replayable outputs."""

    def __init__(
        self,
        db: Any,
        config: Any,
        *,
        session_id: str | None = None,
        now_fn: Any = now_utc,
        chain_fixtures: dict[str, ChainFixture] | None = None,
        rsi_provider: RsiProvider | None = None,
        nifty_chain: NiftyChainAdapter | None = None,
        banknifty_chain: BankniftyChainAdapter | None = None,
        finnifty_chain: FinniftyChainAdapter | None = None,
        sensex_chain: SensexChainAdapter | None = None,
        replay: bool = False,
    ) -> None:
        self.db = db
        self.config = config
        self.now_fn = now_fn
        self.replay_mode = replay
        self.trade_date = to_utc(now_fn()).date().isoformat()
        self.config_hash = config_digest(config)
        started = to_utc(now_fn())
        self.session_id = session_id or (
            "sess-" + hashlib.sha256(
                f"{self.trade_date}|{started.isoformat()}|{self.config_hash}".encode()
            ).hexdigest()[:16]
        )
        self.registry = build_registry(config)
        self.bus = EventBus(self.session_id, now_fn=now_fn)
        self.latency = LatencyRecorder(db, self.session_id, now_fn=now_fn)
        self.ledger = Ledger(db, now_fn=now_fn)
        self.monitor = CentralMonitor(
            self,
            db,
            now_fn=now_fn,
            stale_latency_s=int(config.news.max_signal_age_s),
            broker_stub=DryRunBrokerStub(),
        )
        self.rsi_provider = rsi_provider or FixtureRsiProvider()
        self.nifty_chain = nifty_chain or NiftyChainAdapter(config)
        self.banknifty_chain = banknifty_chain or BankniftyChainAdapter(config)
        self.finnifty_chain = finnifty_chain or FinniftyChainAdapter(config)
        self.sensex_chain = sensex_chain or SensexChainAdapter(config)
        self.index_chains = {
            "nifty": self.nifty_chain,
            "banknifty": self.banknifty_chain,
            "finnifty": self.finnifty_chain,
            "sensex": self.sensex_chain,
        }
        fixtures = dict(chain_fixtures or {name: default_chain(name) for name in ALL_INDICES})
        trade_date = date.fromisoformat(self.trade_date)
        fixtures["nifty"] = self.nifty_chain.chain(trade_date)
        fixtures["banknifty"] = self.banknifty_chain.chain(trade_date)
        fixtures["finnifty"] = self.finnifty_chain.chain(trade_date)
        self.chain_fixtures = fixtures
        self.state = "NO_TRADE"
        self.entries_allowed = False
        self.exit_handling = True
        self.flat = True
        self.halted = False
        self.results: list[dict[str, Any]] = []
        self.context: dict[str, Any] = {
            "conflicting_codes": False,
            "regime_conflict": False,
            "correlation_conflict": False,
            "liquidity_preview": True,
            "rsi": 50.0,
        }
        self._pending: dict[tuple[str, str], list[tuple[dict[str, Any], dict[str, Any]]]] = {}
        self._sequence = 0

    # -- lifecycle ---------------------------------------------------------

    def start(self) -> None:
        started = to_utc(self.now_fn())
        self.db.start_intraday_session(
            self.session_id, self.trade_date, started, self.config_hash
        )
        self._save_state("NO_TRADE", "start", entries_allowed=False)

    def activate(self) -> None:
        """Move a clean session to dry-run active. Recovery must be cleared first."""
        if self.state == "RECOVERY" or self.halted:
            raise RuntimeError("cannot activate a halted or recovering session")
        self.state = "ACTIVE"
        self.entries_allowed = True
        self._save_state(self.state, "activated", entries_allowed=True)

    def halt(self, reason: str) -> None:
        """Fail closed. Exits stay alive; new entries stop."""
        self.halted = True
        self.state = "NO_TRADE"
        self.entries_allowed = False
        self.exit_handling = True
        self._save_state(self.state, reason, entries_allowed=False)
        log.error("intraday.halted", reason=reason, session_id=self.session_id)

    def begin_recovery(self, reason: str) -> None:
        """Enter the recovery path while keeping exit handling available."""
        started = to_utc(self.now_fn())
        self.halted = True
        self.state = "RECOVERY"
        self.entries_allowed = False
        self.exit_handling = True
        self._save_state(self.state, reason, entries_allowed=False)
        self.latency.record("recovery", started, metadata={"reason": reason})
        log.error("intraday.recovery", reason=reason, session_id=self.session_id)

    def recover(self) -> bool:
        """If an interrupted session exists, enter recovery and stay flat-gated."""
        started = to_utc(self.now_fn())
        interrupted = [
            row
            for row in self.db.open_intraday_sessions()
            if row["session_id"] != self.session_id
        ]
        if not interrupted:
            return False
        for row in interrupted:
            self.db.finish_intraday_session(row["session_id"], started, "INTERRUPTED")
        open_positions = sum(
            self.db.open_position_count(str(row["session_id"])) for row in interrupted
        )
        self.state = "RECOVERY"
        self.entries_allowed = False
        self.flat = open_positions == 0
        self._save_state(
            self.state,
            f"RESTART_RECOVERY open_positions={open_positions}",
            entries_allowed=False,
        )
        self.latency.record(
            "recovery", started, metadata={"open_positions": open_positions}
        )
        return True

    def mark_flat(self) -> None:
        """Explicit reconciliation step before entries are allowed again."""
        self.flat = True
        if self.state == "RECOVERY":
            self.state = "ACTIVE"
            self.entries_allowed = not self.halted
        self._save_state(self.state, "MARK_FLAT", entries_allowed=self.entries_allowed)

    def finish(self) -> None:
        ended = to_utc(self.now_fn())
        self.db.finish_intraday_session(self.session_id, ended, self.state)
        self._save_state(self.state, "finished", entries_allowed=self.entries_allowed)

    def _save_state(self, state: str, reason: str, *, entries_allowed: bool) -> None:
        self.db.save_recovery_state(
            self.session_id,
            state=state,
            entries_allowed=entries_allowed,
            flat=self.flat,
            reason=reason,
            updated_at=to_utc(self.now_fn()),
        )

    # -- events ------------------------------------------------------------

    async def _publish(self, topic: str, payload: dict[str, Any], hop: str) -> BusEvent:
        started = to_utc(self.now_fn())
        event = await self.bus.publish(topic, payload)
        self.latency.record(hop, started, metadata={"topic": topic})
        return event

    async def publish_story(self, index: str, story: dict[str, Any]) -> BusEvent:
        if index not in ALL_INDICES:
            raise ValueError(f"unknown index {index!r}")
        payload = {"index": index, "story": dict(story)}
        return await self._publish("story", payload, "bus.story")

    async def process_stories(self) -> list[dict[str, Any]]:
        """Drain story events, classify, aggregate and run the full chain."""
        events = await self.bus.drain("story")
        for event in events:
            index = str(event.payload["index"])
            story = dict(event.payload["story"])
            agent = self.registry.agents[f"{index}.sentiment"]
            inputs = {"story": story}
            try:
                signal, _ = agent.run(
                    inputs,
                    db=self.db,
                    session_id=self.session_id,
                    sequence=self._next(),
                    now_fn=self.now_fn,
                    cache_only=self.replay_mode,
                )
                item = signal.to_dict()
                item["published_at"] = story["published_at"]
                self._pending.setdefault((index, story["driver_key"]), []).append((item, story))
            except Exception as exc:  # noqa: BLE001 - fail closed on any exception
                self.halt(f"UNHANDLED_EXCEPTION:{type(exc).__name__}:{exc}")
                return self.results

        candidates: list[dict[str, Any]] = []
        for (index, driver_key), items in sorted(self._pending.items()):
            try:
                candidate = await self._run_chain(index, driver_key, items)
                if candidate is not None:
                    candidates.append(candidate)
            except Exception as exc:  # noqa: BLE001 - fail closed on any exception
                self.halt(f"UNHANDLED_EXCEPTION:{type(exc).__name__}:{exc}")
                break
        try:
            await self._resolve_central(candidates)
        except Exception as exc:  # noqa: BLE001 - fail closed on any exception
            self.halt(f"UNHANDLED_EXCEPTION:{type(exc).__name__}:{exc}")
        self._pending.clear()
        return self.results

    def _next(self) -> int:
        self._sequence += 1
        return self._sequence

    def _config_payload(self) -> dict[str, Any]:
        return {
            "limits": self.config.risk.limits.model_dump(mode="json"),
            "stops": self.config.risk.stops.model_dump(mode="json"),
            "max_spread_pct": DEFAULT_MAX_SPREAD_PCT,
        }

    def _book_context(self) -> dict[str, Any]:
        reports = self.db.execution_reports_for(self.session_id)
        return {
            "open_positions": self.db.open_position_count(self.session_id),
            "max_positions": int(self.config.risk.limits.max_concurrent_positions),
            "daily_trades": sum(1 for row in reports if row["state"] == "dry_run"),
            "max_trades": int(self.config.risk.limits.max_trades_per_day),
            "risk_multiplier": 1.0,
        }

    def _portfolio_context(self) -> dict[str, Any]:
        return {
            "state": self.state,
            "entries_allowed": self.entries_allowed,
            "halted": self.halted,
            "flat": self.flat,
            "open_positions": self.db.open_position_count(self.session_id),
            "max_positions": int(self.config.risk.limits.max_concurrent_positions),
            "daily_loss_pct": 0.0,
            "daily_loss_halt_pct": float(self.config.risk.limits.daily_loss_halt_pct),
        }

    def _rsi_snapshot(self, index: str, moment: Any) -> RsiSnapshot:
        """The labelled RSI value used by this one decision."""
        snapshot = self.rsi_provider.value(index, moment)
        if not isinstance(snapshot, RsiSnapshot):
            raise TypeError("RsiProvider.value must return a RsiSnapshot")
        return snapshot

    def _nifty_story_fields(
        self, items: list[tuple[dict[str, Any], dict[str, Any]]]
    ) -> tuple[list[str], list[str], list[dict[str, Any]], list[dict[str, Any]]]:
        story_ids = sorted({str(item["story_id"]) for item, _ in items})
        permids: set[str] = set()
        matched: dict[tuple[str, str], dict[str, Any]] = {}
        sentiment_inputs: list[dict[str, Any]] = []
        for signal, story in items:
            permids.update(str(code) for code in story.get("permids", []))
            for row in story.get("matched_constituents", []):
                matched[(str(row["ric"]), str(row["permid"]))] = dict(row)
            sentiment_inputs.append(
                {
                    "story_id": str(signal["story_id"]),
                    "headline": str(story["headline"]),
                    "published_at": str(story["published_at"]),
                    "source_code": str(story.get("source_code", "")),
                    "direction": int(signal["direction"]),
                    "confidence": float(signal["confidence"]),
                    "weight": float(signal["weight"]),
                    "event_code": str(signal.get("event_code", "")),
                    "permids": list(signal.get("entity_permids", [])),
                    "novelty": bool(signal.get("novelty", False)),
                    "metadata_source": str(story.get("metadata_source", "")),
                    "synthetic_fill": bool(story.get("synthetic_fill", False)),
                }
            )
        sentiment_inputs.sort(key=lambda row: str(row["story_id"]))
        constituents = sorted(
            matched.values(), key=lambda row: (-float(row["weight"]), str(row["ric"]))
        )
        return story_ids, sorted(permids), constituents, sentiment_inputs

    @staticmethod
    def _event_code_from_driver(driver_key: str) -> str:
        """The exact event code already embedded in the driver key, or NONE."""
        return driver_key.split("|", 1)[1] if "|" in driver_key else "NONE"

    def _save_index_context(
        self,
        index: str,
        driver_key: str,
        cluster_data: dict[str, Any],
        items: list[tuple[dict[str, Any], dict[str, Any]]],
        rsi: RsiSnapshot,
        moment: Any,
    ) -> None:
        if self.replay_mode:
            return
        story_ids, permids, constituents, _ = self._nifty_story_fields(items)
        thin = any(bool(story.get("thin_evidence", False)) for _, story in items) or (
            int(cluster_data["breadth"]) < THIN_EVIDENCE_THRESHOLD
        )
        chain_context = self.index_chains[index].context(date.fromisoformat(self.trade_date))
        if index == "nifty":
            self.db.save_nifty_context(
                self.session_id,
                driver_key=driver_key,
                story_count=len(story_ids),
                thin_evidence=thin,
                weight=sum(float(story.get("weight", 1.0)) for _, story in items),
                permids=permids,
                matched_constituents=constituents,
                rsi=rsi.to_dict(),
                chain=chain_context,
                created_at=moment,
            )
            return
        if index == "banknifty":
            self.db.save_banknifty_context(
                self.session_id,
                driver_key=driver_key,
                story_count=len(story_ids),
                thin_evidence=thin,
                weight=sum(float(story.get("weight", 1.0)) for _, story in items),
                permids=permids,
                matched_constituents=constituents,
                rsi=rsi.to_dict(),
                chain=chain_context,
                created_at=moment,
            )
            return
        if index == "finnifty":
            self.db.save_finnifty_context(
                self.session_id,
                driver_key=driver_key,
                story_count=len(story_ids),
                thin_evidence=thin,
                weight=sum(float(story.get("weight", 1.0)) for _, story in items),
                permids=permids,
                matched_constituents=constituents,
                rsi=rsi.to_dict(),
                chain=chain_context,
                created_at=moment,
            )
            return
        if index == "sensex":
            self.db.save_sensex_context(
                self.session_id,
                driver_key=driver_key,
                story_count=len(story_ids),
                thin_evidence=thin,
                weight=sum(float(story.get("weight", 1.0)) for _, story in items),
                permids=permids,
                matched_constituents=constituents,
                rsi=rsi.to_dict(),
                chain=chain_context,
                created_at=moment,
            )
            return
        raise ValueError(f"index {index!r} has no Stage 7 context store")

    def _save_index_explanation(
        self,
        index: str,
        proposal_id: str,
        decision_id: str,
        driver_key: str,
        items: list[tuple[dict[str, Any], dict[str, Any]]],
        rsi: RsiSnapshot,
        risk_reasons: Sequence[str],
        decision_reasons: Sequence[str],
        main_index_reasons: Sequence[str],
        central_reasons: Sequence[str],
        moment: Any,
    ) -> None:
        if self.replay_mode:
            return
        story_ids, permids, constituents, sentiment_inputs = self._nifty_story_fields(items)
        combined = sorted(
            set(risk_reasons)
            | set(decision_reasons)
            | set(main_index_reasons)
            | set(central_reasons)
        )
        chain_context = self.index_chains[index].context(date.fromisoformat(self.trade_date))
        fields = {
            "proposal_id": proposal_id,
            "decision_id": decision_id,
            "driver_key": driver_key,
            "event_code": self._event_code_from_driver(driver_key),
            "story_ids": story_ids,
            "permids": permids,
            "matched_constituents": constituents,
            "sentiment_inputs": sentiment_inputs,
            "rsi": rsi.to_dict(),
            "chain": chain_context,
            "risk_reason_codes": risk_reasons,
            "decision_reason_codes": decision_reasons,
            "main_index_reason_codes": main_index_reasons,
            "central_reason_codes": central_reasons,
            "reason_codes": combined,
            "created_at": moment,
        }
        if index == "nifty":
            self.db.save_proposal_explanation(self.session_id, **fields)
            return
        if index == "banknifty":
            self.db.save_banknifty_proposal_explanation(self.session_id, **fields)
            return
        if index == "finnifty":
            self.db.save_finnifty_proposal_explanation(self.session_id, **fields)
            return
        raise ValueError(f"index {index!r} has no Stage 7 explanation store")

    def _save_sensex_shadow(
        self,
        decision_id: str,
        driver_key: str,
        items: list[tuple[dict[str, Any], dict[str, Any]]],
        rsi: RsiSnapshot,
        thin_evidence: bool,
        risk_reasons: Sequence[str],
        decision_reasons: Sequence[str],
        main_index_reasons: Sequence[str],
        moment: Any,
    ) -> SensexShadowDecision:
        """Store one shadow decision. No proposal, clearance or order is created."""
        story_ids, permids, constituents, sentiment_inputs = self._nifty_story_fields(items)
        reasons = sorted(
            set(risk_reasons)
            | set(decision_reasons)
            | set(main_index_reasons)
            | ({"THIN_EVIDENCE"} if thin_evidence else set())
        )
        fields = {
            "decision_id": decision_id,
            "session_id": self.session_id,
            "driver_key": driver_key,
            "event_code": self._event_code_from_driver(driver_key),
            "story_ids": story_ids,
            "permids": permids,
            "matched_constituents": constituents,
            "sentiment_inputs": sentiment_inputs,
            "rsi": rsi.to_dict(),
            "chain": self.sensex_chain.context(date.fromisoformat(self.trade_date)),
            "risk_reason_codes": sorted(risk_reasons),
            "decision_reason_codes": sorted(decision_reasons),
            "main_index_reason_codes": sorted(main_index_reasons),
            "reason_codes": reasons,
            "thin_evidence": thin_evidence,
            "created_at": moment.isoformat(),
        }
        shadow_id = contract_id(fields)
        decision_fields = dict(fields)
        decision_fields["created_at"] = moment
        decision = SensexShadowDecision(shadow_decision_id=shadow_id, **decision_fields)
        if not self.replay_mode:
            data = decision.to_dict()
            data.pop("session_id")
            data["created_at"] = moment
            self.db.save_sensex_shadow_decision(self.session_id, **data)
        return decision

    async def _run_chain(
        self, index: str, driver_key: str, items: list[tuple[dict[str, Any], dict[str, Any]]]
    ) -> dict[str, Any] | None:
        signals = [item for item, _ in items]
        as_of = to_utc(self.now_fn()).isoformat()
        sentiment = self.registry.agents[f"{index}.sentiment"]
        cluster, _ = sentiment.aggregate(
            {
                "index": index,
                "driver_key": driver_key,
                "signals": signals,
                "as_of": as_of,
            },
            db=self.db,
            session_id=self.session_id,
            sequence=self._next(),
            now_fn=self.now_fn,
            cache_only=self.replay_mode,
        )
        cluster_data = cluster.to_dict()
        cluster_id = contract_id(cluster_data)
        await self._publish(
            "cluster",
            {"index": index, "cluster": cluster_data, "signals": signals},
            "bus.cluster",
        )

        moment = to_utc(self.now_fn())
        rsi_snapshot = (
            self._rsi_snapshot(index, moment) if index in STAGE7_INDICES else None
        )
        if index in STAGE7_INDICES and rsi_snapshot is not None:
            thin = any(bool(story.get("thin_evidence", False)) for _, story in items) or (
                int(cluster_data["breadth"]) < THIN_EVIDENCE_THRESHOLD
            )
            self._save_index_context(index, driver_key, cluster_data, items, rsi_snapshot, moment)
            if thin:
                payload = {
                    "index": index,
                    "driver_key": driver_key,
                    "story_count": int(cluster_data["breadth"]),
                    "reason_code": "THIN_EVIDENCE",
                }
                await self._publish(
                    f"{index}_thin_evidence", payload, f"bus.{index}_thin_evidence"
                )
                self.ledger.record_event(
                    self.session_id,
                    agent_name=f"{index}.decision",
                    event_type="rejection",
                    decision_id=cluster_id,
                    driver_key=driver_key,
                    index_name=index,
                    reason_codes=("THIN_EVIDENCE",),
                    created_at=moment,
                )
                result_rows = [
                    {"output_type": "ClusterSignal", "output": cluster_data},
                    {"output_type": THIN_OUTPUT_TYPES[index], "output": payload},
                ]
                if index == "sensex":
                    shadow = self._save_sensex_shadow(
                        cluster_id,
                        driver_key,
                        items,
                        rsi_snapshot,
                        True,
                        [],
                        [],
                        ["SHADOW_INDEX"],
                        moment,
                    )
                    result_rows.append(
                        {"output_type": "SensexShadowDecision", "output": shadow.to_dict()}
                    )
                self.results.extend(result_rows)
                return None

        total_weight = sum(float(item["weight"]) for item in signals)
        context = {
            "conflicting_codes": any(bool(story.get("conflicting_codes", False)) for _, story in items)
            or bool(self.context["conflicting_codes"]),
            "novelty_weight_share": (
                sum(float(item["weight"]) for item in signals if item["novelty"]) / total_weight
                if total_weight
                else 1.0
            ),
            "metadata_unresolved": sum(0 if story.get("metadata_ok", True) else 1 for _, story in items),
            "source_quality": (
                sum(float(story.get("source_quality", 1.0)) for _, story in items) / len(items)
                if items
                else 0.0
            ),
            "regime_conflict": bool(self.context["regime_conflict"]),
            "correlation_conflict": bool(self.context["correlation_conflict"]),
            "liquidity_preview": bool(self.context["liquidity_preview"]),
            "max_signal_age_s": int(self.config.news.max_signal_age_s),
        }
        risk, _ = self._agent(
            f"{index}.risk_analysis",
            {"cluster_id": cluster_id, "cluster": cluster_data, "context": context},
        )
        risk_data = risk.to_dict()
        await self._publish("risk", risk_data, "bus.risk")
        if risk_data["verdict"] != "pass":
            self.ledger.record_event(
                self.session_id,
                agent_name=f"{index}.risk_analysis",
                event_type="veto",
                decision_id=cluster_id,
                driver_key=driver_key,
                index_name=index,
                reason_codes=tuple(risk_data["reason_codes"]),
                created_at=to_utc(self.now_fn()),
            )

        decision, _ = self._agent(
            f"{index}.decision",
            {
                "cluster_id": cluster_id,
                "cluster": cluster_data,
                "risk": risk.to_dict(),
                "signals": signals,
                "rsi": float(rsi_snapshot.value) if rsi_snapshot else float(self.context["rsi"]),
                "max_signal_age_s": int(self.config.news.max_signal_age_s),
            },
        )
        decision_data = decision.to_dict()
        await self._publish("decision", decision_data, "bus.decision")
        if not decision_data["proceed"]:
            self.ledger.record_event(
                self.session_id,
                agent_name=f"{index}.decision",
                event_type="rejection",
                decision_id=cluster_id,
                driver_key=driver_key,
                index_name=index,
                reason_codes=tuple(decision_data["gates_failed"]),
                created_at=moment,
            )

        if index == "sensex":
            main_agent = self.registry.agents[f"{index}.main_index"]
            assert isinstance(main_agent, IndexMainAgent)
            shadow_proposal = {
                "index": index,
                "instrument": "NONE",
                "lots": 0,
                "expiry": "unavailable",
                "strike": 0.0,
                "option_type": "NONE",
                "delta_target": 0.0,
                "premium_outlay": 0.0,
            }
            main_decision = main_agent.compute(
                {
                    "proposal": shadow_proposal,
                    "index": index,
                    "book_context": self._book_context(),
                },
                moment,
            )
            if not self.replay_mode:
                self.ledger.record_event(
                    self.session_id,
                    agent_name=f"{index}.main_index",
                    event_type="rejection",
                    decision_id=cluster_id,
                    driver_key=driver_key,
                    index_name=index,
                    reason_codes=tuple(main_decision.reason_codes),
                    created_at=moment,
                )
            shadow = self._save_sensex_shadow(
                cluster_id,
                driver_key,
                items,
                rsi_snapshot,
                False,
                risk_data["reason_codes"],
                decision_data["gates_failed"],
                main_decision.reason_codes,
                moment,
            )
            self.results.extend(
                [
                    {"output_type": "ClusterSignal", "output": cluster_data},
                    {"output_type": "RiskAssessment", "output": risk_data},
                    {"output_type": "OpportunityDecision", "output": decision_data},
                    {"output_type": "SensexShadowDecision", "output": shadow.to_dict()},
                ]
            )
            return None

        proposal, _ = self._agent(
            f"{index}.position_calculation",
            {
                "decision": decision.to_dict(),
                "risk": risk.to_dict(),
                "signals": signals,
                "chain": self.chain_fixtures[index].to_dict(),
                "config": self._config_payload(),
            },
        )
        proposal_data = proposal.to_dict()
        await self._publish("proposal", proposal_data, "bus.proposal")
        self.ledger.record_event(
            self.session_id,
            agent_name=f"{index}.position_calculation",
            event_type="proposal",
            decision_id=contract_id(proposal_data),
            proposal_id=contract_id(proposal_data),
            driver_key=driver_key,
            index_name=index,
            created_at=to_utc(self.now_fn()),
        )

        index_decision, _ = self._agent(
            f"{index}.main_index",
            {
                "proposal": proposal.to_dict(),
                "index": index,
                "book_context": self._book_context(),
            },
        )
        main_agent = self.registry.agents[f"{index}.main_index"]
        assert isinstance(main_agent, IndexMainAgent)
        main_agent.record(index_decision)
        index_data = index_decision.to_dict()
        await self._publish("index_decision", index_data, "bus.index_decision")
        self.ledger.record_event(
            self.session_id,
            agent_name=f"{index}.main_index",
            event_type="approval" if index_data["verdict"] != "reject" else "rejection",
            decision_id=contract_id(index_data),
            proposal_id=contract_id(proposal_data),
            driver_key=driver_key,
            index_name=index,
            reason_codes=tuple(index_data["reason_codes"]),
            created_at=moment,
        )

        proposal_id = contract_id(proposal_data)
        explanation_payload: dict[str, Any] | None = None
        if index in STAGE7_INDICES:
            if rsi_snapshot is None:
                raise RuntimeError(f"{index} decision has no labelled RSI snapshot")
            explanation_payload = {
                "items": items,
                "rsi": rsi_snapshot,
                "risk_reasons": list(risk_data["reason_codes"]),
                "decision_reasons": list(decision_data["gates_failed"]),
                "main_index_reasons": list(index_data["reason_codes"]),
            }

        direction_total = sum(
            int(item.get("direction", 0)) * float(item.get("weight", 1.0)) for item in signals
        )
        sign = 1 if direction_total > 0 else -1 if direction_total < 0 else 0
        liquidity = 1.0 / (float(proposal_data.get("expected_slippage", 0.01)) + 0.01)
        sensitivity = abs(float(proposal_data.get("delta_target", 0.0)))

        self.results.extend(
            [
                {"output_type": "ClusterSignal", "output": cluster_data},
                {"output_type": "RiskAssessment", "output": risk_data},
                {"output_type": "OpportunityDecision", "output": decision_data},
                {"output_type": "TradeProposal", "output": proposal_data},
                {"output_type": "IndexDecision", "output": index_data},
            ]
        )
        return {
            "index": index,
            "driver_key": driver_key,
            "sign": sign,
            "liquidity": liquidity,
            "sensitivity": sensitivity,
            "decision": index_data,
            "proposal": proposal_data,
            "risk": risk_data,
            "decision_contract": decision_data,
            "cluster": cluster_data,
            "decision_id": contract_id(index_data),
            "proposal_id": proposal_id,
            "explanation": explanation_payload,
        }

    async def _resolve_central(self, candidates: list[dict[str, Any]]) -> None:
        """Collapse candidates, clear what survives, intercept everything else."""
        if not candidates:
            return
        central = self.registry.agents["central.central_main"]
        assert isinstance(central, CentralAgent)
        created = to_utc(self.now_fn())
        outcome = central.collapse(candidates, created)
        collapse_reasons: dict[str, set[str]] = {}
        for suppressed in outcome.suppressed:
            collapse_reasons.setdefault(suppressed.decision_id, set()).add(suppressed.reason_code)
        for decision_id in outcome.conflicts:
            collapse_reasons.setdefault(decision_id, set()).add("COLLAPSE_CONFLICT")

        if not self.replay_mode:
            for suppressed in outcome.suppressed:
                self.db.save_collapse_record(
                    self.session_id,
                    driver_key=suppressed.driver_key,
                    survivor_decision_id=suppressed.survivor_decision_id,
                    suppressed_decision_id=suppressed.decision_id,
                    reason_code=suppressed.reason_code,
                    created_at=created,
                )
                self.ledger.record_event(
                    self.session_id,
                    agent_name="central.central_main",
                    event_type="collapse",
                    decision_id=suppressed.decision_id,
                    driver_key=suppressed.driver_key,
                    reason_codes=(suppressed.reason_code,),
                    created_at=created,
                )

        for candidate in sorted(
            candidates,
            key=lambda item: (str(item["driver_key"]), str(item["index"]), str(item["decision_id"])),
        ):
            decision_id = str(candidate["decision_id"])
            inputs = {
                "decision": candidate["decision"],
                "proposal": candidate["proposal"],
                "portfolio_context": self._portfolio_context(),
                "driver_key": candidate["driver_key"],
                "sign": candidate["sign"],
                "liquidity": candidate["liquidity"],
                "sensitivity": candidate["sensitivity"],
                "collapse": outcome.to_dict(),
            }
            clearance, _ = self._agent("central.central_main", inputs)
            clearance_data = clearance.to_dict()
            await self._publish("clearance", clearance_data, "bus.clearance")
            reasons = tuple(
                str(code)
                for code in clearance_data["portfolio_context"].get("veto_reason_codes", [])
            )
            moment = to_utc(self.now_fn())
            explanation = candidate.get("explanation")
            if str(candidate["index"]) in STAGE7_INDICES and explanation is not None:
                central_reasons = sorted(
                    set(reasons) | collapse_reasons.get(decision_id, set())
                )
                self._save_index_explanation(
                    str(candidate["index"]),
                    str(candidate["proposal_id"]),
                    decision_id,
                    str(candidate["driver_key"]),
                    explanation["items"],
                    explanation["rsi"],
                    explanation["risk_reasons"],
                    explanation["decision_reasons"],
                    explanation["main_index_reasons"],
                    central_reasons,
                    moment,
                )

            if not self.replay_mode:
                self.db.save_portfolio_limit_decision(
                    self.session_id,
                    decision_id=decision_id,
                    cleared=clearance.cleared,
                    reason_codes=reasons,
                    size_multiplier=clearance.resize_factor,
                    created_at=moment,
                )
                self.ledger.record_event(
                    self.session_id,
                    agent_name="central.central_main",
                    event_type="approval" if clearance.cleared else "veto",
                    decision_id=decision_id,
                    proposal_id=str(candidate["proposal"].get("instrument", "")),
                    driver_key=str(candidate["driver_key"]),
                    index_name=str(candidate["index"]),
                    reason_codes=reasons,
                    created_at=moment,
                )
            self.results.append(
                {"output_type": "PortfolioClearance", "output": clearance_data}
            )

            if clearance.cleared:
                execution, _ = self._agent(
                    "place_trade.place_trade",
                    {
                        "clearance": clearance_data,
                        "index_decision": candidate["decision"],
                        "proposal": candidate["proposal"],
                    },
                )
                report = execution.to_dict()
                if not self.replay_mode:
                    self.db.save_execution_report(
                        self.session_id,
                        client_order_id=report["client_order_id"],
                        broker_order_id=report["broker_order_id"],
                        state=report["state"],
                        filled_qty=report["filled_qty"],
                        avg_price=report["avg_price"],
                        slippage=report["slippage"],
                        created_at=execution.created_at,
                    )
                    self.ledger.record_outcome(
                        self.session_id,
                        decision_id=decision_id,
                        realised_pnl=0.0,
                        outcome_source="dry_run",
                        outcome_label="dry_run",
                        created_at=moment,
                    )
                await self._publish("execution", report, "bus.execution")
                self.results.append({"output_type": "ExecutionReport", "output": report})
                continue

            client_id = "blocked-" + content_key(
                central.prompt_version, central.model_id,
                {
                    "session_id": self.session_id,
                    "decision": candidate["decision"],
                    "reasons": reasons,
                },
            )[:24]
            intercepted = {
                "client_order_id": client_id,
                "decision_id": decision_id,
                "index": candidate["index"],
                "state": "rejected",
                "reason_codes": list(reasons),
                "created_at": moment.isoformat(),
                "execution_report": None,
            }
            if not self.replay_mode:
                self.db.save_intercepted_order(
                    self.session_id,
                    client_order_id=client_id,
                    decision_id=decision_id,
                    proposal_id=str(candidate["proposal"].get("instrument", "")),
                    state="rejected",
                    reason_codes=reasons,
                    created_at=moment,
                    metadata={"index": candidate["index"], "order_placed": False},
                )
                self.ledger.record_event(
                    self.session_id,
                    agent_name="place_trade.place_trade",
                    event_type="rejection",
                    decision_id=decision_id,
                    driver_key=str(candidate["driver_key"]),
                    index_name=str(candidate["index"]),
                    reason_codes=reasons,
                    created_at=moment,
                )
                self.latency.record(
                    "central.intercepted_order", moment,
                    metadata={"decision_id": decision_id, "order_placed": False},
                )
            await self._publish("intercepted_order", intercepted, "bus.intercepted_order")
            self.results.append({"output_type": "InterceptedOrder", "output": intercepted})

    def _agent(self, address: str, inputs: dict[str, Any]) -> tuple[Any, bool]:
        agent = self.registry.agents[address]
        return agent.run(
            inputs,
            db=self.db,
            session_id=self.session_id,
            sequence=self._next(),
            now_fn=self.now_fn,
            cache_only=self.replay_mode,
        )

    def record_exit(self, reason: str) -> dict[str, Any]:
        """Exit path is recorded, never approved and never sent as an order."""
        if not self.exit_handling:
            raise RuntimeError("exit handling is disabled")
        agent = self.registry.agents["place_trade.place_trade"]
        assert isinstance(agent, PlaceTradeAgent)
        return agent.record_exit(
            {"reason": reason, "session_id": self.session_id, "bypass": "approval_chain"},
            db=self.db,
            session_id=self.session_id,
            sequence=self._next(),
            now_fn=self.now_fn,
        )

    def replay(self, session_id: str) -> list[dict[str, Any]]:
        """Rebuild decisions from stored inputs. No classifier or model is called."""
        rows = self.db.agent_outputs_for(session_id)
        results: list[dict[str, Any]] = []
        for row in rows:
            inputs = canonical_json(json.loads(row["inputs_json"]))
            recomputed = hashlib.sha256(
                f"{row['prompt_version']}\x1f{row['model_id']}\x1f{inputs}".encode()
            ).hexdigest()
            if recomputed != row["cache_key"]:
                raise ReplayMismatch(
                    f"{row['output_type']}: stored key {row['cache_key']} != {recomputed}"
                )
            results.append(
                {
                    "output_type": row["output_type"],
                    "agent_name": row["agent_name"],
                    "output": canonical_json(json.loads(row["output_json"])),
                }
            )
        for row in self.db.nifty_contexts_for(session_id):
            results.append(
                {
                    "output_type": "NiftyContext",
                    "agent_name": "nifty.enrichment",
                    "output": canonical_json(dict(row)),
                }
            )
        for row in self.db.proposal_explanations_for(session_id):
            results.append(
                {
                    "output_type": "NiftyProposalExplanation",
                    "agent_name": "nifty.explanation",
                    "output": canonical_json(dict(row)),
                }
            )
        for row in self.db.banknifty_contexts_for(session_id):
            results.append(
                {
                    "output_type": "BankniftyContext",
                    "agent_name": "banknifty.enrichment",
                    "output": canonical_json(dict(row)),
                }
            )
        for row in self.db.banknifty_proposal_explanations_for(session_id):
            results.append(
                {
                    "output_type": "BankniftyProposalExplanation",
                    "agent_name": "banknifty.explanation",
                    "output": canonical_json(dict(row)),
                }
            )
        for row in self.db.finnifty_contexts_for(session_id):
            results.append(
                {
                    "output_type": "FinniftyContext",
                    "agent_name": "finnifty.enrichment",
                    "output": canonical_json(dict(row)),
                }
            )
        for row in self.db.finnifty_proposal_explanations_for(session_id):
            results.append(
                {
                    "output_type": "FinniftyProposalExplanation",
                    "agent_name": "finnifty.explanation",
                    "output": canonical_json(dict(row)),
                }
            )
        for row in self.db.sensex_contexts_for(session_id):
            results.append(
                {
                    "output_type": "SensexContext",
                    "agent_name": "sensex.enrichment",
                    "output": canonical_json(dict(row)),
                }
            )
        for row in self.db.sensex_shadow_decisions_for(session_id):
            results.append(
                {
                    "output_type": "SensexShadowDecision",
                    "agent_name": "sensex.shadow",
                    "output": canonical_json(dict(row)),
                }
            )
        return results


__all__ = [
    "ACTIVE_INDICES",
    "ALL_INDICES",
    "SHADOW_INDICES",
    "AgentRegistry",
    "IntradaySession",
    "LsegNewsPollSource",
    "NewsPollSource",
    "ReplayMismatch",
    "SyntheticNewsSource",
    "build_registry",
    "config_digest",
    "default_chain",
]
