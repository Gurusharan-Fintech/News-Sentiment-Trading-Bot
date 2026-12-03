# PROJECT_STATE.md

Read `rules.md` before this file. Read both before any work.

Last updated: 3 December 2026, 08:35 IST.
Updated by: planning session.

---

## Current stage

**Stage 1 complete. Stage 2 prompt issued, not yet executed.**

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

---

## Completed and verified

| # | Item | Evidence |
|---|---|---|
| 1 | LSEG desktop session works | `OpenState.Opened`, `localhost:9000` handshake, 3 Dec 2026 |
| 2 | Indian news retrievable | 440 Reuters India stories on 1 Dec 2026, 325 during the NSE session |
| 3 | Query filters verified | `(G:5B) AND (M:3F) AND source:RTRS` returned 10 of 10 Reuters |
| 4 | Story metadata retrievable | `subject_codes` read via `ld.content.news.story.Definition()` |
| 5 | Historical paging works | `order_by="oldToNew"` steps forward correctly |
| 6 | Instrument resolution | `ld.discovery.search` returns RIC plus PermID |
| 7 | Constituents | NIFTY 50, BANKNIFTY 14, FINNIFTY 20 |
| 8 | Fundamentals | `HDBK.NS`: P/E 16.53, net income 760.26 bn, market cap 13.31 trn |
| 9 | Weights derived | HDFC 11.39%, ICICI 9.85%, Reliance 7.58%, ordering matches index |
| 10 | Index levels | `.NSEI` 25,670; `.NSEBANK` 63,785.55; `.NIFTYFIN` 28,635.3; `.BSESN` 83,630.69 |
| 11 | Contract facts | From NSE bhavcopy: lots 65 / 30 / 60 / 20; expiry structure confirmed |
| 12 | Daily options history source | NSE bhavcopy URL verified, 38,004 rows for 1 Dec 2026 |
| 13 | Broker decision | Dhan sandbox approved as forward-test venue |
| 14 | Architecture | 22-agent design complete, `docs/AGENT-ARCHITECTURE.md` |
| 15 | House rules | `rules.md` v1.0 with verified LSEG syntax appendix |
| 16 | Roadmap | `docs/ROADMAP.md`, ten stages with gates |

---

## Current working implementation

There is no application code. This is deliberate.

What exists is documentation and verified capability:

```
News Sentiment Trading Bot/
├── README.md
├── rules.md
├── PROJECT_STATE.md
├── .env                        (gitignored, not yet)
└── docs/
    ├── ARCHITECTURE.md         system design, risk rules, timeline
    ├── AGENT-ARCHITECTURE.md   22 agents, contracts, authority
    ├── ROADMAP.md              ten stages and gates
    ├── VERIFICATION.md         LSEG capability tests
    ├── LSEG-SYNTAX.md          corrected access patterns
    ├── MARKET-DATA.md          broker, historical data
    └── PREFLIGHT.md            entitlement checks
```

No `src/`, no tests, no Git repository yet. Those are Stage 2.

---

## Outstanding

### Immediate, Stage 2

1. Create folder structure per `docs/ARCHITECTURE.md` section 8.2
2. `pyproject.toml` with pinned dependencies
3. `.gitignore`, and verify `.env` is not tracked
4. Initialise Git, connect GitHub remote, first push
5. CI workflow: lint and tests on push
6. Implement and test laptop scheduling with `pythonw.exe`, no console window
7. Verify the scheduled task fires with the lid closed

### Blocked

| Item | Blocked by |
|---|---|
| MegaBull integration | No API documentation, key rejected. Parked by user. |
| SENSEX constituents | `NotEntitled PE(9223)` on `0#.BSESN` |
| Intraday options backtest | No historical source. Requires forward recording from Stage 5. |

### Awaiting user decision

1. **Dhan sandbox starting balance.** Not documented. Query `GET /fundlimit` with a sandbox token to find it. It does not affect sizing, which uses intended live capital instead.
2. **Shadow agent logging depth.** Full proposals, or counts only?

---

## Known limitations

| # | Limitation | Consequence | Workaround |
|---|---|---|---|
| 1 | No options data in LSEG, any market | Broker supplies chains, quotes, Greeks | Dhan sandbox |
| 2 | No India VIX in LSEG | Volatility regime from broker or computed | Broker quote |
| 3 | No streaming news | 20 s poll is the floor | Accept, measure, report honestly |
| 4 | No MRN sentiment tags | Custom classifier required | One model call per story |
| 5 | Reuters market wraps carry no sector or entity codes | Sector intersection does not fire on them | Signal built on company stories |
| 6 | `G:5B` is India-weighted, not India-only | Pulls cricket and neighbouring markets | `source:RTRS` plus entity filter |
| 7 | Template code sets on BSE and RBI feeds | Codes carry no signal | Exclude by source |
| 8 | Metadata enrichment lag on breaking stories | Signal arrives after the price move | Trade clusters, not headlines |
| 9 | Daily bhavcopy only | Cannot support an honest intraday backtest | Record chains forward from Stage 5 |
| 10 | Sizing basis is 15 lakh, not sandbox balance | Sandbox funds are simulated; sizing against them invalidates the test | `capital_inr` = intended live capital |
| 13 | SENSEX has no LSEG constituents | Group runs on a static list verified against BSE factsheet | Shadow until verified |
| 11 | Workspace is laptop-bound | No server deployment, no GitHub runner access | Task Scheduler on the laptop |
| 12 | Session dies if Workspace closes or sleeps | Entries halt mid-session | Health probe, broker-side stops |

---

## Last successful test

**3 December 2026, approximately 08:20 IST.**

Computed NIFTY 50 weights from free-float market cap and compared the ordering against the published index.

```
HDFC Bank     11.39%
ICICI Bank     9.85%
Reliance       7.58%
Bharti Airtel  5.17%
L&T            3.98%
State Bank     3.86%
Axis Bank      3.65%
Infosys        3.39%
```

Result: ordering matches. Weight derivation accepted.

No application test has been run, because there is no application.

---

## Exact next step

**Stage 2 prompt issued, awaiting execution by the build task.**

Prompt file: `prompts/STAGE-02-STRUCTURE.md`

The build task must read `rules.md` and `PROJECT_STATE.md` before starting, then follow the prompt exactly. The stage is complete only when all nine items in section 7 of that prompt are demonstrated, including a green CI run and a scheduled heartbeat that fires with the laptop lid closed.

Two decisions remain open and neither blocks Stage 2, which is structure only. They become relevant at Stage 5:

1. SENSEX build position: second as specified, or fourth given the entitlement gap.
2. Shadow agent logging depth: full proposals or counts only.
