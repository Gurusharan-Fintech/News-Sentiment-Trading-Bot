"""Stage 6 per-agent performance ledger.

The ledger records proposals, approvals, rejections, veto reason codes,
collapse outcomes, latency and realised outcomes. With no real fills, an outcome
must be labelled `fixture` or `dry_run`. A live P and L label is rejected, so
this module cannot quietly claim a result the system never produced.

What this module does not do: it does not trade, decide, call a broker, or
invent an outcome when none was supplied.
"""

from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from .clock import now_utc, to_utc

EVENT_TYPES = frozenset(
    {
        "proposal",
        "approval",
        "rejection",
        "veto",
        "collapse",
        "health",
        "exit",
    }
)


@dataclass(frozen=True)
class AgentLedgerRow:
    """One agent's summary over the requested UTC window."""

    agent_name: str
    proposals: int
    approvals: int
    rejections: int
    vetoes: int
    collapses: int
    avg_latency_ms: float
    realised_pnl: float
    outcome_labels: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "agent_name": self.agent_name,
            "proposals": self.proposals,
            "approvals": self.approvals,
            "rejections": self.rejections,
            "vetoes": self.vetoes,
            "collapses": self.collapses,
            "avg_latency_ms": round(self.avg_latency_ms, 3),
            "realised_pnl": round(self.realised_pnl, 4),
            "outcome_labels": list(self.outcome_labels),
        }


class Ledger:
    """A thin writer and summariser over the Stage 6 ledger tables."""

    def __init__(self, db: Any, *, now_fn: Any = now_utc) -> None:
        self.db = db
        self.now_fn = now_fn

    def record_event(
        self,
        session_id: str,
        *,
        agent_name: str,
        event_type: str,
        decision_id: str = "",
        proposal_id: str = "",
        index_name: str = "",
        driver_key: str = "",
        reason_codes: tuple[str, ...] = (),
        metadata: dict[str, Any] | None = None,
        created_at: datetime | None = None,
    ) -> None:
        if event_type not in EVENT_TYPES:
            raise ValueError(f"unknown ledger event type {event_type!r}")
        moment = to_utc(created_at or self.now_fn())
        self.db.save_ledger_event(
            session_id,
            agent_name=agent_name,
            event_type=event_type,
            created_at=moment,
            decision_id=decision_id,
            proposal_id=proposal_id,
            index_name=index_name,
            driver_key=driver_key,
            reason_codes=reason_codes,
            metadata=metadata,
        )

    def record_outcome(
        self,
        session_id: str,
        *,
        decision_id: str,
        realised_pnl: float,
        outcome_source: str,
        outcome_label: str,
        created_at: datetime | None = None,
    ) -> None:
        moment = to_utc(created_at or self.now_fn())
        self.db.save_ledger_outcome(
            session_id,
            decision_id=decision_id,
            realised_pnl=realised_pnl,
            outcome_source=outcome_source,
            outcome_label=outcome_label,
            created_at=moment,
        )

    def summary(self, *, days: int = 7) -> list[dict[str, Any]]:
        """Return a per-agent summary over a UTC window ending at `now_fn()`."""
        if days <= 0:
            raise ValueError("days must be positive")
        moment = to_utc(self.now_fn())
        end = moment + timedelta(microseconds=1)
        start = moment - timedelta(days=days)
        totals: dict[str, dict[str, Any]] = defaultdict(
            lambda: {
                "proposals": 0,
                "approvals": 0,
                "rejections": 0,
                "vetoes": 0,
                "collapses": 0,
                "latencies": [],
                "pnl": 0.0,
                "labels": set(),
            }
        )

        decision_agent: dict[str, str] = {}
        for row in self.db.ledger_events_between(start, end):
            agent = str(row["agent_name"])
            bucket = totals[agent]
            event_type = str(row["event_type"])
            if event_type == "proposal":
                bucket["proposals"] += 1
            elif event_type == "approval":
                bucket["approvals"] += 1
            elif event_type == "rejection":
                bucket["rejections"] += 1
            elif event_type == "veto":
                bucket["vetoes"] += 1
            reasons = json.loads(str(row["reason_codes_json"] or "[]"))
            if any(str(code).startswith("COLLAPSED_INTO") for code in reasons):
                bucket["collapses"] += 1
            decision_id = str(row["decision_id"] or "")
            if decision_id:
                decision_agent.setdefault(decision_id, agent)

        for row in self.db.latency_between(start, end):
            hop = str(row["hop"])
            for agent, bucket in totals.items():
                if hop == agent or hop.startswith(agent + "."):
                    bucket["latencies"].append(float(row["latency_ms"]))

        for row in self.db.ledger_outcomes_between(start, end):
            agent = decision_agent.get(str(row["decision_id"]), "unattributed")
            bucket = totals[agent]
            bucket["pnl"] += float(row["realised_pnl"])
            bucket["labels"].add(str(row["outcome_label"]))

        rows = [
            AgentLedgerRow(
                agent_name=agent,
                proposals=int(bucket["proposals"]),
                approvals=int(bucket["approvals"]),
                rejections=int(bucket["rejections"]),
                vetoes=int(bucket["vetoes"]),
                collapses=int(bucket["collapses"]),
                avg_latency_ms=(
                    sum(bucket["latencies"]) / len(bucket["latencies"])
                    if bucket["latencies"]
                    else 0.0
                ),
                realised_pnl=float(bucket["pnl"]),
                outcome_labels=tuple(sorted(bucket["labels"])),
            ).to_dict()
            for agent, bucket in sorted(totals.items())
        ]
        return rows


__all__ = ["EVENT_TYPES", "AgentLedgerRow", "Ledger"]
