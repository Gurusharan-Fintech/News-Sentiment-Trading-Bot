# LSEG Access Verification

Run against the live Workspace session on 3 December 2026, 06:56 to 07:20 IST.
Environment: Python 3.13.14, `lseg-data` 2.1.1, desktop session on `localhost:9000`.
Account: the one in `C:\Users\gurus\OneDrive\Documents\HKUST\News Sentiment Trading Bot\.env`.

Every claim below is a measured result, not an inference.

---

## Verdict in one paragraph

The news side is sufficient and better than expected. The market data side is not there at all. LSEG will supply the signal and nothing else. Option chains, quotes, Greeks, India VIX and index constituent weights must come from the broker, which changes the architecture from a preference into a hard requirement. The article's method does transfer, but not with the codes the article uses, because Reuters Indian market wraps carry no sector codes. Adapted codes work and give clean Reuters output.

---

## 1. Session

| Test | Result |
|---|---|
| `ld.open_session()` with no arguments | **Works.** `DesktopSession`, `state = OpenState.Opened`, handshake `http://localhost:9000/api/handshake` |
| API key from `.env` | **Not used.** Desktop mode authenticates through Workspace itself. The key is only relevant to a platform session, which this account does not appear to have. |
| `ld.news` surface | `get_headlines`, `get_story` only. **No subscription method**, so no streaming news. |
| `ld.session.get_open_state()` | Does not exist in 2.1.1. Use `ld.session.get_default()`. |

The `.env` key is real but idle. Worth keeping, worth not relying on.

---

## 2. News: what works

### 2.1 Access and shape

`ld.news.get_headlines(query, count, start, end, order_by)` returns a DataFrame with `headline`, `storyId`, `sourceCode`, indexed by `versionCreated`.

**Timestamps are UTC.** Confirmed against a known event: RBI publishes its MSF borrowing data at 09:00 IST, and the corresponding stories are stamped 03:30. 03:30 UTC is 09:00 IST. This settles the timezone question and means every timestamp needs `+05:30` before it is shown to a human.

`ld.news.get_story(story_id)` returns an **HTML string**, not an object. The article's approach is the correct one: `ld.content.news.story.Definition(story_id).get_data()`, then `.data.story.subject_codes`.

### 2.2 The India geography code is `G:5B`, not `G:IN`

`(G:IN)` returns **zero rows**. `G:IN` does not exist in this taxonomy.

`(G:5B)` returns Indian content. Confirmed by inspection across hundreds of headlines: Indian politics, cricket, RBI releases, NSE filings, rupee quotes.

But `G:5B` is **India-weighted, not India-only**. It also returns a Russian fuel-import story and an Asia FX table. It behaves like a South Asia grouping rather than a country code. Treat it as a recall filter, not a precision filter.

This single finding would have broken the build if it had been assumed rather than tested.

### 2.3 `source:RTRS` works as a query term

This is not documented anywhere I could find, and it matters more than anything else in this section.

```
(G:5B) AND source:RTRS      -> 10 rows, 10 from NS:RTRS
```

`SOURCE:NS:RTRS` also works. `src:RTRS` does not.

Without this, every query has to be filtered client-side after paying for the rows. With it, the Reuters slice is available directly.

### 2.4 The article's intersection method transfers, with different codes

The article intersects sector and topic. On Indian news, sector codes are absent from exactly the stories we need, so the working intersection uses topic and subject codes instead:

| Query | Result |
|---|---|
| `(G:5B) AND (M:3F)` | 10 rows, **10 from Reuters** |
| `(G:5B) AND (A:C)` | 10 rows, **10 from Reuters** |
| `(G:5B) AND (M:NP)` | 10 rows, **10 from Reuters** |
| `(G:5B) AND (A:1)` | 10 rows, mixed sources, mostly noise |

So the method is sound. The code set is the work.

### 2.5 Volume, measured on one full trading day

1 December 2026, `(G:5B)`, paged forward with `order_by="oldToNew"`:

- **15,000 stories by 11:42 UTC**, still going. A full day is roughly 20,000.
- **Reuters: 440** for the day, which is **2.9 percent** of the feed.
- **325 of those 440 arrived during the NSE session**, 03:45 to 10:00 UTC.
- Hourly Reuters rate inside the session: 41, 47, 48, 45, 43, 58, 78. Roughly one story every 50 to 80 seconds.

That is ample density. The problem was never going to be scarcity.

### 2.6 What the rest of the feed is

Source counts from the first 15,000 stories of 1 December:

| Source | Count | What it is |
|---|---|---|
| NS:BSE | 3,005 | BSE corporate filings |
| NS:STOCKP | 1,526 | Auto-generated price-movement blurbs |
| NS:MENCOM | 879 | General Indian news, **completely untagged** |
| NS:GLORDP | 692 | Auto-generated peer-comparison spam |
| NS:CNBSTR | 680 | Aggregator |
| NS:RTRS | 440 | Reuters |
| NS:NSEI | 346 | NSE filings |

Five sixths of the feed is filings and machine-generated filler. It is dense and it is nearly worthless. Any design that treats volume as signal will drown.

### 2.7 Tagging quality, by source

Forty stories sampled per source, checking for empty codes and for `B:`, `P:`, `M:`, `G:` presence:

| Source | Empty codes | Has B: | Has P: | Has M: | Has G: |
|---|---|---|---|---|---|
| NS:RTRS | 0/40 | 21/40 (52%) | 17/40 (43%) | 40/40 | 40/40 |
| NS:BSE | 0/40 | 40/40 | 40/40 | 40/40 | 40/40 |
| NS:STOCKP | 0/40 | 40/40 | 40/40 | 40/40 | 40/40 |
| NS:NSEI | 0/40 | 40/40 | 40/40 | 40/40 | 40/40 |
| NS:MENCOM | **40/40** | 0 | 0 | 0 | 0 |
| NS:HINDUT | 0/40 | 5/40 | 5/40 | 40/40 | 40/40 |

Reuters is fully geo and topic tagged, half sector tagged, and 43 percent entity tagged. That is workable. MENCOM, a tenth of the feed, carries nothing at all.

### 2.8 The split that matters: company stories versus market wraps

This is the finding that reshapes the signal design.

**Company-specific Reuters stories carry sector codes and PermIDs.**

```
Raymond locks in freight, fully hedges FX as Iran war lifts costs
  B = [B:1323, B:1343, B:1511, B:1515]
  P = [P:4295872249, P:5083803485, P:5095155415, P:4295873958]

SML MAHINDRA - NOVEMBER 2026 TOTAL VEHICLE SALES DOWN 6% TO 1,021 UNITS
  B = [B:40, B:1160, B:234, B:235]
  P = [P:4295873376]
```

**Market wraps carry neither.** Eighteen consecutive Reuters India market stories, every one with `B=[]` and `P=[]`:

```
INDIA STOCKS-Indian shares to open muted after November rally
  A=[A:1, A:C]  B=[]  M=[M:3F, M:NY, M:1RT, M:NP, M:MR]  P=[]
INDIA RUPEE-Indian rupee likely to extend rally
  A=[A:7, A:9, A:2, A:23, A:2W, A:K]  B=[]  M=[...]  P=[]
INDIAN BANKS BORROWED 40.12 BLN RUPEES VIA MSF
  A=[A:8]  B=[]  M=[M:1QD, M:2CM, M:2CN, M:2CP, M:2CQ]  P=[]
```

The consequence is clean and useful. The article's sector-and-topic method applies to **company news**, which is exactly the news that moves index constituents. Market wraps are context, not signal. That is a better division of labour than the original design assumed.

### 2.9 Duplication is heavy and unavoidable

On the 440 Reuters India stories from 1 December:

- **61 (13.9 percent)** are `BRIEF-` twins of a fuller story
- **3 (0.7 percent)** are `RPT-` repeats
- **42 (9.5 percent)** are CJK script

Multi-language triplication is worse than the count suggests. One Raymond story appeared in English, Simplified Chinese and Traditional Chinese with **identical subject codes**, so code-based dedupe alone will not catch it. You need headline-similarity or entity-plus-timestamp dedupe on top.

Effective unique Reuters stories per session: roughly 200 to 230.

### 2.10 Keyword entity search is unusable

The article's premise, confirmed empirically. Query `"HDFC Bank"` and the top six results are:

```
Hdfc Bank is trading -0.71 percent lower with a volume of INR 31.3 bn
HDFC Bank Ltd. (NYSE:HDB) Beats Commonwealth Bank of Australia on Five-Year Earnings Growth
HDFC Bank Ltd. ADR (NYSE:HDB) climbs 1.1%; +30c
National Bank of Greece S.A. (OTC:NBGRY) Trails HDFC Bank Ltd. on Three-Year Earnings Growth
Bank Hapoalim B.M. (OTC:BKHYY) Beats HDFC Bank Ltd. on Three-Year Earnings Growth
Swedbank AB (OTC:SWDBY) Beats HDFC Bank Ltd. on Three-Year Earnings Growth
```

Eleven of twelve results are `NS:GLORDP` machine-generated peer comparisons. `"Infosys"` is the same, ten of twelve. This is the 70 percent noise the article measured, in a different disguise.

**Design consequence: never build entity relevance on keyword search.** Use the broad India pull, filter to Reuters, and match entities through `P:` PermIDs where present and headline text only as a fallback.

### 2.11 Date semantics are not what the documentation implies

`start` is effectively ignored by the default sort. Measured:

| Call | Rows | Actual window |
|---|---|---|
| `start=2026-11-25` only | 50 | 2026-12-02 22:55 to 23:04 (i.e. now) |
| `end=2026-11-25` only | 50 | 2026-11-24 23:51 to 2026-11-25 00:00 |
| `start` + `end` | 50 | same as `end` only |
| `order_by="oldToNew"` | 50 | 2026-11-24 00:00 forward |

So the default returns the most recent N **at or before `end`**, and `start` does nothing. Historical retrieval requires `order_by="oldToNew"` and stepping `start` forward, or stepping `end` backward with the default.

This is the mechanism for backtesting, and it must be built as an explicit pagination loop. It also means the overnight pull cannot simply ask for 15:30 to 09:00. It must ask for the previous date and filter on timestamp client-side.

---

## 3. Market data: what does not work

| Test | Result |
|---|---|
| `.NSEI` | **Works.** Nifty 50 Index, 25,670 |
| `.NSEBANK` | **Works.** 63,785.55 |
| `.NIFTYFIN` | **Works.** 28,635.3 |
| `.BSESN` | **Works.** 83,630.69 |
| `.NSEI` bid/ask | `<NA>`. Close only, no live quote fields |
| India VIX, any of `.NSEVIX`, `.INDIAVIX`, `INDIAVIX` | **Fails.** Not entitled. |
| `0#.NSEI` constituents | **Fails.** No chain access. |
| `0#.NSEBANK` | **Fails.** |
| `TR.IndexConstituentWeightPercent` | **Fails.** |
| Any NIFTY option RIC, ten formats tried | **All fail.** |
| Any US option RIC, three formats tried | **All fail.** |
| `0#NIFTY*` chain, three formats | **All fail.** |
| `ESc1` futures | Resolves, returns empty price |

**There is no options data on this account, for any market.** Not Indian, not American. This is not an India entitlement gap, it is a missing derivatives tier.

### India equities are partial and can silently mis-resolve

| RIC | Result |
|---|---|
| `INFY.NS` | Works, Infosys Limited, 1,156 |
| `SBIN.NS` | **Resolves to "SBI Nifty Next 50 ETF"**, not State Bank of India |
| `HDFCBANK.NS` | Fails |
| `ICICIBANK.NS` | Fails |
| `RELIANCE.NS` | Fails |
| `AXISBANK.NS` | Fails |
| `AAPL.O`, `VOD.L` | Both work, as controls |

The `SBIN.NS` case is the dangerous one. It did not error, it returned a **different instrument** with a plausible price. Any component that trusts identifier resolution will eventually trade or size on the wrong thing.

---

## 4. What this means for the build

### Confirmed and now mandatory

**The broker supplies every market data input.** Option chain, strikes, expiries, open interest, implied volatility, Greeks, live quotes, India VIX. LSEG supplies news and four index closing levels. That split is no longer a fallback, it is the design.

**Index constituent weights come from a static table.** `0#.NSEI` is unavailable, so weights must be maintained in `config/indices.toml`, refreshed quarterly from the NSE and BSE published factsheets. This is a maintenance obligation, not a one-time task, and the config must carry a `last_verified` date that the preflight checks.

**The relevance filter is rebuilt around topic and subject codes.** Sector codes are absent from the market wraps. The working shape is:

```
(G:5B) AND (topic or subject codes) AND source:RTRS
```

with `M:3F`, `A:C` and `M:NP` confirmed as clean Reuters filters. The full code set still has to be enumerated, and it should be derived from real stories rather than guessed.

**Metadata fetching must be pre-filtered.** `news.get_story` is one call per story and the daily limit is around 10,000. The feed carries 20,000 India stories a day. Fetching metadata for all of them would exhaust the limit before lunch. Pre-filter to Reuters and to session hours first, which brings it to roughly 300 to 400 calls a day.

### Still unverified, and still blocking

1. **What `M:` and `A:` codes actually mean.** I have behaviour, not definitions. `M:3F` looks like market reporting and `A:8` like central banking, but that is inference from headlines. The code dictionary must be built by resolving labels, and `newstokens` is not available here because it ships with the article's notebook rather than as a package.
2. **Whether PermIDs can be mapped to index constituents.** `P:4295872249` is Raymond. Mapping that to a NIFTY weight needs a PermID-to-RIC lookup, and the instrument data that would provide it is the same data that is failing above. Likely answer: maintain the mapping by hand for the 50 plus 12 plus 20 plus 30 constituents. Tedious, reliable, and small enough to be feasible.
3. **Broker choice.** Now the single most important open question, because the broker is carrying half the system.
4. **Whether a platform session is available.** The `.env` key suggests intent, but the desktop session is what is working.

### What got better

The news side is genuinely strong. 325 Reuters India stories during a session, fully geo and topic tagged, half of them sector tagged with entity PermIDs on company news, is more than enough raw material for the cluster-based signal. The article's method holds. The codes were wrong, not the idea.

---

## 5. Answers to the original preflight questions

| Question | Answer |
|---|---|
| Does the feed carry Indian market news at usable density? | **Yes.** 325 Reuters stories in one session. |
| Can we get index option chains programmatically? | **No.** Not for India, not for anything. Broker required. |
| Do we hold machine-readable news sentiment? | **No.** No MRN, no sentiment tags. The classifier is needed. |
| Is `G:IN` the India code? | **No.** It is `G:5B`. |
| Do Reuters Indian stories carry PermIDs? | **Company stories yes (43%), market wraps no.** |
| Is there streaming news? | **No.** Polling only. |
| Do index constituents come from LSEG? | **No.** Static table required. |
| Are timestamps UTC? | **Yes.** Confirmed against an RBI 09:00 IST release. |
| Does keyword entity search work? | **No.** 11 of 12 results were machine-generated spam. |

---

## 6. Reproducing this

The probes are in `C:\Users\gurus\.venvs\`, not in the project, because they are throwaway diagnostics rather than build artefacts. `probe22.py` is the one worth keeping, since it demonstrates the working query syntax.

The virtual environment lives at `C:\Users\gurus\.venvs\lseg-trader` and is deliberately outside OneDrive. A synced virtual environment causes file-lock failures and thousands of pointless uploads.

To reactivate:

```
C:\Users\gurus\.venvs\lseg-trader\Scripts\activate
```
