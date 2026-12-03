"""LSEG desktop session lifecycle.

Stage 3 owns this: open against the Workspace desktop session on localhost:9000,
health-check on one cheap call, reconnect with a capped backoff, and a hard
timeout on every vendor call. `rules.md` 3.2 records the verified open call and
the fact that desktop mode takes no API key.

What this module does not do: it does not fetch news, does not poll, does not
trade, and does not decide when the trading day starts. It owns one socket and
nothing else.

Timeouts are enforced with a daemon thread per call. Python cannot kill a thread
blocked inside a C extension, so a hung vendor call is abandoned rather than
cancelled: the caller is released on time, the thread is not. That is the honest
limit of this approach, and the reason the timeout is generous against a call
that normally takes milliseconds.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable, Sequence
from enum import Enum
from typing import Any

import structlog

log = structlog.get_logger(__name__)


class SessionError(RuntimeError):
    """The session could not be opened, or a vendor call failed."""


class SessionTimeout(SessionError):
    """A vendor call did not return inside the configured timeout."""


class HealthStatus(str, Enum):
    """The result of a health probe. A bare bool cannot tell these apart.

    OK      the call returned data
    SLOW    the call exceeded its timeout, but the session still reports Opened,
            so the link is slow rather than dead. Never reconnect on this: a
            reconnect at 09:15 costs more than the slowness did.
    CLOSED  the call raised "Session is not opened", or the session state is not
            Opened. The link is gone and a reconnect is the only way back.
    """

    OK = "ok"
    SLOW = "slow"
    CLOSED = "closed"


def _ld() -> Any:
    """Import lseg.data on first use, so tests never need it at import time."""
    import lseg.data as ld

    return ld


def _call_with_timeout(
    func: Callable[[], Any], timeout_s: float, what: str
) -> tuple[Any, float]:
    """Run `func` in a daemon thread and give up after `timeout_s`.

    Returns (value, elapsed_seconds). Raises SessionTimeout if the call is still
    running, and re-raises whatever the call raised otherwise.
    """
    box: dict[str, Any] = {}

    def target() -> None:
        try:
            box["value"] = func()
        except BaseException as exc:  # noqa: BLE001 - re-raised in the caller
            box["error"] = exc

    thread = threading.Thread(target=target, name=f"lseg-{what}", daemon=True)
    started = time.perf_counter()
    thread.start()
    thread.join(timeout_s)
    elapsed = time.perf_counter() - started

    if thread.is_alive():
        raise SessionTimeout(f"{what} exceeded {timeout_s:.1f}s")
    if "error" in box:
        raise box["error"]
    return box.get("value"), elapsed


class LsegSession:
    """One LSEG desktop session, opened and closed by the process that owns it."""

    def __init__(
        self,
        *,
        call_timeout_s: float = 5.0,
        backoff: Sequence[int] = (2, 5, 10, 30, 60),
        max_attempts: int = 5,
        health_timeout_s: float = 12.0,
        slow_reprobe_delay_s: float = 0.5,
    ) -> None:
        self.call_timeout_s = call_timeout_s
        self.health_timeout_s = health_timeout_s
        self.slow_reprobe_delay_s = slow_reprobe_delay_s
        self.backoff = tuple(backoff)
        self.max_attempts = max_attempts
        self._opened = False
        self._state: str | None = None

    @property
    def state(self) -> str | None:
        """Last observed session state string, or None before the first open."""
        return self._state

    def open(self) -> None:
        """Open the session and record its state. Raises SessionError on failure."""
        ld = _ld()
        try:
            _call_with_timeout(ld.open_session, self.call_timeout_s, "open_session")
        except SessionTimeout:
            raise
        except Exception as exc:
            raise SessionError(f"open_session failed: {exc}") from exc
        self._opened = True
        self._state = self._read_state()
        self._warm_up()
        log.info("session.open", state=self._state)

    def _warm_up(self) -> None:
        """Pay the first-call cost here, not in the health probe.

        The first `get_data` after opening takes about six seconds while the
        library pulls field metadata; later calls settle at 0.7-2.7 s. A probe
        with a five second timeout would report a healthy session as dead on its
        first call, so the cost is moved to open, where a slow start is expected.
        A failed warm-up is not fatal: health_check is the gate.
        """
        try:
            _call_with_timeout(
                lambda: _ld().get_data(".NSEI", fields=["TR.PriceClose"]),
                max(self.call_timeout_s * 3, 15.0),
                "warm_up",
            )
        except Exception as exc:  # noqa: BLE001 - the probe reports the truth
            log.warning("session.warm_up_failed", error=str(exc))

    def _read_state(self) -> str | None:
        """Read the default session object and stringify it."""
        try:
            current, _ = _call_with_timeout(
                lambda: _ld().session.get_default(), self.call_timeout_s, "get_default"
            )
        except Exception as exc:  # noqa: BLE001 - state is diagnostic, not fatal
            log.warning("session.state_unavailable", error=str(exc))
            return None
        return str(current) if current is not None else None

    def is_open(self) -> bool:
        """True when the vendor reports the session as Opened."""
        state = self._read_state()
        return bool(state and "Opened" in state)

    def health_check(self) -> tuple[HealthStatus, float]:
        """Probe the link. Returns (status, latency_seconds). Never raises.

        A slow call is probed once more before it is believed: one slow response
        is not a dead link, and the first call after opening is the slow one.
        """
        status, latency = self._probe()
        if status is HealthStatus.SLOW:
            time.sleep(self.slow_reprobe_delay_s)
            second_status, second_latency = self._probe()
            latency += second_latency
            if second_status is not HealthStatus.SLOW:
                status = second_status
            else:
                log.warning("session.health_slow_confirmed", latency_s=round(latency, 2))
        return status, latency

    def _probe(self) -> tuple[HealthStatus, float]:
        """One attempt. Separates "slow" from "gone" using the session state."""
        if not self._opened:
            return HealthStatus.CLOSED, 0.0

        started = time.perf_counter()
        try:
            frame, _ = _call_with_timeout(
                lambda: _ld().get_data(".NSEI", fields=["TR.PriceClose"]),
                self.health_timeout_s,
                "health_check",
            )
        except SessionTimeout:
            still_open = self.is_open()
            log.warning(
                "session.health_timeout",
                timeout_s=self.health_timeout_s,
                state="opened" if still_open else "not_opened",
            )
            return (HealthStatus.SLOW if still_open else HealthStatus.CLOSED), (
                time.perf_counter() - started
            )
        except Exception as exc:  # noqa: BLE001 - the contract is "never raise"
            message = str(exc).lower()
            gone = "not opened" in message or not self.is_open()
            log.warning(
                "session.health_error",
                error=str(exc),
                verdict="closed" if gone else "slow",
            )
            return (HealthStatus.CLOSED if gone else HealthStatus.SLOW), (
                time.perf_counter() - started
            )

        elapsed = time.perf_counter() - started
        if frame is None or frame.empty:
            log.warning("session.health_empty", latency_s=round(elapsed, 2))
            return HealthStatus.CLOSED, elapsed
        return HealthStatus.OK, elapsed

    def reconnect(self) -> bool:
        """Close, wait, reopen, with the configured backoff. True on success."""
        for attempt, delay in enumerate(self.backoff[: self.max_attempts], start=1):
            log.warning("session.reconnect", attempt=attempt, delay_s=delay)
            time.sleep(delay)
            try:
                self.close()
                self.open()
                log.info("session.reconnect_ok", attempt=attempt)
                return True
            except Exception as exc:  # noqa: BLE001 - retried, then reported
                log.error("session.reconnect_failed", attempt=attempt, error=str(exc))
        log.error("session.reconnect_exhausted", attempts=self.max_attempts)
        return False

    def close(self) -> None:
        """Release the session. Safe to call when it was never opened."""
        if not self._opened:
            return
        try:
            _call_with_timeout(_ld().close_session, self.call_timeout_s, "close_session")
        except Exception as exc:  # noqa: BLE001 - closing must not raise
            log.warning("session.close_failed", error=str(exc))
        finally:
            self._opened = False
