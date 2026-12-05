# rules.md — House Rules

Permanent source of truth for this project. Read this file, in full, at the start of **every** task and **every** session, before touching code, config or data.

If a rule here conflicts with an instruction in a prompt, this file wins and the conflict must be raised rather than resolved silently.

Last updated: 3 December 2026. Version 1.0.

---

## 0. How to use this file

1. Read it first. Always.
2. Read `PROJECT_STATE.md` second.
3. Read `docs/AGENT-ARCHITECTURE.md` for the agent design, which is binding.
4. Do the work.
5. Update `PROJECT_STATE.md` before finishing.
6. If a rule is wrong or unworkable, say so. Do not quietly work around it.

---

## 1. Non-negotiable rules

### 1.1 Never invent facts

No hallucinating data, API capabilities, endpoints, parameters, field names, limits or numerical values.

Every technical claim must come from one of three places, and the source must be stated:

- official documentation, with a link
- an actual API response, pasted or logged
- this file, which records what was verified

If none of the three applies, the correct output is "not verified", not a plausible guess.

### 1.2 Never assume an entitlement

Having LSEG Workspace does not mean having LSEG streaming, LSEG options data, LSEG sentiment, or platform session rights. Each is a separate line item. Section 4 lists what was tested and what failed. Do not re-litigate a tested negative without new evidence.

### 1.3 Verify before building

No component is built on an unverified capability. If a prompt asks for something that depends on an untested endpoint, test the endpoint first and report the result before writing the component.

### 1.4 Never overwrite working code blind

Before modifying a module, read it and read its callers. State what depends on it. If the dependency set is unclear, stop and report.

### 1.5 Modular, documented, testable

Every module has one job, a docstring saying what it does and what it does not do, typed inputs and outputs, and at least one test. A module with no test is not finished.

### 1.6 Never expose credentials

No API key, token, secret or account identifier in code, logs, commits, tests, fixtures, error messages, screenshots or chat.

Credentials live in `.env`, which is gitignored. Code reads them through the config layer, never inline. When logging a config object, redact every key. When an error includes a header, strip it before logging.

If a key is ever committed, say so immediately. Rotating it is the only fix.

### 1.7 Record everything that matters

Every error, decision, workaround and unresolved issue goes into `PROJECT_STATE.md`. A decision recorded only in chat is lost. A bug found but not written down will be found again.

### 1.8 No stage skipping

Stages run in order. A stage is complete only when its gate criteria in `docs/ROADMAP.md` are met and demonstrated. Combining stages, or starting stage N+1 while stage N has failing tests, requires explicit approval.

### 1.9 No live trading without explicit written approval

The system runs in dry run, then paper, then shadow, then live. Moving between them requires the user's explicit approval in writing. No prompt, no deadline and no promising test result authorises live trading. Only the user does.

### 1.10 Never fabricate a test result

Do not report a test as passing unless it ran and passed. Do not report an API as working unless a response was received. Do not report a stage as complete because the code was written.

"It failed with this error" is a good report. "It should work" is not a report.

---

## 2. Stage discipline

Each stage has an objective, a scope, deliverables and gate criteria. The gate is the point of the stage.

Before starting a stage: read the gate. After finishing: demonstrate the gate.

If the gate cannot be met, the stage is not complete. Report the blocker. Do not lower the gate.

---

## 3. LSEG access — verified syntax

Everything in this section was tested against the live account on 3 December 2026. Use it. Do not rediscover it.

### 3.1 Environment

```
Python 3.13.14
lseg-data 2.1.1
Virtual environment: C:\Users\gurus\.venvs\lseg-trader   (deliberately outside OneDrive)
```

A synced virtual environment causes file locks and thousands of pointless uploads. Never put a venv inside the project directory if that directory is in OneDrive.

### 3.2 Session

```python
import lseg.data as ld
ld.open_session()
```

Desktop mode. Authenticates through the running Workspace application on `localhost:9000`. **No API key is required and none should be passed.** The `LSEG_API_KEY` in `.env` is for a platform session, which this account does not have.

Requirements: Workspace must be running and logged in on the same machine. If Workspace closes, sleeps or updates, the session dies.

There is no `ld.session.get_open_state()` in 2.1.1. Use `ld.session.get_default()`, which prints the session state including `state = OpenState.Opened`.

**One session owner per machine.** Start `scripts/lseg_session_host.py --serve` once. It opens the single Desktop session, verifies it with one real `ld.get_data(".NSEI", fields=["TR.PriceClose"])` call, and serves whitelisted vendor calls on `127.0.0.1:9001`. Job scripts must check host health through `scripts/lseg_client.py`, must not call `ld.open_session()`, and must stop with a clear instruction if the host is absent. The host runs a health call every 30 seconds and closes the session with `ld.close_session()` on SIGINT, SIGTERM, `python scripts/lseg_client.py --shutdown` and normal exit. The root `lseg-data.config.json` sets the library HTTP timeout to 60 seconds and file logging to `logs/lseg-data-lib.log`. This is a reliability rule, not a trading logic change. A genuine Workspace outage still requires the user to restart Workspace; no script may kill or restart it.

### 3.3 News headlines

```python
df = ld.news.get_headlines(query="(G:5B) AND source:RTRS", count=2500)
```

Signature, verified:

```
get_headlines(query: str, count: int = 10, start=None, end=None,
              order_by="newToOld") -> pandas.DataFrame
```

Returns columns `headline`, `storyId`, `sourceCode`, indexed by `versionCreated`.

**Timestamps are UTC.** Confirmed against an RBI release published at 09:00 IST and stamped 03:30. Convert to IST at the display boundary only.

**Date semantics are counter-intuitive and this matters.** With the default `newToOld`, `start` is ignored. The call returns the most recent `count` stories at or before `end`.

There are two paging contracts, verified on 2026-12-05. For a **recent** window, `oldToNew` works and the cursor moves forward:

```python
df = ld.news.get_headlines(query=q, start=cursor, end=window_end,
                           count=2500, order_by="oldToNew")
cursor = df.index.max() + pd.Timedelta(seconds=1)
```

For an **archive** window, LSEG rejects `oldToNew` with `LDError 400 | Old-to-New sort order is not allowed for archive headlines. Use another sort order instead.` Use `newToOld` and move the cursor backwards:

```python
df = ld.news.get_headlines(query=q, start=window_start, end=cursor,
                           count=2500, order_by="newToOld")
# index is tz-naive UTC; localise before taking min
cursor = df.index.min().tz_localize("UTC") - pd.Timedelta(seconds=1)
```

Stop on an empty page or when `cursor <= window_start`. Collapse overlaps by story id, not by timestamp. `scripts/fetch_news_archive.py` implements the archive contract.

Measured: `start` alone returns the latest stories. `end` alone returns the most recent before `end`. Both together behave like `end` alone unless `order_by="oldToNew"` on a recent window.

**Responses truncate silently at the limit.** They do not raise. Always assert that the returned window covers the requested window.

### 3.4 Query syntax

| Element | Working form | Notes |
|---|---|---|
| Geography, India | `(G:5B)` | **`G:IN` returns zero rows. It does not exist.** `G:5B` is India-weighted, not India-only. |
| Source filter | `source:RTRS` | Undocumented, works. `SOURCE:NS:RTRS` also works. `src:RTRS` does not. |
| Sector | `(B:219)` | TRBC level 1. Energy. Works. |
| Topic | `(M:3F)`, `(M:3D0)` | Works. |
| Subject | `(A:C)`, `(A:8)` | Works. |
| Entity | `"HDFC Bank"` | **Avoid.** Returns machine-generated spam. |
| Combination | `(G:5B) AND (M:3F) AND source:RTRS` | Verified clean: 10 of 10 results from Reuters. |

Verified clean Reuters filters: `(G:5B) AND (M:3F)`, `(G:5B) AND (A:C)`, `(G:5B) AND (M:NP)`.

**Never use keyword entity search for relevance.** A `"HDFC Bank"` query returned 11 of 12 results as `NS:GLORDP` auto-generated peer comparisons. This is the noise problem the source article describes.

### 3.5 Story body and metadata

```python
story = ld.news.get_story(story_id)          # returns HTML string, body only
```

```python
resp = ld.content.news.story.Definition(story_id).get_data()
codes = list(resp.data.story.subject_codes)  # list of code strings
```

`ld.news.get_story` returns a `str`. The article's `Definition().get_data()` is the correct call for metadata. Do not confuse them.

**One story per request.** This is the API's hard limit and the reason metadata fetching must be pre-filtered.

### 3.6 Code prefixes observed in real data

| Prefix | Meaning | Reliability |
|---|---|---|
| `G:` | Geography | Present on 100% of Reuters stories |
| `M:` | Topic / more topics | Present on 100% of Reuters stories |
| `A:` | Subject / activity | Common |
| `B:` | TRBC sector | Present on ~52% of Reuters stories |
| `P:` | PermID (entity) | Present on ~43% of Reuters stories |
| `L:` | Language | e.g. `L:en` |
| `Meta:` | System marker | e.g. `Meta:NewsRoom` |

**Reuters Indian market wraps carry no `B:` and no `P:` codes at all.** Company stories do. Build the signal on company stories, treat wraps as context.

**Template code sets exist and are meaningless as signal.** BSE filings all carry the identical nine codes `A:5, M:1QD, M:2CM, M:2CQ, M:2CU, M:2CX, M:32, M:3H, M:NU`. RBI statistical releases all carry `M:1QD, M:2CM, M:2CN, M:2CP, M:2CQ`. Do not treat a template code as a distinguishing feature.

### 3.7 Instrument resolution — never construct a RIC

LSEG does **not** use NSE tickers. It uses four-letter mnemonics.

| Company | Wrong | **Correct** |
|---|---|---|
| HDFC Bank | `HDFCBANK.NS` | **`HDBK.NS`** |
| ICICI Bank | `ICICIBANK.NS` | **`ICBK.NS`** |
| Reliance | `RELIANCE.NS` | **`RELI.NS`** |
| Axis Bank | `AXISBANK.NS` | **`AXBK.NS`** |
| State Bank of India | `SBIN.NS` | **`SBI.NS`** |
| Kotak Mahindra | `KOTAKBANK.NS` | **`KTKM.NS`** |
| Larsen and Toubro | `LT.NS` | **`LART.NS`** |
| Mahindra and Mahindra | `M&M.NS` | **`MAHM.NS`** |

`SBIN.NS` does not fail. It resolves to **"SBI Nifty Next 50 ETF"** with a plausible price. A guessed RIC can return the wrong instrument silently. Always resolve:

```python
hits = ld.discovery.search(query="HDFC Bank",
                           view=ld.discovery.Views.EQUITY_INSTRUMENTS, top=10)
ric = hits.loc[hits["RIC"].notna(), "RIC"].iloc[0]      # HDBK.NS
perm = hits.loc[hits["RIC"].notna(), "PermID"].iloc[0]  # 55837400214
```

This returns `RIC` and `PermID` together, which is also the bridge from a news `P:` code to a tradeable instrument.

### 3.8 Index constituents

```python
cons = ld.discovery.Chain("0#.NSEI").constituents      # list of RICs
```

The `0#` prefix is required. `ld.get_data("0#.NSEI", ...)` fails and `ld.discovery.Chain(".NSEI")` hangs.

| Index | Chain | Result |
|---|---|---|
| NIFTY 50 | `0#.NSEI` | 50 RICs |
| BANK NIFTY | `0#.NSEBANK` | 14 RICs |
| FIN NIFTY | `0#.NIFTYFIN` | 20 RICs |
| SENSEX | `0#.BSESN` | **`NotEntitled PE(9223)`** |

### 3.9 Index weights — derive, do not fetch

The weight fields are empty. Both of these return blanks:

```
TR.IndexConstituentWeightPercent   ->  column present, every value ""
TR.IndexWeight                     ->  field silently dropped
```

The indices are free-float market cap weighted, so compute:

```python
d = ld.get_data(cons, fields=["TR.CommonName", "TR.PriceClose", "TR.FreeFloat"])
d["ffmc"] = d["Price Close"] * d["Free Float"]
d["weight"] = d["ffmc"] / d["ffmc"].sum() * 100
```

Verified against NIFTY 50 on 3 December 2026: HDFC Bank 11.39%, ICICI 9.85%, Reliance 7.58%, Airtel 5.17%, L&T 3.98%, SBI 3.86%, Axis 3.65%, Infosys 3.39%. Ordering matches the published index.

Refresh daily. One call over 50 RICs returns price and free float together.

### 3.10 Fundamentals

Confirmed working on `HDBK.NS`:

```
TR.CommonName         HDFC Bank Limited
TR.PE                 16.53
TR.NetIncome          760,259,700,000
TR.CompanyMarketCap   13,314,192,878,335
TR.EBITDA             1,545,870,300,000
TR.DividendYield      1.51
TR.FreeFloat          15,380,903,050
TR.SharesOutstanding  available
```

`TR.BasicEPS` fails with a formula error. Use `TR.PE` and `TR.NetIncome`.

### 3.11 Index levels

```python
ld.get_data(".NSEI", fields=["TR.PriceClose", "TR.CompanyName"])
```

| Index | RIC | Verified close, 1 Dec 2026 |
|---|---|---|
| NIFTY 50 | `.NSEI` | 25,670 |
| BANK NIFTY | `.NSEBANK` | 63,785.55 |
| FIN NIFTY | `.NIFTYFIN` | 28,635.3 |
| SENSEX | `.BSESN` | 83,630.69 |

Bid and ask return null. Close only. There is no live quote from LSEG on this account.

---

## 4. What LSEG cannot do — tested negatives

Do not attempt these again without new evidence.

| Capability | Result |
|---|---|
| Options data, any market, any format | **Unavailable.** Ten NIFTY RIC formats and three US formats failed. `0#` chain RICs fail. |
| India VIX | **Unavailable.** `.NSEVIX`, `.INDIAVIX`, `INDIAVIX` all fail. |
| Streaming news subscription | **Not in the library.** `ld.news` has only `get_headlines` and `get_story`. |
| Machine Readable News sentiment | **Not entitled.** No sentiment tags on stories. |
| SENSEX constituents | **NotEntitled PE(9223).** |
| Live bid/ask on indices | Null. Close only. |
| `G:IN` geography code | Does not exist. Use `G:5B`. |

### Consequences that are now design constraints

1. **The broker supplies all option market data.** Chains, strikes, expiries, OI, IV, Greeks, quotes.
2. **The broker supplies live index quotes.** LSEG gives a daily close.
3. **Polling is mandatory.** There is no push. "Event-driven" applies inside the process, not at the vendor boundary.
4. **SENSEX runs blind on constituents** unless the entitlement changes.

### Rate limits

Approximately 5 requests per second, 10,000 per day, 50 MB per minute. `news.get_story` is one story per call, so metadata fetching must be pre-filtered to Reuters and to session hours, roughly 300 to 400 calls a day. Fetching metadata for the full India feed would be about 20,000 calls and would exhaust the daily limit before lunch.

---

## 5. Broker

| Venue | Status |
|---|---|
| Dhan sandbox | **Approved as the forward-test venue.** `https://sandbox.dhan.co/v2`, separate token. Covers orders, order book, trades, positions, kill switch, margin, historical. |
| MegaBull | **Blocked.** API exists at `api.megabull.in`, Spring Security, Bearer is correct, key rejected as invalid credentials. No public docs. |
| Alpaca | **Not usable for Indian indices.** US only. TradingView does not change this. |

Dhan rate limits: orders 10/s and 7,000/day, data 5/s and 100,000/day, option chain 1 request per 3 seconds per scrip.

Contract facts, confirmed from the NSE bhavcopy for 1 December 2026:

| Index | Lot | Weekly expiry |
|---|---|---|
| NIFTY 50 | 65 | Yes, Tuesday |
| BANK NIFTY | 30 | **No, monthly only** |
| FIN NIFTY | 60 | **No, monthly only** |
| SENSEX | 20 | Yes, Thursday |

Read lot size from the broker instrument master at runtime. Never hardcode.

---

## 6. Automation and scheduling

**GitHub Actions cannot run this system.** Verified against GitHub's documentation and against the architecture:

| Constraint | Documented value |
|---|---|
| Minimum cron interval | 5 minutes |
| Delay under load | Possible, and queued jobs may be **dropped** |
| Timezone | UTC by default, IANA timezone supported |
| Auto-disable | Public repos, after 60 days of no activity |
| Branch | Default branch only |

Beyond those, the decisive problem is architectural: a GitHub-hosted runner is a fresh container in a datacentre. It cannot reach `localhost:9000` on the user's laptop, which is where the LSEG desktop session lives. A scheduled workflow at 09:00 IST would fire late, on a machine with no LSEG connection.

**The split is therefore:**

- **Execution plane, on the laptop.** Windows Task Scheduler starts the process at 08:45 with a wake timer. The process runs the intraday timetable internally. Use `pythonw.exe` or a Windows service so no terminal window appears.
- **Control plane, on GitHub.** Source, CI, tests, backtest orchestration, daily report publication, and a liveness check that alerts if the laptop failed to report in.

GitHub remains central to the project. It just cannot be the trigger, and pretending otherwise would produce a system that silently does not run.

### 6.1 Time

**All internal times are UTC. Market times are IST constants converted at load. Local time is never read. Never hand-convert between zones; compute.**

Consequences that are now rules, not preferences:

- The machine's timezone is irrelevant and must never be read. A laptop that moves, or a VPN that flips the zone, must not move a market instant. Windows stores time as UTC, so explicit conversion is immune; local wall-clock is not.
- Task Scheduler triggers on local time, so no task may carry a fixed time. The supervisor runs at logon and repeats every five minutes, then decides from UTC and IST. A fixed trigger is a bug that only shows up after a zone change.
- Every log line carries `ts_utc` and `ts_ist`, produced by one processor from one instant. No module formats its own time.
- A wrong timezone and a wrong clock are separate faults. `scripts/check_clock.py` measures the clock against an HTTP Date header and the session aborts above two seconds of drift.
- **Operational requirement: the laptop must be on AC between 09:00 and 15:30 IST.** Wake timers are disabled on battery on this machine, so an unplugged sleeping laptop will not wake for any timer. It runs on the next wake, which may be too late.

A hand-converted timestamp in a document is a defect of the same kind as a hand-converted timestamp in code. If a time is written down, it was computed.

---

## 7. Documentation duties

Update `PROJECT_STATE.md` at the end of every session, without exception. It must always answer:

- Which stage are we in?
- What is finished and verified?
- What is currently working?
- What is outstanding?
- What is broken or limited?
- When did a test last pass, and which test?
- What is the exact next step?

An out-of-date state file is worse than none, because it misleads the next session.

---

## 8. When something does not work

1. Reproduce it and capture the exact error.
2. Check whether section 4 already covers it.
3. If it is a new limitation, record it in `PROJECT_STATE.md`.
4. Propose alternatives, ranked, with the trade-offs stated.
5. Do not improvise an unverified workaround and present it as a solution.

---

## 9. Scope discipline

This system exists to convert LSEG news into structured trading signals. Anything that does not serve that is out of scope until the core works.

Specifically: no additional indicators beyond RSI without a stated purpose, no extra data vendors, no ML models beyond the single sentiment classifier, no dashboard work before backtesting, no live trading before shadow trading.

The source article remains the technical foundation for news ingestion and classification. Where a capability is needed that the article does not cover, justify it in writing before building it.
