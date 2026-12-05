"""Client for the single-owner LSEG Desktop session host.

This module never calls ``ld.open_session()``. It talks only to the host started
by ``scripts/lseg_session_host.py --serve``. If the host is absent, it fails with
an instruction and does not start a second session.

It exposes a health command and a generic whitelisted request command, plus a
small object-shaped client so existing job scripts can keep calling
``client.news.get_headlines(...)``.
"""

from __future__ import annotations

import argparse
import json
import socket
import sys
from datetime import date, datetime
from enum import Enum
from io import StringIO
from pathlib import Path
from typing import Any

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 9001
DEFAULT_TIMEOUT_S = 90.0
HOST_INSTRUCTION = "Start the one LSEG session host with: python scripts/lseg_session_host.py --serve"


class LsegClientError(RuntimeError):
    """The session host is absent, unhealthy or refused the request."""


def _encode(value: Any) -> Any:
    """Make one JSON-safe copy of a request argument."""
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Enum):
        return value.value
    if hasattr(value, "item"):
        return value.item()
    if isinstance(value, (list, tuple)):
        return [_encode(item) for item in value]
    if isinstance(value, dict):
        return {str(key): _encode(item) for key, item in value.items()}
    return value


def decode_result(encoded: dict[str, Any]) -> Any:
    """Turn the host's JSON result back into a Python value."""
    kind = str(encoded.get("type", "json"))
    data = encoded.get("data")
    if kind == "dataframe":
        return pd.read_json(StringIO(str(data)), orient="table")
    if kind == "repr":
        return str(data)
    return data


def send(
    payload: dict[str, Any],
    *,
    host: str = DEFAULT_HOST,
    port: int = DEFAULT_PORT,
    timeout_s: float = DEFAULT_TIMEOUT_S,
) -> dict[str, Any]:
    """Send one newline-delimited JSON request and return the response."""
    try:
        with socket.create_connection((host, port), timeout=timeout_s) as sock:
            sock.settimeout(timeout_s)
            sock.sendall((json.dumps(_encode(payload), default=str) + "\n").encode("utf-8"))
            with sock.makefile("rb") as stream:
                line = stream.readline()
    except (ConnectionRefusedError, TimeoutError, OSError) as exc:
        raise LsegClientError(
            f"LSEG session host is not running on {host}:{port}. {HOST_INSTRUCTION} ({exc})"
        ) from exc
    if not line:
        raise LsegClientError(
            f"LSEG session host on {host}:{port} closed without a response. {HOST_INSTRUCTION}"
        )
    try:
        response = json.loads(line.decode("utf-8"))
    except json.JSONDecodeError as exc:
        raise LsegClientError(f"LSEG session host returned invalid JSON: {exc}") from exc
    if not response.get("ok"):
        raise LsegClientError(str(response.get("error", "unknown host error")))
    return response


def health(
    *,
    host: str = DEFAULT_HOST,
    port: int = DEFAULT_PORT,
    timeout_s: float = DEFAULT_TIMEOUT_S,
) -> dict[str, Any]:
    """Ask the host for its real session state."""
    response = send({"method": "health"}, host=host, port=port, timeout_s=timeout_s)
    return response


def shutdown(
    *,
    host: str = DEFAULT_HOST,
    port: int = DEFAULT_PORT,
    timeout_s: float = DEFAULT_TIMEOUT_S,
) -> dict[str, Any]:
    """Ask the host to close the one session and stop serving."""
    return send({"method": "shutdown"}, host=host, port=port, timeout_s=timeout_s)


def require_health(
    *,
    host: str = DEFAULT_HOST,
    port: int = DEFAULT_PORT,
    timeout_s: float = DEFAULT_TIMEOUT_S,
) -> dict[str, Any]:
    """Fail before any work if the single host is absent or unhealthy."""
    result = health(host=host, port=port, timeout_s=timeout_s)
    if not result.get("ok"):
        raise LsegClientError(
            f"LSEG session host is not healthy: {result.get('state')}. {HOST_INSTRUCTION}"
        )
    return result


class _NewsMethods:
    def __init__(self, client: LsegHostClient) -> None:
        self._client = client

    def get_headlines(self, **kwargs: Any) -> Any:
        return self._client.request("get_headlines", kwargs=kwargs)


class _DiscoveryMethods:
    def __init__(self, client: LsegHostClient) -> None:
        self._client = client

    def search(self, **kwargs: Any) -> Any:
        return self._client.request("discovery.search", kwargs=kwargs)


class _SessionMethods:
    def __init__(self, client: LsegHostClient) -> None:
        self._client = client

    def get_default(self) -> str:
        """Compatibility shim for scripts that record the session description."""
        return str(health(host=self._client.host, port=self._client.port).get("state", ""))


class LsegHostClient:
    """Object-shaped client for the one owned Desktop session."""

    def __init__(
        self,
        *,
        host: str = DEFAULT_HOST,
        port: int = DEFAULT_PORT,
        timeout_s: float = DEFAULT_TIMEOUT_S,
    ) -> None:
        self.host = host
        self.port = port
        self.timeout_s = timeout_s
        self._news = _NewsMethods(self)
        self._discovery = _DiscoveryMethods(self)
        self._session = _SessionMethods(self)

    @property
    def news(self) -> _NewsMethods:
        return self._news

    @property
    def discovery(self) -> _DiscoveryMethods:
        return self._discovery

    @property
    def session(self) -> _SessionMethods:
        return self._session

    def health(self) -> dict[str, Any]:
        return health(host=self.host, port=self.port, timeout_s=self.timeout_s)

    def shutdown(self) -> dict[str, Any]:
        return shutdown(host=self.host, port=self.port, timeout_s=self.timeout_s)

    def request(
        self,
        method: str,
        *,
        args: list[Any] | None = None,
        kwargs: dict[str, Any] | None = None,
    ) -> Any:
        response = send(
            {"method": method, "args": args or [], "kwargs": kwargs or {}},
            host=self.host,
            port=self.port,
            timeout_s=self.timeout_s,
        )
        return decode_result(response.get("result", {"type": "json", "data": None}))

    def get_data(self, *args: Any, **kwargs: Any) -> Any:
        return self.request("get_data", args=list(args), kwargs=kwargs)

    def get_historical_price_summaries(self, *args: Any, **kwargs: Any) -> Any:
        return self.request(
            "get_historical_price_summaries", args=list(args), kwargs=kwargs
        )


def _cli_value(value: Any) -> Any:
    if isinstance(value, pd.DataFrame):
        return {"type": "dataframe", "data": value.to_json(orient="table", date_format="iso")}
    return _encode(value)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Call the single LSEG session host")
    parser.add_argument("--health", action="store_true", help="Return host health")
    parser.add_argument("--shutdown", action="store_true", help="Close the one owned session cleanly")
    parser.add_argument("--request", help="Whitelisted vendor method to call")
    parser.add_argument("--args-json", default="[]", help="JSON array of positional arguments")
    parser.add_argument("--kwargs-json", default="{}", help="JSON object of keyword arguments")
    parser.add_argument("--host", default=DEFAULT_HOST)
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    args = parser.parse_args(argv)

    try:
        if args.health:
            result = health(host=args.host, port=args.port)
        elif args.shutdown:
            result = shutdown(host=args.host, port=args.port)
        elif args.request:
            client = LsegHostClient(host=args.host, port=args.port)
            result = client.request(
                args.request,
                args=json.loads(args.args_json),
                kwargs=json.loads(args.kwargs_json),
            )
            result = _cli_value(result)
        else:
            parser.error("use --health or --request METHOD")
            return 2
    except LsegClientError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    print(json.dumps(result, sort_keys=True, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
