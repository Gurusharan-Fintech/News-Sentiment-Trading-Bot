"""Command-line entry point. Stage 2: configuration check only.

`python -m src.app.main --check` loads the paper configuration and prints what
it resolved. Any other argument is a usage error. There is no trading path in
this module and there will not be one; execution arrives in Stage 5.

Exit codes: 0 check passed, 1 configuration invalid, 2 usage.
"""

from __future__ import annotations

import sys

from .config import AppConfig, ConfigError, load_config

USAGE = "usage: python -m src.app.main --check"

# Stage 2 has no environment switch on the command line. Paper is the only
# environment this stage may load, and `rules.md` 1.9 requires written approval
# before anything else is even considered.
CHECK_ENV = "paper"


def _num(value: float) -> str:
    """Format a whole-rupee amount without an exponent or a trailing .0."""
    if value == int(value):
        return str(int(value))
    return f"{value:g}"


def _pct(value: float) -> str:
    """Format a percentage to two decimals, so 2.0 reads as 2.00."""
    return f"{value:.2f}"


def _format_check(config: AppConfig) -> str:
    app = config.app
    lines = [
        "lseg-news-trader config check",
        f"  environment : {app.environment}",
        f"  broker      : {app.broker}",
        f"  timezone    : {app.timezone}",
        f"  capital_inr : {_num(config.risk.limits.capital_inr)}",
        "",
        "indices",
    ]

    name_width = max(len(name) for name in config.indices)
    ric_width = max(len(spec.ric) for spec in config.indices.values())
    lines.append(
        f"  {'name':<{name_width}}  {'ric':<{ric_width}}  {'lot':>3}  tradable  shadow  weekly"
    )
    for name, spec in config.indices.items():
        lines.append(
            f"  {name:<{name_width}}  {spec.ric:<{ric_width}}  {spec.lot_size:>3}  "
            f"{'yes' if spec.tradable else 'no':<8}  {'yes' if spec.shadow else 'no':<6}  "
            f"{spec.weekly}"
        )

    limits = config.risk.limits
    lines += [
        "",
        "risk limits",
        f"  risk_per_trade_pct        : {_pct(limits.risk_per_trade_pct)}",
        f"  max_premium_per_trade_pct : {_pct(limits.max_premium_per_trade_pct)}",
        f"  max_concurrent_positions  : {limits.max_concurrent_positions}",
        f"  max_positions_per_cluster : {limits.max_positions_per_cluster}",
        f"  max_trades_per_day        : {limits.max_trades_per_day}",
        f"  daily_loss_halt_pct       : {_pct(limits.daily_loss_halt_pct)}",
        f"  consecutive_loss_halt     : {limits.consecutive_loss_halt}",
        f"  consecutive_reject_halt   : {limits.consecutive_reject_halt}",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    """Run one command. Returns the process exit code."""
    args = sys.argv[1:] if argv is None else argv

    if args != ["--check"]:
        print(USAGE, file=sys.stderr)
        return 2

    try:
        config = load_config(CHECK_ENV)
    except ConfigError as exc:
        print(f"config error: {exc}", file=sys.stderr)
        return 1

    print(_format_check(config))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
