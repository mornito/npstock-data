# Golden Gate canonical merge — builder spec (2026-12-20)

Status: PREPARED, NOT YET APPLIED to space `golden-gate-strategy`.
Blocker for the preparing subagent: its artifact namespace exposed only
`restore/share/unshare` (no `edit/list/status/invoke`), and
`~/workspace/ts-spaces/golden-gate-strategy/AGENTS.md` requires shipping
only through the web-artifact tools by a builder subagent (no hand-edit /
`bun run build`). Parent must run `artifact.edit` on slug
`golden-gate-strategy` with this spec; builder then implements + verifies
live and reports evidence. Do not claim merged until builder verification.

Authoritative inputs (read first):
- `~/workspace/nepse-data/CANONICAL_BASIS.md` (basis, tables, flags, anchors)
- `~/workspace/nepse-data/AUDIT_2026-12-20.md`, `ADJUSTMENT_AUDIT_2026-12-20.md`
- `~/workspace/golden-gate/MASTER_PROMPT.md`, `DATA_COVERAGE.md`
- Golden values: `~/workspace/golden-gate/canonical_expected.json`
  (regenerate: `python3 ~/workspace/golden-gate/canonical_expected.py`;
  SMA-seeded EMA, Wilder RSI14, monthly completed-months only, intraday
  `*_fs_adj` only). Space values must match it per symbol/timeframe.

Canonical source: `~/workspace/nepse-data/canonical.db` (356MB, read-only
for import; gates 11/11 via `canonical_gates.py`). Basis
`canonical_adjusted_bonus_rights_cash_excluded`, anchor 2026-12-18,
`factor_version=canonical-v1-anchor-2026-12-18`. Personal research only,
not redistributable — keep data inside the space, no public share.

## Current space state (inspected 2026-12-20, source read-only)
- `server/src/schema.ts`: `candles` stores adjusted OHLC + `rawClose` only
  (no raw OHLC, factor, adj/raw volume split, basis/factor_version,
  quality flags); timeframes 1D/30m/1H/2H, 1W/1M aggregated in-engine.
- `server/src/actions.ts:39` `MAX_DAILY_BARS=1250` truncates daily history
  (~5y) → weekly EMA200/monthly EMA100/200 wrong/insufficient. Remove cap
  for canonical import (446,705 daily bars, 287 symbols).
- Daily seed = zeutonx CSVs with prev-close discontinuity repair for blank
  adj tail (actions.ts ~270-291, ~392-406). Replace as primary source by
  canonical import; keep discontinuity logic only in forward sync (below),
  never silent `COALESCE(adj_close, close)`.
- Intraday: ChartNepali adapter, flag OFF, watchlist-only (actions.ts
  661-665, 1270-1274, 1300-1383, 1613-1618). DELETE this path entirely:
  no ChartNepali data is used. Remove `intradayEnabled` setting/gate.
- UI already has full-universe screener rows, search, sector filter, sort,
  watchlist star/filter (App.tsx 395-512, 554-590) — keep, extend (below).
- Refresh cron exists: `golden-gate-refresh` Mon–Fri 15:45 Asia/Kathmandu
  → `syncData {budgetMs:180000}`. Keep schedule; no new cron.

## 1. Schema migration (additive; preserve watchlist/alerts/settings/backtests)
Extend `candles`: `raw_o/raw_h/raw_l` (raw_close exists), `factor`,
`adj_volume`, `raw_volume` (rename semantics of `volume` carefully),
`basis`, `factor_version`, `quality_flags`, `complete` (completed bar).
Add tables:
- `symbol_quality` mirror: sector, first/last date, active_at_anchor,
  canonical/indicator valid-from, weekly/monthly bars + suppression flags,
  suppression_reason, flags.
- `factor_steps`: symbol, ex_date, ratio, event_type/text, source, flags
  (corporate-action chart markers + raw conversion).
- `session_quality`: session_date, flag, volume_reconciliation_pct, detail.
- `canonical_meta`: basis, anchor_date, factor_version, counts, sources.
Analysis detail JSON must carry per-timeframe (30m/1H/2H/1D/1W/1M):
bars, last bar label, adj+raw close, factor, EMA20/50/100/200 + deviations,
RSI14, nearest EMA/dev, alignment, raw+adj volume, relVolume (adj-vol
SMA20), insufficient-history reason, quality/session flags, basis label.
Cache/snapshot keys include `factor_version`.

## 2. One-time canonical import (builder, from canonical.db read-only)
Import ALL 287 equity scrips (not watchlist):
- `canonical_daily` 446,705 → candles 1D (skip NULL adj rows: MLBBL
  pre-2016-07-26, 329 rows; indicator history starts 2016-07-26).
- `bars_30m/1h/2h_fs_adj` 484,798 / 254,394 / 129,768 → candles 30m/1H/2H
  (243 sessions 2025-11-27→2026-12-18). Do NOT import `*_hf_adj` into
  indicator series (cross-check only; never concatenate hf+fs).
  Snapshot marks NOT imported (gated until Mon 2026-12-21 live verify).
- `symbol_quality` 287, `factor_steps` 1,166, `session_quality` 6, meta.
- Weekly/monthly: aggregate in-engine from canonical daily exactly as
  `canonical_weekly` (103,370; ISO Mon–Sun, close=last session) /
  `canonical_monthly` (25,243; completed months for confirmed EMA/RSI,
  Dec 2026 provisional labelled, excluded from confirmed values).
  Verify aggregation counts/values against those tables.
- Recompute analysis for all 287; screener/dashboard/opportunities over
  full universe; watchlist = filter/subset only.
- Inactive labelled + excluded from confirmed screening/rankings, still
  browsable: CMB (2019-05-21), NFD (2014-08-03), RJBCL (2015-06-21),
  SRS (2020-07-27), KRBL (2024-12-24), WNLB (2026-09-03), NLO (2026-09-30).
  MLBBL suppressed segment only (valid from 2016-07-26), otherwise active.
- Idempotent/resumable in time-budgeted batches if one action is too big;
  progress + counts in sync log; fail-closed on count/basis mismatch
  (zero mixed-basis rows; every row basis+factor_version stamped).

## 3. Indicators / screener inputs
- EMA20/50/100/200 + Wilder RSI14 on canonical adjusted closes only,
  every timeframe 30m/1H/2H/1D/1W/1M; completed bars only for confirmed
  (monthly completed months; intraday historical bars are completed).
- EMA value only when bars >= period (else honest insufficient-history
  with bars available/needed; e.g. monthly EMA100 suppressed 181 symbols,
  weekly EMA200 suppressed 103 — from symbol_quality).
- Per-symbol intraday bar counts shown; thin-tail insufficient flags.
- Incomplete fs sessions flagged wherever intraday values shown and in
  screener quality: 2026-01-25 (92.8%), 01-26 (87.7%), 07-27 (93.6%),
  12-16 (92.9%), 12-17 (78.9%); missing session 2026-07-24 labelled.
  Flagged ≠ silently dropped; not for confirmed signals without flag.
- Intraday close = last trade (≠ official daily close on ~21% symbols
  2026-12-18) — label it.
- Scoring/setups: include intraday timeframes as inputs now (confluence),
  keep transparent weights/explanations; suppressed/stale/insufficient →
  score suppressed/reduced with reason, excluded from confirmed rankings.
- Volume scoring on factor-adjusted volume; raw volume shown alongside.

## 4. UI — all scrips + basis honesty
- Universe view: all 287 listed, search symbol/company, sector filter
  (12 sectors), sort by score / nearest-EMA proximity / RSI (per selected
  timeframe), watchlist-only toggle as subset filter, inactive labelled.
  Any scrip (incl. non-watchlist) opens detail: chart + EMA matrix
  (30m/1H/2H/1D/1W/1M) + setups/score/quality.
- Chart default: RAW candles + EMA lines converted back to raw scale
  (EMA_adj / F(date) per bar) + corporate-action markers from
  factor_steps (ex_date, type, ratio). Adjusted chart = labelled toggle
  (adjusted candles + adjusted EMAs). Never plot raw price vs adjusted
  EMA unconverted.
- Basis label everywhere indicators appear: "Bonus+right adjusted ·
  cash dividends NOT adjusted · price-return (not total-return) ·
  anchor 2026-12-18". Entry/stop/target: raw levels, conversion shown
  (÷F; F=1 at anchor today, state that).
- Data & Health: canonical counts per timeframe, coverage dates,
  session_quality flags, suppressed symbols+reasons, snapshot pipeline
  "ready, indicator-gated until Mon 2026-12-21 live verification",
  sources: floorsheet-derived intraday (sandil716, personal research),
  canonical daily; ChartNepali permission pending but NOT a blocker and
  NO ChartNepali data used.

## 5. Remove "terms-blocked" intraday state everywhere (Anil explicit)
Replace with real 30m/1H/2H values + source/coverage labels above.
Known locations to purge (grep after edit must return zero
`terms-blocked`/`termsBlocked` in client+server source and built UI copy;
also remove ChartNepali fetch path/`intradayEnabled` gate):
- client/src/App.tsx: 135, 769, 812-813, 1014-1015, 1069, 1112,
  1568-1569, 1589, 1621-1623, 1722-1753 (settings), 1858, 2002
- server/src/actions.ts: 3, 110-133 (setting), 661-665, 1147,
  1270-1274, 1300-1383 (syncIntraday), 1493-1503, 1613-1618
- server/src/engine.ts: 582, 938, 957 (setup/interpretation copy)
  (counts at inspection: App.tsx 12, actions.ts 5, engine.ts 3 hits)
- DATA-PLAN.md intraday sections (update provenance; historical Phase-1
  terms note may stay only as dated history, not current state)
Historical docs outside the space (DATA_COVERAGE.md etc.) are records —
do not rewrite them; the purge scope is space UI/actions/copy.

## 6. Forward refresh (keep Mon–Fri 15:45 syncData; document in DATA-PLAN)
Space cannot read `~/workspace/nepse-data/canonical.db` at runtime, so:
- Daily append from existing verified daily source for ALL 287 scrips;
  each session extend adjustments: prev_close discontinuity detection
  (ratio = prior raw close / prev_close; ≠1 ⇒ corporate action: insert
  factor_step, rescale history factors/anchor, bump factor_version,
  recompute). Non-nice ratios flagged possible cash component (CFCL/SBI
  precedent). If prev_close unavailable and adjustment stale >1 session:
  suppress scores for symbols with beyond-circuit raw gap — never silent
  COALESCE, never mixed basis.
- Intraday forward: snapshot-accumulation marks only after Mon
  2026-12-21 live verification vs that day's daily close/volume; until
  then label gated and do not feed indicators. When admitted: apply
  F(session_date), keep snapshot-derived label distinct from true OHLC,
  never mix silently with fs bars. (Wiring the collector into syncData
  may need a parent-side push step — builder to state exactly what
  mechanism was implemented; report if a new cron/push is needed, do not
  create one without Anil approval.)
- Full canonical re-import path documented for anchor rebuilds
  (`canonical_adjustment.py` + `canonical_gates.py` 11/11, then re-import).

## 7. Live verification checklist (builder evidence required)
1. Universe count 287 synced; 280 active at anchor; 7 stale labelled.
2. GVL 1D: EMA 449.21/444.88/433.75/425.19, RSI 38.8, price 435.
3. NABIL 1D: 551.70/546.25/536.30/522.42, RSI 52.6, price 552;
   1W EMA200 521.50 (800 weekly bars); intraday matrix present
   (30m 1,930 bars EMA200 551.19 RSI 53.1; 1H 967; 2H 484 — see
   canonical_expected.json for exact values).
4. RBCL 1D: 14,318.95/14,172.00/14,219.11/14,443.63, RSI 55.5, price 14,560.
5. Non-watchlist scrip detail opens with correct matrix (e.g. UMRH:
   1D EMA20 475.48 RSI 34.1 price 462.8; 30m 1,718 bars EMA200 480.67).
6. Screener run over full universe (counts vs canonical_expected summary:
   1D within-2% nearest EMA 171/280 active; 30m EMA200-ready 280/280,
   1H 278, 2H 275; 1W EMA200-ready 182; 1M EMA200-ready 9).
7. MLBBL history starts 2016-07-26; monthly EMA100/200 insufficient
   states honest where history short.
8. Grep: zero `terms-blocked` in space source/UI; intraday shows real
   values + floorsheet source/coverage/incomplete-session labels;
   no ChartNepali data path remains.
9. No mixed-basis numbers: basis/factor_version on rows + UI labels;
   raw chart EMA conversion spot-check at a corporate action (GVL
   2026-12-15, ratio 1.20 marker).
10. Refresh action runs (syncData) without error; schedule unchanged
    Mon–Fri 15:45 Asia/Kathmandu; no new cron created.
