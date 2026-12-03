"""Typed RSI boundary for the Decision Agent.

RSI is the only technical gate. This module supplies the value and its source
label; it does not decide, set direction or resize anything. Stage 7A has a
fixture implementation only. A stored-context provider is allowed by the label
set but is not built here, because no verified stored RSI series exists yet.

What this module does not do: it does not read a broker feed, compute other
indicators or place an order.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Protocol

from ..clock import UTC, to_utc

SOURCE_LABELS = ("fixture", "stored_context")


class RsiSourceError(ValueError):
    """An RSI value or source label is not allowed."""


@dataclass(frozen=True)
class RsiSnapshot:
    """One labelled RSI value at one UTC instant."""

    index: str
    value: float
    source: str
    as_of: datetime

    def __post_init__(self) -> None:
        if self.source not in SOURCE_LABELS:
            raise RsiSourceError(f"RSI source must be one of {SOURCE_LABELS}, got {self.source!r}")
        if not 0.0 <= float(self.value) <= 100.0:
            raise RsiSourceError(f"RSI value out of range: {self.value}")
        object.__setattr__(self, "as_of", to_utc(self.as_of))
        object.__setattr__(self, "value", round(float(self.value), 4))

    def to_dict(self) -> dict[str, Any]:
        """A JSON-safe record that always carries the source label."""
        return {
            "index": self.index,
            "value": self.value,
            "source": self.source,
            "as_of": self.as_of.isoformat(),
        }


class RsiProvider(Protocol):
    """Return one labelled RSI value for one index."""

    def value(self, index: str, as_of: datetime) -> RsiSnapshot: ...


class FixtureRsiProvider:
    """A fixed, labelled RSI value. It is never presented as market data."""

    def __init__(self, value: float = 50.0) -> None:
        snapshot = RsiSnapshot(
            "fixture-check", value, "fixture", datetime(2000, 1, 1, tzinfo=UTC)
        )
        self.value_holder = float(snapshot.value)

    def value(self, index: str, as_of: datetime) -> RsiSnapshot:
        return RsiSnapshot(index=index, value=self.value_holder, source="fixture", as_of=as_of)


__all__ = ["SOURCE_LABELS", "FixtureRsiProvider", "RsiProvider", "RsiSnapshot", "RsiSourceError"]
