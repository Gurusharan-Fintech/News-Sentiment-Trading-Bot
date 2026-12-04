"""SQLite persistence. The only place in the project that contains SQL.

Every other module asks this class for rows or hands it values. That is the
point: when the schema changes there is one file to read, and when a query is
slow there is one place to look.

One connection, one writer, WAL mode. The trading process is single-writer by
design, so a second connection would buy nothing and would invite lock
contention. Readers are the same connection, serialised by a lock.

What this module does not do: it does not score, route, deduplicate or decide.
It stores what it is given and returns what it is asked for.
"""

from __future__ import annotations

import json
import sqlite3
import threading
from collections.abc import Iterable, Sequence
from datetime import datetime
from pathlib import Path
from typing import Any, Self

SCHEMA_PATH = Path(__file__).with_name("schema.sql")

# Bumped when a column changes shape. The derived tables are rebuilt from the
# vendor on the next run, so a bump drops them rather than migrating rows that
# can be regenerated in seconds. News, metadata and sentiment are kept: those
# cost vendor calls to rebuild.
SCHEMA_VERSION = 3
DERIVED_TABLES = ("index_constituents", "index_routing")
EXPLANATION_COLUMNS = {
    "event_code": "TEXT NOT NULL DEFAULT 'NONE'",
    "risk_reason_codes_json": "TEXT NOT NULL DEFAULT '[]'",
    "decision_reason_codes_json": "TEXT NOT NULL DEFAULT '[]'",
    "main_index_reason_codes_json": "TEXT NOT NULL DEFAULT '[]'",
    "central_reason_codes_json": "TEXT NOT NULL DEFAULT '[]'",
}


class Database:
    """A single-writer SQLite handle."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self._connection: sqlite3.Connection | None = None
        self._lock = threading.Lock()

    # -- lifecycle ---------------------------------------------------------

    def connect(self) -> Database:
        """Open the file, enable WAL and apply the schema."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.path, check_same_thread=False)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("PRAGMA synchronous=NORMAL")
        connection.execute("PRAGMA foreign_keys=ON")
        self._connection = connection
        self.apply_schema()
        return self

    def apply_schema(self) -> None:
        """Apply schema.sql, rebuilding derived tables when the version moved."""
        version = int(self._rows("PRAGMA user_version")[0][0])
        if version < SCHEMA_VERSION:
            for table in DERIVED_TABLES:
                self._execute_script(f"DROP TABLE IF EXISTS {table};")
        self._execute_script(SCHEMA_PATH.read_text(encoding="utf-8"))
        self._ensure_explanation_columns()
        if version < SCHEMA_VERSION:
            self._execute_script(f"PRAGMA user_version = {SCHEMA_VERSION};")

    def _ensure_explanation_columns(self) -> None:
        """Add Stage 7A correction columns without dropping stored routing data."""
        present = {
            str(row["name"])
            for row in self._rows("PRAGMA table_info(nifty_proposal_explanations)")
        }
        for name, declaration in EXPLANATION_COLUMNS.items():
            if name not in present:
                self._write(
                    f"ALTER TABLE nifty_proposal_explanations ADD COLUMN {name} {declaration}",
                    (),
                )

    def _execute_script(self, script: str) -> None:
        connection = self._require()
        with self._lock:
            connection.executescript(script)
            connection.commit()

    def close(self) -> None:
        if self._connection is not None:
            self._connection.close()
            self._connection = None

    def __enter__(self) -> Self:
        return self.connect()

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    def _require(self) -> sqlite3.Connection:
        if self._connection is None:
            raise RuntimeError("Database.connect() has not been called")
        return self._connection

    def _write(self, sql: str, params: Sequence[object]) -> None:
        connection = self._require()
        with self._lock:
            connection.execute(sql, params)
            connection.commit()

    def _rows(self, sql: str, params: Sequence[object] = ()) -> list[sqlite3.Row]:
        with self._lock:
            return list(self._require().execute(sql, params).fetchall())

    # -- runs --------------------------------------------------------------

    def start_run(self, trade_date: str, started_at: datetime, status: str = "running") -> int:
        connection = self._require()
        with self._lock:
            cursor = connection.execute(
                "INSERT INTO runs (trade_date, started_at, status) VALUES (?, ?, ?)",
                (trade_date, started_at.isoformat(), status),
            )
            connection.commit()
            return int(cursor.lastrowid or 0)

    def finish_run(self, run_id: int, ended_at: datetime, status: str) -> None:
        self._write(
            "UPDATE runs SET ended_at = ?, status = ? WHERE id = ?",
            (ended_at.isoformat(), status, run_id),
        )

    def run_count(self) -> int:
        return int(self._rows("SELECT COUNT(*) AS n FROM runs")[0]["n"])

    # -- news --------------------------------------------------------------

    def upsert_news_item(
        self,
        story_id: str,
        published_at: datetime,
        source_code: str,
        headline: str,
        ingested_at: datetime,
    ) -> None:
        self._write(
            "INSERT INTO news_items (story_id, published_at_utc, source_code, headline, ingested_at)"
            " VALUES (?, ?, ?, ?, ?)"
            " ON CONFLICT(story_id) DO UPDATE SET"
            "   published_at_utc = excluded.published_at_utc,"
            "   source_code = excluded.source_code,"
            "   headline = excluded.headline",
            (story_id, published_at.isoformat(), source_code, headline, ingested_at.isoformat()),
        )

    def news_in_window(self, start: datetime, end: datetime) -> list[sqlite3.Row]:
        """Stored stories inside a window, for replay without the vendor."""
        return self._rows(
            "SELECT story_id, published_at_utc, source_code, headline FROM news_items"
            " WHERE published_at_utc >= ? AND published_at_utc < ?"
            " ORDER BY published_at_utc, story_id",
            (start.isoformat(), end.isoformat()),
        )

    def news_count(self) -> int:
        return int(self._rows("SELECT COUNT(*) AS n FROM news_items")[0]["n"])

    # -- metadata ----------------------------------------------------------

    def save_story_meta(
        self,
        story_id: str,
        subject_codes: Sequence[str],
        permids: Sequence[str],
        resolved_at: datetime,
        attempts: int = 1,
    ) -> None:
        self._write(
            "INSERT INTO story_meta (story_id, subject_codes_json, permids_json, resolved_at, attempts)"
            " VALUES (?, ?, ?, ?, ?)"
            " ON CONFLICT(story_id) DO UPDATE SET"
            "   subject_codes_json = excluded.subject_codes_json,"
            "   permids_json = excluded.permids_json,"
            "   resolved_at = excluded.resolved_at,"
            "   attempts = excluded.attempts",
            (
                story_id,
                json.dumps(sorted(subject_codes)),
                json.dumps(sorted(permids)),
                resolved_at.isoformat(),
                attempts,
            ),
        )

    def get_story_meta(self, story_id: str) -> tuple[list[str], list[str]] | None:
        rows = self._rows(
            "SELECT subject_codes_json, permids_json FROM story_meta WHERE story_id = ?",
            (story_id,),
        )
        if not rows:
            return None
        return json.loads(rows[0]["subject_codes_json"]), json.loads(rows[0]["permids_json"])

    # -- sentiment ---------------------------------------------------------

    def save_sentiment(
        self, story_id: str, direction: int, confidence: float, version: str, created_at: datetime
    ) -> None:
        self._write(
            "INSERT INTO story_sentiment (story_id, direction, confidence, classifier_version, created_at)"
            " VALUES (?, ?, ?, ?, ?)"
            " ON CONFLICT(story_id) DO UPDATE SET"
            "   direction = excluded.direction,"
            "   confidence = excluded.confidence,"
            "   classifier_version = excluded.classifier_version",
            (story_id, direction, confidence, version, created_at.isoformat()),
        )

    def get_cached_sentiment(self, cache_key: str) -> tuple[int, float] | None:
        rows = self._rows(
            "SELECT direction, confidence FROM sentiment_cache WHERE cache_key = ?", (cache_key,)
        )
        return (int(rows[0]["direction"]), float(rows[0]["confidence"])) if rows else None

    def save_cached_sentiment(
        self, cache_key: str, direction: int, confidence: float, version: str, created_at: datetime
    ) -> None:
        self._write(
            "INSERT INTO sentiment_cache (cache_key, direction, confidence, classifier_version, created_at)"
            " VALUES (?, ?, ?, ?, ?)"
            " ON CONFLICT(cache_key) DO NOTHING",
            (cache_key, direction, confidence, version, created_at.isoformat()),
        )

    # -- routing -----------------------------------------------------------

    def save_routing(
        self,
        story_id: str,
        index_name: str,
        reason: str,
        entity_ric: str | None,
        entity_weight: float | None,
        created_at: datetime,
        reason_detail: str = "",
    ) -> None:
        self._write(
            "INSERT INTO index_routing"
            " (story_id, index_name, entity_ric, entity_weight, reason, reason_detail, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)"
            " ON CONFLICT(story_id, index_name, reason, IFNULL(entity_ric, '')) DO UPDATE SET"
            "   entity_weight = excluded.entity_weight,"
            "   reason_detail = excluded.reason_detail",
            (
                story_id,
                index_name,
                entity_ric,
                entity_weight,
                reason,
                reason_detail,
                created_at.isoformat(),
            ),
        )

    def routing_for_story(self, story_id: str) -> list[sqlite3.Row]:
        return self._rows(
            "SELECT index_name, reason, entity_ric, entity_weight, reason_detail FROM index_routing"
            " WHERE story_id = ? ORDER BY index_name, reason",
            (story_id,),
        )

    # -- dedupe ------------------------------------------------------------

    def save_suppression(
        self, story_id: str, survivor_id: str, rule: str, similarity: float, created_at: datetime
    ) -> None:
        self._write(
            "INSERT INTO story_dedupe (story_id, survivor_id, rule, similarity, created_at)"
            " VALUES (?, ?, ?, ?, ?)"
            " ON CONFLICT(story_id) DO NOTHING",
            (story_id, survivor_id, rule, similarity, created_at.isoformat()),
        )

    def suppressions(self) -> list[sqlite3.Row]:
        return self._rows(
            "SELECT story_id, survivor_id, rule, similarity FROM story_dedupe"
            " ORDER BY story_id"
        )

    def suppressed_count(self) -> int:
        return int(self._rows("SELECT COUNT(*) AS n FROM story_dedupe")[0]["n"])

    # -- constituents ------------------------------------------------------

    def replace_constituents(
        self,
        index_name: str,
        rows: Iterable[tuple[str, str, float, str | None, str | None]],
        as_of: str,
        source: str,
    ) -> int:
        """Replace one index's constituents. `rows` is (ric, name, weight, permid)."""
        connection = self._require()
        payload = [
            (index_name, ric, name, weight, as_of, permid, source)
            for ric, name, weight, permid in rows
        ]
        with self._lock:
            connection.execute("DELETE FROM index_constituents WHERE index_name = ?", (index_name,))
            connection.executemany(
                "INSERT INTO index_constituents"
                " (index_name, ric, name, weight, as_of, permid, source)"
                " VALUES (?, ?, ?, ?, ?, ?, ?)",
                payload,
            )
            connection.commit()
        return len(payload)

    def get_constituents(self, index_name: str) -> list[sqlite3.Row]:
        return self._rows(
            "SELECT ric, name, weight, as_of, permid, source FROM index_constituents"
            " WHERE index_name = ? ORDER BY weight DESC, ric",
            (index_name,),
        )

    def constituents_as_of(self, index_name: str) -> str | None:
        rows = self._rows(
            "SELECT MAX(as_of) AS as_of FROM index_constituents WHERE index_name = ?",
            (index_name,),
        )
        return rows[0]["as_of"] if rows and rows[0]["as_of"] else None

    def constituent_sources(self, index_name: str) -> str | None:
        rows = self._rows(
            "SELECT source FROM index_constituents WHERE index_name = ? LIMIT 1", (index_name,)
        )
        return rows[0]["source"] if rows else None

    # -- stage 5: intraday sessions ----------------------------------------

    def start_intraday_session(
        self, session_id: str, trade_date: str, started_at: datetime, config_hash: str
    ) -> None:
        """Record the start of one intraday session. Idempotent by session id."""
        self._write(
            "INSERT INTO intraday_sessions"
            " (session_id, trade_date, started_at, state, config_hash)"
            " VALUES (?, ?, ?, ?, ?)"
            " ON CONFLICT(session_id) DO NOTHING",
            (session_id, trade_date, started_at.isoformat(), "NO_TRADE", config_hash),
        )

    def finish_intraday_session(self, session_id: str, ended_at: datetime, state: str) -> None:
        self._write(
            "UPDATE intraday_sessions SET ended_at = ?, state = ? WHERE session_id = ?",
            (ended_at.isoformat(), state, session_id),
        )

    def intraday_session(self, session_id: str) -> sqlite3.Row | None:
        rows = self._rows(
            "SELECT * FROM intraday_sessions WHERE session_id = ?", (session_id,)
        )
        return rows[0] if rows else None

    def open_intraday_sessions(self) -> list[sqlite3.Row]:
        """Sessions with no end time, including a killed process's last session."""
        return self._rows(
            "SELECT * FROM intraday_sessions WHERE ended_at IS NULL"
            " ORDER BY started_at, session_id"
        )

    def save_agent_output(
        self,
        *,
        cache_key: str,
        session_id: str,
        sequence: int,
        agent_name: str,
        output_type: str,
        prompt_version: str,
        model_id: str,
        inputs_json: str,
        output_json: str,
        created_at: datetime,
    ) -> None:
        """Store one cached agent output. A repeated key never overwrites the first."""
        self._write(
            "INSERT INTO agent_outputs"
            " (cache_key, session_id, sequence, agent_name, output_type,"
            "  prompt_version, model_id, inputs_json, output_json, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
            " ON CONFLICT(session_id, cache_key) DO NOTHING",
            (
                cache_key,
                session_id,
                sequence,
                agent_name,
                output_type,
                prompt_version,
                model_id,
                inputs_json,
                output_json,
                created_at.isoformat(),
            ),
        )

    def get_agent_output(
        self, cache_key: str, session_id: str | None = None
    ) -> sqlite3.Row | None:
        if session_id is not None:
            rows = self._rows(
                "SELECT * FROM agent_outputs WHERE cache_key = ? AND session_id = ?"
                " ORDER BY id LIMIT 1",
                (cache_key, session_id),
            )
        else:
            rows = self._rows(
                "SELECT * FROM agent_outputs WHERE cache_key = ? ORDER BY id LIMIT 1",
                (cache_key,),
            )
        return rows[0] if rows else None

    def agent_outputs_for(
        self, session_id: str, output_type: str | None = None
    ) -> list[sqlite3.Row]:
        if output_type is None:
            return self._rows(
                "SELECT * FROM agent_outputs WHERE session_id = ? ORDER BY sequence, id",
                (session_id,),
            )
        return self._rows(
            "SELECT * FROM agent_outputs WHERE session_id = ? AND output_type = ?"
            " ORDER BY sequence, id",
            (session_id, output_type),
        )

    def save_latency(
        self,
        session_id: str,
        hop: str,
        latency_ms: float,
        created_at: datetime,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        payload = json.dumps(metadata or {}, sort_keys=True, separators=(",", ":"))
        self._write(
            "INSERT INTO latency_records (session_id, hop, latency_ms, created_at, metadata_json)"
            " VALUES (?, ?, ?, ?, ?)",
            (session_id, hop, round(latency_ms, 3), created_at.isoformat(), payload),
        )

    def latency_for(self, session_id: str) -> list[sqlite3.Row]:
        return self._rows(
            "SELECT * FROM latency_records WHERE session_id = ? ORDER BY id", (session_id,)
        )

    def latency_between(self, start: datetime, end: datetime) -> list[sqlite3.Row]:
        return self._rows(
            "SELECT * FROM latency_records WHERE created_at >= ? AND created_at < ?"
            " ORDER BY created_at, id",
            (start.isoformat(), end.isoformat()),
        )

    def save_execution_report(
        self,
        session_id: str,
        *,
        client_order_id: str,
        broker_order_id: str,
        state: str,
        filled_qty: int,
        avg_price: float,
        slippage: float,
        created_at: datetime,
    ) -> None:
        """Store a dry-run report. No broker call is made here."""
        self._write(
            "INSERT INTO execution_reports"
            " (client_order_id, session_id, broker_order_id, state, filled_qty,"
            "  avg_price, slippage, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)"
            " ON CONFLICT(client_order_id) DO NOTHING",
            (
                client_order_id,
                session_id,
                broker_order_id,
                state,
                filled_qty,
                avg_price,
                slippage,
                created_at.isoformat(),
            ),
        )

    def execution_reports_for(self, session_id: str) -> list[sqlite3.Row]:
        return self._rows(
            "SELECT * FROM execution_reports WHERE session_id = ? ORDER BY created_at,"
            " client_order_id",
            (session_id,),
        )

    def open_position_count(self, session_id: str) -> int:
        """Dry-run reports have zero fills, so an open position is fixture-driven."""
        rows = self._rows(
            "SELECT COUNT(*) AS n FROM execution_reports"
            " WHERE session_id = ? AND filled_qty > 0 AND state NOT IN ('closed', 'exited')",
            (session_id,),
        )
        return int(rows[0]["n"])

    def save_recovery_state(
        self,
        session_id: str,
        *,
        state: str,
        entries_allowed: bool,
        flat: bool,
        reason: str,
        updated_at: datetime,
    ) -> None:
        self._write(
            "INSERT INTO recovery_state"
            " (session_id, state, entries_allowed, flat, reason, updated_at)"
            " VALUES (?, ?, ?, ?, ?, ?)"
            " ON CONFLICT(session_id) DO UPDATE SET"
            "   state = excluded.state,"
            "   entries_allowed = excluded.entries_allowed,"
            "   flat = excluded.flat,"
            "   reason = excluded.reason,"
            "   updated_at = excluded.updated_at",
            (
                session_id,
                state,
                int(entries_allowed),
                int(flat),
                reason,
                updated_at.isoformat(),
            ),
        )

    def recovery_state(self, session_id: str) -> sqlite3.Row | None:
        rows = self._rows(
            "SELECT * FROM recovery_state WHERE session_id = ?", (session_id,)
        )
        return rows[0] if rows else None

    # -- Stage 6: collapse, veto, health and ledger ----------------------

    def save_collapse_record(
        self,
        session_id: str,
        *,
        driver_key: str,
        survivor_decision_id: str,
        suppressed_decision_id: str,
        reason_code: str,
        created_at: datetime,
    ) -> None:
        """Record one proposal suppressed by collapse. No order is implied."""
        self._write(
            "INSERT INTO collapse_records"
            " (session_id, driver_key, survivor_decision_id, suppressed_decision_id,"
            "  reason_code, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (
                session_id,
                driver_key,
                survivor_decision_id,
                suppressed_decision_id,
                reason_code,
                created_at.isoformat(),
            ),
        )

    def collapse_records_for(self, session_id: str) -> list[sqlite3.Row]:
        return self._rows(
            "SELECT * FROM collapse_records WHERE session_id = ? ORDER BY id",
            (session_id,),
        )

    def save_portfolio_limit_decision(
        self,
        session_id: str,
        *,
        decision_id: str,
        cleared: bool,
        reason_codes: Sequence[str],
        size_multiplier: float,
        created_at: datetime,
    ) -> None:
        """Record the independent central portfolio veto."""
        payload = json.dumps(sorted(reason_codes), separators=(",", ":"))
        self._write(
            "INSERT INTO portfolio_limit_decisions"
            " (session_id, decision_id, cleared, reason_codes_json, size_multiplier, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (
                session_id,
                decision_id,
                int(cleared),
                payload,
                round(size_multiplier, 4),
                created_at.isoformat(),
            ),
        )

    def portfolio_limit_decisions_for(self, session_id: str) -> list[sqlite3.Row]:
        return self._rows(
            "SELECT * FROM portfolio_limit_decisions WHERE session_id = ? ORDER BY id",
            (session_id,),
        )

    def save_intercepted_order(
        self,
        session_id: str,
        *,
        client_order_id: str,
        decision_id: str,
        proposal_id: str,
        state: str,
        reason_codes: Sequence[str],
        created_at: datetime,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """Record a proposal stopped before Place Trade. This is not an order."""
        reasons = json.dumps(sorted(reason_codes), separators=(",", ":"))
        details = json.dumps(metadata or {}, sort_keys=True, separators=(",", ":"))
        self._write(
            "INSERT INTO intercepted_orders"
            " (client_order_id, session_id, decision_id, proposal_id, state,"
            "  reason_codes_json, created_at, metadata_json)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)"
            " ON CONFLICT(client_order_id) DO NOTHING",
            (
                client_order_id,
                session_id,
                decision_id,
                proposal_id,
                state,
                reasons,
                created_at.isoformat(),
                details,
            ),
        )

    def intercepted_orders_for(self, session_id: str) -> list[sqlite3.Row]:
        return self._rows(
            "SELECT * FROM intercepted_orders WHERE session_id = ? ORDER BY created_at,"
            " client_order_id",
            (session_id,),
        )

    def save_health_event(
        self,
        session_id: str,
        *,
        component: str,
        status: str,
        detail: str,
        created_at: datetime,
        latency_ms: float = 0.0,
    ) -> None:
        self._write(
            "INSERT INTO health_events"
            " (session_id, component, status, latency_ms, detail, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (
                session_id,
                component,
                status,
                round(latency_ms, 3),
                detail,
                created_at.isoformat(),
            ),
        )

    def health_events_for(self, session_id: str) -> list[sqlite3.Row]:
        return self._rows(
            "SELECT * FROM health_events WHERE session_id = ? ORDER BY id", (session_id,)
        )

    def save_alert(
        self,
        session_id: str,
        *,
        severity: str,
        reason_code: str,
        message: str,
        created_at: datetime,
    ) -> None:
        self._write(
            "INSERT INTO alerts"
            " (session_id, severity, reason_code, message, created_at)"
            " VALUES (?, ?, ?, ?, ?)",
            (session_id, severity, reason_code, message, created_at.isoformat()),
        )

    def alerts_for(self, session_id: str) -> list[sqlite3.Row]:
        return self._rows(
            "SELECT * FROM alerts WHERE session_id = ? ORDER BY id", (session_id,)
        )

    def save_ledger_event(
        self,
        session_id: str,
        *,
        agent_name: str,
        event_type: str,
        created_at: datetime,
        decision_id: str = "",
        proposal_id: str = "",
        index_name: str = "",
        driver_key: str = "",
        reason_codes: Sequence[str] = (),
        metadata: dict[str, Any] | None = None,
    ) -> None:
        reasons = json.dumps(sorted(reason_codes), separators=(",", ":"))
        details = json.dumps(metadata or {}, sort_keys=True, separators=(",", ":"))
        self._write(
            "INSERT INTO ledger_events"
            " (session_id, agent_name, event_type, decision_id, proposal_id, index_name,"
            "  driver_key, reason_codes_json, metadata_json, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                session_id,
                agent_name,
                event_type,
                decision_id,
                proposal_id,
                index_name,
                driver_key,
                reasons,
                details,
                created_at.isoformat(),
            ),
        )

    def ledger_events_between(self, start: datetime, end: datetime) -> list[sqlite3.Row]:
        return self._rows(
            "SELECT * FROM ledger_events WHERE created_at >= ? AND created_at < ?"
            " ORDER BY created_at, id",
            (start.isoformat(), end.isoformat()),
        )

    def save_ledger_outcome(
        self,
        session_id: str,
        *,
        decision_id: str,
        realised_pnl: float,
        outcome_source: str,
        outcome_label: str,
        created_at: datetime,
    ) -> None:
        """Persist a labelled outcome. Only fixture and dry_run labels are valid."""
        allowed = {"fixture", "dry_run"}
        if outcome_label not in allowed or outcome_source not in allowed:
            raise ValueError("outcome must be labelled fixture or dry_run, never live")
        self._write(
            "INSERT INTO ledger_outcomes"
            " (session_id, decision_id, realised_pnl, outcome_source, outcome_label, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (
                session_id,
                decision_id,
                round(realised_pnl, 4),
                outcome_source,
                outcome_label,
                created_at.isoformat(),
            ),
        )

    def ledger_outcomes_between(self, start: datetime, end: datetime) -> list[sqlite3.Row]:
        return self._rows(
            "SELECT * FROM ledger_outcomes WHERE created_at >= ? AND created_at < ?"
            " ORDER BY created_at, id",
            (start.isoformat(), end.isoformat()),
        )

    # -- Stage 7A: NIFTY context and explanations -------------------------

    def save_nifty_context(
        self,
        session_id: str,
        *,
        driver_key: str,
        story_count: int,
        thin_evidence: bool,
        weight: float,
        permids: Sequence[str],
        matched_constituents: Sequence[dict[str, Any]],
        rsi: dict[str, Any],
        chain: dict[str, Any],
        created_at: datetime,
    ) -> None:
        """Store the exact evidence behind one NIFTY driver in one session."""
        self._write(
            "INSERT INTO nifty_context"
            " (session_id, driver_key, story_count, thin_evidence, weight, permids_json,"
            "  matched_constituents_json, rsi_json, chain_json, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
            " ON CONFLICT(session_id, driver_key) DO NOTHING",
            (
                session_id,
                driver_key,
                int(story_count),
                int(thin_evidence),
                round(float(weight), 6),
                json.dumps(sorted(permids), separators=(",", ":")),
                json.dumps(list(matched_constituents), sort_keys=True, separators=(",", ":")),
                json.dumps(rsi, sort_keys=True, separators=(",", ":")),
                json.dumps(chain, sort_keys=True, separators=(",", ":")),
                created_at.isoformat(),
            ),
        )

    def nifty_contexts_for(self, session_id: str) -> list[sqlite3.Row]:
        return self._rows(
            "SELECT * FROM nifty_context WHERE session_id = ? ORDER BY driver_key",
            (session_id,),
        )

    def save_proposal_explanation(
        self,
        session_id: str,
        *,
        proposal_id: str,
        decision_id: str,
        driver_key: str,
        event_code: str,
        story_ids: Sequence[str],
        permids: Sequence[str],
        matched_constituents: Sequence[dict[str, Any]],
        sentiment_inputs: Sequence[dict[str, Any]],
        rsi: dict[str, Any],
        chain: dict[str, Any],
        risk_reason_codes: Sequence[str],
        decision_reason_codes: Sequence[str],
        main_index_reason_codes: Sequence[str],
        central_reason_codes: Sequence[str],
        reason_codes: Sequence[str],
        created_at: datetime,
    ) -> None:
        """Store one explainable NIFTY proposal. No order is implied."""
        payload = (
            session_id,
            proposal_id,
            decision_id,
            driver_key,
            event_code,
            json.dumps(sorted(story_ids), separators=(",", ":")),
            json.dumps(sorted(permids), separators=(",", ":")),
            json.dumps(list(matched_constituents), sort_keys=True, separators=(",", ":")),
            json.dumps(list(sentiment_inputs), sort_keys=True, separators=(",", ":")),
            json.dumps(rsi, sort_keys=True, separators=(",", ":")),
            json.dumps(chain, sort_keys=True, separators=(",", ":")),
            json.dumps(sorted(risk_reason_codes), separators=(",", ":")),
            json.dumps(sorted(decision_reason_codes), separators=(",", ":")),
            json.dumps(sorted(main_index_reason_codes), separators=(",", ":")),
            json.dumps(sorted(central_reason_codes), separators=(",", ":")),
            json.dumps(sorted(reason_codes), separators=(",", ":")),
            created_at.isoformat(),
        )
        self._write(
            "INSERT INTO nifty_proposal_explanations"
            " (session_id, proposal_id, decision_id, driver_key, event_code, story_ids_json,"
            "  permids_json, matched_constituents_json, sentiment_inputs_json, rsi_json,"
            "  chain_json, risk_reason_codes_json, decision_reason_codes_json,"
            "  main_index_reason_codes_json, central_reason_codes_json, reason_codes_json,"
            "  created_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
            " ON CONFLICT(session_id, proposal_id) DO UPDATE SET"
            "   decision_id = excluded.decision_id,"
            "   driver_key = excluded.driver_key,"
            "   event_code = excluded.event_code,"
            "   story_ids_json = excluded.story_ids_json,"
            "   permids_json = excluded.permids_json,"
            "   matched_constituents_json = excluded.matched_constituents_json,"
            "   sentiment_inputs_json = excluded.sentiment_inputs_json,"
            "   rsi_json = excluded.rsi_json,"
            "   chain_json = excluded.chain_json,"
            "   risk_reason_codes_json = excluded.risk_reason_codes_json,"
            "   decision_reason_codes_json = excluded.decision_reason_codes_json,"
            "   main_index_reason_codes_json = excluded.main_index_reason_codes_json,"
            "   central_reason_codes_json = excluded.central_reason_codes_json,"
            "   reason_codes_json = excluded.reason_codes_json,"
            "   created_at = excluded.created_at",
            payload,
        )

    def proposal_explanations_for(self, session_id: str) -> list[sqlite3.Row]:
        return self._rows(
            "SELECT * FROM nifty_proposal_explanations"
            " WHERE session_id = ? ORDER BY driver_key, proposal_id",
            (session_id,),
        )

    def proposal_explanation(
        self, proposal_id: str, session_id: str | None = None
    ) -> sqlite3.Row | None:
        if session_id is None:
            rows = self._rows(
                "SELECT * FROM nifty_proposal_explanations"
                " WHERE proposal_id = ? ORDER BY created_at DESC, id DESC LIMIT 1",
                (proposal_id,),
            )
        else:
            rows = self._rows(
                "SELECT * FROM nifty_proposal_explanations"
                " WHERE proposal_id = ? AND session_id = ? ORDER BY id DESC LIMIT 1",
                (proposal_id, session_id),
            )
        return rows[0] if rows else None

    def save_nifty_news_smoke(
        self,
        session_id: str,
        *,
        start: datetime,
        end: datetime,
        raw_stories: int,
        routed_stories: int,
        result: str,
        story_ids: Sequence[str],
        created_at: datetime,
    ) -> None:
        """Record the outcome of one real poll, including a documented no-story poll."""
        allowed = {"routed", "no_story", "session_error", "poll_error"}
        if result not in allowed:
            raise ValueError(f"unknown news-smoke result {result!r}")
        self._write(
            "INSERT INTO nifty_news_smoke"
            " (session_id, start_utc, end_utc, raw_stories, routed_stories, result,"
            "  story_ids_json, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                session_id,
                start.isoformat(),
                end.isoformat(),
                int(raw_stories),
                int(routed_stories),
                result,
                json.dumps(sorted(story_ids), separators=(",", ":")),
                created_at.isoformat(),
            ),
        )

    def nifty_news_smokes_for(self, session_id: str) -> list[sqlite3.Row]:
        return self._rows(
            "SELECT * FROM nifty_news_smoke WHERE session_id = ? ORDER BY id",
            (session_id,),
        )

    # -- Stage 7B: BANKNIFTY context and explanations ---------------------

    def news_for_index(self, index_name: str) -> list[sqlite3.Row]:
        """Stored news with a real Stage 4 route for one index."""
        return self._rows(
            "SELECT n.story_id, n.published_at_utc, n.source_code, n.headline"
            " FROM news_items n JOIN index_routing r ON r.story_id = n.story_id"
            " WHERE r.index_name = ? AND r.reason = 'entity'"
            " ORDER BY n.published_at_utc, n.story_id",
            (index_name,),
        )

    def save_banknifty_context(
        self,
        session_id: str,
        *,
        driver_key: str,
        story_count: int,
        thin_evidence: bool,
        weight: float,
        permids: Sequence[str],
        matched_constituents: Sequence[dict[str, Any]],
        rsi: dict[str, Any],
        chain: dict[str, Any],
        created_at: datetime,
    ) -> None:
        """Store the exact evidence behind one BANKNIFTY driver."""
        self._write(
            "INSERT INTO banknifty_context"
            " (session_id, driver_key, story_count, thin_evidence, weight, permids_json,"
            "  matched_constituents_json, rsi_json, chain_json, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
            " ON CONFLICT(session_id, driver_key) DO NOTHING",
            (
                session_id,
                driver_key,
                int(story_count),
                int(thin_evidence),
                round(float(weight), 6),
                json.dumps(sorted(permids), separators=(",", ":")),
                json.dumps(list(matched_constituents), sort_keys=True, separators=(",", ":")),
                json.dumps(rsi, sort_keys=True, separators=(",", ":")),
                json.dumps(chain, sort_keys=True, separators=(",", ":")),
                created_at.isoformat(),
            ),
        )

    def banknifty_contexts_for(self, session_id: str) -> list[sqlite3.Row]:
        return self._rows(
            "SELECT * FROM banknifty_context WHERE session_id = ? ORDER BY driver_key",
            (session_id,),
        )

    def save_banknifty_proposal_explanation(
        self,
        session_id: str,
        *,
        proposal_id: str,
        decision_id: str,
        driver_key: str,
        event_code: str,
        story_ids: Sequence[str],
        permids: Sequence[str],
        matched_constituents: Sequence[dict[str, Any]],
        sentiment_inputs: Sequence[dict[str, Any]],
        rsi: dict[str, Any],
        chain: dict[str, Any],
        risk_reason_codes: Sequence[str],
        decision_reason_codes: Sequence[str],
        main_index_reason_codes: Sequence[str],
        central_reason_codes: Sequence[str],
        reason_codes: Sequence[str],
        created_at: datetime,
    ) -> None:
        """Store one explainable BANKNIFTY proposal. No order is implied."""
        self._write(
            "INSERT INTO banknifty_proposal_explanations"
            " (session_id, proposal_id, decision_id, driver_key, event_code, story_ids_json,"
            "  permids_json, matched_constituents_json, sentiment_inputs_json, rsi_json,"
            "  chain_json, risk_reason_codes_json, decision_reason_codes_json,"
            "  main_index_reason_codes_json, central_reason_codes_json, reason_codes_json,"
            "  created_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
            " ON CONFLICT(session_id, proposal_id) DO UPDATE SET"
            "   decision_id = excluded.decision_id,"
            "   driver_key = excluded.driver_key,"
            "   event_code = excluded.event_code,"
            "   story_ids_json = excluded.story_ids_json,"
            "   permids_json = excluded.permids_json,"
            "   matched_constituents_json = excluded.matched_constituents_json,"
            "   sentiment_inputs_json = excluded.sentiment_inputs_json,"
            "   rsi_json = excluded.rsi_json,"
            "   chain_json = excluded.chain_json,"
            "   risk_reason_codes_json = excluded.risk_reason_codes_json,"
            "   decision_reason_codes_json = excluded.decision_reason_codes_json,"
            "   main_index_reason_codes_json = excluded.main_index_reason_codes_json,"
            "   central_reason_codes_json = excluded.central_reason_codes_json,"
            "   reason_codes_json = excluded.reason_codes_json,"
            "   created_at = excluded.created_at",
            (
                session_id,
                proposal_id,
                decision_id,
                driver_key,
                event_code,
                json.dumps(sorted(story_ids), separators=(",", ":")),
                json.dumps(sorted(permids), separators=(",", ":")),
                json.dumps(list(matched_constituents), sort_keys=True, separators=(",", ":")),
                json.dumps(list(sentiment_inputs), sort_keys=True, separators=(",", ":")),
                json.dumps(rsi, sort_keys=True, separators=(",", ":")),
                json.dumps(chain, sort_keys=True, separators=(",", ":")),
                json.dumps(sorted(risk_reason_codes), separators=(",", ":")),
                json.dumps(sorted(decision_reason_codes), separators=(",", ":")),
                json.dumps(sorted(main_index_reason_codes), separators=(",", ":")),
                json.dumps(sorted(central_reason_codes), separators=(",", ":")),
                json.dumps(sorted(reason_codes), separators=(",", ":")),
                created_at.isoformat(),
            ),
        )

    def banknifty_proposal_explanations_for(self, session_id: str) -> list[sqlite3.Row]:
        return self._rows(
            "SELECT * FROM banknifty_proposal_explanations"
            " WHERE session_id = ? ORDER BY driver_key, proposal_id",
            (session_id,),
        )

    def banknifty_proposal_explanation(
        self, proposal_id: str, session_id: str | None = None
    ) -> sqlite3.Row | None:
        if session_id is None:
            rows = self._rows(
                "SELECT * FROM banknifty_proposal_explanations"
                " WHERE proposal_id = ? ORDER BY created_at DESC, id DESC LIMIT 1",
                (proposal_id,),
            )
        else:
            rows = self._rows(
                "SELECT * FROM banknifty_proposal_explanations"
                " WHERE proposal_id = ? AND session_id = ? ORDER BY id DESC LIMIT 1",
                (proposal_id, session_id),
            )
        return rows[0] if rows else None

    def save_banknifty_news_smoke(
        self,
        session_id: str,
        *,
        start: datetime,
        end: datetime,
        raw_stories: int,
        routed_stories: int,
        result: str,
        story_ids: Sequence[str],
        created_at: datetime,
    ) -> None:
        """Record one real BANKNIFTY poll, including a documented no-story poll."""
        allowed = {"routed", "no_story", "session_error", "poll_error"}
        if result not in allowed:
            raise ValueError(f"unknown news-smoke result {result!r}")
        self._write(
            "INSERT INTO banknifty_news_smoke"
            " (session_id, start_utc, end_utc, raw_stories, routed_stories, result,"
            "  story_ids_json, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                session_id,
                start.isoformat(),
                end.isoformat(),
                int(raw_stories),
                int(routed_stories),
                result,
                json.dumps(sorted(story_ids), separators=(",", ":")),
                created_at.isoformat(),
            ),
        )

    def banknifty_news_smokes_for(self, session_id: str) -> list[sqlite3.Row]:
        return self._rows(
            "SELECT * FROM banknifty_news_smoke WHERE session_id = ? ORDER BY id",
            (session_id,),
        )

    # -- Stage 7C: FINNIFTY context and explanations ----------------------

    def save_finnifty_context(
        self,
        session_id: str,
        *,
        driver_key: str,
        story_count: int,
        thin_evidence: bool,
        weight: float,
        permids: Sequence[str],
        matched_constituents: Sequence[dict[str, Any]],
        rsi: dict[str, Any],
        chain: dict[str, Any],
        created_at: datetime,
    ) -> None:
        """Store the exact evidence behind one FINNIFTY driver."""
        self._write(
            "INSERT INTO finnifty_context"
            " (session_id, driver_key, story_count, thin_evidence, weight, permids_json,"
            "  matched_constituents_json, rsi_json, chain_json, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
            " ON CONFLICT(session_id, driver_key) DO NOTHING",
            (
                session_id,
                driver_key,
                int(story_count),
                int(thin_evidence),
                round(float(weight), 6),
                json.dumps(sorted(permids), separators=(",", ":")),
                json.dumps(list(matched_constituents), sort_keys=True, separators=(",", ":")),
                json.dumps(rsi, sort_keys=True, separators=(",", ":")),
                json.dumps(chain, sort_keys=True, separators=(",", ":")),
                created_at.isoformat(),
            ),
        )

    def finnifty_contexts_for(self, session_id: str) -> list[sqlite3.Row]:
        return self._rows(
            "SELECT * FROM finnifty_context WHERE session_id = ? ORDER BY driver_key",
            (session_id,),
        )

    def save_finnifty_proposal_explanation(
        self,
        session_id: str,
        *,
        proposal_id: str,
        decision_id: str,
        driver_key: str,
        event_code: str,
        story_ids: Sequence[str],
        permids: Sequence[str],
        matched_constituents: Sequence[dict[str, Any]],
        sentiment_inputs: Sequence[dict[str, Any]],
        rsi: dict[str, Any],
        chain: dict[str, Any],
        risk_reason_codes: Sequence[str],
        decision_reason_codes: Sequence[str],
        main_index_reason_codes: Sequence[str],
        central_reason_codes: Sequence[str],
        reason_codes: Sequence[str],
        created_at: datetime,
    ) -> None:
        """Store one explainable FINNIFTY proposal. No order is implied."""
        self._write(
            "INSERT INTO finnifty_proposal_explanations"
            " (session_id, proposal_id, decision_id, driver_key, event_code, story_ids_json,"
            "  permids_json, matched_constituents_json, sentiment_inputs_json, rsi_json,"
            "  chain_json, risk_reason_codes_json, decision_reason_codes_json,"
            "  main_index_reason_codes_json, central_reason_codes_json, reason_codes_json,"
            "  created_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
            " ON CONFLICT(session_id, proposal_id) DO UPDATE SET"
            "   decision_id = excluded.decision_id,"
            "   driver_key = excluded.driver_key,"
            "   event_code = excluded.event_code,"
            "   story_ids_json = excluded.story_ids_json,"
            "   permids_json = excluded.permids_json,"
            "   matched_constituents_json = excluded.matched_constituents_json,"
            "   sentiment_inputs_json = excluded.sentiment_inputs_json,"
            "   rsi_json = excluded.rsi_json,"
            "   chain_json = excluded.chain_json,"
            "   risk_reason_codes_json = excluded.risk_reason_codes_json,"
            "   decision_reason_codes_json = excluded.decision_reason_codes_json,"
            "   main_index_reason_codes_json = excluded.main_index_reason_codes_json,"
            "   central_reason_codes_json = excluded.central_reason_codes_json,"
            "   reason_codes_json = excluded.reason_codes_json,"
            "   created_at = excluded.created_at",
            (
                session_id,
                proposal_id,
                decision_id,
                driver_key,
                event_code,
                json.dumps(sorted(story_ids), separators=(",", ":")),
                json.dumps(sorted(permids), separators=(",", ":")),
                json.dumps(list(matched_constituents), sort_keys=True, separators=(",", ":")),
                json.dumps(list(sentiment_inputs), sort_keys=True, separators=(",", ":")),
                json.dumps(rsi, sort_keys=True, separators=(",", ":")),
                json.dumps(chain, sort_keys=True, separators=(",", ":")),
                json.dumps(sorted(risk_reason_codes), separators=(",", ":")),
                json.dumps(sorted(decision_reason_codes), separators=(",", ":")),
                json.dumps(sorted(main_index_reason_codes), separators=(",", ":")),
                json.dumps(sorted(central_reason_codes), separators=(",", ":")),
                json.dumps(sorted(reason_codes), separators=(",", ":")),
                created_at.isoformat(),
            ),
        )

    def finnifty_proposal_explanations_for(self, session_id: str) -> list[sqlite3.Row]:
        return self._rows(
            "SELECT * FROM finnifty_proposal_explanations"
            " WHERE session_id = ? ORDER BY driver_key, proposal_id",
            (session_id,),
        )

    def finnifty_proposal_explanation(
        self, proposal_id: str, session_id: str | None = None
    ) -> sqlite3.Row | None:
        if session_id is None:
            rows = self._rows(
                "SELECT * FROM finnifty_proposal_explanations"
                " WHERE proposal_id = ? ORDER BY created_at DESC, id DESC LIMIT 1",
                (proposal_id,),
            )
        else:
            rows = self._rows(
                "SELECT * FROM finnifty_proposal_explanations"
                " WHERE proposal_id = ? AND session_id = ? ORDER BY id DESC LIMIT 1",
                (proposal_id, session_id),
            )
        return rows[0] if rows else None

    def save_finnifty_news_smoke(
        self,
        session_id: str,
        *,
        start: datetime,
        end: datetime,
        raw_stories: int,
        routed_stories: int,
        result: str,
        story_ids: Sequence[str],
        created_at: datetime,
    ) -> None:
        """Record one real FINNIFTY poll, including a documented no-story poll."""
        allowed = {"routed", "no_story", "session_error", "poll_error"}
        if result not in allowed:
            raise ValueError(f"unknown news-smoke result {result!r}")
        self._write(
            "INSERT INTO finnifty_news_smoke"
            " (session_id, start_utc, end_utc, raw_stories, routed_stories, result,"
            "  story_ids_json, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                session_id,
                start.isoformat(),
                end.isoformat(),
                int(raw_stories),
                int(routed_stories),
                result,
                json.dumps(sorted(story_ids), separators=(",", ":")),
                created_at.isoformat(),
            ),
        )

    def finnifty_news_smokes_for(self, session_id: str) -> list[sqlite3.Row]:
        return self._rows(
            "SELECT * FROM finnifty_news_smoke WHERE session_id = ? ORDER BY id",
            (session_id,),
        )

    # -- Stage 7D: SENSEX shadow context and decisions --------------------

    def save_sensex_context(
        self,
        session_id: str,
        *,
        driver_key: str,
        story_count: int,
        thin_evidence: bool,
        weight: float,
        permids: Sequence[str],
        matched_constituents: Sequence[dict[str, Any]],
        rsi: dict[str, Any],
        chain: dict[str, Any],
        created_at: datetime,
    ) -> None:
        """Store the exact evidence behind one SENSEX shadow driver."""
        self._write(
            "INSERT INTO sensex_context"
            " (session_id, driver_key, story_count, thin_evidence, weight, permids_json,"
            "  matched_constituents_json, rsi_json, chain_json, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
            " ON CONFLICT(session_id, driver_key) DO NOTHING",
            (
                session_id,
                driver_key,
                int(story_count),
                int(thin_evidence),
                round(float(weight), 6),
                json.dumps(sorted(permids), separators=(",", ":")),
                json.dumps(list(matched_constituents), sort_keys=True, separators=(",", ":")),
                json.dumps(rsi, sort_keys=True, separators=(",", ":")),
                json.dumps(chain, sort_keys=True, separators=(",", ":")),
                created_at.isoformat(),
            ),
        )

    def sensex_contexts_for(self, session_id: str) -> list[sqlite3.Row]:
        return self._rows(
            "SELECT * FROM sensex_context WHERE session_id = ? ORDER BY driver_key",
            (session_id,),
        )

    def save_sensex_shadow_decision(
        self,
        session_id: str,
        *,
        shadow_decision_id: str,
        decision_id: str,
        driver_key: str,
        event_code: str,
        story_ids: Sequence[str],
        permids: Sequence[str],
        matched_constituents: Sequence[dict[str, Any]],
        sentiment_inputs: Sequence[dict[str, Any]],
        rsi: dict[str, Any],
        chain: dict[str, Any],
        risk_reason_codes: Sequence[str],
        decision_reason_codes: Sequence[str],
        main_index_reason_codes: Sequence[str],
        reason_codes: Sequence[str],
        thin_evidence: bool,
        created_at: datetime,
    ) -> None:
        """Store one SENSEX shadow decision. It is never a trade proposal."""
        self._write(
            "INSERT INTO sensex_shadow_decisions"
            " (session_id, shadow_decision_id, decision_id, driver_key, event_code,"
            "  story_ids_json, permids_json, matched_constituents_json, sentiment_inputs_json,"
            "  rsi_json, chain_json, risk_reason_codes_json, decision_reason_codes_json,"
            "  main_index_reason_codes_json, reason_codes_json, thin_evidence, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
            " ON CONFLICT(session_id, shadow_decision_id) DO UPDATE SET"
            "   decision_id = excluded.decision_id,"
            "   driver_key = excluded.driver_key,"
            "   event_code = excluded.event_code,"
            "   story_ids_json = excluded.story_ids_json,"
            "   permids_json = excluded.permids_json,"
            "   matched_constituents_json = excluded.matched_constituents_json,"
            "   sentiment_inputs_json = excluded.sentiment_inputs_json,"
            "   rsi_json = excluded.rsi_json,"
            "   chain_json = excluded.chain_json,"
            "   risk_reason_codes_json = excluded.risk_reason_codes_json,"
            "   decision_reason_codes_json = excluded.decision_reason_codes_json,"
            "   main_index_reason_codes_json = excluded.main_index_reason_codes_json,"
            "   reason_codes_json = excluded.reason_codes_json,"
            "   thin_evidence = excluded.thin_evidence,"
            "   created_at = excluded.created_at",
            (
                session_id,
                shadow_decision_id,
                decision_id,
                driver_key,
                event_code,
                json.dumps(sorted(story_ids), separators=(",", ":")),
                json.dumps(sorted(permids), separators=(",", ":")),
                json.dumps(list(matched_constituents), sort_keys=True, separators=(",", ":")),
                json.dumps(list(sentiment_inputs), sort_keys=True, separators=(",", ":")),
                json.dumps(rsi, sort_keys=True, separators=(",", ":")),
                json.dumps(chain, sort_keys=True, separators=(",", ":")),
                json.dumps(sorted(risk_reason_codes), separators=(",", ":")),
                json.dumps(sorted(decision_reason_codes), separators=(",", ":")),
                json.dumps(sorted(main_index_reason_codes), separators=(",", ":")),
                json.dumps(sorted(reason_codes), separators=(",", ":")),
                int(thin_evidence),
                created_at.isoformat(),
            ),
        )

    def sensex_shadow_decisions_for(self, session_id: str) -> list[sqlite3.Row]:
        return self._rows(
            "SELECT * FROM sensex_shadow_decisions"
            " WHERE session_id = ? ORDER BY driver_key, shadow_decision_id",
            (session_id,),
        )

    def sensex_shadow_decision(
        self, shadow_decision_id: str, session_id: str | None = None
    ) -> sqlite3.Row | None:
        if session_id is None:
            rows = self._rows(
                "SELECT * FROM sensex_shadow_decisions"
                " WHERE shadow_decision_id = ?"
                " ORDER BY created_at DESC, id DESC LIMIT 1",
                (shadow_decision_id,),
            )
        else:
            rows = self._rows(
                "SELECT * FROM sensex_shadow_decisions"
                " WHERE shadow_decision_id = ? AND session_id = ?"
                " ORDER BY id DESC LIMIT 1",
                (shadow_decision_id, session_id),
            )
        return rows[0] if rows else None

    def save_sensex_news_smoke(
        self,
        session_id: str,
        *,
        start: datetime,
        end: datetime,
        raw_stories: int,
        routed_stories: int,
        result: str,
        story_ids: Sequence[str],
        created_at: datetime,
    ) -> None:
        """Record one real SENSEX poll, including a documented no-story poll."""
        allowed = {"routed", "no_story", "session_error", "poll_error"}
        if result not in allowed:
            raise ValueError(f"unknown news-smoke result {result!r}")
        self._write(
            "INSERT INTO sensex_news_smoke"
            " (session_id, start_utc, end_utc, raw_stories, routed_stories, result,"
            "  story_ids_json, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                session_id,
                start.isoformat(),
                end.isoformat(),
                int(raw_stories),
                int(routed_stories),
                result,
                json.dumps(sorted(story_ids), separators=(",", ":")),
                created_at.isoformat(),
            ),
        )

    def sensex_news_smokes_for(self, session_id: str) -> list[sqlite3.Row]:
        return self._rows(
            "SELECT * FROM sensex_news_smoke WHERE session_id = ? ORDER BY id",
            (session_id,),
        )
