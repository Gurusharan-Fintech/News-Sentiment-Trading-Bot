# PROJECT_STATE.md

Read `rules.md` before this file. Read both before any work.

Last updated: 2026-12-06T17:38:29.356521+05:30 (2026-12-06T12:08:29.356521Z).
Computed, not converted by hand. The machine runs UTC+8; the market runs IST.

Updated by: V2 stored-news evaluation CI fix. The first CI run failed on a test
that assumed full git history. A shallow clone reproduced the failure. The test
now skips the history-order check in shallow clones and ignores a shared commit.
Stage 8 remains STOP and the four STOP reports remain unchanged.

---

## V2 pivot digest, 2026-12-06

Recorded at `2026-12-06T07:29:31.050779Z`
(`2026-12-06T12:59:31.050779+05:30`, computed). No build has started. This is a
context digest only: no source code, test, config, report or commit was changed
by this entry.

**Old active architecture:**
- 22 agents.
- Sentiment, fundamental, index-specific, risk, central collapse, portfolio
  clearance and execution layers.
- NIFTY, BANKNIFTY and FINNIFTY active.
- SENSEX shadow-only.

**New V2 active architecture:**
- NIFTY sentiment agent.
- BANKNIFTY sentiment agent.
- FINNIFTY sentiment agent.
- Main verification and execution agent.
- Four active agents total.

**SENSEX removal:** SENSEX is removed completely from the active project. There
is no SENSEX sentiment agent, shadow agent, config, route, runtime path, test
target, report target, prompt target or future work. Historical reports,
commits and evidence stay immutable for audit. SENSEX is historical evidence
only, never part of the V2 active path.

**Trading logic:** News sentiment alone. No fundamental analysis, risk analysis
agent, RSI, option-chain enrichment, event-code inference, central collapse
agent or portfolio clearance agent. Each index sentiment agent scores routed
Reuters news with a local deterministic analyzer and reports to Main. Main
verifies schema, source, exact PermID routing, UTC bounds, dedupe and confidence,
then writes the dry-run execution record if the rule passes. Mechanical capital
and stop-loss limits remain hard constants in the executor; they are not a
risk-analysis agent. No LLM provider, broker API, live trading, intraday data
purchase or Stage 9/10 work is authorised.

**Immutable evidence:** All four STOP reports and ids are unchanged:
`57388a269cae9ded16be51564b823685b0f2167e946a6cab03d1b84884562bfc`,
`78989b3aa5ea179a08280d40090cf53df1d28cbe2ae250eb173f88008f864bc3`,
`7ff6ccf73e19d9198a0adbcc08872b95600184d4c39d3a59b138a779567c99cf` and
`88c0b112527605d8872141ba2cc77a0b32b62944b9fb5bdcd15a97d7494ca92a`.

All four are STOP. Do not soften them, tune anything after seeing them, claim
that profit proves news moves the market, or claim that loss proves news cannot
move the market. Any future report must compare against a pre-registered
baseline. Stage 8 remains STOP. Stage 9 dashboard and Stage 10 Dhan sandbox
forward test remain blocked. This pivot is not Stage 9, Stage 10 or Stage 11.
It is a separate V2 research branch. The next prompt must not be described as a
roadmap stage.

Digest correction: the stale README active-index line and Stage 2 status line
were corrected at this digest update.

## V2 build, 2026-12-06

**Status: built and verified locally.** This is the V2 research branch, not
Stage 9, Stage 10 or Stage 11. Stage 8 remains STOP across all four immutable
reports. No dashboard, forward test, broker call, live order or provider call
was started.

### Active contract

```text
active_agents 4
nifty.sentiment
banknifty.sentiment
finnifty.sentiment
main.verification_execution
config_sha256 a664103a25b09be1199be48bd631678ff89710a70c040b1eb0b49b9664b9e059
```

`src/app/v2/` holds the registry, local deterministic analyzer, three index
sentiment agents, Main verification and dry-run execution, contracts and UTC
latency records. `config/v2.toml` contains only NIFTY, BANKNIFTY and FINNIFTY.
SENSEX was removed from `config/indices.toml`, active runtime paths, the Stage 7
CLI and active tests. Historical reports, commits and evidence were not changed.

### Verification

```text
pytest 277 passed, 6 warnings in 52.91s
ruff check . All checks passed!

v2_runner --self-test
agents 4
session 390174b9e934afde5a53
boundary_utc 2026-12-03T03:30:00+00:00
input_stories 4
accepted 3
rejected 1
dry_run_executions 3
latency_p50_ms 0.261
latency_p95_ms 1.222

replay sha256 789ed96520075bb5b1705881a22783350e93826f5a6a0845ee97d2cbce4626d9
replay_cmp_exit 0
static_scan_forbidden_matches []
protected_report_diff_exit 0
```

CI is green on commit `ea133340c977fc0639fdda67c110d7332c31abf1`, run
https://github.com/Gurusharan-Fintech/News-Sentiment-Trading-Bot/actions/runs/47625432626
The V2 session files are gitignored. Historical reports and ids were not
committed again.

The self-test uses four fixed local fixtures. Three accepted Reuters stories
route to the active indexes and clear the three-story threshold. One rejected
input has a non-Reuters source. Main records reason codes for the rejection.
Latency p50 and p95 are measured from this local self-test only. They are not
an operational speed target.

### Deviations and limitations

1. V2 is separate from the historical Stage 5 to Stage 8 architecture. The
   legacy registry was reduced from 22 to 17 agents by removing the SENSEX
   shadow group. V2 itself has exactly four agents.
2. Sentiment is a local deterministic lexicon. It is crude and does not claim
   that profit proves news moves the market or loss proves news cannot move it.
3. Capital and stop limits are hard constants in the executor. They are not an
   analytical agent.
4. No fundamental analysis, risk analysis agent, RSI, option-chain component,
   event-code inference, central collapse, portfolio clearance, provider,
   broker path or live order exists in the V2 active path.
5. `--news-smoke` exists but was not run. No LSEG, NSE, broker or provider call
   was made during this build.

### Exact next step

Keep all four STOP reports immutable. Do not tune after results, buy intraday
data, start Stage 9, activate trading or claim a forward test. Review the V2
self-test evidence first. Any later forward test requires explicit user
approval and a separate pre-registration against a baseline.

## V2 stored-news evaluation, 2026-12-06

**Status: complete locally with STOP.** This is a V2 research-branch test. It is
not Stage 9, Stage 10 or Stage 11. It is not a dashboard, a forward test, a
broker call, a live order or a trading discussion. All four Stage 8 STOP reports
and their ids are unchanged. No tuning followed the result.

### Pre-registration and locked code

```text
preregistration_utc 2026-12-06T11:05:17.993751Z
prereg_commit a405febdda0ac40bfba5a7eb5c1c17605b9c4e6a
prereg_sha256 7297781f3c5dd8a481bcf6587e7bb0c480d6b701b271a73b5607cc651d0efa32
core.py SHA256 4824d8de59eb6fbf04d0e40d270cfbb7605225286ff3929241e410ce83aa7612
runner.py SHA256 f44b736e97a2100c58e9cc3e2f219bd342a3944b2dbf210c997d12d97cbf8c85
config/v2.toml SHA256 a664103a25b09be1199be48bd631678ff89710a70c040b1eb0b49b9664b9e059
evaluation.py SHA256 4aba1c9a48a9a93c06fd7d9c2145f4177afa7e0e431eb9bc668f1cb5a39ff995
```

The pre-registration commit precedes the evaluation commit. `core.py` is byte
identical to the pre-registration hash, so the decision logic and the four-agent
registry are unchanged. `scripts/v2_runner.py` gained only the `--evaluate`
dispatch before the pre-registration hash was taken. No fundamental, risk,
provider, broker, RSI, option-chain or inactive-index path exists in
`src/app/v2/evaluation.py`, `scripts/v2_runner.py` or `config/v2.toml`.

### Sources and bounds

```text
stored news data/stage8_holdout/sentiment.db
            134002 total rows, 79 boundary-resolved rows
            published 2024-09-03T03:10:03.597Z to 2025-08-11T15:29:10.715Z
verified prices data/backtest/lseg_index_prices_holdout.csv
            SHA256 6427396b1da3a4455363bf0463b4e287fcefd8b2957e38e4cf68dfcc0ff69e68
            753 rows, .NSEI / .NSEBANK / .NIFTYFIN, 2024-09-02 to 2025-09-03
```

No vendor, NSE, broker or provider call was made. No V2 self-test fixture was
used as evidence. The stored news and price files are gitignored and unchanged.

### Rule applied

Candidate days ran from the first stored news date plus one day to the last
price date minus one day. The D boundary was `market_instant(D, "report")`,
09:00 IST, computed by the Stage 3 clock. The signal window was the 24 hours
ending at that boundary. Only boundary-resolved metadata was eligible. Main
verification was unchanged and rejected anything with late metadata. Each index
agent scored only exact-OA-PermID routed stories from `config/v2.toml`. A
proposal required at least three distinct routed stories and absolute score at
least 0.6. Direction was the sign of the mean signed confidence.

### Result

```text
report_id 7ea0fe8a6b780b063677b36158ad7db1d5e9bd1ead00ebe79808be47538b66ae
session_id 8d936c9e8cf48203a3a0
sample_size 1
hits 0
hit_rate 0.000000
wilson_95_interval 0.000000 to 0.793451
majority_class_baseline 1.000000
baseline_counts up 0, down 1
gross_edge_pct -1.165038
cost_pct 1.400000
net_edge_pct -2.565038
cost_share_of_gross_edge None
rejections_by_reason NO_ROUTED_STORIES 146, RULE_NOT_PASSED 146
excluded_without_metadata 133923
days_without_input 315
proposals_without_d1_price 0
latency_p50_ms 0.011
latency_p95_ms 0.042
```

The one scored row is NIFTY with signal date 2024-09-05, D+1 2024-09-06,
predicted direction +1, actual direction -1, close 25145.1 to 24852.15, move
-1.165038 percent, miss. Gross edge was negative, so cost share is `None`.

**Gate conclusion: STOP.** The Wilson interval does not lie wholly above the
majority-class baseline, and net edge is negative. This is the true reason.
Profit would not prove news moves the market, and loss does not prove news
cannot move the market. No dashboard, forward test or trading discussion
follows without separate approval.

### Verification

```text
"C:/Users/gurus/.venvs/lseg-trader/Scripts/python.exe" -m ruff check .
All checks passed!

"C:/Users/gurus/.venvs/lseg-trader/Scripts/python.exe" -m pytest -q --basetemp=.pytest-tmp-v2-eval-final2-20261206T1125 .
286 passed, 6 warnings in 41.77s

v2_runner --replay 8d936c9e8cf48203a3a0 twice
replay sha256 826b1eb55c1aee85216bda3c25f8744ea768d0cc3ae0d05b7c73ce1a85aeac6a
replay_cmp_exit 0

git diff --exit-code HEAD -- reports/backtest_stage1.json reports/backtest_stage1_extension.json reports/backtest_stage1_earlier.json reports/backtest_stage1_holdout.json
protected_report_diff_exit 0

static scan forbidden_matches []
```

### Exact deviations and known limitations

1. Only one row passed the fixed rule, so the Wilson interval is wide. This is
   a STOP result, not proof that the hypothesis is false in every window.
2. The stored news file has 134,002 rows but only 79 with boundary-resolved
   metadata. Rows without metadata cannot route by exact PermID and were
   excluded, not scored.
3. Many days had no boundary-resolved input. `days_without_input 315` counts
   calendar candidate days with no eligible stored story, not vendor failures.
4. The stored news file is from the bounded Stage 8 holdout candidate rule.
   Alias misses remain a known limitation. No alias was inferred here.
5. Latency p50 and p95 are measured from one local run. They are not an
   operational speed target. The report id changes across reruns because
   measured latency enters the hash; replay of the stored session is
   byte-identical.
6. No result was seen before the pre-registration commit. No rule, threshold,
   source or cost value was changed after the result.
7. No Stage 9, Stage 10, dashboard, forward test, broker call, live order,
   provider call or intraday purchase was started.

### CI failure and fix

The first CI run on evaluation commit `83040e2` failed at
https://github.com/Gurusharan-Fintech/News-Sentiment-Trading-Bot/actions/runs/47642493577
The failure was in `test_preregistration_is_bound_before_report`. That test
compared git positions of the pre-registration and report commits. GitHub
Actions uses a shallow clone, where both paths report the same single commit, so
the comparison asserted `0 > 0`. A depth-one local clone reproduced the exact
failure. No rule, source, result or report changed. The test now asks git
whether the repository is shallow and returns before the history check. It also
returns if both paths resolve to the same commit. A fresh shallow clone then
passed with `286 passed, 6 warnings in 24.64s`, and Ruff reported all checks
passed. The evaluation report id is unchanged. CI is green on fix commit
`8039e1efe69fc5e616e35343203552e5be078a2c`:
https://github.com/Gurusharan-Fintech/News-Sentiment-Trading-Bot/actions/runs/47647605662

### Exact next step

Keep all five reports immutable. Apply STOP. Do not tune, buy intraday data,
start Stage 9, activate trading or claim a forward test. Any later test needs a
new pre-registration against a pre-registered baseline and explicit user
approval.

---

## Current stage

**Stage 3 — CLOSED.** All eight connectivity items demonstrated on 2026-12-03.
The "run twice on different days" gate item was withdrawn on 2026-12-03 as
over-strict: Stage 4 exercises the same code path on every trading day.

Stage 4 — pre-market news agent — **CLOSED 2026-12-03 after the close-out
below.** The earlier closure was premature: routing was proven, but the 09:00
timer had never been exercised and the health probe was crying wolf. Both gates
are now proven. The 09:00 report routes real stories to three indices.

Stage 5 — intraday agent architecture — **COMPLETE on 2026-12-03.** The dry-run
skeleton has one process, `asyncio`, one in-process event bus, SQLite as the
durable boundary, 22 addressable agents, latency at every hop and cache-only
replay. NIFTY, BANKNIFTY and FINNIFTY are active on the decision path. SENSEX is
shadow. No broker call, live order or LLM provider exists. CI is recorded in
the Stage 5 section.

Stage 6 — central monitoring, collapse and portfolio risk — **complete locally
on 2026-12-03.** Central now collapses same-sign proposals by `driver_key`,
rejects opposite-sign conflicts, applies an independent portfolio veto and
records intercepted orders before Place Trade. Health, recovery and the
per-agent ledger are in place. The process still has exactly 22 agents.

Stage 7A — NIFTY index group only — **complete locally on 2026-12-03.**
Correction closed on 2026-12-04: every NIFTY `TradeProposal`, including zero-lot
no-trade proposals, now has a stored explanation. The live LSEG boundary reuses
Stage 4 metadata, dedupe, routing and constituent weights. RSI is a labelled
fixture and remains veto-only. BANKNIFTY, FINNIFTY and SENSEX are unchanged.

Stage 7B — BANKNIFTY index group only — **complete locally on 2026-12-04.** The
NIFTY enrichment path is index-aware with a compatibility wrapper. BANKNIFTY
uses its own config, monthly expiry, stored constituents, context tables and
explanations. FINNIFTY and SENSEX were not implemented at that point.

Stage 7C — FINNIFTY index group only — **complete locally on 2026-12-04.** The
FINNIFTY boundary, monthly adapter, added SQLite tables, runner and explanations
are in place. SENSEX was unsupported at that point.

Stage 7D — SENSEX index group, shadow only — **complete locally on
2026-12-04.** The static BSE constituent list is verified, LSEG identifiers are
resolved, and the group records shadow decisions only. No TradeProposal,
execution or broker path exists for SENSEX.

Stage 8 — daily-resolution backtest, stage one — **COMPLETE locally on
2026-12-04 with a STOP conclusion.** The data gate passed after LSEG Desktop was
restored and 311 verified NSE bhavcopy files were supplied. The result is a hit
rate of 0.5 with a Wilson 95 percent interval that includes the 0.5 baseline,
and net edge is negative. Stage 9 and intraday data purchase are stopped.

Stage 8 extension — **COMPLETE locally with a second STOP result.** The archive
fetch produced 38,092 Reuters stories. The corrected metadata build completed
with 67 PermID queries at 250 headlines each. The labelled extension report id
is `78989b3aa5ea179a08280d40090cf53df1d28cbe2ae250eb173f88008f864bc3`, with a
hit rate of 0.285714 and net edge of -1.527676 percent. The original two-pair
STOP report `57388a269cae9ded16be51564b823685b0f2167e946a6cab03d1b84884562bfc`
remains the headline result and is unchanged. Stage 8 code is byte-identical to
commit `8492351`.

---

## Correction: the `count` finding was wrong

Recorded because the difference matters to anyone who reads the old claim.

**What was believed.** That the vendor's `count` argument was unreliable, on the
evidence of a single burst of calls: count=800 returned 100 rows, count=900
returned 700, count=2500 returned 200, all on the same dated window.

**What is true.** Re-measured on 2026-12-03 against `(G:5B) AND source:RTRS` with
no date range, `count` is honoured exactly:

```
count=100 -> 100    count=200 -> 200    count=700 -> 700
count=800 -> 800    count=900 -> 900    count=2500 -> 2500
```

A dated window returns what it contains. For 2026-12-01..02 that is 702 stories,
so count=800, 900 and 2500 all return about 702. Fewer results than requested is
not the count being ignored.

**What caused the wrong reading.** Not established. The earlier burst was
measured on the unfiltered `(G:5B)` query during a period when the vendor was
returning inconsistent page sizes. The lesson is about method: one burst of calls
against one query shape is not a measurement.

**What does not change.** Cursor-based paging stays. It terminates on an empty
page, detects an uncovered window, and never depends on the response matching the
requested count. That is a reason to page by cursor, not a reason to distrust
`count`.

---

## Decisions recorded

| Date | Decision |
|---|---|
| 3 Dec 2026 | Forward-test venue: Dhan sandbox. MegaBull parked as fallback. |
| 3 Dec 2026 | Central Main Agent collapses correlated proposals, does not only veto. |
| 3 Dec 2026 | Exits bypass the approval chain and execute directly. |
| 3 Dec 2026 | One model call per story, deterministic everywhere else. |
| 3 Dec 2026 | Build order: NIFTY, BANK NIFTY, FIN NIFTY, **SENSEX fourth**. |
| 3 Dec 2026 | Sizing basis 15,00,000, representing intended live capital, not sandbox balance. |
| 3 Dec 2026 | Forward-test status: NIFTY, BANKNIFTY, FINNIFTY active. SENSEX shadow until its static constituent list is verified. |
| 3 Dec 2026 | All internal time is UTC. Market times are IST constants converted at load. Local time is never read. |
| 3 Dec 2026 | Stage 5 sentiment uses the deterministic cached lexicon. No LLM provider is built in this stage. |
| 3 Dec 2026 | Stage 5 Central is a clearance gate only. Collapse and the performance ledger remain Stage 6. |
| 3 Dec 2026 | Stage 5 replay reads stored outputs by content key. It never calls a classifier, model or broker. |
| 3 Dec 2026 | Stage 6 collapse groups by `driver_key`. Same sign becomes one bet at single-trade size; opposite sign rejects all. |
| 3 Dec 2026 | A portfolio veto before Place Trade writes an intercepted order row and no ExecutionReport. |
| 3 Dec 2026 | The health monitor alerts and halts, never rewrites logic or risk limits. SLOW never reconnects; CLOSED enters recovery. |
| 3 Dec 2026 | Ledger outcomes are labelled `fixture` or `dry_run` only. No live P and L is claimed. |
| 3 Dec 2026 | Stage 7A `driver_key` is exact PermID plus an exact event code, never a name or keyword. |
| 3 Dec 2026 | A thin NIFTY cluster is recorded as `NiftyThinEvidence` and never reaches proposal calculation. |
| 3 Dec 2026 | NIFTY option chain and RSI are labelled fixtures until a market-data adapter exists. |
| 4 Dec 2026 | BANKNIFTY monthly expiry is the last Tuesday, from `docs/ARCHITECTURE.md` 6.1 and the 1 Dec 2026 NSE bhavcopy. No weekly expiry rule is applied. |
| 4 Dec 2026 | FINNIFTY uses the recorded last-Tuesday rule only where it agrees with the recorded exchange dates. The 25 Jan 2027 holiday-shifted date raises instead of guessing a general holiday rule. |
| 4 Dec 2026 | SENSEX stays `tradable=false` and `shadow=true`. Its 30 constituents are verified from the official BSE scrip-wise weightage page with LSEG-resolved RIC and OA PermID. It records shadow decisions and no proposals. |

---

## Stage 2 — closed

| # | Gate item | Result |
|---|---|---|
| 1 | Tree matches the specification | Yes |
| 2 | `--check` correct | Yes |
| 3 | Tests pass locally | Yes |
| 4 | Tests pass in CI | Yes, run 47006606240 |
| 5 | CI URL provided | Yes |
| 6 | `.env` never committed | Yes, `git log --all --full-history -- .env` empty |
| 7 | Clean clone works | Yes |
| 8 | Heartbeat fires, no window, delay measured | Yes — three runs: 08:53:02 (2 s), 09:03:01 (1 s), 09:10:01 (1 s), all `pythonw.exe`, result 0 |
| 9 | OneDrive risk recorded | Yes |

The 09:10 run was the lid-closed one. The lid-close action is **Do nothing** on
both power sources (`ACSettingIndex = 0`, `DCSettingIndex = 0`), so a closed lid
cannot suspend this machine. Lid state itself is not observable from software;
the run is recorded as fired, not as witnessed.

---

## Stage 3 — Part A, timezone remediation

**The defect.** `PROJECT_STATE.md` previously read "09:05 HKT (03:35 IST)". The
correct value is 06:35 IST. The error was a hand conversion that treated local
time as UTC. The code logged `06:40:01+05:30` for a 09:10 local run, which was
right: the prose was wrong, which is exactly why hand conversion is now banned.

| Item | What was built | Evidence |
|---|---|---|
| A1 clock | `src/app/clock.py`: `now_utc`, `to_ist`, `market_instant`, `session_window`, all rejecting naive input | 56 tests pass |
| A2 config | `[market]` stays IST strings, combined with the trade date in IST, converted to UTC | `09:15 -> 03:45Z`, `15:30 -> 10:00Z` |
| A3 tests | `tests/test_clock.py`, five zones, naive guard, source scan | see below |
| A4 scheduler | `LSEGNewsTrader-Supervisor`, logon + every 5 min, no fixed time | task XML |
| A5 clock trust | `scripts/check_clock.py`, HTTP Date, 2 s threshold | drift −108 ms |
| A6 logging | `src/app/logging_setup.py`, one processor, `ts_utc` + `ts_ist` | heartbeat log |
| A7 record | `rules.md` 6.1, this header | this file |

### Five-zone invariance

Full suite, run once per process timezone. The process offset genuinely changed
each time; the market instants did not.

```
Asia/Hong_Kong       process offset +0800  ->  56 passed
America/New_York     process offset -0500  ->  56 passed
UTC                  process offset +0000  ->  56 passed
Asia/Kolkata         process offset +0530  ->  56 passed
Pacific/Kiritimati   process offset +1400  ->  56 passed
```

Expected UTC instants for trade date 2026-12-04, asserted in every zone:

```
open        2026-12-04T03:45:00+00:00
last_entry  2026-12-04T08:45:00+00:00
square_off  2026-12-04T09:42:00+00:00
close       2026-12-04T10:00:00+00:00
```

### The guard

`test_no_module_reads_local_time` parses every `.py` under `src/` and `scripts/`
and fails on `datetime.now()` without a timezone, `datetime.today()`,
`datetime.utcnow()` or `localtime`. Demonstrated by appending `datetime.now()` to
`src/app/main.py`: the test failed with
`src\app\main.py:100: datetime.now() without tz`, and passed again once the line
was removed. The file was restored byte-identical.

### Scheduler

```
Trigger 1 : LogonTrigger, UserId GURUSHARAN-BOOK\gurus, no repetition
Trigger 2 : TimeTrigger StartBoundary 2026-12-03T00:00:00+08:00
            <Repetition><Interval>PT5M</Interval></Repetition>   no Duration
Settings  : StartWhenAvailable true, MultipleInstances IgnoreNew, limit PT4M
Principal : InteractiveToken
```

Two triggers, because one does not work. The first version attached the
repetition to the logon trigger; measured, it fired once at registration and
never again (`LastRunTime 09:35:44`, `NextRunTime` empty, no further heartbeat
lines for forty minutes). A logon trigger fires once, at logon, and its
repetition starts from that firing; registering after logon means waiting for
the next logon. With the separate time trigger, `LastRunTime 10:15:01` and
`NextRunTime 10:20:00` — the five-minute cadence is real.

Neither trigger carries a decision time. The supervisor decides from UTC and IST
on every tick, so a timezone change can shift the phase by at most one interval.

One tick, run through the task itself:

```
ts_utc=2026-12-03T02:15:02Z ts_ist=2026-12-03T07:45:02+05:30 event=supervisor
state=outside_window pid=52396 session_pid=- trade_date=2026-12-03
window_ist=09:15-15:30 window_utc=03:45-10:00
```

### Clock drift

`scripts/check_clock.py`, five samples from each of three hosts, minimum taken:

```
drift       -108 ms   best of 3 hosts x 5 samples
threshold   +/-2000 ms
per host    www.cloudflare.com -108   www.google.com +1   api.github.com +729
verdict     ok
```

Two earlier designs were wrong and were replaced. A single sample is biased by
0–1000 ms because the Date header is truncated to the second, which produced a
false `abort` at +2077 ms. Sampling one host is not enough either: `api.github.com`
served a cached header 9–13 s stale across a whole burst. The minimum across
hosts is the estimate that survived both.

### Operational requirement

**The laptop must be on AC between 09:00 and 15:30 IST.** Wake timers are enabled
on AC and disabled on battery (`RTCWAKE`, AC=1, DC=0). An unplugged sleeping
laptop will not wake for any timer and will run on the next wake instead.

---

## Stage 3 — Part B, connectivity

Eight items, live, `scripts/connectivity_report.py`, run 2026-12-03 07:12 IST:

| # | Item | Value |
|---|---|---|
| 1 | Session opens | `state = OpenState.Opened` |
| 2 | Headlines for the base query | `(G:5B) AND source:RTRS`, 100 rows, latest 2026-12-03 00:42:14Z |
| 3 | Story metadata | `urn:newsml:reuters.com:20261203:nL6N47E01X:3`, 56 subject codes, sample `M:3DC, M:4C, M:NP, M:NT` |
| 4 | Historical paging | 2026-12-01 00:00–03:00Z, 22 rows, first 00:13:51, last 02:48:29, cursor advanced |
| 5 | Constituents | `0#.NSEI` 50, `0#.NSEBANK` 14, `0#.NIFTYFIN` 20 |
| 6 | Fundamentals | HDFC Bank Limited, P/E 16.53, net income 760,259,700,000 |
| 7 | Weights | sum 100.0000; HDFC 11.39, ICICI 9.85, Reliance 7.58, Airtel 5.17, L&T 3.98 |
| 8 | Truncation detected | asked 2026-11-30 00:00Z–2026-12-01 00:00Z with count=10, got 10 rows, last 02:18:00Z, window not covered |

### Feed report, 2026-12-01

```
REUTERS FEED   (G:5B) AND source:RTRS
  pages 2   rows 702   covered True
  last story 2026-12-01 23:42:42+00:00
  peak hour 09:00Z with 78 stories, trough 21:00Z with 1
  BRIEF- share 14.7%  (103/702)
  CJK share    10.1%  (71/702)
  truncation   complete

ALL SOURCES    (G:5B)
  pages 40  rows 19700  SAMPLE, NOT COMPLETE
  NS:BSE 21.8%  NS:STOCKP 9.7%  NS:MENCOM 4.9%  NS:GLORDP 3.7%
  NS:RTRS 3.1%  (616/19700)
```

The unfiltered feed is 21.8% BSE filings and 9.7% auto-generated peer
comparisons, which is the noise `rules.md` 3.4 warns about. Reuters is 3.1% of
it. This is why the pipeline queries with `source:RTRS`.

### Failure and recovery

Workspace was killed deliberately, then the session was exercised:

```
1. opened            True
2. health before     healthy=False latency=5.01s     <- the check, not the session
3. workspace killed
4. health after kill healthy=False returned_in=4.08s  call_timeout=5.0s
5. workspace restart required a manual sign-in
6. reconnect         True in 4.8s
7. health after      healthy=True latency=0.72s
```

Item 4 is the one that matters: with the vendor gone, `health_check` returns
False in 4.08 s and does not hang. `open()` with Workspace down raises
`SessionTimeout` after 5 s.

Items 6 and 7 took three attempts to reach, and two things came out of it.

**Workspace would not restart from a script.** `Start-Process` returned a pid
that exited with code 0, both inside and outside the sandbox, and no process or
port 9000 appeared. Launching through `explorer.exe` started eight processes, but
the handshake port stayed closed until the client was signed in by hand. So a
forced kill costs a manual sign-in, which is worth knowing before anyone kills
Workspace again.

**The health probe was measuring the wrong thing.** The first `get_data` after
opening takes about six seconds while the library pulls field metadata, and later
calls settle at 0.7-2.7 s. Against a five second timeout, the first probe
reported a healthy session as dead, which is what items 2 and 7 showed at first.
`open()` now warms the connection, and the probe costs 0.71 s. A probe that
cries wolf is worse than no probe.

**`open_session()` succeeding is not evidence of a live link.** During the
restart window, `reconnect()` returned True while the vendor was down and the
next data call failed. Only a data call proves a session.

---

## Files added or changed in Stage 3

```
src/app/clock.py              new   time, the only place a zone is converted
src/app/logging_setup.py      new   one structlog processor, ts_utc + ts_ist
src/app/ratelimit.py          new   rolling minute and daily call accounting
src/app/session.py            rewrite  open/health_check/reconnect/close, timeouts
scripts/supervisor.py         new   logon + 5 min entry point, decides from UTC
scripts/session_runner.py     new   holds the session for the day
scripts/check_clock.py        new   HTTP Date drift, pooled minimum
scripts/check_feed.py         new   density, source mix, coverage verdict
scripts/connectivity_report.py new  the eight items
scripts/heartbeat.py          rewrite  both zone stamps via the shared processor
scripts/register_task.ps1     rewrite  logon + repetition, no fixed time
tests/test_clock.py           new   five zones, naive guard, source scan
tests/test_ratelimit.py       new
tests/test_supervisor.py      new
tests/test_session.py         rewrite
tests/test_heartbeat.py       rewrite
rules.md                      6.1 added
config/base.toml              [market] documented as IST
```

---

## Stage 4 — pre-market news agent

**Status: complete on 2026-12-03, after the routing correction and the close-out
below.** The first live run produced 336 stories and zero routes on every index.
That is fixed: 2026-12-02 now yields 36 stories on NIFTY, 1 on BANKNIFTY and 2
on FINNIFTY.

**Correction to an earlier closure.** Stage 4 was marked closed at 12:00 IST on
the strength of routing and determinism. That was wrong. `session.log` had zero
`premarket.*` events and 42 `health_check_failed` events. The 09:00 timer had
never fired under test, and the probe treated a slow but healthy session as
dead. The closure was withdrawn until the close-out was proven.

### Correction: routing produced nothing

Recorded because the failure was invisible and the reason matters.

**What was believed.** That a story's `P:` code was a PermID returned by
`discovery.search`, and that a constituent's sector could be matched against a
news `B:` code.

**What was true.**

1. `TR.PermID` is not a data field. It raises "Unable to resolve all requested
   fields". `_try_field` caught that and returned `None`, so all 84 constituent
   rows cached a NULL PermID and every story silently failed to match. A lookup
   that cannot fail loudly fails invisibly.
2. `index_constituents.sector` held TRBC industry **names** ("Banking Services"),
   while news carries numeric **codes** (`B:219`). The comparison could never
   match, and no vendor field returns a news-style `B:` code.
3. The bridge does exist, just not where it was looked for. `discovery.search`
   returns 11-digit PermIDs which never match a news `P:` code. But
   `content.symbol_conversion` with `SymbolTypes.OA_PERM_ID` returns 10-digit
   IssuerOAPermIDs, and those do: **7 of 132** distinct news `P:` codes on
   2026-12-02 matched a NIFTY constituent exactly.

**What was done.** Entity routing now resolves PermIDs through
`symbol_conversion`. The silent `_try_field` is gone; every required column is
fetched by `required_column`, which raises naming the field. The unused
`trbc_industry` column was removed rather than left NULL, because an always-empty
column is how the original bug stayed hidden. Sector routing is off
(`routing.sector_enabled = false`) and setting it true raises rather than
quietly routing nothing.

**Why name matching was not built.** The prompt's F3 replaced PermID matching with
alias matching on the assumption that no bridge existed. The bridge exists, so
F3 was not needed and was not built. `HDFC Life` cannot collide with `HDFC Bank`
because the comparison is an exact identifier, not a word: 4295994245 and
4295873232 route to different indices.

### What it does

At 09:00 IST, describe the overnight news for the four indices. No trading, no
proposals, no thresholds.

```
08:45  supervisor starts the session runner at pre_open
09:00  the runner's internal timer fires and writes the report
09:15  the open, which nothing in this stage acts on
```

The report is an internal timer, not a supervisor tick: a five-minute tick
cannot produce a nine o'clock report.

### Pipeline

```
refresh constituents (once per trade date, three calls per index)
  -> fetch (G:5B) AND source:RTRS for 15:30 IST yesterday .. 09:00 IST today
  -> drop anything not ending :RTRS, before it can cost a metadata call
  -> resolve subject_codes, one story per call, rate limited
  -> suppress duplicates (brief twin, translation, near duplicate)
  -> score each survivor once, cached by content hash
  -> route to indices by PermID or by sector, recording why
  -> aggregate, write JSON and markdown
```

### Report schema

```json
{
  "trade_date": "2026-12-02",
  "generated_for_utc": "2026-12-02T03:30:00+00:00",
  "classifier": {"provider": "lexicon", "version": "lexicon-1"},
  "window": {"start_utc": "...", "end_utc": "...", "covered": true,
             "min_published_utc": "...", "max_published_utc": "...", "pages": 2},
  "counts": {"seen": 0, "suppressed": 0, "scored": 0, "unresolved": 0,
             "metadata_calls": 0},
  "indices": [{"name": "nifty", "stories": 0, "story_count": 0,
               "thin_evidence": true, "weighted_net_sentiment": 0.0,
               "routing": {"entity": 0, "sector": 0},
               "constituents_as_of": "...", "constituents_available": true,
               "top_drivers": [{"entity": "...", "reason": "entity",
                                "direction": 1, "weight": 11.39,
                                "headline": "...", "story_id": "..."}]}],
  "warnings": []
}
```

`generated_for_utc` is the scheduled report instant, not the wall clock. That is
what makes two runs of the same day byte-identical.

`weighted_net_sentiment` is `sum(direction x confidence x weight) / sum(weight) x
100`, so it reads as a signed percentage in [-100, 100].

### The classifier

`lexicon-1`. Deterministic word counting with a financial vocabulary, no network,
no key, no model. It cannot read negation or context and will be wrong often.
That is deliberate: the Stage 4 gate is reproducibility, not accuracy, and tuning
now would make the gate untestable.

The provider is a config hook, `sentiment.provider = "lexicon" | "llm"`.
`LlmClassifier` exists as a typed stub that raises, naming what it needs: a
provider, a key, a model, a prompt, a timeout and a daily call cap.

**Outstanding decision: whether to build the llm provider, and with which vendor.**
It is not needed for Stage 5's structure and it is needed before any claim about
sentiment quality.

### Deviations from the Stage 4 prompt

1. **Three tables and one column beyond the listed schema.**
   `index_constituents.permid` because routing needs it, `.source` because the
   prompt asks for the SENSEX marker, `story_dedupe` because a suppressed story
   needs somewhere to be recorded, and `sentiment_cache` because the cache is
   keyed by content hash, not story id. `index_routing.reason_detail` records
   which PermID matched.
2. **The translation rule is decided on code overlap, not headline similarity.**
   The prompt asks for a 0.85 headline ratio between a CJK headline and its
   English original. That ratio is near zero across scripts and could never fire.
   The rule now requires an identical code set of at least three codes within two
   hours, and records the Jaccard overlap of the code sets as `similarity`.
3. **No per-index unresolved count.** A story whose metadata failed has no codes,
   so it cannot be attributed to an index. The count is reported once, overall,
   and the markdown says why.
4. **No static SENSEX constituent list.** None is verified, so none was invented.
   SENSEX has no constituents, routes nothing, and every report says so in a
   warning.
5. **Sentiment runs on the headline only.** A body excerpt would be one more
   vendor call per story, which doubles the metadata budget. The classifier takes
   an excerpt and the pipeline passes an empty one.
6. **`--replay` was added.** Determinism cannot be shown against a live feed that
   changes between identical requests, so the CLI can rebuild from stored
   `news_items`. That is also the path a backtest will use.
7. **`metadata_calls` was added to `counts`.** It makes the page-overlap claim
   measurable instead of asserted: one call per unique Reuters story, zero per
   overlapping row.

### Verification, 2026-12-02

```
window   2026-12-01T10:00:00+00:00 .. 2026-12-02T03:30:00+00:00  covered=True
stories  seen 284  suppressed 17  scored 267  unresolved 0
nifty      stories 36   net  -8.34   entity 36 / sector 0
banknifty  stories 1    net -100.00  entity 1  / sector 0
finnifty   stories 2    net   +0.00  entity 2  / sector 0
sensex     no constituents, nothing routed
```

All 84 constituents now carry a PermID (50 / 14 / 20). Three named examples:

| headline | index | matched | weight |
|---|---|---|---|
| RELIANCE INDUSTRIES - GETS TAX PENALTY OF 14 MLN RUPEES | nifty | RELI.NS via `P:4295873232`-family id | 7.585 |
| CANARA BANK - UNIONS TO GO ON STRIKE ON DECEMBER 3, 2026 | banknifty | CNBK.NS | 1.018 |
| ADANI PORTS - HANDLES CARGO VOLUME OF 50 MMT IN NOV | nifty | APSE.NS | 1.285 |

Determinism: two `--replay` runs produced byte-identical JSON and markdown, same
MD5. Two live runs did **not**: 283, 284 and 283 unique stories from three
identical requests to the same closed window. The vendor's history is not fixed,
so determinism is a property of the pipeline given fixed input, and is proven
that way.

### Known limitation: PermID precision

A story carries every entity it mentions, not only its subject. "India Morning
Newsletter, December 2" carries two constituent PermIDs and therefore routed to
NIFTY and FINNIFTY. The route is explainable and the identifier is correct, but
a newsletter is not a driver. A precision filter, such as requiring the entity
name in the headline, is a Stage 5 decision to be made against measured data
rather than guessed now.

---

## Stage 4 close-out — timer, health, thin evidence, overlap

### Timer proof (`--report-at HH:MM`)

The override moves the report instant inside one session. The trade date is
fixed from the IST date at session start, so moving the clock does not move the
date. Four behaviours were proven from the runner's own log:

```
# a) report two minutes ahead, inside the window
event=premarket.armed trade_date=2026-12-04 report_at_utc=2026-12-04T03:30:00+00:00 report_at_ist="09:00 IST" override=true
event=premarket.due  trade_date=2026-12-04 at_utc=2026-12-04T03:30:00+00:00
event=premarket.written trade_date=2026-12-04 ok=True

# b) no second fire: across four ticks, due=1 and written=1

# c) session date, not wall-clock date: 22:40 IST on 3 Dec is 01:10 on 4 Dec in UTC+8
event=premarket.armed trade_date=2026-12-03 report_at_utc=2026-12-03T17:15:00+00:00 report_at_ist="22:45 IST" override=true
event=premarket.due  trade_date=2026-12-03 at_utc=2026-12-03T17:15:00+00:00

# d) late start at 09:10 IST
event=premarket.late trade_date=2026-12-04 late_s=600.0 level=warning
event=premarket.due  trade_date=2026-12-04 at_utc=2026-12-04T03:40:00+00:00
event=premarket.written trade_date=2026-12-04 ok=True
```

Case (d) is the production case that matters: a laptop that wakes at 09:10
still produces the 09:00 report once, and says how late it was. The real path
without an override was also exercised and logged `override=false` with
`report_at_utc=2026-12-04T03:30:00+00:00`. The live 09:00 firing for 2026-12-04
is the final confirmation, to be observed tomorrow. It is no longer a blocker:
the same code path, with the instant from config, has been proven here.

### Health check split

`health_check()` now returns `(HealthStatus, latency)` instead of a bool:

| Status | Meaning | Runner action |
|---|---|---|
| `OK` | the call returned data | continue |
| `SLOW` | the call exceeded 12 s but the vendor still reports `OpenState.Opened` | warn, re-probe once, continue; never reconnect |
| `CLOSED` | "Session is not opened", or the state is not Opened | error, reconnect once |

The health probe has its own 12 s budget. The data path keeps its 5 s budget.
One slow call is re-probed after 0.5 s before it is believed, because finding 7
already established that the first call after opening is the slow one.

One hour of the old log, 05:46:44Z to 06:46:44Z:

```
health_check_failed          28
runner.health healthy=False  28
session.reconnect attempts   54   (28 ok, 26 failed)
```

A one-hour simulated cadence of 90 probes at 40 s, with 30 slow probes:

```
health_check_failed           0
runner.health_slow           30
runner.health_closed          0
reconnect attempts            0
```

The second count is a simulation, not a live hour of vendor traffic. It proves
the routing rule at the same cadence; the live count will be available from the
next session's log. The distinction is recorded rather than blurred.

### Thin evidence

Each index now carries `story_count` and `thin_evidence = story_count < 5`.
`stories` is retained as the original field name. The formula is unchanged.
The markdown says, for a thin index, that the weighted net sentiment is not a
signal. On 2026-12-03:

```
nifty      story_count 24  thin_evidence false  net +12.986
banknifty  story_count  1  thin_evidence true   net  +0.00
finnifty   story_count  2  thin_evidence true   net  +0.00
sensex     story_count  0  thin_evidence true   (no constituents)
```

A single Reuters headline cannot support maximum conviction. Stage 5 must gate
on intensity and respect this flag; purity alone at low n is meaningless.

### Page overlap costs no vendor calls

`fetch_window()` collapses page-boundary duplicates by story id before
`run_premarket()` reaches the metadata loop. One integration run with a fake
vendor supplied four raw rows, one of them an overlap:

```
raw rows                  4
unique stories            3
metadata calls            3   (S1, S2, S3, once each)
calls if collapsed later  4
```

A replay of 2026-12-03 logged `calls=0 cache_hits=284`, because metadata was
already stored. Neither path issues a call for an overlapping row.

### Determinism after the changes

Two `--replay` runs of 2026-12-03 produced byte-identical JSON and markdown:

```
cmp json  -> identical
cmp md    -> identical
md5 json  a19d1f55d742b698f34339fd4e5d9e9b
md5 md    41e0ca41ba501310b32da9701b57f9ff
```

---

## Stage 5 — intraday agent architecture

**Status: complete on 2026-12-03.** At Stage 5 completion this was the structure
and authority skeleton only. It did not authorise a forward test, a live order,
an LLM provider or a broker call. At that point no Stage 6, 7, 8, 9 or 10 work
had been started. Stage 6 is recorded below.

### What was built

One Python process. `asyncio` owns the flow, `src/app/eventbus.py` carries
in-process events, and SQLite is the durable boundary for agent outputs,
latency, execution reports and recovery state. Every hop writes a UTC
`created_at`. No local clock read and no hand-converted timezone is present in
the Stage 5 modules.

`build_registry(config)` instantiates exactly 22 addressable agents. NIFTY,
BANKNIFTY and FINNIFTY are active on the dry-run decision path. SENSEX is
shadow and rejects with `SHADOW_INDEX`. The eight contracts from
`docs/AGENT-ARCHITECTURE.md` are implemented as typed dataclasses:
`StorySentiment`, `ClusterSignal`, `RiskAssessment`, `OpportunityDecision`,
`TradeProposal`, `IndexDecision`, `PortfolioClearance` and `ExecutionReport`.

Authority rules are enforced in code. Only `SentimentAgent` calls
`Classifier.classify`, through the existing deterministic `lexicon-1`.
Risk Analysis runs eight boolean checks, returns `pass|flag|block`, applies
reason codes and permits only a down-only size multiplier. Decision uses
thresholds plus the RSI veto only. VWAP and ATR are passed as context but are
not gates. Risk, Main Index and Central can reduce size, never increase it.
Central is the clearance gate only, with `collapse_with=()`. Place Trade is a
dry-run adapter that writes idempotent `client_order_id` values and
`ExecutionReport` rows with `broker_order_id=NONE`, `filled_qty=0` and
`state=dry_run`. Exits are recorded as `EXIT_BYPASS_APPROVAL`, with no order.

Each agent output is cached by
`sha256(prompt_version + model_id + canonical_json(inputs))`. `created_at`
is stripped from inputs before hashing, because it is evidence rather than
content. Replay reads stored outputs by key and raises `CacheMiss` or
`ReplayMismatch` instead of guessing.

### Verification, 2026-12-03 14:59 IST

`python -m pytest -q --basetemp=.pytest-tmp`:

```
........................................................................ [ 38%]
........................................................................ [ 77%]
.........................................                                [100%]
185 passed, 6 warnings in 13.93s
```

The six warnings are the pre-existing NumPy `Timedelta` deprecation in the
news ingest tests. No Stage 5 test failed.

`python -m ruff check .`:

```
All checks passed!
```

`python scripts/intraday_runner.py --self-test --index nifty`:

```
agents  22
  banknifty.decision
  banknifty.main_index
  banknifty.position_calculation
  banknifty.risk_analysis
  banknifty.sentiment
  central.central_main
  finnifty.decision
  finnifty.main_index
  finnifty.position_calculation
  finnifty.risk_analysis
  finnifty.sentiment
  nifty.decision
  nifty.main_index
  nifty.position_calculation
  nifty.risk_analysis
  nifty.sentiment
  place_trade.place_trade
  sensex.decision
  sensex.main_index
  sensex.position_calculation
  sensex.risk_analysis
  sensex.sentiment
session sess-4267f74a9c939285
index   nifty
stories 5
proposal NIFTY-CE-24000 CE strike=24000.0 lots=1 premium_outlay=7800.0
index_decision verdict=approve final_size=1 reasons=-
latency 24 records
```

`python scripts/intraday_runner.py --replay --session sess-4267f74a9c939285`,
run twice and compared:

```
cmp identical
session sess-4267f74a9c939285
rows    12
```

The 12 rows are `StorySentiment` x5, `ClusterSignal`, `RiskAssessment`,
`OpportunityDecision`, `TradeProposal`, `IndexDecision`, `PortfolioClearance`
and `ExecutionReport`. The second replay was run with classifier access
forbidden in the equivalent unit test, so the path is demonstrably cache-only.

The stale-signal test uses a frozen clock and a story 300 seconds old against
`max_signal_age_s=120`. It produces `STALE_SIGNAL` in both `RiskAssessment`
and the Decision `gates_failed`, zero lots and an `IndexDecision` reject. The
recovery test leaves an open session with one open execution report in SQLite,
starts a new session, enters `RECOVERY`, blocks `activate()`, then allows
entries only after `mark_flat()`. An unhandled exception test halts new
entries and still records an exit path. Latency records cover sentiment,
cluster, risk, decision, calculation, index, central, execution and every bus
hand-off, all with UTC timestamps.

CI: green on commit `56f7f36084a9a675f9cda2a016f13abad2195947`.
Run: https://github.com/Gurusharan-Fintech/News-Sentiment-Trading-Bot/actions/runs/47076834773
A documentation-only follow-up commit records this URL.

### Exact deviations from the Stage 5 prompt

1. **The live LSEG boundary is typed, not fully routed.** `LsegNewsPollSource`
   polls `(G:5B) AND source:RTRS` on the configured 20 second interval and
   reports uncovered windows, but it emits each story with empty metadata and
   an `index` of `nifty`. Enrichment and routing to the three active groups
   reuse Stage 4 data and are not wired into this boundary yet. The self-test
   injects synthetic stories with full metadata, codes and PermIDs.
2. **Replay validates and returns stored outputs, it does not recompute them.**
   Each stored `inputs_json` is rehashed and checked against its `cache_key`,
   then the stored `output_json` is returned byte for byte. This satisfies the
   cache-only rule. It does not prove that a different classifier version
   would produce the same values on a fresh run.
3. **Cached outputs keep their original `created_at`.** Replay is byte
   identical, so its timestamps are the first creation instants, not replay
   time. `created_at` is stripped only from the input hash.
4. **The kill and restart path is proven from SQLite state, not by killing a
   long-lived daemon.** Stage 5 has no long-running daemon loop. The test
   leaves an open session row and an open position in SQLite, then starts a
   replacement session and calls `recover()`. This proves reconciliation and
   the flat gate on the durable boundary. It does not exercise an OS process
   signal.
5. **No real chain or broker data is used.** `default_chain()` is a fixed
   fixture per index. This is required for this stage and means the proposal
   is not a tradeable quote.
6. **One pre-existing documentation note is included unchanged.** The LSEG
   expired-options article note in finding 15 and `docs/MARKET-DATA.md` 3.5 was
   already in the working tree when Stage 5 began. It records that the article
   covers US monthly OPRA reconstruction, not Indian index options. It changes
   no Stage 5 code or gate.

### Known limitations

1. `lexicon-1` cannot read negation or context. It is deterministic, not good.
2. The chain fixture has two strikes and one expiry. No smile, skew, greeks
   feed, lot-size rule or live premium is modelled.
3. `flat` is an explicit state. There is no position reconciliation API and
   no broker adapter to infer it from.
4. Central clearance does not collapse correlation and does not keep a
   performance ledger. Those are Stage 6.
5. Exit handling records a path. It places no exit order and updates no
   position.
6. Replay depends on stored agent outputs. It cannot reconstruct a decision
   if its cache row is missing or its cache key does not match the inputs.
7. No live LSEG call, Dhan call, MegaBull call, LLM call or network order was
   made in this stage's verification.

### Exact next step

Stage 6 begins only on a new instruction: collapse correlated proposals and
build the performance ledger. Nothing from Stage 6 has been started.

---

## Stage 6 — central monitoring, collapse and portfolio risk

**Status: complete locally on 2026-12-03.** This extends the one existing
`central.central_main` agent. The registry still contains exactly 22 agents. No
broker call, live order, LLM provider, Stage 7, 8, 9 or 10 work was started.

### What was built

`src/app/agents/central.py` now groups incoming `IndexDecision` rows by
`driver_key`. Two or more same-sign proposals become one bet. The survivor is
chosen by the highest fixture-supplied `liquidity x sensitivity`, with
instrument and decision id as deterministic tie-breaks. It is sized at the
single-trade size, never the sum. Every suppressed proposal is recorded with
`COLLAPSED_INTO:<survivor_decision_id>` and `PortfolioClearance.collapse_with`
is populated. Opposite signs on the same driver reject all proposals with
`COLLAPSE_CONFLICT`.

`src/app/riskbook.py` is the independent portfolio veto. It enforces
`max_concurrent_positions`, `max_positions_per_cluster`, `max_trades_per_day`,
`daily_loss_halt_pct`, consecutive loss and reject halts, the premium cap and
down-only resizing. Central runs it before Place Trade. A blocked proposal is
written to `intercepted_orders` as `rejected` with reason codes and a UTC
timestamp. No `ExecutionReport` is created for that proposal.

`src/app/monitor.py` reuses `HealthStatus.OK`, `SLOW` and `CLOSED` from Stage 4.
SLOW warns and never reconnects. CLOSED calls `begin_recovery()`, which halts
entries and keeps exit handling alive. The monitor checks the 22-agent
registry, the event bus, stored contract validity, latency freshness, the LSEG
status and a local `DryRunBrokerStub`. The stub has no network client and its
order method raises. Stale latency uses `news.max_signal_age_s` from config,
120 seconds, rather than a new threshold.

`src/app/ledger.py`, the new SQLite tables and `scripts/central_runner.py`
persist proposals, approvals, rejections, veto reason codes, collapse
outcomes, latency and outcome labels. Realised outcomes are accepted only with
`fixture` or `dry_run` labels. There is no live P and L path.

The Stage 5 live LSEG boundary still emits nifty-only stories with empty
metadata. Stage 6 uses synthetic and fixture input for every gate. No live
multi-index collapse is claimed.

### Verification, 2026-12-03 15:29 IST

`python -m pytest -q --basetemp=.pytest-tmp`:

```text
........................................................................ [ 36%]
........................................................................ [ 73%]
...................................................                      [100%]
195 passed, 6 warnings in 6.53s
```

`python -m ruff check .`:

```text
All checks passed!
```

`python scripts/central_runner.py --self-test`:

```text
agents  22
session sess-2717703ae279e8c8
collapse_suppressed 2
collapse_survivors  3
collapse_final_size 2
collapse_single_trade_size 2
execution_reports_collapse 1
conflict_rejected 2
conflict_reason COLLAPSE_CONFLICT
limit_intercepted 3
limit_reason INDEX_REJECT,INVALID_SIZE,MAX_POSITIONS
limit_execution_reports_before 3
limit_execution_reports_after 3
health_lseg closed state RECOVERY
entries_allowed False exit_handling True
exit_path EXIT_BYPASS_APPROVAL
```

The limit fixture already has two open dry-run positions at
`max_concurrent_positions=2`. It also produces `INDEX_REJECT` and
`INVALID_SIZE` because the Main Index Agent reduces a blocked proposal to zero
lots. `MAX_POSITIONS` is the independent central reason, and the execution
report count is unchanged across the blocked proposal.

`python scripts/central_runner.py --ledger --days 7`:

```text
window_days 7
rows 11
agent_name proposals approvals rejections vetoes collapses avg_latency_ms realised_pnl outcome_labels
banknifty.decision 0 0 1 0 0 0.022 0.0 -
banknifty.main_index 0 3 1 0 0 0.057 0.0 dry_run
banknifty.position_calculation 4 0 0 0 0 0.04 0.0 -
central.central_main 0 3 0 13 16 0.121 0.0 -
finnifty.decision 0 0 1 0 0 0.019 0.0 -
finnifty.main_index 0 3 1 0 0 0.022 0.0 -
finnifty.position_calculation 4 0 0 0 0 0.033 0.0 -
nifty.decision 0 0 2 0 0 0.021 0.0 -
nifty.main_index 0 3 5 0 0 0.021 0.0 -
nifty.position_calculation 8 0 0 0 0 0.048 0.0 -
place_trade.place_trade 0 0 13 0 8 0.026 0.0 -
```

Tests cover three-proposal collapse, opposite-sign conflict, down-only resize,
portfolio veto, intercepted order log with no ExecutionReport, health
classification, halt on CLOSED, exit survival, stale latency, invalid contract,
the seven-day ledger summary and a live outcome label rejection.

CI: green on commit `04f28f21071bfaf9aa2c2567d08bf528b1d5887d`.
Run: https://github.com/Gurusharan-Fintech/News-Sentiment-Trading-Bot/actions/runs/47081723150
A documentation-only follow-up commit records this URL.

### Exact deviations from the Stage 6 prompt

1. **No live multi-index collapse is demonstrated.** The LSEG poll still emits
   nifty-only stories with empty metadata. Stage 6 gates use synthetic stories
   and explicit fixtures. Stage 4 enrichment remains a carry-forward item.
2. **Liquidity and signal sensitivity are fixture values.** The survivor is
   chosen by `liquidity x sensitivity`, not by broker depth or a live option
   chain. The broker supplies that data in a later stage.
3. **Sign comes from upstream direction in the orchestrator.** Injected
   fixture candidates carry an explicit `sign`. The live synthetic path derives
   it from the weighted `StorySentiment` direction for the driver.
4. **The health monitor is an observer, not a control rewrite.** It alerts and
   calls `halt()` or `begin_recovery()`. It does not reconnect a slow LSEG
   session, change risk limits or add new trading logic.
5. **Recovery has no automatic resume.** CLOSED enters `RECOVERY` and blocks
   `activate()`. Reopening still needs explicit reconciliation through
   `mark_flat()`, and the health route does not clear `halted` by itself.
6. **Latency staleness uses 120 seconds.** This is `news.max_signal_age_s`
   reused as the freshness threshold. No new Stage 6 config field was added.
7. **Intercepted order ids are session-scoped.** The Stage 5 dry-run execution
   id remains content-addressed and can repeat across sessions. Stage 6 adds
   `session_id` to the intercepted id so repeated self-tests cannot collide on
   the global primary key.

### Known limitations

1. No broker health beyond a local stub. No fill, position or P and L feed
   exists, so all outcomes are labelled `fixture` or `dry_run`.
2. Collapse confidence inherits the lexicon classifier. One story still cannot
   support a decision because the Stage 5 thin-evidence gate remains in force.
3. The ledger shows activity by agent. It does not yet attribute P and L to a
   specific contribution weight inside a collapsed group.
4. The monitor checks latency freshness, not a full latency distribution or a
   per-hop service-level target.
5. Alerts are stored in SQLite. No external notification channel exists.
6. No Stage 7 index sequencing, Stage 8 backtest, Stage 9 paper run or Stage 10
   live path was built.

### Exact next step

Stage 7 begins only on a new instruction. Before any forward test, the live
LSEG boundary must be enriched through Stage 4 routing so three active groups
can produce real multi-index drivers. The ledger also needs real broker fills
before any outcome may be labelled live.

---

## Stage 7A — NIFTY index group only

**Status: complete locally on 2026-12-03.** This stage makes only the NIFTY
group index-specific and explainable. The registry still has exactly 22 agents.
No BANKNIFTY, FINNIFTY or SENSEX code path was added. No broker call, live order,
LLM provider, Stage 8, 9 or 10 work exists.

### What was built

`src/app/indexes/enrichment.py` reuses Stage 4 instead of rewriting it. It reads
stored `story_meta`, `index_routing`, `index_constituents` and `story_dedupe`.
When a live vendor is supplied it calls Stage 4 `fetch_metadata`, `dedupe` and
`route_story` only for stories not already cached. A story that has already been
routed is not routed again; the Sentiment Agent's content cache prevents a
second classification by the same agent. `driver_key` is
`P:<IssuerOAPermID>|M:<exact event code>`, or `NONE` when no signal event code is
present. No name matching or keyword guessing is used.

`src/app/indexes/nifty.py` validates `config/indices.toml [indices.nifty]`:
RIC `.NSEI`, chain `0#.NSEI`, lot 65 and Tuesday weekly expiry. It builds a
two-strike option-chain fixture with `source_label=fixture`. The expiry is
computed from the trade date, not written by hand. `src/app/indexes/rsi.py`
defines a typed `RsiProvider`, a labelled `RsiSnapshot` and a
`FixtureRsiProvider`. RSI remains the only technical gate and is veto-only.

Thin clusters are stopped before proposal calculation. A NIFTY cluster below
five stories writes `NiftyContext` with `thin_evidence=1`, publishes a
`nifty_thin_evidence` event and produces no `TradeProposal`.

New SQLite tables store `nifty_context`, `nifty_proposal_explanations` and
`nifty_news_smoke`. Every NIFTY `TradeProposal` stores supporting story ids,
exact PermIDs, matched constituents and weights, sentiment inputs, `event_code`
and `driver_key`, the labelled RSI value and chain, and reason codes from Risk,
Decision, Main Index and Central. Portfolio and intercepted-order rows are
still joined at read time by `decision_id`.

`scripts/index_runner.py` accepts only `--index nifty` and provides
`--self-test`, `--replay --session`, `--explain` and `--news-smoke`.

### Correction: every TradeProposal explained

The self-test had produced 16 NIFTY `TradeProposal` rows but only 15
explanations. The missing row was `NONE / lots=0`, created from stale stored
stories. It returned before Main Index and Central, so no Central reason code
existed and `--explain` could not find it.

The fix writes an explanation for every NIFTY proposal after Central clearance.
Zero-lot proposals now continue through Main Index and Central, as Stage 5 and
Stage 6 already did. Central rejects them with `INDEX_REJECT` and
`INVALID_SIZE`, so no execution report is produced. This is not suppression of
a proposal and does not change a veto or a size. Thin clusters still stop before
Risk, Decision and proposal calculation, so they still have no proposal and no
explanation.

`nifty_proposal_explanations` gained `event_code` and four staged reason-code
columns. `Database.apply_schema()` adds these columns to an existing SQLite file
without dropping Stage 4 routing data, and the insert now upserts so repeated
self-tests refresh the stored evidence. No strategy threshold, risk limit or
execution path was changed.

### Synthetic session proof

One complete synthetic session ran from 09:15 to 15:30 IST on 2026-12-03.
Stored Stage 4 data supplied 24 routed NIFTY stories with zero metadata calls.
No stored intraday news exists for that date, so 75 fill stories were generated
with `synthetic_fill=true` in their headline, source code and stored inputs.
They use an exact stored constituent PermID and weight; they are not presented
as real Reuters stories.

```text
agents  22
session sess-dfc81d78fae1e9af
window  2026-12-03T03:45:00+00:00 .. 2026-12-03T10:00:00+00:00
ist     2026-12-03T09:15:00+05:30 .. 2026-12-03T15:30:00+05:30
ticks   1126 batches 16
stored  routed 24 metadata_calls 0
fills   75 labelled synthetic_fill
context 11 rows
proposals 16 explanations 16 missing 0
executions 4 exit_recorded True
```

One proposal is `NONE` with zero lots because the real stored stories are
stale relative to the 09:15 synthetic clock. It has a stored explanation,
including `STALE_SIGNAL` from Risk and Decision and `INDEX_REJECT` plus
`INVALID_SIZE` from Central. The other 15 explained proposals are the viable
synthetic-fill proposals, including those later rejected by daily trade limits.
Four dry-run execution reports were created before the four-trade cap was
reached. No fill, position or P and L is claimed.

### Verification, 2026-12-04 02:32 IST

`python -m pytest -q --basetemp=.pytest-tmp`:

```text
204 passed, 6 warnings in 10.28s
```

`python -m ruff check .`:

```text
All checks passed!
```

`python scripts/index_runner.py --index nifty --self-test` produced the
synthetic-session proof above.

`python scripts/index_runner.py --index nifty --replay --session sess-dfc81d78fae1e9af`
ran twice and compared:

```text
cmp identical
rows    245
```

Replay validates stored cache keys and returns stored outputs. A unit test
makes `LexiconClassifier.classify` raise during replay and still gets identical
byte output. No classifier, model or broker is called on that path.

`python scripts/index_runner.py --index nifty --explain 9d05fd797bb5b62743bcded30c9a92796cb0843383599c04c13e82f30d44872f`
printed the stored zero-lot evidence. It exited 0. The explained driver was
`P:4295872671|NONE`, `event_code` was `NONE`, chain expiry was `2026-12-08`,
lot size was 65, RSI was 50.0 labelled `fixture`, chain was labelled `fixture`,
and the row carried 14 story ids, exact PermIDs, matched constituents and
weights. Decision reasons included `STALE_SIGNAL`, Main Index carried
`NO_PROPOSAL`, and Central carried `INDEX_REJECT` and `INVALID_SIZE`.

`python scripts/index_runner.py --index nifty --news-smoke` performed one real
LSEG poll. Both verification polls produced a documented no-story result:

```text
news_smoke no_story raw=1 routed=0
news_smoke no_story raw=0 routed=0
```

The result rows are stored in `nifty_news_smoke` with UTC start, end and
creation instants. No story was fabricated to make the smoke test pass.

Stage 7A implementation CI was green on commit
`27f0704eb7c63efe9aaa17bcd7429042de42a710`.
Run: https://github.com/Gurusharan-Fintech/News-Sentiment-Trading-Bot/actions/runs/47090433344
Correction CI is green on commit
`e2f61ae3a0c8b00f81314344a4e2da09c97e9ce2`.
Run: https://github.com/Gurusharan-Fintech/News-Sentiment-Trading-Bot/actions/runs/47202725241
A documentation-only follow-up commit records this URL.

### Exact deviations from the Stage 7A prompt

1. **The full-session proof is synthetic.** Stored 2026-12-03 data ends before
   09:15 IST, so the 09:15 to 15:30 session uses labelled synthetic fills. A
   real full session during market hours is still pending.
2. **No stored RSI series exists.** RSI is a labelled fixture, not
   `stored_context`. The typed provider accepts the label but no provider uses
   it yet.
3. **The option chain is a labelled fixture.** Expiry and lot size follow
   NIFTY config, but the strike, premium and spread are not market quotes.
4. **Event codes are exact but often absent.** The driver uses `M:3F`, `M:3D0`
   or `M:3D` when present and `NONE` otherwise. Real stored Reuters stories
   carried none of those three codes, so their driver keys end in `NONE`.
5. **Thin NIFTY clusters return before Risk and Decision.** This is stricter
   than Stage 5, which produced a zero-lot proposal. It is needed because the
   prompt says a thin cluster must not produce a proposal.
6. **Non-NIFTY agents remain addressable but unchanged.** They are still in the
   22-agent registry for Stage 5 and 6 regression tests. Stage 7A adds no
   BANKNIFTY, FINNIFTY or SENSEX behaviour.
7. **Central reasons are stored and also joined.** The explanation row now
   stores reason codes from Risk, Decision, Main Index and Central. Portfolio
   and intercepted-order rows are still joined by `decision_id` in `--explain`.
8. **Zero-lot proposals reach Main Index and Central.** This restores the
   Stage 5 and 6 authority path for NIFTY no-trade proposals so they can be
   explained. It does not approve or execute them.

### Known limitations

1. Live multi-index routing remains out of scope. Only the NIFTY boundary is
   enriched in Stage 7A.
2. `lexicon-1` still cannot read negation or context. The synthetic fills use
   unambiguous positive words to prove plumbing, not strategy quality.
3. The four dry-run execution reports are not fills. `filled_qty` remains zero
   and no position or P and L is inferred.
4. A real full-session run during market hours is still an observation item.
5. The real news-smoke poll returned no routed story in both attempts. That is
   a documented no-story result, not proof that routing works live.
6. No broker, LLM or market-data adapter was built.

### Exact next step

Stage 7A correction is complete locally. Stage 7B or the next instruction
begins only after this correction is recorded as closed. A real full-session
run remains pending market hours. Before any forward test, the same
exact-identifier enrichment must be extended to the other two active groups,
and the chain and RSI fixtures must be replaced by a verified market-data
adapter with source labels.

---

## Stage 7B — BANKNIFTY index group only

**Status: complete locally on 2026-12-04.** Stage 7B adds BANKNIFTY as the
second index group. It reuses the Stage 7A design. The registry still has
exactly 22 agents. No FINNIFTY, SENSEX, broker, live order, LLM provider, Stage 8,
9 or 10 code was added.

### Exact fix and design

`src/app/indexes/enrichment.py` now has an `IndexEnricher` that takes an index
argument. `NiftyEnricher` remains a compatibility wrapper, so Stage 7A callers
and replay output are unchanged. `BankniftyEnricher` selects BANKNIFTY only.
Unsupported indices raise `EnrichmentError`. There is no fallback to NIFTY
constituents. Metadata, dedupe, routing, constituent weights and suppression
rows still come from Stage 4 stored data. `fetch_metadata`, `dedupe` and
`route_story` run only for stories not already cached. A story is not routed or
classified twice.

`LsegNewsPollSource` takes an `index` argument, defaulting to `nifty`. The real
BANKNIFTY boundary emits only stories with an exact BANKNIFTY `P:` route. A story
with no exact BANKNIFTY route is not labelled BANKNIFTY. Every real poll is
recorded in `banknifty_news_smoke`, including a documented no-story result.

`src/app/indexes/banknifty.py` validates RIC `.NSEBANK`, chain `0#.NSEBANK`, lot
30 and `weekly = "none"`. The monthly expiry is the last Tuesday of the month,
from `docs/ARCHITECTURE.md` section 6.1 and the NSE bhavcopy of 1 December 2026.
For 2026-12-03 the computed expiry is `2026-12-29`. No NIFTY Tuesday weekly rule
is used. The chain is a labelled fixture.

BANKNIFTY context and explanation rows use new additive tables. NIFTY tables are
unchanged, and replay reads NIFTY rows first. BANKNIFTY gets its own deterministic
session id so it cannot mix evidence into a NIFTY session. Every BANKNIFTY
`TradeProposal`, including zero-lot `NONE`, stale-signal, RSI-veto and later
rejections, gets an explanation with story ids, exact PermIDs, matched
constituents, sentiment inputs, `event_code`, `driver_key`, labelled RSI,
labelled chain, Risk, Decision, Main Index and Central reason codes, and UTC
`created_at`.

### Synthetic session proof

One complete synthetic session ran from 09:15 to 15:30 IST on 2026-12-03.
Stored Stage 4 data supplied 2 routed BANKNIFTY stories with zero metadata calls.
Because no stored intraday BANKNIFTY news exists, 75 fill stories and 5 stale
fill stories were generated with `synthetic_fill=true` in their headline,
source code and stored inputs. They use exact stored constituent PermIDs and
weights; they are not presented as real Reuters stories.

```text
agents  22
index   banknifty
session sess-banknifty-814d95e11bfeaa60
ticks   1126 batches 16
stored  routed 2 metadata_calls 0
fills   75 labelled synthetic_fill
stale   5 labelled synthetic_stale_fill
context 4 rows
proposals 16 explanations 16 missing 0
executions 4 exit_recorded True
```

The two real stored drivers each have one story, so both are thin and produce no
proposal. The zero-lot `NONE` proposal comes from the five labelled stale fills
and is explained from stored inputs. Four dry-run execution reports were created
before the four-trade cap was reached. No fill, position or P and L is claimed.

### Verification, 2026-12-04 03:01 IST

`python -m pytest -q --basetemp=.pytest-tmp`:

```text
214 passed, 6 warnings in 10.00s
```

`python -m ruff check .`:

```text
All checks passed!
```

`python scripts/index_runner.py --index nifty --self-test` and
`python scripts/index_runner.py --index banknifty --self-test` both exited 0 with
16 proposals and 16 explanations each.

`python scripts/index_runner.py --index nifty --replay --session sess-dfc81d78fae1e9af`
ran twice and compared identical at 236 rows.
`python scripts/index_runner.py --index banknifty --replay --session sess-banknifty-814d95e11bfeaa60`
ran twice and compared identical at 205 rows. Replay tests make
`LexiconClassifier.classify` raise, so no classifier, model or broker is called.

`python scripts/index_runner.py --index banknifty --explain fd514dfc1563f97c262a87154a76ee17f41bde8c262f7eecc682806def9ef819`
exited 0. It returned the zero-lot `NONE` proposal with driver
`P:4295873612|M:3F`, `event_code=M:3F`, chain expiry `2026-12-29`, lot 30,
`source_label=fixture`, RSI labelled `fixture`, `STALE_SIGNAL` from Risk and
Decision, `NO_PROPOSAL` from Main Index, and `INDEX_REJECT` plus `INVALID_SIZE`
from Central. A missing id exits non-zero.

`python scripts/index_runner.py --index banknifty --news-smoke` performed one
real LSEG poll and recorded:

```text
banknifty news_smoke no_story raw=0 routed=0
```

No story was fabricated to make the smoke test pass.

CI: green on commit `bd7909df4e38157ae091a34e0d422db63abac196`.
Run: https://github.com/Gurusharan-Fintech/News-Sentiment-Trading-Bot/actions/runs/47207855979
A documentation-only follow-up commit records this URL.

### Exact deviations from the Stage 7B prompt

1. **The full-session proof is synthetic.** Stored 2026-12-03 BANKNIFTY data has
   only two routed stories, so the 09:15 to 15:30 session uses labelled synthetic
   fills. A real full session during market hours is still pending.
2. **The zero-lot proposal is synthetic and labelled.** The two real BANKNIFTY
   stories are thin and cannot produce a proposal. Five `synthetic_stale_fill`
   rows prove the stale zero-lot explanation path.
3. **BANKNIFTY uses separate SQLite tables.** This is additive and preserves the
   NIFTY tables and NIFTY replay row shape. No `index_name` column was added to a
   NIFTY table.
4. **BANKNIFTY gets its own session id.** The NIFTY session id is unchanged. This
   prevents cross-index evidence from sharing one deterministic session id.
5. **The NIFTY replay row count in this local database is 236.** Earlier local
   runs had 245 because earlier self-tests shared the deterministic session id.
   Those stale rows were removed before Stage 7B verification. Two subsequent
   NIFTY replays are byte-identical, contain only NIFTY context and explanation
   rows, and every Stage 7A test passes.
6. **No stored RSI series exists.** RSI is a labelled fixture. No
   `stored_context` provider was built.
7. **The chain is a labelled fixture.** Expiry and lot follow BANKNIFTY config,
   but the strike, premium and spread are not market quotes.

### Known limitations

1. Real BANKNIFTY evidence is thin. Two stored stories cannot support a proposal.
2. No broker, market-data or LLM adapter exists.
3. Four dry-run execution reports are not fills. `filled_qty` remains zero.
4. A real full-session run during market hours remains an observation item.
5. The real BANKNIFTY news-smoke poll returned no routed story. That is a
   documented no-story result, not proof that BANKNIFTY routing works live.

### Exact next step

Stage 7B is complete locally. Stage 7C, FINNIFTY, begins only on a new
instruction. A real full-session run remains pending market hours. No Stage 8,
9 or 10 code was started.

---

## Stage 7C — FINNIFTY index group only

**Status: complete locally on 2026-12-04.** Stage 7C adds FINNIFTY as the third
index group. It reuses the Stage 7A and 7B design. The registry still has
exactly 22 agents. SENSEX, Stage 8, 9 and 10 are not implemented. No broker,
live order or LLM provider was added.

### Exact fix and design

`IndexEnricher` now accepts `finnifty` alongside `nifty` and `banknifty`.
`FinniftyEnricher` is a convenience wrapper. NIFTY and BANKNIFTY wrappers keep
their Stage 7A and 7B behavior. SENSEX still raises `EnrichmentError`.
FINNIFTY reads only FINNIFTY stored constituents. There are 20 stored
constituents with PermIDs and 4 stored routing rows. Metadata, dedupe, routing,
weights and suppressions still come from Stage 4 stored data. `fetch_metadata`,
`dedupe` and `route_story` run only for stories not already cached.

`LsegNewsPollSource` accepts `finnifty` and emits only stories with an exact
FINNIFTY `P:` route. A story with no exact FINNIFTY route is not labelled
FINNIFTY. Real polls are recorded in `finnifty_news_smoke`, including no-story
results.

`src/app/indexes/finnifty.py` validates RIC `.NIFTYFIN`, chain `0#.NIFTYFIN`,
lot 60 and `weekly = "none"`. The recorded monthly rule is last Tuesday, from
`docs/ARCHITECTURE.md` 6.1. The same section records exchange dates 29 Dec,
25 Jan and 23 Feb from the NSE bhavcopy of 1 December 2026. The 25 Jan 2027 date
is a Monday, so it is a holiday-shifted expiry. No general holiday rule is
recorded. The adapter uses the last-Tuesday rule only where it agrees with a
recorded date and raises `FinniftyExpiryError` for 2027-01 instead of inventing
one. For 2026-12-03 the expiry is `2026-12-29`. The chain is a labelled fixture.

FINNIFTY context, explanation and news-smoke rows use new additive tables. No
`index_name` column was added to NIFTY or BANKNIFTY tables. FINNIFTY has its own
deterministic session id. Every FINNIFTY `TradeProposal`, including zero-lot
`NONE`, stale-signal, RSI-veto and later rejections, gets an explanation with
story ids, exact PermIDs, matched constituents, sentiment inputs, `event_code`,
`driver_key`, labelled RSI, labelled chain, Risk, Decision, Main Index and
Central reason codes, and UTC `created_at`.

The runner accepts `nifty`, `banknifty` and `finnifty`. SENSEX exits with an
invalid-choice error. The Stage 7B tests that once asserted FINNIFTY rejection
were updated to assert SENSEX rejection and earlier-wrapper stability.

### Synthetic session proof

One complete synthetic session ran from 09:15 to 15:30 IST on 2026-12-03.
Stored Stage 4 data supplied 4 routed FINNIFTY stories with zero metadata calls.
No stored intraday FINNIFTY news exists, so 75 fill stories and 5 stale fill
stories were generated with `synthetic_fill=true` in their headline, source
code and stored inputs. They use exact stored constituent PermIDs and weights;
they are not presented as real Reuters stories.

```text
agents  22
index   finnifty
session sess-finnifty-8121806d0fecd115
ticks   1126 batches 16
stored  routed 4 metadata_calls 0
fills   75 labelled synthetic_fill
stale   5 labelled synthetic_stale_fill
context 5 rows
proposals 16 explanations 16 missing 0
executions 4 exit_recorded True
```

The four real stored drivers are all thin, so they produce no proposal. The
zero-lot `NONE` proposal comes from the five labelled stale fills and is
explained from stored inputs. Four dry-run execution reports were created before
the four-trade cap was reached. No fill, position or P and L is claimed.

### Verification, 2026-12-04 03:22 IST

`python -m pytest -q --basetemp=.pytest-tmp`:

```text
224 passed, 6 warnings in 11.60s
```

`python -m ruff check .`:

```text
All checks passed!
```

All three self-test commands exited 0. Each produced 16 proposals and 16
explanations with zero missing. NIFTY still used `sess-dfc81d78fae1e9af`,
BANKNIFTY used `sess-banknifty-814d95e11bfeaa60`, and FINNIFTY used
`sess-finnifty-8121806d0fecd115`.

Replay commands ran twice per index and compared byte-identical:

```text
nifty     rows 246
banknifty rows 215
finnifty  rows 219
```

Replay tests make `LexiconClassifier.classify` raise, so no classifier, model
or broker is called on that path.

`python scripts/index_runner.py --index finnifty --explain 5157cddf8c82a0d75c75845455eccd51c9a61e5a58eef04db8247a3aca7ed8a4`
exited 0. It returned the zero-lot `NONE` proposal with `event_code=M:3F`,
chain expiry `2026-12-29`, lot 60, RSI labelled `fixture`, chain labelled
`fixture`, `STALE_SIGNAL` from Risk and Decision, `NO_PROPOSAL` from Main Index,
and `INDEX_REJECT` plus `INVALID_SIZE` from Central. A missing id exits non-zero.

`python scripts/index_runner.py --index finnifty --news-smoke` performed one
real LSEG poll and recorded:

```text
finnifty news_smoke no_story raw=0 routed=0
```

No story was fabricated to make the smoke test pass.

CI: green on commit `6d4849f3da61606be9c0b3a7e1069d4e7f568456`.
Run: https://github.com/Gurusharan-Fintech/News-Sentiment-Trading-Bot/actions/runs/47211567530
A documentation-only follow-up commit records this URL.

### Exact deviations from the Stage 7C prompt

1. **The full-session proof is synthetic.** Stored 2026-12-03 FINNIFTY data has
   only four routed stories, so the 09:15 to 15:30 session uses labelled
   synthetic fills. A real full session during market hours is still pending.
2. **The zero-lot proposal is synthetic and labelled.** The four real FINNIFTY
   stories are thin and cannot produce a proposal. Five
   `synthetic_stale_fill` rows prove the stale zero-lot explanation path.
3. **The holiday-shifted January expiry is not generalised.** The recorded
   25 Jan 2027 date differs from last Tuesday. The adapter raises for that
   month. This is the required stop, not an invented holiday rule.
4. **FINNIFTY uses separate SQLite tables.** NIFTY and BANKNIFTY tables and
   replay row shapes are unchanged. No `index_name` column was added to them.
5. **FINNIFTY gets its own session id.** This prevents cross-index evidence from
   sharing a deterministic session id.
6. **Self-test rows append across repeated runs.** The three runner self-tests
   use deterministic session ids. Repeated self-tests can append further agent
   output rows, so replay row counts grow between verification rounds. The
   counts above are from this run. Two consecutive replays are byte-identical,
   and no table shape changed. This limitation is recorded, not removed here.
7. **No stored RSI series exists.** RSI is a labelled fixture. No
   `stored_context` provider was built.
8. **The chain is a labelled fixture.** Expiry and lot follow FINNIFTY config,
   but the strike, premium and spread are not market quotes.

### Known limitations

1. Real FINNIFTY evidence is thin. Four stored stories cannot support a proposal.
2. No broker, market-data or LLM adapter exists.
3. Four dry-run execution reports are not fills. `filled_qty` remains zero.
4. A real full-session run during market hours remains an observation item.
5. The real FINNIFTY news-smoke poll returned no routed story. That is a
   documented no-story result, not proof that FINNIFTY routing works live.
6. SENSEX remains unsupported in this stage.

### Exact next step

Stage 7C is complete locally. SENSEX begins only on a new instruction. A real
full-session run remains pending market hours. No Stage 8, 9 or 10 code was
started.

---

## Stage 7D — SENSEX index group, shadow only

**Status: complete locally on 2026-12-04.** Stage 7D adds SENSEX as the fourth
index group without activating it. The registry still has exactly 22 agents.
No broker, live order, LLM provider, Stage 8, 9 or 10 code was added.

### Verified static constituents

The hard gate passed. The official BSE scrip-wise weightage page was verified:

```text
source      bse_factsheet
source_url  https://www.bseindia.com/sensex/Indices_ScripWeightage?iname=SENSEX&index_code=16
as_of       2026-11-30
last_verified 2026-12-04
constituents 30
weight sum 100.03 (published rounded weights)
```

All 30 ISINs were resolved through LSEG `discovery.search` with
`EQUITY_INSTRUMENTS`, which returned the RIC and instrument PermID. Each RIC was
then converted with `content.symbol_conversion` to the 10-digit IssuerOAPermID
that matches news `P:` codes. No RIC, PermID or weight was constructed by hand.
The verified block is stored under
`config/indices.toml [indices.sensex.static_constituents]` and synced into
`index_constituents` with `source=bse_factsheet` and `as_of=2026-11-30`.

### Exact fix and design

`IndexEnricher` accepts `sensex` and reads only SENSEX stored constituents.
`SensexEnricher` is a convenience wrapper. The earlier wrappers keep their
behavior. `SensexChainAdapter` validates `.BSESN`, `0#.BSESN`, lot 20 and
Thursday weekly, and enforces `tradable=false` and `shadow=true`. It produces an
unavailable chain context, never a live chain.

`LsegNewsPollSource` accepts `sensex` and emits only exact PermID matches from
the verified static list. A story without a SENSEX route is not labelled SENSEX.
Every real poll is recorded in `sensex_news_smoke`, including a no-story result.

SENSEX context and shadow decisions use new additive tables. NIFTY, BANKNIFTY
and FINNIFTY tables and replay row shapes are unchanged. The config digest
excludes the static provenance block and pins the old `constituents_available`
value so the three earlier deterministic session ids do not move. SENSEX gets
its own session id.

The shadow path runs enrichment, sentiment, risk, decision and a direct Main
Index policy call. It writes `SensexShadowDecision` rows with story ids, exact
PermIDs, matched constituents and weights, sentiment inputs, `event_code`,
`driver_key`, labelled RSI, unavailable chain context, and Risk, Decision and
Main Index reason codes. It never calls position calculation, central clearance
or Place Trade. There is no SENSEX proposal explanation table because there is
no SENSEX proposal.

### Synthetic session proof

One complete synthetic session ran from 09:15 to 15:30 IST on 2026-12-03.
There were no stored SENSEX routed stories, so the proof uses 75 labelled
`synthetic_fill` stories and 5 labelled `synthetic_stale_fill` stories built
from exact verified constituent PermIDs and weights.

```text
agents  22
index   sensex (shadow)
session sess-sensex-39772814f443ac6d
ticks   1126 batches 16
stored  routed 0 metadata_calls 0
fills   75 labelled synthetic_fill
stale   5 labelled synthetic_stale_fill
context 2 rows
shadow_decisions 16
proposals 0 executions 0 exit_recorded True
```

### Verification, 2026-12-04 03:56 IST

`python -m pytest -q --basetemp=.pytest-tmp`:

```text
235 passed, 6 warnings in 31.73s
```

`python -m ruff check .`:

```text
All checks passed!
```

All four self-test commands exited 0. NIFTY, BANKNIFTY and FINNIFTY each
produced 16 proposals and 16 explanations. SENSEX produced 16 shadow decisions,
zero proposals and zero executions.

All four replay commands ran twice and compared byte-identical:

```text
nifty     rows 246
banknifty rows 215
finnifty  rows 219
sensex    rows 147
```

`python scripts/index_runner.py --index sensex --explain-shadow 04495e07a2ce99c3150f52ff65a921607faac30beae00b286a395971129183c5`
exited 0. It returned the stored shadow decision with `event_code=M:3F`,
driver `P:4295873232|M:3F`, RSI labelled `fixture`, chain labelled
`unavailable`, and `SHADOW_INDEX` in Main Index reason codes.

`python scripts/index_runner.py --index sensex --explain anything` exited 2 and
said SENSEX shadow mode has no TradeProposal.

`python scripts/index_runner.py --index sensex --news-smoke` performed one real
LSEG poll and recorded:

```text
sensex news_smoke no_story raw=0 routed=0
```

No story was fabricated to make the smoke test pass.

CI: green on commit `1dfd46f5f692b8f79836b13b73da2d5236a4cbdd`.
Run: https://github.com/Gurusharan-Fintech/News-Sentiment-Trading-Bot/actions/runs/47381039094
A documentation-only follow-up commit records this URL.

### Exact deviations from the Stage 7D prompt

1. **The full-session proof is synthetic.** There were no stored SENSEX routed
   stories, so the session uses labelled synthetic fills. A real full session
   during market hours is still pending.
2. **PermID resolution used both LSEG calls.** `discovery.search` returned the
   RIC and instrument PermID. `content.symbol_conversion` returned the
   IssuerOAPermID used for news routing. The 11-digit discovery PermID alone
   cannot match a news `P:` code.
3. **Published weights sum to 100.03.** That is the BSE page's rounded
   arithmetic, not a recomputed weight.
4. **The chain context is `unavailable`, not `fixture`.** No SENSEX option chain
   is entitled and the BSE bhavcopy is an anti-bot page. No proposal is built.
5. **Main Index reason codes come from a direct policy call.** No
   `TradeProposal` or stored `IndexDecision` is created. The policy result is
   evidence inside the shadow decision only.
6. **Static provenance is excluded from config hashing.** The old
   `constituents_available=false` value is pinned inside the digest so earlier
   session ids stay stable. The real config value is `true` because the list is
   now verified.
7. **Self-test rows append across repeated runs.** Deterministic session ids
   mean repeated self-tests can append agent output rows, so replay row counts
   grow between verification rounds. Two consecutive replays are byte-identical
   and no table shape changed.
8. **No stored RSI series exists.** RSI is a labelled fixture. No
   `stored_context` provider was built.

### Known limitations

1. Real SENSEX evidence is thin. Zero stored routed stories cannot support a
   shadow decision from real news.
2. No broker, market-data or LLM adapter exists.
3. SENSEX remains shadow. No activation or live order is authorised.
4. A real full-session run during market hours remains an observation item.
5. The real SENSEX news-smoke poll returned no routed story. That is a
   documented no-story result, not proof that SENSEX routing works live.

### Exact next step

Stage 7D is complete locally. Stage 8 begins only on a new instruction. A real
full-session observation across all four indices remains pending market hours.

---

## Stage 8 — daily-resolution backtest, stage one

**Status: COMPLETE locally on 2026-12-04 with a STOP conclusion.** The earlier
blockers are retained below as retry evidence. LSEG Desktop was restored, the
NSE manifest set was supplied, and the data gate was rerun before any result.
`scripts/backtest_runner.py`, `tests/test_stage8.py`,
`reports/data_validation_stage1.json`, `reports/data_validation_stage1.md`,
`reports/backtest_stage1.json` and `reports/backtest_stage1.md` now exist.
No intraday backtest, broker call, live order, LLM provider, Stage 9 or Stage 10
work was started.

### Stored news validation, completed

Source: `data/db/sentiment.db`, queried directly. These are stored rows, not a
live vendor response.

```text
news_items               846 rows
first published_at_utc   2026-12-01T10:00:05.991+00:00
last published_at_utc    2026-12-04T03:27:37.830+00:00
calendar coverage        2026-12-01: 270
                         2026-12-02: 279
                         2026-12-03: 272
                         2026-12-04: 25
story_meta               847 rows
orphan story_meta rows   1
shared published_at values 48
index_routing            100 rows, 80 distinct story ids
                         nifty 75, banknifty 5, finnifty 6, sensex 14
duplicate story-index pairs 0
```

The news store covers four UTC calendar dates, not the 15-month history depth
recorded in `docs/ROADMAP.md` and `docs/MARKET-DATA.md`. It cannot support the
D to D+1 daily-resolution result on its own.

### Blocked price sources

**LSEG history.** `ld.open_session()` did not establish a Desktop session.
The client reported `ReadTimeout` on `http://localhost:9000/api/status` and
`http://localhost:9000/api/handshake`, then:

```text
ValueError Session is not opened. Can't send any request
```

No LSEG index price row was fetched. Date coverage, missing days and D+1 close
signs cannot be validated from this source.

**NSE bhavcopy.** The documented URL was fetched directly and through a
requests session. Both returned HTTP 403. The direct response was 482 bytes:

```text
<TITLE>Access Denied</TITLE>
<H1>Access Denied</H1>
You don't have permission to access
"http://nsearchives.nseindia.com/content/fo/BhavCopy_NSE_FO_0_0_0_20261201_F_0000.csv.zip"
```

The requests session also returned 403 for `https://www.nseindia.com/` and for
the bhavcopy URL. No contract row was fetched. Contract continuity, observed
lot-size changes and the daily cost mapping cannot be verified from this source
in this run.

Because both required price sources are unverified, the gate in the Stage 8
instruction requires a stop before any result. Hit rate, Wilson interval,
majority baseline, gross edge, net edge, cost share and look-ahead quantification
are all **not produced**.

### Real 09:00 firing evidence

This was recorded from `logs/session.log` for trade date 2026-12-04:

```text
line 782 ts_utc=2026-12-04T03:15:18Z ts_ist=2026-12-04T08:45:18+05:30 event=premarket.armed trade_date=2026-12-04 report_at_utc=2026-12-04T03:30:00+00:00 report_at_ist="09:00 IST" override=false level=info
line 1077 ts_utc=2026-12-04T03:32:23Z ts_ist=2026-12-04T09:02:23+05:30 event=premarket.written trade_date=2026-12-04 ok=True level=info
```

The run also logged `premarket.late trade_date=2026-12-04 late_s=2.7` at
09:00:02 IST. This is evidence of a real scheduled firing, not a live or
backtest result.

### Exact next step

Restore LSEG Desktop access and either restore NSE bhavcopy access or supply a
verified local bhavcopy file set with named source dates. Then rerun the data
validation gate. Do not build the Stage 8 runner or report before that gate
passes. No intraday data purchase is authorised.

### Gate retry, 2026-12-04 22:52 IST

The correction prompt was followed. No runner, test or report was created.

**LSEG retry.** Command: Python 3.13.14 from
`C:\Users\gurus\.venvs\lseg-trader`, with `ld.open_session()`,
`ld.session.get_default()` and a real `ld.get_data('.NSEI',
fields=['TR.PriceClose'])` call. Exact evidence:

```text
gate_start_utc 2026-12-04T17:20:38.381480+00:00
open_session returned
state = OpenState.Closed
handshake_url = http://localhost:9000/api/handshake
data_call_utc 2026-12-04T17:21:50.164180+00:00
gate_error_utc 2026-12-04T17:21:51.676678+00:00
ValueError Session is not opened. Can't send any request
```

Client errors from the same call:

```text
ReadTimeout http://localhost:9000/api/status
ReadTimeout http://localhost:9000/api/status
ConnectError http://localhost:9060/api/status [WinError 10061]
Error: no proxy address identified.
Check if Desktop is running.
ReadTimeout http://localhost:9000/api/handshake
Error on handshake url http://localhost:9000/api/handshake : ReadTimeout('timed out')
```

`open_session()` returned without opening the session. The data call did not
return a row. Workspace was not killed or restarted. LSEG index price coverage,
missing days, duplicate rows and D+1 closes remain unverified.

**NSE retry.** Command: `requests.Session()` with browser User-Agent,
`Accept`, `Accept-Language` and `Referer: https://www.nseindia.com/`, then the
documented URL for 2026-12-01:

```text
https://nsearchives.nseindia.com/content/fo/BhavCopy_NSE_FO_0_0_0_20261201_F_0000.csv.zip
```

Exact evidence:

```text
gate_start_utc 2026-12-04T17:22:12.602713+00:00
home 403 368 text/html
bhavcopy 403 480 text/html
sha256 f4485a7385c2f7827aa76b0e703c25f5d5671f6555b42d04cbd5f93dc6ef0f6b
body_head <HTML><HEAD><TITLE>Access Denied</TITLE>
gate_end_utc 2026-12-04T17:22:15.107455+00:00
```

The 480-byte response is HTML, not a CSV zip. It was rejected. No contract row,
expiry, open interest or board lot was obtained. Contract continuity, lot-size
observed values and observed changes remain unverified.

**Local bhavcopy check.** `data/bhavcopy/` does not exist. A recursive search for
`**/*bhav*` under the project found no files. No user-supplied verified bhavcopy
file was available.

**Stored news cleanup.** The one orphan `story_meta` row was identified as
`urn:newsml:reuters.com:20261203:nL4N47E1XD:1`. It had no `news_items` row and no
`index_routing` row. It was deleted from `story_meta` only. Remaining orphans: 0.
`story_meta` count is now 846, matching `news_items`.

**Usable stored pairs after dedupe.** `news_items` has zero duplicate story ids.
Unique stories by UTC date are 2026-12-01: 270, 2026-12-02: 279,
2026-12-03: 272 and 2026-12-04: 25. That gives 3 consecutive UTC D/D+1 calendar
pairs. These four UTC dates are insufficient on their own, and no result is
claimed from them.

That retry failed. The successful retry follows.

### Gate retry and stage-one result, 2026-12-04 23:42 IST

**LSEG restored.** `ld.open_session()` reported `OpenState.Opened`. The exact
working installed call is:

```python
ld.get_history(
    universe=['.NSEI', '.NSEBANK', '.NIFTYFIN'],
    fields=['TRDPRC_1'],
    interval='daily',
    start='2025-09-01',
    end='2026-12-04',
)
```

The notebook-style `from lseg.data import rdp` import is not the working call in
`lseg-data` 2.1.1 and was not used. The call returned shape 313 by 3. Cached
long-form rows: 938 in `data/backtest/lseg_index_prices.csv`. Coverage is
2025-09-01 to 2026-12-04 in UTC. Duplicate rows: 0. `.NSEI` has 312 rows and
misses 2025-09-01; `.NSEBANK` and `.NIFTYFIN` each have 313 rows. LSEG also has
2026-02-01 and 2026-11-08, which are not bhavcopy dates.

**NSE manifest set verified.** `data/bhavcopy/` contains 311 official zips
covering 2025-09-01 to 2026-12-04. All 311 matched `manifest.csv` on SHA256,
byte size, CSV member, required columns, `TradDt` and row count. Validation
errors: 0. No-file dates are 2025-10-02, 2025-10-22, 2025-11-05 and
2025-12-25. Duplicate full CSV rows in the raw source: 598,785. NIFTY,
BANKNIFTY and FINNIFTY each have option rows on all 311 validated dates.
`NewBrdLotQty` confirms the documented change: 75/35/65 before 2025-10-29,
mixed 65 and 75, 30 and 35, 60 and 65 during 2025-10-29 to 2025-12-30, then
65/30/60 from 2025-12-31. The zips remain gitignored; only manifests are tracked.

The validation report is `reports/data_validation_stage1.json` and
`reports/data_validation_stage1.md`. It contains validation only.

### Stage-one result

The stored news index was localised as UTC and cut at `overnight_window(D)`,
the previous session close to 09:00 IST. Four stored UTC dates give only two
usable D/D+1 pairs with a next-session price: 2026-12-02 to 2026-12-03 and
2026-12-03 to 2026-12-04. There are 40 real routed NIFTY stories in those two
windows. BANKNIFTY and FINNIFTY clusters are thin. Stage 7's five-story
threshold and signed cluster formula were unchanged.

```text
report_id 57388a269cae9ded16be51564b823685b0f2167e946a6cab03d1b84884562bfc
sample_size 2
hits 1
hit_rate 0.500000
wilson_95 0.094531 0.905469
baseline 0.500000
gross_edge_pct 0.056374
cost_pct 1.400000
net_edge_pct -1.343626
cost_share 24.834143
```

The Wilson interval includes the majority-class baseline and net edge is
negative. The report therefore says STOP. No intraday data purchase and no
Stage 9 work are authorised.

`--report` ran twice with byte-identical stdout and byte-identical JSON.
`--replay <report_id>` ran twice with byte-identical stdout. Replay prints a
stored report and calls no classifier, model, broker or live vendor.

CI is green on commit `8492351e4838214625aba756634634dd2303e75a`:
https://github.com/Gurusharan-Fintech/News-Sentiment-Trading-Bot/actions/runs/47397199165
Two earlier Stage 8 CI runs failed because tests used the gitignored local
SQLite database and then the gitignored bhavcopy zips. The tracked SQL fixture
and manifest-only lot evidence fixed both. A documentation-only commit records
this URL.

### Look-ahead quantification

Known at signal time: `story_id`, `headline`, `published_at_utc` and
`source_code`. Added after publication: `subject_codes`, PermIDs, matched
constituents and weights, route reason and `driver_key`, and `event_code`.

For the 26 stories in the 2026-12-02 cluster, metadata lag was about 142,022
seconds and routing lag about 142,660 seconds. All 26 were added after the
09:00 IST boundary. For the 14 stories in the 2026-12-03 cluster, metadata lag
was about 25,613 to 25,799 seconds and routing lag about 25,618 to 25,806
seconds. All 14 were added after the boundary. The reported result therefore
uses post-publication enrichment. It is labelled, not hidden.

### Exact deviations from the Stage 8 prompt

1. **Sample size is two.** The stored news set has only four UTC dates and two
   usable D/D+1 pairs. The result is not a 15-month backtest.
2. **Only NIFTY produced non-thin clusters.** BANKNIFTY and FINNIFTY have no
   five-story cluster in either usable window, so they have no performance rows.
3. **The headline result is daily index sign, not an option trade.** Bhavcopy
   supplies lot and cost evidence only. No option price or intraday fill is used.
4. **The cost mapping is a documented daily proxy.** Other round-trip charges
   are the documented 0.8 percent of premium. Slippage is 0.3 percent per side
   for NIFTY and 0.6 percent per side for the other active indices. It is not an
   intraday execution model.
5. **Selection among multiple non-thin clusters is deterministic.** The cluster
   with largest absolute signed net is chosen, ties by `driver_key` ascending.
   No parameter was tuned after the result.
6. **Post-publication enrichment is used and labelled.** Exact routing requires
   metadata added hours after publication. The lag is quantified above.
7. **The earlier gate blockers remain in this section as history.** They are not
   current blockers.
8. **The report reads audited manifest rows for bhavcopy evidence.** The zips
   are gitignored and absent from CI. `manifest.csv` carries the verified file
   name, SHA256, CSV member, row count and lot counts. The one-off validation
   against all 311 zips was completed before the result.
9. **Tests use a tracked SQL fixture.** The gitignored SQLite database cannot be
   used in CI. The fixture contains only the 40 real stories and 84 constituent
   rows used by the report.

### Known limitations

1. Two observations cannot support a strategy claim.
2. The hit rate equals the baseline exactly.
3. Net edge is negative after the documented daily cost proxy.
4. The lexicon classifier is crude and was not tuned.
5. No real full-session forward test has been claimed.
6. SENSEX has no performance claim.

### Exact next step

Stop before intraday data purchase and Stage 9. If the user later supplies more
stored news history, rerun the same ungated code on that larger input and label
it as a separate result. No tuning is allowed on the headline result.

---

## Stage 8 extension — blocked, no new result

**Status: BLOCKED on 2026-12-05 00:17:41 IST (2026-12-04T18:47:41Z).** The
extension prompt says a larger verified stored-news set was supplied, with a
named source and UTC bounds, but it gives no path, file name, source name or
UTC bounds. No such source was found. No extension validation file, new report
id, replay or tuning was produced. The headline report
`57388a269cae9ded16be51564b823685b0f2167e946a6cab03d1b84884562bfc` remains
unchanged, and the original STOP conclusion is not softened.

### Second input attempt, 2026-12-05 00:35:06 IST

The next extension prompt did not supply a real source. All three required
fields were literal placeholders:

```text
Supplied news source: [ABSOLUTE PATH OR DATASET NAME]
Named source: [OFFICIAL VENDOR OR EXPORT NAME]
UTC bounds: [START UTC] to [END UTC]
```

Exact checks:

```text
literal_source_path C:\Users\gurus\OneDrive\Documents\HKUST\News Sentiment Trading Bot\[ABSOLUTE PATH OR DATASET NAME]
literal_source_exists False
literal_source_is_file False
start parse_error ValueError Invalid isoformat string: '[START UTC]'
end parse_error ValueError Invalid isoformat string: '[END UTC]'
```

The placeholder path does not exist, the source name is not an official vendor
or export name, and the bounds are not ISO UTC instants. Converting these
strings into a dataset would invent facts. The gate therefore stopped before
validation evidence, a new report id, a replay or any tuning. No original file
was overwritten.

The code identity gate was rerun:

```text
git -C "C:/Users/gurus/OneDrive/Documents/HKUST/News Sentiment Trading Bot" diff --exit-code 8492351 -- src/app/backtest.py scripts/backtest_runner.py
diff_exit=0
```

The full suite and lint were rerun with the project virtual environment:

```text
"C:/Users/gurus/.venvs/lseg-trader/Scripts/python.exe" -m pytest -q --basetemp="C:/Users/gurus/OneDrive/Documents/HKUST/News Sentiment Trading Bot/.pytest-tmp-placeholder-20261205T0035IST" "C:/Users/gurus/OneDrive/Documents/HKUST/News Sentiment Trading Bot/tests"
241 passed, 6 warnings in 39.68s
"C:/Users/gurus/.venvs/lseg-trader/Scripts/python.exe" -m ruff check "C:/Users/gurus/OneDrive/Documents/HKUST/News Sentiment Trading Bot"
All checks passed!
```

CI is green on commit `71dbf5167ef3d05067242b920e65f2235165a782`:
https://github.com/Gurusharan-Fintech/News-Sentiment-Trading-Bot/actions/runs/47405285915
No extension result was produced.

### LSEG archive ordering blocker, 2026-12-05 00:56:26 IST

The LSEG Desktop session opened and a real news call was made. Exact session
evidence:

```text
gate_start_utc 2026-12-04T19:25:33.150133+00:00
session_state DesktopSession
		name = workspace
		connection = DesktopConnection
		stream_auto_reconnection = True
		handshake_url = http://localhost:9000/api/handshake
		state = OpenState.Opened
		session_id = 0
		logger_name = sessions.desktop.workspace.0
```

The required call used the documented query, a 2025-09-01 archive window,
`count=10` for the gate and `order_by="oldToNew"`. It failed:

```text
lseg.data._errors.LDError: Error code 400 | Old-to-New sort order is not allowed for archive headlines. Use another sort order instead.
```

Three follow-up calls isolated the problem without changing the fetch method:

```text
recent_oldToNew ok shape (10, 3) index_tz None
recent_oldToNew bounds 2026-12-01T00:13:51 to 2026-12-01T02:18:38
archive_newToOld ok shape (10, 3) index_tz None
archive_newToOld bounds 2025-09-01T22:43:51.309000 to 2025-09-01T23:56:19.614000
archive_default ok shape (10, 3) index_tz None
archive_default bounds 2025-09-01T22:43:51.309000 to 2025-09-01T23:56:19.614000
```

Vendor indexes are tz-naive and were to be localised as UTC at the boundary.
They were not written to a CSV because the fetch method required by the task
cannot cover the archive window. `newToOld` returns archive rows, but silently
substituting it would change the paging contract and is not allowed without a
new instruction. This also means `rules.md` 3.3 needs a correction: `oldToNew`
works for the recent window tested here, but not for the archive window
requested in this extension.

No `data/news/lseg_reuters_15m.csv`, manifest, extension database, extension
validation file or new report was created. The original files were untouched.

The code identity gate was rerun:

```text
git -C "C:/Users/gurus/OneDrive/Documents/HKUST/News Sentiment Trading Bot" diff --exit-code 8492351 -- src/app/backtest.py scripts/backtest_runner.py
diff_exit=0
```

The full suite and lint were rerun with the project virtual environment:

```text
"C:/Users/gurus/.venvs/lseg-trader/Scripts/python.exe" -m pytest -q --basetemp="C:/Users/gurus/OneDrive/Documents/HKUST/News Sentiment Trading Bot/.pytest-tmp-lseg-archive-20261205T0056IST" "C:/Users/gurus/OneDrive/Documents/HKUST/News Sentiment Trading Bot/tests"
241 passed, 6 warnings in 17.21s
"C:/Users/gurus/.venvs/lseg-trader/Scripts/python.exe" -m ruff check "C:/Users/gurus/OneDrive/Documents/HKUST/News Sentiment Trading Bot"
All checks passed!
```

CI is green on commit `b42c64fbed5b20a0108fcdf61363a6ef9941df08`:
https://github.com/Gurusharan-Fintech/News-Sentiment-Trading-Bot/actions/runs/47409207334
No news export, extension database, validation or result was produced.

### Code identity gate, passed

Command:

```text
git -C "C:/Users/gurus/OneDrive/Documents/HKUST/News Sentiment Trading Bot" diff --exit-code 8492351 -- src/app/backtest.py scripts/backtest_runner.py
```

Output:

```text
diff_exit=0
```

`git status --short --branch` returned `## main...origin/main` with no tracked
or untracked changes. `git rev-parse HEAD` returned
`ddb6d22779db24ba2fae8dcaf4323f1cf2c8fbcc`. There is no code defect to report
and no reason to edit Stage 8 code.

### Larger stored-news source, not found

The current database was queried directly. Exact evidence:

```text
db_exists True bytes 11632640
news_rows 846
bounds 2026-12-01T10:00:05.991000+00:00 to 2026-12-04T03:27:37.830000+00:00
dates 2026-12-01: 270, 2026-12-02: 279, 2026-12-03: 272, 2026-12-04: 25
story_meta 846
routing nifty 75/75, banknifty 5/5, finnifty 6/6, sensex 14/14
```

These are exactly the rows used for the original headline result, not a larger
set. The earlier orphan row remains absent.

File checks:

- `data/**/*` showed only `.gitkeep` files, `data/bhavcopy/manifest.csv`,
  `data/bhavcopy/manifest_summary.json` and
  `data/backtest/lseg_index_prices.csv` among tracked files.
- `reports/*` showed only `data_validation_stage1.json`,
  `data_validation_stage1.md`, `backtest_stage1.json` and
  `backtest_stage1.md`.
- A filesystem walk of the project, excluding `.git`, `.venv`, caches and the
  gitignored bhavcopy zips, found no added news, story, headline, input or seed
  file.
- The WorkBuddy workspace `C:\Users\gurus\WorkBuddy AI\2026-12-03-08-41-02`
  contained only `.ruff_cache` files and
  `.workbuddy-ai/memory/2026-12-03.md`. No attached data file was present.
- The extension prompt itself was checked in the session transcript. It states
  the precondition but supplies no path or source name.

Because the source cannot be identified or verified, adding rows would mean
inventing news or substituting live vendor history. Both are prohibited. This
gate stops before validation evidence or a result is written.

### Verification run while blocked

No runner or report command was run, because it would overwrite the headline
report or produce a result from the old two-pair input.

The full test suite and lint were run to confirm the unchanged code is still
green:

```text
"C:/Users/gurus/.venvs/lseg-trader/Scripts/python.exe" -m pytest -q --basetemp="C:/Users/gurus/OneDrive/Documents/HKUST/News Sentiment Trading Bot/.pytest-tmp-extension-20261205T1845Z" "C:/Users/gurus/OneDrive/Documents/HKUST/News Sentiment Trading Bot/tests"
241 passed, 6 warnings in 17.37s
"C:/Users/gurus/.venvs/lseg-trader/Scripts/python.exe" -m ruff check "C:/Users/gurus/OneDrive/Documents/HKUST/News Sentiment Trading Bot"
All checks passed!
```

Two environment errors were recorded, not treated as code failures. The first
pytest attempt used the existing `.pytest-tmp` directory and the WorkBuddy
safe-delete guard stopped pytest from clearing 503 files with
`SAFE_DELETE_BULK_CONFIRM_REQUIRED`. A fresh basetemp directory was used and
the suite passed. The ignore rule was widened from `.pytest-tmp/` to
`.pytest-tmp*/` so generated scratch directories stay untracked without a bulk
delete. The first Ruff attempt used the WorkBuddy Python and returned
`No module named ruff`; the project virtual environment has Ruff and passed.

CI is green on commit `9dc26039cb68741303bd8ce81814d533a9bd53b0`:
https://github.com/Gurusharan-Fintech/News-Sentiment-Trading-Bot/actions/runs/47402364998
The run contains only the state update and the scratch-directory ignore rule.
No extension result was produced.

### Exact next step

Get a new instruction on the LSEG archive fetch method. `oldToNew` is rejected
for the requested archive window, and `newToOld` is a different paging contract.
Once an approved method or a real vendor export is supplied, validate those
rows first, confirm the code identity gate again, then produce a separate
labelled report with a new report id. Do not touch the original validation or
report files. Do not buy intraday data, start Stage 9, tune the classifier,
activate trading or claim a live session.

---

## Findings that change later stages

| # | Finding | Consequence |
|---|---|---|
| 1 | ~~The `count` argument is unreliable.~~ **Withdrawn — false.** See the correction above. `count` is honoured exactly; a dated window simply returns what it contains. | Cursor paging stays, for termination and coverage reasons, not because count is ignored. |
| 2 | **The news index is tz-naive but the values are UTC.** | Any comparison with an aware bound raises. Localise at the boundary. |
| 3 | **Fundamental columns are display names**, not mnemonics: `P/E (Daily Time Series Ratio)`, `Company Common Name`. | Match by prefix, not by the field name. |
| 4 | **`open_session()` can return while the link is dead.** | Only a data call proves a session. `health_check` is the gate, not `open()`. |
| 5 | Source codes are `NS:RTRS`, not `RTRS`. | Share calculations must match on suffix. |
| 6 | **A repetition attached to a logon trigger does not repeat.** It fired once and stopped. | A repeating schedule needs a separate time trigger with an indefinite repetition. Measured, not assumed. |
| 7 | **The first `get_data` after opening takes ~6 s**, later calls 0.7-2.7 s. | A 5 s health timeout false-negatives on the first probe. `open()` warms the connection. |
| 8 | **A forced Workspace kill costs a manual sign-in.** The client will not restart from a script. | Never kill Workspace casually. Record it before any deliberate outage test. |
| 9 | **`TR.PermID` does not exist; `symbol_conversion` `OA_PERM_ID` does.** 10-digit IssuerOAPermIDs match news `P:` codes, 11-digit `discovery.search` PermIDs do not. | Entity identity comes from `symbol_conversion`. Never compare identifier families without checking they are the same one. |
| 10 | **Cursor paging overlaps at page boundaries.** 52 duplicate rows in one 17-hour window. | Collapse by story id before anything is scored, or a duplicate is scored and routed twice. |
| 11 | **The vendor's historical window is not stable.** Three identical requests returned 283, 284, 283 stories. | Byte-identical reports require replay from stored rows. Live runs will differ by a story or two. |
| 12 | **A speculative health probe is worse than no probe.** 28 false failures in one hour produced 54 reconnect attempts, 26 of them failed. | Health is typed. SLOW never reconnects; only CLOSED does. The probe has its own 12 s budget and one re-probe. |
| 13 | **A fixed time cannot be proven by waiting for it.** No `premarket.*` event existed in `session.log` because the code landed after 09:00. | `--report-at HH:MM` proves the timer, including the late start, without moving the calendar. |
| 14 | **A one-story index reads as maximum conviction.** `sum(d*c*w)/sum(w)*100` is always +/-100 or 0 at n=1. | Report `story_count` and `thin_evidence`; do not change the formula. Stage 5 must respect the flag. |
| 15 | **The LSEG expired-options article is not a data route for this project.** It reconstructs OPRA US monthly third-Friday RICs and validates them with daily `get_historical_price_summaries` calls. It does not cover Indian weekly/monthly index options, and the notebook's datasets are processed US strategy spreadsheets. | No change to Stage 5 or Stage 8. LSEG stays news and prices; NSE bhavcopy stays daily options; intraday history is cached forward. Full note in `docs/MARKET-DATA.md` 3.5. |
| 16 | **`created_at` is evidence, not cache content.** Including it in `canonical_json(inputs)` makes every downstream hop a cache miss because each contract carries a new UTC instant. | Stage 5 strips `created_at` recursively before hashing. Replay keys stay stable. |
| 17 | **A dry-run execution report cannot prove flatness.** `filled_qty=0` and `broker_order_id=NONE` are deliberately not positions. | Recovery uses the open-session rows and an explicit `mark_flat()` gate. A real broker adapter must add position reconciliation later. |
| 18 | **A content-addressed order id can collide across sessions.** Cache hits reuse the same decision content, so a globally unique intercepted id built only from content is silently skipped on the next run. | Stage 6 intercepted ids include `session_id`. Execution ids remain Stage 5 content ids and are not evidence of a broker order. |
| 19 | **A single story cannot reach central.** Stage 5's thin-evidence gate requires five stories before a decision can propose. | Stage 6 fixtures supply five stories per index to exercise collapse, conflict and ledger paths. |
| 20 | **Real stored Reuters stories have exact PermIDs but usually no signal event code.** The event families used for drivers are absent from the 2026-12-03 stored NIFTY routes. | Driver keys end in `NONE` for those stories. This is honest exactness, not a guessed event label. |
| 21 | **A thin cluster must stop before proposal calculation.** Stage 5 still emits a zero-lot `TradeProposal` when Decision fails. | Stage 7A records `NiftyThinEvidence` and returns before Risk and Decision for NIFTY. |
| 22 | **A real 20-second LSEG poll can return no routed story.** Two verification polls returned raw=1 and raw=0 Reuters rows, neither routing to NIFTY. | `nifty_news_smoke` records `no_story` with UTC bounds. The smoke test proves the boundary ran, not that a story was invented. |
| 23 | **A no-trade `TradeProposal` is still a stored contract.** Skipping its explanation makes `--explain` look broken and loses stale/RSI/Main Index/Central reasons. | Every NIFTY proposal is explained, including `NONE / lots=0`. Zero-lot proposals follow Main Index and Central for reason codes; no execution is produced. |
| 24 | **A deterministic session id can be shared by different index runners.** NIFTY and BANKNIFTY self-tests used the same frozen clock and config hash, so their evidence mixed in one session. | Each later index group gets an explicit index-scoped session id. NIFTY keeps the Stage 7A id unchanged. |
| 25 | **A recorded expiry can differ from the monthly rule.** FINNIFTY 25 Jan 2027 is a Monday, while the recorded rule is last Tuesday. No general holiday rule exists in the repo. | The FINNIFTY adapter uses last Tuesday only when it matches a recorded date and raises for the holiday-shifted month instead of guessing. |
| 26 | **LSEG discovery PermID is not the news PermID.** `discovery.search` returns an instrument PermID, while news `P:` codes are 10-digit IssuerOAPermIDs from `symbol_conversion`. | SENSEX static constituents record both. Routing uses the OA PermID only. |

---

## Outstanding

### Immediate

Stages 3, 4, 5, 6, 7A, 7B, 7C and 7D are complete. Stage 8 stage one is complete locally with a STOP conclusion. Stage 5 CI is green on
`56f7f36084a9a675f9cda2a016f13abad2195947`, run
https://github.com/Gurusharan-Fintech/News-Sentiment-Trading-Bot/actions/runs/47076834773
Stage 6 CI is green on `04f28f21071bfaf9aa2c2567d08bf528b1d5887d`, run
https://github.com/Gurusharan-Fintech/News-Sentiment-Trading-Bot/actions/runs/47081723150
Stage 7A CI is green on `27f0704eb7c63efe9aaa17bcd7429042de42a710`, run
https://github.com/Gurusharan-Fintech/News-Sentiment-Trading-Bot/actions/runs/47090433344
The Stage 7A correction CI is green on `e2f61ae3a0c8b00f81314344a4e2da09c97e9ce2`, run
https://github.com/Gurusharan-Fintech/News-Sentiment-Trading-Bot/actions/runs/47202725241
Stage 7B CI is green on `bd7909df4e38157ae091a34e0d422db63abac196`, run
https://github.com/Gurusharan-Fintech/News-Sentiment-Trading-Bot/actions/runs/47207855979
Stage 7C CI is green on `6d4849f3da61606be9c0b3a7e1069d4e7f568456`, run
https://github.com/Gurusharan-Fintech/News-Sentiment-Trading-Bot/actions/runs/47211567530
Stage 7D CI is green on `1dfd46f5f692b8f79836b13b73da2d5236a4cbdd`, run
https://github.com/Gurusharan-Fintech/News-Sentiment-Trading-Bot/actions/runs/47381039094
Stage 8 CI is green on `8492351e4838214625aba756634634dd2303e75a`, run
https://github.com/Gurusharan-Fintech/News-Sentiment-Trading-Bot/actions/runs/47397199165
Stage 8 extension state-only CI is green on
`9dc26039cb68741303bd8ce81814d533a9bd53b0`, run
https://github.com/Gurusharan-Fintech/News-Sentiment-Trading-Bot/actions/runs/47402364998
The live 09:00 firing on 2026-12-04 is already recorded in the Stage 8 gate
retry section above, with `premarket.armed override=false` and
`premarket.written` for trade date 2026-12-04. It is a confirmation to observe,
not a blocker. This stale check line is closed.

### Stage 8, complete with STOP

The data gate passed with restored LSEG Desktop and 311 verified bhavcopy files.
The stage-one result is hit rate 0.5, Wilson 95 percent interval 0.094531 to
0.905469, baseline 0.5 and net edge -1.343626 percent. No Stage 9 work.

### Stage 8 extension, complete with STOP

The corrected metadata build completed with 67 PermID queries at 250 headlines
each. The labelled report id is
`78989b3aa5ea179a08280d40090cf53df1d28cbe2ae250eb173f88008f864bc3`, with hit
rate 0.285714 and net edge -1.527676 percent. The Wilson interval includes the
baseline, so the gate is STOP. Stage 8 code is byte-identical to `8492351`,
tests are green and Ruff is clean. The original STOP result stands.

### Awaiting user decision, unchanged

1. Dhan sandbox starting balance: query `GET /fundlimit` with a sandbox token.
2. Shadow agent logging depth: full proposals, or counts only?
3. ~~Stage 8 extension archive fetch method.~~ Closed. The user approved
   `newToOld` backward paging and the archive fetch succeeded. The remaining
   blocker is LSEG Desktop availability during the PermID metadata query run.

### Blocked, unchanged

| Item | Blocked by |
|---|---|
| MegaBull integration | No API documentation, key rejected. Parked by user. |
| SENSEX LSEG constituents | `NotEntitled PE(9223)` on `0#.BSESN`. Static BSE factsheet list is verified, so this no longer blocks shadow evidence. |
| Intraday options backtest | No historical source. Record forward from Stage 5. |

---

## Last successful test

**2026-12-05, 03:38 IST.** The project virtual environment ran
`python -m pytest -q --basetemp=.pytest-tmp-stage8-extension-corrected-20261205T0603 tests`:
249 passed, 6 warnings in 22.58s. The same environment ran
`python -m ruff check .` and reported `All checks passed!`. The extension
`--report` and `--replay` were each run twice and were byte-identical through
`scripts/run_stage8_extension.py`. The original Stage 8 report was not
overwritten. CI URL is recorded in the Stage 8 extension correction section.

---

## Stage 8 extension — approved archive fetch succeeded, metadata build blocked by session

**Status on 2026-12-04T21:18:09Z: no new report.** The original STOP result is
unchanged. The approved `newToOld` archive contract is now in force. No Stage 9,
broker, live order, LLM provider or intraday backtest work was done.

### Approved fetch and verification

The LSEG handshake was retried at the user's request and opened:

```text
start_utc 2026-12-04T21:04:44.046563+00:00
session_state_open True
state = OpenState.Opened
end_utc 2026-12-04T21:04:52.734423+00:00
```

The PermID query the builder depends on was verified with a real data call:

```text
start_utc 2026-12-04T21:05:16.852958+00:00
query (P:4295873232) AND source:RTRS
shape (10, 3)
columns ['headline', 'storyId', 'sourceCode']
index_tz None
index_min 2026-11-27 05:05:29
index_max 2026-12-04 09:51:06.223000
end_utc 2026-12-04T21:05:26.808133+00:00
```

`scripts/fetch_news_archive.py` produced `data/news/lseg_reuters_archive.csv`
with 19 pages, 44,543 raw rows and 38,092 unique Reuters story ids. The CSV is
gitignored. The tracked manifest records the query, bounds, counts and SHA256
`82ab7400aa19198000880485fa33c126388d333a1e631013b5546b0e68a5f259`.
`rules.md` 3.3 and `docs/LSEG-SYNTAX.md` now distinguish recent `oldToNew`
windows from archive `newToOld` windows.

### Metadata builder blocker

`scripts/build_stage8_extension_db.py` was rewritten to derive metadata from
constituent PermID query membership, because one `Definition` call per story
timed out and exceeded the documented call budget. The first live build loaded
news into the separate database, then failed during the 67 PermID queries:

```text
An error occurred while requesting URL('http://localhost:9000/api/rdp/data/news/v1/headlines?query=%28P%3A4295873131%29+AND+source%3ARTRS&limit=100&dateFrom=2026-09-01T00%3A00%3A00%2B00%3A00&dateTo=2026-09-07T06%3A32%3A57%2B00%3A00&sort=newToOld').
ReadTimeout('timed out')
httpx.ReadTimeout: timed out
```

A follow-up handshake at `2026-12-04T21:16:12.919158+00:00` failed with the same
`localhost:9000` `ReadTimeout` and a refused `localhost:9060` connection.
Workspace processes were running and responding, but the API was not reachable.
No extension validation, report id, replay or labelled result was produced.

The builder now writes `data/stage8_extension/permid_query_evidence.json` after
each completed PermID, retries each transient vendor failure up to three times,
and supports `--resume` to skip completed queries. The first failed run had no
partial evidence, so a clean rerun is required.

### Verification after the refactor

```text
git -C "C:/Users/gurus/OneDrive/Documents/HKUST/News Sentiment Trading Bot" diff --exit-code 8492351 -- src/app/backtest.py scripts/backtest_runner.py
diff_exit=0

"C:/Users/gurus/.venvs/lseg-trader/Scripts/python.exe" -m ruff check "C:/Users/gurus/OneDrive/Documents/HKUST/News Sentiment Trading Bot"
All checks passed!

"C:/Users/gurus/.venvs/lseg-trader/Scripts/python.exe" -m pytest -q --basetemp="C:/Users/gurus/OneDrive/Documents/HKUST/News Sentiment Trading Bot/.pytest-tmp-extension-resume-final-20261205T0522" "C:/Users/gurus/OneDrive/Documents/HKUST/News Sentiment Trading Bot/tests"
248 passed, 6 warnings in 54.93s
```

The six warnings are the recorded NumPy `Timedelta` deprecation warnings in
existing Stage 4 tests. No new warning was introduced.

CI is green on commit `1377afd2ecb75422a71b004a220b9db81f5b3f85`, run
https://github.com/Gurusharan-Fintech/News-Sentiment-Trading-Bot/actions/runs/47427804644
No extension report was claimed in that commit.

## Stage 8 extension correction — completed with STOP

**Status on 2026-12-04T22:08:37Z: locally complete, second STOP result.** The
original two-pair STOP result was not overwritten or softened. No Stage 9,
broker, live order, LLM provider, intraday backtest or trading activation was
done.

### LSEG gate

```text
start_utc 2026-12-04T21:57:53.622119+00:00
session_state state = OpenState.Opened
endpoint lseg.data.get_data(.NSEI, TR.PriceClose)
get_data_shape (1, 2)
get_data_columns ['Instrument', 'Price Close']
get_data_first_value ['.NSEI', np.float64(25698.9)]
end_utc 2026-12-04T21:58:06.201237+00:00
```

### Archive hash correction

The archive was not refetched. The existing CSV was hashed from its exact bytes.
`data/news/lseg_reuters_archive_manifest.json` now records both fields:

```text
canonical_csv_sha256 82ab7400aa19198000880485fa33c126388d333a1e631013b5546b0e68a5f259
raw_file_sha256 a9e216fa38a31fa742ef7ab5bded9be25bad991ddb0c0afa8acf4f247b48a69f
csv_bytes 6437761
rows 38092
```

`scripts/fetch_news_archive.py` now writes both fields on future fetches. The
test checks the canonical content hash, the raw byte hash and that they differ
on the written CSV.

### Metadata build

The builder used `--permid-count 250` as the new default instead of the archive
manifest count of 2500. It reopened and rechecked the Desktop session before
each vendor retry and recorded the real session state in the query evidence.
The completed run produced:

```text
news_items_rows 38092
story_meta_rows 4868
index_routing_rows 9171
permid_query_calls 67
permid_request_count 250
permid_prefilter_story_ids 4868
metadata_definition_calls 0
metadata_cache_hits 91
dedupe_survivors 4713
dedupe_suppressions 155
validation reports/data_validation_stage8_extension.json
```

Routing rows by index were nifty 4421, banknifty 737, finnifty 885 and sensex
3128. SENSEX routing is evidence only and has no performance claim.

Look-ahead lag, in seconds after publication:

| Index | Routed stories | Metadata min | Metadata max | Routing min | Routing max |
|---|---:|---:|---:|---:|---:|
| nifty | 4421 | 20306.94 | 8197946.329 | 20384.339 | 8198014.93 |
| banknifty | 737 | 44089.466 | 8185126.281 | 44154.127 | 8185211.14 |
| finnifty | 885 | 44089.466 | 8190245.934 | 44154.127 | 8190292.931 |
| sensex | 3128 | 20306.94 | 8197946.329 | 20384.339 | 8198014.931 |

These lags are large because PermID query membership was resolved after the
archive window, not at publication time. They are recorded as post-publication
enrichment, not treated as signal-time knowledge.

### Labelled report

`scripts/run_stage8_extension.py` ran the unchanged Stage 8 code in an isolated
root. Exact result:

```text
report_id 78989b3aa5ea179a08280d40090cf53df1d28cbe2ae250eb173f88008f864bc3
sample_size 42
hits 12
hit_rate 0.285714
wilson_95 0.171670 0.435672
baseline 0.571429
gross_edge_pct 0.058038
cost_pct 1.585714
net_edge_pct -1.527676
cost_share 27.321996
report_twice_byte_identical True
replay_twice_byte_identical True
```

The new report id is different from the original headline report id
`57388a269cae9ded16be51564b823685b0f2167e946a6cab03d1b84884562bfc`.

**Gate conclusion: STOP.** The Wilson interval includes the majority-class
baseline of 0.571429 and net edge is negative. No intraday data purchase and no
Stage 9 work.

### Exact deviations

1. Archive fetch uses `newToOld` with backward cursor paging. `oldToNew` is
   rejected for archive headlines.
2. Metadata comes from verified constituent PermID query membership, not one
   `Definition` call per story. Per-story calls timed out and would exceed the
   documented 10,000-call daily budget.
3. Only `P:` codes are guaranteed by PermID query membership. Genuine cached
   subject codes from the original database are merged where available. No
   other code is invented.
4. Fetch reliability deviation: each PermID query requests 250 headlines
   instead of 2500, and a vendor retry reopens and rechecks the LSEG session.
   This changes fetch reliability only, not Stage 7 or Stage 8 decision logic.
5. The news CSV is gitignored. The tracked manifest carries the query, bounds,
   counts, `canonical_csv_sha256` and `raw_file_sha256`.

### Verification

```text
git -C "C:/Users/gurus/OneDrive/Documents/HKUST/News Sentiment Trading Bot" diff --exit-code 8492351 -- src/app/backtest.py scripts/backtest_runner.py
diff_exit=0

"C:/Users/gurus/.venvs/lseg-trader/Scripts/python.exe" -m ruff check "C:/Users/gurus/OneDrive/Documents/HKUST/News Sentiment Trading Bot"
All checks passed!

"C:/Users/gurus/.venvs/lseg-trader/Scripts/python.exe" -m pytest -q --basetemp="C:/Users/gurus/OneDrive/Documents/HKUST/News Sentiment Trading Bot/.pytest-tmp-stage8-extension-corrected-20261205T0603" "C:/Users/gurus/OneDrive/Documents/HKUST/News Sentiment Trading Bot/tests"
249 passed, 6 warnings in 22.58s
```

The six warnings are existing NumPy `Timedelta` deprecation warnings in Stage 4
tests. No new warning was introduced.

CI is green on commit `91caa42535cfc4bcee6742ed85efe1aa8e6fec2e`, run
https://github.com/Gurusharan-Fintech/News-Sentiment-Trading-Bot/actions/runs/47436090846
The news CSV, extension database, query evidence and runner roots were not
committed.

---

## LSEG session stability fix — one owner, one handshake, clean close

**Status on 2026-12-05T17:39:22Z: reliability fix complete locally.** This does
not change Stage 7 or Stage 8 decision logic. Both STOP reports remain visible
and unchanged: the original report
`57388a269cae9ded16be51564b823685b0f2167e946a6cab03d1b84884562bfc` and the
extension report `78989b3aa5ea179a08280d40090cf53df1d28cbe2ae250eb173f88008f864bc3`.

### Evidence recorded

1. Supplied session inspection: the handshake token `exp` is 14 days after
   `iat`. Short token expiry is not the cause of the repeated timeouts.
2. Supplied 120-second idle test: a real data call still returned data and the
   session stayed `OpenState.Opened`.
3. Supplied live-runner observation: the runner stayed healthy for over 36
   minutes with 33-second health polls.
4. Supplied and reproduced failure pattern: archive scripts called
   `ld.open_session()` without `close_session()`, leaving stale `CLOSE_WAIT`
   sockets from exited Python processes. A forced stop of the first host in
   this fix killed it before its signal handler ran; the log had one `open`
   event and no `close`. An explicit `--shutdown` control was added after that
   observation.
5. Verified from installed `lseg-data` 2.1.1 code: `_config_defaults.py` sets
   `http.request-timeout` to 20 seconds by default, while the old
   `LsegSession._probe` gave up at 12 seconds and abandoned the daemon thread.
   `app/session.py` now calls the vendor directly and relies on the configured
   60-second library timeout.

### Exact changed files

```text
lseg-data.config.json
scripts/lseg_session_host.py
scripts/lseg_client.py
src/app/session.py
scripts/fetch_news_archive.py
scripts/build_stage8_extension_db.py
docs/LSEG-SYNTAX.md
rules.md
tests/test_lseg_session_host.py
tests/test_lseg_client.py
tests/test_session.py
tests/test_build_stage8_extension_db.py
tests/test_fetch_news_archive.py
PROJECT_STATE.md
```

`lseg-data.config.json` contains no credential. It sets
`http.request-timeout` to 60 and file logging to `logs/lseg-data-lib.log`.
The host verifies the config through the library: timeout `60`,
`log_file_enabled True`, `log_file_name logs/lseg-data-lib.log`.

### Design

`scripts/lseg_session_host.py --serve` is the only process that opens a Desktop
session. It verifies with one real `.NSEI` `TR.PriceClose` call, serves
whitelisted calls on `127.0.0.1:9001`, logs to
`logs/lseg_session_host.jsonl`, runs a 30-second health call, and closes the
session on SIGINT, SIGTERM, `--shutdown` and normal exit. The vendor whitelist
is only `get_headlines`, `get_data`, `get_historical_price_summaries` and
`discovery.search`; `shutdown` is a host control, not a vendor call.

`scripts/lseg_client.py` never opens a session. It provides `--health`,
`--request METHOD` and `--shutdown`. If the host is absent it fails with:
`Start the one LSEG session host with: python scripts/lseg_session_host.py --serve`.

`fetch_news_archive.py` and `build_stage8_extension_db.py` now check host health
first and send every vendor call through the client. Their retry path rechecks
host health and never opens another session. Source checks confirm neither job
script contains `open_session`.

### Live single-host proof

First host start:

```text
open event 2026-12-05T17:30:33.128087+00:00
state state = OpenState.Opened
five health responses 17:30:56Z, 17:31:00Z, 17:31:03Z, 17:31:07Z, 17:31:10Z
host event totals open=1, request=7, health=2, error=0
real client call utc 2026-12-05T17:31:30.967081+00:00
shape (1, 2), columns ['Instrument', 'Price Close'], value ['.NSEI', 25698.9]
```

Second host start, after adding the explicit shutdown control:

```text
health 2026-12-05T17:35:16.232055+00:00 -> OpenState.Opened
shutdown 2026-12-05T17:35:20.913879+00:00 -> {"ok": true, "shutdown": true}
close event 2026-12-05T17:35:21.246769+00:00
```

Final socket check showed `127.0.0.1:9000 LISTENING` for Workspace and only
`TIME_WAIT` rows on ports 9000 and 9001. There was no `CLOSE_WAIT` socket.

### Verification

```text
"C:/Users/gurus/.venvs/lseg-trader/Scripts/python.exe" -m ruff check "C:/Users/gurus/OneDrive/Documents/HKUST/News Sentiment Trading Bot"
All checks passed!

"C:/Users/gurus/.venvs/lseg-trader/Scripts/python.exe" -m pytest -q --basetemp="C:/Users/gurus/OneDrive/Documents/HKUST/News Sentiment Trading Bot/.pytest-tmp-lseg-stability-final-20261206T0138" "C:/Users/gurus/OneDrive/Documents/HKUST/News Sentiment Trading Bot/tests"
264 passed, 6 warnings in 157.43s

git -C "C:/Users/gurus/OneDrive/Documents/HKUST/News Sentiment Trading Bot" diff --exit-code bc6da94 -- reports/backtest_stage1.json reports/backtest_stage1.md reports/data_validation_stage1.json reports/backtest_stage1_extension.json reports/backtest_stage1_extension.md reports/data_validation_stage8_extension.json src/app/backtest.py scripts/backtest_runner.py
stage_files_diff_exit=0
```

The six warnings are existing NumPy `Timedelta` deprecation warnings in Stage 4
tests. No new warning was introduced.

CI is green on commit `1409f80e65ec444bad33d06384942e372bd4c8e5`, run
https://github.com/Gurusharan-Fintech/News-Sentiment-Trading-Bot/actions/runs/47549253510
The session log, library log, news CSV, bhavcopy zips and extension database
were not committed.

### Known limitation

A genuine Workspace outage still needs the user to restart Workspace. No script
may kill or restart it, and no client may start a second fallback session.

---

## Stage 8 additional evidence — earlier archive, separate label

**Status on 2026-12-05T18:59:23Z: third labelled result complete locally with
STOP.** No Stage 9, broker, live order, LLM provider, intraday backtest or
tuning was done. All three STOP results remain visible:

1. Original: `57388a269cae9ded16be51564b823685b0f2167e946a6cab03d1b84884562bfc`
2. Extension: `78989b3aa5ea179a08280d40090cf53df1d28cbe2ae250eb173f88008f864bc3`
3. Earlier: `7ff6ccf73e19d9198a0adbcc08872b95600184d4c39d3a59b138a779567c99cf`

### Exact commands

```text
python scripts/lseg_session_host.py --serve
python scripts/lseg_client.py --health

python scripts/fetch_news_archive.py --start 2025-09-01T00:00:00Z --end 2026-09-01T00:00:00Z --count 250 --max-pages 2000 --output data/news/lseg_reuters_archive_2025_09_2026_08.csv --manifest data/news/lseg_reuters_archive_2025_09_2026_08_manifest.json

python scripts/build_stage8_extension_db.py --archive data/news/lseg_reuters_archive_2025_09_2026_08.csv --manifest data/news/lseg_reuters_archive_2025_09_2026_08_manifest.json --database data/stage8_extension_earlier/sentiment.db --lags data/stage8_extension_earlier/lookahead_lag.json --query-evidence data/stage8_extension_earlier/permid_query_evidence.json --validation reports/data_validation_stage8_extension_earlier.json --permid-count 250

python scripts/build_stage8_extension_db.py --archive data/news/lseg_reuters_archive_2025_09_2026_08.csv --manifest data/news/lseg_reuters_archive_2025_09_2026_08_manifest.json --database data/stage8_extension_earlier/sentiment.db --lags data/stage8_extension_earlier/lookahead_lag.json --query-evidence data/stage8_extension_earlier/permid_query_evidence.json --validation reports/data_validation_stage8_extension_earlier.json --permid-count 250 --resume

python scripts/run_stage8_extension.py --database data/stage8_extension_earlier/sentiment.db --validation reports/data_validation_stage8_extension_earlier.json --report-json reports/backtest_stage1_earlier.json --report-md reports/backtest_stage1_earlier.md --evidence data/stage8_extension_earlier/report_run_evidence.json

python scripts/lseg_client.py --shutdown
```

The second build command is the resumed run after a relative-path validation
error. It reused the 67 completed PermID queries and did not make a second set
of vendor metadata queries.

### Earlier archive

```text
query (G:5B) AND source:RTRS
start_utc 2025-09-01T00:00:00+00:00
end_utc 2026-09-01T00:00:00+00:00
order_by newToOld
count 250
max_pages 2000
page_count 625
raw_row_count 155773
rows_after_timestamp_dedupe 155708
rows_after_story_id_dedupe 132691
unique_story_ids 132691
coverage_complete true
capped false
first_published_at_utc 2025-09-01T00:01:04.838000+00:00
last_published_at_utc 2026-08-31T23:49:57+00:00
canonical_csv_sha256 fb36fc3f91dd1a8073c589880e8f89da1dc57035119c45ddc9ca9950600a333f
raw_file_sha256 047f325fb8ab172d2e7a5b4a5bce9f3e9b38abf3e0d44912ccabd7b3c4537a32
```

The CSV is gitignored. The manifest is tracked. No row from the 2026-09 to
2026-12 archive was reused. The bounds are adjacent, not overlapping.

### Earlier database and validation

```text
news_items_rows 132691
story_meta_rows 17927
index_routing_rows 32713
permid_query_calls 67
permid_request_count 250
permid_prefilter_story_ids 17927
metadata_definition_calls 0
metadata_cache_hits 0
dedupe_survivors 17370
dedupe_suppressions 557
label live_lseg_archive_2025_09_01_to_2026_09_01
```

Original extension DB hash before and after:
`366a2a51bd4381a6b6c677ad7e5dcec1f0768ec45c28ca94647c3efe1af80b27`.

Look-ahead lag, in seconds after publication:

| Index | Routed stories | Metadata min | Metadata max | Routing min | Routing max |
|---|---:|---:|---:|---:|---:|
| nifty | 16142 | 8281510.05 | 39801133.738 | 8283511.762 | 39803072.167 |
| banknifty | 2468 | 8310141.14 | 39786295.768 | 8312092.671 | 39788038.54 |
| finnifty | 2971 | 8290179.438 | 39800092.724 | 8291898.761 | 39801810.621 |
| sensex | 11132 | 8282867.291 | 39801133.738 | 8284918.122 | 39803072.168 |

### Third labelled report

```text
report_id 7ff6ccf73e19d9198a0adbcc08872b95600184d4c39d3a59b138a779567c99cf
sample_size 163
hits 52
hit_rate 0.319018
wilson_95 0.252338 0.394033
baseline 0.533742
gross_edge_pct 0.014721
cost_pct 1.554601
net_edge_pct -1.539880
cost_share 105.604307
report_twice_byte_identical True
replay_twice_byte_identical True
```

**Gate conclusion: STOP.** The Wilson interval includes the majority-class
baseline and net edge is negative. No intraday data purchase and no Stage 9
work.

### Host evidence

Baseline before this job: 3 opens, 2 closes, 17 requests. This job added:

```text
open 1
close 1
health events 120
request events 902
health requests 74
get_headlines vendor requests 827
shutdown requests 1
error events 2
open_ts 2026-12-05T17:51:10.033375+00:00
close_ts 2026-12-05T18:58:38.015470+00:00
```

The two errors were keepalive `.NSEI` `TR.PRICECLOSE` calls that returned
`{"code":500,"message":"Network Error"}` at `18:40:26Z` and `18:43:08Z`. The
session stayed `OpenState.Opened`; no second handshake occurred. Final socket
check showed Workspace `LISTENING` on 9000, `TIME_WAIT` rows only, and no
`CLOSE_WAIT` on ports 9000 or 9001.

### Exact deviations

1. Archive fetch uses `newToOld` with backward cursor paging. `oldToNew` is not
   used for archive windows.
2. The earlier fetch requests 250 headlines per page. The page cap was raised
   to 2000 so a 12-month window could be proven complete rather than capped.
3. Metadata comes from verified constituent PermID query membership, not one
   `Definition` call per story. Only `P:` codes are guaranteed; genuine cached
   codes are merged where available. No code is invented.
4. Both the archive fetch and the 67 PermID queries use `--count 250` as a fetch
   reliability measure. This does not change Stage 7 or Stage 8 decision logic.
5. The host-client JSON boundary decoded some duplicate-timestamp pages with a
   plain index and a `versionCreated` column. `fetch_news_archive.py` now
   restores that column as the UTC index before dedupe. No story is invented.
6. The validation label is derived from manifest UTC bounds. Relative job paths
   in the builder and runner wrappers are now resolved against the project root.
7. The first fetch attempt failed on an empty page with a `RangeIndex`; the
   second failed on a duplicate-timestamp page decoded as an integer index.
   Both were fixed before data was written or scored. The first builder run
   completed its vendor work but failed writing validation on a relative path;
   the resumed run reused its 67-query evidence.
8. The run wrapper printed deterministic report/replay success and wrote all
   artifacts, then failed its final print on a relative evidence path. The path
   fix was added afterward. The blocked command was not rerun.
9. The fetched CSV, extension database, query evidence, lags, runner roots and
   host logs are gitignored. Only manifests and reports are tracked.

### Verification

```text
"C:/Users/gurus/.venvs/lseg-trader/Scripts/python.exe" -m ruff check "C:/Users/gurus/OneDrive/Documents/HKUST/News Sentiment Trading Bot"
All checks passed!

"C:/Users/gurus/.venvs/lseg-trader/Scripts/python.exe" -m pytest -q --basetemp="C:/Users/gurus/OneDrive/Documents/HKUST/News Sentiment Trading Bot/.pytest-tmp-earlier-final-20261206T0208" "C:/Users/gurus/OneDrive/Documents/HKUST/News Sentiment Trading Bot/tests"
269 passed, 6 warnings in 17.14s

git -C "C:/Users/gurus/OneDrive/Documents/HKUST/News Sentiment Trading Bot" diff --exit-code 8492351 -- src/app/backtest.py scripts/backtest_runner.py
code_diff_exit=0

git -C "C:/Users/gurus/OneDrive/Documents/HKUST/News Sentiment Trading Bot" diff --exit-code HEAD -- reports/backtest_stage1.json reports/backtest_stage1_extension.json reports/data_validation_stage1.json reports/data_validation_stage8_extension.json
reports_diff_exit=0
```

CI is green on commit `0c2011f7aeb6f9d607f0de93e4aaee27b5296fed`, run
https://github.com/Gurusharan-Fintech/News-Sentiment-Trading-Bot/actions/runs/47556973640
The news CSVs, bhavcopy zips, extension databases, query evidence, runner
roots and host logs were not committed.

### Known limitations

- A genuine Workspace outage still needs the user to restart Workspace. No
  script may kill or restart it.
- Two keepalive network errors occurred during this long job, but the session
  stayed open and all vendor work completed through the same host.
- The earlier result is another daily-resolution check, not an intraday
  backtest. Costs remain the documented daily proxy.

---

## Gate conclusion correction

The three STOP decisions were correct, but the fixed sentence in the old
backtest code claimed both gate reasons were true in every report. That is not
accurate. The original two-pair result has both reasons. The extension and
earlier results have a negative net edge, but their Wilson intervals sit below
the majority-class baseline rather than containing it.

`src/app/backtest.py` now builds the conclusion from the conditions that are
actually true. `tests/test_stage8.py` checks all four combinations. The three
existing reports are unchanged, so their content-addressed report ids stay
valid. The correction is recorded in `reports/gate_conclusion_correction.md`.

This is a wording defect only. No result, sample, price, cost, hit rate,
interval or report id changed.

## Stage 8 evidence gap closure — blocked before vendor fetch

**Status on 2026-12-05T19:14:41Z: pre-registered, then blocked at source
verification.** No vendor fetch, no scoring, no new report and no Stage 9 work.
All three STOP reports remain visible and unchanged:
`57388a269cae9ded16be51564b823685b0f2167e946a6cab03d1b84884562bfc`,
`78989b3aa5ea179a08280d40090cf53df1d28cbe2ae250eb173f88008f864bc3` and
`7ff6ccf73e19d9198a0adbcc08872b95600184d4c39d3a59b138a779567c99cf`.

### Pre-registration

`docs/STAGE8_EVIDENCE_GAP_PREREG.md` was written and committed before any vendor
call.

```text
pre_registration_utc 2026-12-05T19:13:09.661682Z
pre_registration_commit 7582574b6c2e1ab16242c4e15cba569aef040ff0
pre_registration_file_sha256 fac0cbaccf111c2767f3be3181c9e9517a697ca2459d3d76ade7b525f1fc2c7c
commit_order 7582574 -> 20e603f -> 3c9027e
```

The window is `2024-09-01T00:00:00Z` to `2025-08-31T23:59:59Z`, disjoint from
all three prior windows. The session boundary is computed by
`app.clock.overnight_window(D, config.market)`. Signal-time metadata must come
from PermID queries over the 24 hours ending at that boundary. No post-publication
`Definition` call and no invented `event_code` may be used. GO requires the
Wilson interval wholly above the baseline, positive net edge, all metadata known
at the boundary, passing source gates and deterministic report/replay. STOP
otherwise. A GO still requires user approval before any forward test.

### Code identity

```text
git diff --exit-code 20e603f -- src/app/backtest.py scripts/backtest_runner.py
diff_exit=0

src/app/backtest.py SHA256 c16891aa43374d2395c5a63222ab3729f1694c42682212b1e730ac86093b6c63
scripts/backtest_runner.py SHA256 cec1e3e9dc4b42008f1353e43468578f52fc6a1ac19663cac9c728532e26d2ec
```

Stage 7 and Stage 8 decision logic were not changed.

### Source verification blocker

The requested window fails on two independent stored sources:

```text
data/bhavcopy/manifest.csv
manifest_rows 311
first_source_date 2025-09-01
last_source_date 2026-12-04
holdout_dates 0
missing_zips 0

data/backtest/lseg_index_prices.csv
rows 938
first_date 2025-09-01
last_date 2026-12-04
holdout_dates 0
rics .NSEI .NSEBANK .NIFTYFIN
```

There are no bhavcopy manifest rows and no LSEG price rows inside
`2024-09-01..2025-08-31`. Missing rows were not invented and no score was run.
The scope requires both sources to pass before scoring, so the run stopped here.

### Host and socket evidence

No session host was started for this attempt. No vendor call was made through
the host, there was no second handshake, and no open or close event was added.
The socket check showed Workspace `LISTENING` on port 9000 and no `CLOSE_WAIT`
on ports 9000 or 9001.

### Verification

```text
"C:/Users/gurus/.venvs/lseg-trader/Scripts/python.exe" -m ruff check "C:/Users/gurus/OneDrive/Documents/HKUST/News Sentiment Trading Bot"
All checks passed!

"C:/Users/gurus/.venvs/lseg-trader/Scripts/python.exe" -m pytest -q --basetemp="C:/Users/gurus/OneDrive/Documents/HKUST/News Sentiment Trading Bot/.pytest-tmp-holdout-blocked-20261206T0318" "C:/Users/gurus/OneDrive/Documents/HKUST/News Sentiment Trading Bot/tests"
270 passed, 6 warnings in 16.89s
```

CI is green on commit `e604a2191f737be7b88c3bedd2ee0f4765931f0e`, run
https://github.com/Gurusharan-Fintech/News-Sentiment-Trading-Bot/actions/runs/47558524849
No news CSV, bhavcopy zip, database, runner root or host log was committed.

### Exact next step

Supply a verified bhavcopy manifest and LSEG daily price history for the
pre-registered holdout window, or choose a new disjoint window whose sources are
already verified. If the window changes, write and commit a new pre-registration
before any vendor call. Do not tune any result, buy intraday data, start Stage 9,
activate trading or claim a live session. Preserve all three report ids and keep
the pre-registration commit before the first data commit. Stage 10 remains
unstarted.

---

## Holdout source supply

The pre-registered window is unchanged, so the pre-registration commit still
precedes the first data commit. No report, score or decision logic was changed.

### LSEG daily prices

`data/backtest/lseg_index_prices_holdout.csv` was fetched with one Desktop
session, verified with a real `.NSEI` call, and closed with `ld.close_session()`.
The API was
`lseg.data.content.historical_pricing.summaries.Definition` with `interval=DAILY`
and `fields=["TRDPRC_1"]`.

```text
rics .NSEI .NSEBANK .NIFTYFIN
rows_per_ric 251
rows 753
first_date 2024-09-02
last_date 2025-09-03
raw_file_sha256 6427396b1da3a4455363bf0463b4e287fcefd8b2957e38e4cf68dfcc0ff69e68
```

The last date is beyond the manifest end so the final D boundary has a D+1
close. The original `data/backtest/lseg_index_prices.csv` was not changed.

### NSE bhavcopy

`data/bhavcopy_holdout/` contains 247 verified official NSE F&O bhavcopy zips
covering 2024-09-02 to 2025-08-29, 284,229,387 bytes total. Zero downloads
failed. Every file is a real zip, has one correctly dated CSV member, contains
the required columns, has `TradDt` matching the filename date, and has more
than 1000 rows. Instrument and lot counts are recorded per file.

The manifests are `data/bhavcopy_holdout/manifest_holdout.csv` and
`data/bhavcopy_holdout/manifest_holdout_summary.json`. The zips are gitignored.
The original `data/bhavcopy/manifest.csv` and its files were not changed.

Lot sizes in this window are different again. On 2024-09-02 the recorded lots
are NIFTY 25, BANKNIFTY 15 and FINNIFTY 25. The holdout cost mapping must read
`NewBrdLotQty` per date and must not apply today's 65, 30 and 60 to the full
history.

## Holdout resume attempt — interrupted, no result

**Status on 2026-12-05T21:23:26Z: interrupted before completion.** The supplied
sources passed, the Reuters archive was fetched, and boundary query collection
was started. Two user cancellations killed the host and the builder. No
database, validation, report or score was produced. All three STOP reports and
their ids remain unchanged:
`57388a269cae9ded16be51564b823685b0f2167e946a6cab03d1b84884562bfc`,
`78989b3aa5ea179a08280d40090cf53df1d28cbe2ae250eb173f88008f864bc3` and
`7ff6ccf73e19d9198a0adbcc08872b95600184d4c39d3a59b138a779567c99cf`.

### Supplied source verification

```text
price rows 753
price RICs .NSEI .NSEBANK .NIFTYFIN
price first 2024-09-02
price last 2025-09-03
price sha256 6427396b1da3a4455363bf0463b4e287fcefd8b2957e38e4cf68dfcc0ff69e68
price sha match True

bhavcopy manifest rows 247
bhavcopy date range 2024-09-02 to 2025-08-29
failed rows 0
zip sha256 and byte-size failures 0
CSV member failures 0
TradDt failures 0
row-count failures 0
distinct NewBrdLotQty sets 7
```

All 247 zips were verified locally. No supplied source was refetched.

### Archive fetch

```text
start 2024-09-01T00:00:00+00:00
end 2025-09-01T00:00:00+00:00
order_by newToOld
count 250
max_pages 2500
page_count 538
raw_row_count 134006
rows_after_story_id_dedupe 134002
coverage_complete True
capped False
canonical_csv_sha256 31a33d25bce97a572763d0a0044a596f903a30561a7bc7d60a6167dbb1aa58e8
raw_file_sha256 c1024afb636fc167921268268b100e00ea291d8fbb8d04f2ce24056e56667b2b
```

The CSV is gitignored. The manifest is tracked. No row from the 2026-09 to
2026-12 or 2025-09 to 2026-09 archive was reused.

### Scripts added

```text
scripts/build_stage8_holdout_db.py
scripts/run_stage8_holdout.py
tests/test_build_stage8_holdout_db.py
tests/test_run_stage8_holdout.py
```

The builder derives each D boundary from `overnight_window(D, config.market)`,
queries each PermID over the 24 hours ending at that boundary, stores only
returned `P:` codes, sets `resolved_at` and routing `created_at` to the boundary,
and writes resumable JSONL evidence. It never calls `open_session`,
`get_historical_price_summaries` or `Definition`. The runner copies the supplied
holdout price and bhavcopy manifests into an isolated root without touching
Stage 7 or Stage 8 code.

### Interruption and host evidence

The first host was started on the default log. It opened once and served the
archive fetch, then was killed by a user cancellation with no close event. The
main log now has 5 opens and 3 closes in total, with the last event at
`2026-12-05T20:34:01.649623+00:00`.

A second host was started with `logs/lseg_session_host_holdout.jsonl` so the
resumed run could have a clean log. It opened once at the dedicated log, served
2,468 requests, and was then cancelled by the user with no close event. The
dedicated log has 1 open and 0 closes. The cancellation instruction explicitly
said not to restart or retry that host, so no host was restarted.

The builder failed when the host disappeared:
`ConnectionResetError` followed by `ConnectionRefusedError`, wrapped as
`LsegClientError: LSEG session host is not running on 127.0.0.1:9001`.
Partial evidence remains:

```text
evidence_rows 2229
sessions 34
permids 67
last_session 2024-10-31
last_permid 4295872752
database absent
validation absent
report absent
```

The one-open/one-close host verification item is **not met** for this attempt.
Final socket check showed Workspace `LISTENING` on 9000 and `TIME_WAIT` rows on
9000/9001, with no `CLOSE_WAIT` on either port.

### Verification

```text
git diff --exit-code 20e603f -- src/app/backtest.py scripts/backtest_runner.py
code_diff_exit=0

git diff --exit-code HEAD -- reports/backtest_stage1.json reports/backtest_stage1_extension.json reports/backtest_stage1_earlier.json
reports_diff_exit=0

"C:/Users/gurus/.venvs/lseg-trader/Scripts/python.exe" -m ruff check "C:/Users/gurus/OneDrive/Documents/HKUST/News Sentiment Trading Bot"
All checks passed!

"C:/Users/gurus/.venvs/lseg-trader/Scripts/python.exe" -m pytest -q --basetemp="C:/Users/gurus/OneDrive/Documents/HKUST/News Sentiment Trading Bot/.pytest-tmp-holdout-resume-20261206T0435" "C:/Users/gurus/OneDrive/Documents/HKUST/News Sentiment Trading Bot/tests"
276 passed, 6 warnings in 24.13s
```

CI is green on commit `79a6923d5f2a3b9c25dc816504d735a0f32abe68`, run
https://github.com/Gurusharan-Fintech/News-Sentiment-Trading-Bot/actions/runs/47570983923
The news CSV, partial query evidence, bhavcopy zips, databases, runner roots
and host logs were not committed.

### Exact deviations and limitations

1. The pre-registration was not changed. Commit `7582574` still precedes the
   data commit `57f1a8e` and this fetch work.
2. The holdout window is unchanged and disjoint from all three prior windows.
3. Partial query evidence is not a result. It was written before cancellation
   and is safe to resume, but it covers only 34 of the required session days.
4. Two host starts occurred because the first was killed by user cancellation.
   The second was also killed by user cancellation and was not restarted.
5. No GO/STOP decision was made. No tuning, Stage 9, broker, live order, LLM
   provider or intraday data purchase occurred.

## Stage 8 holdout correction — bounded candidate rule, STOP

**Status on 2026-12-06T07:11:27Z: pre-registered amendment completed, bounded
holdout run completed, STOP.** No tuning, Stage 9, broker, live order, LLM
provider, intraday backtest or trading activation occurred. All three earlier
STOP reports remain visible and unchanged:
`57388a269cae9ded16be51564b823685b0f2167e946a6cab03d1b84884562bfc`,
`78989b3aa5ea179a08280d40090cf53df1d28cbe2ae250eb173f88008f864bc3` and
`7ff6ccf73e19d9198a0adbcc08872b95600184d4c39d3a59b138a779567c99cf`.

### Amendment and code identity

`docs/STAGE8_EVIDENCE_GAP_PREREG_AMENDMENT_1.md` was committed before any new
vendor call. The original pre-registration commit `7582574` and hash
`fac0cbaccf111c2767f3be3181c9e9517a697ca2459d3d76ade7b525f1fc2c7c` were not
changed.

```text
amendment_utc 2026-12-06T07:01:42.483993Z
first_amendment_commit 7503ece
clarification_commit 537b63e
amendment_file_sha256 8065e6cbe0742bcfcf72e5f359fed8a760799c08576099904c5c5302ce72e541

git diff --exit-code 20e603f -- src/app/backtest.py scripts/backtest_runner.py
code_diff_exit=0

src/app/backtest.py SHA256 c16891aa43374d2395c5a63222ab3729f1694c42682212b1e730ac86093b6c63
scripts/backtest_runner.py SHA256 cec1e3e9dc4b42008f1353e43468578f52fc6a1ac19663cac9c728532e26d2ec
```

The amendment changes fetch bounding only. It records the candidate rule,
canonical-name tie-break, code hashes and that no result had been seen.

### Candidate rule and query counts

For each session day D, the 24-hour window ending at the computed D boundary is
selected from the already fetched holdout archive. Headlines and constituent
full names are uppercased, stripped of punctuation and collapsed on spaces. A
PermID is a candidate only when the normalised recorded full name is a substring
of the normalised headline. Where one PermID has multiple names, the most
frequent exact name is used with lexicographic ascending tie-break. No alias is
inferred.

```text
session_days 188
verified constituent PermIDs 67
candidate_queries 57
skipped_queries 12539
days_with_candidates 51
max_candidates_in_one_day 3
original_evidence_rows_preserved 2229
candidate_rows_reused_from_original_evidence 11
new_candidate_queries 46
final_evidence_rows 2275
final_candidate_reuse_count 57
```

The builder now requires `--resume`, supports `--max-queries` and
`--max-runtime-minutes`, stops cleanly at the daily cap with a resume
instruction, stops immediately if the host is absent, and never sleeps until
the next UTC day. `data/stage8_holdout/candidate_rule.json` records the per-day
candidate PermIDs, matched story IDs, queried PermIDs, skipped PermIDs and
reuse counts.

### Host evidence

```text
dedicated_log logs/lseg_session_host_holdout_resume.jsonl
opens 1
closes 1
health events 8
request events 95
get_headlines requests 91
health requests 3
shutdown requests 1
error events 0
open_ts 2026-12-06T07:06:24.258359+00:00
close_ts 2026-12-06T07:10:34.235147+00:00
```

There was one host open and one clean close with no second handshake in the
dedicated log. No process on port 9001 remained. One `CLOSE_WAIT` socket on
port 9000 remained, owned by `pythonw.exe` running `scripts/session_runner.py`,
PID 97504. It was not created by the holdout host and was left untouched. The
literal “no CLOSE_WAIT on port 9000” check therefore failed, and this is
recorded as a known limitation rather than hidden.

### Holdout result

```text
report_id 88c0b112527605d8872141ba2cc77a0b32b62944b9fb5bdcd15a97d7494ca92a
sample_size 3
hits 0
hit_rate 0.000000
wilson_95_interval 0.000000 to 0.561497
majority_class_baseline 1.000000
gross_edge_pct 0.000000
cost_pct 1.800000
net_edge_pct -1.800000
cost_share_of_gross_edge None
report_twice_byte_identical True
replay_twice_byte_identical True
```

**Gate conclusion: STOP.** The pre-registered GO rule is not met because net
edge is negative, the Wilson interval does not lie wholly above the baseline,
and the sample is only three rows. `cost_share_of_gross_edge` is `None` because
gross edge is zero, not because the cost was omitted.

Look-ahead lag, in seconds after publication:

| Index | Routed stories | Metadata min | Metadata max | Routing min | Routing max |
|---|---:|---:|---:|---:|---:|
| nifty | 40 | 1865.242 | 72541.518 | 1865.242 | 72541.518 |
| banknifty | 68 | 1196.403 | 72541.518 | 1196.403 | 72541.518 |
| finnifty | 29 | 7396.881 | 72541.518 | 7396.881 | 72541.518 |
| sensex | 40 | 1865.242 | 72541.518 | 1865.242 | 72541.518 |

All used metadata was resolved at or before the D boundary. Stage 7 derives
`event_code NONE` where no subject code is returned; no event code was invented.

### Verification

```text
"C:/Users/gurus/.venvs/lseg-trader/Scripts/python.exe" -m ruff check "C:/Users/gurus/OneDrive/Documents/HKUST/News Sentiment Trading Bot"
All checks passed!

"C:/Users/gurus/.venvs/lseg-trader/Scripts/python.exe" -m pytest -q --basetemp="C:/Users/gurus/OneDrive/Documents/HKUST/News Sentiment Trading Bot/.pytest-tmp-holdout-final-20261206T1515" "C:/Users/gurus/OneDrive/Documents/HKUST/News Sentiment Trading Bot/tests"
281 passed, 6 warnings in 30.59s

git diff --exit-code 20e603f -- src/app/backtest.py scripts/backtest_runner.py
code_diff_exit=0
```

CI is green on commit `db9fe5707223a79dca18c4fac9a620d5a36dda0a`, run
https://github.com/Gurusharan-Fintech/News-Sentiment-Trading-Bot/actions/runs/47621721097
The news CSV, query evidence, databases, runner roots, bhavcopy zips and host
logs were not committed.

### Exact deviations and known limitations

1. The candidate rule bounds vendor queries by full constituent-name matches.
   Alias misses are expected when a headline uses a short name or abbreviation.
2. The original 2,229 evidence rows were preserved. Non-candidate rows remain
   in the file but are not used as metadata.
3. The holdout has only three scored rows. This is a STOP result, not evidence
   that the hypothesis is false in every possible window.
4. The Wilson interval is below the baseline, not containing it. The final
   report states only the true gate reason, negative net edge.
5. The `CLOSE_WAIT` socket on port 9000 belongs to `session_runner.py`, not the
   holdout host. It was not killed.
6. No result was seen before the amendment was committed. No tuning followed
   the result.

### Exact next step

Keep all four reports immutable and apply STOP. Do not tune, buy intraday data,
start Stage 9, activate trading or claim a live session. If another holdout is
requested, pre-register a new disjoint window before any vendor call. Stage 10
remains unstarted.

