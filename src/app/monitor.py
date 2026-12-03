"""Stage 6 central health monitor.

The monitor observes and raises alerts. On a hard failure it halts new entries
and keeps exit handling alive. It never rewrites trading logic, never changes
risk limits and never reconnects on a SLOW probe. The broker health object is a
local stub with no network client and no order method that could be mistaken
for a live call.

What this module does not do: it does not classify, decide, trade, reconnect a
vendor session or place any order.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from .clock import now_utc, to_utc
from .session import HealthStatus

KNOWN_CONTRACTS = frozenset(
    {
        "StorySentiment",
        "ClusterSignal",
        "RiskAssessment",
        "OpportunityDecision",
        "TradeProposal",
        "IndexDecision",
        "PortfolioClearance",
        "ExecutionReport",
    }
)


class DryRunBrokerStub:
    """A local health stub. It cannot reach a broker or place an order."""

    def health_check(self) -> HealthStatus:
        return HealthStatus.OK

    def place_order(self, *args: Any, **kwargs: Any) -> None:
        raise RuntimeError("dry-run broker stub cannot place an order")


@dataclass(frozen=True)
class HealthReport:
    """One observation of all monitored components."""

    lseg: HealthStatus
    broker: HealthStatus
    agents_ok: bool
    bus_ok: bool
    latency_ok: bool
    contracts_ok: bool
    reason_codes: tuple[str, ...]

    @property
    def halted(self) -> bool:
        return any(code in {"LSEG_CLOSED", "BROKER_CLOSED", "AGENT_REGISTRY_INVALID",
                            "EVENT_BUS_FAILURE", "STALE_LATENCY", "INVALID_CONTRACT"}
                   for code in self.reason_codes)

    def to_dict(self) -> dict[str, Any]:
        return {
            "lseg": self.lseg.value,
            "broker": self.broker.value,
            "agents_ok": self.agents_ok,
            "bus_ok": self.bus_ok,
            "latency_ok": self.latency_ok,
            "contracts_ok": self.contracts_ok,
            "reason_codes": list(self.reason_codes),
            "halted": self.halted,
        }


class CentralMonitor:
    """Observe components, persist health events and halt entries when needed."""

    def __init__(
        self,
        session: Any,
        db: Any,
        *,
        now_fn: Any = now_utc,
        stale_latency_s: int = 120,
        broker_stub: DryRunBrokerStub | None = None,
    ) -> None:
        self.session = session
        self.db = db
        self.now_fn = now_fn
        self.stale_latency_s = int(stale_latency_s)
        self.broker_stub = broker_stub or DryRunBrokerStub()

    def _now(self) -> datetime:
        return to_utc(self.now_fn())

    def _event(
        self,
        component: str,
        status: str,
        created: datetime,
        *,
        detail: str = "",
        latency_ms: float = 0.0,
    ) -> None:
        self.db.save_health_event(
            self.session.session_id,
            component=component,
            status=status,
            detail=detail,
            created_at=created,
            latency_ms=latency_ms,
        )

    def _alert(
        self,
        severity: str,
        reason_code: str,
        message: str,
        created: datetime,
    ) -> None:
        self.db.save_alert(
            self.session.session_id,
            severity=severity,
            reason_code=reason_code,
            message=message,
            created_at=created,
        )

    def _agents_ok(self) -> bool:
        registry = self.session.registry
        return len(registry) == 22 and len(registry.addresses()) == 22

    def _bus_ok(self) -> bool:
        try:
            queue = self.session.bus.queue_for("health_probe")
            return queue is not None and isinstance(self.session.bus.events(), tuple)
        except Exception:  # noqa: BLE001 - a bus fault must be visible
            return False

    def _latency_ok(self, created: datetime) -> bool:
        rows = self.db.latency_for(self.session.session_id)
        if not rows:
            return True
        latest = max(to_utc(datetime.fromisoformat(str(row["created_at"]))) for row in rows)
        return (created - latest).total_seconds() <= self.stale_latency_s

    def _contracts_ok(self) -> bool:
        for row in self.db.agent_outputs_for(self.session.session_id):
            output_type = str(row["output_type"])
            if output_type == "ExitPath":
                continue
            if output_type not in KNOWN_CONTRACTS:
                return False
            try:
                payload = json.loads(row["output_json"])
                to_utc(datetime.fromisoformat(str(payload["created_at"])))
            except Exception:  # noqa: BLE001 - invalid contract must halt entries
                return False
        return True

    def check(
        self,
        lseg_status: HealthStatus = HealthStatus.OK,
        broker_status: HealthStatus | None = None,
    ) -> HealthReport:
        """Run one observation. SLOW alerts; CLOSED and hard faults halt entries."""
        created = self._now()
        broker_status = broker_status or self.broker_stub.health_check()
        reasons: list[str] = []

        self._event("lseg", lseg_status.value, created)
        if lseg_status is HealthStatus.SLOW:
            reasons.append("LSEG_SLOW")
            self._alert("warning", "LSEG_SLOW", "LSEG probe was slow; no reconnect", created)
        elif lseg_status is HealthStatus.CLOSED:
            reasons.append("LSEG_CLOSED")
            self._alert("critical", "LSEG_CLOSED", "LSEG session closed; entries halted", created)

        self._event("broker_stub", broker_status.value, created)
        if broker_status is HealthStatus.CLOSED:
            reasons.append("BROKER_CLOSED")
            self._alert("critical", "BROKER_CLOSED", "broker stub closed; entries halted", created)

        agents_ok = self._agents_ok()
        self._event("agents", "ok" if agents_ok else "closed", created)
        if not agents_ok:
            reasons.append("AGENT_REGISTRY_INVALID")
            self._alert("critical", "AGENT_REGISTRY_INVALID", "registry is not 22 agents", created)

        bus_ok = self._bus_ok()
        self._event("event_bus", "ok" if bus_ok else "closed", created)
        if not bus_ok:
            reasons.append("EVENT_BUS_FAILURE")
            self._alert("critical", "EVENT_BUS_FAILURE", "event bus did not answer", created)

        latency_ok = self._latency_ok(created)
        self._event("latency", "ok" if latency_ok else "stale", created)
        if not latency_ok:
            reasons.append("STALE_LATENCY")
            self._alert("critical", "STALE_LATENCY", "no fresh latency record", created)

        contracts_ok = self._contracts_ok()
        self._event("contracts", "ok" if contracts_ok else "invalid", created)
        if not contracts_ok:
            reasons.append("INVALID_CONTRACT")
            self._alert("critical", "INVALID_CONTRACT", "stored contract failed validation", created)

        hard = {
            "LSEG_CLOSED",
            "BROKER_CLOSED",
            "AGENT_REGISTRY_INVALID",
            "EVENT_BUS_FAILURE",
            "STALE_LATENCY",
            "INVALID_CONTRACT",
        }
        if any(code in hard for code in reasons):
            if "LSEG_CLOSED" in reasons:
                self.session.begin_recovery("LSEG_CLOSED")
            else:
                self.session.halt("MONITOR_HALT:" + ",".join(sorted(set(reasons) & hard)))

        return HealthReport(
            lseg=lseg_status,
            broker=broker_status,
            agents_ok=agents_ok,
            bus_ok=bus_ok,
            latency_ok=latency_ok,
            contracts_ok=contracts_ok,
            reason_codes=tuple(sorted(set(reasons))),
        )


__all__ = ["CentralMonitor", "DryRunBrokerStub", "HealthReport"]
