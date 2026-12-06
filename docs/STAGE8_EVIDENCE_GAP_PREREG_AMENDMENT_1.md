# Stage 8 evidence gap — pre-registration amendment 1

Amended at `2026-12-06T07:01:42.483993Z`, before any further vendor call.

The original pre-registration commit `7582574b6c2e1ab16242c4e15cba569aef040ff0`
and file hash `fac0cbaccf111c2767f3be3181c9e9517a697ca2459d3d76ade7b525f1fc2c7c`
are unchanged. The original window, session boundary, source gates, metrics,
GO/STOP rule and code identity stay in force.

## Reason

The first builder planned 247 session days times 67 PermIDs, or 16,549 boundary
queries. It silently waited for the next UTC day after the daily cap. Two user
cancellations killed the host and the builder, leaving no close event and no
result. The partial file has 2,229 query rows through `2024-10-31`. No result
has been seen and no report exists. This amendment bounds the fetch so the
pre-registered test can finish without changing what is being tested.

This is a fetch-bounding change, not a decision-logic change. Stage 7 routing,
clustering and Stage 8 scoring remain byte-identical to commit `20e603f`.

## Candidate rule

For each session day `D`:

1. Compute the D boundary with `overnight_window(D, config.market)` and the
   24-hour window ending at that boundary.
2. Select headlines from the already fetched
   `data/news/lseg_reuters_holdout.csv` whose `published_at_utc` is inside that
   window.
3. Normalise each headline and each constituent full name from
   `index_constituents` to uppercase, strip punctuation and collapse repeated
   spaces. Where one PermID has several recorded full names, use the most
   frequent exact name, with lexicographic ascending tie-break. This selects a
   recorded full name; it does not invent an alias.
4. A PermID is a candidate only if the normalised constituent full name is a
   substring of the normalised headline.
5. Query only candidate PermIDs for that boundary. Reuse all 2,229 existing
   evidence rows for matching `(session_date, permid)` keys; do not discard
   them.

For every day the builder records candidate PermIDs, matched story IDs, queried
PermIDs, skipped PermIDs and evidence reuse count. Alias misses are a known
limitation: a company may be discussed under a short name or abbreviation that
does not contain the full constituent name. No alias is inferred and no code is
invented.

## Bounded execution

The builder gains `--resume`, `--max-queries` and `--max-runtime-minutes`. It
stops cleanly and resumably at either bound. It never sleeps until the next UTC
day. If the daily cap is near, it stops with a clear resume instruction. If the
session host is absent, it stops immediately with one error and no retry loop.
Health is checked once before work starts. The builder never restarts the host.

## Code identity

- `src/app/backtest.py` SHA256:
  `c16891aa43374d2395c5a63222ab3729f1694c42682212b1e730ac86093b6c63`
- `scripts/backtest_runner.py` SHA256:
  `cec1e3e9dc4b42008f1353e43468578f52fc6a1ac19663cac9c728532e26d2ec`
- Both files are byte-identical to commit `20e603f`.

## What this amendment does not do

It does not change the hypothesis, window, source gates, metrics or GO/STOP
rule. It does not tune after results, use post-publication metadata, invent
event codes, open a second host, buy intraday data, start Stage 9 or activate
trading. A GO still requires user approval before any forward test.
