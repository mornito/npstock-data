#!/usr/bin/env python3
"""Polite snapshot-based intraday accumulation for NEPSE (personal use).

Source: ShareSansar live board (https://www.sharesansar.com/live-trading).
Terms/robots re-verified 2026-12-20: terms page is a disclaimer + privacy
policy with no automation/scraping ban; robots.txt is "User-agent: * /
Disallow:" (empty = crawling permitted). Silence is not a licence, so this
collector is deliberately minimal: ONE request per invocation, scheduled at
30-minute marks during the session only (9 requests/trading day), honest
User-Agent, no retry loop (max 1 retry on transient 5xx), and it stops
immediately on 403/429/block signals. Never evade a block.

Bars produced are snapshot-derived close marks, NOT true OHLC candles.
"""
import argparse
import json
import re
import sqlite3
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

BASE = Path(__file__).resolve().parent
SNAP_DB = BASE / "intraday_snapshots.db"
EQUITY_DB = BASE / "nepse.db"
BOARD_URL = "https://www.sharesansar.com/live-trading"
UA = ("AnilPersonalNEPSETool/1.0 (personal non-commercial use; "
      "1 request per 30min during market session only)")
NPT = ZoneInfo("Asia/Kathmandu")
SOURCE = "sharesansar-live-board"
QUALITY = "snapshot-derived close mark (not true OHLC candle)"


def fetch_board():
    """One polite request; max 1 retry on transient 5xx. Raise on block."""
    last_err = None
    for attempt in (1, 2):
        req = urllib.request.Request(BOARD_URL, headers={"User-Agent": UA})
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return resp.read().decode("utf-8", "ignore")
        except urllib.error.HTTPError as e:
            if e.code in (401, 403, 429):
                raise RuntimeError(
                    f"BLOCK SIGNAL HTTP {e.code} from ShareSansar — stopping, "
                    "not retrying, not evading. Report to Anil.") from e
            last_err = e
            if e.code < 500 or attempt == 2:
                raise
        except urllib.error.URLError as e:
            last_err = e
            if attempt == 2:
                raise
        time.sleep(20)
    raise RuntimeError(f"fetch failed: {last_err}")


def _num(text):
    text = text.replace(",", "").strip()
    if text in ("", "-", "—"):
        return None
    try:
        return float(text)
    except ValueError:
        return None


def parse_board(html):
    """Return (as_of_str, [row dicts]) from the live-trading table.

    Columns verified 2026-12-20: S.No, Symbol, LTP, Point Change, % Change,
    Open, High, Low, Volume, Prev. Close. Header is checked; a layout change
    fails loudly instead of silently misparsing.
    """
    m = re.search(r"As of\s*:\s*(?:<[^>]+>\s*)?(\d{4}-\d{2}-\d{2})[ T](\d{2}:\d{2}:\d{2})", html)
    as_of = f"{m.group(1)} {m.group(2)}" if m else None
    headers = [re.sub(r"<[^>]+>", "", h).strip()
               for h in re.findall(r"<th[^>]*>(.*?)</th>", html, re.S | re.I)]
    expected = ["Symbol", "LTP", "Open", "High", "Low", "Volume", "Prev. Close"]
    missing = [h for h in expected if h not in headers]
    if missing:
        raise RuntimeError(f"board layout changed; missing columns {missing}, "
                           f"headers={headers}")
    idx = {h: headers.index(h) for h in expected}
    rows = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", html, re.S | re.I):
        cells = [re.sub(r"<[^>]+>", " ", c).strip()
                 for c in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S | re.I)]
        if len(cells) < len(headers):
            continue
        symbol = cells[idx["Symbol"]].strip().upper()
        if not symbol or symbol == "SYMBOL":
            continue
        rows.append({
            "symbol": symbol,
            "ltp": _num(cells[idx["LTP"]]),
            "open": _num(cells[idx["Open"]]),
            "high": _num(cells[idx["High"]]),
            "low": _num(cells[idx["Low"]]),
            "volume": _num(cells[idx["Volume"]]),
            "prev_close": _num(cells[idx["Prev. Close"]]),
        })
    return as_of, rows


def equity_symbols(db_path=EQUITY_DB):
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        return {r[0] for r in con.execute("SELECT symbol FROM symbols")}
    finally:
        con.close()


def mark_for(now_npt):
    """Map a fetch time to its 30-minute mark (11:00..15:00), or None."""
    if now_npt.weekday() >= 5:  # Sat/Sun: no session
        return None
    minutes = now_npt.hour * 60 + now_npt.minute
    if minutes < 10 * 60 + 55 or minutes > 15 * 60 + 5:
        return None
    rounded = round(minutes / 30) * 30
    rounded = max(11 * 60, min(15 * 60, rounded))
    return now_npt.replace(hour=rounded // 60, minute=rounded % 60,
                           second=0, microsecond=0)


def init_db(con):
    con.executescript("""
    CREATE TABLE IF NOT EXISTS snapshots(
      ts_npt TEXT NOT NULL, session_date TEXT NOT NULL, symbol TEXT NOT NULL,
      ltp REAL, open REAL, high REAL, low REAL, volume REAL, prev_close REAL,
      source TEXT NOT NULL, PRIMARY KEY(ts_npt, symbol));
    CREATE TABLE IF NOT EXISTS bars_30m(
      session_date TEXT NOT NULL, bar_start_npt TEXT NOT NULL,
      symbol TEXT NOT NULL, close_mark REAL, volume_delta REAL,
      high_so_far REAL, low_so_far REAL, source TEXT NOT NULL,
      quality TEXT NOT NULL, PRIMARY KEY(session_date, bar_start_npt, symbol));
    CREATE TABLE IF NOT EXISTS sync_log(
      run_at TEXT NOT NULL, rows INTEGER, session_date TEXT,
      status TEXT NOT NULL, notes TEXT);
    CREATE VIEW IF NOT EXISTS bars_1h AS
      SELECT session_date, substr(bar_start_npt,1,13)||':00' AS bar_start_npt,
             symbol, close_mark, volume_delta, high_so_far, low_so_far,
             source, quality
      FROM bars_30m WHERE substr(bar_start_npt,15,2)='30';
    CREATE VIEW IF NOT EXISTS bars_2h AS
      SELECT session_date, bar_start_npt, symbol, close_mark, volume_delta,
             high_so_far, low_so_far, source, quality
      FROM bars_30m WHERE substr(bar_start_npt,12,5) IN ('12:30','14:30');
    """)
    con.commit()


def derive_bars(con, session_date):
    """Deterministically (re)derive 30m close-mark bars for one session."""
    snaps = con.execute(
        "SELECT ts_npt, symbol, ltp, high, low, volume FROM snapshots "
        "WHERE session_date=? ORDER BY symbol, ts_npt", (session_date,)).fetchall()
    prev = {}
    out = []
    for ts, symbol, ltp, high, low, volume in snaps:
        mark = datetime.strptime(ts, "%Y-%m-%d %H:%M")
        if mark.hour == 11 and mark.minute == 0:
            prev[symbol] = volume
            continue  # 11:00 is the baseline mark, not a bar close
        bar_start = (mark - timedelta(minutes=30)).strftime("%Y-%m-%d %H:%M")
        pv = prev.get(symbol)
        delta = (volume - pv) if (volume is not None and pv is not None) else None
        out.append((session_date, bar_start, symbol, ltp, delta, high, low,
                    SOURCE, QUALITY))
        prev[symbol] = volume
    con.executemany(
        "INSERT OR REPLACE INTO bars_30m VALUES (?,?,?,?,?,?,?,?,?)", out)
    con.commit()
    return len(out)


def collect(html, now_npt, db_path=SNAP_DB, equities=None):
    as_of, rows = parse_board(html)
    equities = equities if equities is not None else equity_symbols()
    kept = [r for r in rows if r["symbol"] in equities]
    ignored = len(rows) - len(kept)
    mark = mark_for(now_npt)
    today = now_npt.strftime("%Y-%m-%d")
    board_date = as_of[:10] if as_of else None
    con = sqlite3.connect(db_path)
    init_db(con)
    run_at = now_npt.strftime("%Y-%m-%d %H:%M:%S")
    if mark is None or board_date != today:
        reason = ("outside session window" if mark is None
                  else f"board date {board_date} != today {today} (stale/weekend)")
        con.execute("INSERT INTO sync_log VALUES (?,?,?,?,?)",
                    (run_at, 0, board_date, "skipped", reason))
        con.commit(); con.close()
        return {"status": "skipped", "reason": reason, "board_as_of": as_of,
                "rows_parsed": len(rows), "equity_rows": len(kept),
                "ignored_non_equity": ignored}
    ts = mark.strftime("%Y-%m-%d %H:%M")
    con.executemany(
        "INSERT OR REPLACE INTO snapshots VALUES (?,?,?,?,?,?,?,?,?,?)",
        [(ts, today, r["symbol"], r["ltp"], r["open"], r["high"], r["low"],
          r["volume"], r["prev_close"], SOURCE) for r in kept])
    con.commit()
    bars = derive_bars(con, today)
    con.execute("INSERT INTO sync_log VALUES (?,?,?,?,?)",
                (run_at, len(kept), today, "ok",
                 f"mark {ts}; ignored_non_equity={ignored}; bars_30m={bars}"))
    con.commit(); con.close()
    return {"status": "ok", "mark_npt": ts, "board_as_of": as_of,
            "rows_stored": len(kept), "ignored_non_equity": ignored,
            "bars_30m_total_session": bars}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--test-file", help="parse a saved board HTML file, store nothing")
    ap.add_argument("--now", help="override now (YYYY-MM-DD HH:MM NPT) for tests")
    ap.add_argument("--db", default=str(SNAP_DB))
    args = ap.parse_args(argv)
    now = (datetime.strptime(args.now, "%Y-%m-%d %H:%M").replace(tzinfo=NPT)
           if args.now else datetime.now(NPT))
    if args.test_file:
        html = Path(args.test_file).read_text(encoding="utf-8", errors="ignore")
        as_of, rows = parse_board(html)
        equities = equity_symbols()
        kept = [r for r in rows if r["symbol"] in equities]
        sample = {r["symbol"]: r for r in kept if r["symbol"] in ("GVL", "NABIL")}
        print(json.dumps({"mode": "test-file (nothing stored)",
                          "board_as_of": as_of, "rows_parsed": len(rows),
                          "equity_rows": len(kept),
                          "ignored_non_equity": len(rows) - len(kept),
                          "sample": sample}, indent=2))
        return 0
    html = fetch_board()
    print(json.dumps(collect(html, now, Path(args.db)), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
