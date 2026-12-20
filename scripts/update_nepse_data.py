#!/usr/bin/env python3
"""Portable NEPSE dataset pipeline (index + equities, canonical basis).

Source: zeutonx/NEPSE-Data on GitHub (upstream ShareSansar), consumed as
committed CSV files only. Personal, non-commercial use; do not redistribute.
Intraday is NOT fetched here: ChartNepali terms prohibit systematic dataset
building without written permission (requested 2026-12-18, pending). The
canonical export's intraday bars come from the already-imported
floorsheet/HF tables in intraday_snapshots.db; snapshot close marks stay
gated until verified and explicitly admitted.

Pipeline: fetch -> raw gates -> rebuild raw store (nepse.db, preserving
sync_log, stored intraday rows, and any existing daily/index rows the
source no longer carries - notably the verified 2026-12-01/14 gap fill)
-> rebuild canonical layer -> canonical_gates.py (fail closed) ->
export_canonical.py staged package verification -> only then are the
live export files and zips replaced. Any gate failure leaves the
previous package/zip untouched and exits nonzero. Drive replacement is
a separate approved step (same file id from drive_state.json); this
script never uploads or shares.

Stdlib only. Idempotent: safe to re-run.

Usage:
    python3 update_nepse_data.py            # fetch, raw + canonical + export
    python3 update_nepse_data.py --no-fetch # build from existing source/ only
    python3 update_nepse_data.py --raw-only # legacy raw-only package
"""
import argparse
import csv
import hashlib
import json
import os
import re
import sqlite3
import subprocess
import sys
import urllib.request
import zipfile
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parent
SOURCE_DIR = BASE / "source"
DB_PATH = BASE / "nepse.db"
ZIP_DIR = BASE.parent / "your_files" / "nepse-data"
REPO_URL = "https://github.com/zeutonx/NEPSE-Data.git"
REPO_API_TREE = "https://api.github.com/repos/zeutonx/NEPSE-Data/git/trees/main?recursive=1"
RAW_BASE = "https://raw.githubusercontent.com/zeutonx/NEPSE-Data/main/"
SCHEMA_VERSION = "1"
SOURCE_LABEL = "zeutonx/NEPSE-Data (GitHub; upstream ShareSansar)"

# Canonical source selection (fixed 2026-12-20 after first-build flaws):
# equities ONLY from data/prices/by_company/<EquitySector>/<SYMBOL>.csv;
# index ONLY from data/market/indices/NEPSE_Index.csv. Aggregate daily
# files, sub-index files, floorsheet/forex/gold/kaggle/tests are ignored —
# merging look-alike files blended sub-indexes and promoter symbols in.
BY_COMPANY = SOURCE_DIR / "data" / "prices" / "by_company"
INDEX_FILE = SOURCE_DIR / "data" / "market" / "indices" / "NEPSE_Index.csv"
EXCLUDED_FOLDERS = {  # folder -> instrument class (not ordinary equities)
    "Corporate_Debentures": "corporate debentures",
    "Government_Bonds": "government bonds",
    "Mutual_Fund": "mutual funds",
    "Preference_Share": "preference shares",
    "Promoter_Share": "promoter shares",
}
GENERIC_SECTORS = {"prices", "data", "by_company", "daily", "unknown", ""}
# Duplicate gates: canonical files should have zero duplicates; allow only
# a tiny explained overlap before failing the build.
MAX_DUP_DAILY_ROWS = 10
MAX_DUP_INDEX_DATES = 0
INDEX_ANCHORS = {"2026-12-17": 2571.24, "2026-12-18": 2571.38}
EQUITY_ANCHORS = {("GVL", "2026-12-17"): 432.00,
                  ("GHL", "2026-12-17"): 307.20,
                  ("NFS", "2026-12-17"): 487.90,
                  ("RBCL", "2026-12-17"): 14439.00}


def now_iso():
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# ---------------------------------------------------------------- fetch ----
def run_git(args, cwd=None):
    return subprocess.run(["git"] + args, cwd=cwd, capture_output=True,
                          text=True, timeout=900)


def fetch_source():
    """Clone or pull the dataset repo; fall back to raw CSV download.

    Returns (method, commit_or_date, notes).
    """
    notes = []
    if (SOURCE_DIR / ".git").exists():
        r = run_git(["pull", "--ff-only"], cwd=SOURCE_DIR)
        if r.returncode == 0:
            commit = run_git(["rev-parse", "HEAD"], cwd=SOURCE_DIR).stdout.strip()
            return "git pull", commit, "pulled existing clone"
        notes.append(f"git pull failed: {r.stderr.strip()[-300:]}")
    elif not any(SOURCE_DIR.rglob("*.csv")) if SOURCE_DIR.exists() else True:
        SOURCE_DIR.parent.mkdir(parents=True, exist_ok=True)
        r = run_git(["clone", "--depth", "1", REPO_URL, str(SOURCE_DIR)])
        if r.returncode == 0:
            commit = run_git(["rev-parse", "HEAD"], cwd=SOURCE_DIR).stdout.strip()
            return "git clone --depth 1", commit, "fresh shallow clone"
        notes.append(f"git clone failed: {r.stderr.strip()[-300:]}")
    else:
        return "existing source files", "", "source/ already populated, no .git"

    # Fallback: list repo tree via GitHub API, download CSVs raw.
    notes.append("falling back to raw CSV download via GitHub API tree")
    req = urllib.request.Request(REPO_API_TREE,
                                 headers={"User-Agent": "nepse-data-personal"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        tree = json.load(resp)
    csv_paths = [t["path"] for t in tree.get("tree", [])
                 if t.get("type") == "blob" and t["path"].lower().endswith(".csv")]
    if not csv_paths:
        raise RuntimeError("GitHub API tree contained no CSV files; "
                           + "; ".join(notes))
    downloaded = 0
    for rel in csv_paths:
        dest = SOURCE_DIR / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        req = urllib.request.Request(RAW_BASE + rel.replace(" ", "%20"),
                                     headers={"User-Agent": "nepse-data-personal"})
        with urllib.request.urlopen(req, timeout=120) as resp:
            dest.write_bytes(resp.read())
        downloaded += 1
    commit = tree.get("sha", "")
    return "raw CSV download", commit, \
        f"downloaded {downloaded} CSVs; " + "; ".join(notes)


# --------------------------------------------------------------- parsing ---
def parse_float(v):
    if v is None:
        return None
    s = str(v).strip().replace(",", "").replace("%", "")
    if s in ("", "-", "NA", "N/A", "null", "None"):
        return None
    try:
        return float(s)
    except ValueError:
        return None


def parse_int(v):
    f = parse_float(v)
    return None if f is None else int(round(f))


def parse_date(v):
    if not v:
        return None
    s = str(v).strip()[:10].replace("/", "-")
    m = re.match(r"^(\d{4})-(\d{1,2})-(\d{1,2})$", s)
    if not m:
        return None
    y, mo, d = (int(x) for x in m.groups())
    if not (1990 <= y <= 2100 and 1 <= mo <= 12 and 1 <= d <= 31):
        return None
    return f"{y:04d}-{mo:02d}-{d:02d}"


def norm_header(h):
    return re.sub(r"[^a-z0-9]+", "_", (h or "").strip().lower()).strip("_")


def read_csv_rows(path):
    for enc in ("utf-8-sig", "utf-8", "latin-1"):
        try:
            with open(path, newline="", encoding=enc) as fh:
                reader = csv.DictReader(fh)
                if not reader.fieldnames:
                    return [], []
                fields = [norm_header(f) for f in reader.fieldnames]
                rows = []
                for raw in reader:
                    rows.append({norm_header(k): v for k, v in raw.items()
                                 if k is not None})
                return fields, rows
        except (UnicodeDecodeError, csv.Error):
            continue
    return [], []


def humanize_sector(folder):
    return folder.replace("_", " ").strip()


def collect():
    """Read ONLY canonical files: by_company equity-sector CSVs + NEPSE index.

    Returns (daily, index, symbols_meta, stats, selection) where selection
    records chosen paths/reasons and excluded symbols per class.
    """
    if not BY_COMPANY.is_dir():
        raise RuntimeError(f"Canonical equity folder missing: {BY_COMPANY}")
    if not INDEX_FILE.is_file():
        raise RuntimeError(f"Canonical index file missing: {INDEX_FILE}")
    daily, index, symbols = {}, {}, {}
    stats = Counter()
    excluded_by_class = {}
    sector_folders = sorted(p.name for p in BY_COMPANY.iterdir() if p.is_dir())
    equity_folders = [f for f in sector_folders if f not in EXCLUDED_FOLDERS]
    for folder in sector_folders:
        files = sorted((BY_COMPANY / folder).glob("*.csv"))
        if folder in EXCLUDED_FOLDERS:
            cls = EXCLUDED_FOLDERS[folder]
            excluded_by_class[cls] = sorted(p.stem.upper() for p in files)
            stats[f"excluded_symbols_{cls}"] = len(files)
            continue
        sector = humanize_sector(folder)
        for path in files:
            fields, rows = read_csv_rows(path)
            stats["equity_files_used"] += 1
            for r in rows:
                symbol = (r.get("symbol") or path.stem).strip().upper()
                d = parse_date(r.get("date"))
                close = parse_float(r.get("close"))
                if not symbol or not d or close is None:
                    stats["rows_skipped_bad_date_or_close"] += 1
                    continue
                meta = symbols.setdefault(
                    symbol, {"company_name": None, "sector": sector})
                if r.get("company_name"):
                    meta["company_name"] = r["company_name"].strip()
                meta["sector"] = sector  # folder taxonomy wins
                key = (symbol, d)
                if key in daily:
                    stats["duplicate_symbol_date_rows"] += 1
                daily[key] = {
                    "symbol": symbol, "date": d,
                    "open": parse_float(r.get("open")),
                    "high": parse_float(r.get("high")),
                    "low": parse_float(r.get("low")),
                    "close": close,
                    "pct_change": parse_float(r.get("pct_change")),
                    "volume": parse_int(r.get("volume")),
                    "turnover": parse_float(r.get("turnover")),
                    "transactions": parse_int(r.get("transactions")),
                    "prev_close": parse_float(r.get("prev_close")),
                    "vwap": parse_float(r.get("vwap")),
                    "adj_open": parse_float(r.get("adj_open")),
                    "adj_high": parse_float(r.get("adj_high")),
                    "adj_low": parse_float(r.get("adj_low")),
                    "adj_close": parse_float(r.get("adj_close")),
                    "adjustments": (r.get("adjustments") or "").strip() or None,
                    "source": SOURCE_LABEL,
                }
    fields, rows = read_csv_rows(INDEX_FILE)
    for r in rows:
        d = parse_date(r.get("date"))
        close = parse_float(r.get("close"))
        if not d or close is None:
            stats["index_rows_skipped"] += 1
            continue
        if d in index:
            stats["index_duplicates"] += 1
        index[d] = {
            "date": d,
            "open": parse_float(r.get("open")),
            "high": parse_float(r.get("high")),
            "low": parse_float(r.get("low")),
            "close": close,
            "pct_change": parse_float(r.get("pct_change")),
            "volume": parse_int(r.get("volume")),
            "turnover": parse_float(r.get("turnover")),
            "transactions": parse_int(r.get("transactions")),
            "source": SOURCE_LABEL,
        }
    stats["excluded_symbols_total"] = sum(
        len(v) for v in excluded_by_class.values())
    selection = {
        "equities": "data/prices/by_company/<EquitySector>/<SYMBOL>.csv only; "
                    "aggregate data/prices/daily files ignored (they duplicate "
                    "by-company rows and leak excluded classes)",
        "equity_sector_folders": equity_folders,
        "index": "data/market/indices/NEPSE_Index.csv only; all sub-index "
                 "files ignored (merging them corrupted the index level)",
        "excluded_folders": EXCLUDED_FOLDERS,
        "ignored": ["data/prices/daily", "data/floorsheet", "data/market/forex",
                    "data/market/gold_silver", "kaggle", "tests",
                    "data/market/indices/<sub-index>.csv"],
        "excluded_symbols_by_class": {k: len(v) for k, v in
                                      sorted(excluded_by_class.items())},
    }
    return daily, index, symbols, stats, selection, excluded_by_class


def run_gates(daily, index, symbols, stats, excluded_by_class):
    """Verification gates; any failure aborts before DB/zip are touched."""
    gates = []

    def gate(name, ok, detail):
        gates.append({"gate": name, "passed": bool(ok), "detail": detail})

    dup = stats.get("duplicate_symbol_date_rows", 0)
    gate("duplicate_symbol_date_rows", dup <= MAX_DUP_DAILY_ROWS,
         f"{dup} duplicate (symbol,date) rows (max {MAX_DUP_DAILY_ROWS})")
    idup = stats.get("index_duplicates", 0)
    gate("duplicate_index_dates", idup <= MAX_DUP_INDEX_DATES,
         f"{idup} duplicate index dates (max {MAX_DUP_INDEX_DATES})")
    excluded_all = {s for v in excluded_by_class.values() for s in v}
    leaked = sorted(excluded_all & set(symbols))
    gate("excluded_classes_absent", not leaked,
         f"leaked excluded symbols: {leaked[:10]}" if leaked
         else f"none of {len(excluded_all)} excluded symbols present")
    generic = sorted({(m.get("sector") or "").lower()
                      for m in symbols.values()} & GENERIC_SECTORS)
    gate("sector_values_real", not generic,
         f"generic sector values: {generic}" if generic
         else "all sectors from by_company folder taxonomy")
    for date, expected in sorted(INDEX_ANCHORS.items()):
        if date in index:
            got = index[date]["close"]
            gate(f"index_anchor_{date}", abs(got - expected) <= 0.01,
                 f"NEPSE index {date} close {got} vs expected {expected}")
    for (symbol, date), expected in sorted(EQUITY_ANCHORS.items()):
        row = daily.get((symbol, date))
        if row:
            gate(f"equity_anchor_{symbol}_{date}",
                 abs(row["close"] - expected) <= 0.01,
                 f"{symbol} {date} close {row['close']} vs {expected}")
    failed = [g for g in gates if not g["passed"]]
    return gates, failed


def quality_counts(daily, index):
    q = Counter()
    for r in daily.values():
        o, h, l, c = r["open"], r["high"], r["low"], r["close"]
        if h is not None and l is not None and h < l:
            q["high_below_low"] += 1
        if h is not None and c > h:
            q["close_above_high"] += 1
        if l is not None and c < l:
            q["close_below_low"] += 1
        if o is not None and h is not None and o > h:
            q["open_above_high"] += 1
        if o is not None and l is not None and o < l:
            q["open_below_low"] += 1
        if c is not None and c <= 0:
            q["nonpositive_close"] += 1
        if r["adj_close"] is None:
            q["blank_adj_close"] += 1
        if r["volume"] is None:
            q["missing_volume"] += 1
        if r["turnover"] is None:
            q["missing_turnover"] += 1
    # Open-field investigation: in early source eras `open` is systematically
    # the previous close (ShareSansar history convention), so open sits
    # outside [low, high] on ~half of pre-2020 rows. Count by era and how
    # often open equals the previous row's close; raw values never altered.
    by_symbol = {}
    for (symbol, d), r in sorted(daily.items()):
        by_symbol.setdefault(symbol, []).append(r)
    era_rows, era_out, era_prev = Counter(), Counter(), Counter()
    for rows in by_symbol.values():
        prev_close = None
        for r in rows:
            y = int(r["date"][:4])
            era = f"{y // 5 * 5}-{y // 5 * 5 + 4}"
            era_rows[era] += 1
            o, h, l = r["open"], r["high"], r["low"]
            if o is not None and ((h is not None and o > h)
                                  or (l is not None and o < l)):
                era_out[era] += 1
                if prev_close is not None and abs(o - prev_close) < 0.01:
                    era_prev[era] += 1
            prev_close = r["close"]
    q["open_outside_range_by_era"] = {
        e: {"rows": era_rows[e], "open_outside": era_out[e],
            "open_equals_prev_close": era_prev[e]}
        for e in sorted(era_rows)}
    for r in index.values():
        h, l, c = r["high"], r["low"], r["close"]
        if h is not None and c > h:
            q["index_close_above_high"] += 1
        if l is not None and c < l:
            q["index_close_below_low"] += 1
    return dict(q)


# ------------------------------------------------------------------ build --
DAILY_COLS = ["symbol", "date", "open", "high", "low", "close", "pct_change",
              "volume", "turnover", "transactions", "prev_close", "vwap",
              "adj_open", "adj_high", "adj_low", "adj_close", "adjustments",
              "source"]
INDEX_COLS = ["date", "open", "high", "low", "close", "pct_change", "volume",
              "turnover", "transactions", "source"]
SYMBOL_COLS = ["symbol", "company_name", "sector", "first_date", "last_date",
               "bar_count"]
INTRADAY_COLS = ["symbol", "timeframe", "ts_npt", "open", "high", "low",
                 "close", "volume", "source"]

SCHEMA = """
CREATE TABLE symbols (
  symbol TEXT PRIMARY KEY, company_name TEXT, sector TEXT,
  first_date TEXT, last_date TEXT, bar_count INTEGER);
CREATE TABLE daily_candles (
  symbol TEXT NOT NULL, date TEXT NOT NULL,
  open REAL, high REAL, low REAL, close REAL, pct_change REAL,
  volume INTEGER, turnover REAL, transactions INTEGER,
  prev_close REAL, vwap REAL,
  adj_open REAL, adj_high REAL, adj_low REAL, adj_close REAL,
  adjustments TEXT, source TEXT,
  PRIMARY KEY (symbol, date));
CREATE INDEX idx_daily_date ON daily_candles(date);
CREATE INDEX idx_daily_symbol_date ON daily_candles(symbol, date);
CREATE TABLE index_candles (
  date TEXT PRIMARY KEY, open REAL, high REAL, low REAL, close REAL,
  pct_change REAL, volume INTEGER, turnover REAL, transactions INTEGER,
  source TEXT);
CREATE TABLE intraday_candles (
  symbol TEXT NOT NULL, timeframe TEXT NOT NULL, ts_npt TEXT NOT NULL,
  open REAL, high REAL, low REAL, close REAL, volume INTEGER, source TEXT,
  PRIMARY KEY (symbol, timeframe, ts_npt));
CREATE INDEX idx_intraday_symbol_tf ON intraday_candles(symbol, timeframe, ts_npt);
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE sync_log (
  run_at TEXT, source_commit_or_date TEXT, symbols INTEGER, bars INTEGER,
  latest_date TEXT, notes TEXT);
"""


def read_preserved():
    """Keep sync_log history + any intraday rows from a previous DB."""
    sync_rows, intraday_rows = [], []
    if DB_PATH.exists():
        try:
            con = sqlite3.connect(DB_PATH)
            sync_rows = con.execute(
                "SELECT run_at, source_commit_or_date, symbols, bars,"
                " latest_date, notes FROM sync_log").fetchall()
            intraday_rows = con.execute(
                f"SELECT {','.join(INTRADAY_COLS)} FROM intraday_candles"
            ).fetchall()
            con.close()
        except sqlite3.Error:
            pass
    return sync_rows, intraday_rows


def merge_preserved_rows(daily, index, symbols_meta, stats):
    """Append-only preservation: existing daily/index rows that the
    source no longer carries are kept, never silently dropped. This
    protects the verified 2026-12-01 (278 rows) / 2026-12-14 (280 rows)
    gap fill (inserted into nepse.db from the OmitNomis/ShareSansar
    archive; upstream by-company CSVs lacked those sessions) across
    rebuilds. Counts are recorded in stats/manifest."""
    if not DB_PATH.exists():
        return
    try:
        con = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
        con.row_factory = sqlite3.Row
        existing_symbols = {r["symbol"]: dict(r) for r in con.execute(
            "SELECT symbol, company_name, sector FROM symbols")}
        kept_daily = 0
        for r in con.execute(
                f"SELECT {','.join(DAILY_COLS)} FROM daily_candles"):
            row = dict(r)
            key = (row["symbol"], row["date"])
            if key not in daily:
                daily[key] = row
                kept_daily += 1
                if row["symbol"] not in symbols_meta:
                    meta = existing_symbols.get(row["symbol"], {})
                    symbols_meta[row["symbol"]] = {
                        "company_name": meta.get("company_name"),
                        "sector": meta.get("sector")}
        kept_index = 0
        for r in con.execute(
                f"SELECT {','.join(INDEX_COLS)} FROM index_candles"):
            row = dict(r)
            if row["date"] not in index:
                index[row["date"]] = row
                kept_index += 1
        con.close()
    except sqlite3.Error:
        return
    if kept_daily:
        stats["preserved_daily_rows_not_in_source"] = kept_daily
    if kept_index:
        stats["preserved_index_rows_not_in_source"] = kept_index


def build(daily, index, symbols_meta, stats, quality, fetch_info):
    per_symbol = defaultdict(list)
    for (symbol, d) in daily:
        per_symbol[symbol].append(d)
    symbol_rows = []
    for symbol in sorted(per_symbol):
        dates = sorted(per_symbol[symbol])
        meta = symbols_meta.get(symbol, {})
        symbol_rows.append({
            "symbol": symbol,
            "company_name": meta.get("company_name"),
            "sector": meta.get("sector"),
            "first_date": dates[0], "last_date": dates[-1],
            "bar_count": len(dates)})
    daily_rows = [daily[k] for k in sorted(daily)]
    index_rows = [index[k] for k in sorted(index)]
    latest_session = max([r["last_date"] for r in symbol_rows], default=None)
    first_session = min([r["first_date"] for r in symbol_rows], default=None)
    generated_at = now_iso()

    sync_rows, intraday_rows = read_preserved()
    tmp_db = BASE / "nepse.db.tmp"
    if tmp_db.exists():
        tmp_db.unlink()
    con = sqlite3.connect(tmp_db)
    con.executescript(SCHEMA)
    con.executemany(
        f"INSERT INTO symbols ({','.join(SYMBOL_COLS)})"
        f" VALUES ({','.join('?' * len(SYMBOL_COLS))})",
        [[r[c] for c in SYMBOL_COLS] for r in symbol_rows])
    con.executemany(
        f"INSERT INTO daily_candles ({','.join(DAILY_COLS)})"
        f" VALUES ({','.join('?' * len(DAILY_COLS))})",
        [[r[c] for c in DAILY_COLS] for r in daily_rows])
    con.executemany(
        f"INSERT INTO index_candles ({','.join(INDEX_COLS)})"
        f" VALUES ({','.join('?' * len(INDEX_COLS))})",
        [[r[c] for c in INDEX_COLS] for r in index_rows])
    if intraday_rows:
        con.executemany(
            f"INSERT OR IGNORE INTO intraday_candles ({','.join(INTRADAY_COLS)})"
            f" VALUES ({','.join('?' * len(INTRADAY_COLS))})", intraday_rows)

    coverage = (f"{len(symbol_rows)} equities, {len(daily_rows)} daily bars "
                f"{first_session}..{latest_session}; index "
                f"{len(index_rows)} bars "
                f"{index_rows[0]['date'] if index_rows else '-'}.."
                f"{index_rows[-1]['date'] if index_rows else '-'}; "
                f"intraday {len(intraday_rows)} bars")
    meta = {
        "schema_version": SCHEMA_VERSION,
        "generated_at": generated_at,
        "source": SOURCE_LABEL,
        "source_repo": REPO_URL,
        "source_fetch_method": fetch_info[0],
        "source_commit_or_date": fetch_info[1] or "",
        "scope": "NEPSE index + equities only (promoter shares, debentures, "
                 "mutual funds, preference shares, government bonds "
                 "excluded)",
        "adjustment_policy": "SOURCE adj_* are bonus+right adjusted; cash "
                             "dividends NOT adjusted; blank adj_* stored as "
                             "NULL. SUPERSEDED for indicator use by the "
                             "canonical basis in nepse_canonical.db "
                             "(canonical_adjusted_bonus_rights_cash_excluded; "
                             "see CANONICAL_BASIS.md). Do not "
                             "COALESCE(adj_close, close).",
        "coverage_summary": coverage,
        "latest_session_date": latest_session or "",
        "intraday_status": "Raw-store intraday_candles stays empty. "
                           "ChartNepali intraday is terms-blocked pending "
                           "written permission (requested 2026-12-18) and "
                           "is not fetched. Canonical export intraday "
                           "comes from imported floorsheet/HF tables; "
                           "snapshot close marks are gated until verified "
                           "and explicitly admitted.",
        "licence_note": "Personal, non-commercial use only. Source repo has "
                        "no licence; underlying data is ShareSansar's. "
                        "Do not redistribute publicly.",
        "quality_note": "Raw candles stored as-is; OHLC-sanity violations are "
                        "counted in manifest.json, never silently altered. "
                        "Duplicate (symbol,date) rows deduped keep-last.",
    }
    con.executemany("INSERT INTO meta (key, value) VALUES (?, ?)",
                    sorted(meta.items()))
    con.executemany("INSERT INTO sync_log VALUES (?,?,?,?,?,?)", sync_rows)
    con.execute("INSERT INTO sync_log VALUES (?,?,?,?,?,?)",
                (generated_at, fetch_info[1] or fetch_info[0],
                 len(symbol_rows), len(daily_rows), latest_session,
                 f"fetch={fetch_info[0]}; {fetch_info[2]}"))
    con.commit()
    con.execute("VACUUM")
    con.close()
    os.replace(tmp_db, DB_PATH)
    return symbol_rows, daily_rows, index_rows, intraday_rows, meta, \
        latest_session, first_session


def write_csv(path, cols, rows):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({c: ("" if r.get(c) is None else r.get(c))
                        for c in cols})


README = """# NEPSE Data — portable dataset (index + equities, raw candles)

> Legacy raw-only package (`--raw-only`). The canonical package is
> `nepse_canonical.db` + `canonical_*.csv` / `intraday_*_adj.csv`
> (bonus+rights-adjusted basis, cash dividends excluded); use that for
> all indicator math. See CANONICAL_BASIS.md.

Personal, non-commercial use only. Do not redistribute publicly.
Source: zeutonx/NEPSE-Data (GitHub; upstream ShareSansar), committed CSVs.
The source repo carries no licence; underlying data rights are ShareSansar's.

## Contents
- `nepse.db` — SQLite database (canonical store)
- `symbols.csv`, `daily_candles.csv`, `index_candles.csv`,
  `intraday_candles.csv` (header only for now) — flat exports
- `manifest.json` — counts, date ranges, quality counts, sha256 hashes
- `README.md` — this file

## Schema
- `symbols(symbol, company_name, sector, first_date, last_date, bar_count)`
- `daily_candles(symbol, date, open, high, low, close, pct_change, volume,
  turnover, transactions, prev_close, vwap, adj_open, adj_high, adj_low,
  adj_close, adjustments, source)` — PRIMARY KEY (symbol, date)
- `index_candles(date, open, high, low, close, pct_change, volume, turnover,
  transactions, source)` — NEPSE index, full history
- `intraday_candles(symbol, timeframe, ts_npt, open, high, low, close,
  volume, source)` — EMPTY: terms-blocked pending ChartNepali written
  permission (requested 2026-12-18). Schema ready for 30m/1H/2H.
- `meta(key, value)`, `sync_log(run_at, source_commit_or_date, symbols,
  bars, latest_date, notes)`

Scope: equities only — promoter shares, debentures, mutual funds,
preference shares and government bonds excluded. Canonical sources:
by-company equity-sector CSVs and NEPSE_Index.csv only (see manifest).
Raw candles only; no indicators are stored (compute EMA/RSI in your app).

## Adjustment policy
Source `adj_*` prices are bonus+right adjusted; cash dividends are NOT
adjusted. Recent rows may have blank `adj_*` (stored as NULL). Do NOT
`COALESCE(adj_close, close)` — that mixes raw prices with adjusted
indicators. Use the canonical adjusted series instead. Raw
`open/high/low/close`
are as-traded and never altered; known OHLC-sanity violations in old source
rows are counted in `manifest.json`, not silently fixed. Note: pre-2020
`open` is systematically the previous close (source convention), not a
true open — see `open_field_finding` in `manifest.json`.

## Use it
Python:
```python
import sqlite3, pandas as pd  # pandas optional
con = sqlite3.connect("nepse.db")
rows = con.execute(
    "SELECT date, close, volume FROM daily_candles "
    "WHERE symbol=? ORDER BY date", ("NABIL",)).fetchall()
# For adjusted indicator series use nepse_canonical.db canonical_daily.
```
SQLite CLI: `sqlite3 nepse.db "SELECT * FROM symbols ORDER BY bar_count DESC LIMIT 10;"`

Excel: open the CSVs directly, or Data → From Database → SQLite via ODBC.

Laravel/MySQL: import the CSVs (`LOAD DATA INFILE` / a seeder reading
`daily_candles.csv`), or point a second SQLite connection at `nepse.db`
read-only. Dates are ISO `YYYY-MM-DD` strings; prices are REAL (NPR).

## Updating
Run `python3 update_nepse_data.py` (stdlib only). It pulls the source repo
(or downloads raw CSVs as fallback), rebuilds DB + CSVs + manifest, and
writes `nepse-data-latest.zip` plus a dated zip. Re-runs are idempotent;
sync history and any future intraday rows are preserved.
"""


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--no-fetch", action="store_true",
                    help="build from existing source/ without fetching")
    ap.add_argument("--raw-only", action="store_true",
                    help="legacy raw-only package; skip canonical rebuild, "
                         "canonical gates and canonical export")
    args = ap.parse_args()
    BASE.mkdir(parents=True, exist_ok=True)
    ZIP_DIR.mkdir(parents=True, exist_ok=True)

    if args.no_fetch:
        fetch_info = ("none (--no-fetch)", "", "built from existing source/")
        if (SOURCE_DIR / ".git").exists():
            fetch_info = ("none (--no-fetch)",
                          run_git(["rev-parse", "HEAD"],
                                  cwd=SOURCE_DIR).stdout.strip(),
                          "built from existing clone")
    else:
        fetch_info = fetch_source()

    daily, index, symbols_meta, stats, selection, excluded_by_class = collect()
    merge_preserved_rows(daily, index, symbols_meta, stats)
    gates, failed = run_gates(daily, index, symbols_meta, stats,
                              excluded_by_class)
    for g in gates:
        print(f"gate {'PASS' if g['passed'] else 'FAIL'}: "
              f"{g['gate']} — {g['detail']}", file=sys.stderr)
    if failed:
        print(json.dumps({"ok": False, "failed_gates": failed}, indent=2))
        return 1
    quality = quality_counts(daily, index)
    symbol_rows, daily_rows, index_rows, intraday_rows, meta, \
        latest_session, first_session = build(
            daily, index, symbols_meta, stats, quality, fetch_info)

    if not args.raw_only:
        # Canonical layer + gates + staged export. Fail closed: on any
        # failure the previous canonical package/zip stays untouched
        # (export_canonical.py commits only after all gates pass).
        r = subprocess.run(
            [sys.executable, str(BASE / "export_canonical.py"),
             "--rebuild-canonical"],
            capture_output=True, text=True)
        if r.stderr:
            print(r.stderr, file=sys.stderr, end="")
        try:
            export_summary = json.loads(r.stdout)
        except (json.JSONDecodeError, TypeError):
            export_summary = {"raw_stdout": r.stdout[-2000:]}
        summary = {
            "ok": r.returncode == 0 and export_summary.get("ok", False),
            "fetch_method": fetch_info[0],
            "source_commit_or_date": fetch_info[1],
            "symbols": len(symbol_rows),
            "daily_bars": len(daily_rows),
            "daily_range": [first_session, latest_session],
            "index_bars": len(index_rows),
            "latest_session_date": latest_session,
            "collection_stats": dict(sorted(stats.items())),
            "raw_verification_gates": gates,
            "canonical_export": export_summary,
        }
        print(json.dumps(summary, indent=2))
        return 0 if summary["ok"] else 1

    csv_paths = {}
    for name, cols, rows in [
            ("symbols.csv", SYMBOL_COLS, symbol_rows),
            ("daily_candles.csv", DAILY_COLS, daily_rows),
            ("index_candles.csv", INDEX_COLS, index_rows),
            ("intraday_candles.csv", INTRADAY_COLS,
             [dict(zip(INTRADAY_COLS, r)) for r in intraday_rows])]:
        p = BASE / name
        write_csv(p, cols, rows)
        csv_paths[name] = p
    readme_path = BASE / "README.md"
    readme_path.write_text(README, encoding="utf-8")

    def table_range(rows, key="date"):
        dates = [r[key] for r in rows if r.get(key)]
        return {"rows": len(rows),
                "first_date": min(dates) if dates else None,
                "last_date": max(dates) if dates else None}

    manifest = {
        "schema_version": SCHEMA_VERSION,
        "generated_at": meta["generated_at"],
        "source": SOURCE_LABEL,
        "source_repo": REPO_URL,
        "fetch_method": fetch_info[0],
        "source_commit_or_date": fetch_info[1],
        "fetch_notes": fetch_info[2],
        "scope": meta["scope"],
        "adjustment_policy": meta["adjustment_policy"],
        "intraday_status": meta["intraday_status"],
        "licence_note": meta["licence_note"],
        "latest_session_date": latest_session,
        "tables": {
            "symbols": {"rows": len(symbol_rows),
                        "first_date": first_session,
                        "last_date": latest_session},
            "daily_candles": table_range(daily_rows),
            "index_candles": table_range(index_rows),
            "intraday_candles": {"rows": len(intraday_rows),
                                 "first_date": None, "last_date": None},
        },
        "collection_stats": dict(sorted(stats.items())),
        "file_selection": selection,
        "sector_distribution": dict(sorted(Counter(
            m.get("sector") for m in symbols_meta.values()).items())),
        "verification_gates": gates,
        "open_field_finding": (
            "Pre-2020 source rows systematically store the previous close in "
            "the open field (ShareSansar history convention): open sits "
            "outside [low, high] on ~20-70% of rows before 2020 and equals "
            "the previous row's close in nearly all such cases; from 2020 "
            "open is a genuine open (outside-range <0.1%, occasional "
            "prev-close rows remain). Raw values are preserved unaltered; "
            "consumers needing a true open should treat pre-2020 open as "
            "prev-close. See quality_counts.open_outside_range_by_era."),
        "quality_counts": quality,
        "files": {},
    }
    for p in [DB_PATH, *csv_paths.values(), readme_path]:
        manifest["files"][p.name] = {"bytes": p.stat().st_size,
                                     "sha256": sha256_of(p)}
    manifest_path = BASE / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n",
                             encoding="utf-8")

    zip_members = [DB_PATH, *csv_paths.values(), manifest_path, readme_path]
    zip_names = ["nepse-data-latest.zip"]
    if latest_session:
        zip_names.append(f"nepse-data-{latest_session}.zip")
    zips = []
    for zname in zip_names:
        zpath = ZIP_DIR / zname
        with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED,
                             compresslevel=6) as zf:
            for p in zip_members:
                zf.write(p, arcname=p.name)
        zips.append({"path": str(zpath), "bytes": zpath.stat().st_size,
                     "sha256": sha256_of(zpath)})

    summary = {
        "ok": True,
        "fetch_method": fetch_info[0],
        "source_commit_or_date": fetch_info[1],
        "symbols": len(symbol_rows),
        "daily_bars": len(daily_rows),
        "daily_range": [first_session, latest_session],
        "index_bars": len(index_rows),
        "index_range": [manifest["tables"]["index_candles"]["first_date"],
                        manifest["tables"]["index_candles"]["last_date"]],
        "intraday_bars": len(intraday_rows),
        "latest_session_date": latest_session,
        "collection_stats": manifest["collection_stats"],
        "sector_distribution": manifest["sector_distribution"],
        "verification_gates": gates,
        "quality_counts": quality,
        "db": {"path": str(DB_PATH), "bytes": DB_PATH.stat().st_size,
               "sha256": manifest["files"]["nepse.db"]["sha256"]},
        "zips": zips,
    }
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
