#!/usr/bin/env python3
"""Canonical adjusted-basis builder for Anil's NEPSE data (2026-12-20).

Builds canonical.db (derived, clearly labelled) from nepse.db +
intraday_snapshots.db, read-only on both. Raw values are never overwritten.

Canonical basis (see CANONICAL_BASIS.md):
  adj_price(symbol,date) = raw_price * F(symbol,date)
  F = 1 / product of step ratios with ex_date > date, anchored F=1 at the
      latest daily session (2026-12-18 for factor_version
      canonical-v1-anchor-2026-12-18; a new session moves the anchor and
      the version). Bonus+rights adjusted; cash dividends NOT adjusted.
  adj_volume = raw_volume / F (raw volume preserved alongside).

Factor steps come from, in order of provenance:
  1. adjustments-text transitions in daily_candles (1,146 events at the
     2026-12-18 anchor): an event drops out of the text list on its
     ex-date. Bonus ratio = 1+bonus%. Rights ratio = prior_close / TERP,
     TERP=(prior+r*sub)/(1+r). This rebuilds the source's damped
     pre-2024 adjusted series (the source recomputed TERP from each day's
     own price while a rights issue was pending, damping returns) into a
     true step function.
  2. Blank-adjustment extension (20 events at the 2026-12-18 anchor,
     2026-11-19..2026-12-18): prev_close discontinuities in the window
     where stored adj_* is NULL. CFCL/SBI ratios are non-nice and flagged
     possible cash component. New blank-window events are picked up the
     same way; if any of the original 20 disappears the build fails
     closed for review instead of silently changing history.

One source event is invalid (MLBBL right 2:1 @ 16974000.0, ex 2016-07-26):
canonical adjusted values before that ex-date are suppressed (NULL) rather
than replicated or invented.

Snapshot close marks are never read here: they stay gated until verified
against a live session's daily close/volume (see CANONICAL_BASIS.md).

Idempotent: rebuilds the output DB from scratch via a temp file.
Usage: canonical_adjustment.py [--anchor YYYY-MM-DD] [--out PATH]
       [--raw-db PATH] [--intraday-db PATH]
Personal research only; do not redistribute source data.
"""
import argparse, sqlite3, re, os, json, statistics, bisect
from collections import defaultdict, Counter
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

BASE = os.path.expanduser('~/workspace/nepse-data')
_ap = argparse.ArgumentParser(description=__doc__)
_ap.add_argument('--anchor', default=None,
                 help='anchor session (default: latest daily date)')
_ap.add_argument('--out', default=f'{BASE}/canonical.db')
_ap.add_argument('--raw-db', default=f'{BASE}/nepse.db')
_ap.add_argument('--intraday-db', default=f'{BASE}/intraday_snapshots.db')
_args = _ap.parse_args()
BASIS = 'canonical_adjusted_bonus_rights_cash_excluded'
UNSAFE_BLANK = ['API', 'BGWT', 'CBBL', 'CFCL', 'GILB', 'GVL', 'HLBSL', 'KBSH',
                'LSL', 'MAKAR', 'MDB', 'MLBL', 'MSLB', 'NICA', 'SARBTM', 'SBI',
                'SHL', 'SHPC', 'SIKLES', 'UMRH']
KNOWN_INCOMPLETE_FS = ['2026-01-25', '2026-01-26', '2026-07-27',
                       '2026-12-16', '2026-12-17']

nep = sqlite3.connect(f'file:{_args.raw_db}?mode=ro', uri=True)
nep.row_factory = sqlite3.Row
intra = sqlite3.connect(f'file:{_args.intraday_db}?mode=ro', uri=True)
intra.row_factory = sqlite3.Row

daily = [dict(r) for r in nep.execute(
    "SELECT * FROM daily_candles ORDER BY symbol,date")]
ANCHOR = _args.anchor or max(r['date'] for r in daily)
FACTOR_VERSION = f'canonical-v1-anchor-{ANCHOR}'
by_sym = defaultdict(list)
for r in daily:
    by_sym[r['symbol']].append(r)
symbols = sorted(by_sym)
sectors = {r['symbol']: r['sector'] for r in nep.execute("SELECT symbol,sector FROM symbols")}
index_rows = [dict(r) for r in nep.execute("SELECT * FROM index_candles ORDER BY date")]

# ---------------------------------------------------------------- events
def parse_event(txt):
    m = re.match(r'([\d.]+)% bonus', txt)
    if m:
        return ('bonus', float(m.group(1)), None)
    m = re.match(r'right\s+([\d.]+)\s*:\s*([\d.]+)\s*@\s*([\d.]+)', txt)
    if m:
        a, b, s = map(float, m.groups())
        return ('right', b / a, s)
    raise ValueError(f'unparsed adjustment event: {txt!r}')

steps = []          # dicts
for sym in symbols:
    prev_text, prev_row = None, None
    for r in by_sym[sym]:
        text = r['adjustments']
        if text != prev_text and not (prev_text is None and r is by_sym[sym][0]):
            old = [] if prev_text is None else [x.strip() for x in prev_text.split(';') if x.strip()]
            new = [] if text is None else [x.strip() for x in text.split(';') if x.strip()]
            if old[len(old) - len(new):] != new:
                raise ValueError(f'{sym} {r["date"]}: adjustments text is not a suffix drop: {old} -> {new}')
            for txt in old[:len(old) - len(new)]:
                kind, val, sub = parse_event(txt)
                prior = prev_row['close']
                flags = []
                if kind == 'bonus':
                    ratio = 1 + val / 100.0
                    ref = prior / ratio
                else:
                    if sub > 10000:      # MLBBL @16974000.0 source typo
                        ratio, ref = None, None
                        flags.append('invalid_subscription_price_suppressed')
                    else:
                        ref = (prior + val * sub) / (1 + val)   # TERP
                        ratio = prior / ref
                steps.append(dict(symbol=sym, ex_date=r['date'], ratio=ratio,
                                  event_type=kind, event_text=txt,
                                  source='adjustments_text_transition',
                                  prior_close=prior, prior_date=prev_row['date'],
                                  reference_price=ref, flags=';'.join(flags)))
        prev_text, prev_row = text, r

# blank-adjustment extension via prev_close discontinuities
blank_events = []
for sym in symbols:
    s = by_sym[sym]
    for i in range(1, len(s)):
        r, p = s[i], s[i - 1]
        if r['adj_close'] is None and r['prev_close'] and p['close']:
            ratio = p['close'] / r['prev_close']
            if abs(ratio - 1) > 0.005:
                flags = []
                if sym in ('CFCL', 'SBI'):
                    flags.append('possible_cash_component_non_nice_ratio')
                ev = dict(symbol=sym, ex_date=r['date'], ratio=ratio,
                          event_type='blank_window_book_closure',
                          event_text=f'prev_close discontinuity {p["close"]}/{r["prev_close"]}',
                          source='blank_prev_close_discontinuity',
                          prior_close=p['close'], prior_date=p['date'],
                          reference_price=r['prev_close'], flags=';'.join(flags))
                blank_events.append(ev)
                steps.append(ev)
_blank_syms = {e['symbol'] for e in blank_events}
assert set(UNSAFE_BLANK) <= _blank_syms, (
    'original blank-window symbols no longer resolved '
    f'{sorted(set(UNSAFE_BLANK) - _blank_syms)}; source adjustment '
    'behaviour changed - review before rebuilding canonical history')
steps.sort(key=lambda e: (e['symbol'], e['ex_date'], e['event_text']))

# ------------------------------------------------- factor lookup per symbol
steps_by_sym = defaultdict(list)
for e in steps:
    steps_by_sym[e['symbol']].append(e)
invalid_ex = {e['symbol']: e['ex_date'] for e in steps if e['ratio'] is None}

def factor_for(sym, d):
    """F(symbol,date); None inside a suppressed invalid-event segment."""
    if sym in invalid_ex and d < invalid_ex[sym]:
        return None
    f = 1.0
    for e in steps_by_sym[sym]:
        if e['ratio'] is not None and e['ex_date'] > d:
            f /= e['ratio']
    return f

# precompute per-symbol segment breakpoints for speed on intraday rows
seg_cache = {}
def factor_fast(sym, d):
    if sym not in seg_cache:
        evs = [e for e in steps_by_sym[sym] if e['ratio'] is not None]
        # segments: (start_date, factor) sorted; factor valid from start
        bounds = sorted({e['ex_date'] for e in evs})
        segs = []
        for b in [None] + bounds:   # None = -infinity segment
            probe = '0000-01-01' if b is None else b
            segs.append((b or '0000-01-01', factor_for(sym, probe)))
        seg_cache[sym] = segs
    if sym in invalid_ex and d < invalid_ex[sym]:
        return None
    segs = seg_cache[sym]
    i = bisect.bisect_right([s[0] for s in segs], d) - 1
    return segs[i][1]

# ------------------------------------------------------------- damping scan
damped_years = defaultdict(list)
for year in range(2012, int(ANCHOR[:4]) + 1):
    for sym in symbols:
        ys = [r for r in by_sym[sym]
              if r['date'][:4] == str(year) and r['adj_close'] and r['close']]
        if len(ys) < 100:
            continue
        rr = [(b['adj_close'] / a['adj_close'] - 1) / (b['close'] / a['close'] - 1)
              for a, b in zip(ys, ys[1:]) if abs(b['close'] / a['close'] - 1) > 0.002]
        if len(rr) >= 50 and statistics.median(rr) < 0.9:
            damped_years[sym].append(year)
damped_recent = sorted(s for s, y in damped_years.items() if any(v >= 2022 for v in y))

def source_clean_from(sym):
    """First date the *stored* adj factor is a clean step (provenance only;
    canonical factor is rebuilt for all dates). Damping lasts while a
    rights issue is pending, so clean from the last rights ex-date."""
    if sym not in damped_years:
        return None
    rights_ex = [e['ex_date'] for e in steps_by_sym[sym] if e['event_type'] == 'right']
    last_damped = max(damped_years[sym])
    cands = [d for d in rights_ex if int(d[:4]) >= last_damped]
    return min(cands) if cands else f'{last_damped + 1}-01-01'

# fs session completeness, computed before intraday rows are flagged:
# known incomplete sessions plus any session reconciling below 99% of
# daily volume (all other imported fs sessions reconcile at 100%).
daily_vol = defaultdict(int)
for r in daily:
    daily_vol[r['date']] += r['volume'] or 0
fs_vol = {r[0]: r[1] for r in intra.execute(
    "SELECT session_date, SUM(volume) FROM bars_30m_fs GROUP BY session_date")}
INCOMPLETE_FS = sorted(set(KNOWN_INCOMPLETE_FS) | {
    s for s, v in fs_vol.items()
    if daily_vol.get(s) and 100.0 * v / daily_vol[s] < 99.0})

# ------------------------------------------------------------------- build
tmp = _args.out + '.tmp'
if os.path.exists(tmp):
    os.remove(tmp)
db = sqlite3.connect(tmp)
db.executescript("""
CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE factor_steps(
  symbol TEXT NOT NULL, ex_date TEXT NOT NULL, ratio REAL,
  event_type TEXT NOT NULL, event_text TEXT NOT NULL, source TEXT NOT NULL,
  prior_date TEXT, prior_close REAL, reference_price REAL, flags TEXT,
  basis TEXT NOT NULL, anchor_date TEXT NOT NULL, factor_version TEXT NOT NULL,
  PRIMARY KEY(symbol, ex_date, event_text));
CREATE TABLE factor_segments(
  symbol TEXT NOT NULL, valid_from TEXT NOT NULL, valid_to TEXT,
  factor REAL, basis TEXT NOT NULL, anchor_date TEXT NOT NULL,
  factor_version TEXT NOT NULL, PRIMARY KEY(symbol, valid_from));
CREATE TABLE canonical_daily(
  symbol TEXT NOT NULL, date TEXT NOT NULL,
  raw_open REAL, raw_high REAL, raw_low REAL, raw_close REAL,
  raw_volume INTEGER, turnover REAL, transactions INTEGER,
  factor REAL, adj_open REAL, adj_high REAL, adj_low REAL, adj_close REAL,
  adj_volume REAL,
  basis TEXT NOT NULL, anchor_date TEXT NOT NULL, factor_version TEXT NOT NULL,
  quality_flags TEXT, PRIMARY KEY(symbol, date));
CREATE TABLE canonical_weekly(
  symbol TEXT NOT NULL, week_start TEXT NOT NULL, week_end TEXT NOT NULL,
  last_session TEXT NOT NULL, sessions INTEGER NOT NULL,
  raw_close REAL, adj_open REAL, adj_high REAL, adj_low REAL, adj_close REAL,
  raw_volume INTEGER, adj_volume REAL, factor REAL,
  basis TEXT NOT NULL, anchor_date TEXT NOT NULL, factor_version TEXT NOT NULL,
  PRIMARY KEY(symbol, week_start));
CREATE TABLE canonical_monthly(
  symbol TEXT NOT NULL, month TEXT NOT NULL,
  last_session TEXT NOT NULL, sessions INTEGER NOT NULL, is_complete INTEGER NOT NULL,
  raw_close REAL, adj_open REAL, adj_high REAL, adj_low REAL, adj_close REAL,
  raw_volume INTEGER, adj_volume REAL, factor REAL,
  basis TEXT NOT NULL, anchor_date TEXT NOT NULL, factor_version TEXT NOT NULL,
  PRIMARY KEY(symbol, month));
CREATE TABLE index_daily(
  date TEXT PRIMARY KEY, open REAL, high REAL, low REAL, close REAL,
  volume INTEGER, turnover REAL, basis TEXT NOT NULL, anchor_date TEXT NOT NULL);
CREATE TABLE symbol_quality(
  symbol TEXT PRIMARY KEY, sector TEXT, first_date TEXT, last_date TEXT,
  bar_count INTEGER, active_at_anchor INTEGER NOT NULL,
  canonical_valid_from TEXT, indicator_valid_from TEXT,
  source_damped_years TEXT, source_damped_recent INTEGER NOT NULL,
  source_clean_from TEXT,
  weekly_bars_valid INTEGER, weekly_ema200_suppressed INTEGER NOT NULL,
  monthly_bars_valid INTEGER, monthly_ema100_suppressed INTEGER NOT NULL,
  suppression_reason TEXT, flags TEXT);
CREATE TABLE quality_flags(
  scope TEXT NOT NULL, symbol TEXT, session_date TEXT, flag TEXT NOT NULL,
  severity TEXT NOT NULL, detail TEXT);
CREATE TABLE session_quality(
  session_date TEXT NOT NULL, source TEXT NOT NULL, flag TEXT NOT NULL,
  volume_reconciliation_pct REAL, detail TEXT,
  PRIMARY KEY(session_date, source, flag));
""")

def adj_table(name):
    db.execute(f"""CREATE TABLE {name}(
      session_date TEXT NOT NULL, bar_start_npt TEXT NOT NULL, symbol TEXT NOT NULL,
      raw_open REAL, raw_high REAL, raw_low REAL, raw_close REAL,
      adj_open REAL, adj_high REAL, adj_low REAL, adj_close REAL,
      raw_volume INTEGER, adj_volume REAL, turnover REAL, trades INTEGER,
      factor REAL, basis TEXT NOT NULL, anchor_date TEXT NOT NULL,
      factor_version TEXT NOT NULL, quality_flags TEXT, source TEXT,
      PRIMARY KEY(session_date, bar_start_npt, symbol))""")
for tf in ('30m', '1h', '2h'):
    adj_table(f'bars_{tf}_fs_adj')
    adj_table(f'bars_{tf}_hf_adj')

common = (BASIS, ANCHOR, FACTOR_VERSION)

db.executemany("INSERT INTO factor_steps VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
    [(e['symbol'], e['ex_date'], e['ratio'], e['event_type'], e['event_text'],
      e['source'], e['prior_date'], e['prior_close'], e['reference_price'],
      e['flags'] or None, *common) for e in steps])

# factor segments (valid_from inclusive; valid_to = next ex_date, exclusive)
seg_rows = []
for sym in symbols:
    bounds = sorted({e['ex_date'] for e in steps_by_sym[sym] if e['ratio'] is not None})
    starts = [by_sym[sym][0]['date']] + [b for b in bounds if b > by_sym[sym][0]['date']]
    for i, st in enumerate(starts):
        seg_rows.append((sym, st, starts[i + 1] if i + 1 < len(starts) else None,
                         factor_for(sym, st), *common))
db.executemany("INSERT INTO factor_segments VALUES(?,?,?,?,?,?,?)", seg_rows)

# canonical daily
daily_rows, canon_by_sym = [], defaultdict(list)
for sym in symbols:
    for r in by_sym[sym]:
        f = factor_fast(sym, r['date'])
        flags = []
        if f is None:
            flags.append('suppressed_invalid_rights_subscription_price')
        if r['adj_close'] is None:
            flags.append('blank_adj_extended')
        if sym in ('CFCL', 'SBI') and any(
                e['symbol'] == sym and e['ex_date'] > r['date'] for e in blank_events):
            flags.append('possible_cash_component_in_factor')
        def adj(v):
            return v * f if (v is not None and f is not None) else None
        row = (sym, r['date'], r['open'], r['high'], r['low'], r['close'],
               r['volume'], r['turnover'], r['transactions'], f,
               adj(r['open']), adj(r['high']), adj(r['low']), adj(r['close']),
               (r['volume'] / f if (r['volume'] is not None and f) else None),
               *common, ';'.join(flags) or None)
        daily_rows.append(row)
        canon_by_sym[sym].append(row)
db.executemany("INSERT INTO canonical_daily VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
               daily_rows)

# weekly / monthly from canonical daily (valid rows only)
# daily row tuple: 0 sym 1 date 2-5 raw OHLC 6 raw_vol 7 turnover 8 trans
#                  9 factor 10-13 adj OHLC 14 adj_vol 15-17 basis/anchor/ver
weekly_rows, monthly_rows = [], []
weekly_count, monthly_count = {}, {}
for sym in symbols:
    valid = [r for r in canon_by_sym[sym] if r[13] is not None]
    weeks, months = defaultdict(list), defaultdict(list)
    for r in valid:
        d = date.fromisoformat(r[1])
        weeks[(d - timedelta(days=d.weekday())).isoformat()].append(r)
        months[r[1][:7]].append(r)
    weekly_count[sym] = len(weeks)
    monthly_count[sym] = sum(1 for m in months if m < ANCHOR[:7])
    for monday, rs in sorted(weeks.items()):
        last = rs[-1]
        weekly_rows.append((sym, monday,
            (date.fromisoformat(monday) + timedelta(days=6)).isoformat(),
            last[1], len(rs), last[5], rs[0][10],
            max(x[11] for x in rs if x[11] is not None),
            min(x[12] for x in rs if x[12] is not None),
            last[13], sum(x[6] or 0 for x in rs), sum(x[14] or 0 for x in rs),
            last[9], *common))
    for m, rs in sorted(months.items()):
        last = rs[-1]
        monthly_rows.append((sym, m, last[1], len(rs),
            1 if m < ANCHOR[:7] else 0, last[5], rs[0][10],
            max(x[11] for x in rs if x[11] is not None),
            min(x[12] for x in rs if x[12] is not None),
            last[13], sum(x[6] or 0 for x in rs), sum(x[14] or 0 for x in rs),
            last[9], *common))
db.executemany("INSERT INTO canonical_weekly VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", weekly_rows)
db.executemany("INSERT INTO canonical_monthly VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", monthly_rows)

db.executemany("INSERT INTO index_daily VALUES(?,?,?,?,?,?,?,?,?)",
    [(r['date'], r['open'], r['high'], r['low'], r['close'], r['volume'],
      r['turnover'], 'index_unadjusted', ANCHOR) for r in index_rows])

# ------------------------------------------------------- intraday adjusted
def intraday_row(session, start, sym, o, h, l, c, vol, turnover, trades,
                 flags, source):
    f = factor_fast(sym, session)
    def adj(v):
        return v * f if (v is not None and f is not None) else None
    return (session, start, sym, o, h, l, c, adj(o), adj(h), adj(l), adj(c),
            vol, (vol / f if (vol is not None and f) else None),
            turnover, trades, f, *common, ';'.join(flags) or None, source)

fs_counts, hf_counts, hf_folded = {}, {}, {}
for tf in ('30m', '1h', '2h'):
    rows = []
    for r in intra.execute(f"SELECT * FROM bars_{tf}_fs ORDER BY session_date,bar_start_npt,symbol"):
        flags = []
        if r['session_date'] in INCOMPLETE_FS:
            flags.append('incomplete_fs_session')
        rows.append(intraday_row(r['session_date'], r['bar_start_npt'], r['symbol'],
                    r['open'], r['high'], r['low'], r['close'], r['volume'],
                    r['turnover'], r['trades'], flags, r['source']))
    db.executemany(f"INSERT INTO bars_{tf}_fs_adj VALUES({','.join('?' * 21)})", rows)
    fs_counts[tf] = len(rows)

HF_MAP = {'30m': {'10:30': '11:00', '15:00': '14:30'},
          '1h':  {'10:00': '11:00', '15:00': '14:00'},
          '2h':  {'09:00': '11:00', '15:00': '13:00'}}
for tf in ('30m', '1h', '2h'):
    groups = {}
    for r in intra.execute(f"SELECT * FROM bars_{tf}_hf ORDER BY session_date,bar_start_npt,symbol"):
        raw_start = r['bar_start_npt'][11:16]
        start = HF_MAP[tf].get(raw_start, raw_start)
        key = (r['session_date'], start, r['symbol'])
        groups.setdefault(key, []).append((raw_start, r))
    rows, folded = [], 0
    for (session, start, sym), parts in sorted(groups.items()):
        parts.sort(key=lambda x: x[0])
        flags = []
        if len(parts) > 1:
            folded += len(parts) - 1
            if parts[0][0] < start:
                flags.append('preopen_folded_into_1100')
            if parts[-1][0] > start:
                flags.append('postclose_folded')
        elif parts[0][0] != start:
            flags.append('preopen_only' if parts[0][0] < start else 'postclose_only')
        rs = [p[1] for p in parts]
        rows.append(intraday_row(session, start, sym, rs[0]['open'],
                    max(x['high'] for x in rs), min(x['low'] for x in rs),
                    rs[-1]['close'], sum(x['volume'] or 0 for x in rs),
                    sum(x['turnover'] or 0 for x in rs),
                    sum(x['trades'] or 0 for x in rs), flags, rs[0]['source']))
    db.executemany(f"INSERT INTO bars_{tf}_hf_adj VALUES({','.join('?' * 21)})", rows)
    hf_counts[tf] = len(rows)
    hf_folded[tf] = folded

# ------------------------------------------------------------ quality flags
qflags = []
def q(scope, sym, session, flag, severity, detail):
    qflags.append((scope, sym, session, flag, severity, detail))

# fs session volume reconciliation vs daily (daily_vol/fs_vol and the
# incomplete set were computed before the intraday tables were built)
session_rows = []
for session in sorted(fs_vol):
    pct = 100.0 * fs_vol[session] / daily_vol[session] if daily_vol.get(session) else None
    if session in INCOMPLETE_FS:
        session_rows.append((session, 'bars_fs', 'incomplete_session', pct,
            'floorsheet trades missing; closes/volumes understated; do not use '
            'for confirmed signals without this flag (AUDIT_2026-12-20 §4)'))
        q('intraday_fs', None, session, 'incomplete_fs_session', 'warning',
          f'volume reconciliation {pct:.1f}% of daily')
    elif pct is not None and pct < 99.0:
        session_rows.append((session, 'bars_fs', 'low_volume_reconciliation', pct,
                             'below 99% of daily volume'))
        q('intraday_fs', None, session, 'low_volume_reconciliation', 'warning',
          f'volume reconciliation {pct:.1f}% of daily')
# missing fs session
index_sessions = {r['date'] for r in index_rows}
for session in sorted(s for s in index_sessions
                      if '2025-11-27' <= s <= ANCHOR and s not in fs_vol):
    session_rows.append((session, 'bars_fs', 'missing_session', 0.0,
                         'index/daily session present, no floorsheet bars in source'))
    q('intraday_fs', None, session, 'missing_fs_session', 'warning',
      'present in daily/index, absent from *_fs source')
db.executemany("INSERT INTO session_quality VALUES(?,?,?,?,?)", session_rows)

for sym in damped_recent:
    q('symbol', sym, None, 'source_adj_damped_rebuilt', 'info',
      f"source adj returns damped {','.join(map(str, damped_years[sym]))}; "
      f"canonical factor rebuilt as step function; stored adj clean from "
      f"{source_clean_from(sym)}; 1W EMA200/1M usable on canonical basis "
      f"from canonical_valid_from")
for e in blank_events:
    if e['flags']:
        q('symbol', e['symbol'], e['ex_date'], 'possible_cash_component', 'warning',
          f"blank-window ratio {e['ratio']:.4f} is non-nice; likely bonus+cash "
          f"combined in exchange reference price; whole ratio treated as "
          f"adjustment, slightly over-adjusts vs cash-excluded policy")
q('symbol', 'MLBBL', invalid_ex.get('MLBBL'),
  'suppressed_invalid_rights_subscription_price', 'suppressed',
  'source event "right 2:1 @ 16974000.0" is an absurd subscription price '
  '(all other rights @100.0); canonical adj suppressed (NULL) before '
  '2016-07-26 instead of replicating stored adj ~1,090,000 or inventing a '
  'correction; indicator_valid_from=2016-07-26')
for sym in symbols:
    last = by_sym[sym][-1]['date']
    if last != ANCHOR:
        q('symbol', sym, last, 'stale_or_inactive_suppressed', 'suppressed',
          f'last daily bar {last}, not active at anchor {ANCHOR}; exclude '
          f'from confirmed screening')
    if by_sym[sym][0]['date'] >= f'{ANCHOR[:4]}-01-01':
        q('symbol', sym, by_sym[sym][0]['date'], 'new_listing_circuit_run_caution',
          'warning', f'listed in {ANCHOR[:4]}; early circuit-run extremes are '
                     'genuine but screeners should treat first weeks carefully')
# ex-date adjusted-return exceptions (combined ratio per symbol/date)
combined = defaultdict(list)
for e in steps:
    if e['ratio'] is not None:
        combined[(e['symbol'], e['ex_date'])].append(e)
ex_exceptions = []
for (sym, ex), evs in sorted(combined.items()):
    ratio = 1.0
    for e in evs:
        ratio *= e['ratio']
    prior, close = evs[0]['prior_close'], None
    row = next((r for r in by_sym[sym] if r['date'] == ex), None)
    close = row['close'] if row else None
    if prior and close:
        ret = close / (prior / ratio) - 1
        if abs(ret) > 0.105:
            gap_days = (date.fromisoformat(ex) -
                        date.fromisoformat(evs[0]['prior_date'])).days
            ex_exceptions.append((sym, ex, ret))
            q('daily', sym, ex, 'ex_date_adj_return_beyond_circuit', 'warning',
              f'adjusted ex-date return {ret*100:+.2f}% exceeds 10.5% circuit '
              f'band; prior session {evs[0]["prior_date"]} ({gap_days}d gap); '
              f'events: {"; ".join(e["event_text"] for e in evs)}; '
              f'pre-2020/stale-prior source anomaly, factor step itself '
              f'verified against stored adj where clean')
# thin intraday history
for tf in ('30m', '1h', '2h'):
    for sym, n in intra.execute(
            f"SELECT symbol, COUNT(*) FROM bars_{tf}_fs GROUP BY symbol"):
        if n < 200:
            q('intraday_fs', sym, None, f'insufficient_history_{tf}', 'suppressed',
              f'{n} bars_{tf}_fs bars (<200); EMA200 insufficient on this timeframe')
q('policy', None, None, 'cash_dividend_ex_dates_not_derivable', 'info',
  'adjustments text mentions bonus/right only (zero cash mentions); '
  'prev_close history exists only for the blank window, so historical '
  'cash-dividend ex-dates cannot be derived reliably and are NOT flagged '
  'per-event; canonical returns/RSI are price-return, not total-return; '
  'only CFCL/SBI blank-window ratios are flagged possible cash component')
_snap_rows = intra.execute("SELECT COUNT(*) FROM bars_30m").fetchone()[0]
q('policy', None, None, 'snapshot_marks_gated', 'info',
  f'snapshot close marks (bars_30m/1h/2h in intraday_snapshots.db; '
  f'{_snap_rows} 30m marks stored) are gated until the first live session '
  '(Mon 2026-12-21) is verified against that day daily close/volume; '
  'not included in canonical intraday tables; when admitted, apply '
  'factor_for(session_date) and keep snapshot-derived quality label '
  'distinct from true OHLC')
q('policy', None, None, 'hf_sparse_crosscheck_only', 'info',
  'bars_*_hf_adj covers 17 sparse sessions; normalised (pre-open folded '
  'into 11:00, 15:00 post-close folded into last bar); use as cross-check/'
  'fill, prefer *_fs_adj for history depth; do not concatenate hf+fs '
  'without deduplication by (session,bar,symbol)')
db.executemany("INSERT INTO quality_flags VALUES(?,?,?,?,?,?)", qflags)

# ------------------------------------------------------------ symbol quality
sq_rows = []
for sym in symbols:
    s = by_sym[sym]
    valid_from = invalid_ex.get(sym, s[0]['date'])
    active = 1 if s[-1]['date'] == ANCHOR else 0
    reasons = []
    if sym in invalid_ex:
        reasons.append(f'canonical adj suppressed before {invalid_ex[sym]} '
                       f'(invalid rights subscription price in source)')
    if not active:
        reasons.append(f'stale/inactive: last bar {s[-1]["date"]}')
    flags = []
    if sym in damped_recent:
        flags.append('source_damped_rebuilt')
    if sym in ('CFCL', 'SBI'):
        flags.append('possible_cash_component')
    sq_rows.append((sym, sectors.get(sym), s[0]['date'], s[-1]['date'], len(s),
                    active, valid_from, valid_from,
                    ','.join(map(str, damped_years.get(sym, []))) or None,
                    1 if sym in damped_recent else 0, source_clean_from(sym),
                    weekly_count[sym], 1 if weekly_count[sym] < 200 else 0,
                    monthly_count[sym], 1 if monthly_count[sym] < 100 else 0,
                    '; '.join(reasons) or None, ';'.join(flags) or None))
db.executemany("INSERT INTO symbol_quality VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
               sq_rows)

# --------------------------------------------------------------------- views
db.executescript("""
CREATE VIEW v_daily_adjusted AS
  SELECT symbol,date,adj_open,adj_high,adj_low,adj_close,adj_volume,
         raw_close,raw_volume,factor,basis,anchor_date,factor_version,quality_flags
  FROM canonical_daily WHERE adj_close IS NOT NULL;
CREATE VIEW v_intraday_fs_adjusted AS
  SELECT '30m' timeframe,* FROM bars_30m_fs_adj
  UNION ALL SELECT '1h',* FROM bars_1h_fs_adj
  UNION ALL SELECT '2h',* FROM bars_2h_fs_adj;
CREATE VIEW v_intraday_hf_adjusted AS
  SELECT '30m' timeframe,* FROM bars_30m_hf_adj
  UNION ALL SELECT '1h',* FROM bars_1h_hf_adj
  UNION ALL SELECT '2h',* FROM bars_2h_hf_adj;
CREATE VIEW v_suppressed_symbols AS
  SELECT symbol,suppression_reason,canonical_valid_from,last_date
  FROM symbol_quality WHERE suppression_reason IS NOT NULL;
CREATE INDEX idx_daily_symbol_date ON canonical_daily(symbol,date);
CREATE INDEX idx_steps_symbol ON factor_steps(symbol,ex_date);
""")

meta = {
 'basis': BASIS,
 'anchor_date': ANCHOR,
 'factor_version': FACTOR_VERSION,
 'definition': 'adj_price=raw_price*F(symbol,date); F=1/product(step ratios '
               'with ex_date>date); F=1 at anchor; adj_volume=raw_volume/F; '
               'raw price/volume preserved in raw_* columns',
 'adjustment_policy': 'bonus+rights adjusted; cash dividends NOT adjusted '
                      '(price-return, not total-return)',
 'factor_sources': 'adjustments-text transitions (bonus exact, rights TERP '
                   'from prior close) + blank-window prev_close '
                   f'discontinuities ({len(blank_events)} events)',
 'blank_adj_extension': f'{len(_blank_syms)} unsafe symbols resolved: ' +
                        ','.join(sorted(_blank_syms)) +
                        '; CFCL/SBI flagged possible cash component',
 'damped_rebuild': f'{len(damped_recent)} symbols damped in source adj in '
                   f'2022+ rebuilt as step factors; {len(damped_years)} damped '
                   f'in some year 2012-{ANCHOR[:4]} (see symbol_quality)',
 'cash_dividend_ex_dates': 'not derivable from available fields; see '
                           'quality_flags policy row',
 'snapshot_marks': f'gated until Mon 2026-12-21 live verification and '
                   f'admission; {_snap_rows} 30m marks stored, none included',
 'raw_sources': 'nepse.db daily_candles/index_candles; intraday_snapshots.db '
                'bars_*_fs/bars_*_hf (read-only, untouched)',
 'created': datetime.now(ZoneInfo('Asia/Kathmandu')).date().isoformat(),
 'status': 'CANONICAL DERIVED DB - personal research only, do not redistribute',
}
db.executemany("INSERT INTO meta VALUES(?,?)", sorted(meta.items()))
db.commit()
db.close()
os.replace(tmp, _args.out)

summary = {
 'anchor_date': ANCHOR, 'factor_version': FACTOR_VERSION, 'out': _args.out,
 'factor_steps': len(steps),
 'text_events': sum(1 for e in steps if e['source'] == 'adjustments_text_transition'),
 'blank_events': len(blank_events),
 'canonical_daily': len(daily_rows),
 'canonical_weekly': len(weekly_rows),
 'canonical_monthly': len(monthly_rows),
 'fs_adj': fs_counts, 'hf_adj': hf_counts, 'hf_folded_components': hf_folded,
 'damped_recent_2022plus': damped_recent,
 'damped_ever_count': len(damped_years),
 'ex_date_circuit_exceptions': [(s, d, round(r * 100, 2)) for s, d, r in ex_exceptions],
 'quality_flags': len(qflags),
 'session_quality_rows': len(session_rows),
}
print(json.dumps(summary, indent=1))
