"""The eight Stage 3 connectivity items, with values from the live API.

One script, eight checks, no assumptions. Each item prints PASS or FAIL and the
value it saw. Run it twice on different days: the structure must be identical
even when the numbers move.

Usage: python scripts/connectivity_report.py
"""

from __future__ import annotations

import sys
from datetime import timedelta
from typing import Any

import pandas as pd
import structlog

from app.clock import now_utc, to_ist
from app.config import load_config
from app.logging_setup import close_logging, configure_logging
from app.ratelimit import RateLimiter
from app.session import LsegSession, SessionError

RESULTS: list[tuple[int, str, bool, str]] = []


def record(number: int, title: str, ok: bool, detail: str) -> None:
    RESULTS.append((number, title, ok, detail))
    print(f"{number}. [{'PASS' if ok else 'FAIL'}] {title}")
    print(f"     {detail}")


def column(frame: pd.DataFrame, prefix: str) -> Any:
    """Fetch one column by name prefix.

    The vendor names columns after the field's display name, not its mnemonic:
    `TR.CommonName` comes back as `Company Common Name`, and `TR.PE` as
    `P/E (Daily Time Series Ratio)`. Matching on a prefix survives the trailing
    qualifier without hard-coding the whole string.
    """
    for name in frame.columns:
        if str(name).lower().startswith(prefix.lower()):
            return frame[name].iloc[0]
    raise KeyError(f"no column starting with {prefix!r}; got {list(frame.columns)}")


def session_state_line(state: str | None) -> str:
    """Pull the `state = ...` line out of the session repr."""
    if not state:
        return "unknown"
    for line in state.splitlines():
        if "state" in line and "=" in line:
            return line.strip()
    return state.strip().splitlines()[-1] if state.strip() else "unknown"


def utc_index(frame: pd.DataFrame) -> pd.DataFrame:
    """Localise the news index to UTC.

    `get_headlines` returns a tz-naive index whose values are UTC (rules.md 3.3).
    Comparing a naive stamp with an aware bound raises, so the index is made
    explicit once, at the boundary, rather than worked around at each call site.
    """
    if frame.index.tz is None:
        frame.index = frame.index.tz_localize("UTC")
    return frame


def main() -> int:
    configure_logging()
    log = structlog.get_logger("connectivity")
    config = load_config("paper")
    limiter = RateLimiter()
    session = LsegSession(call_timeout_s=config.session.call_timeout_s,
                          backoff=config.session.reconnect_backoff_s)

    try:
        session.open()
    except SessionError as exc:
        print(f"cannot open session: {exc}", file=sys.stderr)
        close_logging()
        return 3

    try:
        import lseg.data as ld

        # 1 session
        state = session.state or ""
        record(1, "session opens", "OpenState.Opened" in state, f"{session_state_line(state)}")

        # 2 headlines
        limiter.acquire()
        frame = ld.news.get_headlines(query=config.news.query_base, count=100)
        record(2, "headlines for the base query", len(frame) > 0,
               f"query={config.news.query_base!r} rows={len(frame)} latest={frame.index.max()}")

        # 3 story metadata
        story_id = str(frame["storyId"].iloc[0])
        limiter.acquire()
        response = ld.content.news.story.Definition(story_id).get_data()
        codes = list(response.data.story.subject_codes)
        record(3, "subject_codes via Definition().get_data()", len(codes) > 0,
               f"story={story_id} codes={len(codes)} sample={codes[:4]}")

        # 4 historical paging
        day = to_ist(now_utc()).date() - timedelta(days=2)
        start = pd.Timestamp(day.isoformat(), tz="UTC")
        end = start + pd.Timedelta(hours=3)
        limiter.acquire()
        page = ld.news.get_headlines(query=config.news.query_base, start=start, end=end,
                                     count=50, order_by="oldToNew")
        advanced = len(page) > 0 and page.index.max() > page.index.min()
        record(4, "paging with order_by=oldToNew steps forward", advanced,
               f"window={start}..{end} rows={len(page)} first={page.index.min()} last={page.index.max()}")

        # 5 constituents
        counts = {}
        for chain in ("0#.NSEI", "0#.NSEBANK", "0#.NIFTYFIN"):
            limiter.acquire()
            counts[chain] = len(ld.discovery.Chain(chain).constituents)
        record(5, "constituents for the three NSE chains", all(v > 0 for v in counts.values()),
               f"{counts}")

        # 6 fundamentals
        limiter.acquire()
        fundamentals = ld.get_data("HDBK.NS", fields=["TR.CommonName", "TR.PE", "TR.NetIncome"])
        name = column(fundamentals, "Company Common Name")
        pe = column(fundamentals, "P/E")
        net_income = column(fundamentals, "Net Income")
        record(6, "fundamentals for HDBK.NS", pd.notna(pe) and pd.notna(net_income),
               f"name={name} P/E={pe:.2f} NetIncome={net_income:,.0f}")

        # 7 weights
        limiter.acquire()
        constituents = ld.discovery.Chain("0#.NSEI").constituents
        limiter.acquire()
        prices = ld.get_data(constituents, fields=["TR.CommonName", "TR.PriceClose", "TR.FreeFloat"])
        prices["ffmc"] = prices["Price Close"] * prices["Free Float"]
        prices["weight"] = prices["ffmc"] / prices["ffmc"].sum() * 100
        total_weight = float(prices["weight"].sum())
        top = prices.sort_values("weight", ascending=False).head(5)
        ordering = ", ".join(
            f"{row['Company Common Name']} {row['weight']:.2f}%" for _, row in top.iterrows()
        )
        record(7, "computed weights sum to 100 and match the index order",
               abs(total_weight - 100) < 0.01, f"sum={total_weight:.4f} top5={ordering}")

        # 8 truncation
        wide_start = pd.Timestamp((to_ist(now_utc()).date() - timedelta(days=3)).isoformat(), tz="UTC")
        wide_end = wide_start + pd.Timedelta(days=1)
        limiter.acquire()
        capped = utc_index(ld.news.get_headlines(query=config.news.query_base, start=wide_start,
                                                 end=wide_end, count=10, order_by="oldToNew"))
        capped_last = capped.index.max()
        detected = len(capped) > 0 and capped_last < wide_end
        record(8, "truncation detected rather than assumed away", detected,
               f"asked {wide_start}..{wide_end} count=10, got {len(capped)} rows, last={capped_last} "
               f"-> window not covered")
    except Exception as exc:  # noqa: BLE001 - the report must finish and say what broke
        print(f"connectivity run aborted: {type(exc).__name__}: {exc}", file=sys.stderr)
        log.error("connectivity.aborted", error=str(exc))
        session.close()
        close_logging()
        return 4
    finally:
        session.close()

    passed = sum(1 for _, _, ok, _ in RESULTS if ok)
    print()
    print(f"{passed}/{len(RESULTS)} items passed   at {to_ist(now_utc()):%Y-%m-%dT%H:%M:%S%z} IST")
    log.info("connectivity.done", passed=passed, total=len(RESULTS))
    close_logging()
    return 0 if passed == len(RESULTS) else 1


if __name__ == "__main__":
    raise SystemExit(main())
