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
from typing import Any

import structlog

log = structlog.get_logger(__name__)


class SessionError(RuntimeError):
    """The session could not be opened, or a vendor call failed."""


class SessionTimeout(SessionError):
    """A vendor call did not return inside the configured timeout."""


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
    ) -> None:
        self.call_timeout_s = call_timeout_s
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

    def health_check(self) -> tuple[bool, float]:
        """One cheap call. Returns (healthy, latency_seconds). Never raises."""
        if not self._opened:
            return False, 0.0
        started = time.perf_counter()
        try:
            frame, _ = _call_with_timeout(
                lambda: _ld().get_data(".NSEI", fields=["TR.PriceClose"]),
                self.call_timeout_s,
                "health_check",
            )
            healthy = frame is not None and not frame.empty
        except Exception as exc:  # noqa: BLE001 - the contract is "never raise"
            log.warning("session.health_check_failed", error=str(exc))
            healthy = False
        return healthy, time.perf_counter() - started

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
