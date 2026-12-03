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
