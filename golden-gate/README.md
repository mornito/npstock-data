# Golden Gate Strategy

NEPSE multi-timeframe EMA/RSI technical-opportunity screener built
on the canonical dataset in this repository (see `../README.md`).
Information only — not investment advice, no guaranteed returns.

> **What is in this folder:** the complete build specification
> (`MASTER_PROMPT.md`), data-source coverage/terms research
> (`DATA_COVERAGE.md`), the canonical-merge specification actually
> implemented (`CANONICAL_MERGE_SPEC.md`), and this deploy/use
> guide. **What is not here:** the live app's source code. The
> running system is a Muse fullstack space (`golden-gate-strategy`);
> Muse fullstack artifacts cannot be exported as source, so this
> folder is the honest rebuild package — spec + data + logic rules —
> not a pretend code dump. Indicator/pipeline code that *is*
> included lives in `../scripts/` (canonical adjustment, gates,
> export, snapshot collector, dataset update, reconstruction).

## What it does

- Scans **all 287 equity scrips** (280 active, 7 inactive labelled);
  watchlist is a subset filter, never the boundary
- **EMA 20/50/100/200 + Wilder RSI14** on 30m, 1H, 2H, 1D, 1W, 1M
  (monthly view-only for scoring)
- One canonical basis: bonus+right-adjusted series for all
  indicator math; cash dividends not adjusted (labelled);
  raw tradable prices for display/entry/stop, converted and
  labelled; chart defaults to raw candles with adjusted EMAs
  converted to raw scale + corporate-action markers, with a
  labelled Adjusted toggle
- Golden-gate rules: expansion excluded; contraction gate forming
  = Watch; breakout above gate top = Buy candidate, stop below
  gate bottom. Default EMA proximity threshold 2% (0.25–5%)
- Transparent 0–100 scoring: EMA proximity/confluence 25,
  multi-timeframe trend 25, RSI momentum 20, volume 10, market
  structure 10, liquidity/data quality 10. No buy-ready label from
  score or proximity alone; scores suppressed/reduced on missing,
  stale or flagged data
- Dashboard, screener (sector filter; sort by score/proximity/RSI),
  stock detail with chart switcher + side-by-side EMA matrix,
  opportunities, watchlist, in-app alerts, backtesting (no
  look-ahead, configurable stop/target/costs/slippage), data-health
  and settings

## Data requirements

This repository's dataset, reconstructed:

```bash
git clone <this private repo> && cd npstock-data
python3 scripts/reconstruct_data.py
sha256sum -c SHA256SUMS
```

Minimum tables: `canonical_daily/weekly/monthly`,
`intraday_fs_adj` (30m/1H/2H), `index_daily`, `symbols`,
`factor_steps/segments`, `symbol_quality`, `quality_flags`,
`session_quality`. Respect the flags: 5 incomplete floorsheet
sessions, missing 2026-07-24, suppressed/stale symbols, MLBBL
pre-2016-07-26, insufficient-history suppressions (e.g. weekly
EMA200 for 103 symbols, monthly EMA100 for 181). Never mix raw
prices with adjusted EMAs; cache keys include `factor_version`.

## Deploy option A — current live system (Muse space)

The production instance runs as the Muse fullstack space
`golden-gate-strategy` with a silent refresh **Mon–Fri 15:45
Asia/Kathmandu** (after close): appends new daily sessions for all
scrips with corporate-action rescaling, updates the index,
cross-checks ShareSansar, recomputes EMA/RSI/scores/setups and
evaluates alerts. Intraday history is floorsheet-derived
(243 sessions to 2026-12-18); forward snapshot marks join only
after live-session verification and explicit admission. To use it,
open the space in Muse — no installation. To change it, edit the
space through Muse with `MASTER_PROMPT.md` +
`CANONICAL_MERGE_SPEC.md` as the governing spec.

## Deploy option B — standalone rebuild

No standalone code is included (see above); rebuild from spec:

1. **Stack:** Laravel 12 / PHP 8.2+ / MySQL (original preference,
   shared-hosting friendly) or Python (FastAPI) / Node + PostgreSQL
   or SQLite. Frontend: responsive components + a financial chart
   library (e.g. Lightweight Charts).
2. **Import data:** reconstruct CSVs (above), load into tables
   mirroring `../README.md` schema; index `(symbol, date)` /
   `(symbol, bar_start_npt)`; store `basis`, `anchor_date`,
   `factor_version` on every row.
3. **Indicator engine (deterministic backend, no AI math):**
   SMA-seeded EMA20/50/100/200 and Wilder RSI14 per symbol ×
   timeframe on `adj_close`; completed candles only for confirmed
   screening; provisional bars labelled; per-symbol bar counts and
   insufficient-history states.
4. **Logic:** implement gate detection, setup states
   (trigger/invalidation/risk-reward), scoring weights above,
   raw-level conversion `raw = adj / factor`, corporate-action
   markers from `factor_steps`.
5. **Jobs:** scheduler Mon–Fri 15:45 NPT daily sync + recompute;
   intraday snapshot collector every 30m in session
   (`../scripts/collect_snapshot.py` is the reference collector —
   polite, one request per run, stop on block); weekly dataset
   refresh into this repo, daily copy elsewhere.
6. **Config (no secrets in repo):** `DB_*`, `APP_TIMEZONE=
   Asia/Kathmandu`, `PROXIMITY_PCT=2`, liquidity/price floors via
   settings UI. Any data-provider keys belong in the host's secret
   store, never committed.
7. **Verify before trusting:** anchors 2026-12-18 — index 2,571.38;
   GVL close 435, daily EMA20/50/100/200 =
   449.21/444.88/433.75/425.19, RSI 38.8; NABIL 1W EMA200 521.50
   (800 weeks), 30m bars 1,930. Run `../scripts/canonical_gates.py`
   fail-closed on every rebuild.

## Usage guide

- **Screener:** filter by sector/setup/proximity, sort by score;
  Buy = breakout above gate top, Watch = contraction forming.
  Check volume/liquidity and flags before acting — thin scrips
  (e.g. 1-share volume) are caution cases, not opportunities.
- **Stock detail:** EMA matrix shows value, % distance, alignment,
  RSI, bars and as-of per timeframe; EMAs inside the proximity
  threshold are highlighted. Read entry/stop in raw rupees; use
  the Adjusted toggle only for long-term trend study.
- **Watchlist/alerts:** star scrips (subset filter); alert rules on
  EMA proximity/cross, RSI, alignment, score or setup state.
- **Backtest:** daily, no look-ahead; set stop, target R:R, costs
  and slippage; results are price-return (cash dividends excluded)
  and past performance does not predict future returns.
- **Interpretation:** confluence across timeframes + gate
  contraction + RSI momentum is the intended signal stack; a
  single-timeframe squeeze counts only if smaller timeframes are
  bullish. Suppressed/flagged symbols are excluded from confirmed
  screening by design.

## Limitations

Intraday depth starts 2025-11-27 (trade times unavailable earlier;
nothing fabricated); 5 incomplete sessions + 1 missing session are
flagged; cash-dividend ex-drops remain in the series; pre-2020
daily `raw_open` is effectively previous close; dataset licence is
personal-research, do-not-redistribute — keep this repo private.
