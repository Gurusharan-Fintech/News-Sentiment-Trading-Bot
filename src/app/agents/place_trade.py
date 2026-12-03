"""Dry-run Place Trade Agent. No broker network call exists in this module.

Stage 5 records what an order would look like: an idempotent client id and an
`ExecutionReport` row. It does not reach Dhan, MegaBull or an exchange, and it
does not create a simulated fill. Exits bypass approval by design, but this
stage only records the exit path.

What this module does not do: it does not send, modify or cancel an order.
"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from ..clock import to_utc
from .base import BaseAgent, ExecutionReport, canonical_json, content_key


class PlaceTradeAgent(BaseAgent):
    """Produce deterministic dry-run execution reports only."""

    output_type = "ExecutionReport"

    def __init__(self, name: str = "place_trade.place_trade") -> None:
        super().__init__(name, model_id="dry-run-1")

    @property
    def contract_class(self) -> type[ExecutionReport]:
        return ExecutionReport

    def compute(self, inputs: dict[str, Any], created_at: datetime) -> ExecutionReport:
        clearance = inputs["clearance"]
        decision = inputs["index_decision"]
        proposal = inputs["proposal"]
        client_id = "dry-" + content_key(self.prompt_version, self.model_id, inputs)[:24]
        final_size = min(
            int(decision["final_size"]),
            int(proposal["lots"]),
            int(int(decision["final_size"]) * float(clearance["resize_factor"])),
        )
        if not clearance["cleared"] or final_size <= 0:
            return ExecutionReport(
                client_order_id=client_id,
                broker_order_id="NONE",
                state="rejected",
                filled_qty=0,
                avg_price=0.0,
                slippage=0.0,
                created_at=created_at,
            )
        return ExecutionReport(
            client_order_id=client_id,
            broker_order_id="NONE",
            state="dry_run",
            filled_qty=0,
            avg_price=0.0,
            slippage=float(proposal["expected_slippage"]),
            created_at=created_at,
        )

    def record_exit(
        self,
        inputs: dict[str, Any],
        *,
        db: Any,
        session_id: str,
        sequence: int,
        now_fn: Any,
    ) -> dict[str, Any]:
        """Record the exit bypass without creating any order."""
        created = to_utc(now_fn())
        output = {
            "path": "EXIT_BYPASS_APPROVAL",
            "client_order_id": "exit-" + content_key(
                self.prompt_version, "exit-path-1", inputs
            )[:24],
            "broker_order_id": "NONE",
            "state": "recorded_only",
            "reason": "Stage 5 records exits; no exit order is placed",
            "created_at": created.isoformat(),
        }
        key = content_key(self.prompt_version, "exit-path-1", inputs)
        db.save_agent_output(
            cache_key=key,
            session_id=session_id,
            sequence=sequence,
            agent_name=self.name,
            output_type="ExitPath",
            prompt_version=self.prompt_version,
            model_id="exit-path-1",
            inputs_json=canonical_json(inputs),
            output_json=canonical_json(output),
            created_at=created,
        )
        db.save_latency(
            session_id,
            self.name + ".exit_path",
            0.0,
            created,
            {"cached": False, "order_placed": False},
        )
        return json.loads(json.dumps(output))


__all__ = ["PlaceTradeAgent"]
