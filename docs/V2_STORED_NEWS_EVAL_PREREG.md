# V2 stored-news evaluation: pre-registration 1

preregistration_utc: 2026-12-06T11:05:17.993751Z
preregistration_ist: 2026-12-06T16:35:17.993751+05:30

Computed with one UTC instant from the clock module contract. The machine runs
UTC+8; the market runs IST. No local time was read and no zone was converted by
hand.

**No result has been seen.** No evaluation report, hit count, hit rate,
interval, edge or gate conclusion exists at the time of this pre-registration.
This document is committed before the first evaluation commit and before any
scoring. Scope inspection of stored row counts, bounds and file hashes was done
only to name the inputs. No rule was applied to those rows and no outcome was
computed.

This is a V2 research-branch test. It is not Stage 9, Stage 10 or Stage 11. It
is not a dashboard, a forward test, a broker call, a live order or a trading
discussion. Stage 8 remains STOP across four immutable reports.

## One question

Does the V2 sentiment score on day D predict the sign of the D+1 index close
move for NIFTY, BANKNIFTY and FINNIFTY? No other question is tested. There is no
inactive-index performance claim.

## Locked code

```text
src/app/v2/core.py       SHA256 4824d8de59eb6fbf04d0e40d270cfbb7605225286ff3929241e410ce83aa7612
scripts/v2_runner.py     SHA256 f44b736e97a2100c58e9cc3e2f219bd342a3944b2dbf210c997d12d97cbf8c85
config/v2.toml           SHA256 a664103a25b09be1199be48bd631678ff89710a70c040b1eb0b49b9664b9e059
```

The decision logic is unchanged. No fundamental, risk, provider, broker, RSI,
option-chain, event-code or central-collapse module is imported by the
evaluation path. The four-agent registry and Main verification are called as
they are, without modification. The fixed rule is not tuned after results.

## Data sources, bounds and hashes

Stored news and verified price files only. There is no new vendor call, no
LSEG session, no NSE download and no model provider.

```text
news   data/stage8_holdout/sentiment.db
       stored Reuters rows, 2024-09-01 to 2025-08-31
       metadata resolved at or before each D boundary

prices data/backtest/lseg_index_prices_holdout.csv
       SHA256 6427396b1da3a4455363bf0463b4e287fcefd8b2957e38e4cf68dfcc0ff69e68
       LSEG daily closes, .NSEI / .NSEBANK / .NIFTYFIN, 753 rows
```

The stored news file and the price file are gitignored vendor-derived data.
Only the report and the tests are committed. No V2 self-test fixture is used as
evidence. The self-test fixtures remain local harness inputs only.

## Exact rule

1. Candidate days D are calendar days from the first stored news date plus one
   day to the last stored price date minus one day, inclusive.
2. The D boundary is `market_instant(D, "report")` computed from
   `config/base.toml` with the Stage 3 clock. It is 09:00 IST, never read from
   local time.
3. The signal window is the 24 hours ending at the boundary:
   `[boundary - 24h, boundary)`. A stored story is eligible only when its
   published UTC instant is inside this window.
4. Eligible rows are those with stored boundary-resolved metadata. A story with
   no stored metadata cannot route by exact PermID and is counted as an
   excluded input, not scored.
5. Main verification is unchanged: Reuters source suffix, unique story id,
   published inside the UTC window, finite confidence metadata and no metadata
   resolved after the boundary. A story whose metadata resolved after the
   boundary is a verification rejection with code
   `METADATA_AFTER_BOUNDARY`. It is never used as signal-time knowledge.
6. Each index sentiment agent scores only stories routed by exact OA PermID to
   that index's `config/v2.toml` constituents. There is no alias, sector or
   keyword inference and no invented event code.
7. The index score is the mean of `direction * confidence` over distinct
   routed stories. Direction is its sign.
8. A proposal is allowed only when the distinct routed story count is at least
   `min_stories` (3) and the absolute score is at least `min_abs_score` (0.6),
   with a non-zero direction. At most one proposal per index per day. Main
   writes a dry-run execution record when the rule passes.
9. The D+1 move is `(close_D+1 / close_D - 1) * 100` from the verified LSEG
   daily closes for that index's RIC. A row exists only when both closes are
   present. Actual direction is the sign of that move.
10. A hit is `predicted_direction == actual_direction`. Exactly one question,
    one direction, one row per passing index per day.

## Metrics

- Sample size, hits, hit rate.
- Wilson 95 percent interval for the binomial hit rate, with
  `z = 1.959963984540054`, the same closed form used by the Stage 8 reports.
- Majority-class baseline: `max(up, down) / sample_size` over actual directions.
- Gross edge: mean of `predicted_direction * move_pct`.
- Cost: the documented daily proxy, not an intraday fill. Per index it is
  `2 * slippage_per_side_pct + other_round_trip_pct`, using NIFTY 0.3 and
  BANKNIFTY / FINNIFTY 0.6 slippage plus 0.8 round trip, in percent. Source:
  `docs/ARCHITECTURE.md` 6.6 and `docs/MARKET-DATA.md` 3.1.
- Net edge: gross edge minus modelled cost.
- Cost share of gross edge: cost divided by gross edge when gross edge is
  positive, otherwise `None`.
- Rejection counts by reason code, including late metadata and non-Reuters
  source.
- Latency p50 and p95 from the recorded receipt, scoring, verification and
  dry-run execution stages. These are one local run, not a speed target.

## GO and STOP

GO requires all of the following. STOP otherwise.

1. The Wilson 95 percent interval lies wholly above the majority-class
   baseline, meaning the lower bound is strictly greater than the baseline.
2. Net edge is positive.
3. All metadata used was known at or before the D boundary.
4. Source gates pass: stored news and verified prices are present and
   hash-identical to the values in this document.
5. The report is deterministic: replay is byte-identical.
6. No inactive index appears in any scored row.

The report states only the true gate reason. A GO still requires separate user
approval before any dashboard, forward test or trading discussion. Profit does
not prove news moves the market, and loss does not prove news cannot move the
market. No tuning follows this result.
