# LSEG News-to-Signal Intraday Options Bot

## Proposed Architecture and Research Reconciliation

Version 0.1, 3 December 2026. Status: proposal for review. No code written.

Foundation document: LSEG Developer Community, "Turning Headlines into Signals: Using Structured News Metadata to Understand Energy Market Disruptions", Nick Zincone, 27 May 2026.

> **Revision note, 3 December 2026.** Every LSEG capability marked "must test" in section 2 has now been tested against the live account. Results are in `VERIFICATION.md` in the project directory. Three findings change this document and supersede what it says in sections 2 and 6:
>
> 1. **There is no options data on the account, for any market.** Not India, not the US. Option chains, strikes, expiries, OI, IV and Greeks all come from the broker. This is now a requirement, not a contingency.
> 2. **The India geography code is `G:5B`, not `G:IN`.** `G:IN` returns zero rows. Section 2 is corrected below.
> 3. **Reuters Indian market wraps carry no sector codes and no PermIDs.** The article's sector intersection does not fire on them. The working filter is `(G:5B) AND (topic code) AND source:RTRS`, which returns clean Reuters output. Company stories do carry `B:` and `P:` codes, and those are the ones that matter for index impact.
>
> News density is confirmed and generous: 325 Reuters India stories during a single NSE session.

---

## 1. What the article actually gives us, and what it does not

The article builds a news signal from Reuters structured classification codes rather than keywords. It intersects three dimensions:

- sector, `B:219` (Energy, TRBC level 1)
- topic, `I:6K` (Commodity Production Data), `M:3D0` (Supply Chain Issues), `M:2Z9` (Drilling and Production Report)
- geography, `G:Q` (Middle East), added as a second stage

It then measures daily headline frequency, applies a 7-day rolling mean, finds the peak day, and decomposes the peak by counting resolved classification labels.

Its reported evidence is a source-type comparison. A keyword query returned 35 of 50 results from social media. The structured query returned 1 of 50. That is the whole empirical case, and it is a strong one, but it is a case about **precision**, not about prediction.

### What transfers directly

| Article element | Use in this project |
|---|---|
| Code intersection instead of keyword matching | The entire relevance layer. Replaces keyword search. |
| `ld.news.get_headlines(query=, start=, end=, count=)` | The ingest call. One combined query per poll. |
| `news.story.Definition(storyId).get_data()` and `subject_codes` | Per-story metadata, the input to routing. |
| `tokens.resolve()`, `tokens.children()`, `tokens.browse()` | Building and validating our code sets at design time. |
| `tokens.resolve_story([ids])` | Bulk decomposition, used for the session report. |
| Frequency over time plus rolling mean | The measurement layer. Becomes intraday bar counts. |
| Peak decomposition | The explanation layer. Answers "why did we trade". |
| `P:` PermID codes inside `subject_codes` | Entity identification. This is the hinge for index mapping. |
| URN structure `urn:{scheme}:{source}:{date}:{id}:{version}` | Source typing and duplicate detection. |

### What the article does not give us, and this is the important part

1. **No sentiment.** Zero. No lexicon, no model, no score. The article classifies *what a story is about*, never *which way it cuts*. Our +1/-1/0 layer is therefore not an extension of the article. It is the entire alpha model, and it sits on ground the article never tests.
2. **No index mapping.** Energy sector codes do not tell you which index a story moves, or by how much. The article works at sector level because a commodity sector is roughly one tradeable thing. An equity index is not.
3. **No entity weighting.** The article notes that `P:` codes are PermIDs and can link stories to entity reference data. It never does the linking. We have to.
4. **No execution, no risk, no latency analysis.** It explicitly says "The goal is not prediction. It is signal construction." Everything downstream of signal construction is ours.
5. **A latency property that is easy to miss.** The article states that breaking stories can arrive with an empty `subject_codes` array and get enriched and republished later. Our signal depends on metadata that is younger than the price move it describes. Section 5 turns this from a flaw into a design constraint.

---

## 2. LSEG capability position

Three states are used below. **Verified** means found in LSEG documentation. **Inferred** means reasoned from documented behaviour but not stated. **Must test** means only your own Workspace can answer it, and nothing should be built on the assumption until you have run the check.

| Capability | State | Consequence for the design |
|---|---|---|
| `lseg.data` news is request/response only, no subscription | Verified | Polling, not streaming. Poll interval sets the latency floor. |
| Desktop session requires Workspace running and logged in on the same machine | Verified | The bot cannot run headless on a server under a Workspace entitlement. |
| Platform session needs no desktop app but needs a platform licence and AppKey | Verified | This is the only path to unattended operation, and it is a commercial question. |
| Workspace licensed for individual use, not for server deployment | Verified | Rules out a cloud VPS running Workspace. Rules out credential sharing. |
| News history depth 15 months | Verified | Enough for a first backtest. Not enough for multi-regime validation. |
| `news.get_story` returns one story per request | Verified | Bulk metadata costs one call per story. Budget matters. |
| Rate limits around 5 req/s, 10,000 req/day | Verified | 10,000 calls/day is the real budget. One combined query, not four. |
| Over-limit responses truncate silently rather than erroring | Verified | Every response must be checked for window coverage, not just for exceptions. |
| Machine Readable News carries confidence, significance, relevance and premium sentiment tags | Verified as a product, separate licence | If you hold it, the sentiment layer is solved and our classifier should be deleted. |
| MRN is not reachable through `ld.news` | Inferred | Separate feed, separate infrastructure. |
| QCode letter prefixes beyond A, B, G, M, P, U are undocumented publicly | Verified as undocumented | Never hard-code a taxonomy from blog posts. Derive the code set from real stories. |
| India geography code | **Tested: `G:5B`** | `G:IN` returns zero rows. `G:5B` is India-weighted but not India-only, so treat it as recall, not precision. |
| Codes for NIFTY, NSE, BSE, monetary policy, earnings | **Tested: none exist for indices** | Use `G:5B` plus topic and subject codes, filtered with `source:RTRS`. |
| Reuters editorial coverage of Indian companies and RBI | **Tested: dense** | 440 Reuters India stories on 1 December 2026, 325 of them during the session. |
| NSE and BSE index quotes in Workspace | **Tested: close only** | All four index levels resolve. Bid and ask return null, so no live quote. |
| Index option chains with OI, IV and Greeks via API | **Tested: unavailable** | No options data of any kind on the account. Broker supplies this. |
| Index constituents and weights | **Tested: unavailable** | `0#.NSEI` fails. Static table required, refreshed quarterly from exchange factsheets. |
| News Monitor is NEWS2.0, a GUI query builder with q-code filters and alerts | Verified as GUI, inferred as GUI-only | Useful for your own eyes. Not a data source for the bot. |

### The two tests that decide whether this project is viable

Both were run on 3 December 2026. Full results in `VERIFICATION.md`.

**Test one: does the news feed carry Indian market news at usable density?** **Yes, comfortably.** 440 Reuters India stories on 1 December 2026, 325 of them inside the NSE session. That is roughly one story every 50 to 80 seconds. Scarcity was never the risk.

**Test two: can you get an index option chain programmatically?** **No.** There is no options data on the account for any market, Indian or American. Ten NIFTY RIC formats and three US formats all failed to resolve, and `0#` chain RICs are not available at all. The options layer comes from the broker. This is now a requirement rather than a fallback, and it means the broker is carrying half the system.

The asymmetry is the whole story of this project. LSEG is a news vendor here, not a market data vendor. It supplies the signal and four index closing levels. Everything else is the broker's job.

---

## 3. The five-agent architecture

### 3.1 The honest framing

Four index agents are specified. They are worth building, but not for the reason the brief implies. The brief implies four independent analysts covering four markets. The reality is that NIFTY and SENSEX correlate at roughly 0.99, BANKNIFTY and FINNIFTY at roughly 0.97, and NIFTY and BANKNIFTY at roughly 0.87. On any macro or financial headline, four agents produce one view four times.

So the architecture keeps four agents but changes what they are for:

- each agent is a **separate interpretation of the same news stream**, with its own code set, entity weights and thresholds
- the central agent's primary job is **suppression**, not selection
- the genuine diversification is not across indices, it is across **news types**, and the only structural relative-value opportunity is FINNIFTY against BANKNIFTY

That last point is worth stating precisely. BANKNIFTY is fully contained in FINNIFTY. But FINNIFTY is not fully contained in NIFTY 50. Roughly six of its twenty members sit in Nifty Next 50, about 13 to 16 percent of its weight. So FINNIFTY carries a mid-financial beta that NIFTY does not. When news hits those names, FINNIFTY should move and BANKNIFTY should not. That divergence is the one place where having four agents produces information rather than duplication.

### 3.2 Topology

One process. Five plain Python objects. One in-process queue. SQLite as the durable boundary.

Separate processes were considered and rejected. The four agents share one news feed, one classifier, one broker session and one risk book. They have no independent failure domain. Splitting them buys crash isolation we do not want, because a crashed NIFTY agent must not leave BANKNIFTY trading blind, and it costs four LSEG sessions and four token refreshes on a laptop that already has enough to go wrong.

What "agent" buys here is a clean seam. Each index agent exposes one pure function:

```
analyse(news_batch, market_snapshot) -> Proposal | None
```

Pure means replayable. Replayable means every decision can be reconstructed after the fact from stored inputs. That property is worth more than any message bus.

### 3.3 Data flow

```
                 LSEG news poller (20s)
                          |
                    normalise, dedupe
                          |
                   story router (by code + PermID)
                    /      |       \        \
              NIFTY   BANKNIFTY  SENSEX  FINNIFTY
                    \      |       /        /
                     Proposal queue
                          |
                   CENTRAL DECISION AGENT
                   - dedupe by underlying driver
                   - cluster cap (broad vs financials)
                   - risk book check
                   - blackout and regime check
                          |
                   approve / reject (+ reason code)
                          |
                   instrument selector
                   (index, expiry, strike, size)
                          |
                   execution adapter
                          |
                   broker API
```

### 3.4 Agent contract

Every proposal carries the same fields. This is the interface that makes the system explainable.

| Field | Meaning |
|---|---|
| `index` | which index |
| `direction` | long or short, meaning buy CE or buy PE |
| `purity` | P, the signed direction agreement, -1 to +1 |
| `intensity` | A, total absolute weighted evidence |
| `supporting_story_ids` | every story that contributed, with its weight |
| `dominant_cluster` | the entity or topic carrying most of the weight |
| `driver_key` | normalised driver identity, used for cross-agent dedupe |
| `created_at` | timestamp |

`driver_key` is the field that solves the four-agents-one-bet problem. Two agents proposing on the same driver produce the same key. The central agent collapses them.

### 3.5 Central agent decision order

The order matters, because each step can only reject, never add.

1. **Blackout check.** Calendar, regime, time of day. Reject if any applies.
2. **Driver collapse.** Group proposals by `driver_key`. If three or more agents agree in sign, keep the single best instrument and discard the rest. Do not sum them.
3. **Cluster cap.** At most one open position per cluster, where clusters are broad (NIFTY, SENSEX) and financials (BANKNIFTY, FINNIFTY).
4. **Risk book.** Concurrent positions, daily loss, trade count, exposure.
5. **Instrument availability.** Is there a contract that passes the liquidity and DTE filters?
6. **Approve.** Attach size, stop, target.

A rejection at any step writes a `reason_code`. A day with twelve rejections and one trade is a successful day, and the log should read that way.

---

## 4. Operational timeline, 09:00 to 15:30 IST

All times IST. Internally everything is stored in UTC and converted at the boundary.

| Time | Event | Detail |
|---|---|---|
| 08:45 | Process start | Windows Task Scheduler, with wake timer enabled. Fresh process every day. |
| 08:45 to 08:55 | Preflight | Clock drift check, LSEG session open, broker token mint, instrument master refresh, config schema validation, calendar load. Any failure stops the day before the market opens. |
| 09:00 | Activation | Pull overnight news. Window is previous session close 15:30 to now, which is 10:00 UTC to 03:30 UTC. Score and store. No trading. |
| 09:00 to 09:08 | Pre-open | Observe only. Index indicative prices are not tradeable and options do not quote. |
| 09:08 to 09:15 | Warm-up | Subscribe to quotes, build opening VWAP seed, load option chains for the two nearest expiries per index. |
| 09:15 | Market open, monitoring begins | Polling runs continuously from here. First 15 minutes are observe-only by rule, because the opening auction distorts RSI and VWAP. |
| 09:30 | Trading enabled | All gates live. |
| 09:30 to 14:15 | Trading window | Entries permitted. Multiple trades allowed, capped at 4 per day and 2 concurrent. |
| 14:15 | Last entry | No new positions after this. A 60 to 90 minute hold must be able to finish before square-off. |
| 15:05 | No new orders of any kind | Exit management only. |
| 15:12 | Forced square-off | Close everything at marketable limit. Independent dead-man task also fires here. |
| 15:18 | Flat verification | Reconcile against broker positions. If not flat, escalate. |
| 15:20 | Session report | PnL, trades, reject histogram, latency, feed gaps, reconciliation discrepancies. |
| 15:30 | Process exit | |

Note on the overnight pull. The article passes dates as `YYYY-MM-DD` strings, and the documented `date_from` accepts date granularity. So the 15:30-to-09:00 window is probably not requestable directly. Request from the previous calendar date and filter client-side on `versionCreated`. This must be verified, because if the API does accept intraday bounds, the implementation is simpler.

---

## 5. News to signal, and RSI confirmation

### 5.1 The latency problem and why it does not sink the design

A pure QCode filter is structurally late. Breaking stories publish with empty `subject_codes`, get enriched minutes later, then republish. If the strategy were "trade the first headline", the article's own method would be unusable.

But the strategy is not that, because of dilution. A single stock story almost never moves an index enough to pay for an option. Work the arithmetic. HDFC Bank at roughly 29 percent of BANKNIFTY, moving 3 percent, gives 0.87 percent on the index, which is about 550 points, which is a real trade. But most stories are worth 0.05 percent of an index. To move NIFTY 0.3 percent you need a top-five name moving 2.5 to 3 percent, or three to four mid-weights moving together.

So the tradeable unit is a **cluster of classified stories on the same driver within a window**, not a single headline. A cluster takes 10 to 40 minutes to form. By the time it qualifies, the codes have resolved.

This is the central architectural claim of the whole proposal: **the article's method is slow, and that is acceptable, because the thing worth trading is slow too.** The bot is not racing for the first thirty seconds. It is measuring the accumulation of classified evidence and trading the drift after the initial repricing.

That claim is testable, and it is the first thing the backtest must check. If post-cluster drift in Indian indices does not exist, the strategy does not exist.

### 5.2 The scoring model

Your +1/-1/0 scheme is preserved exactly. It becomes one term in a weighted sum rather than the whole model. Nothing about your starting point is discarded.

For each story `j` and index `i`:

```
contribution(i, j) = weight(i, j) × direction(j) × confidence(j)
                     × source_type(j) × novelty(j) × exp(-(t - t_j) / τ)
```

| Term | Source | Value |
|---|---|---|
| `direction` | new, our classifier | +1, 0, -1. Your scheme, unchanged. |
| `confidence` | new, our classifier | 0 to 1. Allows the model to abstain rather than guess. |
| `weight(i, j)` | LSEG PermID plus index weights | Index weight of the entity named in the story. Sector-level story with no entity uses the sector's aggregate weight. |
| `source_type` | LSEG, from the URN source field | Wire flash 1.3, wire regular 1.0, analysis 0.6, opinion or roundup 0.2. |
| `novelty` | LSEG, from story ID and version | First 1.0, second 0.4, third 0.15, thereafter 0, per (entity, topic) per 60 minutes. |
| `τ` | our parameter | 30 minutes intraday, 4 hours for policy or structural news. |

Then aggregate per index:

```
S = Σ contributions          signed net evidence
A = Σ |contributions|        total evidence, direction-blind
P = S / A                    direction purity, -1 to +1
```

**Why P and A are separate.** A net score alone fails in a specific and common way. Sixty balanced stories net to zero, which reads identically to silence. Ten mildly positive stories read identically to one overwhelming one. Splitting direction from intensity fixes both. `P` says which way, `A` says whether it is worth acting on.

### 5.3 Gates

A proposal is emitted only if all of these hold. Starting values are placeholders and must be calibrated in backtest.

| Gate | Condition |
|---|---|
| Direction | `|P| >= 0.55` |
| Intensity | `A >= 1.5 sigma` against a 20-day same-time-of-day baseline |
| Breadth | at least 3 independent clusters agree in sign |
| Recency | weighted centroid of evidence younger than 45 minutes |
| Classification | every contributing story has resolved `subject_codes`. Unresolved stories are logged but do not count. |
| Regime | not in a blackout window |
| Technical | RSI and VWAP conditions below |

The classification gate is where the article's method earns its place. A story that never receives codes never contributes. That is the mechanism that removes the 70 percent social-media noise the article measured.

### 5.4 RSI

**5-minute RSI(14) on the front-month index futures, not the spot index.** Spot RSI is computed on a non-synchronous weighted average of fifty prints, so it lags the futures and generates divergences that are artefacts of the calculation rather than information.

RSI is used as an **exhaustion veto only**. It never sets direction and never confirms momentum. The reason is blunt: on a trend day, RSI(14) on a 5-minute chart sits above 70 for an hour or more. Any rule shaped like "go long only if RSI is below 70" vetoes precisely the days this strategy exists to trade.

The rule:

- block a new long if RSI > 78 **and** price > VWAP + 1.5 standard deviations
- block a new short if RSI < 22 **and** price < VWAP - 1.5 standard deviations
- RSI never overrides a signal in the top decile of `A`
- every veto is logged with the RSI and VWAP values, and reviewed monthly

Target veto rate is around 15 percent. If it exceeds 25 percent, RSI has quietly become a second and worse strategy layered on the first, and the thresholds are wrong.

This is a deliberately modest role. RSI is included because you asked for it and because it is cheap, not because there is evidence it adds edge on Indian index intraday. The log will tell us within a month.

### 5.5 Sentiment: what we are actually adding

The article gives us four of the five ingredients already. Only one is new.

| Question | Source | New development? |
|---|---|---|
| What kind of event is this? | QCode topic | No, LSEG |
| Which sector? | QCode TRBC | No, LSEG |
| Which entity? | PermID in `subject_codes` | No, LSEG |
| How much does it matter to this index? | Index weight lookup | Yes, thin |
| Which way does it cut? | Classifier | **Yes, this is the new part** |

That framing matters because it keeps the build small. We are not rebuilding a news analytics engine. We are adding one directional label to a classification system LSEG already operates.

For that one label, the cheapest defensible option is a single constrained classification call per story: headline plus first paragraph, forced output of one of three labels plus a confidence, cached by story ID and prompt version, no reasoning chain, no multi-step agent. A hand-built financial lexicon is the alternative and performs worse on phrasing it has not seen, which is most phrasing.

**If your entitlement includes Machine Readable News with sentiment tags, delete this classifier entirely.** MRN already publishes sentiment, significance and relevance per item. Building our own on top would be exactly the reinvention the brief warns against. Run the preflight check before deciding.

---

## 6. Options selection, execution and risk

### 6.1 Contract reality, which changes the plan

This is where the brief and the market disagree, and the market wins.

| | NIFTY 50 | BANK NIFTY | FIN NIFTY | SENSEX |
|---|---|---|---|---|
| Weekly expiry | Yes, Tuesday | **No, monthly only** | **No, monthly only** | Yes, Thursday |
| Monthly expiry | Last Tuesday | Last Tuesday | Last Tuesday | Last Thursday |
| Lot size, confirmed | **65** | **30** | **60** | **20** |
| Contract value at current levels | ~16.6 L | ~18.9 L | ~17.0 L | ~16.7 L |

Lot sizes and expiry calendars above are **confirmed from the NSE bhavcopy for 1 December 2026**, not inferred. NIFTY listed weeklies on 1, 8, 15, 22 and 29 December, all Tuesdays. BANKNIFTY listed only 29 Dec, 25 Jan, 23 Feb, 30 Mar, 29 Jun and 28 Sep. FINNIFTY listed only 29 Dec, 25 Jan and 23 Feb. SENSEX is absent from the NSE file because it is a BSE product.

The implementation must still read lot size from the broker instrument master at runtime, because exchanges revise lots whenever index levels drift. The values here are for design and sizing, not for code.

The structural consequence: **BANKNIFTY and FINNIFTY cannot be traded as weekly-gamma instruments, because they no longer have weeklies.** Their nearest expiry is often three to four weeks out. That means slower theta, higher vega, and a completely different economics from NIFTY. A design that assumes weekly BANKNIFTY is broken by construction.

This also kills a piece of market folklore. NIFTY and SENSEX pinning and gamma squeezes on expiry day are now a NIFTY and SENSEX phenomenon only. Do not apply BANKNIFTY expiry behaviour to a contract that no longer expires weekly.

### 6.2 Contract selection

**Index choice.** Score every candidate instrument by weighted signal strength times a liquidity score, take the highest, cap at one position. Practical tie-breaks: NIFTY for macro and broad news, BANKNIFTY for bank-specific news when its monthly DTE sits inside the acceptable band, FINNIFTY when the driver is one of the non-overlapping constituents.

**Expiry.** Weekly contracts: minimum 2 days to expiry, maximum 9. Monthly contracts: minimum 12, maximum 21. Never hold into expiry day. The reasoning is that at 1 day to expiry an option is almost pure gamma, and a strategy that needs hours for its thesis to develop is buying a lottery ticket that decays 15 to 25 percent a day.

**Strike.** Target absolute delta of 0.45 to 0.55, capped at one strike out of the money. Delta targeting rather than fixed strikes is what makes position size comparable across four indices with different lot sizes and price levels.

**Liquidity filter.** All must pass:

- open interest at least 500 lots and at least 10 times intended quantity
- day volume at least 5 times intended quantity
- bid-ask spread at most 2 ticks and at most 0.75 percent of mid

If the at-the-money strike fails, step out up to two strikes and retest. If nothing passes, **no trade**. Never make liquidity.

### 6.3 Position sizing

The sizing basis is **15,00,000 rupees**. It is intended live capital, not the sandbox balance. Sizing against sandbox virtual funds would produce trades nobody can fund and would invalidate the forward test.

- risk per trade 0.75 percent, so 11,250 rupees
- stop at 35 percent of premium, so maximum premium outlay is 11,250 divided by 0.35, which is 32,142
- hard cap of 2 percent premium per trade, so 30,000 rupees. The cap binds.

At a 30,000 rupee premium budget, all four indices can take one lot inside the limits.

| Index | Expiry | Approx premium per lot | Verdict |
|---|---|---|---|
| NIFTY 50 | weekly, 5 DTE | ~8,450 | Fits, up to 3 lots |
| SENSEX | weekly, 5 DTE | ~9,400 | Fits, up to 3 lots |
| BANK NIFTY | monthly, 25 DTE | ~27,000 | Fits, 1 lot |
| FIN NIFTY | monthly, 25 DTE | ~27,000 | Fits, 1 lot |

The framework is scale-invariant. Two concurrent positions at 0.75 percent risk each equals 1.5 percent, which is exactly the daily loss halt, and that holds at any capital because both are percentages.

What capital changes is whether one lot fits inside the premium cap. BANKNIFTY and FINNIFTY have no weeklies, so the nearest contract is a month out and costs three to four times a week of optionality. One lot is 27,000 rupees regardless of tuning. Below roughly 13.5 lakh those two indices cannot be traded at all.

SENSEX still ships as a shadow agent, but for a different reason than capital: no LSEG constituents, BSE options data blocked, and 0.99 correlation with NIFTY.

Premium figures are estimates from index level and typical implied volatility. The implementation must price the actual contract from the live chain, never from this table.

Volatility scaling multiplies the result:

| India VIX | Size multiplier |
|---|---|
| below 13 | 0.75, compressed ranges mean news does not propagate |
| 13 to 17 | 1.0 |
| 17 to 22 | 0.5 |
| above 22 | 0 or stand down |

### 6.4 Stops and targets

**Stop on spot, with a premium backstop.** This is the one place where the obvious choice is wrong. A pure premium stop conflates three things: delta, theta and vega. A 0.4 percent adverse spot move combined with an implied volatility fade can hit a 35 percent premium loss while the signal is still intact. And a correct signal can be stopped out by a single vega tick. Spot is the variable the signal actually predicts, so spot is where invalidation belongs.

- primary stop: exit when spot closes beyond the invalidation level, typically 0.35 to 0.50 times ATR(5m)
- backstop: hard exit at 40 percent premium loss regardless, for gap, feed failure or IV collapse
- target: 70 percent premium gain, take half at 40 percent, trail the remainder
- trailing: after 40 percent, stop moves to breakeven on premium, then trails spot at 1.0 times ATR(5m)
- time stop: if 90 minutes have passed and spot has moved less than half the expected move, exit. The position is financing decay with no thesis.

### 6.5 Portfolio risk

| Rule | Value |
|---|---|
| Max risk per trade | 0.75 percent of capital |
| Max premium per trade | 2 percent of capital |
| Max concurrent positions | 2 |
| Max positions per cluster | 1 |
| Clusters | broad (NIFTY, SENSEX), financials (BANKNIFTY, FINNIFTY) |
| Max trades per day | 4 |
| Daily loss halt | 1.5 percent, flatten and stop |
| Consecutive losses | 3, halt for the day |
| Consecutive order rejects or API errors | 2, halt for the day |
| Feed staleness | 3 seconds, block entries. 30 seconds, flatten. |
| VIX intraday spike | +10 percent, halve size. +20 percent, flatten. |

The concurrent position cap of 2 is not arbitrary. At 0.75 percent risk per trade, two losing positions consume the entire 1.5 percent daily budget. Allowing a third would mean the daily loss limit and the position limit contradict each other, and in that contradiction the loss limit loses.

**The correlation rule is the most important one here.** If three or more agents propose the same direction on the same driver, that is one position, sized as one position. Not three. The realistic failure mode of this architecture is four simultaneous losses on a single RBI headline at four times the intended size, discovered afterwards.

### 6.6 Execution

Limit orders only, priced at last traded plus one tick. Market orders are reserved for forced exits, where a fill matters more than a price.

- expected slippage per side: 0.3 to 0.6 percent of premium for NIFTY at-the-money, 0.5 to 1.0 percent for the others and for out-of-the-money strikes
- round-trip cost including STT, exchange charges, GST and stamp: roughly 0.8 to 1.5 percent of premium
- rejection: reprice once, then abandon the signal. Never chase.
- partial fill: work the remainder for 5 seconds, then accept what filled and rescale the stop to actual size
- square-off failure: retry at widening prices three times, then a protected market order, then escalate to the broker desk. Never rely on the broker's auto square-off, which varies between 15:15 and 15:25.

### 6.7 Regulatory gate

SEBI's algorithmic trading framework for retail is live, with mandatory broker compliance from 1 April 2026. Before the first automated order the following must be true:

- orders originate only through the broker's approved API, never screen automation
- the strategy is registered with the exchange **through the broker**, with a unique algo identifier tagged on every order
- orders originate from a static IP whitelisted with the broker
- OAuth plus two-factor authentication is in place
- order logs are retained, and any change to trading logic triggers re-approval

This is a legal prerequisite, not an engineering task, and it needs your broker conversation to start early. A bot placing four orders a day is nowhere near the order-rate threshold that triggers full registration, but it is still an algo and still needs tagging.

---

## 7. Automation and reliability

### 7.1 The constraint nobody can engineer around

A desktop LSEG session requires Workspace running and logged in on the same machine. Workspace is licensed for individual use and explicitly not for server deployment. So:

- the bot runs on your laptop
- it is not a 99.9 percent uptime system, and no amount of code makes it one
- the honest target is "survives a normal day, fails loudly on an abnormal one"

The only path to unattended operation is a Platform session licence, which is a commercial decision, not a technical one. Do not build an RDP workaround. It breaks on the first audit and on the first Workspace auto-update.

### 7.2 Scheduling

Windows Task Scheduler launches a fresh process at 08:45, with "wake the computer to run this task" and "run as soon as possible after a missed start" both enabled. APScheduler runs the intraday timetable inside that process.

A fresh process per day is deliberate. Token state, session handles, socket buffers and slow memory leaks all reset. A long-running service accumulates exactly the failure modes you cannot debug at 14:00 on expiry day.

Task Scheduler handles the two things an in-process scheduler cannot: waking the machine, and firing after a missed start. It is also the only component that survives a reboot.

Timezone: `Asia/Kolkata` on the scheduler, UTC in the database, conversion only at the boundary. Check clock drift at preflight and abort if it exceeds two seconds, because the 15:12 square-off is a wall-clock event and a drifting clock is a silent risk.

If the laptop was asleep at 09:00, the catch-up rule is strict: **a monitoring gap over five minutes means no entries for the rest of the day.** Manage exits, do nothing else. Catching up must never mean trading news you missed.

### 7.3 The protective stop that survives the bot

After every fill, place a protective stop at the broker immediately, as a broker-side order. Not in the bot's memory.

This is the single most important reliability decision in the system. If the bot dies, the laptop sleeps, or Workspace updates itself mid-trade, the position is still protected by an order the broker holds. Everything else is recoverable. An unprotected position on a dying laptop is not.

### 7.4 Order safety

- write the intent row to SQLite **before** sending the order
- `client_order_id` is deterministic and sent as the broker tag
- on any timeout, do not resend. Query the order book by tag. The order may exist.
- the state that matters is `UNKNOWN`, meaning sent with no response. It never auto-retries. It resolves only by reconciliation.
- reconcile against broker positions at startup, every 60 seconds, and after every terminal order. **Broker wins.** Log every discrepancy.
- on restart mid-trade, enter recovery: reconcile, adopt any position, ensure a protective stop exists, no new entries until flat.

### 7.5 Stale feed versus quiet day

These look identical and must not be confused. Keep a 30-day baseline of story counts per index per hour of day. A genuinely quiet day still produces a non-zero tenth percentile. If the observed count is zero while the baseline tenth percentile is above zero, or if the same query that returned rows yesterday returns an empty frame with HTTP 200, the feed is stale. Block entries and alert.

Because LSEG truncates rather than errors when limits are hit, every response must also be checked for whether it covers the requested window.

### 7.6 Default state

`NO_TRADE`. Any unhandled exception, missing input, timeout, failed schema validation or ambiguous state resolves to no position, with a reason code written to the decisions table. Every degradation path ends in less risk, never in waiting to see.

---

## 8. Project structure and technical architecture

### 8.1 Stack

Python 3.11 or later. `lseg.data` for news. Broker SDK for quotes and orders. `pydantic-settings` for config, `keyring` for secrets, SQLite for state, `structlog` for JSON logs, `APScheduler` for the timetable. No message broker, no container, no cloud dependency. Every one of those would be a second thing to keep alive on a laptop.

### 8.2 Folder structure

```
lseg-news-trader/
├── README.md                     permanent rules for development
├── docs/
│   ├── ARCHITECTURE.md           this document
│   └── PREFLIGHT.md              entitlement and environment checks
├── config/
│   ├── base.toml                 shared settings
│   ├── paper.toml                paper environment overrides
│   ├── live.toml                 live environment overrides
│   ├── indices.toml              per-index code sets and entity weights
│   └── risk.toml                 every limit in section 6.5
├── src/
│   ├── app/
│   │   ├── main.py               entrypoint and timetable
│   │   ├── preflight.py          08:45 checks, fails closed
│   │   └── session.py            LSEG session lifecycle and reconnect
│   ├── ingest/
│   │   ├── poller.py             20s poll, one combined query
│   │   ├── normalise.py          URN parsing, source typing
│   │   ├── story_meta.py         subject_codes and PermID extraction
│   │   └── dedupe.py             version and novelty handling
│   ├── signal/
│   │   ├── router.py             story to index mapping
│   │   ├── classify.py           direction and confidence
│   │   ├── score.py              decay, weighting, aggregation
│   │   └── gates.py              thresholds and blackouts
│   ├── agents/
│   │   ├── base.py               the analyse() contract
│   │   ├── nifty.py
│   │   ├── banknifty.py
│   │   ├── sensex.py
│   │   ├── finnifty.py
│   │   └── central.py            driver collapse, cluster cap, approval
│   ├── market/
│   │   ├── quotes.py             broker websocket
│   │   ├── indicators.py         RSI, VWAP, ATR
│   │   ├── chain.py              option chain and contract selection
│   │   └── greeks.py             delta and theta estimates
│   ├── execution/
│   │   ├── broker.py             adapter interface
│   │   ├── dhan.py               concrete adapter
│   │   ├── orders.py             state machine
│   │   └── reconcile.py          position reconciliation
│   ├── risk/
│   │   ├── book.py               open positions and exposure
│   │   ├── limits.py             rule enforcement
│   │   └── killswitch.py         halt and flatten
│   ├── store/
│   │   ├── schema.sql
│   │   ├── db.py
│   │   └── audit.py              append-only log
│   └── report/
│       └── session_report.py     15:20 daily report
├── scripts/
│   ├── browse_codes.py           enumerate QCodes for our indices
│   ├── check_feed.py             test one, story density
│   └── check_chain.py            test two, option chain access
├── tests/
│   ├── fixtures/                 frozen news batches
│   └── ...
├── data/
│   ├── db/
│   └── cache/
└── logs/
```

### 8.3 Core tables

```
runs(id, trade_date, started_at, ended_at, config_hash, status)
news_items(story_id PK, published_at, ingested_at, source, headline, raw_hash)
story_meta(story_id PK, subject_codes_json, permids_json, resolved_at, attempts)
signals(id, run_id, index_name, story_id, direction, confidence, weight, contribution, model_version)
proposals(id, run_id, index_name, direction, purity, intensity, driver_key, supporting_json, created_at)
decisions(id, proposal_id, verdict, reason_codes, market_ctx_json, risk_ctx_json, config_hash)
orders(client_order_id PK, decision_id, broker_order_id, symbol, side, qty, price, state, sent_at, acked_at)
fills(fill_id PK, client_order_id, qty, price, ts)
positions(id, trade_date, symbol, net_qty, avg_price, stop, target, opened_at, closed_at, realised_pnl)
pnl_snapshots(ts, realised, unrealised, exposure, open_positions)
audit_log(id, ts, actor, action, payload_json)
```

`config_hash` on every decision means a bad trade can be tied to the exact parameter set that produced it. `model_version` on every signal means a classifier change is attributable.

### 8.4 Latency budget

| Stage | Realistic |
|---|---|
| Publication to LSEG ingest | seconds to minutes, not SLA'd |
| Poll interval | 20 seconds |
| Story metadata fetch | 0.3 to 1 second, plus up to 2 minutes if codes are unresolved |
| Classification | 0.2 to 1 second |
| Central decision | under 10 milliseconds |
| Order round trip | 100 to 400 milliseconds |

End to end, p50 around 30 to 60 seconds, p95 around 2 to 3 minutes. Dominated by polling cadence and metadata enrichment, not by compute. That is acceptable for a 30 to 120 minute hold and hopeless for a 30 second one. Design around the assumption that we are late, and size as if we are late.

---

## 9. Where I disagree with the brief

Stated plainly, because the brief asks to be challenged.

**1. Four independent agents is one bet, not four.** Correlations run 0.87 to 0.99. The architecture is still worth building, but only because four interpretations of one news stream produce a better single view, and because FINNIFTY against BANKNIFTY is a real relative-value pair. It is not four diversified strategies, and the risk code must not treat it as if it were.

**2. The QCode method is slower than the headlines it classifies.** The article's own note about empty `subject_codes` on breaking stories is the tell. The design answer is to trade clusters rather than headlines, which makes the latency irrelevant, but it also means the bot will never capture the first move. That is a real cost and you should accept it consciously.

**3. Sentiment is the whole model and LSEG does not supply it.** The article proves classification works. It says nothing about direction. Our +1/-1/0 layer carries all the alpha, and it is the least verified component in the system. Expect to iterate on it more than on anything else.

**4. BANKNIFTY and FINNIFTY have no weekly options.** Two of your four indices cannot be traded the way the brief implies. This changes the economics, not just the implementation.

**5. Reliable automation has a ceiling imposed by licensing.** Workspace cannot run on a server. The laptop is the production environment. Plan for a system that fails safely rather than one that never fails.

**6. SENSEX is probably not worth trading.** Correlation with NIFTY is around 0.99, spreads are wider, and depth is thinner. I have kept it in the architecture as specified, but recommend it ships disabled by default until you measure its liquidity against NIFTY on live data. One line of config, no code change.

**7. The backtest will flatter the strategy.** Historical news archives contain codes that were assigned and stories that were edited after publication. A backtest sees a cleaner, better classified feed than production will ever see. Expect live results to be materially worse, and discount any backtest that does not account for it.

---

## 10. Open questions and decisions needing your approval

### Blocking, must be answered before any code

1. **Feed density.** Does your LSEG news feed carry Indian company and RBI news at usable density? Run `scripts/check_feed.py` or the queries in `PREFLIGHT.md`. If density is low, the project stops here.
2. **Option chain access.** Can you pull index option chains with strikes, expiries, OI and IV programmatically? If not, the options layer moves to the broker API and the architecture changes.
3. **Sentiment entitlement.** Do you hold Machine Readable News with sentiment tags? If yes, we delete our classifier. If no, we build it.
4. **Broker.** Which broker do you hold an account with, and do they support algo registration and a static IP? This gates live trading entirely.
5. **Capital.** The sizing in section 6.3 assumes 10 lakh. Every number scales from it.

### Decisions I recommend, needing a yes or no

6. Accept the cluster-based signal rather than headline-based, with the consequence that the bot is a drift trader, not a first-mover.
7. Accept the driver-collapse rule, where three agreeing agents become one position rather than three.
8. Accept SENSEX shipping disabled by default.
9. Accept the single constrained classifier call, or restrict to a lexicon if you prefer no model dependency.
10. Accept the laptop as the production environment, with the reliability ceiling that implies.

### Deferred by agreement

11. Backtesting design. Acknowledged as the next stage after this proposal, and the gate before any live order.
12. Parameter calibration. Every threshold in section 5.3 and 6.5 is a placeholder until backtested.
13. Platform session licensing, if unattended operation becomes a requirement.

---

## Appendix: how the five research streams were reconciled

Four conflicts surfaced between the research agents. Each is resolved here rather than averaged.

**Lot sizes.** Two agents disagreed, 65/30/60/20 against 75/35. Resolved in favour of 65/30/60/20 because those values produce contract values inside the SEBI 15 to 20 lakh band at current index levels, while 75/35 would put BANKNIFTY at roughly 22 lakh, outside it. More importantly, the conflict is a design signal: lot size must be read from the instrument master at runtime, so the disagreement cannot recur in code.

**Daily loss limit.** One agent proposed 2 percent, another 1.5 percent. Resolved at 1.5 percent, because it is the only value internally consistent with a 0.75 percent per-trade risk and a two-position cap. At 2 percent, two losers would not trigger the halt, and the position limit would be doing the loss limit's job.

**Entry cutoff.** Proposed values ranged from 14:15 to 15:05. Resolved at 14:15 for new entries, because a 60 to 90 minute hold must be able to complete before the 15:12 square-off. A 15:05 cutoff would guarantee positions held for seven minutes or forcibly closed at a loss.

**VIX thresholds.** One agent used 12 as the floor for buying premium, another 13. Resolved with a single four-band table, since the difference is within calibration noise and having one table matters more than the exact boundary.

One proposal was rejected outright: dropping SENSEX from the architecture. The brief specifies four indices, so the architecture keeps four. The recommendation to disable it by default is recorded in section 9 instead, where you can accept or refuse it explicitly.
