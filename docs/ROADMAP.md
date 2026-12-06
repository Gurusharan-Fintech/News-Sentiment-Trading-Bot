# Roadmap

Ten stages, in the order given. This document defines what each stage builds, what it must not build, and how it is proven complete.

Read `rules.md` first. Agent design is binding in `docs/AGENT-ARCHITECTURE.md`.

---

## V2 research branch, not a roadmap stage

The sentiment-only V2 pivot is a separate research branch. It is not Stage 9,
Stage 10 or Stage 11, and the next prompt must not be described as a roadmap
stage. Stage 8 remains STOP across all four immutable reports. Stage 9 dashboard
and Stage 10 Dhan sandbox forward test remain blocked by that STOP.

The V2 active contract has four agents: NIFTY sentiment, BANKNIFTY sentiment,
FINNIFTY sentiment, and Main verification and execution. SENSEX is historical
evidence only and has no active config, route, runtime path, test target, report
target, prompt target or future work. The staged plan below remains the
historical roadmap, not the V2 build sequence.

---

## How this plan is used

A separate build task executes the work. This document is the contract between the planning role and the build role.

Every stage has a **gate**. The gate is not a checklist of intentions, it is a demonstration. If the gate cannot be shown, the stage is not finished, regardless of how much code exists.

Stages are sequential. No stage begins while the previous gate is unmet.

---

## Stage map

| Stage | Name | Depends on | Produces |
|---|---|---|---|
| 0 | Research and verification | — | **Complete** |
| 1 | House rules and governance | 0 | `rules.md`, `PROJECT_STATE.md` |
| 2 | Project structure and GitHub | 1 | Repo, structure, CI, scheduling decision |
| 3 | LSEG connectivity | 2 | Verified live session, connectivity report |
| 4 | Pre-market news agent | 3 | 09:00 IST report, no execution |
| 5 | Intranet agent architecture | 4 | 22 agents, event bus, latency logging |
| 6 | Central monitoring | 5 | Oversight, veto, collapse, recovery |
| 7 | Index groups in sequence | 6 | NIFTY → SENSEX → BANKNIFTY → FINNIFTY |
| 8 | Historical data and backtest | 7 | Validated data, backtest results |
| 9 | Backtest dashboard | 8 | Visual report |
| 10 | Forward test | 9 | Paper trading on Dhan sandbox |

---

## Stage 0 — Research and verification

**Status: complete.**

Delivered:

| Document | Contents |
|---|---|
| `docs/ARCHITECTURE.md` | System design, risk rules, operational timeline |
| `docs/AGENT-ARCHITECTURE.md` | The 22-agent structure, contracts, authority |
| `docs/VERIFICATION.md` | LSEG capability test results |
| `docs/LSEG-SYNTAX.md` | Corrected access patterns, constituent map |
| `docs/MARKET-DATA.md` | Broker decision, historical data sources |
| `docs/PREFLIGHT.md` | Entitlement checks |

Verified negatives that shape every later stage: no LSEG options data, no India VIX, no streaming news, no SENSEX constituents, no sentiment tags.

---

## Stage 1 — House rules and governance

**Objective.** Create the two documents that govern every later session.

**Deliverables.**

- `rules.md` — house rules, including the complete verified LSEG syntax appendix
- `PROJECT_STATE.md` — current stage, completed work, known issues, exact next step

**Note on seeding.** Both files already exist, written by the planning role, because the LSEG syntax in section 3 of `rules.md` was discovered by live testing and exists nowhere else. The build task's job is to **adopt and maintain** them, not to recreate them from scratch.

**Gate.**

1. A fresh session opens the repository, reads `rules.md` and `PROJECT_STATE.md`, and correctly states the current stage, the last passing test and the next step without being told.
2. `rules.md` contains a working syntax for: session, headlines, story metadata, query filters, instrument resolution, constituents, weights, fundamentals, index levels.
3. `PROJECT_STATE.md` has every field populated. No placeholders.

**Risks.** The state file going stale is the single most likely governance failure. Mitigation is in `rules.md` section 7.

---

## Stage 2 — Project structure and GitHub

**Objective.** A repository that can be cloned and run, with version control and CI, and a settled answer on automation.

**Deliverables.**

- Folder structure matching `docs/ARCHITECTURE.md` section 8.2
- `pyproject.toml` or `requirements.txt` with pinned versions
- `.gitignore` covering `.env`, `data/`, `logs/`, `__pycache__`, `*.db`
- `README.md`, `LICENSE`, entry point stubs
- Git initialised, GitHub remote connected, initial push
- CI workflow running lint and tests on push
- A written automation decision, recorded in `PROJECT_STATE.md`

**On automation, the answer is already known and must not be re-litigated.**

GitHub Actions cannot run this system. Minimum cron interval is five minutes, scheduled runs are delayed and can be dropped under load, and a hosted runner is a datacentre container that cannot reach `localhost:9000` where the LSEG session lives.

So: **execution on the laptop, control on GitHub.** Windows Task Scheduler starts the process at 08:45 with a wake timer, using `pythonw.exe` or a Windows service so no terminal window appears. GitHub runs CI, tests, backtests and a liveness check that alerts if the laptop failed to report in.

The build task's job in this stage is to implement that split and prove the scheduling works, not to investigate whether GitHub could do it.

**Gate.**

1. `git clone` into a clean directory, install, and the test suite runs.
2. CI is green on a pull request.
3. A scheduled task fires at a test time with the lid closed, and no terminal window appears.
4. `.env` is provably not tracked. `git log --all --full-history -- .env` returns nothing.

**Risks.** OneDrive and Git conflict on file locks. The repository should not live inside a synced folder if that causes problems, and the venv must stay outside it.

---

## Stage 3 — LSEG connectivity

**Objective.** Prove the session works and characterise it, before any agent depends on it.

**Deliverables.**

- `src/app/session.py` — open, health check, reconnect with backoff, hard timeouts
- `scripts/check_feed.py` — density and source mix for a given day
- A connectivity report appended to `PROJECT_STATE.md`

**Must demonstrate, with real responses:**

1. Session opens, and the state is `OpenState.Opened`
2. Headlines return for `(G:5B) AND source:RTRS`
3. Story metadata returns `subject_codes`
4. Historical paging works with `order_by="oldToNew"`
5. Constituents return for all three NSE indices
6. Fundamentals return for `HDBK.NS`
7. Computed weights sum to 100 and the ordering matches the published index
8. Truncation is detected, not assumed away

**Gate.** A single script that prints all eight, with values from the live API.

> **Amended 2026-12-03.** The gate originally required the script to be run twice
> on different days. That item is withdrawn as over-strict: it tests the calendar,
> not the code, and Stage 4 exercises the same session, paging, metadata and
> discovery paths on every trading day. The script exists and prints all eight.

**Status: complete, 2026-12-03.** `scripts/connectivity_report.py` printed 8 of 8
with live values. One correction came out of this stage: the claim that the
vendor's `count` argument was unreliable was wrong, and `PROJECT_STATE.md`
records both what was believed and what is true.

**Risks.** Session death mid-run. The health check and reconnect path must be tested by killing Workspace deliberately.

---

## Stage 4 — Pre-market news agent

**Objective.** The first functional agent. 09:00 IST, overnight and previous-session news, structured report. No trading.

**Scope.** Overnight window is previous close 15:30 IST to 09:00 IST, which is 10:00 UTC to 03:30 UTC. Because the API filters on date, request the previous calendar date and filter client-side on `versionCreated`.

**Deliverables.**

- News retrieval for the four indices, filtered to Reuters
- Routing of stories to indices by constituent PermID and sector code
- Preliminary sentiment per story, one model call each, cached
- Structured report: per index, story count, net sentiment, dominant drivers, notable entities
- Stored in SQLite

**Gate.**

1. Runs at 09:00 IST and completes before 09:15.
2. The report names real stories from the actual overnight window, with timestamps in IST.
3. Every story in the report has resolved `subject_codes`. Unresolved stories are counted separately, not silently included.
4. Duplicate suppression works: a BRIEF twin and a CJK translation do not count twice.
5. Re-running the same date produces an identical report. Determinism is proven here, not later.

**Status: complete, 2026-12-03.** The first closure was withdrawn because the
09:00 timer had never been exercised and the health probe produced false
failures. Both were fixed and proven in the close-out: `--report-at HH:MM`
demonstrated the scheduled, single-fire, session-date and late-start cases from
real runner logs; health is typed as OK/SLOW/CLOSED, with SLOW never
reconnecting; each index reports `story_count` and `thin_evidence`; page overlaps
are collapsed before any metadata call. Two replays of 2026-12-03 are
byte-identical. The live 09:00 firing on 2026-12-04 is a final confirmation, not
a blocker.

**Risks.** Sentiment quality. Do not tune it in this stage. The gate is about plumbing and determinism, not accuracy.

---

## Stage 5 — Intraday agent architecture

**Objective.** The 22-agent structure, event-driven, running from 09:15 to close, with latency measured at every hop.

**This stage builds the skeleton, not the strategy.** All four groups exist. NIFTY, BANKNIFTY and FINNIFTY are enabled on the dry-run decision path. SENSEX runs in shadow only, because no constituent list is entitled. No forward test or live order is authorised by this stage.

**Architecture conformance is mandatory.** Build exactly what `docs/AGENT-ARCHITECTURE.md` specifies:

| Agent | Count | Implementation |
|---|---|---|
| Sentiment | 4 | One classification per story, cached; Stage 5 uses the deterministic lexicon, not an LLM |
| Risk Analysis | 4 | Mechanical checks, hard veto |
| Decision | 4 | Thresholds and RSI veto |
| Position Calculation | 4 | Arithmetic over the chain |
| Main Index | 4 | Stateful approval |
| Central Main | 1 | Stage 5 clearance gate only; collapse and ledger are Stage 6 |
| Place Trade | 1 | Broker adapter, exits |

One process, `asyncio`, in-process queue, SQLite as the durable boundary. Not twenty-two processes.

**Latency requirements, stated as measurable targets.**

| Segment | Target |
|---|---|
| Poll interval | 20 s |
| Story to `StorySentiment` | under 800 ms |
| Cluster formed to `TradeProposal` | under 500 ms |
| Approval to order submission | under 400 ms |
| **Signal to order, p50** | **under 60 s** |
| **Signal to order, p95** | **under 180 s** |
| Maximum signal age at order time | 120 s, else reject |
| Maximum quote drift from proposal price | 0.3%, else re-price or abandon |

The first four are engineering. The last four are dominated by LSEG's own delivery and metadata enrichment, which is outside our control. Measure both and report them separately. Never claim sub-second end-to-end.

**On "event-driven rather than polling":** internally yes, externally no. LSEG has no push. The vendor boundary is a 20 second poll by necessity. Say so rather than pretending otherwise.

**Gate.**

1. All 22 agents instantiate and are addressable.
2. A synthetic story injected into the bus produces a `TradeProposal` and an `IndexDecision` within the latency targets.
3. Every hop writes a latency record with a timestamp.
4. Replay of a stored session reproduces every decision byte-identically.
5. Killing the process mid-session and restarting enters recovery, reconciles, and opens no new positions until flat.
6. A stale signal is rejected with reason code, demonstrated by freezing the clock.

**Risks.** This is the stage where the design either holds or collapses into ceremony. If any agent other than Sentiment ends up calling a model, the latency and determinism gates will fail, which is the intended outcome.

---

## Stage 6 — Central monitoring

**Objective.** Oversight, independent risk veto, collapse, recovery, performance ledger.

**Deliverables.**

- Portfolio risk book and limits, enforced in code before order submission
- Collapse by `driver_key`, with `COLLAPSED_INTO` recorded
- Conflict rule: same driver, opposite signs, reject both
- Health monitoring for LSEG, broker, and every agent
- Safe recovery procedures, with the rule that no agent rewrites trading logic
- Per-agent performance ledger: proposals, approvals, rejections, veto rate, latency, realised outcome
- Alerting on unresolved failures

**Gate.**

1. Three simultaneous proposals on one `driver_key` collapse to one position at single-trade size, demonstrated with fixtures.
2. Two proposals on one driver with opposite signs are both rejected.
3. A limit breach is blocked before the order reaches the broker, proven by an intercepted order log.
4. Killing the LSEG session mid-run halts entries but does not halt exit management.
5. The ledger produces a per-agent summary from a week of stored decisions.

---

## Stage 7 — Index groups in sequence

**Objective.** NIFTY, then BANK NIFTY, then FIN NIFTY, then SENSEX. Each complete and tested before the next.

**Order confirmed by the user, 3 December 2026.** SENSEX moved from second to fourth.

The reason the reorder is right: SENSEX is the weakest of the four on verified capability. It has no constituent entitlement (`NotEntitled PE(9223)`), BSE options history sits behind an anti-bot page, and it correlates at roughly 0.99 with NIFTY. Building it second would mean spending a full stage on the group that can be validated least.

Building it last means the other three are proven first, and SENSEX inherits working components rather than establishing them.

**SENSEX will run on a static constituent list** maintained in `config/indices.toml`, because LSEG cannot supply one. That list must be verified against the BSE published factsheet before the group is enabled, and the file must carry a `last_verified` date.

**Per-group gate, applied four times.**

1. Group runs against live news for one full session without error.
2. Proposals are produced, and each is explainable from stored inputs.
3. Shadow decisions are logged for groups not enabled for trading.
4. Group-specific config is separate and does not leak into other groups.
5. Regression tests from earlier groups still pass.

---

## Stage 8 — Historical data and backtest

**Objective.** Validate the strategy against history, honestly.

**Data reality, already established. Do not re-investigate from zero.**

| Data | Source | Status |
|---|---|---|
| News and metadata | LSEG | 15 month history depth |
| Index prices | LSEG | Available |
| Constituent prices | LSEG | Available via resolved RICs |
| Fundamentals | LSEG | Available |
| **Options prices, daily** | **NSE bhavcopy** | Verified working, all contracts, OI included |
| **Options prices, intraday** | **Not available free** | Must be cached forward from day one |
| India VIX | Broker | Not in LSEG |

**The honest constraint.** Bhavcopy is one OHLC per contract per day. The strategy holds 30 to 120 minutes. Daily bars cannot see path, spread, or whether a stop was hit before a target. So:

- **Backtest stage one: daily resolution.** One question only: does a news cluster predict the sign of the next session's index move? If no, stop, and do not buy intraday data.
- **Backtest stage two: intraday.** Requires option chain history, which must be recorded going forward. Begin recording in Stage 5, not Stage 8.

Costs: brokerage, STT, exchange charges, GST, stamp, and slippage of 0.3 to 0.6 percent per side for NIFTY at-the-money.

**Gate.**

1. Data validation report: timestamp coverage, missing days, contract continuity, lot size changes.
2. Stage one backtest result with a stated hit rate and confidence interval.
3. Every trade in the backtest is reproducible from stored inputs.
4. Costs and slippage are applied, and their share of gross edge is reported.
5. The look-ahead bias from post-publication code enrichment is quantified, not ignored.

---

## Stage 9 — Dashboard

**Objective.** Visualise methodology, trades and performance.

**Do not start before Stage 8's gate.** The design and layout will come from you at that point.

**Minimum content:** methodology, news-to-signal conversion, per-trade detail, equity curve, drawdown, win rate, performance by index, performance by regime.

---

## Stage 10 — Forward test

**Objective.** Live data, simulated fills, no real capital.

**Venue: Dhan sandbox.** Confirmed and approved. MegaBull remains blocked pending documentation, and the roadmap's own condition applies: if it cannot support Indian options, use the alternative. That alternative is Dhan.

**Gate.**

1. Broker adapter verified against the sandbox: place, modify, cancel, partial fill, reject, position reconciliation.
2. Twenty sessions, no unhandled exception.
3. Every order reconciles against broker positions at end of day.
4. Kill switch exercised deliberately and successfully.
5. Latency distribution reported from live sessions, compared against the Stage 5 targets.
6. Written summary of what the system did and did not prove.

**Live trading is not authorised by this roadmap.** It requires separate explicit approval, after shadow trading, with real capital at risk.

---

## Cross-cutting: how every stage must conform to the agent architecture

`docs/AGENT-ARCHITECTURE.md` is binding. Any deviation is a decision that must be argued and recorded.

The five rules that must hold in every stage:

1. **One model call per story, in the Sentiment Agent.** Nothing else calls a model.
2. **Risk Analysis is mechanical.** Eight checks, each a boolean with a reason code. Hard veto.
3. **Nothing resizes upward.** Risk, central and the index agent can only reduce.
4. **Central collapses.** Not veto only. Opposite signs on one driver means reject both.
5. **Exits bypass approval.** The levels were approved at entry. Re-approving them under stress turns a stop into a hope.

---

## Deviations from the brief, and why

| Brief says | Reality | Recommendation |
|---|---|---|
| GitHub Actions triggers 09:00 and 09:15 | Cannot reach localhost:9000, delayed, 5 min minimum | Laptop executes, GitHub controls |
| Event-driven rather than polling | LSEG has no push | Poll at the boundary, event-driven inside |
| Stage 10 uses MegaBull | API blocked, no docs | Dhan sandbox, as already agreed |
| Stage 8 uses LSEG for history | No options data in LSEG | LSEG for news and prices, NSE bhavcopy for options |
| Build all four index groups | Three active dry-run groups on a 15,00,000 sizing basis; SENSEX shadow | Build four, run three active, shadow SENSEX |
| Stage 7 builds SENSEX second | No constituent entitlement, BSE data blocked | **Resolved: SENSEX moved to fourth** |

---

## Prompt protocol

Every implementation prompt generated for the build task will contain, without exception:

1. **Read first** — instruction to read `rules.md` and `PROJECT_STATE.md` before any action
2. **Stage and objective** — which stage, and what this specific prompt achieves
3. **Scope** — what to build, and explicitly what not to build
4. **Inputs** — files to read, existing modules to reuse
5. **Expected outputs** — files created, functions exposed, schemas
6. **Verification** — the exact commands or checks that prove it works
7. **Completion criteria** — the gate items that must pass
8. **Documentation duty** — update `PROJECT_STATE.md`, commit with a clear message
9. **Prohibitions** — no live trading, no unverified endpoints, no fabricated results

Prompts are issued one at a time, on your instruction. This document does not generate them.

---

## Open decisions

1. **SENSEX position in the build order.** Second as specified, or deferred to fourth given the entitlement gaps.
2. **Whether shadow agents log full proposals or only counts.** Full proposals cost storage, counts cost less insight.
3. **Capital review.** Sizing basis is 15,00,000 for three active dry-run groups. No live capital is authorised.
