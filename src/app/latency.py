"""Latency recording at every hop, always stamped in UTC.

BaseAgent records its own invocations. This module covers the non-agent hops:
bus publication, recovery, and the session pipeline. Timestamps and elapsed
time both come from the same injected UTC clock, so a frozen clock is honest.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from .clock import now_utc, to_utc


@dataclass(frozen=True)
class LatencyRecord:
    hop: str
    latency_ms: float
    created_at: datetime
    metadata: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "hop": self.hop,
            "latency_ms": round(self.latency_ms, 3),
            "created_at": self.created_at.isoformat(),
            "metadata": dict(self.metadata),
        }


class LatencyRecorder:
    """Write latency rows for one session into the single-writer database."""

    def __init__(self, db: Any, session_id: str, *, now_fn: Any = now_utc) -> None:
        self.db = db
        self.session_id = session_id
        self.now_fn = now_fn

    def record(
        self, hop: str, started: datetime, *, metadata: dict[str, Any] | None = None
    ) -> LatencyRecord:
        ended = to_utc(self.now_fn())
        latency_ms = (ended - to_utc(started)).total_seconds() * 1000
        record = LatencyRecord(hop, latency_ms, ended, metadata or {})
        self.db.save_latency(
            self.session_id,
            hop,
            record.latency_ms,
            record.created_at,
            record.metadata,
        )
        return record

    @contextmanager
    def measure(
        self, hop: str, *, metadata: dict[str, Any] | None = None
    ) -> Iterator[None]:
        started = to_utc(self.now_fn())
        try:
            yield
        finally:
            self.record(hop, started, metadata=metadata)
