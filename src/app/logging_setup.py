"""One logging configuration, applied once.

Every line carries `ts_utc` and `ts_ist`, both derived from a single `now_utc()`
call, so they can never disagree. No module formats its own timestamp, and no
line carries local wall-clock time, because local time is the thing that moves
under a VPN.

What this module does not do: it does not rotate files, and it does not decide
log levels per module. One level, one stream, one format.
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path
from typing import Any, TextIO

import structlog

from .clock import now_utc, to_ist

_STREAM: TextIO | None = None


def add_time_fields(
    logger: Any, method_name: str, event_dict: dict[str, Any]
) -> dict[str, Any]:
    """Attach both zone stamps from one instant."""
    moment = now_utc()
    event_dict["ts_utc"] = moment.strftime("%Y-%m-%dT%H:%M:%SZ")
    event_dict["ts_ist"] = to_ist(moment).isoformat(timespec="seconds")
    return event_dict


def _render_value(value: Any) -> str:
    """Render one value on a single line.

    Vendor objects stringify with newlines and tabs. A log entry that spans
    several physical lines would carry `ts_utc` on the first one only, so every
    value is collapsed to spaces before it is written.
    """
    text = " ".join(str(value).split())
    return f'"{text}"' if " " in text else text


def render_key_value(
    logger: Any, method_name: str, event_dict: dict[str, Any]
) -> str:
    """Render `ts_utc=… ts_ist=… event=… key=value …` on one line."""
    ts_utc = event_dict.pop("ts_utc", "-")
    ts_ist = event_dict.pop("ts_ist", "-")
    event = event_dict.pop("event", "-")
    rest = " ".join(f"{key}={_render_value(value)}" for key, value in event_dict.items())
    line = f"ts_utc={ts_utc} ts_ist={ts_ist} event={event}"
    return f"{line} {rest}" if rest else line


def _close_stream() -> None:
    """Close the file stream if one is open. Never closes stdout or stderr."""
    global _STREAM
    if _STREAM is not None and _STREAM not in (sys.stdout, sys.stderr):
        _STREAM.close()
    _STREAM = None


def configure_logging(
    *, log_path: Path | None = None, level: int = logging.INFO
) -> None:
    """Point structlog at a file (append) or at stdout, once per process."""
    global _STREAM
    _close_stream()
    if log_path is not None:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        # Line buffered: the process may be killed before it can flush.
        _STREAM = log_path.open("a", encoding="utf-8", buffering=1)
    else:
        _STREAM = sys.stdout

    structlog.configure(
        processors=[
            add_time_fields,
            structlog.stdlib.add_log_level,
            render_key_value,
        ],
        logger_factory=structlog.PrintLoggerFactory(file=_STREAM),
        wrapper_class=structlog.make_filtering_bound_logger(level),
        cache_logger_on_first_use=False,
    )


def close_logging() -> None:
    """Flush and close the file stream, and drop the configuration with it.

    Resetting matters as much as closing: structlog keeps a factory bound to the
    stream, so a later log call would otherwise write to a closed file.
    """
    _close_stream()
    structlog.reset_defaults()
