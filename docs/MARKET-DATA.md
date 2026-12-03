# Market Data and Execution: Decision Record

3 December 2026. Answers one question: what supplies prices, and what supplies fills.

Tested live. Every URL below was actually called.

---

## 1. Alpaca cannot be the market side

This is not a configuration problem or a coverage gap that can be waited out. Alpaca's own documentation lists its securities coverage as **US Stocks and ETFs** and **US Options Securities**, sourced from the CTA, UTP and OPRA feeds. There is no Indian exchange, no NSE, no BSE, and no Indian index derivative of any kind.

NIFTY, BANKNIFTY, SENSEX and FINNIFTY do not exist in Alpaca's universe. A bot whose signal is Indian news about Indian indices has nothing to trade there.

### The one legitimate use, and its limits

Alpaca paper trading is free and its API is clean. It is a good place to test the parts of the system that have nothing to do with India:

- the order state machine, including `UNKNOWN` and partial fills
- reconciliation against broker positions
- the risk book, kill switch and daily loss halt
- the scheduler, preflight and session report

That is real value. A bug in reconciliation is a bug regardless of venue.

But be clear about what it does not do. It cannot test the strategy, because the signal is Indian and the instrument is American. Every trade would be meaningless as evidence about edge. It validates plumbing and nothing else.

There is also a cost wrinkle. On the free Basic plan, options data is the **indicative pricing feed**, not OPRA, and historical access is limited to data older than 15 minutes. Real OPRA coverage is Algo Trader Plus at 99 dollars a month. For a plumbing test, indicative is fine. Do not build a strategy conclusion on it.

**Recommendation:** optional, low priority. Build it only if the order state machine turns out to be the riskiest component, which it might be. Do not let it delay the Indian path.

### 1b. Connecting Alpaca to TradingView does not change anything

Tested 3 December 2026. Alpaca does integrate with TradingView, so the connection is real. It does not help, for three independent reasons.

**TradingView is a front end, not a gateway.** It renders charts, collects clicks and forwards orders to the broker you connected. Execution and clearing still happen at Alpaca. An intermediary cannot grant execution rights that the executing broker does not hold. Alpaca has no membership of NSE or BSE, so a NIFTY order arriving through TradingView is still a NIFTY order arriving at a broker that cannot fill it.

**Charting access is not trading access.** TradingView displays NIFTY, BANKNIFTY and SENSEX because it licenses exchange data for display. That is a data licence. It says nothing about who may execute. This is the specific confusion worth naming, because the charts make the market look available.

**TradingView has no official API for programmatic order placement.** The supported automation path is alert webhooks, which are one-way triggers. A bot cannot call TradingView to place an order, and even if it could, the order would terminate at Alpaca.

So the answer is no, and no configuration changes it. The only way Alpaca trades Indian index options is if Alpaca becomes an Indian exchange member, which is not a thing that happens by connecting a chart.

The one honest variant: some international brokers offer NIFTY index CFDs on TradingView. That is a leveraged contract on the index level, not an exchange listed option. No strikes, no expiries, overnight financing, and counterparty risk instead of clearing house settlement. It would not test this strategy, because the strategy is about option premium, theta and implied volatility. Not recommended.

---

## 2. MegaBull: API exists, key rejected

Tested 3 December 2026 against `https://api.megabull.in` with the key from `.env`.

| Probe | Result |
|---|---|
| `trade.megabull.in/docs`, `/openapi.json`, `/redoc`, `/api/docs` | All return the same 2,337-byte SPA shell. Not real endpoints. |
| `megabull.in/api/docs` | 404 |
| `api.megabull.in/` with no auth | 401 `AuthenticationException`, Spring Security |
| `Authorization: Bearer <key>` | 401 **"Sorry, Your login credentials appear to be incorrect."** |
| `X-API-KEY`, `api-key`, `x-api-key`, `access-token` | 401 "Full authentication is required" |
| Seven path guesses with Bearer | All 401 with the same credentials message |

The key is a valid 36-character UUID. Bearer is clearly the right header, because it produces a different error from the unauthenticated case. The credential itself is rejected.

Three possible explanations, and I cannot distinguish between them without information only you have:

1. The key is expired, revoked, or was regenerated after you copied it.
2. The key is not a bearer token. It may need exchanging at a login endpoint first, which would be normal for a Spring application.
3. It belongs to a different environment than `api.megabull.in`.

There is **no public API documentation**. I searched and found nothing. Guessing at a live broker's endpoints is not something I will do repeatedly, so this stops here until you can answer one question: where did the key come from, and is there an API or developer page inside your MegaBull account?

### What this means for the build

MegaBull is a paper trading simulator, which is the right idea for a forward test. But an undocumented API is a schedule risk, not a detail. If the docs turn up, it becomes the forward-test venue. If they do not, the forward test runs on the Dhan sandbox, which is documented and covers the full order lifecycle.

The architecture is unaffected either way, because the Place Trade Agent talks to a broker adapter interface. Whichever venue is used first, the other can be added later without touching the agents.

---

## 2b. The market side for Indian options: Dhan

Dhan is the strongest fit, and the reason is specific: it has a real sandbox that covers the full order lifecycle.

**Sandbox base URL:** `https://sandbox.dhan.co/v2`, with a separate token from `cloud.dhanhq.co`.

Endpoints confirmed available in sandbox:

```
POST   /orders                  place order
PUT    /orders/{id}             modify
DELETE /orders/{id}             cancel
GET    /orders                  order book
GET    /trades                  trade book
GET    /positions               positions
GET    /holdings                holdings
POST   /killswitch              kill switch
POST   /margincalculator        margin
POST   /charts/intraday         intraday historical
POST   /charts/historical       daily historical
```

That is enough to run a genuine forward test: real instrument universe, real order payloads, simulated fills, full position and PnL tracking, and a kill switch that can be exercised without risking money.

**Rate limits, which shape the polling design:**

| Category | Limit |
|---|---|
| Orders | 10 per second, 7,000 per day |
| Data | 5 per second, 100,000 per day |
| Market quote | 1 per second, 1,000 instruments per request |
| **Option chain** | **1 request per 3 seconds, 1 scrip per request** |

The option chain limit is the binding one. Four indices at one request per three seconds each is a twelve-second full refresh cycle. That is compatible with the 20 second news poll and the 5 minute RSI, so it costs nothing. It would be fatal for a scalping design, which this is not.

One request returning 1,000 instruments per market quote call is generous and covers all four indices in a single call.

---

## 3. Historical options data

This splits into two problems that are often confused. Daily history is free and solved. Intraday history is neither.

### 3.1 Daily history is free, complete and working

The NSE unified bhavcopy archive. Verified working:

```
https://nsearchives.nseindia.com/content/fo/BhavCopy_NSE_FO_0_0_0_YYYYMMDD_F_0000.csv.zip
```

One file per trading day, roughly 1.2 MB compressed, 38,004 rows for 1 December 2026. Fields include expiry, strike, option type, OHLC, underlying price, settlement, **open interest**, change in open interest, volume, and **board lot quantity**.

Index option coverage that day: 6,861 rows across four indices.

This file settles several open questions by itself:

| Index | Lot size | Expiries present on 1 Dec 2026 |
|---|---|---|
| NIFTY | **65** | 1, 8, 15, 22, 29 Dec, all Tuesdays, plus monthlies out to 2031 |
| BANKNIFTY | **30** | 29 Dec, 25 Jan, 23 Feb, 30 Mar, 29 Jun, 28 Sep. **No weeklies.** |
| FINNIFTY | **60** | 29 Dec, 25 Jan, 23 Feb. **No weeklies.** |
| MIDCPNIFTY | 120 | 29 Dec, 25 Jan, 23 Feb |
| SENSEX | **absent** | BSE product, not in the NSE file |

So the lot size argument is closed. 65, 30, 60 and 20. The research agent that said 75 and 35 was wrong, and the one that said 65 and 30 was right. Median open interest on a NIFTY contract that day was 4,420 lots, which is healthy.

The expiry structure is also confirmed rather than inferred. NIFTY has Tuesday weeklies. BANKNIFTY and FINNIFTY do not have weeklies at all. A design that buys weekly BANKNIFTY is impossible, not merely suboptimal.

### 3.2 The catch: bhavcopy is daily only

One OHLC per contract per day. For an intraday strategy holding 30 to 120 minutes, that is not enough to simulate entries and exits honestly.

You can get a crude read from it, by entering at some fraction of the day's range and exiting at another, but that is a guess dressed as a backtest. It will flatter the strategy because it cannot see intraday path, spread widening, or the moment when a stop would have been hit before the target.

### 3.3 Intraday history is the real constraint

Three routes, none of them free and easy.

**Route A, cache forward from today.** Broker APIs serve intraday candles for live contracts, but they cannot serve expired ones retroactively. Zerodha states this plainly: the instrument master only returns tokens for contracts that are live, and `continuous=1` works for **futures only**, not options. So the only way to build your own intraday options history is to start recording now. In three months you have three months of data. In twelve, a year.

**Route B, pay a vendor.** Indian tick and minute-level options history is sold by data vendors, typically per month of history or per symbol. I have not verified pricing or coverage for any of them and will not guess. This needs a conversation with the vendor, not a web search.

**Route C, reconstruct from the underlying.** Take the index level, an implied volatility surface, and price the option yourself. Cheap, complete, and wrong in exactly the situations that matter, because it assumes your IV estimate matches the market's at the moment you would have traded.

### 3.4 SENSEX has an extra problem

BSE's bhavcopy is not openly fetchable. The URL returns HTTP 200 but the body is their web application's HTML shell, 16,612 bytes, identical for a trading day and a Saturday. That is an anti-bot page, not data.

Getting SENSEX history means driving their site with a session, or finding another source. Combined with the earlier finding that SENSEX correlates at 0.99 with NIFTY and has thinner depth, this is a third independent reason to ship it disabled.

### 3.5 The LSEG expired-options article is not a route for this project

Article: `https://developers.lseg.com/en/article-catalog/article/finding-expired-options-and-backtesting-a-short-iron-condor-stra`
Notebook: `https://github.com/LSEG-API-Samples/Article.EikonAPI.RDP.Python.OptionStrategyBacktesting`

The article does **not** expose a single API that returns expired options. It reconstructs candidate RICs from Refinitiv RIC rules and exchange rules, then validates them one at a time. Its scope is OPRA exchange-traded US index and equity options, AM settled, third Friday of each month. The worked example is NDX from 2015 to October 2021. The tested assets are NDX, SPX, IBM, TWTR and AAPL.

The API calls in the notebook are:

```python
rdp.open_desktop_session(app_key)
rdp.get_data(universe=asset, fields=["TR.CAEffectiveDate", "TR.CAAdjustmentFactor", "TR.CAAdjustmentType"], parameters={"CAEventType": "SSP", "SDate": ..., "EDate": "-50Y"})
rdp.get_data(asset, fields=["TR.PriceClose"], parameters={"SDate": date})
rdp.get_historical_price_summaries(RIC, start=sdate, end=edate, interval=rdp.Intervals.DAILY, fields=["BID", "ASK", "TRDPRC_1"])
rdp.get_historical_price_summaries(".VIX", start=sdate_req, end=edate_1, fields=["TRDPRC_1"], interval=rdp.Intervals.DAILY)
```

The article's own limits matter more than its example. It says reconstruction is not easily scalable, weekly expiries and other asset classes are not covered, transaction costs are zero, illiquid OTM strikes often have no contract, and validation can hit the 10,000 request daily limit. The repository's `Datasets` folder contains only processed strategy spreadsheets for US underlyings, not raw reusable options history.

Consequence for this project: **no change to the data plan.** LSEG remains news, prices, constituents and fundamentals. NSE bhavcopy remains daily historical options. Intraday options history must still be cached forward from live sessions. The article is a useful warning about RIC reconstruction effort, not a new data source for NIFTY, BANKNIFTY, FINNIFTY or SENSEX.

A fresh live retest of the article's exact RIC was attempted on `lseg-data` 2.1.1 but was blocked by the local execution policy. No new live result is claimed from that attempt. The earlier verified negative for LSEG options data in `rules.md` section 4 remains the evidence.

---

## 4. What I recommend

**Forward test:** Dhan sandbox. It covers the whole order lifecycle, it is free, it uses real Indian instruments, and its rate limits fit the design. This replaces Alpaca entirely for the Indian path.

**Backtest, stage one:** NSE bhavcopy, daily resolution. Ask a narrow question that daily data can actually answer. Does a news cluster on a given day predict the sign of the index move over the following session? That is testable today, for free, with no vendor and no waiting. If the answer is no, the intraday version will not be better, and the project stops before anyone spends money on data.

**Backtest, stage two:** intraday. Start caching option chains daily from the day the pipeline runs. Do not wait for a vendor quote to begin, because every day not caching is a day permanently lost from the history.

**Do not** attempt an intraday backtest on daily bars. That is the single easiest way to produce a beautiful equity curve that cannot be reproduced live.

---

## 5. What this changes in the architecture

| Section | Was | Now |
|---|---|---|
| 6.1 lot sizes | Indicative, flagged as uncertain | Confirmed: 65 / 30 / 60 / 20 |
| 6.1 expiries | Inferred from research | Confirmed from the exchange file |
| 8.1 stack | Broker adapter unspecified | Dhan adapter, with an Alpaca adapter as an optional test harness |
| 2 capability table | Option chain "must test" | Confirmed unavailable from LSEG, confirmed available from Dhan |
| 6.2 strike selection | Liquidity filter by OI | Unchanged, and now calibratable against real bhavcopy OI |

---

## 6. Still unverified

1. **Does Dhan's historical intraday endpoint cover expired option contracts?** Unknown without a token. Test it the day the sandbox token exists. If it does cover expired contracts, Route A becomes unnecessary and the backtest problem largely dissolves.
2. **Vendor pricing for intraday options history.** Not researched, deliberately. No numbers invented.
3. **BSE bhavcopy access method.** Requires session handling. Deferred, consistent with deferring SENSEX.
4. **Whether the sandbox fills are realistic.** Sandbox fills are usually at the quoted price with no queue. Expect live to be worse by 0.5 to 1 percent per round trip, as section 6.6 already says.
