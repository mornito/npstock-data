# NEPSE Data — canonical portable dataset

Personal, non-commercial research use only. **Do not redistribute.**
Anchor session **2026-12-18**, basis
`canonical_adjusted_bonus_rights_cash_excluded`,
factor_version `canonical-v1-anchor-2026-12-18`.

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
- `canonical_daily.csv` (446,705 rows, 287 equities,
  1995-07-20..2026-12-18), `canonical_weekly.csv`, `canonical_monthly.csv`
  (Dec 2026 monthly is provisional, `is_complete=0` at this anchor)
- `index_daily.csv` (6,755 rows, NEPSE index, unadjusted)
- `intraday_fs_adj.csv` (868,960 bars: 30m 484,798 / 1H 254,394 /
  2H 129,768, floorsheet true OHLCV, 2025-11-27..2026-12-18) and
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
  session: 2026-07-24. Per-bar `incomplete_fs_session` flags are set.
- HF intraday is normalised (pre-open folded into 11:00, post-close
  into the last bar; flagged per bar) and sparse — never concatenate
  hf+fs without deduplicating (session, bar, symbol).
- Intraday close is last-trade and differs from the official daily
  close on ~21% of symbols; that is expected, not an adjustment error.
- Pre-2020 `raw_open` is systematically the previous close (source
  convention), not a true open. Raw values are never altered.
- Snapshot close marks are **gated and not included** (first live
  session Mon 2026-12-21 must verify against daily close/volume and be
  explicitly admitted). ChartNepali intraday is terms-blocked and not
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
