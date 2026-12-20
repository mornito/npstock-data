#!/usr/bin/env python3
"""Hard validation gates for canonical.db (fail closed, exit nonzero).

Run: python3 ~/workspace/nepse-data/canonical_gates.py
Every gate prints PASS/FAIL with numbers. Any FAIL -> exit 1, no merge,
no export replacement, no Drive upload.
Read-only on canonical.db, nepse.db, intraday_snapshots.db.

Anchor/factor_version default to the values recorded in canonical.db
meta, so the same gates validate a rebuilt DB after a new session moves
the anchor. Exact historical anchors (2026-12-17/18 closes, index,
GVL EMA100 433.75 at price 435) are always checked; counts that grow
with new sessions are checked against their source tables instead of a
hardcoded total, with the 2026-12-18 totals still asserted at that
anchor.
"""
import argparse, sqlite3, os, sys, statistics
from collections import defaultdict

BASE = os.path.expanduser('~/workspace/nepse-data')
_ap = argparse.ArgumentParser(description=__doc__)
_ap.add_argument('--canonical-db', default=f'{BASE}/canonical.db')
_ap.add_argument('--raw-db', default=f'{BASE}/nepse.db')
_ap.add_argument('--intraday-db', default=f'{BASE}/intraday_snapshots.db')
_ap.add_argument('--anchor', default=None,
                 help='default: anchor_date in canonical meta')
_args = _ap.parse_args()
BASIS = 'canonical_adjusted_bonus_rights_cash_excluded'
can = sqlite3.connect(f'file:{_args.canonical_db}?mode=ro', uri=True)
nep = sqlite3.connect(f'file:{_args.raw_db}?mode=ro', uri=True)
intra = sqlite3.connect(f'file:{_args.intraday_db}?mode=ro', uri=True)
can.row_factory = sqlite3.Row
_meta = dict(can.execute("SELECT key,value FROM meta"))
ANCHOR = _args.anchor or _meta['anchor_date']
VERSION = _meta.get('factor_version', f'canonical-v1-anchor-{ANCHOR}')

results = []
def gate(name, ok, detail):
    results.append((name, bool(ok), detail))
    print(f"{'PASS' if ok else 'FAIL'}  {name}: {detail}")

def one(sql, args=()):
    return can.execute(sql, args).fetchone()[0]

# 1. factor step-function: factor changes only on factor_steps ex-dates,
#    zero drift outside events (suppressed MLBBL segment excluded)
steps = defaultdict(set)
for r in can.execute("SELECT symbol,ex_date FROM factor_steps WHERE ratio IS NOT NULL"):
    steps[r['symbol']].add(r['ex_date'])
changes = drift = 0
bad_changes = []
prev = {}
for r in can.execute("SELECT symbol,date,factor FROM canonical_daily "
                     "WHERE factor IS NOT NULL ORDER BY symbol,date"):
    p = prev.get(r['symbol'])
    if p is not None and abs(r['factor'] / p - 1) > 1e-12:
        changes += 1
        if r['date'] not in steps[r['symbol']]:
            bad_changes.append((r['symbol'], r['date']))
    elif p is not None and r['factor'] != p:
        drift += 1
    prev[r['symbol']] = r['factor']
gate('factor_step_function', not bad_changes and drift == 0,
     f'{changes} factor changes, all on ex-dates; non-event drift rows={drift}; '
     f'bad={bad_changes[:5]}')

# 2. ex-date adjusted returns within circuit (10.5% band):
#    blank-window + all events >=2020 must pass except flagged exceptions;
#    every exception anywhere must be flagged in quality_flags.
combined = defaultdict(list)
for r in can.execute("SELECT * FROM factor_steps WHERE ratio IS NOT NULL"):
    combined[(r['symbol'], r['ex_date'])].append(r)
flagged = {(r['symbol'], r['session_date']) for r in can.execute(
    "SELECT symbol,session_date FROM quality_flags "
    "WHERE flag='ex_date_adj_return_beyond_circuit'")}
viol, viol_recent, unflagged = [], [], []
for (sym, ex), evs in combined.items():
    ratio = 1.0
    for e in evs:
        ratio *= e['ratio']
    row = can.execute("SELECT raw_close FROM canonical_daily WHERE symbol=? AND date=?",
                      (sym, ex)).fetchone()
    if not row or not evs[0]['prior_close']:
        continue
    ret = row[0] / (evs[0]['prior_close'] / ratio) - 1
    if abs(ret) > 0.105:
        viol.append((sym, ex, round(ret * 100, 2)))
        if ex >= '2020-01-01':
            viol_recent.append((sym, ex, round(ret * 100, 2)))
        if (sym, ex) not in flagged:
            unflagged.append((sym, ex))
blank_viol = [v for v in viol if v[1] >= '2026-11-13']
gate('ex_date_returns_within_circuit',
     not unflagged and not blank_viol and
     all(v[0] == 'NLO' for v in viol_recent),
     f'{len(combined)} combined ex-dates; {len(viol)} beyond 10.5% '
     f'(all flagged, mostly pre-2020); >=2020 exceptions={viol_recent} '
     f'(NLO stale-prior gap, flagged); blank-window violations={blank_viol}; '
     f'unflagged={unflagged}')

# 3. intraday-vs-daily reconciliation match counts unchanged by adjustment
# (checked on the latest fs session; exact 217/275 asserted for 2026-12-18)
recon_session = one("SELECT MAX(session_date) FROM bars_30m_fs_adj")
recon = {}
for tbl in ('bars_30m_fs_adj', 'bars_30m_hf_adj'):
    recon[tbl] = can.execute(f"""
        SELECT COUNT(*), SUM(ABS(b.raw_close-d.raw_close)<0.005),
               SUM(ABS(b.adj_close-d.adj_close)<1e-9)
        FROM {tbl} b JOIN canonical_daily d
          ON d.symbol=b.symbol AND d.date=b.session_date
        WHERE b.session_date=? AND b.bar_start_npt='14:30'""",
        (recon_session,)).fetchone()
all_fs = can.execute("""
    SELECT COUNT(*), SUM(ABS(b.raw_close-d.raw_close)<0.005),
           SUM(ABS(b.adj_close-d.adj_close)<1e-9)
    FROM bars_30m_fs_adj b JOIN canonical_daily d
      ON d.symbol=b.symbol AND d.date=b.session_date
    WHERE b.bar_start_npt='14:30'""").fetchone()
_exact_1218 = (recon_session != '2026-12-18' or
               (recon['bars_30m_fs_adj'][1] == 217 and
                recon['bars_30m_fs_adj'][0] == 275))
gate('intraday_daily_reconciliation_unchanged',
     recon['bars_30m_fs_adj'][1] == recon['bars_30m_fs_adj'][2] and
     recon['bars_30m_hf_adj'][1] == recon['bars_30m_hf_adj'][2] and
     all_fs[1] == all_fs[2] and _exact_1218,
     f'fs {recon_session}: {recon["bars_30m_fs_adj"][1]}/{recon["bars_30m_fs_adj"][0]} raw '
     f'= {recon["bars_30m_fs_adj"][2]} adj exact; hf {recon_session}: '
     f'{recon["bars_30m_hf_adj"][1]}/{recon["bars_30m_hf_adj"][0]} raw = '
     f'{recon["bars_30m_hf_adj"][2]} adj; fs all sessions last-bar: '
     f'{all_fs[1]}/{all_fs[0]} raw = {all_fs[2]} adj')

# 4. zero mixed-basis: uniform basis/anchor/version on every canonical table
mixed = []
for tbl in ('factor_steps', 'factor_segments', 'canonical_daily',
            'canonical_weekly', 'canonical_monthly', 'bars_30m_fs_adj',
            'bars_1h_fs_adj', 'bars_2h_fs_adj', 'bars_30m_hf_adj',
            'bars_1h_hf_adj', 'bars_2h_hf_adj'):
    n = one(f"SELECT COUNT(*) FROM {tbl} WHERE basis!=? OR anchor_date!=? "
            f"OR factor_version!=?", (BASIS, ANCHOR, VERSION))
    if n:
        mixed.append((tbl, n))
gate('zero_mixed_basis', not mixed,
     f'all canonical tables basis={BASIS} anchor={ANCHOR} version={VERSION}; '
     f'violations={mixed}')

# 5. blank-adj age = 0 and the 20 unsafe symbols resolved, F(anchor)=1
blank_nulls = one("SELECT COUNT(*) FROM canonical_daily "
                  "WHERE date>='2026-11-13' AND adj_close IS NULL")
unsafe = ['API', 'BGWT', 'CBBL', 'CFCL', 'GILB', 'GVL', 'HLBSL', 'KBSH', 'LSL',
          'MAKAR', 'MDB', 'MLBL', 'MSLB', 'NICA', 'SARBTM', 'SBI', 'SHL',
          'SHPC', 'SIKLES', 'UMRH']
resolved_syms = {r[0] for r in can.execute(
    "SELECT DISTINCT symbol FROM factor_steps "
    "WHERE source='blank_prev_close_discontinuity'")}
resolved = len(resolved_syms)
anchor_f = can.execute("SELECT COUNT(*), SUM(factor=1.0) FROM canonical_daily "
                       "WHERE date=?", (ANCHOR,)).fetchone()
max_date = one("SELECT MAX(date) FROM canonical_daily")
gate('blank_adj_age_zero',
     blank_nulls == 0 and set(unsafe) <= resolved_syms and
     max_date == ANCHOR and
     anchor_f[0] > 0 and anchor_f[0] == anchor_f[1] and
     (ANCHOR != '2026-12-18' or (resolved == 20 and anchor_f[0] == 280)),
     f'max date {max_date}; adj NULLs in blank window={blank_nulls}; '
     f'unsafe symbols resolved {resolved} (original 20 required); '
     f'F=1 at anchor for {anchor_f[1]}/{anchor_f[0]} active symbols')

# 6. anchors exact
anchors = {('2026-12-17', 'GVL'): (432.0, 55505), ('2026-12-17', 'GHL'): (307.2, 134458),
           ('2026-12-17', 'NFS'): (487.9, 5845), ('2026-12-17', 'RBCL'): (14439.0, 27),
           ('2026-12-17', 'NABIL'): (551.0, 16128),
           ('2026-12-18', 'GVL'): (435.0, 29087), ('2026-12-18', 'GHL'): (309.9, 162206),
           ('2026-12-18', 'NFS'): (478.8, 6825), ('2026-12-18', 'RBCL'): (14560.0, 495),
           ('2026-12-18', 'NABIL'): (552.0, 61953)}
bad_anchor = []
for (d, sym), (close, vol) in anchors.items():
    r = can.execute("SELECT raw_close,raw_volume,adj_close FROM canonical_daily "
                    "WHERE symbol=? AND date=?", (sym, d)).fetchone()
    if not r or r[0] != close or r[1] != vol:
        bad_anchor.append((d, sym, tuple(r) if r else None))
idx = {r[0]: r[1] for r in can.execute(
    "SELECT date,close FROM index_daily WHERE date IN ('2026-12-17','2026-12-18')")}
gate('anchors_exact',
     not bad_anchor and idx.get('2026-12-17') == 2571.24 and
     idx.get('2026-12-18') == 2571.38,
     f'index 2026-12-17={idx.get("2026-12-17")} 2026-12-18={idx.get("2026-12-18")}; '
     f'GVL/GHL/NFS/RBCL/NABIL closes+volumes 12-17/12-18 exact; bad={bad_anchor}')

# 7. duplicates zero + counts match sources + raw preserved
dup_sql = {
 'canonical_daily': "SELECT COUNT(*) FROM (SELECT 1 FROM canonical_daily GROUP BY symbol,date HAVING COUNT(*)>1)",
 'canonical_weekly': "SELECT COUNT(*) FROM (SELECT 1 FROM canonical_weekly GROUP BY symbol,week_start HAVING COUNT(*)>1)",
 'canonical_monthly': "SELECT COUNT(*) FROM (SELECT 1 FROM canonical_monthly GROUP BY symbol,month HAVING COUNT(*)>1)",
 'index_daily': "SELECT COUNT(*) FROM (SELECT 1 FROM index_daily GROUP BY date HAVING COUNT(*)>1)",
}
for tf in ('30m', '1h', '2h'):
    for src in ('fs', 'hf'):
        dup_sql[f'bars_{tf}_{src}_adj'] = (
            f"SELECT COUNT(*) FROM (SELECT 1 FROM bars_{tf}_{src}_adj "
            f"GROUP BY session_date,bar_start_npt,symbol HAVING COUNT(*)>1)")
dups = {t: one(sql) for t, sql in dup_sql.items() if one(sql)}
src_daily = nep.execute("SELECT COUNT(*) FROM daily_candles").fetchone()[0]
src_fs = {tf: intra.execute(f"SELECT COUNT(*) FROM bars_{tf}_fs").fetchone()[0]
          for tf in ('30m', '1h', '2h')}
can_fs = {tf: one(f"SELECT COUNT(*) FROM bars_{tf}_fs_adj") for tf in ('30m', '1h', '2h')}
raw_mismatch = 0
can_raw = {(r[0], r[1]): (r[2], r[3]) for r in can.execute(
    "SELECT symbol,date,raw_close,raw_volume FROM canonical_daily")}
for sym, d, close, vol in nep.execute("SELECT symbol,date,close,volume FROM daily_candles"):
    if can_raw.get((sym, d)) != (close, vol):
        raw_mismatch += 1
gate('duplicates_zero_counts_raw_preserved',
     not dups and one("SELECT COUNT(*) FROM canonical_daily") == src_daily
     and (ANCHOR != '2026-12-18' or src_daily == 446705)
     and can_fs == src_fs and raw_mismatch == 0,
     f'duplicate groups={dups}; canonical_daily={src_daily}; fs counts {can_fs} '
     f'= source; raw close/volume mismatches vs nepse.db={raw_mismatch}')

# 8. EMA/RSI sample recomputation (canonical values incl. Dec 1/14 filled
#    sessions and full factor history; see CANONICAL_BASIS.md for the
#    reconciliation to audit-era numbers)
def ema(v, p):
    k = 2 / (p + 1)
    e = sum(v[:p]) / p
    for x in v[p:]:
        e = x * k + e * (1 - k)
    return e
def rsi(v):
    g = l = 0.0
    for i in range(1, 15):
        d = v[i] - v[i - 1]
        g += max(d, 0); l += max(-d, 0)
    ag, al = g / 14, l / 14
    for i in range(15, len(v)):
        d = v[i] - v[i - 1]
        ag = (ag * 13 + max(d, 0)) / 14
        al = (al * 13 + max(-d, 0)) / 14
    return 100 - 100 / (1 + ag / al) if al else 100.0
expected = {  # EMA20/50/100/200, RSI14, last adj close
 'GVL':   ([449.21, 444.88, 433.75, 425.19], 38.8, 435.0),
 'NABIL': ([551.70, 546.25, 536.30, 522.42], 52.6, 552.0),
 'RBCL':  ([14318.95, 14172.00, 14219.11, 14443.63], 55.5, 14560.0),
}
sample_detail, sample_ok = [], True
for sym, (exp_ema, exp_rsi, exp_last) in expected.items():
    v = [r[0] for r in can.execute(
        "SELECT adj_close FROM canonical_daily WHERE symbol=? "
        "AND adj_close IS NOT NULL ORDER BY date", (sym,))]
    got = [ema(v, p) for p in (20, 50, 100, 200)]
    if ANCHOR == '2026-12-18':
        ok = (all(abs(g - e) <= 0.05 for g, e in zip(got, exp_ema)) and
              abs(rsi(v) - exp_rsi) <= 0.15 and v[-1] == exp_last)
    else:
        # New anchor: exact 2026-12-18 EMAs no longer apply (series grew
        # and any new corporate action rescales history). Sanity only:
        # finite EMAs, RSI in range, last adj == raw close at anchor
        # (F=1 there) for symbols active at the anchor.
        last_raw = can.execute(
            "SELECT raw_close,adj_close FROM canonical_daily "
            "WHERE symbol=? AND date=?", (sym, ANCHOR)).fetchone()
        ok = (len(v) >= 200 and all(g == g and g > 0 for g in got) and
              0 <= rsi(v) <= 100 and
              (last_raw is None or abs(last_raw[0] - last_raw[1]) < 1e-9))
    sample_ok &= ok
    sample_detail.append(f"{sym} EMA {[round(g,2) for g in got]} RSI {rsi(v):.1f} "
                         f"price {v[-1]} ({len(v)} bars)")
gate('ema_rsi_sample_recomputation', sample_ok, '; '.join(sample_detail))

# 9. damped rebuild: canonical adj returns = raw returns on non-ex dates
ex_dates = {(s, d) for s, ds in steps.items() for d in ds}
max_diff, n_cmp = 0.0, 0
prev = {}
for r in can.execute("SELECT symbol,date,raw_close,adj_close FROM canonical_daily "
                     "WHERE adj_close IS NOT NULL ORDER BY symbol,date"):
    p = prev.get(r['symbol'])
    if p and (r['symbol'], r['date']) not in ex_dates and p[0] and r['raw_close']:
        diff = abs((r['adj_close'] / p[1] - 1) - (r['raw_close'] / p[0] - 1))
        max_diff = max(max_diff, diff)
        n_cmp += 1
    prev[r['symbol']] = (r['raw_close'], r['adj_close'])
damped_recent = one("SELECT COUNT(*) FROM symbol_quality WHERE source_damped_recent=1")
gate('damped_rebuild_returns_undamped', max_diff < 1e-9,
     f'{n_cmp} non-ex-date returns: max |adj_ret-raw_ret|={max_diff:.2e}; '
     f'{damped_recent} symbols damped in source 2022+ now on step factors')

# 10. quality flags: incomplete/missing sessions, suppressions, cash policy
inc = [r[0] for r in can.execute(
    "SELECT session_date FROM session_quality WHERE flag='incomplete_session' "
    "ORDER BY session_date")]
missing = [r[0] for r in can.execute(
    "SELECT session_date FROM session_quality WHERE flag='missing_session'")]
supp = [r[0] for r in can.execute("SELECT symbol FROM v_suppressed_symbols ORDER BY symbol")]
cash = one("SELECT COUNT(*) FROM quality_flags "
           "WHERE flag='cash_dividend_ex_dates_not_derivable'")
gate('quality_flags_present',
     {'2026-01-25', '2026-01-26', '2026-07-27', '2026-12-16',
      '2026-12-17'} <= set(inc)
     and '2026-07-24' in missing and cash == 1 and 'MLBBL' in supp
     and (ANCHOR != '2026-12-18' or
          (inc == ['2026-01-25', '2026-01-26', '2026-07-27', '2026-12-16',
                   '2026-12-17'] and missing == ['2026-07-24'])),
     f'incomplete fs={inc}; missing fs={missing}; suppressed={supp}; '
     f'cash-dividend-not-derivable policy flag={cash}')

# 11. adjusted volume identity + factor segments agree with daily factor
vol_bad = one("SELECT COUNT(*) FROM canonical_daily WHERE factor IS NOT NULL "
              "AND raw_volume IS NOT NULL AND ABS(adj_volume*factor-raw_volume)>1e-6")
seg_bad = 0
segs = defaultdict(list)
for r in can.execute("SELECT symbol,valid_from,valid_to,factor FROM factor_segments"):
    segs[r['symbol']].append(r)
for r in can.execute("SELECT symbol,date,factor FROM canonical_daily "
                     "WHERE factor IS NOT NULL"):
    seg = [s for s in segs[r['symbol']]
           if s['valid_from'] <= r['date'] and
           (s['valid_to'] is None or r['date'] < s['valid_to'])]
    if len(seg) != 1 or abs(seg[0]['factor'] - r['factor']) > 1e-12:
        seg_bad += 1
gate('adj_volume_and_segments_consistent', vol_bad == 0 and seg_bad == 0,
     f'adj_volume*factor!=raw_volume rows={vol_bad}; segment mismatches={seg_bad}')

print()
failed = [n for n, ok, _ in results if not ok]
print(f"{len(results) - len(failed)}/{len(results)} gates PASS"
      + (f"; FAILED: {failed}" if failed else ''))
sys.exit(1 if failed else 0)
