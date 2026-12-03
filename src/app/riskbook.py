"""Portfolio-level risk limits, enforced before any order.

This is the independent central veto. It reads only the proposal and the
portfolio context supplied by the orchestrator. It makes no network call, reads
no broker state and never increases size. Every limit is mechanical, so a
breach produces a stable reason code in the ledger.

What this module does not do: it does not classify, decide, collapse, place an
order or change any limit in config.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class RiskVerdict:
    """The result of one portfolio check. Size can only move down."""

    cleared: bool
    reason_codes: tuple[str, ...]
    size_multiplier: float


class PortfolioRiskBook:
    """A deterministic check over the limits in `config/risk.toml`."""

    def __init__(self, limits: dict[str, Any]) -> None:
        self.limits = dict(limits)

    def _limit(self, name: str, default: float) -> float:
        value = self.limits.get(name, default)
        try:
            return float(value)
        except (TypeError, ValueError):
            return default

    def check(
        self,
        *,
        decision: dict[str, Any],
        proposal: dict[str, Any],
        portfolio_context: dict[str, Any],
        collapse_size: int = 1,
    ) -> RiskVerdict:
        """Return a veto and a down-only multiplier for one proposal."""
        reasons: list[str] = []

        if str(decision.get("verdict")) == "reject" or int(decision.get("final_size", 0)) <= 0:
            reasons.append("INDEX_REJECT")
        if portfolio_context.get("halted") or not portfolio_context.get("entries_allowed", False):
            reasons.append("NO_TRADE")
        if str(portfolio_context.get("state", "NO_TRADE")) == "RECOVERY":
            reasons.append("RECOVERY_BLOCK")
        if not portfolio_context.get("flat", False):
            reasons.append("NOT_FLAT")

        daily_loss = float(portfolio_context.get("daily_loss_pct", 0.0))
        if daily_loss >= self._limit("daily_loss_halt_pct", 100.0):
            reasons.append("DAILY_LOSS_HALT")

        open_positions = int(portfolio_context.get("open_positions", 0))
        max_positions = int(self._limit("max_concurrent_positions", 1))
        if open_positions >= max_positions:
            reasons.append("MAX_POSITIONS")

        cluster_positions = int(collapse_size)
        max_cluster = int(self._limit("max_positions_per_cluster", 1))
        if cluster_positions > max_cluster:
            reasons.append("MAX_POSITIONS_PER_CLUSTER")

        daily_trades = int(portfolio_context.get("daily_trades", 0))
        max_trades = int(self._limit("max_trades_per_day", 4))
        if daily_trades >= max_trades:
            reasons.append("MAX_TRADES")

        if int(portfolio_context.get("consecutive_losses", 0)) >= int(
            self._limit("consecutive_loss_halt", 3)
        ):
            reasons.append("CONSECUTIVE_LOSS_HALT")
        if int(portfolio_context.get("consecutive_rejects", 0)) >= int(
            self._limit("consecutive_reject_halt", 2)
        ):
            reasons.append("CONSECUTIVE_REJECT_HALT")

        capital = self._limit("capital_inr", 0.0)
        premium_cap = capital * self._limit("max_premium_per_trade_pct", 100.0) / 100.0
        if premium_cap > 0 and float(proposal.get("premium_outlay", 0.0)) > premium_cap:
            reasons.append("PREMIUM_PER_TRADE")

        proposal_lots = int(proposal.get("lots", 0))
        decision_size = int(decision.get("final_size", 0))
        size_ratio = (decision_size / proposal_lots) if proposal_lots else 0.0
        multiplier = 1.0
        if proposal_lots <= 0 or decision_size <= 0:
            reasons.append("INVALID_SIZE")
        for candidate in (size_ratio, portfolio_context.get("risk_multiplier", 1.0)):
            if candidate is None:
                continue
            value = float(candidate)
            multiplier = min(multiplier, max(0.0, value))

        cleared = not reasons and multiplier > 0
        return RiskVerdict(cleared, tuple(sorted(set(reasons))), round(multiplier, 4))


__all__ = ["PortfolioRiskBook", "RiskVerdict"]
