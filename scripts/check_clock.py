"""Measure the system clock against an HTTP Date header.

A wrong timezone and a wrong clock are different faults. This checks the second
one: it asks a host for the time and compares it with the system UTC clock. If
the drift exceeds the threshold the caller must abort the session, because a
clock seconds out will mis-stamp every signal and every order.

Why several samples and the minimum, not one reading:

The Date header has one-second granularity and is truncated, not rounded. A
single sample therefore overstates the drift by anywhere from 0 to 1000 ms,
depending on where in the second it landed: measured drift climbs steadily
within a second and drops by a second when the header ticks. Taking the minimum
over samples that span more than a second removes that sawtooth, because the
truncation bias is always positive and the minimum is the tightest bound. It
also discards the occasional cached Date header, which makes a server look older
than it is.

What this does not do: it does not certify sub-second accuracy. It catches a
clock that is seconds or minutes out, which is the failure that matters.
"""

from __future__ import annotations

import sys
import time
import urllib.error
import urllib.request
from datetime import datetime
from email.utils import parsedate_to_datetime

import structlog

from app.clock import UTC, now_utc
from app.logging_setup import close_logging, configure_logging

HOSTS = (
    "https://www.cloudflare.com",
    "https://www.google.com",
    "https://api.github.com",
)
MAX_DRIFT_MS = 2000.0
SAMPLES = 5
GAP_S = 0.2


def fetch_server_time(host: str, timeout_s: float = 5.0) -> datetime:
    """Return the host's Date header as an aware UTC datetime."""
    request = urllib.request.Request(host, method="HEAD", headers={"User-Agent": "lseg-clock-check"})
    with urllib.request.urlopen(request, timeout=timeout_s) as response:
        header = response.headers.get("Date")
    if not header:
        raise ValueError(f"{host} returned no Date header")
    return parsedate_to_datetime(header).astimezone(UTC)


def sample(host: str, count: int = SAMPLES, gap_s: float = GAP_S) -> list[tuple[float, float]]:
    """Return [(drift_ms, rtt_ms), ...] for one host."""
    readings: list[tuple[float, float]] = []
    for index in range(count):
        if index:
            time.sleep(gap_s)
        started = now_utc()
        server = fetch_server_time(host)
        finished = now_utc()
        midpoint = started + (finished - started) / 2
        readings.append(
            (
                (midpoint - server).total_seconds() * 1000,
                (finished - started).total_seconds() * 1000,
            )
        )
    return readings


def measure(
    hosts: tuple[str, ...] = HOSTS,
) -> tuple[float, float, str, dict[str, float]]:
    """Return (best_drift_ms, rtt_ms, host, per_host_minima).

    `best_drift_ms` is the minimum across every sample from every host. One
    host's minimum alone is not enough: a cached Date header can be seconds
    stale for a whole burst of requests, and taking the best across hosts
    discards that.
    """
    errors: list[str] = []
    minima: dict[str, float] = {}
    best: tuple[float, float, str] | None = None

    for host in hosts:
        try:
            readings = sample(host)
        except (urllib.error.URLError, ValueError, OSError) as exc:
            errors.append(f"{host}: {exc}")
            continue
        drift, rtt = min(readings, key=lambda item: item[0])
        minima[host] = round(drift, 1)
        if best is None or drift < best[0]:
            best = (drift, rtt, host)

    if best is None:
        raise RuntimeError("no clock source reachable: " + "; ".join(errors))
    return best[0], best[1], best[2], minima


def main(argv: list[str] | None = None) -> int:
    configure_logging()
    log = structlog.get_logger("check_clock")
    try:
        drift_ms, rtt_ms, host, minima = measure()
    except RuntimeError as exc:
        print(f"clock check failed: {exc}", file=sys.stderr)
        close_logging()
        return 3

    verdict = "ok" if abs(drift_ms) <= MAX_DRIFT_MS else "abort"
    print(f"drift       {drift_ms:+.0f} ms   best of {len(minima)} hosts x {SAMPLES} samples")
    print(f"threshold   +/-{MAX_DRIFT_MS:.0f} ms")
    print(f"best host   {host}   round trip {rtt_ms:.0f} ms")
    print("per host    " + "   ".join(f"{name.split('//')[-1]} {value:+.0f}" for name, value in minima.items()))
    print(f"verdict     {verdict}")
    log.info(
        "clock.drift",
        drift_ms=round(drift_ms, 1),
        rtt_ms=round(rtt_ms, 1),
        source=host,
        verdict=verdict,
    )
    close_logging()
    return 0 if verdict == "ok" else 2


if __name__ == "__main__":
    raise SystemExit(main())
