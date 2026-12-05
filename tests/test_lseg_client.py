"""Mock-only tests for the LSEG session host client."""

from __future__ import annotations

import importlib.util
import io
import json
import sys
from pathlib import Path
from typing import Any, Self

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("lseg_client", ROOT / "scripts" / "lseg_client.py")
assert SPEC is not None and SPEC.loader is not None
lseg_client = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = lseg_client
SPEC.loader.exec_module(lseg_client)


class FakeSocket:
    def __init__(self, response: dict[str, Any]) -> None:
        self.response = (json.dumps(response) + "\n").encode("utf-8")
        self.sent: list[bytes] = []

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc: object) -> None:
        return None

    def settimeout(self, timeout: float) -> None:
        self.timeout = timeout

    def sendall(self, data: bytes) -> None:
        self.sent.append(data)

    def makefile(self, mode: str) -> io.BytesIO:
        del mode
        return io.BytesIO(self.response)


def _connect(monkeypatch: pytest.MonkeyPatch, response: dict[str, Any]) -> FakeSocket:
    sock = FakeSocket(response)

    def fake_create_connection(address: tuple[str, int], timeout: float) -> FakeSocket:
        del timeout
        assert address == ("127.0.0.1", 9001)
        return sock

    monkeypatch.setattr(lseg_client.socket, "create_connection", fake_create_connection)
    return sock


def test_health_uses_the_host_and_returns_state(monkeypatch: pytest.MonkeyPatch) -> None:
    sock = _connect(
        monkeypatch,
        {
            "ok": True,
            "state": "DesktopSession\n\t\tstate = OpenState.Opened\n",
            "session_host": "127.0.0.1:9001",
            "utc": "2026-12-06T00:00:00+00:00",
        },
    )

    result = lseg_client.health()

    payload = json.loads(sock.sent[0].decode("utf-8"))
    assert payload == {"method": "health"}
    assert "OpenState.Opened" in result["state"]


def test_generic_request_decodes_a_dataframe(monkeypatch: pytest.MonkeyPatch) -> None:
    frame = pd.DataFrame({"Price Close": [25698.9]}, index=pd.Index([".NSEI"], name="Instrument"))
    encoded = {
        "ok": True,
        "result": {"type": "dataframe", "data": frame.to_json(orient="table", date_format="iso")},
    }
    sock = _connect(monkeypatch, encoded)

    result = lseg_client.LsegHostClient().get_data(".NSEI", fields=["TR.PriceClose"])

    assert isinstance(result, pd.DataFrame)
    assert float(result.iloc[0]["Price Close"]) == 25698.9
    payload = json.loads(sock.sent[0].decode("utf-8"))
    assert payload["method"] == "get_data"
    assert payload["args"] == [".NSEI"]
    assert payload["kwargs"] == {"fields": ["TR.PriceClose"]}


def test_shutdown_sends_the_host_control(monkeypatch: pytest.MonkeyPatch) -> None:
    sock = _connect(monkeypatch, {"ok": True, "shutdown": True})

    result = lseg_client.shutdown()

    assert result["shutdown"] is True
    assert json.loads(sock.sent[0].decode("utf-8")) == {"method": "shutdown"}


def test_absent_host_fails_with_start_instruction(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(address: tuple[str, int], timeout: float) -> FakeSocket:
        del address, timeout
        raise ConnectionRefusedError("refused")

    monkeypatch.setattr(lseg_client.socket, "create_connection", refuse)

    with pytest.raises(lseg_client.LsegClientError, match="Start the one LSEG session host"):
        lseg_client.health()


def test_client_module_does_not_import_the_vendor() -> None:
    source = (ROOT / "scripts" / "lseg_client.py").read_text(encoding="utf-8")
    assert "import lseg" not in source
    assert "create_connection" in source
