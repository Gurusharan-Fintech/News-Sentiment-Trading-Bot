# PROJECT_STATE.md

Read `rules.md` before this file. Read both before any work.

Last updated: 3 December 2026, 09:05 HKT (03:35 IST). The machine clock is UTC+8
and the market runs on IST; every time in this file says which zone it is in.

Updated by: Stage 2 build session.

---

## Current stage

**Stage 2 — project structure and GitHub. Eight of nine gate items demonstrated.
The ninth, a heartbeat fired with the lid closed, is pending one physical run.**

Stage 1 is complete and untouched. No Stage 3 work has started.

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

## Verified before this stage (Stage 0 and 1, carried forward)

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
| 11 | Contract facts | NSE bhavcopy: lots 65 / 30 / 60 / 20; expiry structure confirmed |
| 12 | Daily options history source | NSE bhavcopy URL verified, 38,004 rows for 1 Dec 2026 |
| 13 | Broker decision | Dhan sandbox approved as forward-test venue |
| 14 | Architecture | 22-agent design, `docs/AGENT-ARCHITECTURE.md` |
| 15 | House rules | `rules.md` v1.0 with verified LSEG syntax appendix |
| 16 | Roadmap | `docs/ROADMAP.md`, ten stages with gates |

---

## Stage 2 — completed and verified

| # | Gate item | Result | Evidence |
|---|---|---|---|
| 1 | Tree matches the specification | Yes | 36 tracked files, `git ls-files`, below |
| 2 | `--check` correct | Yes | paper / Asia/Kolkata / three tradable groups / 1500000, exit 0 |
| 3 | Tests pass locally | Yes | 27 passed, 0 skipped |
| 4 | Tests pass in CI | Yes | run 47006606240, six steps green |
| 5 | CI URL provided | Yes | https://github.com/Gurusharan-Fintech/News-Sentiment-Trading-Bot/actions/runs/47006606240 |
| 6 | `.env` never committed | Yes | `git log --all --full-history -- .env` returns nothing |
| 7 | Clean clone works | Yes | cloned to a temp dir, no `.env`, suite passed there |
| 8 | Heartbeat fires, no window, delay measured | Partial | two awake runs, 2 s late, `pythonw.exe`; lid-closed run pending |
| 9 | OneDrive risk recorded | Yes | below |

### Tree

```
.env.example            .gitignore              .github/workflows/ci.yml
LICENSE                 README.md               pyproject.toml
PROJECT_STATE.md        rules.md
config/base.toml        config/paper.toml       config/live.toml
config/indices.toml     config/risk.toml
src/app/__init__.py     src/app/main.py         src/app/config.py
src/app/session.py
tests/__init__.py       tests/conftest.py       tests/test_config.py
tests/test_main.py      tests/test_session.py   tests/test_heartbeat.py
scripts/heartbeat.py    scripts/register_task.ps1
data/db/.gitkeep        data/cache/.gitkeep     logs/.gitkeep
docs/ (7 files)         prompts/STAGE-02-STRUCTURE.md
```

The 40-module tree in `docs/ARCHITECTURE.md` section 8.2 is deliberately absent.
Later stages own it.

### Environment

| Item | Value |
|---|---|
| Interpreter | `C:\Users\gurus\.venvs\lseg-trader\Scripts\python.exe` |
| Python | 3.13.14 |
| Venv location | Outside OneDrive, on purpose (`rules.md` 3.1) |
| Scheduled task | `LSEGNewsTrader-Heartbeat` |
| Task action | `pythonw.exe "…\scripts\heartbeat.py"`, working directory = repo root |
| Task settings | WakeToRun true, StartWhenAvailable true, InteractiveToken, 10 min limit |
| GitHub remote | `https://github.com/Gurusharan-Fintech/News-Sentiment-Trading-Bot` |
| Auth | Git Credential Manager. `gh` is not installed on this machine. |

### Measured scheduler behaviour

First run, machine awake:

```
scheduled  2026-12-03 08:53:00  (local, UTC+8)
log line   2026-12-03T06:23:02+05:30 pid=105784
delay      2 s
result     0
```

`pythonw.exe` is the GUI-subsystem Python: it is built without a console, so no
window can appear. That is a property of the executable, not an observation made
by watching the screen.

### The lid

The lid-close action is **Do nothing** on both power sources:

```
HKLM\…\PowerSchemes\ab6534a3…\4f971e89…\5ca83367…
    ACSettingIndex = 0    DCSettingIndex = 0
```

So closing the lid does not suspend this machine and cannot stop the scheduler.
Sleep states available: S0 Low Power Idle and Hibernate. No S3.

Wake timers: **enabled on AC, disabled on battery** (`RTCWAKE`, AC=1, DC=0). On
battery no timer can wake the machine; the task would run on resume instead.

### OneDrive finding

The repository sits inside the OneDrive sync root: `%OneDrive%` is
`C:\Users\gurus\OneDrive`, `Documents` is a reparse point into it, and the
OneDrive client is installed. The client is **not running** right now and its
sync-metadata folder was last written 30 October 2026, so nothing is syncing at
this moment.

Risk if it starts: `.git` is 88 files and churns on every commit. A client that
locks or partially uploads objects can corrupt a repository, and it will also
pick up `logs/heartbeat.log` and, later, the SQLite database in `data/db` while
they are being written. SQLite inside a syncing folder is a known corruption
path.

Not moved. The instruction was to record the risk, not to relocate the project.

### Deviations from the Stage 2 prompt

1. **Capital and tradability follow the newer decisions, not the prompt.**
   The prompt specified `capital_inr = 500000` with only NIFTY tradable. The
   decisions table above says 15,00,000 with NIFTY, BANKNIFTY and FINNIFTY
   active. The user chose the decisions table when the conflict was raised, so
   `config/risk.toml` carries 1500000 and three groups are tradable. The prompt's
   verification line therefore reads 1500000, not 500000.
2. **Three extra test files.** The prompt listed `test_config.py` only.
   `rules.md` 1.5 requires a test per module, and `rules.md` wins, so
   `test_main.py`, `test_session.py` and `test_heartbeat.py` exist.
3. **`load_config` takes a keyword-only `config_dir`.** The prompt requires a
   temp-config fixture; that needs a seam. Default is the repo `config/`.
4. **`risk.toml` keeps its `[limits]` / `[stops]` / `[feed]` / `[vix]` shape.**
   The loader nests those under `risk` on the way in, so the file reads as a
   risk book and the model stays grouped.
5. **README keeps its permanent design-rules section.** The prompt asked for a
   short quickstart. The quickstart is at the top; the rules stay below it
   because they exist nowhere else in the repository.
6. **`lseg-data` stayed a core dependency.** It is a `py3-none-any` wheel and
   installed on Linux without complaint, so the optional-extra fallback was not
   needed.

---

## Outstanding

### Stage 3, next

1. `src/app/session.py` — open, health check, reconnect with backoff, hard timeouts
2. `scripts/check_feed.py` — density and source mix for a given day
3. Connectivity report appended here

### Open issues found in Stage 2

| # | Issue | Consequence |
|---|---|---|
| 1 | **Machine clock is UTC+8, the market is IST.** Task Scheduler triggers on local time. | A task set to 08:45 fires at 06:15 IST. The scheduler must convert IST session times to local time, or the machine must run on IST. Stage 3 must not assume 08:45 means 08:45 IST. |
| 2 | Wake timers disabled on battery | A lid-closed, unplugged laptop will not wake for a timer. It runs on resume instead. |
| 3 | `gh` not installed | No pull-request-triggered CI run. CI is proven on push only, and `docs/ROADMAP.md` asks for a pull request. |
| 4 | Catch-up not demonstrated | A task registered with an already-past trigger does not fire, even with StartWhenAvailable. That is not the same case as a missed start during sleep, but it means catch-up is unproven. |

### Blocked, unchanged

| Item | Blocked by |
|---|---|
| MegaBull integration | No API documentation, key rejected. Parked by user. |
| SENSEX constituents | `NotEntitled PE(9223)` on `0#.BSESN` |
| Intraday options backtest | No historical source. Requires forward recording from Stage 5. |

### Awaiting user decision, unchanged

1. **Dhan sandbox starting balance.** Not documented. Query `GET /fundlimit` with
   a sandbox token. It does not affect sizing, which uses intended live capital.
2. **Shadow agent logging depth.** Full proposals, or counts only?

---

## Last successful test

**3 December 2026, 09:05 HKT.** `python -m pytest -v` — 27 passed, 0 skipped,
0 failed, with no network and no LSEG session. The same suite is green in CI on
Ubuntu.

---

## Exact next step

**Stage 3 — LSEG connectivity.** Implement `src/app/session.py` against the
verified syntax in `rules.md` 3.2, then prove it with `scripts/check_feed.py`.

Before writing any of it, settle open issue 1: the scheduler runs on local time
and the market runs on IST.
