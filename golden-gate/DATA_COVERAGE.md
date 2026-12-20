# GOLDEN GATE STRATEGY — Phase 1 Data Coverage Report

**Date:** Fri 2026-12-18, Asia/Kathmandu · **Latest close tested:** Thu 2026-12-17 (NEPSE **2,571.24, −0.29%**, turnover Rs 2.70 arba)
**Scope:** Data discovery and validation only (MASTER_PROMPT §3, §4, §20, §24 Phase 1, §25, §27). No app built in this phase.
**Rules applied:** Free only — no sign-up, no payment/card step taken anywhere; providers needing payment/credentials are documented and marked stub-only. Small polite probes only; no auth/access-control/rate-limit bypass; no aggressive scraping; no fabricated data.
**Evidence labels:** ✅ verified by test on 2026-12-18 · 📄 claimed on page/docs, not tested · ❌ tested/claimed absent · ⚠️ caveat.

Cross-check anchors used throughout: 2026-12-17 closes GVL **432.00**, GHL **307.20**, NFS **487.90**, RBCL **14,439.00**, index **2,571.24**.

---

## 1. Executive summary

1. **Genuine intraday history exists and is verified — at ChartNepali.** Per-scrip OHLCV bars at 1m–240m (incl. **30m, 1H, 2H**) back to **≈2025-01-01**, unauthenticated, free. That is ~1,900 / ~960 / ~480 bars per scrip for 30m/1H/2H — enough for EMA200 warm-up on all three intraday timeframes. This was the critical unknown; it is resolved technically.
2. **But ChartNepali's (and ShareRocketPro's) Terms prohibit systematic scraping / bulk download / building a dataset or competing product without prior written permission; personal non-commercial use only.** A screener polling ~285 scrips × 5 timeframes is exactly the prohibited pattern as written. **This is a decision for Kim before Phase 2 ingestion:** (a) seek written permission (personal, non-commercial, attributed, low-rate), (b) restrict use to personal/manual chart checks, or (c) use a licensed/open alternative and accept weaker intraday. Technical feasibility ≠ licensed use.
3. **Daily (1D) is well covered free, with adjusted prices available.** Best seed: **zeutonx/NEPSE-Data** (GitHub, fresh to 2026-12-17, adjusted + unadjusted OHLCV, sector, transactions, turnover, indices since 1997). ChartNepali daily is also verified deep (NABIL from 2011) with an adjusted variant. ShareSansar is the upstream both GitHub datasets scrape; its robots.txt permits crawling and its terms page has no automation ban.
4. **Weekly (1W) is never a native feed** — aggregate from adjusted daily (standard; no source verified serving native weekly bars via API).
5. **ShareHub and StockYan are paid, quote-priced, key-gated — stub-only.** No free tier (StockYan offers a test key on request, requiring outreach with company/use-case details). ShareHub is the only claimed source combining daily-from-listing + today's minute candles, but even licensed it has **no historical intraday** — 30m/1H/2H would accumulate forward only.
6. **Merolagani must not be scraped** (terms explicitly ban automated collection for any purpose) despite claiming paid 1/5/15/60m charts (Rs 4,000/yr — excluded by free-only anyway). **Official NEPSE** has no lawful free programmatic route; unofficial clients reverse-engineer its WASM token signing — that is access-control bypass and must not be used.
7. **ShareRocketPro intraday is claimed-only** (1m–1H since 18 Sep 2026, endpoint not located), too short for 2H EMA200; its `/api/market` returned **stale 2026-11-27 data** on 2026-12-18. Its session snapshot (turnover/transactions per scrip) is verified and useful as a cross-check.
8. **Adjustment is a real correctness issue, not a detail.** Unadjusted series show artificial gaps at bonus/rights book-close (e.g. GVL 20% bonus, Dec 2026; ShareSansar's own MAs are visibly computed unadjusted). Golden Gate must compute EMA/RSI on **bonus+right-adjusted** closes and state the cash-dividend choice explicitly.

---

## 2. Source × timeframe coverage matrix

Legend: ✅ verified by test 2026-12-18 · 📄 claimed only · ❌ no · 🔒 paid/credential-gated · ⛔ terms prohibit automated use · ◐ derivable by aggregation from a verified finer series.

| Source | 30m | 1H | 2H | 1D | 1W | Access |
|---|---|---|---|---|---|---|
| **ChartNepali** | ✅ OHLCV since ≈2025-01-01 | ✅ res=60 | ✅ res=120 | ✅ OHLCV, adj optional, to listing | ◐ aggregate daily (API 1W errors) | Free, no auth ⚠️ terms ⛔ systematic use |
| **ShareRocketPro** | 📄 1m–1H since 2026-09-18 | 📄 ~240 bars max | ❌ (max 1H; agg ≈120 bars) | 📄 to listing, adj from 2019; snapshot day ✅ | 📄 built from daily | Free claimed ⚠️ terms ⛔; `/api/market` stale |
| **ShareHub** | 🔒📄 today's minute candles only (Pkg 4) | 🔒📄 today only | 🔒📄 today only | 🔒📄 from listing (Pkg 2) | ◐ from daily | Paid licence + API key + IP allow-list; 401 verified |
| **StockYan** | ❌ no intraday bars claimed | ❌ | ❌ | 🔒📄 adjusted daily | ◐ from daily | Paid quote; test key on request; no public endpoint |
| **zeutonx/NEPSE-Data** (GitHub) | ❌ floorsheet has no timestamps | ❌ | ❌ | ✅ adj+unadj, sector, txns, to 2026-12-17 | ◐ resample daily | Free files; no licence ⚠️ |
| **SamirWagle/Nepse-All-Scraper** (GitHub) | ❌ floorsheet no timestamps | ❌ | ❌ | ✅ OHLC(`ltp`)+qty+turnover, 365 syms, to 2026-12-17 | ◐ resample daily | Free files; no licence ⚠️ |
| **nayanj/NPdata** (GitHub) | ❌ | ❌ | ❌ | ❌ stale 2016, no dataset | ❌ | Dead |
| **ShareSansar** | ❌ free (SS Pro 📄 paid, interval unstated) | ❌ free | ❌ | ✅ free pages, 2026-12-17 verified; depth 📄 to 1995 | ◐ from daily | Free; robots permits; HTML only |
| **Merolagani** | ⛔ paid 📄 1/5/15/60m UI only | ⛔ paid 📄 60m | ❌ | ✅ view-only; automation ⛔ banned | ◐ in principle, ⛔ | Reference-only |
| **nepalstock.com** (official) | ❌ | ❌ | ❌ | 📄 view-only; history claimed 365-day clamp | ◐ viewed data only | Licensed API paid/institutional 🔒 |

**Reading the matrix honestly:** the only ✅ intraday column in the whole table is ChartNepali, and it carries the terms caveat. Every other intraday cell is claimed, paid, today-only, too short, or absent. There is no second verified intraday source to fail over to today.

---

## 3. Per-source findings

### 3.1 ChartNepali — https://www.chartnepali.com/chart
*Probed 2026-12-18 ~07:13–07:20 NPT, ~20 polite requests, no auth, no 429.*

- **Endpoints tested ✅:** `GET /api/udf/config` (supported_resolutions `10S…240,1D,2D,3D,1W…12M`); `GET /api/udf/symbols?symbol=GVL` (description "Green Ventures Limited", `sector:"Hydro Power"`, `session:"1100-1500:…23456"`, `timezone:"Asia/Kathmandu"`, `has_intraday:true`, `has_weekly_and_monthly:false`, `data_status:"delayed_streaming"`); `GET /api/udf/search?query=…` (**capped at 100 results** — full symbol-list endpoint not found; prior 285-equity scan used another route, still a gap); `GET /api/udf/history?symbol=&resolution=&from=&to=` → fields exactly `{s,t,o,h,l,c,v}`.
- **Fields:** full OHLC + share volume per scrip. **No turnover, no transactions** per scrip. For the index, `v` is turnover in Rs (2026-12-17: `v=2,697,717,337` = Rs 2.70 arba ✓). Sector/company name available per symbol via `/symbols`.
- **Daily depth ✅:** GVL 1,077 bars from 2022-04-19; NABIL 3,553 bars from 2011-05-15; NFS 1,611 bars from 2012-07-01 (sparse early). 2026-12-17 closes present Fri morning and match anchors (GVL o436.1 h438.9 l430 **c432.00** v55,505). Page claims 25+ years / index from 1997 📄.
- **Intraday ✅ (critical):** GVL, 2026-12-10→17 (6 sessions): 1m 838 bars (sparse, no-trade minutes absent), 5m 276, 15m 96 (16/day), **30m 48 (8/day, starts 11:00–14:30)**, **60m 24 (4/day)**, **120m 12 (2/day, 11:00+13:00)**, 240m 6 (= daily bar). Volumes/closes aggregate consistently to the daily bar. Depth probes: 30m `ok` for 2025-01 (first bar 2025-01-01 11:00 NPT), 2025-02/06, 2026-01/09; `no_data` for 2024-06/09/12 ⇒ **intraday starts ≈2025-01-01** (exact first day unverified; uniformity across illiquid scrips unverified — only GVL depth-tested).
- **Weekly:** `resolution=1W/W/1M` → HTTP 200 `{"s":"error","errmsg":"Unsupported resolution"}` despite config listing them. Aggregate weekly from daily client-side. Always check the `s` field — errors are 200+JSON.
- **Adjustment ✅:** default series **unadjusted**; `&adj=1&cav=4` returns adjusted (GVL first close 298.2 → 225.91; latest close identical). Adjusted intraday not tested — must test before relying on it (bonus/rights events inside the intraday window will distort unadjusted EMA).
- **Quirks:** daily `from`/`to` don't reliably bound responses (`countback` ignored) — filter by `t` client-side; intraday windows bounded correctly. Daily timestamps are midnight UTC (date markers). Session string says Sun–Thu (`23456`) — **conflicts with the Mon–Fri assumption in current schedules; verify the actual NEPSE trading calendar before hardcoding session boundaries.**
- **Auth/cost:** none for UDF endpoints; 0 NPR claimed 📄; account exists for layouts/alerts, not needed.
- **Rate limits:** no headers observed; Cloudflare-fronted, `Cache-Control: public, max-age=30, s-maxage=300`; ~0.7–2.1s responses, all 200. Actual limits unknown — do not assume bulk tolerance.
- **Terms ⚠️:** `/terms` — personal, non-commercial licence; prohibits *"scrape, crawl, harvest, bulk-download or systematically copy the Service or its data, or use it to build or train a competing product, dataset or model, except with our prior written permission"*; no resell/redistribute; no bots except search crawlers. **Systematic screener ingestion breaches this as written.**
- **Reliability:** excellent in probe; data matched anchors exactly.

### 3.2 ShareRocketPro — https://www.sharerocketpro.com/chart
- **Claimed 📄:** free, no login; per-scrip + index charts 1m–monthly; **intraday 1m–1H "recorded from the live feed since 18 Sep 2026, never back-filled"** (homepage says 15m since 22 Sep — inconsistency); daily from open `nepal-market-data` dataset (MIT), most scrips from 2011, index 1997; **adjusted for bonus/rights from 2019** via exchange previous close, earlier as-traded; weekly/monthly built from daily.
- **Verified ✅:** SSR session snapshot embeds **350 scrip objects** with turnover + transactions ChartNepali lacks — GVL `{p:432, o:436.1, h:438.9, l:430, pc:439, v:55505, t:24013211.2, tx:359, avg:432.63}`; summary turnover 2,697,717,337, index close 2571.24, Thu 17 Dec 2026 ✓. ⚠️ GVL sector shown `"investment"` vs ChartNepali "Hydro Power" — sector data-quality issue.
- **Verified ⚠️:** public JS references `GET /api/market` and `/api/market/pulse`; both 200 but returned **stale data** (`asOf 2026-11-27`, NEPSE 2627.28, status OPEN) contradicting the Dec-17 SSR snapshot. Do not build on `/api/market` until re-verified.
- **Unverified:** candle-history endpoint not located in initial JS chunks (lazy-loaded; CSP allows `api.sharerocketpro.com` but no URL appeared; no guessing/brute-force done). Intraday/daily history API therefore claimed-only.
- **EMA200 feasibility (inference):** 18 Sep–17 Dec 2026 ≈ 60 sessions ⇒ 30m ≈480 bars ✓, 1H ≈240 (thin), 2H not offered (agg ≈120 ✗).
- **Terms ⚠️:** personal non-commercial; §11.7 bans scrape/harvest/crawl/cache/bulk-download except as expressly permitted; no competing product/dataset without written agreement. Practice-market data is simulated — never mix with Real source.
- **Verdict:** snapshot cross-check only today; intraday fallback only if endpoint is found *and* terms/permission resolved; the MIT `nepal-market-data` dataset it cites deserves its own probe as a possibly-licensed daily source.

### 3.3 ShareHub — https://sharehubnepal.com/data/api/v1/nepse-data
- **Docs 📄** (https://sharehubnepal.com/data/nepse-data-documentation/): 4 packages. Pkg 1 Essential: live snapshot, live prices, sectors, companies. Pkg 2 Professional: index daily charts, stock table OHLCV+fundamentals, **daily OHLCV price history "from listing"** (paged From/To ≤500; graph/candle variants degrade to **monthly points at `time=ALL`**), dividends, ratios, holidays. Pkg 3 Complete: floorsheet (≤2000/page, cursor), brokers. Pkg 4 Broker System: live feed + depth, **today's minute candles** (index + stock), technical screener (~80 EOD readings, SMA not EMA). Live refresh ~20s claimed. **No historical intraday claimed anywhere.** Adjustment: adjusted change-summary/movers (`IsAdjusted`) claimed; whether price-history OHLCV itself is adjusted **not stated**.
- **Verified ✅:** base path 404; `/market`, `/stock-prices?symbol=GVL`, `/price-history/GVL?time=1M`, `/live/daily-graph/company/candle/GVL` all **401** with clean JSON: *"Send your API key as 'X-Api-Key: <key>', or sign in and send the access token as 'Authorization: Bearer <token>'."* No rate-limit headers on 401s; ~1.0–1.6s. No data values obtained; anchor cross-check impossible via API (website ticker did show 2571.24 on 2026-12-18 — website evidence only).
- **Auth/cost:** **no free tier, no public price** — "Ask for pricing" / info@sharehubnepal.com; organisation login + licence + **server IP allow-list**; token 30 min / refresh 30 days or `X-Api-Key`; per-licence per-minute/day limits (numbers unpublished), 429 + `Retry-After`. Card requirement unstated — quote process. **Free-only ⇒ stop-and-report; stub-only.**
- **Terms:** public ToU: informational only, IP owned by Share Hub Pvt Ltd, subscriptions non-refundable; redistribution governed by non-public licence.
- **Verdict:** best-documented stub (full endpoint catalogue public). Even if licensed: daily depth yes (Pkg 2, confirm adjustment), intraday today-only (Pkg 4) ⇒ 30m/1H/2H EMA200 would need months of forward accumulation.

### 3.4 StockYan — https://stockyan.com/enterprise/nepse-api/
- **Claimed 📄:** live prices/stream, index/sectors/breadth, floorsheet (time, price, qty, brokers), broker activity, **daily OHLCV adjusted for bonus+rights** (depth "tell us the range you need"), company data, dividends, signals (RSI/MACD/MA/scanner). **No intraday OHLC candles claimed.** Lower plans delayed/EOD.
- **Verified ✅:** marketing page 200 (0.79s, Last-Modified 2026-12-13, maintained). **No public base URL or endpoint catalogue** — sample uses `{BASE_URL}/stocks/NABIL` + Bearer key, field `ltp`; "Full documentation comes with your key." No endpoint testable; none guessed.
- **Auth/cost:** explicitly **not free for business use**; test key possible on request (WhatsApp/email with company + use case — a sign-up-equivalent step, not taken); price by quote; limits by plan, unpublished. ⚠️ Consumer app pricing (Free / Pro Rs 2,499/3mo / Max Rs 11,499/yr) is **not** API access.
- **Terms:** no reproduce/redistribute/resell/commercial exploit without written permission; public display only on display plans.
- **Verdict:** stub-only, weakest stub (interface-only). Adjusted-daily claim is attractive for 1D/1W correctness if ever licensed; no intraday path.

### 3.5 zeutonx/NEPSE-Data (GitHub) — best daily seed
- **Health ✅:** created 2026-11-14, daily commits, last push **2026-12-17**; 1 star; ~43 MB; **no licence** (API `license:null`, no LICENSE). Kaggle mirror licence unchecked.
- **Provides ✅:** scraper + bundled dataset. 659 by-company CSVs across 17 sector folders (incl. 224 Promoter, 85 Debentures, 59 Mutual Fund — equity universe is smaller; filter by sector/instrument type). Upstream: ShareSansar endpoints (`/company-list`, `/today-share-price`, `POST /ajaxtodayshareprice`, `POST /company-price-history`, floorsheet/dividend/rightshare…), NRB forex. Polite client: robots check, 2s delay, backoff; tests exist.
- **Fields ✅ (31):** `date,symbol,company_name,sector,open,high,low,close,pct_change,volume,turnover,adj_open,adj_high,adj_low,adj_close,adjustments,confidence,ltp,close_ltp,…,vwap,prev_close,transactions,…week52_high/low`. Sample ADBL: 2010-09-02 → **2026-12-17**, last row matches SamirWagle exactly (same upstream). Index file 6,754 rows **1997-07-20 → 2026-12-17**, close **2,571.24 ✓** (pct −0.28 vs −0.29 elsewhere — rounding).
- **Adjustment ✅:** bonus `P/(1+b/100)`, right `(P+r·S)/(1+r)`, cash only opt-in (`--adjust-cash`) ⇒ default = bonus+right adjusted, **not cash**. ⚠️ Recent appended rows (Dec 2026) have **blank `adj_*`** — coalesce `adj_close→close`, re-verify around book closures.
- **Intraday ❌:** floorsheet (15 days, gz) has **no trade times** (`trade_seq` order only) — honest 30m/1H/2H bars cannot be built.
- **Quality flags:** earliest ADBL row impossible (close 255 > high 193, 2010); duplicate dates exist (NABIL 2012-10-01); needs OHLC sanity + dedupe, esp. pre-2015.
- **Licensing ⚠️:** no licence for code/data; underlying data is ShareSansar's — repo cannot license it. Personal/research scope defensible; do not republish.
- **Verdict:** **primary HistoricalDatasetAdapter seed for 1D/1W** (consume committed per-symbol CSVs; don't run its scraper). Risks: 1-month-old single maintainer, no licence, aggregator-not-exchange upstream.

### 3.6 SamirWagle/Nepse-All-Scraper (GitHub) — daily cross-check
- **Health ✅:** created 2026-02-15, daily-scrape commits, last push **2026-12-17**; 11 stars/9 forks; ~612 MB; **no licence** ("Educational" badge is not an OSS licence).
- **Provides ✅:** scraper + dataset; **365 symbol dirs**, `prices.csv` header `date,open,high,low,ltp,percent_change,qty,turnover` (close named `ltp`; no transactions/sector/adjusted). Sample ADBL 3,712 rows 2010-09-02 → **2026-12-17** ✓. Public no-auth status JSON verified: `365 symbols · 2026-12-17, coverage 100%`. Upstream ShareSansar (prices/indices) + Merolagani (floorsheet — note Merolagani terms ban this; their problem, but don't copy the method). Dividends/rights stored separately; **unadjusted only**.
- **Quality flags:** 5 duplicate dates in ADBL sample, mixed sort order — sort + dedupe mandatory. Floorsheet 194 files, no timestamps ⇒ no intraday.
- **Verdict:** secondary/cross-check daily seed + endpoint-discovery reference. Consume per-symbol raw files, never clone 612 MB; never run its 2–4h full-history scrape.

### 3.7 nayanj/NPdata (GitHub) — dead
- R package, created 2015, **last push 2016-01-03**, GPL-3 in DESCRIPTION (code only), **no bundled dataset**, endpoints are the pre-2016 nepalstock.com.np HTTP forms (daily had no open price). **Stale-unusable; historical interest only.** Do not build an adapter on it.

### 3.8 ShareSansar — https://www.sharesansar.com/
- **Verified ✅:** `/` 200 (sub-indices "As of 2026-12-17"); `/live-trading` 200 contains **2,571.24** and GVL **432.00** (columns Symbol/LTP/change/Open/High/Low/Volume/Prev.Close); `/company/gvl` 200 (sector Hydropower, listed shares, dividend 20% bonus + 1.0526% cash FY2082/83, book close 2026-12-15, pivot + MA5/20/180). `robots.txt`: `Disallow:` empty — **crawling permitted**. Terms page is a disclaimer only; **no automation/scraping clause found** (keyword-checked). Data "provided by a third party", not necessarily real-time/accurate.
- **Claimed 📄:** per-scrip price history depth to **1995-07-20, 653 symbols** (third-party HF dataset, 2026-12-17; raw series **not corporate-action adjusted**). Depth/fields of history not directly verified (JS-loaded; the two GitHub datasets above are the practical evidence its history endpoints work and reach 2010+ per scrip).
- **Intraday:** free = live LTP board only. SS Pro claims live charts; intervals unstated; historically **Rs 3,500/yr** (2018–2021 sources), current price behind registration, unverified — excluded free-only regardless.
- **⚠️ Adjustment caution ✅:** GVL MA5 479.98 / MA20 530.34 vs price 432 after 20% bonus — site MAs are unadjusted. Never import site indicators.
- **Verdict: usable free with politeness limits** for daily EOD (HTML parsing, no API; heavy pages ~875 KB; cache hard, attribute, personal/non-commercial, re-check terms — silence ≠ licence). It is also the de-facto upstream for both GitHub seeds, so "fallback" independence is limited.

### 3.9 Merolagani — https://merolagani.com/ ⛔ reference-only
- **Verified ✅:** `/CompanyDetail.aspx?symbol=GVL` 200 with 432.00 / 2026/12/17, sector, listed shares; price-history tab exists (ASP.NET postback, depth unverified); no robots.txt (404 page). Slowest source (2.7–4.2s).
- **Claimed 📄/✅ pricing page read 2026-12-18:** Data Analytics **Rs 4,000/yr, Rs 2,500/6mo** incl. **"1/5/15/60 Minute Real-Time Live Data"** charting — genuine intraday exists in Nepal, behind this paywall, UI-only, no export/API. Excluded free-only.
- **Terms ⛔ decisive:** *"users are strictly prohibited from employing any automated data collection methods, including scripts, APIs, screen scraping, data mining, robots… regardless of intended purposes."* **Do not build any adapter/scraper against Merolagani.** Manual cross-checks only.

### 3.10 Official NEPSE — https://www.nepalstock.com/
- **Verified ✅:** Angular SPA shell; Dec-17 values not in public HTML (JS/internal API); no robots.txt. No internal endpoints probed.
- **Claimed 📄:** free website board/floorsheet/depth/indices/disclosures; history endpoints **clamp to rolling 365 days**; floorsheet current-session only (tick history cannot be backfilled); EOD fields OHLC/prev-close/VWAP/volume/turnover/trades/mktcap/52w. No free intraday bars.
- **Licensing 📄:** official API = paid licence, application + fee + refundable deposit + Data Access Agreement, institutional/broker/vendor oriented; individuals usually cannot get a direct licence; exact fees unverified. Unofficial libraries reverse-engineer WASM token obfuscation/payload signing — **access-control bypass, must not be used**.
- **Verdict: reference-only / stub** ("manual verification only; licensed API paid/institutional"). Authoritative for spot-checking closes, notices, corporate actions by eye.

---

## 4. Recommended adapters

| Need | Primary | Fallback / cross-check | Notes |
|---|---|---|---|
| **1D history + ongoing** | `HistoricalDatasetAdapter` seeded from **zeutonx/NEPSE-Data** committed CSVs (adjusted+unadjusted, sector, transactions) | ChartNepali daily `adj=1` (terms-gated, see below); SamirWagle CSVs; ShareSansar polite daily board for same-day close | Filter universe to equities (exclude promoter/debentures/mutual funds unless Kim wants them). Coalesce blank recent `adj_*`. Dedupe + OHLC sanity checks. |
| **1W** | Aggregate adjusted 1D in-engine (NEPSE trading calendar) | — | No native weekly feed verified anywhere. Weekly EMA200 needs ~200 weeks ≈ 4 years — daily depth (2010+) covers it. |
| **30m / 1H / 2H history** | **ChartNepali UDF** — only verified source, depth ≈2025-01-01, EMA200-feasible | ShareRocketPro claimed 1m–1H since 2026-09-18 (endpoint unverified, 2H insufficient) | ⚠️ **Both terms-prohibit systematic use.** Permission decision required before ingestion (see §5). Test `adj=1` on intraday first. |
| **Intraday going forward** | Same as above + self-accumulation store from deployment (never overwrite history; provenance per candle) | Live snapshot polling (ShareSansar board / SRP snapshot) to build own bars — terms/politeness review needed; heavy pages | Floorsheet has no timestamps anywhere free — cannot reconstruct bars from it. |
| **Session snapshot (turnover/txns/breadth)** | ShareRocketPro SSR snapshot ✅ (350 scrips, turnover+txns) | ShareSansar live board ✅ | SRP `/api/market` stale — use SSR snapshot or re-verify; watch sector misclassification. |
| **Company/sector metadata** | zeutonx CSVs (sector in-file) + ChartNepali `/symbols` | ShareSansar company pages | Reconcile sector taxonomies; SRP sector unreliable (GVL case). |
| **Corporate actions** | zeutonx `adjustments` + dividend/right files (SamirWagle) | ShareSansar announcements; official NEPSE notices (manual) | Adjustment policy: bonus+right adjusted, cash not adjusted (state it in UI). |
| **Paid stubs (document, don't activate)** | `ShareHubAdapter` (fully specifiable from public docs; Pkg2 daily + Pkg4 today-minute) | `StockYanAdapter` (interface-only; adjusted daily claim) | Activation = Kim decision + payment/credentials; free-only rule currently forbids. |
| **Never** | Merolagani scraping ⛔ · NEPSE token-bypass clients ⛔ · NPdata (dead) · generic ticker APIs resolving NEPSE symbols to foreign instruments (documented GVL/GHL mismatch) | | |

Adapter registry per MASTER_PROMPT §3 maps to: `HistoricalDatasetAdapter` (zeutonx seed), `ChartNepaliAdapter` (intraday+daily, permission-gated), `ShareSansarAdapter` (polite daily), `ShareRocketAdapter` (snapshot), `ShareHubAdapter`/`StockYanAdapter`/`NepseOfficialAdapter` (stubs), `MerolaganiAdapter` (**do not implement** — terms).

---

## 5. Honest gaps and decisions

**Data-blocked / missing today**
1. **Licensed intraday:** verified intraday (ChartNepali) and claimed intraday (ShareRocketPro) both sit under terms banning systematic dataset-building without written permission. Until Kim decides (seek permission / personal-manual only / paid licence / accept no-intraday), Phase 2 intraday ingestion is **terms-blocked, not technically blocked**. Daily-only Golden Gate (1D+1W) can proceed on zeutonx+ShareSansar evidence today.
2. **Full symbol universe list:** ChartNepali search caps at 100; no full-list endpoint found. Universe must come from zeutonx sector folders / ShareSansar company list, reconciled (365 vs 350/351 vs 285-equity counts differ by instrument inclusion — define "eligible" explicitly).
3. **Turnover/transactions intraday:** ChartNepali UDF has neither; only daily snapshot sources have them. Intraday volume = share volume only.
4. **Adjusted intraday:** untested (`adj=1` verified on daily only). Bonus/rights events since 2025-01-01 will create false EMA breaks if intraday is unadjusted — test + handle (adjust in-engine from corporate-action list if needed).
5. **Intraday depth uniformity:** only GVL depth-tested. Illiquid scrips may have sparse/missing 30m bars; EMA200 eligibility must be per-scrip/per-timeframe with honest "insufficient history" states (MASTER_PROMPT §9 safeguard).
6. **Trading calendar:** ChartNepali session string (Sun–Thu) vs Mon–Fri assumption in current schedules conflict. Verify actual NEPSE session days/hours/holidays before aggregation boundaries and cron timing. Session 11:00–15:00 NPT is evidenced by bar starts.
7. **Licence vacuum on GitHub seeds:** neither active repo licenses code or data; underlying ShareSansar data rights unestablished. Personal, non-commercial, attributed use is the defensible scope; no redistribution.
8. **Single-maintainer risk:** zeutonx is 1 month old; SamirWagle 612 MB/no licence; ShareRocketPro API already showed stale data. Cache everything ingested with provenance; never depend on live fetch at screen time.
9. **Pre-2019 adjustment:** ShareRocketPro claims adjustment only from 2019; zeutonx adjustments reach 2010 in sample. Long weekly EMA200 will mix regimes — document per-series adjustment provenance, never silently mix (MASTER_PROMPT §25.6).

**Must be collected from deployment onward**
- Intraday bars as they close (30m/1H/2H + constituents if 1m/5m retained), with source, fetch time, completeness flag — so coverage only grows and survives source loss.
- Daily snapshot (turnover/transactions/breadth) each session; corporate-action announcements as they appear (for adjustment + invalidation of stale indicators).
- Sync log per run: source, symbols ok/missing, bars added, errors, latency (feeds §20 health page).

**Decisions for Kim (before/at Phase 2)**
1. ChartNepali/ShareRocketPro permission: ask, limit, or go daily-only? (Recommended: ask — personal, non-commercial, attributed, throttled; meanwhile build 1D/1W.)
2. Universe: equities only, or include mutual funds/debentures/promoter shares?
3. Cash dividends in adjustment: exclude (zeutonx default, standard for price EMA) — confirm.
4. Liquidity/price floors for screening (turnover/volume minimums) — affects how many scrips can honestly carry intraday EMA200.

---

## 6. Implementation plan notes — Muse fullstack space (no Laravel repo)

There is **no Laravel/MySQL repo in this workspace** (MASTER_PROMPT §2 assumption does not hold). Existing project = **NEPSE Chart space** (daily EMA 20/50/100/200 golden-gate screener button added 2026-12-18) + Forex/VPS spaces. Build Golden Gate as a **Muse fullstack space** (server actions + app DB + scheduled refresh triggers), reusing NEPSE Chart's verified data approach; do not create duplicate company/market tables inside the new space beyond its own candle/indicator store.

**Data layer (Phase 2)**
- Tables: `symbols` (symbol, name, sector, instrument_type, listed_shares, status), `candles` (symbol, timeframe, open_time NPT, o/h/l/c, volume, turnover?, transactions?, adjustment_type, source, fetched_at, complete flag; unique symbol+timeframe+open_time+adjustment), `corporate_actions`, `sync_logs`, `indicator_snapshots` (per symbol/timeframe: EMA20/50/100/200, RSI14, deviations, slopes, computed_at, bars_used), `setups/scores`, `watchlist`, `alerts`, `backtests` (later phases).
- Ingestion actions: `seedDailyHistory` (zeutonx per-symbol CSVs, equities filter, dedupe/sanity, coalesce adj), `refreshDaily` (ShareSansar board and/or dataset delta + snapshot), `backfillIntraday` + `refreshIntraday` (ChartNepali UDF **only after permission decision**; throttled, cached, incremental — fetch only new bars per scrip/timeframe; respect cache headers), `aggregateWeekly`, stub adapters behind config flags with credential env vars (never in page source).
- Scheduling: space refresh triggers — intraday collection during session (e.g. every 30m 11:00–15:00 NPT on trading days, after calendar verification), daily after close (~15:45 NPT, matching existing NEPSE Chart cadence), weekly after last session. All Asia/Kathmandu; holiday-aware (no assumed sessions).
- Provenance everywhere: every candle/indicator carries source + adjustment + trade date; UI shows coverage matrix (§20) from actual stored counts, never claimed coverage.

**Indicator/screener engine (Phases 3–6)** — deterministic server-side code only (no AI numerics, §25.15):
- EMA 20/50/100/200 (α=2/(n+1), SMA-seeded, ≥200 bars before EMA200 is "fully initialized", else provisional/suppressed), RSI14 Wilder, per timeframe 30m/1H/2H/1D/1W; incremental update on new closed candles; incomplete candle excluded by default, optional provisional preview labelled.
- Proximity (default 2%, configurable 0.25–5%), alignment/compression/clustering, confluence, transparent 0–100 score (25/25/20/10/10/10) with per-component explanation, setup detector (7 setups, Watching/Developing/Triggered/Invalidated/Expired), risk levels from structure (not nearest-EMA-as-stop).
- Data-quality safeguard: missing/stale/insufficient ⇒ unverified, score suppressed, excluded from confirmed rankings.

**UI (Phase 7)** — dashboard, screener table (sortable/filterable/searchable, CSV export), stock page (multi-TF chart + EMA overlays + RSI panel + indicator matrix + grounded interpretation), opportunities, watchlist/alerts, backtesting, data-sources/health, settings. Dark/light, mobile-readable, dated figures, "information only, not investment advice".

**Testing (Phase 10 / §23):** EMA/RSI reference vectors, aggregation boundaries (30m 8/day, 1H 4/day, 2H 2/day, weekly from daily), partial-candle exclusion, dedupe/missing/stale handling, adjustment-gap cases (GVL Dec 2026 bonus as fixture), anchor closes (2026-12-17 values above) as regression fixtures.

**Sequencing recommendation:** Phase 2a daily/weekly pipeline + indicator engine on zeutonx seed (unblocked today) → screener UI for 1D/1W → intraday ingestion switched on only when the ChartNepali permission decision lands (schema/actions built ready, feature-flagged, coverage shown honestly as missing until then).

---
*Probe evidence: four parallel probe reports, 2026-12-18 (ChartNepali+ShareRocketPro; ShareHub+StockYan; GitHub ×3; ShareSansar+Merolagani+NEPSE). Small polite requests only; no sign-up/payment; no datasets bulk-downloaded.*
