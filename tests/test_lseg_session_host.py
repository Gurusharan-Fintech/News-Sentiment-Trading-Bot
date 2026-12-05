"""Mock-only tests for the single-owner LSEG session host."""

from __future__ import annotations

import importlib.util
import json
import signal
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load(name: str, relative: str) -> Any:
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


lseg_session_host = _load("lseg_session_host", "scripts/lseg_session_host.py")

OPEN_STATE = "DesktopSession\n\t\tstate = OpenState.Opened\n"


class FakeFrame:
    def __init__(self, rows: int = 1) -> None:
        self.rows = rows
        self.empty = rows == 0

    def __len__(self) -> int:
        return self.rows

    def to_json(self, orient: str, date_format: str) -> str:
        del orient, date_format
        return json.dumps(
            {
                "schema": {"fields": [{"name": "value", "type": "integer"}]},
                "data": [{"value": 1} for _ in range(self.rows)],
            }
        )


class FakeSession:
    def __init__(self, state: str = OPEN_STATE) -> None:
        self.state = state

    def get_default(self) -> str:
        return self.state


class FakeNews:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    def get_headlines(self, **kwargs: Any) -> FakeFrame:
        self.calls.append(kwargs)
        return FakeFrame(2)


class FakeDiscovery:
    def __init__(self) -> None:
        self.Views = SimpleNamespace(EQUITY_INSTRUMENTS="EQUITY_INSTRUMENTS")
        self.calls: list[dict[str, Any]] = []

    def search(self, **kwargs: Any) -> FakeFrame:
        self.calls.append(kwargs)
        return FakeFrame(1)


class FakeLD:
    def __init__(self, state: str = OPEN_STATE) -> None:
        self.session = FakeSession(state)
        self.news = FakeNews()
        self.discovery = FakeDiscovery()
        self.open_calls = 0
        self.close_calls = 0
        self.get_data_calls: list[tuple[tuple[Any, ...], dict[str, Any]]] = []
        self.history_calls: list[tuple[tuple[Any, ...], dict[str, Any]]] = []

    def open_session(self) -> None:
        self.open_calls += 1

    def close_session(self) -> None:
        self.close_calls += 1

    def get_data(self, *args: Any, **kwargs: Any) -> FakeFrame:
        self.get_data_calls.append((args, kwargs))
        return FakeFrame(1)

    def get_historical_price_summaries(self, *args: Any, **kwargs: Any) -> FakeFrame:
        self.history_calls.append((args, kwargs))
        return FakeFrame(1)


class FakeStop:
    def __init__(self) -> None:
        self.waits: list[int] = []

    def is_set(self) -> bool:
        return False

    def wait(self, seconds: int) -> bool:
        self.waits.append(seconds)
        return True


def test_config_file_sets_timeout_and_file_logging() -> None:
    config = json.loads((ROOT / "lseg-data.config.json").read_text(encoding="utf-8"))
    assert config["http"]["request-timeout"] == 60
    file_config = config["logs"]["transports"]["file"]
    assert file_config["enabled"] is True
    assert file_config["name"] == "logs/lseg-data-lib.log"


def test_open_and_verify_uses_one_handshake_and_one_real_call(tmp_path: Path) -> None:
    ld = FakeLD()
    host = lseg_session_host.SessionHost(ld, log_path=tmp_path / "host.jsonl")

    state = host.open_and_verify()

    assert "OpenState.Opened" in state
    assert ld.open_calls == 1
    assert len(ld.get_data_calls) == 1
    assert ld.get_data_calls[0][0] == (".NSEI",)
    assert ld.get_data_calls[0][1] == {"fields": ["TR.PriceClose"]}
    events = [json.loads(line) for line in (tmp_path / "host.jsonl").read_text(encoding="utf-8").splitlines()]
    assert any(event["event"] == "open" for event in events)


def test_keepalive_calls_health_every_thirty_seconds(tmp_path: Path) -> None:
    ld = FakeLD()
    host = lseg_session_host.SessionHost(ld, log_path=tmp_path / "host.jsonl")
    host.stop_event = FakeStop()

    host.keepalive_loop()

    assert ld.open_calls == 0
    assert len(ld.get_data_calls) == 1
    assert host.stop_event.waits == [30]
    events = [json.loads(line) for line in (tmp_path / "host.jsonl").read_text(encoding="utf-8").splitlines()]
    assert any(event["event"] == "health" for event in events)


def test_dispatch_rejects_non_whitelisted_method() -> None:
    with pytest.raises(ValueError, match="not whitelisted"):
        lseg_session_host.dispatch(FakeLD(), "get_story", [], {})


def test_dispatch_uses_only_whitelisted_methods() -> None:
    ld = FakeLD()
    lseg_session_host.dispatch(ld, "get_headlines", [], {"query": "q", "start": "2026-09-01T00:00:00+00:00"})
    lseg_session_host.dispatch(ld, "get_data", (".NSEI",), {"fields": ["TR.PriceClose"]})
    lseg_session_host.dispatch(ld, "get_historical_price_summaries", (), {"universe": [".NSEI"]})
    lseg_session_host.dispatch(ld, "discovery.search", (), {"view": "Views.EQUITY_INSTRUMENTS"})

    assert ld.news.calls[0]["query"] == "q"
    assert hasattr(ld.news.calls[0]["start"], "tzinfo")
    assert ld.get_data_calls
    assert ld.history_calls
    assert ld.discovery.calls[0]["view"] == "EQUITY_INSTRUMENTS"


def test_shutdown_control_stops_the_host(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    host = lseg_session_host.SessionHost(FakeLD(), log_path=tmp_path / "host.jsonl")
    stopped: list[bool] = []
    monkeypatch.setattr(host, "stop", lambda: stopped.append(True))

    response = host.handle_request({"method": "shutdown"})

    assert response["ok"] is True
    assert response["shutdown"] is True
    assert stopped == [True]


def test_close_calls_close_session_once(tmp_path: Path) -> None:
    ld = FakeLD()
    host = lseg_session_host.SessionHost(ld, log_path=tmp_path / "host.jsonl")

    host.close()
    host.close()

    assert ld.close_calls == 1
    events = [json.loads(line) for line in (tmp_path / "host.jsonl").read_text(encoding="utf-8").splitlines()]
    assert sum(event["event"] == "close" for event in events) == 1


def test_signal_handlers_register_clean_close(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    registered: list[int] = []
    monkeypatch.setattr(signal, "signal", lambda sig, handler: registered.append(sig))
    host = lseg_session_host.SessionHost(FakeLD(), log_path=tmp_path / "host.jsonl")

    host.install_signal_handlers()

    assert signal.SIGINT in registered
    assert signal.SIGTERM in registered


def test_job_scripts_do_not_open_a_session() -> None:
    for relative in ("scripts/fetch_news_archive.py", "scripts/build_stage8_extension_db.py"):
        source = (ROOT / relative).read_text(encoding="utf-8")
        assert "open_session" not in source
        assert "from lseg_client import" in source
