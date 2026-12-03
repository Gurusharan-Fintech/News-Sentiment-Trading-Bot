# Preflight

Everything here must pass before implementation begins. These are the checks that decide whether the project is viable, not merely convenient.

Nothing in `docs/ARCHITECTURE.md` should be treated as settled until the corresponding check below has been run against your own entitlement.

Run in order. Stop at the first failure and report it.

---

## Part A: GUI checks, no code

Fastest way to see what your Workspace actually contains. Five minutes.

| # | Action | Pass means | If it fails |
|---|---|---|---|
| A1 | Type `NEWS2.0` in the search bar | News Monitor opens and the query builder shows a q-code or subject-code filter | No q-code filter means the structured approach has no GUI counterpart. Not fatal, but note it. |
| A2 | In NEWS2.0, filter by geography India, run for yesterday | Returns Indian market stories | Record the count. This is your first density reading. |
| A3 | Open `OPW` or `OPR` on NIFTY | Option chain displays with strikes, OI and IV | If the chain is unavailable, LSEG cannot serve the options layer and the broker API must. |
| A4 | Note the delay badge in the OPW header | Tells you real-time versus delayed | Record it exactly. Delayed data changes the strategy. |
| A5 | Type `0#.NSEI` | Constituent list appears | Needed for index weights. If empty, find another route before designing the weighting. |
| A6 | Type `.NSEI DES` and check the data availability field | Confirms index-level entitlement | |
| A7 | Type `SSUM` | Reuters curated summary package opens | Indicates your news package tier. |
| A8 | Check whether any option analytics app shows Greeks (delta, theta) | Greeks available in GUI | If GUI only, Greeks must be computed locally from IV. |

Write down the answers. They are inputs to the design, not trivia.

---

## Part B: API checks

Run in a Python environment with `lseg.data` installed, with Workspace open and logged in.

### B1. Session

```python
import lseg.data as ld
ld.open_session()
print(ld.session.get_open_state())
```

Pass: state is open. Fail: Workspace is not running, not logged in, or the API proxy is not entitled.

### B2. News access

```python
df = ld.news.get_headlines(query="NIFTY", count=5)
print(df.columns.tolist())
print(df.head())
```

Pass: a DataFrame with `headline`, `storyId`, `sourceCode`, indexed by `versionCreated`.
Fail with 403: the API proxy is not entitled, and the whole project stops here.

### B3. Indian news density, the critical one

```python
import pandas as pd
df = ld.news.get_headlines(query="(G:IN)", start="2026-11-01", end="2026-12-01", count=2500)
df["date"] = pd.to_datetime(df.index).normalize()
print(df.groupby("date").size().describe())
print(df["sourceCode"].value_counts().head(10))
```

Answer three questions from the output:

1. How many stories per day on average? Under 20 per day is thin. Under 5 is fatal.
2. What fraction come from `reuters.com` or `newsroom` rather than `social` or `webnews`? This is the article's own test, applied to your feed.
3. Does the returned date range actually cover 1 November to 1 December, or was it silently truncated?

If `G:IN` returns nothing, the code may not exist. Fall back to a named-entity query for a large Indian company and see whether geography codes appear in `subject_codes` at all.

### B4. QCode validity

```python
from newstokens.tokens import tokens
from newstokens.tokens.enums import TokenCategory

for q in ["monetary policy", "earnings", "guidance", "central bank", "equity index"]:
    print(q, tokens.browse(category=TokenCategory.MORE_TOPICS, query=q).head(5))

print(tokens.browse(category=TokenCategory.GEOGRAPHIES, query="India").head(10))
print(tokens.resolve(["B:219", "G:Q"]))
```

Pass: `G:IN` or an equivalent India geography code is confirmed, and at least one monetary-policy or earnings topic code is found.
This is where the code set for each index gets built. Record every code and its resolved label in `config/indices.toml`.

### B5. Story metadata and entity PermIDs

```python
story = ld.news.get_story(df.index[0])
codes = story.data.story.subject_codes
print(codes[:20])
print([c for c in codes if c.startswith("P:")])
```

Pass: `subject_codes` is populated and contains `P:` entries.
The `P:` entries are the hinge of the whole design. They are how a story gets attached to an index constituent. If Indian company stories carry no PermIDs, the weighting model collapses to sector level and the strategy weakens considerably. Report this immediately.

### B6. Entity to instrument mapping

```python
ld.get_data("HDFCBK.NS", fields=["TR.PermID", "TR.CommonName"])
```

Pass: a PermID comes back that you can match against the `P:` codes from B5.
Fail: the news entity and the instrument are not joinable through LSEG, and weights must come from a maintained static table. Acceptable, but it becomes a maintenance task.

### B7. Index constituents and weights

```python
ld.get_data("0#.NSEI", fields=["TR.CommonName", "TR.IndexConstituentWeightPercent"])
```

Pass: names and weights.
Fail: weights come from the index provider's published factsheet, refreshed quarterly, stored in config. Also acceptable. Record which route you used.

### B8. Option chain

```python
ld.get_data(".NSEI", fields=["BID", "ASK", "TR.ImpliedVolatility", "TR.OpenInterest"])
```

Then attempt a chain query for the nearest NIFTY expiry. The exact RIC convention must be discovered, not assumed.

Pass: strikes, expiries, OI and IV are reachable programmatically.
Fail: the options layer moves to the broker API. This is a normal outcome and the architecture allows for it, but it must be decided now rather than at implementation time.

### B9. Streaming news

```python
hasattr(ld.news, "subscribe")
```

Expected `False`. If a subscription method exists, the latency design in section 5.1 can be revisited.

Confirm separately whether your entitlement includes Machine Readable News. If it does, the sentiment classifier in section 5.5 is deleted and MRN sentiment is used instead. This single answer changes the build.

---

## Part C: Environment checks

| # | Check | Pass means |
|---|---|---|
| C1 | Power plan set to never sleep on AC | The laptop cannot sleep mid-session |
| C2 | Windows Task Scheduler wake timer tested with a 5-minute-future dummy task, laptop lid closed | The machine actually wakes. Test it. Do not assume. |
| C3 | `w32tm /resync` then compare against a known time source | Drift under 2 seconds |
| C4 | Workspace left open for a full session without interaction | No idle logout. If it logs out, record the timeout. |
| C5 | A dummy LSEG call every 30 seconds for two hours | No session drop. Record any drop and its cause. |
| C6 | Broker token mint script run at 08:45 for three consecutive days | Succeeds unattended each time |

C2 and C4 are the ones that fail in practice.

---

## Part D: Regulatory checks

| # | Question | Why it matters |
|---|---|---|
| D1 | Does your broker support algorithmic order tagging and a registered algo ID? | Mandatory since April 2026 |
| D2 | Do they accept a static IP registration, and what is the process? | Mandatory for automated order origination |
| D3 | What is the order-rate threshold above which full registration is required? | Four orders a day is far below it, but tagging still applies |
| D4 | Does the broker provide a paper or sandbox environment? | Determines whether stage two of the testing path is realistic |
| D5 | Does your broker permit automated trading on a retail account at all? | Some restrict it. Ask before building. |

---

## What to report back

A single table with pass or fail for A1 to A8, B1 to B9, C1 to C6 and D1 to D5, plus:

1. Stories per day for Indian news, and the Reuters share.
2. Whether `P:` PermIDs appear on Indian company stories.
3. Whether the option chain is reachable by API or must come from the broker.
4. Whether MRN sentiment is entitled.
5. Broker name and algo registration status.

Four of those five answers change the architecture. None of them can be inferred from the fact that Workspace is installed.
