STAGE 2 — PROJECT STRUCTURE AND GITHUB SETUP

READ FIRST (before any action):
1. rules.md
2. PROJECT_STATE.md
3. docs/ROADMAP.md — Stage 2 only
Then state in one line: current stage, last passing test, next step. If it does not match, stop and report.

PATHS
Project: C:\Users\gurus\OneDrive\Documents\HKUST\News Sentiment Trading Bot
Repo:    https://github.com/Gurusharan-Fintech/News-Sentiment-Trading-Bot
Python:  C:\Users\gurus\.venvs\lseg-trader\Scripts\python.exe
Do not create a venv inside the project. It sits outside OneDrive on purpose.

OBJECTIVE
A repo that clones, installs and runs, with CI, secret hygiene, and a proven laptop scheduler.
Stage 2 ends when scheduling is demonstrated, not when files exist.

BUILD

[1] TREE — create exactly this
.github/workflows/ci.yml
config/{base,paper,live,indices,risk}.toml
scripts/{heartbeat.py,register_task.ps1}
src/app/{__init__.py,main.py,config.py,session.py}
tests/{__init__.py,conftest.py,test_config.py}
data/db/.gitkeep  data/cache/.gitkeep  logs/.gitkeep
.env.example  .gitignore  pyproject.toml  LICENSE
Exists already: .env (never commit), README.md, rules.md, PROJECT_STATE.md, docs/, prompts/
Do NOT create the ~40-module tree from docs/ARCHITECTURE.md 8.2. Later stages own those.

[2] pyproject.toml
Python 3.13. Pin: lseg-data==2.1.1, pandas==2.3.3, numpy==2.5.5, python-dotenv==1.2.4,
pydantic 2.*, pydantic-settings 2.*, structlog 24.*, APScheduler 3.10.*, keyring 25.*,
pytest 8.*, ruff 0.*
[tool.pytest.ini_options] markers = ["live: needs a live LSEG session"]; addopts = "-m 'not live'"
[tool.ruff] line-length = 100, target-version = "py313"
CI has no Workspace. Tests must pass with no session and no network.

[3] .gitignore
.env, .env.*, !.env.example, *.db*, data/db/*, data/cache/*, logs/*, __pycache__/,
.pytest_cache/, .ruff_cache/, .venv/, venv/, *.egg-info/, .DS_Store, Thumbs.db
Add !.gitkeep exceptions for data/db, data/cache, logs.

[4] .env.example — placeholders only, no values
LSEG_API_KEY=
DHAN_CLIENT_ID=
DHAN_ACCESS_TOKEN=
Do not carry MEGA_BULL_API_KEY forward. That broker is parked.

[5] config/base.toml
[app]      name="lseg-news-trader", timezone="Asia/Kolkata", environment="paper"
[news]     poll_interval_s=20, max_signal_age_s=120, max_quote_drift_pct=0.3,
           query_base="(G:5B) AND source:RTRS"
[session]  health_check_interval_s=30, call_timeout_s=5, reconnect_backoff_s=[2,5,10,30,60]
[market]   open_time="09:15", last_entry_time="14:15", square_off_time="15:12", close_time="15:30"

[6] config/indices.toml — VERIFIED VALUES. Do not invent or adjust.
nifty      ric=".NSEI"      chain="0#.NSEI"      lot_size=65  weekly="Tuesday"   tradable=true   shadow=false
banknifty  ric=".NSEBANK"   chain="0#.NSEBANK"   lot_size=30  weekly="none"      tradable=false  shadow=true
finnifty   ric=".NIFTYFIN"  chain="0#.NIFTYFIN"  lot_size=60  weekly="none"      tradable=false  shadow=true
sensex     ric=".BSESN"     chain="0#.BSESN"     lot_size=20  weekly="Thursday"  tradable=false  shadow=true  constituents_available=false
Header comment: lot sizes from NSE bhavcopy 2026-12-01. Re-read from broker instrument master at runtime.

[7] config/risk.toml
[limits] capital_inr=1500000, risk_per_trade_pct=0.75, max_premium_per_trade_pct=2.0,
         max_concurrent_positions=2, max_positions_per_cluster=1, max_trades_per_day=4,
         daily_loss_halt_pct=1.5, consecutive_loss_halt=3, consecutive_reject_halt=2
[stops]  premium_stop_pct=35.0, premium_backstop_pct=40.0, target_pct=70.0,
         partial_target_pct=40.0, time_stop_min=90
[feed]   stale_block_s=3, stale_flatten_s=30
[vix]    band_1=13, band_2=17, band_3=22, size_multiplier=[0.75,1.0,0.5,0.0]
Comment above [limits]: capital_inr is the SIZING BASIS, representing intended live capital.
It is NOT the Dhan sandbox balance. Sizing against sandbox virtual funds would produce trades
that cannot be funded with real money and would invalidate the forward test.

[8] config/paper.toml and config/live.toml
paper: environment="paper", broker="dhan_sandbox"
live:  environment="live",  broker="dhan", plus comment: live requires explicit written approval (rules.md 1.9)

[9] src/app/config.py
pydantic-settings loader. base.toml then environment override. Typed models. One entry point: load_config(env).
Fail loudly with a readable error on missing or out-of-range values. No silent defaults.

[10] src/app/main.py
--check only: load config, print environment, timezone, per-index tradable/shadow, capital, risk limits. Exit 0.
Any other argument: usage, exit non-zero. No trading logic.

[11] src/app/session.py
Stubs only. open(), health_check(), close() raising NotImplementedError. Docstring points to Stage 3.

[12] scripts/heartbeat.py
Append one line to logs/heartbeat.log: ISO timestamp in IST plus pid. Exit.
Exists only to prove the scheduler works before the bot exists.

[13] scripts/register_task.ps1
Create Windows task "LSEGNewsTrader-Heartbeat" running heartbeat.py via pythonw.exe.
Working directory = project root. Enable "wake the computer to run this task" and
"run as soon as possible after a missed start". Time parameterised for testing.

[14] tests
conftest.py: temp config dir fixture, loaded config fixture.
test_config.py asserts: load_config("paper") succeeds and environment=="paper"; nifty.lot_size==65 and
tradable True; the other three tradable False and shadow True; capital_inr==500000;
max_concurrent_positions==2; a corrupted config raises rather than silently defaulting.
Every test passes with no network and no LSEG session.

[15] .github/workflows/ci.yml
On push and pull_request to default branch. ubuntu-latest, Python 3.13, pip cache.
Install project, run ruff check ., then pytest.
If lseg-data fails to install on Linux: do not delete it. Move it behind an optional extra, keep unit
tests import-safe, and record the exact error in PROJECT_STATE.md.

[16] GIT AND GITHUB
git init if needed. Default branch main. .gitignore before first add. Verify .env untracked.
Check whether the repo exists and is empty. If empty: add origin, push.
If it has content: fetch, inspect, report, ASK. Never force push, never rewrite history.
Auth via gh auth login or the OS credential manager. NEVER put a token in a file, URL, commit message
or repo config. If gh is unavailable, stop and report.
Commit in logical units. Not one commit called "initial".

DO NOT BUILD
LSEG session logic beyond the stub · news retrieval · sentiment · agents · broker adapter ·
DB schema beyond the empty directories · dashboard · Docker or Kubernetes · any GitHub Actions
workflow that runs the trading system · requirements.txt alongside pyproject.toml.

GITHUB ACTIONS IS ALREADY DECIDED — DO NOT RE-INVESTIGATE
It cannot run this system: five-minute minimum cron, delayed and droppable runs under load, and a
hosted runner cannot reach localhost:9000 where the LSEG session lives.
Execution plane = laptop, Task Scheduler plus pythonw, no console window.
Control plane = GitHub, CI plus tests plus backtests plus liveness alerting.
Your job is to implement and prove laptop scheduling.

VERIFY — run all, paste real output
1  git status; git log --oneline
2  git log --all --full-history -- .env        -> must return NOTHING
3  git ls-files | grep -i env                  -> only .env.example
4  clone to /tmp, ls -la                       -> tree matches, no .env
5  python -m src.app.main --check              -> paper / Asia/Kolkata / NIFTY tradable / 500000
6  python -m pytest -v                         -> all pass, none skipped for missing LSEG
7  push, paste the green CI run URL            -> green locally is not green in CI
8  schtasks /query /tn "LSEGNewsTrader-Heartbeat" /v /fo LIST
   set the time two minutes ahead, CLOSE THE LID, then tail -5 logs/heartbeat.log
   -> timestamped line, lid closed, NO terminal window appeared. Report the measured delay.
9  OneDrive: is .git inside the synced set? Record the risk. Do not move the project.

COMPLETE WHEN, all demonstrated
Tree matches · --check correct · tests pass locally and in CI · CI URL provided · .env never
committed · clean clone works · heartbeat fired lid-closed with no window and delay measured ·
PROJECT_STATE.md updated · README covers clone, install, configure, verify.

DOCUMENT
PROJECT_STATE.md: stage status, files created, interpreter path, task name, measured delay, OneDrive
finding, deviations, next step = Stage 3.
README: clone, install, configure, verify. Short.

NEVER
Commit secrets · fabricate test, CI or scheduling output · put LSEG in the test path · build outside
the scope above · create the 8.2 module tree · force push · mark complete if any verification failed.

REPORT
1 tree from git ls-files · 2 --check output · 3 pytest output · 4 CI URL · 5 heartbeat line and
measured delay · 6 OneDrive finding · 7 anything in this prompt that was wrong, unclear or
impossible. Item 7 matters most. Say it plainly rather than working around it silently.
