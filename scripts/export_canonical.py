#!/usr/bin/env python3
"""Canonical portable export for Anil's NEPSE dataset.

Builds the distributable package (export SQLite DB + CSVs + manifest +
README + zips) from canonical.db on the canonical bonus+rights-adjusted
basis (cash dividends NOT adjusted; see CANONICAL_BASIS.md).

Fail-closed staging: everything is built and verified in
.export_staging/ first. The live export files in this directory and the
zips in ../your_files/nepse-data/ are replaced only after
  1. canonical_gates.py passes (11/11), and
  2. package verification passes (counts, duplicates, anchors, CSV row
     counts, hashes, zip integrity).
On any failure the previous package and zip are left untouched and the
exit code is nonzero. This script never uploads anything; Drive
replacement is a separate, explicitly approved step.

Usage:
    python3 export_canonical.py                      # export current canonical.db
    python3 export_canonical.py --rebuild-canonical  # rebuild canonical first
        (into staging; canonical.db is replaced only if gates pass)

Personal, non-commercial research use only. Source data (ShareSansar
via zeutonx/NEPSE-Data, floorsheet via sandil716/Nepse_Floorsheet, HF
1m bars via AnkitSanjyal/nepse-market-data) must not be redistributed.
Snapshot close marks are gated and are NOT included. ChartNepali
intraday is terms-blocked and is NOT used.
"""
import argparse
import csv
import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import zipfile
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

BASE = Path(__file__).resolve().parent
ZIP_DIR = BASE.parent / "your_files" / "nepse-data"
STAGING = BASE / ".export_staging"
RAW_DB = BASE / "nepse.db"
INTRA_DB = BASE / "intraday_snapshots.db"
CANON_DB = BASE / "canonical.db"
EXPORT_DB_NAME = "nepse_canonical.db"
SCHEMA_VERSION = "2"
BASIS = "canonical_adjusted_bonus_rights_cash_excluded"
OBSOLETE_FILES = ["daily_candles.csv", "index_candles.csv",
                  "intraday_candles.csv"]  # superseded by canonical CSVs


def now_iso():
    return datetime.now(ZoneInfo("Asia/Kathmandu")).isoformat(timespec="seconds")


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def run(cmd):
    """Run a pipeline step, streaming stderr, capturing stdout."""
    print(f"$ {' '.join(str(c) for c in cmd)}", file=sys.stderr)
    r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True)
    if r.stderr:
        print(r.stderr, file=sys.stderr, end="")
    if r.stdout:
        print(r.stdout, file=sys.stderr, end="")
    return r


# ------------------------------------------------------------------ build --
def build_export_db(canonical_path, dest, generated_at):
    """Copy canonical.db and add symbols + raw source fields + export meta."""
    shutil.copyfile(canonical_path, dest)
    con = sqlite3.connect(dest)
    con.execute(f"ATTACH DATABASE 'file:{RAW_DB}?mode=ro' AS raw")
    con.executescript("""
    CREATE TABLE symbols (
      symbol TEXT PRIMARY KEY, company_name TEXT, sector TEXT,
      first_date TEXT, last_date TEXT, bar_count INTEGER,
      active_at_anchor INTEGER, canonical_valid_from TEXT,
      indicator_valid_from TEXT, weekly_ema200_suppressed INTEGER,
      monthly_ema100_suppressed INTEGER, suppression_reason TEXT,
      flags TEXT);
    CREATE TABLE daily_source_fields (
      symbol TEXT NOT NULL, date TEXT NOT NULL, pct_change REAL,
      prev_close REAL, vwap REAL, adjustments TEXT, source TEXT,
      PRIMARY KEY (symbol, date));
    CREATE TABLE index_source_fields (
      date TEXT PRIMARY KEY, pct_change REAL, transactions INTEGER,
      source TEXT);
    CREATE TABLE export_meta (key TEXT PRIMARY KEY, value TEXT);
    """)
    con.execute("""
        INSERT INTO symbols
        SELECT s.symbol, s.company_name, s.sector, s.first_date,
               s.last_date, s.bar_count, q.active_at_anchor,
               q.canonical_valid_from, q.indicator_valid_from,
               q.weekly_ema200_suppressed, q.monthly_ema100_suppressed,
               q.suppression_reason, q.flags
        FROM raw.symbols s
        LEFT JOIN symbol_quality q ON q.symbol = s.symbol""")
    con.execute("""
        INSERT INTO daily_source_fields
        SELECT symbol, date, pct_change, prev_close, vwap, adjustments,
               source FROM raw.daily_candles""")
    con.execute("""
        INSERT INTO index_source_fields
        SELECT date, pct_change, transactions, source
        FROM raw.index_candles""")
    meta = dict(con.execute("SELECT key, value FROM meta"))
    raw_meta = dict(con.execute("SELECT key, value FROM raw.meta"))
    export_meta = {
        "schema_version": SCHEMA_VERSION,
        "generated_at": generated_at,
        "basis": meta.get("basis", BASIS),
        "anchor_date": meta.get("anchor_date", ""),
        "factor_version": meta.get("factor_version", ""),
        "adjustment_policy": "Canonical bonus+rights-adjusted basis; "
            "cash dividends NOT adjusted (price-return, not "
            "total-return). adj_price = raw_price * factor; "
            "adj_volume = raw_volume / factor; factor = 1 at anchor. "
            "Use adj_* for all indicator math; raw_* for display/"
            "execution levels. Never COALESCE(adj_close, close) on the "
            "raw source store - that was the pre-canonical policy and "
            "is superseded.",
        "snapshot_marks": "Gated, NOT included: snapshot close marks "
            "require live-session verification (first session Mon "
            "2026-12-21) and explicit admission before any use.",
        "licence_note": "Personal, non-commercial research use only. "
            "Do not redistribute (see manifest.json sources).",
        "raw_source": raw_meta.get("source", ""),
        "raw_source_commit_or_date":
            raw_meta.get("source_commit_or_date", ""),
    }
    con.executemany("INSERT INTO export_meta VALUES (?, ?)",
                    sorted(export_meta.items()))
    con.commit()
    con.execute("DETACH DATABASE raw")
    con.execute("VACUUM")
    con.close()
    return meta, raw_meta


CSV_SPECS = [
    # filename, query (ordered), manifest table key
    ("symbols.csv",
     "SELECT * FROM symbols ORDER BY symbol", "symbols"),
    ("canonical_daily.csv",
     """SELECT d.symbol, d.date, d.raw_open, d.raw_high, d.raw_low,
               d.raw_close, d.raw_volume, d.turnover, d.transactions,
               d.factor, d.adj_open, d.adj_high, d.adj_low, d.adj_close,
               d.adj_volume, s.pct_change, s.prev_close, s.vwap,
               s.adjustments, s.source, d.basis, d.anchor_date,
               d.factor_version, d.quality_flags
        FROM canonical_daily d
        LEFT JOIN daily_source_fields s
          ON s.symbol = d.symbol AND s.date = d.date
        ORDER BY d.symbol, d.date""", "canonical_daily"),
    ("canonical_weekly.csv",
     "SELECT * FROM canonical_weekly ORDER BY symbol, week_start",
     "canonical_weekly"),
    ("canonical_monthly.csv",
     "SELECT * FROM canonical_monthly ORDER BY symbol, month",
     "canonical_monthly"),
    ("index_daily.csv",
     """SELECT i.date, i.open, i.high, i.low, i.close, i.volume,
               i.turnover, s.pct_change, s.transactions, s.source,
               i.basis, i.anchor_date
        FROM index_daily i
        LEFT JOIN index_source_fields s ON s.date = i.date
        ORDER BY i.date""", "index_daily"),
    ("intraday_fs_adj.csv",
     """SELECT * FROM v_intraday_fs_adjusted
        ORDER BY CASE timeframe WHEN '30m' THEN 0 WHEN '1h' THEN 1
                                ELSE 2 END,
                 session_date, bar_start_npt, symbol""",
     "intraday_fs_adj"),
    ("intraday_hf_adj.csv",
     """SELECT * FROM v_intraday_hf_adjusted
        ORDER BY CASE timeframe WHEN '30m' THEN 0 WHEN '1h' THEN 1
                                ELSE 2 END,
                 session_date, bar_start_npt, symbol""",
     "intraday_hf_adj"),
    ("factor_steps.csv",
     "SELECT * FROM factor_steps ORDER BY symbol, ex_date, event_text",
     "factor_steps"),
    ("factor_segments.csv",
     "SELECT * FROM factor_segments ORDER BY symbol, valid_from",
     "factor_segments"),
    ("symbol_quality.csv",
     "SELECT * FROM symbol_quality ORDER BY symbol", "symbol_quality"),
    ("quality_flags.csv",
     "SELECT * FROM quality_flags ORDER BY scope, symbol, session_date, flag",
     "quality_flags"),
    ("session_quality.csv",
     "SELECT * FROM session_quality ORDER BY session_date, source, flag",
     "session_quality"),
]


def write_csvs(export_db, staging):
    con = sqlite3.connect(f"file:{export_db}?mode=ro", uri=True)
    counts = {}
    for name, query, _key in CSV_SPECS:
        cur = con.execute(query)
        cols = [d[0] for d in cur.description]
        n = 0
        with open(staging / name, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(cols)
            for row in cur:
                w.writerow(["" if v is None else v for v in row])
                n += 1
        counts[name] = n
        print(f"csv {name}: {n} rows", file=sys.stderr)
    con.close()
    return counts


# --------------------------------------------------------------- manifest --
def table_stats(con, table, date_col=None, symbol_col=None):
    rows = con.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
    out = {"rows": rows}
    if symbol_col:
        out["symbols"] = con.execute(
            f'SELECT COUNT(DISTINCT "{symbol_col}") FROM "{table}"'
        ).fetchone()[0]
    if date_col:
        lo, hi, sessions = con.execute(
            f'SELECT MIN("{date_col}"), MAX("{date_col}"), '
            f'COUNT(DISTINCT "{date_col}") FROM "{table}"').fetchone()
        out.update({"first_date": lo, "last_date": hi,
                    "distinct_dates": sessions})
    return out


def raw_quality_counts():
    """OHLC-sanity + open-field-era counts from the raw store."""
    con = sqlite3.connect(f"file:{RAW_DB}?mode=ro", uri=True)
    q = Counter()
    era_rows, era_out, era_prev = Counter(), Counter(), Counter()
    prev_close, prev_symbol = None, None
    for symbol, d, o, h, l, c, adj in con.execute(
            "SELECT symbol, date, open, high, low, close, adj_close "
            "FROM daily_candles ORDER BY symbol, date"):
        if symbol != prev_symbol:
            prev_close, prev_symbol = None, symbol
        if h is not None and l is not None and h < l:
            q["high_below_low"] += 1
        if h is not None and c is not None and c > h:
            q["close_above_high"] += 1
        if l is not None and c is not None and c < l:
            q["close_below_low"] += 1
        if o is not None and h is not None and o > h:
            q["open_above_high"] += 1
        if o is not None and l is not None and o < l:
            q["open_below_low"] += 1
        if c is not None and c <= 0:
            q["nonpositive_close"] += 1
        if adj is None:
            q["blank_source_adj_close"] += 1
        y = int(d[:4])
        era = f"{y // 5 * 5}-{y // 5 * 5 + 4}"
        era_rows[era] += 1
        if o is not None and ((h is not None and o > h)
                              or (l is not None and o < l)):
            era_out[era] += 1
            if prev_close is not None and abs(o - prev_close) < 0.01:
                era_prev[era] += 1
        prev_close = c
    for h, l, c in con.execute(
            "SELECT high, low, close FROM index_candles"):
        if h is not None and c is not None and c > h:
            q["index_close_above_high"] += 1
        if l is not None and c is not None and c < l:
            q["index_close_below_low"] += 1
    con.close()
    out = dict(q)
    out["open_outside_range_by_era"] = {
        e: {"rows": era_rows[e], "open_outside": era_out[e],
            "open_equals_prev_close": era_prev[e]} for e in sorted(era_rows)}
    return out


def ema(values, period):
    k = 2 / (period + 1)
    e = sum(values[:period]) / period
    for x in values[period:]:
        e = x * k + e * (1 - k)
    return e


def build_manifest(export_db, staging, generated_at, meta, raw_meta,
                   gate_lines, csv_counts):
    con = sqlite3.connect(f"file:{export_db}?mode=ro", uri=True)
    anchor = meta["anchor_date"]
    tables = {
        "symbols": table_stats(con, "symbols", "last_date", "symbol"),
        "canonical_daily": table_stats(con, "canonical_daily", "date",
                                       "symbol"),
        "canonical_weekly": table_stats(con, "canonical_weekly",
                                        "last_session", "symbol"),
        "canonical_monthly": table_stats(con, "canonical_monthly",
                                         "last_session", "symbol"),
        "index_daily": table_stats(con, "index_daily", "date"),
        "factor_steps": table_stats(con, "factor_steps", "ex_date",
                                    "symbol"),
        "factor_segments": table_stats(con, "factor_segments",
                                       "valid_from", "symbol"),
        "symbol_quality": table_stats(con, "symbol_quality", "last_date",
                                      "symbol"),
        "quality_flags": table_stats(con, "quality_flags", "session_date",
                                     "symbol"),
        "session_quality": table_stats(con, "session_quality",
                                       "session_date"),
        "daily_source_fields": table_stats(con, "daily_source_fields",
                                           "date", "symbol"),
        "index_source_fields": table_stats(con, "index_source_fields",
                                           "date"),
    }
    for tf in ("30m", "1h", "2h"):
        for src in ("fs", "hf"):
            tables[f"bars_{tf}_{src}_adj"] = table_stats(
                con, f"bars_{tf}_{src}_adj", "session_date", "symbol")
    tables["intraday_fs_adj"] = {
        "rows": sum(tables[f"bars_{tf}_fs_adj"]["rows"]
                    for tf in ("30m", "1h", "2h")),
        "note": "intraday_fs_adj.csv / v_intraday_fs_adjusted "
                "(timeframe column distinguishes 30m/1h/2h)"}
    tables["intraday_hf_adj"] = {
        "rows": sum(tables[f"bars_{tf}_hf_adj"]["rows"]
                    for tf in ("30m", "1h", "2h")),
        "note": "intraday_hf_adj.csv / v_intraday_hf_adjusted"}

    active = con.execute(
        "SELECT SUM(active_at_anchor), SUM(weekly_ema200_suppressed), "
        "SUM(monthly_ema100_suppressed), SUM(source_damped_recent) "
        "FROM symbol_quality").fetchone()
    suppressed = [dict(zip(("symbol", "suppression_reason",
                            "canonical_valid_from", "last_date"), r))
                  for r in con.execute(
                      "SELECT * FROM v_suppressed_symbols ORDER BY symbol")]
    flag_summary = [
        {"flag": f, "severity": s, "count": n}
        for f, s, n in con.execute(
            "SELECT flag, severity, COUNT(*) FROM quality_flags "
            "GROUP BY flag, severity ORDER BY COUNT(*) DESC, flag")]
    session_quality = [
        {"session_date": d, "source": s, "flag": f,
         "volume_reconciliation_pct": pct, "detail": detail}
        for d, s, f, pct, detail in con.execute(
            "SELECT * FROM session_quality ORDER BY session_date")]
    null_adj = con.execute(
        "SELECT COUNT(*) FROM canonical_daily WHERE adj_close IS NULL"
    ).fetchone()[0]
    blank_extended = con.execute(
        "SELECT COUNT(*) FROM canonical_daily "
        "WHERE quality_flags LIKE '%blank_adj_extended%'").fetchone()[0]
    sector_distribution = dict(sorted(Counter(
        r[0] for r in con.execute("SELECT sector FROM symbols")).items()))
    anchors = {
        "index_close": {d: c for d, c in con.execute(
            "SELECT date, close FROM index_daily "
            "WHERE date IN ('2026-12-17', '2026-12-18') ORDER BY date")},
        "equity_raw_close_volume": {
            f"{sym} {d}": {"raw_close": rc, "raw_volume": rv,
                           "adj_close": ac, "factor": f}
            for sym, d, rc, rv, ac, f in con.execute(
                "SELECT symbol, date, raw_close, raw_volume, adj_close, "
                "factor FROM canonical_daily WHERE date IN "
                "('2026-12-17', '2026-12-18') AND symbol IN "
                "('GVL', 'GHL', 'NFS', 'RBCL', 'NABIL') "
                "ORDER BY date, symbol")},
    }
    gvl = [r[0] for r in con.execute(
        "SELECT adj_close FROM canonical_daily WHERE symbol='GVL' "
        "AND adj_close IS NOT NULL ORDER BY date")]
    if len(gvl) >= 200:
        anchors["gvl_daily_ema_at_anchor"] = {
            "bars": len(gvl), "price": gvl[-1],
            "ema20": round(ema(gvl, 20), 2),
            "ema50": round(ema(gvl, 50), 2),
            "ema100": round(ema(gvl, 100), 2),
            "ema200": round(ema(gvl, 200), 2),
            "note": "SMA-seeded EMA on canonical adj_close; at the "
                    "2026-12-18 anchor EMA100=433.75, price=435"}
    con.close()

    raw = sqlite3.connect(f"file:{RAW_DB}?mode=ro", uri=True)
    fill_rows = raw.execute(
        "SELECT date, COUNT(*) FROM daily_candles "
        "WHERE source LIKE '%audit fill%' GROUP BY date ORDER BY date"
    ).fetchall()
    raw.close()
    intra = sqlite3.connect(f"file:{INTRA_DB}?mode=ro", uri=True)
    meta_fs = dict(intra.execute("SELECT key, value FROM meta_fs"))
    meta_hf = dict(intra.execute("SELECT key, value FROM meta_hf"))
    snapshot = {
        "status": "GATED - not included in this package",
        "stored_30m_marks": intra.execute(
            "SELECT COUNT(*) FROM bars_30m").fetchone()[0],
        "stored_snapshots": intra.execute(
            "SELECT COUNT(*) FROM snapshots").fetchone()[0],
        "rule": "Snapshot close marks (ShareSansar live board, own "
                "accumulation from Mon 2026-12-21) must be verified "
                "against that session's daily close/volume and "
                "explicitly admitted before any indicator/export use; "
                "when admitted, apply factor(session_date) and keep "
                "the snapshot-derived quality label distinct from "
                "true OHLC. Never mix silently with fs/hf bars.",
    }
    intra.close()

    manifest = {
        "schema_version": SCHEMA_VERSION,
        "generated_at": generated_at,
        "package": "NEPSE canonical portable dataset (index + equities, "
                   "raw + canonical adjusted OHLC/volume, intraday "
                   "30m/1H/2H raw + adjusted)",
        "basis": BASIS,
        "anchor_date": anchor,
        "factor_version": meta["factor_version"],
        "latest_session_date": anchor,
        "adjustment_policy": {
            "basis_label": BASIS,
            "definition": "adj_price(symbol,date) = raw_price * "
                          "F(symbol,date); F = 1 / product(step ratios "
                          "with ex_date > date); F = 1 at anchor, so "
                          "anchor-date adjusted price = raw price. "
                          "adj_volume = raw_volume / F (factor-adjusted "
                          "volume; raw_volume preserved, turnover "
                          "unchanged).",
            "cash_dividends": "NOT adjusted (matches source policy). "
                              "Canonical returns/RSI are price-return, "
                              "not total-return. Historical "
                              "cash-dividend ex-dates are not derivable "
                              "from available fields and are not "
                              "flagged per-event (quality_flags policy "
                              "row); CFCL/SBI blank-window ratios are "
                              "flagged possible_cash_component.",
            "factor_construction": "1,146 adjustments-text transitions "
                "at the 2026-12-18 anchor (990 bonus, ratio=1+bonus%; "
                "156 rights, ratio=prior_close/TERP) plus blank-window "
                "prev_close discontinuities (20 events resolving API, "
                "BGWT, CBBL, CFCL, GILB, GVL, HLBSL, KBSH, LSL, MAKAR, "
                "MDB, MLBL, MSLB, NICA, SARBTM, SBI, SHL, SHPC, "
                "SIKLES, UMRH). See factor_steps/factor_segments.",
            "damped_era_rebuild": "The source adjusted series is damped "
                "while a rights issue is pending (TERP recomputed from "
                "each day's own price; adjusted returns ~0.5-0.85x "
                "raw, factor drifts daily). 31 symbols damped in "
                "2022+ (85 in some year 2012-2026) were rebuilt as "
                "true step factors: canonical adjusted returns equal "
                "raw returns on all non-ex-date rows (gate-verified), "
                "so 1W EMA200 / 1M are usable on the canonical basis "
                "subject only to history-length suppressions in "
                "symbol_quality.",
            "suppressed_segment": "MLBBL canonical adj/factor are NULL "
                "before 2016-07-26 (329 rows): source event "
                "'right 2:1 @ 16974000.0' is invalid and was "
                "suppressed, not invented. Start MLBBL indicator "
                "history at indicator_valid_from.",
            "conversion": "Adjusted level at date d -> raw level at "
                          "date d: raw = adj / F(symbol,d) "
                          "(factor_segments or canonical_daily.factor). "
                          "Cache keys must include factor_version; "
                          "every new corporate action rescales history "
                          "when the anchor moves.",
            "superseded_policy": "Do NOT use COALESCE(adj_close, close) "
                                 "on the raw source store; that mixed "
                                 "raw prices with adjusted EMAs. Use "
                                 "canonical adj_* only for indicators.",
        },
        "scope": "NEPSE index + ordinary equities only (promoter "
                 "shares, debentures, mutual funds, preference shares, "
                 "government bonds excluded and gate-checked absent)",
        "symbols": {
            "total": tables["symbols"]["rows"],
            "active_at_anchor": active[0],
            "weekly_ema200_suppressed_insufficient_history": active[1],
            "monthly_ema100_suppressed_insufficient_history": active[2],
            "source_damped_2022plus_rebuilt": active[3],
            "sector_distribution": sector_distribution,
        },
        "tables": tables,
        "csv_rows": csv_counts,
        "anchors": anchors,
        "quality": {
            "quality_flags_summary": flag_summary,
            "suppressed_symbols": suppressed,
            "session_quality": session_quality,
            "incomplete_fs_sessions": [r["session_date"] for r in
                                       session_quality
                                       if r["flag"] ==
                                       "incomplete_session"],
            "missing_fs_sessions": [r["session_date"] for r in
                                    session_quality
                                    if r["flag"] == "missing_session"],
            "canonical_daily_null_adj_rows": null_adj,
            "blank_adj_extended_rows": blank_extended,
            "raw_store_counts": raw_quality_counts(),
            "open_field_finding": "Pre-2020 source rows systematically "
                "store the previous close in the open field "
                "(ShareSansar history convention): open sits outside "
                "[low, high] on a large share of pre-2020 rows and "
                "equals the previous close in nearly all such cases; "
                "from 2020 open is a genuine open. Raw values are "
                "preserved unaltered in raw_open; treat pre-2020 "
                "raw_open/adj_open as prev-close, not a true open.",
            "intraday_close_note": "Intraday close is last-trade; the "
                "official daily close differs on ~21% of symbols "
                "(2026-12-18 fs exact 217/275, hf 272/275). Expected; "
                "adjustment does not change match counts "
                "(gate-verified). HF bars are normalised: pre-open "
                "folded into the 11:00 bar, 15:00 post-close folded "
                "into the last bar (quality_flags per bar). Never "
                "concatenate hf+fs without deduplicating "
                "(session, bar, symbol).",
        },
        "sources": {
            "daily_and_index": {
                "source": raw_meta.get("source", ""),
                "repo": raw_meta.get("source_repo", ""),
                "fetch_method": raw_meta.get("source_fetch_method", ""),
                "source_commit_or_date":
                    raw_meta.get("source_commit_or_date", ""),
                "file_selection": "Equities ONLY from "
                    "data/prices/by_company/<EquitySector>/<SYMBOL>.csv; "
                    "index ONLY from "
                    "data/market/indices/NEPSE_Index.csv. Aggregate "
                    "daily files and all sub-index files ignored "
                    "(merging them blended sub-indexes/promoter "
                    "symbols into the first build).",
                "excluded_classes": "corporate debentures, government "
                    "bonds, mutual funds, preference shares, promoter "
                    "shares (371 symbols at first verified build)",
                "gap_fill": {
                    "rows_by_date": dict(fill_rows),
                    "note": "2026-12-01 (278 rows) and 2026-12-14 (280 "
                            "rows) equity sessions were missing from "
                            "the source and filled 2026-12-20 from the "
                            "verified OmitNomis/ShareSansarScraper "
                            "archive (upstream ShareSansar), "
                            "anchor-checked on neighbouring sessions; "
                            "source column labels each filled row. "
                            "Preserved across rebuilds even if the "
                            "upstream source still lacks them.",
                },
                "licence": "Personal, non-commercial use only. Source "
                           "repo has no licence; underlying data is "
                           "ShareSansar's. Do not redistribute.",
            },
            "intraday_fs": {
                "source": meta_fs.get("source", ""),
                "coverage": meta_fs.get("session_range", ""),
                "sessions_imported": meta_fs.get("sessions_imported", ""),
                "trade_time_coverage":
                    meta_fs.get("trade_time_coverage", ""),
                "quality": "True OHLCV aggregated from floorsheet "
                           "trades with genuine trade_time, "
                           "11:00-aligned, pre-open folded into the "
                           "11:00 bar; raw + canonical-adjusted.",
                "licence": meta_fs.get("licence", "") +
                           " Personal research only; do not "
                           "redistribute.",
            },
            "intraday_hf": {
                "source": meta_hf.get("source", ""),
                "dataset_sha": meta_hf.get("dataset_sha", ""),
                "sessions": meta_hf.get("sessions", ""),
                "gap": meta_hf.get("gap", ""),
                "quality": "1m true OHLCV derived to 30m/1H/2H and "
                           "normalised in canonical tables (pre-open/"
                           "post-close folding flagged per bar); "
                           "17 sparse sessions - cross-check/fill "
                           "only, prefer fs for depth.",
                "licence": meta_hf.get("licence", ""),
            },
            "snapshot_marks": snapshot,
            "chartnepali": "Terms-blocked (systematic dataset building "
                           "prohibited without written permission, "
                           "requested 2026-12-18, no reply recorded); "
                           "no ChartNepali intraday data is included.",
        },
        "verification_gates": {
            "canonical_gates": gate_lines,
            "package_gates": [],  # filled by verify_package
        },
        "files": {},  # filled after README is written
        "zip": {
            "members": "nepse_canonical.db, CSVs, manifest.json, "
                       "README.md (flat, no folder)",
            "note": "Zip sha256 is recorded in drive_state.json / "
                    "build summary, not here (a manifest cannot hash "
                    "the zip that contains it). manifest.json itself "
                    "is likewise excluded from files hashes.",
        },
        "licence_note": "Personal, non-commercial research use only. "
                        "Do not redistribute publicly or commercially.",
    }
    return manifest


README_TEMPLATE = """# NEPSE Data — canonical portable dataset

Personal, non-commercial research use only. **Do not redistribute.**
Anchor session **__ANCHOR__**, basis
`canonical_adjusted_bonus_rights_cash_excluded`,
factor_version `__FACTOR_VERSION__`.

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
- `canonical_daily.csv` (__DAILY_ROWS__ rows, __SYMBOLS__ equities,
  __DAILY_RANGE__), `canonical_weekly.csv`, `canonical_monthly.csv`
  (Dec 2026 monthly is provisional, `is_complete=0` at this anchor)
- `index_daily.csv` (__INDEX_ROWS__ rows, NEPSE index, unadjusted)
- `intraday_fs_adj.csv` (__FS_ROWS__ bars: 30m __FS30__ / 1H __FS1H__ /
  2H __FS2H__, floorsheet true OHLCV, __FS_RANGE__) and
  `intraday_hf_adj.csv` (__HF_ROWS__ bars, 17 sparse sessions,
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
  reconciliation in `session_quality`): __INCOMPLETE__. Missing fs
  session: __MISSING__. Per-bar `incomplete_fs_session` flags are set.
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
"""


def write_readme(staging, manifest):
    t = manifest["tables"]
    text = (README_TEMPLATE
            .replace("__ANCHOR__", manifest["anchor_date"])
            .replace("__FACTOR_VERSION__", manifest["factor_version"])
            .replace("__DAILY_ROWS__", f"{t['canonical_daily']['rows']:,}")
            .replace("__SYMBOLS__", f"{t['symbols']['rows']}")
            .replace("__DAILY_RANGE__",
                     f"{t['canonical_daily']['first_date']}.."
                     f"{t['canonical_daily']['last_date']}")
            .replace("__INDEX_ROWS__", f"{t['index_daily']['rows']:,}")
            .replace("__FS_ROWS__", f"{t['intraday_fs_adj']['rows']:,}")
            .replace("__FS30__", f"{t['bars_30m_fs_adj']['rows']:,}")
            .replace("__FS1H__", f"{t['bars_1h_fs_adj']['rows']:,}")
            .replace("__FS2H__", f"{t['bars_2h_fs_adj']['rows']:,}")
            .replace("__FS_RANGE__",
                     f"{t['bars_30m_fs_adj']['first_date']}.."
                     f"{t['bars_30m_fs_adj']['last_date']}")
            .replace("__HF_ROWS__", f"{t['intraday_hf_adj']['rows']:,}")
            .replace("__INCOMPLETE__",
                     ", ".join(manifest["quality"]
                               ["incomplete_fs_sessions"]) or "none")
            .replace("__MISSING__",
                     ", ".join(manifest["quality"]
                               ["missing_fs_sessions"]) or "none"))
    (staging / "README.md").write_text(text, encoding="utf-8")


# ----------------------------------------------------------------- verify --
def verify_package(staging, manifest, zip_path):
    """Package gates on the staged files. Returns list of gate dicts."""
    gates = []

    def gate(name, ok, detail):
        gates.append({"gate": name, "passed": bool(ok), "detail": detail})
        print(f"package gate {'PASS' if ok else 'FAIL'}: {name} — {detail}",
              file=sys.stderr)

    export_db = staging / EXPORT_DB_NAME
    con = sqlite3.connect(f"file:{export_db}?mode=ro", uri=True)
    integrity = con.execute("PRAGMA integrity_check").fetchone()[0]
    gate("export_db_integrity", integrity == "ok", integrity)

    count_bad = []
    for table, stats in manifest["tables"].items():
        if table in ("intraday_fs_adj", "intraday_hf_adj"):
            continue
        n = con.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
        if n != stats["rows"]:
            count_bad.append((table, n, stats["rows"]))
    gate("db_counts_match_manifest", not count_bad, f"mismatches={count_bad}")

    dup_queries = {
        "canonical_daily": "symbol, date",
        "canonical_weekly": "symbol, week_start",
        "canonical_monthly": "symbol, month",
        "index_daily": "date",
        "symbols": "symbol",
    }
    for tf in ("30m", "1h", "2h"):
        for src in ("fs", "hf"):
            dup_queries[f"bars_{tf}_{src}_adj"] = \
                "session_date, bar_start_npt, symbol"
    dups = {}
    for table, keys in dup_queries.items():
        n = con.execute(
            f"SELECT COUNT(*) FROM (SELECT 1 FROM {table} "
            f"GROUP BY {keys} HAVING COUNT(*) > 1)").fetchone()[0]
        if n:
            dups[table] = n
    gate("duplicates_zero", not dups, f"duplicate groups={dups}")

    idx = dict(con.execute(
        "SELECT date, close FROM index_daily "
        "WHERE date IN ('2026-12-17', '2026-12-18')"))
    gate("index_anchors", idx.get("2026-12-17") == 2571.24
         and idx.get("2026-12-18") == 2571.38, f"index closes={idx}")
    gvl_row = con.execute(
        "SELECT raw_close, adj_close, factor FROM canonical_daily "
        "WHERE symbol='GVL' AND date='2026-12-18'").fetchone()
    gate("gvl_anchor_2026-12-18", gvl_row == (435.0, 435.0, 1.0),
         f"GVL 2026-12-18 raw/adj/factor={gvl_row}")
    if manifest["anchor_date"] == "2026-12-18":
        g = manifest["anchors"].get("gvl_daily_ema_at_anchor", {})
        gate("gvl_ema100_anchor", g.get("ema100") == 433.75
             and g.get("price") == 435.0,
             f"GVL EMA100={g.get('ema100')} price={g.get('price')}")

    mixed = 0
    for table in ("canonical_daily", "canonical_weekly",
                  "canonical_monthly", "factor_steps", "factor_segments",
                  "bars_30m_fs_adj", "bars_1h_fs_adj", "bars_2h_fs_adj",
                  "bars_30m_hf_adj", "bars_1h_hf_adj", "bars_2h_hf_adj"):
        mixed += con.execute(
            f"SELECT COUNT(*) FROM {table} WHERE basis != ? "
            "OR anchor_date != ? OR factor_version != ?",
            (BASIS, manifest["anchor_date"],
             manifest["factor_version"])).fetchone()[0]
    gate("zero_mixed_basis", mixed == 0, f"violations={mixed}")

    snap_tables = [r[0] for r in con.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND "
        "name IN ('bars_30m', 'bars_1h', 'bars_2h', 'snapshots', "
        "'intraday_candles')")]
    gate("snapshot_marks_absent", not snap_tables,
         f"gated snapshot tables present={snap_tables}")
    con.close()

    csv_bad = []
    for name, expected in manifest["csv_rows"].items():
        with open(staging / name, "rb") as fh:
            lines = sum(1 for _ in fh)
        if lines - 1 != expected:
            csv_bad.append((name, lines - 1, expected))
    gate("csv_row_counts", not csv_bad, f"mismatches={csv_bad}")

    hash_bad = []
    for name, info in manifest["files"].items():
        p = staging / name
        if p.stat().st_size != info["bytes"] or \
                sha256_of(p) != info["sha256"]:
            hash_bad.append(name)
    gate("file_hashes", not hash_bad, f"mismatches={hash_bad}")

    with zipfile.ZipFile(zip_path) as zf:
        bad_crc = zf.testzip()
        members = sorted(zf.namelist())
        inner = json.loads(zf.read("manifest.json"))
    expected_members = sorted(list(manifest["files"]) + ["manifest.json"])
    gate("zip_integrity_and_members",
         bad_crc is None and members == expected_members
         and inner["factor_version"] == manifest["factor_version"]
         and inner["files"] == manifest["files"],
         f"bad_crc={bad_crc} members={members}")
    return gates


# -------------------------------------------------------------------- main --
def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--rebuild-canonical", action="store_true",
                    help="rebuild canonical.db (via staging) before export")
    args = ap.parse_args()
    generated_at = now_iso()

    if STAGING.exists():
        shutil.rmtree(STAGING)
    STAGING.mkdir(parents=True)
    ZIP_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Canonical layer + gates (fail closed, live files untouched).
    if args.rebuild_canonical:
        staged_canonical = STAGING / "canonical.db"
        r = run([sys.executable, BASE / "canonical_adjustment.py",
                 "--out", staged_canonical])
        if r.returncode != 0:
            print(json.dumps({"ok": False,
                              "stage": "canonical_adjustment"}))
            return 1
        canonical_path = staged_canonical
    else:
        canonical_path = CANON_DB
    r = run([sys.executable, BASE / "canonical_gates.py",
             "--canonical-db", canonical_path])
    gate_lines = [ln.strip() for ln in r.stdout.splitlines()
                  if ln.startswith(("PASS", "FAIL"))]
    if r.returncode != 0:
        print(json.dumps({"ok": False, "stage": "canonical_gates",
                          "gates": gate_lines}))
        return 1

    # 2. Build package in staging.
    export_db = STAGING / EXPORT_DB_NAME
    meta, raw_meta = build_export_db(canonical_path, export_db,
                                     generated_at)
    csv_counts = write_csvs(export_db, STAGING)
    manifest = build_manifest(export_db, STAGING, generated_at, meta,
                              raw_meta, gate_lines, csv_counts)
    write_readme(STAGING, manifest)
    package_files = [EXPORT_DB_NAME] + [name for name, _q, _k in CSV_SPECS] \
        + ["README.md"]
    manifest["files"] = {
        name: {"bytes": (STAGING / name).stat().st_size,
               "sha256": sha256_of(STAGING / name)}
        for name in package_files}
    manifest_path = STAGING / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n",
                             encoding="utf-8")

    anchor = manifest["anchor_date"]
    zip_names = ["nepse-data-latest.zip", f"nepse-data-{anchor}.zip"]
    staged_zips = []
    for zname in zip_names:
        zpath = STAGING / zname
        with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED,
                             compresslevel=6) as zf:
            for name in package_files + ["manifest.json"]:
                zf.write(STAGING / name, arcname=name)
        staged_zips.append(zpath)

    # 3. Verify staged package; manifest inside zip already carries the
    #    canonical gates, package gates are reported in the summary and
    #    written back to the live manifest copy below.
    package_gates = verify_package(STAGING, manifest, staged_zips[0])
    if not all(g["passed"] for g in package_gates):
        print(json.dumps({"ok": False, "stage": "package_verify",
                          "gates": package_gates}, indent=2))
        return 1
    manifest["verification_gates"]["package_gates"] = package_gates

    # 4. Commit: replace live canonical (if rebuilt), export files, zips.
    if args.rebuild_canonical:
        os.replace(canonical_path, CANON_DB)
    for name in package_files:
        os.replace(STAGING / name, BASE / name)
    # Live manifest additionally records package gates (the copy inside
    # the zip is identical except that list, to avoid a self-hash loop).
    (BASE / "manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    zips = []
    for zpath in staged_zips:
        dest = ZIP_DIR / zpath.name
        os.replace(zpath, dest)
        zips.append({"path": str(dest), "bytes": dest.stat().st_size,
                     "sha256": sha256_of(dest)})
    removed = []
    for name in OBSOLETE_FILES:
        p = BASE / name
        if p.exists():
            p.unlink()
            removed.append(name)
    shutil.rmtree(STAGING)

    summary = {
        "ok": True,
        "generated_at": generated_at,
        "basis": BASIS,
        "anchor_date": anchor,
        "factor_version": manifest["factor_version"],
        "latest_session_date": anchor,
        "symbols": manifest["symbols"],
        "tables": {k: v["rows"] for k, v in manifest["tables"].items()},
        "canonical_gates": gate_lines,
        "package_gates": package_gates,
        "anchors": manifest["anchors"],
        "quality": {
            "incomplete_fs_sessions":
                manifest["quality"]["incomplete_fs_sessions"],
            "missing_fs_sessions":
                manifest["quality"]["missing_fs_sessions"],
            "suppressed_symbols":
                [s["symbol"] for s in
                 manifest["quality"]["suppressed_symbols"]],
            "snapshot_marks": manifest["sources"]["snapshot_marks"],
        },
        "files": manifest["files"],
        "manifest": {"path": str(BASE / "manifest.json"),
                     "bytes": (BASE / "manifest.json").stat().st_size,
                     "sha256": sha256_of(BASE / "manifest.json")},
        "zips": zips,
        "removed_obsolete_files": removed,
    }
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
