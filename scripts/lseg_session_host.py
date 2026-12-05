"""Single-owner LSEG Desktop session host.

This is the only script that opens an LSEG Desktop session. It opens one
``DesktopSession``, verifies it with one real ``.NSEI`` price call, then serves a
small whitelist of vendor calls on ``127.0.0.1:9001``. Job scripts use
``scripts/lseg_client.py`` and never open their own session.

The host runs a UTC keepalive and health call every 30 seconds using the same
session. It logs open, health, request, error and close events to
``logs/lseg_session_host.jsonl``. On SIGINT, SIGTERM, an explicit client
``--shutdown`` control and normal exit it calls ``ld.close_session()`` exactly
once. Shutdown is a host control, not a vendor call; the vendor whitelist stays
limited to the four approved methods.

What this script does not do: it does not trade, route news, score stories or
change Stage 7 or Stage 8 decision logic.
"""

from __future__ import annotations

import argparse
import json
import signal
import socketserver
import sys
import threading
from datetime import date, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from app.clock import UTC

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 9001
DEFAULT_KEEPALIVE_S = 30
LOG_PATH = ROOT / "logs" / "lseg_session_host.jsonl"
VERIFY_UNIVERSE = ".NSEI"
VERIFY_FIELDS = ["TR.PriceClose"]
ALLOWED_METHODS = frozenset(
    {"get_headlines", "get_data", "get_historical_price_summaries", "discovery.search"}
)


def _utc_now() -> str:
    return datetime.now(UTC).isoformat()


def _json_default(value: Any) -> Any:
    """Convert common vendor scalar types without importing numpy."""
    if hasattr(value, "item"):
        return value.item()
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return str(value)


def encode_result(value: Any) -> dict[str, Any]:
    """Encode a vendor result for the local JSON protocol."""
    if hasattr(value, "to_json") and hasattr(value, "columns"):
        return {"type": "dataframe", "data": value.to_json(orient="table", date_format="iso")}
    if value is None or isinstance(value, (str, int, float, bool, list, dict)):
        return {"type": "json", "data": value}
    return {"type": "repr", "data": repr(value)}


def _session_state(ld: Any) -> str:
    return str(ld.session.get_default())


def _session_is_open(state: str) -> bool:
    return "state = OpenState.Opened" in state


def _normalise_kwargs(ld: Any, method: str, kwargs: dict[str, Any]) -> dict[str, Any]:
    """Restore types the JSON boundary cannot carry."""
    clean = dict(kwargs)
    if method == "get_headlines":
        for key in ("start", "end"):
            value = clean.get(key)
            if isinstance(value, str):
                try:
                    clean[key] = datetime.fromisoformat(value)
                except ValueError:
                    pass
    if method == "discovery.search":
        view = clean.get("view")
        if isinstance(view, str) and view.startswith("Views."):
            clean["view"] = getattr(ld.discovery.Views, view.split(".", 1)[1])
    return clean


def dispatch(ld: Any, method: str, args: list[Any], kwargs: dict[str, Any]) -> Any:
    """Call one whitelisted vendor method."""
    if method not in ALLOWED_METHODS:
        raise ValueError(f"method is not whitelisted: {method}")
    if method == "get_headlines":
        target = ld.news.get_headlines
    elif method == "get_data":
        target = ld.get_data
    elif method == "get_historical_price_summaries":
        target = ld.get_historical_price_summaries
    else:
        target = ld.discovery.search
    return target(*args, **_normalise_kwargs(ld, method, kwargs))


class SessionHost:
    """One Desktop session, its keepalive, and the local request server."""

    def __init__(
        self,
        ld: Any | None = None,
        *,
        host: str = DEFAULT_HOST,
        port: int = DEFAULT_PORT,
        keepalive_s: int = DEFAULT_KEEPALIVE_S,
        log_path: Path = LOG_PATH,
    ) -> None:
        self._ld = ld
        self.host = host
        self.port = port
        self.keepalive_s = keepalive_s
        self.log_path = Path(log_path)
        self.stop_event = threading.Event()
        self._server: socketserver.ThreadingTCPServer | None = None
        self._keepalive_thread: threading.Thread | None = None
        self._state: str | None = None
        self.open_calls = 0
        self.close_calls = 0

    @property
    def ld(self) -> Any:
        """Import the vendor only when the host actually runs."""
        if self._ld is None:
            import lseg.data as ld

            self._ld = ld
        return self._ld

    def _log(self, event: str, **fields: Any) -> None:
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"ts_utc": _utc_now(), "event": event, **fields}
        with self.log_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(payload, sort_keys=True, default=_json_default) + "\n")

    def open_and_verify(self) -> str:
        """Open exactly one Desktop session and prove it with one real call."""
        self.ld.open_session()
        self.open_calls += 1
        state = _session_state(self.ld)
        if not _session_is_open(state):
            raise RuntimeError(f"LSEG session is not open: {state}")
        frame = self.ld.get_data(VERIFY_UNIVERSE, fields=VERIFY_FIELDS)
        self._state = state
        self._log("open", state=state, verified_rows=len(frame) if frame is not None else 0)
        return state

    def health_payload(self) -> dict[str, Any]:
        """A cheap health answer from the already-open session."""
        state = _session_state(self.ld)
        self._state = state
        return {
            "ok": _session_is_open(state),
            "state": state,
            "session_host": f"{self.host}:{self.port}",
            "utc": _utc_now(),
        }

    def keepalive_loop(self) -> None:
        """One health call on the same session, then wait 30 seconds."""
        while not self.stop_event.is_set():
            try:
                frame = self.ld.get_data(VERIFY_UNIVERSE, fields=VERIFY_FIELDS)
                self._log(
                    "health",
                    state=self._state,
                    rows=len(frame) if frame is not None else 0,
                )
            except Exception as exc:  # noqa: BLE001 - keepalive never kills the host
                self._log("error", phase="keepalive", error=str(exc))
            if self.stop_event.wait(self.keepalive_s):
                break

    def handle_request(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Handle one client request and record it."""
        method = str(payload.get("method", ""))
        if method == "health":
            response = self.health_payload()
            self._log("request", method=method, ok=bool(response["ok"]))
            return response
        if method == "shutdown":
            response = {"ok": True, "shutdown": True, "utc": _utc_now()}
            self._log("request", method=method, ok=True)
            self.stop()
            return response
        try:
            args = list(payload.get("args") or [])
            kwargs = dict(payload.get("kwargs") or {})
            result = dispatch(self.ld, method, args, kwargs)
            response = {"ok": True, "result": encode_result(result)}
            self._log("request", method=method, ok=True)
        except Exception as exc:  # noqa: BLE001 - reported to the client
            self._log("error", phase="request", method=method, error=str(exc))
            response = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
        return response

    def _make_server(self) -> socketserver.ThreadingTCPServer:
        host = self

        class Handler(socketserver.StreamRequestHandler):
            def handle(self) -> None:
                line = self.rfile.readline().decode("utf-8")
                if not line:
                    return
                try:
                    payload = json.loads(line)
                    response = host.handle_request(payload)
                except Exception as exc:  # noqa: BLE001 - one bad client cannot kill the host
                    host._log("error", phase="decode", error=str(exc))
                    response = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
                self.wfile.write((json.dumps(response, default=_json_default) + "\n").encode("utf-8"))

        class Server(socketserver.ThreadingTCPServer):
            allow_reuse_address = True
            daemon_threads = True

        return Server((self.host, self.port), Handler)

    def serve(self) -> None:
        """Serve until stopped. The server is closed by run()."""
        self._server = self._make_server()
        self._server.serve_forever(poll_interval=0.2)

    def stop(self) -> None:
        """Signal the keepalive and request loop to stop."""
        self.stop_event.set()
        if self._server is not None:
            threading.Thread(target=self._server.shutdown, daemon=True).start()

    def install_signal_handlers(self) -> None:
        """Map SIGINT and SIGTERM to a clean shutdown."""

        def handler(signum: int, _frame: object) -> None:
            self._log("signal", signum=signum)
            self.stop()

        signal.signal(signal.SIGINT, handler)
        signal.signal(signal.SIGTERM, handler)

    def close(self) -> None:
        """Close the one owned session. Safe to call once at exit."""
        if self.close_calls:
            return
        self.close_calls += 1
        try:
            self.ld.close_session()
            self._log("close", state=self._state)
        except Exception as exc:  # noqa: BLE001 - clean exit still finishes
            self._log("error", phase="close", error=str(exc))

    def run(self) -> None:
        """Open, verify, keep alive, serve, then close cleanly."""
        self.install_signal_handlers()
        try:
            self.open_and_verify()
            self._keepalive_thread = threading.Thread(
                target=self.keepalive_loop, name="lseg-keepalive", daemon=True
            )
            self._keepalive_thread.start()
            self.serve()
        finally:
            self.stop()
            if self._keepalive_thread is not None:
                self._keepalive_thread.join(timeout=2.0)
            if self._server is not None:
                self._server.server_close()
            self.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Own the single LSEG Desktop session")
    parser.add_argument("--serve", action="store_true", help="Open one session and serve clients")
    parser.add_argument("--host", default=DEFAULT_HOST)
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--keepalive-seconds", type=int, default=DEFAULT_KEEPALIVE_S)
    parser.add_argument("--log", default=str(LOG_PATH))
    args = parser.parse_args(argv)
    if not args.serve:
        parser.error("use --serve to start the one LSEG session host")
    host = SessionHost(
        host=args.host,
        port=args.port,
        keepalive_s=args.keepalive_seconds,
        log_path=Path(args.log),
    )
    host.run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
