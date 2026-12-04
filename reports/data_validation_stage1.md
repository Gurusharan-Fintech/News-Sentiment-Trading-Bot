# Stage 8 data validation, stage one

Status: gate passed on 2026-12-04. This file contains validation only. No hit rate, edge or cost result is claimed here.

## Stored news

Source: `data/db/sentiment.db`.

- `news_items`: 846 rows, zero duplicate story ids.
- `story_meta`: 846 rows, zero orphans.
- `index_routing`: 100 rows, 80 distinct story ids. NIFTY 75, BANKNIFTY 5, FINNIFTY 6, SENSEX 14.
- 48 `published_at_utc` values are shared by more than one story.
- Coverage: 2026-12-01 270 stories, 2026-12-02 279, 2026-12-03 272, 2026-12-04 25.
- Session boundary is computed from config with `overnight_window`: previous session close to 09:00 IST.
- After applying that boundary and requiring a D+1 price, there are 2 usable pairs: 2026-12-02 to 2026-12-03 and 2026-12-03 to 2026-12-04.
- Four UTC calendar dates are insufficient on their own for a meaningful daily-resolution backtest.

## LSEG daily prices

Source: LSEG Desktop Session, `lseg-data` 2.1.1. `open_session()` reported `OpenState.Opened`.

Installed working call:

```python
ld.get_history(
    universe=['.NSEI', '.NSEBANK', '.NIFTYFIN'],
    fields=['TRDPRC_1'],
    interval='daily',
    start='2025-09-01',
    end='2026-12-04',
)
```

The notebook-style `from lseg.data import rdp` import is not the working call in this installation and was not used.

- Raw shape: 313 dates by 3 RICs. Cached long-form rows: 938 in `data/backtest/lseg_index_prices.csv`.
- Requested and observed UTC bounds: 2025-09-01 to 2026-12-04.
- Duplicate price rows: 0.
- `.NSEI`: 312 rows, missing 2025-09-01 against the bhavcopy date set.
- `.NSEBANK`: 313 rows, no missing dates against the bhavcopy date set.
- `.NIFTYFIN`: 313 rows, no missing dates against the bhavcopy date set.
- 2026-02-01 and 2026-11-08 appear in LSEG but not in the bhavcopy manifest.

## NSE bhavcopy

Source: official NSE archive URL documented in `docs/MARKET-DATA.md` 3.1. Local directory: `data/bhavcopy`. Manifests: `manifest.csv` and `manifest_summary.json`.

- 311 files validated against 311 manifest rows. Zero validation errors.
- Coverage: 2025-09-01 to 2026-12-04.
- No-file dates: 2025-10-02, 2025-10-22, 2025-11-05, 2025-12-25.
- SHA256, byte size, CSV member, required columns, `TradDt` and row count all match the manifest for every file.
- Duplicate full CSV rows: 598,785. These are raw duplicate rows in the source files, not missing rows.
- Contract continuity: NIFTY, BANKNIFTY and FINNIFTY each have option rows on all 311 validated dates and zero dates without option rows.

Lot sizes come from `NewBrdLotQty` for exact `TckrSymb` and `OptnTp in CE,PE`:

| Index | Dates | Observed lots |
|---|---|---|
| NIFTY | 2025-09-01 to 2025-10-28 | 75 |
| NIFTY | 2025-10-29 to 2025-12-30 | 65 and 75 |
| NIFTY | 2025-12-31 to 2026-12-04 | 65 |
| BANKNIFTY | 2025-09-01 to 2025-10-28 | 35 |
| BANKNIFTY | 2025-10-29 to 2025-12-30 | 30 and 35 |
| BANKNIFTY | 2025-12-31 to 2026-12-04 | 30 |
| FINNIFTY | 2025-09-01 to 2025-10-28 | 65 |
| FINNIFTY | 2025-10-29 to 2025-12-30 | 60 and 65 |
| FINNIFTY | 2025-12-31 to 2026-12-04 | 60 |

The gate passes. Stage one may proceed using only the two real D/D+1 pairs supported by stored news.
