"""LSEG session lifecycle. Stubs only.

Stage 3 implements this: open against the Workspace desktop session on
localhost:9000, health check on the default session, reconnect with the backoff
in `config/session`, and a hard per-call timeout. `rules.md` 3.2 records the
verified open call and the fact that desktop mode takes no API key.

What this module does not do: it does not fetch news, does not poll, does not
trade, and does not decide when to reconnect. It owns one socket and nothing
else.

Every method raises `NotImplementedError` on purpose. A caller written before
Stage 3 fails immediately rather than appearing to work.
"""

from __future__ import annotations


class LsegSession:
    """One LSEG desktop session, opened and closed by the process that owns it."""

    def open(self) -> None:
        """Open the session. Stage 3 (docs/ROADMAP.md)."""
        raise NotImplementedError("LsegSession.open is implemented in Stage 3")

    def health_check(self) -> bool:
        """Return True if the session is still `OpenState.Opened`. Stage 3."""
        raise NotImplementedError("LsegSession.health_check is implemented in Stage 3")

    def close(self) -> None:
        """Close the session. Safe to call when already closed. Stage 3."""
        raise NotImplementedError("LsegSession.close is implemented in Stage 3")
