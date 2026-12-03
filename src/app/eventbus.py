"""The one in-process event bus.

External LSEG news arrives by 20 second poll because there is no push feed.
Inside this process every hand-off is an event: story, cluster, proposal,
decision, clearance and execution. The bus is an asyncio queue per topic, so
the agents never call one another directly.

What this module does not do: it does not persist, classify or trade. The
orchestrator records latency for each publication.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from .clock import now_utc, to_utc


@dataclass(frozen=True)
class BusEvent:
    topic: str
    session_id: str
    payload: dict[str, Any]
    created_at: datetime

    def __post_init__(self) -> None:
        object.__setattr__(self, "created_at", to_utc(self.created_at))

    def to_dict(self) -> dict[str, Any]:
        return {
            "topic": self.topic,
            "session_id": self.session_id,
            "payload": dict(self.payload),
            "created_at": self.created_at.isoformat(),
        }


class EventBus:
    """A queue-per-topic bus with an in-memory record of every publication."""

    def __init__(self, session_id: str, *, now_fn: Any = now_utc) -> None:
        self.session_id = session_id
        self.now_fn = now_fn
        self._queues: dict[str, asyncio.Queue[BusEvent]] = {}
        self._events: list[BusEvent] = []

    def queue_for(self, topic: str) -> asyncio.Queue[BusEvent]:
        if topic not in self._queues:
            self._queues[topic] = asyncio.Queue()
        return self._queues[topic]

    async def publish(self, topic: str, payload: dict[str, Any]) -> BusEvent:
        event = BusEvent(
            topic=topic,
            session_id=self.session_id,
            payload=dict(payload),
            created_at=to_utc(self.now_fn()),
        )
        self._events.append(event)
        await self.queue_for(topic).put(event)
        return event

    async def drain(self, topic: str) -> list[BusEvent]:
        """Return everything already queued on a topic, without waiting."""
        queue = self.queue_for(topic)
        drained: list[BusEvent] = []
        while not queue.empty():
            drained.append(queue.get_nowait())
        return drained

    def events(self) -> tuple[BusEvent, ...]:
        return tuple(self._events)
