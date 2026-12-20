# Canonical adjusted basis — schema & policy (2026-12-20)

For Golden Gate and portable-export consumers. Built by
`canonical_adjustment.py` into **`canonical.db`** (derived; raw `nepse.db`
and `intraday_snapshots.db` untouched, read-only). Validated by
`canonical_gates.py` — **11/11 gates PASS** (fail-closed, exit nonzero on
any failure; rerun after every rebuild).

## The one rule

**All indicator math (EMA/RSI/gate/scoring/backtest, every timeframe
30m/1H/2H/1D/1W/1M) uses the canonical adjusted series only. Raw prices
are for display/execution levels only, converted as below. Never compare
a raw price with an adjusted EMA without converting one side, and never
`COALESCE(adj_close, close)` on the raw store again.**

- Basis label on every canonical row: `canonical_adjusted_bonus_rights_cash_excluded`
- Anchor: **2026-12-18**, `factor_version = canonical-v1-anchor-2026-12-18`
- `adj_price(symbol,date) = raw_price × F(symbol,date)`
- `F = 1 / product(step ratios with ex_date > date)`; **F = 1 at anchor**
  for all 280 active symbols, so today's adjusted price = today's raw price.
- `adj_volume = raw_volume / F` (factor-adjusted volume; raw volume kept
  in `raw_volume`, turnover unchanged). For rights this is the standard
  price-factor volume adjustment, not an exact share-count adjustment.
- **Cash dividends are NOT adjusted** (matches source policy). Canonical
  returns/RSI are price-return, not total-return — label them so in UI.
  Historical cash-dividend ex-dates are **not derivable** from available
  fields (`adjustments` text mentions bonus/right only; `prev_close`
  exists only for the blank window) and are not flagged per-event; see
  `quality_flags` policy row. Only CFCL/SBI below are flagged.

## Factor construction (1,166 steps in `factor_steps`)

1. **Adjustments-text transitions (1,146 events: 990 bonus, 156 rights).**
   An event drops out of a symbol's `adjustments` list on its ex-date.
   Bonus ratio = `1 + bonus%`. Rights ratio = `prior_close / TERP`,
   `TERP = (prior_close + r·subscription)/(1+r)`.
   Validation: on 812 single events after which no rights issue was
   pending (stored factor clean), stored factor step vs rebuilt ratio
   median difference **0.0007%**, max 0.036%.
2. **Blank-adjustment extension (20 events).** Stored `adj_*` is NULL from
   2026-11-13; book closures detected from `prev_close` discontinuities
   resolve all 20 unsafe symbols: API, BGWT, CBBL, CFCL, GILB, GVL, HLBSL,
   KBSH, LSL, MAKAR, MDB, MLBL, MSLB, NICA, SARBTM, SBI, SHL, SHPC,
   SIKLES, UMRH (e.g. GVL 1.20 ex 2026-12-15, NICA 1.30, KBSH 1.18).
   **CFCL (1.0781) and SBI (1.0340)** ratios are non-nice — flagged
   `possible_cash_component`: likely bonus+cash combined in the exchange
   reference price; treating the whole ratio as adjustment slightly
   over-adjusts vs the cash-excluded policy. Blank-adj age at anchor = 0.
3. **Damped-era rebuild (done, not just flagged).** The source adjusted
   series is damped while a rights issue is pending (it recomputes TERP
   from each day's own price, so adjusted returns ≈ 0.5–0.85× raw and F
   drifts daily). 27 symbols damped in each of 2022 and 2023, **31-symbol
   union damped in 2022+** (AHPC, AKJCL, AKPL, API, BARUN, BHL, BNHC, CHL,
   CITY, DORDI, GHL, HDHPC, HPPL, HURJA, JOSHI, KKHC, LEC, NABBC, NGPL,
   NHPC, NLG, PPL, RADHI, RFPL, RHGCL, RIDI, SHEL, SPDL, SSHL, TPC,
   UPPER); 85 symbols damped in some year 2012–2026. The rebuilt step
   factor fixes all of it: canonical adjusted returns equal raw returns
   on all 444,930 non-ex-date rows (max diff 8.9e-16), factor drift
   outside ex-dates = 0. **1W EMA200 / 1M are therefore usable on the
   canonical basis** subject only to history length
   (`symbol_quality.weekly_ema200_suppressed` = 103 symbols with <200
   valid weeks; `monthly_ema100_suppressed` = 181 with <100 completed
   months — insufficient history, not damping). `symbol_quality` also
   records per-symbol `source_damped_years`, `source_clean_from` (when
   the *stored* factor became clean; provenance only) and
   `canonical_valid_from` / `indicator_valid_from` (the cap: start
   indicator history no earlier than this).
   Cross-check: canonical vs stored adj in 2026 (non-blank symbols,
   49,280 rows) median diff 0.0000%, p99 0.001%; the only >0.5%
   differences are BNHC/HPPL in Jan–Mar 2026 while their rights issues
   were still pending in the stored series — i.e. the damping being fixed.
4. **One invalid source event suppressed, not invented:** MLBBL
   `right 2:1 @ 16974000.0` ex 2016-07-26 (all other rights @100.0;
   stored adj before it is ~1,090,000). Canonical `adj_*`/`factor` are
   **NULL for MLBBL before 2016-07-26** (329 rows),
   `indicator_valid_from = 2016-07-26`. Consumers must skip NULL adj
   rows and start MLBBL history there.

## Tables / views in `canonical.db`

Every canonical table carries `basis`, `anchor_date`, `factor_version`
columns (gate: zero mixed-basis rows). Index table is the one exception,
labelled `index_unadjusted`.

| Table/view | Rows | Contents |
|---|---|---|
| `meta` | 13 | basis, anchor, version, policy, provenance |
| `factor_steps` | 1,166 | symbol, ex_date, ratio, event_type/text, source, prior_date/close, reference_price, flags |
| `factor_segments` | 1,438 | symbol, valid_from, valid_to (exclusive, NULL=open), factor — step function for any date lookup |
| `canonical_daily` | 446,705 | symbol, date, raw OHLC, raw_volume, turnover, transactions, factor, adj OHLC, adj_volume, quality_flags |
| `canonical_weekly` | 103,370 | ISO Mon–Sun weeks from canonical daily: week_start/end, last_session, sessions, raw_close, adj OHLC (open=first, high/low=max/min, close=last session), raw/adj volume, factor |
| `canonical_monthly` | 25,243 | calendar months, `is_complete` (Dec 2026 = 0, provisional), same OHLC/volume shape |
| `index_daily` | 6,755 | NEPSE index raw OHLCV, basis `index_unadjusted` |
| `bars_30m/1h/2h_fs_adj` | 484,798 / 254,394 / 129,768 | floorsheet true-OHLC intraday, session-date factor applied: raw OHLC, adj OHLC, raw/adj volume, turnover, trades, quality_flags, source |
| `bars_30m/1h/2h_hf_adj` | 34,229 / 18,256 / 9,377 | HF 1m-derived, **normalised**: timestamps to `HH:MM`, pre-open folded into 11:00 bar (30m 10:30→11:00, 1H 10:00→11:00, 2H 09:00→11:00), 15:00 post-close folded into last bar; flags `preopen_folded_into_1100` / `postclose_folded` / `preopen_only` |
| `symbol_quality` | 287 | sector, first/last date, active_at_anchor, canonical/indicator valid-from, damped years, source_clean_from, weekly/monthly bar counts + suppression flags, suppression_reason |
| `quality_flags` | 116 | scope/symbol/session/flag/severity/detail (see below) |
| `session_quality` | 6 | incomplete/missing fs sessions with volume reconciliation % |
| `v_daily_adjusted` | — | canonical_daily where adj_close NOT NULL, adj + raw close/volume |
| `v_intraday_fs_adjusted`, `v_intraday_hf_adjusted` | — | union of the three timeframes with `timeframe` column |
| `v_suppressed_symbols` | 8 | symbols with a suppression_reason |

## Converting between raw and adjusted levels

- Adjusted level at date *d* → raw level at date *d*: `raw = adj / F(symbol,d)`
  (`factor_segments` gives F for any date; `canonical_daily.factor` per row).
- At the anchor F=1, so current entry/stop/target levels need no
  conversion today. After the next corporate action the anchor moves:
  **every new event rescales history, so cache keys must include
  `factor_version`**, and backtests must use point-in-time F (the version
  anchored at the backtest date) to avoid look-ahead.
- Historical support/resistance drawn on adjusted charts converts to a
  raw level at its own date via ÷F(that date) — show the conversion
  whenever F≠1 at the level's date.

## Quality flags & suppressions (do not silently use)

- **Incomplete fs sessions** (volume vs daily): 2026-01-25 92.8%,
  01-26 87.7%, 07-27 93.6%, 12-16 92.9%, 12-17 78.9% — bars present but
  trades missing; flagged per-bar (`incomplete_fs_session`) and in
  `session_quality`. Not for confirmed signals without the flag.
- **Missing fs session:** 2026-07-24 (daily/index present, no fs bars).
- **Suppressed symbols** (`v_suppressed_symbols`): MLBBL segment above;
  stale/inactive excluded from confirmed screening — CMB (2019), NFD
  (2014), RJBCL (2015), SRS (2020), KRBL (2024-12-24), WNLB (2026-09-03),
  NLO (2026-09-30).
- **Thin intraday:** `insufficient_history_30m/1h/2h` flags (1/3/6
  symbols <200 fs bars) — EMA200 insufficient there.
- **Ex-date circuit exceptions:** 34 combined ex-dates where the adjusted
  ex-date return exceeds the 10.5% band, each flagged
  `ex_date_adj_return_beyond_circuit` — all pre-2020 except NLO
  2026-09-24 (+12.47%, prior session 2026-08-18, stale-prior gap).
  Factor steps themselves verify against stored adj where clean; these
  are source/reference-price anomalies, not factor errors. No
  blank-window event violates the band.
- **New listings** (22 symbols listed in 2026): circuit-run caution flag.
- **HF intraday** is 17 sparse sessions — cross-check/fill only, prefer
  `*_fs_adj` for depth; never concatenate hf+fs without deduplicating
  (session, bar, symbol). Intraday close is last-trade, official daily
  close differs on ~21% of symbols (2026-12-18 fs exact 217/275, hf
  272/275) — expected, label it; adjustment does not change match counts
  (gate-verified raw = adj counts, incl. 53,047/64,524 fs all sessions).
- **Snapshot close marks are gated:** `bars_30m/1h/2h` in
  `intraday_snapshots.db` are empty; first live session Mon 2026-12-21
  must verify against that day's daily close/volume before any indicator
  use. They are **not** in canonical intraday tables. When admitted:
  apply F(session_date), keep the snapshot-derived quality label distinct
  from true OHLC, never mix silently.

## Sample values at anchor (gate-recomputed, SMA-seeded EMA, Wilder RSI14)

| Symbol | Bars | EMA20 | EMA50 | EMA100 | EMA200 | RSI14 | Price |
|---|---|---|---|---|---|---|---|
| GVL 1D | 1,078 | 449.21 | 444.88 | 433.75 | 425.19 | 38.8 | 435 |
| NABIL 1D | 3,586 | 551.70 | 546.25 | 536.30 | 522.42 | 52.6 | 552 |
| RBCL 1D | 2,346 | 14,318.95 | 14,172.00 | 14,219.11 | 14,443.63 | 55.5 | 14,560 |
| NABIL 1W | 800 | 538.55 | 520.13 | 512.57 | 521.50 | 63.3 | 552 |
| GVL 30m fs adj | 1,926 | 434.01 | 440.95 | 447.05 | 450.82 | 47.8 | 435 |

Reconciliation to audit-era numbers: GVL EMA200 425.19 vs the adjustment
audit's simplified 425.64 — the audit rescaled raw prices by 1/1.2 only,
ignoring GVL's earlier 10% bonus segment (pre-2024-12-29, F=1/1.32);
EMA20/50/100 and RSI match exactly. NABIL/RBCL audit EMAs were computed
before the 2026-12-01/14 gap fill (3,584/2,344 bars); canonical includes
those sessions (excluding them reproduces the audit values exactly).

## Rebuild / update procedure

```
python3 ~/workspace/nepse-data/update_nepse_data.py
# fetch -> raw gates -> raw store (Dec 1/14 fill preserved) ->
# canonical rebuild (anchor = latest session, factor_version follows) ->
# canonical_gates.py 11/11 -> staged export verification ->
# only then live export files + zips replaced (fail-closed)
python3 ~/workspace/nepse-data/export_canonical.py --rebuild-canonical
# export only, from existing raw/intraday stores
```

Portable export (regenerated 2026-12-20): `nepse_canonical.db` + CSVs +
`manifest.json` + `README.md` in `~/workspace/nepse-data/`, zips in
`~/workspace/your_files/nepse-data/`, Drive file replaced in place
(same id/link, private; state in `drive_state.json`).

On a new session: extend raw daily first, re-derive blank-window events
from `prev_close` discontinuities while stored adj is stale (never
coalesce silently; if `prev_close` is unavailable and adj is stale >1
session, suppress scores for symbols with a beyond-circuit raw gap),
rebuild (anchor + `factor_version` move automatically), gates must pass
before any consumer reads it or any package/Drive file is replaced.
Snapshot marks stay gated until verified and explicitly admitted;
fs/hf intraday does not auto-extend in the daily job (new sessions
appear as `missing_fs_session` until re-imported). Personal research
only; source data not redistributable.
