# Stage 8 evidence gap — pre-registration

Pre-registered at `2026-12-05T19:13:09.661682Z`, before any vendor fetch or
scoring for this holdout. This file is committed before the first fetch commit.

## Hypothesis

Stage 7 clustering with PermID metadata reconstructed at the D session boundary,
rather than after publication, will produce a disjoint daily holdout result that
beats the majority-class baseline with positive net edge under the unchanged
Stage 8 daily-resolution decision logic.

This is a pre-registered test, not Stage 9. No tuning is allowed after results.

## Holdout window

- Start: `2024-09-01T00:00:00Z`
- End: `2025-08-31T23:59:59Z`
- Archive query: `(G:5B) AND source:RTRS`
- Paging: `newToOld` with backward cursor. `oldToNew` is not used for this
  archive window.
- The window is disjoint from all three existing results:
  - `2026-12-01` to `2026-12-04` in `backtest_stage1.json`
  - `2026-09-01` to `2026-12-05` in `backtest_stage1_extension.json`
  - `2025-09-01` to `2026-09-01` in `backtest_stage1_earlier.json`

The holdout ends one second before the earlier earlier-archive window begins.

## Session boundary and metadata rule

For each signal day `D`, the session boundary is computed by
`app.clock.overnight_window(D, config.market)`: previous session close to 09:00
IST, derived from UTC and the configured market constants. No local time is read
and no zone is hand-converted.

For each verified constituent PermID, query LSEG over the 24-hour window ending
at that D boundary through the single session host. A story receives only a `P:`
code from a query whose window ended at or before the boundary that uses it.
`resolved_at` is the boundary time, and the recorded lag is computed from the
boundary, not from a later wall-clock resolution. No post-publication
`Definition` call is used as signal-time knowledge. `event_code` is `NONE` where
it is genuinely absent; no event code is invented.

## Source verification before scoring

Vendor work stops if either source fails.

1. LSEG must return real Reuters India headlines inside the exact UTC window.
   The export manifest must record the named source, query, bounds, counts,
   `canonical_csv_sha256`, `raw_file_sha256`, `coverage_complete` and `capped`.
2. NSE bhavcopy files for the window must be verified against the manifest using
   SHA256, byte size, CSV member, required columns, `TradDt` and row counts.
   Missing, mismatched or invented rows stop the run.

## Metrics

The unchanged Stage 8 code must produce:

- sample size
- hit rate
- Wilson 95 percent interval
- majority-class baseline
- gross edge percent
- modelled cost percent
- net edge percent
- cost share of gross edge
- look-ahead lag by index
- deterministic report id, with byte-identical repeated report and replay

## STOP and GO rule

**STOP** if any condition holds:

- the Wilson interval includes the majority-class baseline;
- net edge is negative or zero;
- either source gate fails;
- any used metadata has `resolved_at` after the D boundary;
- the report or replay is not byte-identical across repeats;
- the new report id equals any of the three existing ids.

**GO** only if all of the following hold:

- the Wilson interval lies wholly above the majority-class baseline;
- net edge is positive;
- every used metadata item is known at or before the D boundary;
- source gates pass and all rows are reproducible from stored inputs;
- report and replay are byte-identical across repeats;
- the new report id differs from all three existing ids.

A GO result does not authorise a forward test. User approval is still required.

## Code identity

The decision logic under test is fixed before the fetch:

- `src/app/backtest.py` SHA256:
  `c16891aa43374d2395c5a63222ab3729f1694c42682212b1e730ac86093b6c63`
- `scripts/backtest_runner.py` SHA256:
  `cec1e3e9dc4b42008f1353e43468578f52fc6a1ac19663cac9c728532e26d2ec`
- Both files are byte-identical to commit `20e603f`.
- Stage 7 decision logic remains unchanged.

## What this test does not do

It does not change Stage 7 or Stage 8 decision logic, overwrite any existing
report or report id, buy intraday data, call a broker, place a live order, call
an LLM provider, start Stage 9 or Stage 10, or activate trading.
