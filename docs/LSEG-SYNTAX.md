# LSEG Syntax: Corrected

3 December 2026. Supersedes the market data conclusions in `VERIFICATION.md`.

I was wrong about fundamentals. They are available. The problem was the instrument identifiers, not the entitlement.

---

## 1. The error

I tested `HDFCBANK.NS`, `ICICIBANK.NS`, `RELIANCE.NS` and `AXISBANK.NS`. All failed. I concluded there was no Indian equity data.

Those RICs do not exist. LSEG does not use the NSE ticker convention. It uses a shortened four-letter mnemonic.

| What I tried | What actually works |
|---|---|
| `HDFCBANK.NS` | **`HDBK.NS`** |
| `ICICIBANK.NS` | **`ICBK.NS`** |
| `RELIANCE.NS` | **`RELI.NS`** |
| `AXISBANK.NS` | **`AXBK.NS`** |
| `SBIN.NS` | **`SBI.NS`** |
| `KOTAKBANK.NS` | **`KTKM.NS`** |
| `LT.NS` | **`LART.NS`** |
| `M&M.NS` | **`MAHM.NS`** |

The lesson is not "remember the abbreviations". The lesson is **never construct a RIC from a company name**. Resolve it, every time, through the search API. A guessed identifier either fails loudly, which is survivable, or resolves to the wrong instrument, which is not. `SBIN.NS` did exactly that and returned "SBI Nifty Next 50 ETF" with a plausible price.

---

## 2. Resolving any instrument

```python
import lseg.data as ld
ld.open_session()

r = ld.discovery.search(query="HDFC Bank", view=ld.discovery.Views.EQUITY_INSTRUMENTS, top=10)
print(r[["DocumentTitle", "RIC", "PermID"]])
```

Returns `RIC` and `PermID` together. This is the only safe way to go from a name to a tradeable identifier, and it is also how a `P:` PermID from a news story gets mapped back to an instrument.

---

## 3. Index constituents: the `0#` prefix

`ld.get_data("0#.NSEI", ...)` fails. `ld.discovery.Chain(".NSEI")` hangs. The working form is `Chain` with the hash prefix:

```python
cons = ld.discovery.Chain("0#.NSEI").constituents
```

Returns a plain list of RICs.

| Index | Chain | Result |
|---|---|---|
| NIFTY 50 | `0#.NSEI` | **50 constituents** |
| BANK NIFTY | `0#.NSEBANK` | **14 constituents** |
| FIN NIFTY | `0#.NIFTYFIN` | **20 constituents** |
| SENSEX | `0#.BSESN` | **`NotEntitled`** |

SENSEX fails with `Access Denied: User req to PE(9223)`. That is an entitlement gap on BSE index data, and it is now the fourth independent reason to ship SENSEX disabled.

---

## 3A. News archive paging

Verified on 2026-12-05. `ld.news.get_headlines` accepts `order_by="oldToNew"` on a recent window. On an archive window it fails with:

```text
lseg.data._errors.LDError: Error code 400 | Old-to-New sort order is not allowed for archive headlines. Use another sort order instead.
```

For archive history, use `newToOld` with a backward cursor:

```python
import lseg.data as ld

ld.open_session()
frame = ld.news.get_headlines(
    query="(G:5B) AND source:RTRS",
    start=window_start,
    end=cursor,
    count=2500,
    order_by="newToOld",
)
# The index is tz-naive but its values are UTC.
frame.index = frame.index.tz_localize("UTC")
cursor = frame.index.min() - pd.Timedelta(seconds=1)
```

Stop on an empty page or when `cursor <= window_start`. Collapse page overlaps by `storyId`, not by timestamp. `scripts/fetch_news_archive.py` implements this contract and records the raw, timestamp-deduplicated and story-id-deduplicated row counts in a manifest.

---

## 3B. One session owner

One machine runs one LSEG session host. Start it once:

```text
python scripts/lseg_session_host.py --serve
```

The host opens one Desktop session, verifies it with one real `.NSEI`
`TR.PriceClose` call, then serves a whitelist on `127.0.0.1:9001`:
`get_headlines`, `get_data`, `get_historical_price_summaries` and
`discovery.search`. It logs open, health, request, error and close events to
`logs/lseg_session_host.jsonl`.

Job scripts use `scripts/lseg_client.py`:

```text
python scripts/lseg_client.py --health
python scripts/lseg_client.py --request get_data --args-json '[".NSEI"]' --kwargs-json '{"fields":["TR.PriceClose"]}'
python scripts/lseg_client.py --shutdown
```

The client checks host health first and never calls `ld.open_session()`. If the
host is absent, it fails with a clear instruction instead of starting a second
session. The host runs one health call every 30 seconds and closes the session
with `ld.close_session()` on SIGINT, SIGTERM and normal exit.

`lseg-data.config.json` at the project root raises the library HTTP request
timeout to 60 seconds and enables file logging to `logs/lseg-data-lib.log`. The
old daemon-thread timeout wrapper remains only as a tested utility. It is not
on the live session path, because a blocked vendor thread could not be cancelled.

---

## 4. Fundamentals: what works

Confirmed working on `HDBK.NS`:

| Field | Value returned |
|---|---|
| `TR.CommonName` | HDFC Bank Limited |
| `TR.PE` | 16.53 |
| `TR.NetIncome` | 760,259,700,000 |
| `TR.CompanyMarketCap` | 13,314,192,878,335 |
| `TR.EBITDA` | 1,545,870,300,000 |
| `TR.DividendYield` | 1.51 |
| `TR.FreeFloat` | 15,380,903,050 shares |
| `TR.SharesOutstanding` | available |

`TR.BasicEPS` fails with a formula error. Use `TR.PE` and `TR.NetIncome` instead, or resolve the correct EPS field separately.

So the Main Index Agent's context pack does not have to be static after all. It can carry live fundamentals per constituent, which is better than what I proposed.

---

## 5. Index weights: empty as a field, derivable as arithmetic

Two things are true at once here.

**The weight fields return nothing.**

```
TR.IndexConstituentWeightPercent  ->  column exists, every value is ""
TR.IndexWeight                    ->  field silently dropped
```

**But the index is free-float market cap weighted, and both inputs are available.** So the weight is arithmetic:

```
weight_i = (FreeFloat_i × Price_i) / Σ(FreeFloat × Price)
```

Computed for NIFTY 50 on 3 December 2026:

| Constituent | RIC | Computed weight |
|---|---|---|
| HDFC Bank | HDBK.NS | 11.39% |
| ICICI Bank | ICBK.NS | 9.85% |
| Reliance Industries | RELI.NS | 7.58% |
| Bharti Airtel | BRTI.NS | 5.17% |
| Larsen and Toubro | LART.NS | 3.98% |
| State Bank of India | SBI.NS | 3.86% |
| Axis Bank | AXBK.NS | 3.65% |
| Infosys | INFY.NS | 3.39% |
| Kotak Mahindra Bank | KTKM.NS | 3.19% |
| Mahindra and Mahindra | MAHM.NS | 2.66% |
| Bajaj Finance | BJFN.NS | 2.57% |
| ITC | ITC.NS | 2.40% |

The ordering matches the published index. HDFC Bank first, then ICICI, Reliance, Airtel, L&T, SBI. The values are close to published weights, with the difference explained by the free-float adjustment NSE applies and by the date of the calculation.

This is enough for the job it has to do. A signal weight does not need four decimal places. It needs to know that HDFC Bank matters four times more than ITC, and it does.

**Refresh daily, not quarterly.** One `get_data` call over 50 RICs returns price and free float together, so the weight table costs one API call per day.

---

## 6. The constituent map, and a correction

The overlap is not what I said earlier.

| Pair | Shared names | Reading |
|---|---|---|
| BANKNIFTY inside FINNIFTY | **5 of 14** | Not contained |
| BANKNIFTY inside NIFTY 50 | 5 of 14 | 36% |
| FINNIFTY inside NIFTY 50 | 12 of 20 | 60% |

I previously wrote that BANKNIFTY sits inside FINNIFTY. With the current constituents that is false. BANKNIFTY is 14 names, nine of which are not in FINNIFTY: AUFI, BOB, CNBK, FED, IDFB, INBK, PNBK, UNBK, YESB. That is a public sector bank and small private bank book.

FINNIFTY is a different animal. Its non-NIFTY names are CHLA, ICIL, LICH, MAXI, MUTT, PWFC, RECM, SBIC, which is NBFC, insurance and housing finance.

**This makes the relative-value case stronger, not weaker.** BANKNIFTY and FINNIFTY respond to genuinely different drivers. A PSU bank recapitalisation story hits BANKNIFTY and barely touches FINNIFTY. An insurance regulation story does the reverse. That divergence is tradeable, and it is the one place where four index groups produce information rather than duplication.

---

## 7. Working code

```python
import lseg.data as ld
ld.open_session()

# resolve, never guess
hit = ld.discovery.search(query="HDFC Bank",
                          view=ld.discovery.Views.EQUITY_INSTRUMENTS, top=5)
ric = hit.loc[hit["RIC"].notna(), "RIC"].iloc[0]      # HDBK.NS

# constituents
cons = ld.discovery.Chain("0#.NSEI").constituents      # list of 50 RICs

# weights, computed
d = ld.get_data(cons, fields=["TR.CommonName", "TR.PriceClose", "TR.FreeFloat"])
d["ffmc"] = d["Price Close"] * d["Free Float"]
d["weight"] = d["ffmc"] / d["ffmc"].sum() * 100

# fundamentals for the context pack
ld.get_data(ric, fields=["TR.CommonName", "TR.PE", "TR.NetIncome",
                         "TR.CompanyMarketCap", "TR.DividendYield"])
```

---

## 8. Capital: what the sizing basis should be

**The Dhan sandbox balance is not capital.** The documentation does not state a starting virtual balance. It exposes `GET /fundlimit`, which will report one once a sandbox token exists. Whatever that number is, it is simulated money and it must not drive position sizing.

If the bot sizes against a large sandbox balance, it will take trades measured in dozens of lots. Those results would be unattainable with real money, and the forward test would validate a strategy nobody can fund. That is the single most likely way to waste the forward test.

So `capital_inr` in `config/risk.toml` is a **sizing basis**, and it represents intended live capital. The sandbox balance only needs to be large enough not to reject the orders.

### Why 15,00,000

The risk framework is scale-invariant. Risk per trade, premium cap, concurrent positions and the daily halt are all percentages, so they hold at any capital. The only thing capital changes is **whether one lot fits inside the premium cap**. That is the binding constraint, and it is absolute, not proportional.

At a 2 percent premium cap, the premium budget is 2 percent of capital:

| Capital | Premium budget | NIFTY weekly ~8,450 | BANKNIFTY monthly ~27,000 |
|---|---|---|---|
| 5,00,000 | 10,000 | fits | **2.7x over** |
| 13,50,000 | 27,000 | fits | exactly at the limit |
| **15,00,000** | **30,000** | fits, 3 lots allowed | **fits, 1 lot** |

At 15,00,000 the framework stays internally consistent: two concurrent positions at 0.75 percent risk each equals 1.5 percent, which is exactly the daily loss halt. That relationship held at five lakh too, because it is proportional. What changes is that the monthly contracts now fit.

Estimated at-the-money premiums, which must be replaced with live quotes:

| Index | Expiry | Premium per lot | At 15 lakh |
|---|---|---|---|
| NIFTY 50 | weekly, 5 DTE | ~8,450 | Fits, up to 3 lots |
| SENSEX | weekly, 5 DTE | ~9,400 | Fits, up to 3 lots |
| BANK NIFTY | monthly, 25 DTE | ~27,000 | Fits, 1 lot |
| FIN NIFTY | monthly, 25 DTE | ~27,000 | Fits, 1 lot |

### Consequence for the forward test

At 15,00,000 all four indices can trade one lot within the limits, so the shadow decision is no longer driven by capital. It is driven by data quality and by build order.

Recommended at Stage 10:

| Index | Status | Reason |
|---|---|---|
| NIFTY 50 | **Active** | Weeklies, deepest liquidity, verified constituents |
| BANK NIFTY | **Active** | Verified constituents, 14 names, fits at 1 lot |
| FIN NIFTY | **Active** | Verified constituents, 20 names, fits at 1 lot |
| SENSEX | **Shadow** | No LSEG constituents, BSE options data blocked, 0.99 correlation with NIFTY |

SENSEX becomes active once its static constituent list is verified against the BSE factsheet and it has completed one shadow session without error.

---

## 9. Still open

1. **MegaBull API.** See `MARKET-DATA.md`. The API exists but rejects the provided key.
2. **The correct EPS field.** `TR.BasicEPS` fails. Not blocking, `TR.PE` covers the need.
3. **Whether `TR.IndexConstituentWeightPercent` is empty for everyone or only for this entitlement.** Either way the computed weight works, so this is curiosity rather than a blocker.
4. **SENSEX constituent entitlement.** `PE(9223)`. Ask LSEG account management if it matters later.
