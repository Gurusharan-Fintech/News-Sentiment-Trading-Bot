# LSEG News-to-Signal Intraday Options Bot

Researches LSEG news for three Indian indices and writes deterministic dry-run decisions. No broker API or live trading is active.

Indices: NIFTY 50, BANK NIFTY, FIN NIFTY.
Session: 09:00 activation, 09:15 monitoring, 15:12 square-off, IST.
Status: V2 sentiment-only research branch. Stage 8 is STOP; dashboard and forward test remain blocked.

## Current direction

The active research branch is **sentiment-only V2**. It has three index
sentiment agents, NIFTY, BANKNIFTY and FINNIFTY, and one Main verification and
execution agent. SENSEX is no longer part of active work. It remains in
historical reports and evidence only.

The sections below describe the earlier architecture and are retained for
audit. Stage 8 is STOP; Stage 9 and Stage 10 remain blocked.

House rules: [`rules.md`](rules.md). Stage gates: [`docs/ROADMAP.md`](docs/ROADMAP.md). Full design: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md). Current state: [`PROJECT_STATE.md`](PROJECT_STATE.md).

---

## Quick start

### Clone

```powershell
git clone https://github.com/Gurusharan-Fintech/News-Sentiment-Trading-Bot.git
cd News-Sentiment-Trading-Bot
```

### Install

Python 3.13. The virtual environment sits outside the repository on purpose: OneDrive file locks and thousands of pointless uploads (`rules.md` 3.1).

```powershell
C:\Users\gurus\.venvs\lseg-trader\Scripts\python.exe -m pip install -e ".[dev]"
```

### Configure

```powershell
Copy-Item .env.example .env
```

Fill in `.env`. It is gitignored and must stay that way. Trading parameters live in `config/*.toml`; `.env` holds credentials only. `LSEG_API_KEY` is a placeholder for a platform session, which this account does not have. Desktop mode authenticates through the running Workspace app and needs no key (`rules.md` 3.2).

### Verify

```powershell
python -m src.app.main --check    # resolved paper config, exit 0
python -m pytest -v               # no network, no LSEG session
python -m ruff check .
```

### Schedule

The execution plane is this laptop. GitHub Actions cannot reach `localhost:9000` and cannot fire below a five minute cron (`rules.md` 6). Register the probe:

```powershell
.\scripts\register_task.ps1 -Time 14:32
schtasks /query /tn "LSEGNewsTrader-Heartbeat" /v /fo LIST
Get-Content logs\heartbeat.log
```

`-Time` takes `HH:mm`, 24 hour, and defaults to 08:45. `-Remove` unregisters. The task runs `scripts\heartbeat.py` through `pythonw.exe`, so no console window appears, and it is registered with wake-to-run and start-when-available.

---

## Layout

```
src/app/     config loader, --check entry point, session stubs
config/      base, paper, live, indices, risk
scripts/     heartbeat probe, Task Scheduler registration
tests/       config, main, session, heartbeat
data/db      SQLite target, empty by design
data/cache   recorded chains target, empty by design
logs/        heartbeat.log, gitignored
.github/     CI: ruff then pytest on push and pull request
```

The earlier structure stage built only the repository skeleton. The module tree in `docs/ARCHITECTURE.md` section 8.2 belongs to the historical staged plan and is not the V2 active layout.

## Continuous integration

`.github/workflows/ci.yml` runs `ruff check .` then `pytest` on Python 3.13, for every push and pull request to `main`. No credentials, no LSEG session, no network. A green run proves the project installs and the config layer validates. It says nothing about market data.

---

## Permanent rules

These are not suggestions. Any change to them is a design decision that must be argued in writing and approved.

### 1. LSEG is the signal source, and the article is the method

**1.1** Relevance is determined by Reuters structured classification codes, not keywords. A story enters the pipeline because it carries the right sector, topic or entity codes. It never enters because a headline contains a word.

**1.2** Reference implementation: "Turning Headlines into Signals", LSEG Developer Community, 27 May 2026. When a design question arises about news handling, that article is the first place to look.

**1.3** Never hard-code the QCode taxonomy. Enumerate it at design time with `tokens.browse()`, validate every code with `tokens.resolve()`, and store the resolved labels so a code change is visible.

**1.4** A story without resolved `subject_codes` does not contribute to a signal. It is logged and skipped. This is what removes the noise the article measured.

### 2. Do not rebuild what LSEG already does

**2.1** Before writing any component that extracts meaning from news, check whether LSEG already publishes it. Classification, entity identity, geography, sector and (under a separate licence) sentiment are LSEG functions.

**2.2** Custom code is justified for exactly one thing: the directional label, +1, 0 or -1, which the article does not provide. Everything else must be shown to be missing before it is built.

**2.3** No component may be added because it is interesting. Every dependency must answer a question that the existing design cannot.

### 3. The tradeable unit is a cluster, not a headline

**3.1** No trade is ever triggered by a single story.

**3.2** The system trades accumulated, classified evidence on one driver. A cluster takes minutes to form, which is why the metadata latency is tolerable.

**3.3** The bot is a drift trader. It does not compete for the first thirty seconds and must never be designed as if it could.

### 4. Direction and intensity are separate

**4.1** `P` is signed direction agreement. `A` is total absolute evidence. They are computed and stored separately.

**4.2** A net score alone is forbidden as an entry condition. It cannot distinguish a balanced noisy day from a quiet one, or heavy consensus from mild agreement.

### 5. Four agents, one risk book

**5.1** The four index agents are four interpretations of one news stream. They are not four diversified strategies and must never be sized as if they were.

**5.2** Proposals carry a `driver_key`. Proposals sharing a driver are collapsed, not summed.

**5.3** Three or more agents agreeing in sign is one position at single-trade size.

**5.4** At most one open position per cluster. Clusters are broad (NIFTY, SENSEX) and financials (BANKNIFTY, FINNIFTY).

**5.5** Central **collapses**, it does not merely veto. Proposals sharing a `driver_key` and a sign become one position, sized as one. The survivors are recorded with `COLLAPSED_INTO`, so the ledger shows what was suppressed.

**5.6** If two proposals on the same `driver_key` disagree in sign, reject both. A driver that pushes two indices in opposite directions is not understood well enough to trade.

### 6. Risk outranks signal

**6.1** Every limit in `config/risk.toml` is enforced in code before an order is sent. A limit that exists only in documentation does not exist.

**6.2** Position size is derived from premium at risk, never from notional and never from a fixed lot count.

**6.3** The stop is placed on the underlying, with a premium backstop. A premium-only stop confuses delta, theta and vega.

**6.4** A protective stop is placed at the broker immediately after every fill. Protection must survive the death of the bot.

**6.5** The default state is `NO_TRADE`. Every exception, timeout, missing input or ambiguous state resolves to no position.

### 7. Contract facts are read, never assumed

**7.1** Lot size, expiry dates, strike intervals and tick size come from the broker instrument master at runtime. Nothing in this repository hard-codes them.

**7.2** Expiry availability differs by index. BANKNIFTY and FINNIFTY are monthly only. Any code path assuming weekly expiries on those two is a defect.

**7.3** A contract that fails the liquidity filter is not traded. Liquidity is never assumed into existence.

**7.4** LSEG supplies news and four index closing levels. It supplies no prices, no option chains, no Greeks and no fills. Every market data input comes from the broker, and daily history comes from the NSE bhavcopy archive. Never write code that expects LSEG to price an option.

**7.5** Daily bhavcopy is not an intraday backtest. One OHLC per contract per day cannot see path, spread, or the order in which a stop and a target were touched. Any backtest that claims intraday results from daily bars is fiction.

**7.6** Option chain history must be recorded from the first day the pipeline runs. Expired contracts cannot be retrieved retroactively, so every day not recorded is permanently lost.

### 8. Every decision is explainable

**8.1** Each decision row stores the inputs, the threshold values used, the config hash, the model version and a reason code.

**8.2** Any decision must be replayable from stored data. If replay does not reproduce the verdict, that is a defect, not a curiosity.

**8.3** A rejection is a success. A day of twelve rejections and one trade is a good day and the log must read that way.

### 9. Fail loudly, fail small

**9.1** Any unhandled exception stops entries for the day. It does not retry into the market.

**9.2** A monitoring gap over five minutes means no entries for the rest of the day.

**9.3** Stale feed and quiet day are different states and must be distinguished by baseline, not by assumption.

**9.4** `UNKNOWN` order state never auto-retries. It resolves only by reconciliation, and the broker is always right.

### 10. Verify, do not assume

**10.1** No capability may be relied upon because it seems likely. Every LSEG feature is either documented, tested against your own entitlement, or marked unavailable.

**10.2** Workspace access does not imply streaming news, sentiment scores, option Greeks or platform session rights. Each is a separate entitlement.

**10.3** Regulatory compliance precedes live trading. SEBI algo registration, static IP whitelisting and order tagging are prerequisites, not paperwork to do later.

### 11. Testing gates

No stage may be skipped and no stage may be shortened because results look good.

```
dry run  ->  paper  ->  shadow (1 lot)  ->  live small  ->  live
```

Each gate is defined in `docs/ARCHITECTURE.md` section 7. Live trading before shadow trading is forbidden.

### 12. Backtesting is a gate, not a feature

**12.1** No live order before a backtest that includes the post-publication enrichment bias.

**12.2** A backtest that only works with sub-60-second entry is a latency backtest and is fiction.

---


## What this project is not

- Not a high-frequency system. It polls, it waits for clusters, it trades drift.
- Not a prediction engine. It constructs a signal and measures it, exactly as the source article does.
- Not a diversified portfolio. It is one correlated view on Indian equities, expressed through options.
- Not a substitute for the broker's risk controls. It sits on top of them and assumes they may fail.
