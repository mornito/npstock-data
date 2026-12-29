# NEPSE Data — canonical portable dataset

> **Private repository. Personal, non-commercial research use only.
> Do not redistribute** (see Sources & licence). Information only —
> not investment advice.

Canonical NEPSE market dataset: index + ordinary equities, raw and
bonus/right-adjusted OHLCV on **one consistent basis** across
30m/1H/2H/1D/1W/1M, with adjustment factors, quality flags and
pipeline scripts. Anchor session **2026-12-28**; basis
`canonical_adjusted_bonus_rights_cash_excluded`; factor_version
`canonical-v1-anchor-2026-12-28`. Companion app: see
[`golden-gate/`](golden-gate/README.md) — Golden Gate Strategy
multi-timeframe EMA/RSI screener built on this dataset.

## Coverage (verified against manifest.json / canonical DB, 2026-12-29)

| File / timeframe | From | To | Bars/rows | Symbols | Sessions |
|---|---|---|---:|---:|---:|
| `canonical_daily.csv` (1D) | 1995-07-20 | 2026-12-28 | 447,822 | 287 | 5,273 distinct dates |
| `canonical_weekly.csv` (1W) | 1995-07-20 | 2026-12-28 | 103,928 | 287 | 3,130 weeks |
| `canonical_monthly.csv` (1M) | 1995-07-30 | 2026-12-28 | 25,243 | 287 | 1,375 months (Dec 2026 provisional, `is_complete=0`) |
| `index_daily.csv` (NEPSE index, 1D) | 1997-07-20 | 2026-12-28 | 6,759 | — | 6,759 |
| `intraday_fs_adj.csv` 30m | 2025-11-27 | 2026-12-29 | 494,906 | 282 | 248 |
| `intraday_fs_adj.csv` 1H | 2025-11-27 | 2026-12-29 | 259,773 | 282 | 248 |
| `intraday_fs_adj.csv` 2H | 2025-11-27 | 2026-12-29 | 132,524 | 282 | 248 |
| `intraday_hf_adj.csv` 30m/1H/2H (cross-check) | 2026-08-19 | 2026-12-18 | 34,229 / 18,256 / 9,377 | 281 | 17 sparse |
| `symbols.csv` / `symbol_quality.csv` | — | 2026-12-28 | 287 | 287 (278 active, 9 inactive) | — |
| `factor_steps.csv` (bonus/rights events) | 2011-10-02 | 2026-12-28 | 1,174 | 187 | 781 ex-dates |
| `factor_segments.csv` | 1995-07-20 | 2026-12-28 | 1,446 | 287 | — |
| `quality_flags.csv` / `session_quality.csv` | 2012-02-29 / 2026-01-25 | 2026-12-23 / 2026-12-17 | 117 / 6 | 86 / — | — |

Universe: 287 ordinary equities (Commercial Bank 19, Development
Bank 17, Finance 15, Hotel & Tourism 8, Hydropower 112, Investment
7, Life Insurance 15, Manufacturing 19, Microfinance 50, Non-Life
13, Others 10, Trading 2). Promoter shares, debentures, mutual
funds, preference shares and government bonds are excluded and
gate-checked absent. Inactive at anchor: BNL and NIL (last
2026-12-23), CMB (2019-05-21), KRBL (2024-12-24), NFD
(2014-08-03), RJBCL (2015-06-21), SRS (2020-07-27), WNLB
(2026-09-03), NLO (2026-09-30) — labelled
suppressed, not for confirmed screening. Intraday covers 282/287;
the 5 without bars are inactive. Session times are Asia/Kathmandu;
intraday bars are 11:00-aligned (pre-open folded into the 11:00 bar).

## Uses

- EMA 20/50/100/200 + RSI14 screening and golden-gate setups on
  30m–1M (see `golden-gate/`), proximity/confluence ranking
- Backtesting on a consistent adjusted basis (price-return; cash
  dividends unadjusted — do not present as total return)
- Import into other apps (SQLite/CSV; ISO dates, prices in NPR)
- Research on corporate-action effects using `factor_steps`

Not suitable for: redistribution/commercial products (licence),
total-return accounting without adding cash dividends, pre-2020
open-based patterns (see caveats), or live trading signals without
a verified forward feed.

## Sources & licence

- Daily/index: zeutonx/NEPSE-Data (upstream ShareSansar), equities
  and NEPSE index files only; 2026-12-01/14 gap-filled from a
  verified ShareSansar archive. No licence — personal use only.
- Intraday fs: sandil716/Nepse_Floorsheet (Hugging Face), true
  OHLCV from trades with genuine `trade_time` (NULL before
  2025-11-27, so no earlier intraday is fabricated). Personal
  non-commercial research only.
- Intraday hf: AnkitSanjyal/nepse-market-data 1m bars, 17 sparse
  sessions, research/educational; cross-check only.
- Snapshot marks: verified 2026-12-22 (21 Dec 15:00 mark matched official close 279/279) and admitted into Golden Gate intraday; not included in this export's intraday tables, which are floorsheet to 2026-12-29 and HF to 2026-12-18. Note the daily/index anchor is 2026-12-28 (daily source lags); the floorsheet intraday already includes the 2026-12-29 session.
- ChartNepali: terms-blocked, not used. Merolagani: never scraped.

## Update cadence

Daily rebuild (Mon–Fri after close) replaces the private Drive
copy; this GitHub repo is refreshed after each new daily session
lands (approved 2026-12-24), quiet on holidays/no-change. Each rebuild
moves the anchor/`factor_version` when a new session or corporate
action lands — cache keys must include `factor_version`.

## Reconstruct & verify (this repo)

Data is stored base64-split under `data-b64/` (connector text
limit). After cloning:

```bash
python3 scripts/reconstruct_data.py   # rebuilds data/*.csv.gz
sha256sum -c SHA256SUMS               # byte-identical check
gzip -dc data/canonical_daily.csv.gz | head
```

---
## The one rule

All indicator math (EMA/RSI/gate/scoring/backtest, every timeframe
30m/1H/2H/1D/1W/1M) uses the canonical **adjusted** series (`adj_*`)
only. Raw prices (`raw_*`) are for display/execution levels, converted
as `raw = adj / factor` at that date (factor = 1 at the anchor, so
anchor-date levels need no conversion). Never compare a raw price with
an adjusted EMA, and never `COALESCE(adj_close, close)` on a raw
source store — that pre-canonical policy is superseded.

- Bonus + rights adjusted; **cash dividends are NOT adjusted**
  (price-return, not total-return; historical cash ex-dates are not
  derivable from available fields — see `quality_flags`).
- `adj_price = raw_price × factor`; `adj_volume = raw_volume / factor`
  (factor-adjusted volume; raw volume and turnover preserved).
- The source's damped adjusted era (rights-pending TERP recomputation,
  31 symbols damped in 2022+) was **rebuilt** as true step factors, so
  1W EMA200 / 1M are usable subject to history-length suppressions.
- MLBBL adjusted values before 2016-07-26 are NULL (invalid source
  rights price, suppressed not invented) — start its history at
  `indicator_valid_from`. Stale/inactive symbols are listed in
  `v_suppressed_symbols`; do not use them for confirmed screening.
- Cache keys must include `factor_version`: a new corporate action
  rescales history when the anchor moves.

## Contents

- `nepse_canonical.db` — SQLite export DB (canonical tables + symbols
  + raw source fields + meta/export_meta + views)
- `canonical_daily.csv` (447,822 rows, 287 equities,
  1995-07-20..2026-12-28), `canonical_weekly.csv`, `canonical_monthly.csv`
  (Dec 2026 monthly is provisional, `is_complete=0` at this anchor)
- `index_daily.csv` (6,759 rows, NEPSE index, unadjusted)
- `intraday_fs_adj.csv` (887,203 bars: 30m 494,906 / 1H 259,773 /
  2H 132,524, floorsheet true OHLCV, 2025-11-27..2026-12-29) and
  `intraday_hf_adj.csv` (61,862 bars, 17 sparse sessions,
  cross-check only) — both raw + adjusted, `timeframe` column
- `symbols.csv`, `symbol_quality.csv`, `factor_steps.csv`,
  `factor_segments.csv`, `quality_flags.csv`, `session_quality.csv`
- `manifest.json` — counts, coverage, anchors, quality, sources/
  licences, gate results, sha256 hashes
- `README.md` — this file

Superseded files from the raw-only package (`daily_candles.csv`,
`index_candles.csv`, empty `intraday_candles.csv`) are replaced by the
canonical CSVs above; raw source fields (pct_change, prev_close, vwap,
adjustments text, source) are carried in `canonical_daily.csv` and the
`daily_source_fields` table.

## Schema (export DB)

- `canonical_daily(symbol, date, raw_open/high/low/close, raw_volume,
  turnover, transactions, factor, adj_open/high/low/close, adj_volume,
  basis, anchor_date, factor_version, quality_flags)`
- `canonical_weekly / canonical_monthly(symbol, week_start|month,
  last_session, sessions, [is_complete,] raw_close, adj OHLC,
  raw_volume, adj_volume, factor, basis, anchor_date, factor_version)`
- `index_daily(date, open, high, low, close, volume, turnover,
  basis='index_unadjusted', anchor_date)`
- `bars_30m/1h/2h_fs_adj` and `bars_30m/1h/2h_hf_adj(session_date,
  bar_start_npt, symbol, raw OHLC, adj OHLC, raw_volume, adj_volume,
  turnover, trades, factor, basis, anchor_date, factor_version,
  quality_flags, source)`; views `v_intraday_fs_adjusted` /
  `v_intraday_hf_adjusted` union them with a `timeframe` column
- `factor_steps`, `factor_segments` (factor for any date),
  `symbol_quality`, `quality_flags`, `session_quality`,
  `v_daily_adjusted`, `v_suppressed_symbols`
- `symbols(symbol, company_name, sector, first_date, last_date,
  bar_count, active_at_anchor, canonical/indicator_valid_from,
  suppressions, flags)`, `daily_source_fields`, `index_source_fields`,
  `meta`, `export_meta`

## Quality flags — do not silently use

- Incomplete floorsheet sessions (trades missing, volume
  reconciliation in `session_quality`): 2026-01-25, 2026-01-26, 2026-07-27, 2026-12-16, 2026-12-17. Missing fs
  sessions: 2026-07-24 only. Per-bar `incomplete_fs_session` flags are set.
- HF intraday is normalised (pre-open folded into 11:00, post-close
  into the last bar; flagged per bar) and sparse — never concatenate
  hf+fs without deduplicating (session, bar, symbol).
- Intraday close is last-trade and differs from the official daily
  close on ~21% of symbols; that is expected, not an adjustment error.
- Pre-2020 `raw_open` is systematically the previous close (source
  convention), not a true open. Raw values are never altered.
- Snapshot close marks were verified (21 Dec 15:00 vs official close:
  279/279 exact on price; final volume slightly incomplete) and admitted
  into Golden Gate intraday on 2026-12-22 with snapshot-derived provenance;
  they are not included in this export's intraday tables. ChartNepali intraday is terms-blocked and not
  used. See `manifest.json` sources for licences: floorsheet/HF data
  is personal-research only, do not redistribute.

## Use it

```python
import sqlite3
con = sqlite3.connect("nepse_canonical.db")
rows = con.execute(
    "SELECT date, adj_close, adj_volume, raw_close, factor "
    "FROM canonical_daily WHERE symbol=? AND adj_close IS NOT NULL "
    "ORDER BY date", ("NABIL",)).fetchall()
```
Excel/Laravel: open/import the CSVs (ISO dates, prices in NPR), or
point a read-only SQLite connection at `nepse_canonical.db`.

## Updating

`python3 update_nepse_data.py` pulls the daily source, rebuilds the raw
store (preserving the verified 2026-12-01/14 gap fill), rebuilds the
canonical layer, runs `canonical_gates.py` (fail-closed), and
regenerates this package in staging — live files and zips are replaced
only after every gate and package check passes. A new session moves
the anchor and `factor_version`. Drive replacement (same file id) is a
separate approved step; this pipeline never shares the file.


> **Repository storage note:** data files are stored base64-split under `data-b64/`; see [RECONSTRUCT.md](RECONSTRUCT.md) to rebuild `data/*.csv.gz` byte-identically.
