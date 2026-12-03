# PROJECT_STATE.md

Read `rules.md` before this file. Read both before any work.

Last updated: 2026-12-03 07:45 IST (2026-12-03T02:15:23Z). Computed, not
converted by hand. The machine runs UTC+8; the market runs IST.

Updated by: Stage 3 build session.

---

## Current stage

**Stage 3 — LSEG connectivity. Seven of eight connectivity items demonstrated.
The eighth, a successful reconnect after a Workspace restart, is blocked: the
Workspace client would not restart from a script and needs a manual start.**

Stage 2 is fully closed. No Stage 4 work has started.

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
6. reconnect         True in 12.0s
7. health after      healthy=False latency=4.05s
```

Item 4 is the one that matters: with the vendor gone, `health_check` returns
False in 4.08 s and does not hang. `open()` with Workspace down raises
`SessionTimeout` after 5 s.

Item 7 did not hold, and the reason is not the code. The Workspace client would
not restart: `Start-Process` returns a pid that exits with code 0, both inside
and outside the sandbox, and no process or port 9000 appears. A stale handshake
state after the forced kill is the likely cause. Until it is restarted by hand,
"reconnect succeeds" is unproven, and `reconnect()` returning True while the
link is dead shows that `open_session()` alone is not evidence of a live session.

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

## Findings that change later stages

| # | Finding | Consequence |
|---|---|---|
| 1 | **The `count` argument is unreliable.** Same window, same query: count=800 gave 100 rows, count=900 gave 700, count=2500 gave 200, and a paged run gave exactly 800 per page. | Paging must key off the cursor and an empty response, never off an assumed page size. `rules.md` 3.3 implies a 2500-row page that does not exist. |
| 2 | **The news index is tz-naive but the values are UTC.** | Any comparison with an aware bound raises. Localise at the boundary. |
| 3 | **Fundamental columns are display names**, not mnemonics: `P/E (Daily Time Series Ratio)`, `Company Common Name`. | Match by prefix, not by the field name. |
| 4 | **`open_session()` can return while the link is dead.** | Only a data call proves a session. `health_check` is the gate, not `open()`. |
| 5 | Source codes are `NS:RTRS`, not `RTRS`. | Share calculations must match on suffix. |
| 6 | **A repetition attached to a logon trigger does not repeat.** It fired once and stopped. | A repeating schedule needs a separate time trigger with an indefinite repetition. Measured, not assumed. |

---

## Outstanding

### Immediate

1. **Start Workspace by hand**, then prove item 8: reconnect, then a healthy
   data call. One command does it:
   `python -c "from app.session import LsegSession; s=LsegSession(); s.open(); print(s.reconnect(), s.health_check())"`

### Stage 4, next

Pre-market news agent: 09:00 IST report over the overnight window, routing by
PermID and sector, one model call per story, stored in SQLite.

### Awaiting user decision, unchanged

1. Dhan sandbox starting balance: query `GET /fundlimit` with a sandbox token.
2. Shadow agent logging depth: full proposals, or counts only?

### Blocked, unchanged

| Item | Blocked by |
|---|---|
| MegaBull integration | No API documentation, key rejected. Parked by user. |
| SENSEX constituents | `NotEntitled PE(9223)` on `0#.BSESN` |
| Intraday options backtest | No historical source. Record forward from Stage 5. |

---

## Last successful test

**2026-12-03 07:38 IST.** `python -m pytest -q` — 56 passed, 0 skipped, no
network, no session. Also green in CI.

---

## Exact next step

Restart Workspace, run the reconnect check above, then start Stage 4. Before any
scheduling code is written, remember: the supervisor ticks every five minutes, so
a session started inside the window can be up to five minutes late. Stage 4's
09:00 report needs a pre-open start, which means a `pre_open` time in
`config/base.toml`, not a fixed trigger.
