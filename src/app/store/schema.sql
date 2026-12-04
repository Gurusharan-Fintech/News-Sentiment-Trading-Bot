-- Stage 4 schema. Applied idempotently at every startup, so running it twice is
-- a no-op and running it against an older file adds what is missing.
--
-- Four tables are additions beyond the Stage 4 specification, and each is
-- recorded in PROJECT_STATE.md:
--   index_constituents.permid         routing by entity needs permid -> ric
--   index_constituents.source         'discovery' or 'static', for SENSEX
--   index_routing.reason_detail       which PermID matched
--   story_dedupe                a suppressed story needs somewhere to be recorded
--   sentiment_cache             the classifier cache is keyed by content hash,
--                               not by story id

CREATE TABLE IF NOT EXISTS runs (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    trade_date  TEXT NOT NULL,
    started_at  TEXT NOT NULL,
    ended_at    TEXT,
    status      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS news_items (
    story_id          TEXT PRIMARY KEY,
    published_at_utc  TEXT NOT NULL,
    source_code       TEXT NOT NULL,
    headline          TEXT NOT NULL,
    ingested_at       TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_news_items_published
    ON news_items (published_at_utc);

CREATE TABLE IF NOT EXISTS story_meta (
    story_id            TEXT PRIMARY KEY,
    subject_codes_json  TEXT NOT NULL,
    permids_json        TEXT NOT NULL,
    resolved_at         TEXT NOT NULL,
    attempts            INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS story_sentiment (
    story_id            TEXT PRIMARY KEY,
    direction           INTEGER NOT NULL,
    confidence          REAL NOT NULL,
    classifier_version  TEXT NOT NULL,
    created_at          TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS index_routing (
    story_id      TEXT NOT NULL,
    index_name    TEXT NOT NULL,
    entity_ric    TEXT,
    entity_weight REAL,
    reason        TEXT NOT NULL,
    reason_detail TEXT NOT NULL DEFAULT '',
    created_at    TEXT NOT NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_routing_unique
    ON index_routing (story_id, index_name, reason, IFNULL(entity_ric, ''));

CREATE TABLE IF NOT EXISTS index_constituents (
    index_name  TEXT NOT NULL,
    ric         TEXT NOT NULL,
    name        TEXT NOT NULL,
    weight      REAL NOT NULL,
    as_of       TEXT NOT NULL,
    permid      TEXT,
    source      TEXT NOT NULL DEFAULT 'discovery',
    PRIMARY KEY (index_name, ric)
);

CREATE TABLE IF NOT EXISTS story_dedupe (
    story_id     TEXT PRIMARY KEY,
    survivor_id  TEXT NOT NULL,
    rule         TEXT NOT NULL,
    similarity   REAL NOT NULL,
    created_at   TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sentiment_cache (
    cache_key           TEXT PRIMARY KEY,
    direction           INTEGER NOT NULL,
    confidence          REAL NOT NULL,
    classifier_version  TEXT NOT NULL,
    created_at          TEXT NOT NULL
);

-- Stage 5 additions. These tables are additive, so SCHEMA_VERSION is not
-- bumped: apply_schema() runs this script on every connect and CREATE TABLE
-- IF NOT EXISTS is enough. Nothing here changes the shape of a Stage 4 table.

CREATE TABLE IF NOT EXISTS intraday_sessions (
    session_id    TEXT PRIMARY KEY,
    trade_date    TEXT NOT NULL,
    started_at    TEXT NOT NULL,
    ended_at      TEXT,
    state         TEXT NOT NULL,
    config_hash   TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS agent_outputs (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    cache_key       TEXT NOT NULL,
    session_id      TEXT NOT NULL,
    sequence        INTEGER NOT NULL,
    agent_name      TEXT NOT NULL,
    output_type     TEXT NOT NULL,
    prompt_version  TEXT NOT NULL,
    model_id        TEXT NOT NULL,
    inputs_json     TEXT NOT NULL,
    output_json     TEXT NOT NULL,
    created_at      TEXT NOT NULL,
    UNIQUE (session_id, cache_key)
);

CREATE INDEX IF NOT EXISTS idx_agent_outputs_session
    ON agent_outputs (session_id, sequence);
CREATE INDEX IF NOT EXISTS idx_agent_outputs_cache
    ON agent_outputs (cache_key);

CREATE TABLE IF NOT EXISTS latency_records (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id    TEXT NOT NULL,
    hop           TEXT NOT NULL,
    latency_ms    REAL NOT NULL,
    created_at    TEXT NOT NULL,
    metadata_json TEXT NOT NULL DEFAULT '{}'
);

CREATE INDEX IF NOT EXISTS idx_latency_session
    ON latency_records (session_id, id);

CREATE TABLE IF NOT EXISTS execution_reports (
    client_order_id  TEXT PRIMARY KEY,
    session_id       TEXT NOT NULL,
    broker_order_id  TEXT NOT NULL,
    state            TEXT NOT NULL,
    filled_qty       INTEGER NOT NULL,
    avg_price        REAL NOT NULL,
    slippage         REAL NOT NULL,
    created_at       TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_execution_session
    ON execution_reports (session_id, created_at);

CREATE TABLE IF NOT EXISTS recovery_state (
    session_id      TEXT PRIMARY KEY,
    state           TEXT NOT NULL,
    entries_allowed INTEGER NOT NULL,
    flat            INTEGER NOT NULL,
    reason          TEXT NOT NULL,
    updated_at      TEXT NOT NULL
);

-- Stage 6 additions. Every table is additive. created_at is always UTC and is
-- written by the caller from clock.now_utc through the shared helpers.

CREATE TABLE IF NOT EXISTS collapse_records (
    id                     INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id             TEXT NOT NULL,
    driver_key             TEXT NOT NULL,
    survivor_decision_id   TEXT NOT NULL,
    suppressed_decision_id TEXT NOT NULL,
    reason_code            TEXT NOT NULL,
    created_at             TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_collapse_session
    ON collapse_records (session_id, driver_key);

CREATE TABLE IF NOT EXISTS portfolio_limit_decisions (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id       TEXT NOT NULL,
    decision_id      TEXT NOT NULL,
    cleared          INTEGER NOT NULL,
    reason_codes_json TEXT NOT NULL,
    size_multiplier   REAL NOT NULL,
    created_at       TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_limit_decision_session
    ON portfolio_limit_decisions (session_id, created_at);

CREATE TABLE IF NOT EXISTS intercepted_orders (
    client_order_id  TEXT PRIMARY KEY,
    session_id       TEXT NOT NULL,
    decision_id      TEXT NOT NULL,
    proposal_id      TEXT NOT NULL,
    state            TEXT NOT NULL,
    reason_codes_json TEXT NOT NULL,
    created_at       TEXT NOT NULL,
    metadata_json    TEXT NOT NULL DEFAULT '{}'
);

CREATE INDEX IF NOT EXISTS idx_intercepted_session
    ON intercepted_orders (session_id, created_at);

CREATE TABLE IF NOT EXISTS health_events (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id  TEXT NOT NULL,
    component   TEXT NOT NULL,
    status      TEXT NOT NULL,
    latency_ms  REAL NOT NULL DEFAULT 0.0,
    detail      TEXT NOT NULL DEFAULT '',
    created_at  TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_health_session
    ON health_events (session_id, created_at);

CREATE TABLE IF NOT EXISTS alerts (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id  TEXT NOT NULL,
    severity    TEXT NOT NULL,
    reason_code TEXT NOT NULL,
    message     TEXT NOT NULL,
    created_at  TEXT NOT NULL,
    resolved    INTEGER NOT NULL DEFAULT 0
);

CREATE INDEX IF NOT EXISTS idx_alert_session
    ON alerts (session_id, created_at);

CREATE TABLE IF NOT EXISTS ledger_events (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id       TEXT NOT NULL,
    agent_name       TEXT NOT NULL,
    event_type       TEXT NOT NULL,
    decision_id      TEXT NOT NULL DEFAULT '',
    proposal_id      TEXT NOT NULL DEFAULT '',
    index_name       TEXT NOT NULL DEFAULT '',
    driver_key       TEXT NOT NULL DEFAULT '',
    reason_codes_json TEXT NOT NULL DEFAULT '[]',
    metadata_json    TEXT NOT NULL DEFAULT '{}',
    created_at       TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_ledger_events_created
    ON ledger_events (created_at, agent_name);
CREATE INDEX IF NOT EXISTS idx_ledger_events_session
    ON ledger_events (session_id, id);

CREATE TABLE IF NOT EXISTS ledger_outcomes (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id     TEXT NOT NULL,
    decision_id    TEXT NOT NULL,
    realised_pnl   REAL NOT NULL,
    outcome_source TEXT NOT NULL,
    outcome_label  TEXT NOT NULL,
    created_at     TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_ledger_outcomes_created
    ON ledger_outcomes (created_at, decision_id);

-- Stage 7A additions. NIFTY is the only index with a context or an explanation
-- table in this stage. Every row is dry-run evidence; no row is an order.

CREATE TABLE IF NOT EXISTS nifty_context (
    id                        INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id                TEXT NOT NULL,
    driver_key                TEXT NOT NULL,
    story_count               INTEGER NOT NULL,
    thin_evidence             INTEGER NOT NULL,
    weight                    REAL NOT NULL,
    permids_json              TEXT NOT NULL,
    matched_constituents_json TEXT NOT NULL,
    rsi_json                  TEXT NOT NULL,
    chain_json                TEXT NOT NULL,
    created_at                TEXT NOT NULL,
    UNIQUE (session_id, driver_key)
);

CREATE INDEX IF NOT EXISTS idx_nifty_context_session
    ON nifty_context (session_id, driver_key);

CREATE TABLE IF NOT EXISTS nifty_proposal_explanations (
    id                          INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id                  TEXT NOT NULL,
    proposal_id                 TEXT NOT NULL,
    decision_id                 TEXT NOT NULL,
    driver_key                  TEXT NOT NULL,
    event_code                  TEXT NOT NULL DEFAULT 'NONE',
    story_ids_json              TEXT NOT NULL,
    permids_json                TEXT NOT NULL,
    matched_constituents_json   TEXT NOT NULL,
    sentiment_inputs_json       TEXT NOT NULL,
    rsi_json                    TEXT NOT NULL,
    chain_json                  TEXT NOT NULL,
    risk_reason_codes_json      TEXT NOT NULL DEFAULT '[]',
    decision_reason_codes_json  TEXT NOT NULL DEFAULT '[]',
    main_index_reason_codes_json TEXT NOT NULL DEFAULT '[]',
    central_reason_codes_json   TEXT NOT NULL DEFAULT '[]',
    reason_codes_json           TEXT NOT NULL,
    created_at                  TEXT NOT NULL,
    UNIQUE (session_id, proposal_id)
);

CREATE INDEX IF NOT EXISTS idx_nifty_explanation_proposal
    ON nifty_proposal_explanations (proposal_id, session_id);

CREATE TABLE IF NOT EXISTS nifty_news_smoke (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id      TEXT NOT NULL,
    start_utc       TEXT NOT NULL,
    end_utc         TEXT NOT NULL,
    raw_stories     INTEGER NOT NULL,
    routed_stories  INTEGER NOT NULL,
    result          TEXT NOT NULL,
    story_ids_json  TEXT NOT NULL,
    created_at      TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_nifty_smoke_session
    ON nifty_news_smoke (session_id, created_at);

-- Stage 7B additions. These tables mirror the Stage 7A NIFTY tables so NIFTY
-- rows and replay output are untouched. All rows are dry-run evidence.

CREATE TABLE IF NOT EXISTS banknifty_context (
    id                        INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id                TEXT NOT NULL,
    driver_key                TEXT NOT NULL,
    story_count               INTEGER NOT NULL,
    thin_evidence             INTEGER NOT NULL,
    weight                    REAL NOT NULL,
    permids_json              TEXT NOT NULL,
    matched_constituents_json TEXT NOT NULL,
    rsi_json                  TEXT NOT NULL,
    chain_json                TEXT NOT NULL,
    created_at                TEXT NOT NULL,
    UNIQUE (session_id, driver_key)
);

CREATE INDEX IF NOT EXISTS idx_banknifty_context_session
    ON banknifty_context (session_id, driver_key);

CREATE TABLE IF NOT EXISTS banknifty_proposal_explanations (
    id                          INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id                  TEXT NOT NULL,
    proposal_id                 TEXT NOT NULL,
    decision_id                 TEXT NOT NULL,
    driver_key                  TEXT NOT NULL,
    event_code                  TEXT NOT NULL DEFAULT 'NONE',
    story_ids_json              TEXT NOT NULL,
    permids_json                TEXT NOT NULL,
    matched_constituents_json   TEXT NOT NULL,
    sentiment_inputs_json       TEXT NOT NULL,
    rsi_json                    TEXT NOT NULL,
    chain_json                  TEXT NOT NULL,
    risk_reason_codes_json      TEXT NOT NULL DEFAULT '[]',
    decision_reason_codes_json  TEXT NOT NULL DEFAULT '[]',
    main_index_reason_codes_json TEXT NOT NULL DEFAULT '[]',
    central_reason_codes_json   TEXT NOT NULL DEFAULT '[]',
    reason_codes_json           TEXT NOT NULL,
    created_at                  TEXT NOT NULL,
    UNIQUE (session_id, proposal_id)
);

CREATE INDEX IF NOT EXISTS idx_banknifty_explanation_proposal
    ON banknifty_proposal_explanations (proposal_id, session_id);

CREATE TABLE IF NOT EXISTS banknifty_news_smoke (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id      TEXT NOT NULL,
    start_utc       TEXT NOT NULL,
    end_utc         TEXT NOT NULL,
    raw_stories     INTEGER NOT NULL,
    routed_stories  INTEGER NOT NULL,
    result          TEXT NOT NULL,
    story_ids_json  TEXT NOT NULL,
    created_at      TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_banknifty_smoke_session
    ON banknifty_news_smoke (session_id, created_at);

-- Stage 7C additions. FINNIFTY keeps separate tables so NIFTY and BANKNIFTY
-- replay row shapes are unchanged. All rows are dry-run evidence.

CREATE TABLE IF NOT EXISTS finnifty_context (
    id                        INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id                TEXT NOT NULL,
    driver_key                TEXT NOT NULL,
    story_count               INTEGER NOT NULL,
    thin_evidence             INTEGER NOT NULL,
    weight                    REAL NOT NULL,
    permids_json              TEXT NOT NULL,
    matched_constituents_json TEXT NOT NULL,
    rsi_json                  TEXT NOT NULL,
    chain_json                TEXT NOT NULL,
    created_at                TEXT NOT NULL,
    UNIQUE (session_id, driver_key)
);

CREATE INDEX IF NOT EXISTS idx_finnifty_context_session
    ON finnifty_context (session_id, driver_key);

CREATE TABLE IF NOT EXISTS finnifty_proposal_explanations (
    id                          INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id                  TEXT NOT NULL,
    proposal_id                 TEXT NOT NULL,
    decision_id                 TEXT NOT NULL,
    driver_key                  TEXT NOT NULL,
    event_code                  TEXT NOT NULL DEFAULT 'NONE',
    story_ids_json              TEXT NOT NULL,
    permids_json                TEXT NOT NULL,
    matched_constituents_json   TEXT NOT NULL,
    sentiment_inputs_json       TEXT NOT NULL,
    rsi_json                    TEXT NOT NULL,
    chain_json                  TEXT NOT NULL,
    risk_reason_codes_json      TEXT NOT NULL DEFAULT '[]',
    decision_reason_codes_json  TEXT NOT NULL DEFAULT '[]',
    main_index_reason_codes_json TEXT NOT NULL DEFAULT '[]',
    central_reason_codes_json   TEXT NOT NULL DEFAULT '[]',
    reason_codes_json           TEXT NOT NULL,
    created_at                  TEXT NOT NULL,
    UNIQUE (session_id, proposal_id)
);

CREATE INDEX IF NOT EXISTS idx_finnifty_explanation_proposal
    ON finnifty_proposal_explanations (proposal_id, session_id);

CREATE TABLE IF NOT EXISTS finnifty_news_smoke (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id      TEXT NOT NULL,
    start_utc       TEXT NOT NULL,
    end_utc         TEXT NOT NULL,
    raw_stories     INTEGER NOT NULL,
    routed_stories  INTEGER NOT NULL,
    result          TEXT NOT NULL,
    story_ids_json  TEXT NOT NULL,
    created_at      TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_finnifty_smoke_session
    ON finnifty_news_smoke (session_id, created_at);

-- Stage 7D additions. SENSEX is shadow only: there is no proposal table and
-- no execution path. These tables are dry-run evidence only.

CREATE TABLE IF NOT EXISTS sensex_context (
    id                        INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id                TEXT NOT NULL,
    driver_key                TEXT NOT NULL,
    story_count               INTEGER NOT NULL,
    thin_evidence             INTEGER NOT NULL,
    weight                    REAL NOT NULL,
    permids_json              TEXT NOT NULL,
    matched_constituents_json TEXT NOT NULL,
    rsi_json                  TEXT NOT NULL,
    chain_json                TEXT NOT NULL,
    created_at                TEXT NOT NULL,
    UNIQUE (session_id, driver_key)
);

CREATE INDEX IF NOT EXISTS idx_sensex_context_session
    ON sensex_context (session_id, driver_key);

CREATE TABLE IF NOT EXISTS sensex_shadow_decisions (
    id                          INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id                  TEXT NOT NULL,
    shadow_decision_id          TEXT NOT NULL,
    decision_id                 TEXT NOT NULL,
    driver_key                  TEXT NOT NULL,
    event_code                  TEXT NOT NULL DEFAULT 'NONE',
    story_ids_json              TEXT NOT NULL,
    permids_json                TEXT NOT NULL,
    matched_constituents_json   TEXT NOT NULL,
    sentiment_inputs_json       TEXT NOT NULL,
    rsi_json                    TEXT NOT NULL,
    chain_json                  TEXT NOT NULL,
    risk_reason_codes_json      TEXT NOT NULL DEFAULT '[]',
    decision_reason_codes_json  TEXT NOT NULL DEFAULT '[]',
    main_index_reason_codes_json TEXT NOT NULL DEFAULT '[]',
    reason_codes_json           TEXT NOT NULL,
    thin_evidence               INTEGER NOT NULL,
    created_at                  TEXT NOT NULL,
    UNIQUE (session_id, shadow_decision_id)
);

CREATE INDEX IF NOT EXISTS idx_sensex_shadow_decision
    ON sensex_shadow_decisions (shadow_decision_id, session_id);

CREATE TABLE IF NOT EXISTS sensex_news_smoke (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id      TEXT NOT NULL,
    start_utc       TEXT NOT NULL,
    end_utc         TEXT NOT NULL,
    raw_stories     INTEGER NOT NULL,
    routed_stories  INTEGER NOT NULL,
    result          TEXT NOT NULL,
    story_ids_json  TEXT NOT NULL,
    created_at      TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_sensex_smoke_session
    ON sensex_news_smoke (session_id, created_at);
