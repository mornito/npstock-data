MASTER BUILD PROMPT: GOLDEN GATE STRATEGY

NEPSE Multi-Timeframe EMA, RSI & Technical Opportunity Screener

1. ROLE AND OBJECTIVE

Act as a senior quantitative developer, financial-market data engineer, technical-analysis specialist, and full-stack application architect.

Your assignment is to build a production-quality NEPSE stock screener named:

GOLDEN GATE STRATEGY

The application must scan all eligible NEPSE-listed stocks, identify stocks trading close to important exponential moving averages (EMA), evaluate their momentum using RSI, analyze multiple timeframes, and rank potential buying opportunities.

This is not simply an indicator dashboard.

It is a technical-analysis decision-support system that should answer:

1. Which NEPSE stocks are currently trading near EMA 20, 50, 100 or 200?
2. On which timeframe are they approaching these EMAs?
3. Is the price approaching from above or below?
4. Is the EMA acting as potential support or resistance?
5. Is the stock showing bullish or bearish momentum?
6. Are multiple timeframes confirming the same setup?
7. Is the stock accumulating, consolidating, recovering, breaking out or breaking down?
8. Which stocks deserve attention for a possible buy?
9. What price level would invalidate the technical setup?
10. Which stocks have the strongest overall technical conditions?

The application must prioritize data accuracy, meaningful screening, transparent calculations and actionable presentation.

Do not manufacture trading signals or claim guaranteed returns.

---

2. EXISTING PROJECT AND TECHNOLOGY

First inspect the existing project repository before making architectural decisions.

Preferred technology:

- Backend: Laravel 12
- Language: PHP 8.2+
- Database: MySQL
- Frontend: Existing project frontend; use modern responsive components.
- Charts: Lightweight Charts or an equivalent professional financial charting library.
- Background processing: Laravel Queue and Scheduler.
- API: Laravel REST API.
- Deployment: Compatible with shared hosting where possible, with the ability to move intensive workers to a VPS.

Existing NEPSE project infrastructure may already contain:

- Companies and stock symbols.
- Market data.
- Daily prices.
- Historical price records.
- Corporate actions.
- Data sources.
- Synchronization jobs.
- Import logs.

Reuse existing infrastructure wherever possible.

Do not create duplicate company tables, market tables, authentication systems or existing modules.

Build Golden Gate Strategy as an independent module integrated with the existing application.

If a different architecture is already established in the repository, inspect it and preserve working functionality.

---

3. DATA SOURCE DISCOVERY AND INTEGRATION

You are responsible for finding, testing and integrating suitable NEPSE data sources.

Do not ask me to find APIs or manually provide market datasets.

Investigate the following sources:

Primary API candidates

1. ShareHub NEPSE API:
   https://sharehubnepal.com/data/api/v1/nepse-data
2. StockYan:
   https://stockyan.com/enterprise/nepse-api/
3. ShareRocketPro:
   https://www.sharerocketpro.com/chart

Historical and open-source sources

4. NEPSE All Scraper:
   https://github.com/SamirWagle/Nepse-All-Scraper
5. NEPSE-Data:
   https://github.com/zeutonx/NEPSE-Data
6. NPdata:
   https://github.com/nayanj/NPdata
7. ShareSansar:
   https://www.sharesansar.com/
8. Merolagani:
   https://merolagani.com/
9. NEPSE:
   https://www.nepalstock.com/

These are candidates, not guaranteed working integrations. Verify current endpoints, authentication requirements, licensing, coverage, rate limits and actual response structures.

Required data

For every eligible stock:

- Symbol.
- Company name.
- Sector.
- Trading date and time.
- Open.
- High.
- Low.
- Close.
- Last traded price where available.
- Volume.
- Turnover.
- Number of transactions where available.
- Previous close.
- Corporate-action information.

Critical intraday requirement

The application must support:

- 30-minute candles.
- 1-hour candles.
- 2-hour candles.
- Daily candles.
- Weekly candles.

Find a source offering genuine intraday OHLCV data.

If the source provides one-minute or five-minute candles, aggregate them into the requested intervals.

Do not derive intraday candles from daily prices.

If historical intraday data is unavailable, begin collecting and storing genuine intraday candles from the deployment date onward.

Show the actual historical coverage for every interval.

Data architecture

Implement independent data adapters:

- NepseOfficialAdapter
- ShareHubAdapter
- StockYanAdapter
- ShareRocketAdapter
- ShareSansarAdapter
- MerolaganiAdapter
- HistoricalDatasetAdapter

Use an adapter registry and configurable source priorities.

Requirements:

- Automatic primary-source selection.
- Secondary-source fallback.
- Request throttling.
- Retry mechanisms.
- Response validation.
- Duplicate prevention.
- Missing-data detection.
- Source attribution.
- Data freshness monitoring.
- Historical backfilling.
- API credential management through environment variables.
- Complete synchronization logs.

Never assume two sources contain equivalent adjusted or unadjusted prices.

Maintain data provenance for each imported candle.

Do not scrape aggressively or bypass authentication, access controls or provider restrictions.

---

4. MARKET DATA ENGINE

Create a centralized OHLCV engine.

It must:

1. Download available historical daily data.
2. Import genuine intraday data.
3. Normalize all timestamps to Nepal Standard Time (Asia/Kathmandu).
4. Store original timestamps and source information.
5. Construct missing timeframes through valid candle aggregation.
6. Detect missing candles and duplicate records.
7. Identify incomplete candles.
8. Recalculate indicators when historical records are corrected.
9. Handle trading holidays and exchange sessions.
10. Identify inactive and suspended stocks.

Use completed candles for default screening.

An optional live-preview mode may display incomplete candles, but must clearly label their indicators as provisional.

Candle aggregation

Build correct 30m, 1H and 2H candles using exchange-session boundaries.

For aggregated candles:

- Open = first constituent candle's open.
- High = maximum high.
- Low = minimum low.
- Close = last constituent candle's close.
- Volume = sum of constituent volumes.
- Turnover = sum of constituent turnover.

Do not include incomplete intervals in closed-candle screening.

Build weekly candles from daily data using the actual NEPSE trading calendar.

---

5. MULTI-TIMEFRAME EMA ENGINE

Calculate the following indicators independently for every stock:

Indicator| Period
EMA| 20
EMA| 50
EMA| 100
EMA| 200

Calculate these across all five timeframes:

- 30m
- 1H
- 2H
- 1D
- 1W

Total: 20 EMA values per stock.

Use standard EMA calculations:

EMA = Current Close × α + Previous EMA × (1 − α)

Where:

α = 2 / (Period + 1)

Use consistent initialization, sufficient warm-up history and deterministic calculations.

At least 200 valid historical candles should be available before treating EMA200 as fully initialized.

EMA proximity calculation

For each EMA:

Deviation (%) = ((Close − EMA) / EMA) × 100

Store:

- Current price.
- EMA value.
- Absolute deviation.
- Signed deviation.
- Percentage deviation.
- Distance in currency units.
- EMA slope.
- Price position relative to EMA.

Default proximity thresholds

Distance| Classification
0–0.50%| Extremely close
0.50–1.00%| Very close
1.00–1.50%| Close
1.50–2.00%| Within range
Above 2.00%| Outside range

The default screening threshold must be 2%.

Allow dynamic user configuration from 0.25% to 5%.

Do not hardcode the threshold.

EMA proximity categories

Identify the following setups:

1. Price near EMA20.
2. Price near EMA50.
3. Price near EMA100.
4. Price near EMA200.
5. Price near multiple EMAs.
6. Price above EMA and approaching downward.
7. Price below EMA and approaching upward.
8. Price bouncing upward from EMA.
9. Price breaking above EMA.
10. Price breaking below EMA.
11. Price consolidating around EMA.
12. Price repeatedly testing EMA.

Use recent candle history to distinguish approaching, bouncing, crossing and consolidating.

Do not classify a single candle touching an EMA as a confirmed bounce.

---

6. MULTI-TIMEFRAME RSI ENGINE

Calculate RSI(14) independently for every stock and timeframe.

Timeframes:

- 30m
- 1H
- 2H
- 1D
- 1W

Use Wilder's RSI smoothing method.

Calculate:

- Current RSI.
- Previous candle RSI.
- RSI change.
- RSI direction.
- RSI momentum.
- RSI zone.
- RSI divergence where detectable.

RSI classification

RSI| Interpretation
Below 30| Oversold
30–40| Weak
40–50| Neutral/weak
50–60| Positive
60–70| Strong
Above 70| Overbought

Additional detection:

- RSI crossing above 30.
- RSI crossing above 40.
- RSI crossing above 50.
- RSI crossing above 60.
- RSI crossing below 70.
- RSI crossing below 50.
- Bullish RSI divergence.
- Bearish RSI divergence.
- RSI recovery from oversold territory.
- RSI failure to maintain bullish momentum.

Use configurable RSI periods.

Do not automatically classify an overbought stock as bearish.

---

7. MULTI-TIMEFRAME CONFLUENCE ENGINE

This is one of the most important components.

Analyze EMA and RSI conditions together across all five timeframes.

For every stock, determine:

A. EMA alignment

Bullish alignment:

EMA20 > EMA50 > EMA100 > EMA200

Bearish alignment:

EMA20 < EMA50 < EMA100 < EMA200

Also identify:

- Early bullish alignment.
- Early bearish alignment.
- Mixed alignment.
- EMA compression.
- EMA expansion.
- Bullish crossover.
- Bearish crossover.

B. Timeframe agreement

Identify stocks where:

- 30m and 1H show bullish recovery.
- 1H and 2H show bullish alignment.
- 2H and 1D confirm the same direction.
- 1D and 1W show long-term bullish conditions.
- All five timeframes agree.
- Lower timeframes are bullish while higher timeframes remain bearish.

Distinguish a short-term recovery from a genuine multi-timeframe uptrend.

C. EMA clustering

Detect when two or more EMAs are located close together.

For example:

EMA20 = 425
EMA50 = 428
EMA100 = 431

Identify the cluster and calculate:

- Cluster minimum.
- Cluster maximum.
- Cluster midpoint.
- Percentage width.
- Current price distance.
- Number of EMAs participating.

Classify this as potential dynamic support or resistance depending on price position and trend.

Do not assume every cluster will hold.

D. EMA interaction

Detect:

- Price rejection from EMA.
- EMA support test.
- EMA resistance test.
- EMA crossover.
- Retest after breakout.
- Breakdown and retest.
- Multiple EMA confluence.

---

8. ADDITIONAL TECHNICAL INDICATORS

Include the following optional filters:

Volume analysis

- Volume SMA20.
- Current volume / average volume.
- Relative volume.
- Volume expansion.
- Volume contraction.
- Unusual volume.

Trend

- EMA slope.
- EMA crossover.
- ADX(14), if implemented reliably.
- Higher-high and higher-low structure.
- Lower-high and lower-low structure.

Volatility

- ATR(14).
- ATR percentage.
- Bollinger Bands (20, 2).
- Price volatility classification.

Market structure

- Recent swing highs.
- Recent swing lows.
- Support and resistance.
- Breakout and breakdown.
- Distance from recent resistance.
- Distance from recent support.

Liquidity

- Average daily turnover over 20 sessions.
- Average daily volume.
- Number of trading sessions.
- Minimum liquidity filter.
- Minimum price filter.

All optional indicators must be independently switchable.

---

9. GOLDEN GATE OPPORTUNITY SCORING ENGINE

Develop a transparent scoring engine from 0 to 100.

The purpose is to rank technical opportunities, not to predict guaranteed returns.

Use the following initial weighting:

Component| Weight
EMA proximity and confluence| 25
Multi-timeframe trend alignment| 25
RSI momentum| 20
Volume confirmation| 10
Market structure| 10
Liquidity and data quality| 10
Total| 100

Every component must have a documented scoring formula.

EMA proximity score

Give higher scores when:

- Price is close to a relevant EMA.
- Multiple EMAs converge.
- Higher-timeframe EMA support aligns with lower-timeframe momentum.
- Price approaches an EMA without a confirmed breakdown.

Penalize:

- Price moving away from the EMA.
- Failed support.
- Strong bearish structure.
- Poorly formed or insufficient historical data.

Trend score

Reward:

- Bullish EMA alignment.
- Positive EMA slope.
- Higher highs and higher lows.
- Agreement between daily and weekly trends.

Penalize:

- Bearish alignment.
- Negative slope.
- Persistent lower lows.
- Contradictory higher-timeframe conditions.

RSI score

Reward:

- RSI recovery above 40 or 50.
- Positive momentum.
- Bullish divergence.
- Alignment between intraday and daily RSI.

Penalize:

- RSI deterioration.
- Bearish divergence.
- Weak momentum.

Do not automatically reward an RSI of 70+.

Opportunity classifications

Score| Classification
85–100| Exceptional technical setup
75–84| Strong opportunity
65–74| Developing opportunity
50–64| Watchlist
Below 50| Low priority

Scores must be accompanied by explanations.

For example:

"Score 82/100: Price is 0.45% above daily EMA50, daily RSI is recovering above 50, 2H trend is bullish, and weekly EMA alignment is positive. Intraday volume confirmation is still pending."

Do not display an opportunity as buy-ready solely because it receives a high score.

Data-quality safeguard

If essential data is missing, stale, incomplete or insufficient for indicator calculation:

- Mark the stock as unverified.
- Reduce or suppress the score.
- Explain the missing data.
- Exclude it from confirmed opportunity rankings.

Never give an apparently precise score based on incomplete information.

---

10. BUY SETUP CLASSIFICATION

Create a separate rule-based setup detector.

Identify the following patterns:

Setup 1: EMA20 Bounce

Conditions:

- Price approaches EMA20.
- EMA20 has a positive slope.
- Price shows bullish rejection.
- RSI recovers.
- Volume supports the move.

Setup 2: EMA50 Pullback

Conditions:

- Higher-timeframe trend is bullish.
- Price retraces towards EMA50.
- EMA50 is stable or rising.
- RSI does not show sustained bearish deterioration.
- Bullish price confirmation appears.

Setup 3: EMA100 Support

Conditions:

- Daily or weekly trend remains constructive.
- Price approaches EMA100.
- EMA100 is rising or stabilizing.
- RSI begins recovering.
- Price structure suggests potential support.

Setup 4: EMA200 Reversal Watch

Conditions:

- Price approaches EMA200.
- Longer-term price structure is monitored.
- RSI shows recovery or bullish divergence.
- Price reclaims the EMA or shows a confirmed bullish rejection.

Setup 5: Multi-EMA Confluence

Conditions:

- Multiple EMAs converge.
- Price is near the EMA cluster.
- At least one higher timeframe has constructive trend conditions.
- Lower timeframe confirms a bullish reaction.

Setup 6: Multi-Timeframe Bullish Alignment

Conditions:

- Weekly and daily trend are bullish.
- 2H and 1H momentum are positive.
- Price is near a meaningful EMA.
- RSI confirms improving momentum.

Setup 7: Breakout Retest

Conditions:

- Price breaks an important EMA or resistance.
- Price returns to retest the broken level.
- Retest holds.
- Momentum and volume support continuation.

For each setup, show:

- Setup name.
- Stock symbol.
- Current price.
- Relevant EMA.
- EMA deviation.
- Timeframe.
- RSI.
- Trend confirmation.
- Volume confirmation.
- Entry trigger.
- Invalidation level.
- Potential resistance.
- Risk/reward estimate where sufficient data exists.
- Setup confidence and missing confirmations.

Use separate states:

- Watching.
- Developing.
- Triggered.
- Invalidated.
- Expired.

A setup must not be marked Triggered before its defined confirmation conditions are met.

---

11. SCREENER DASHBOARD

Create a professional, modern financial-market dashboard.

Application name:

GOLDEN GATE STRATEGY

Main navigation

1. Dashboard
2. Live Screener
3. EMA Scanner
4. RSI Scanner
5. Multi-Timeframe Analysis
6. Golden Opportunities
7. Watchlist
8. Stock Analysis
9. Historical Signals
10. Backtesting
11. Data Sources
12. System Health
13. Settings

Dashboard overview

Display:

- Total listed stocks.
- Stocks scanned.
- Stocks near EMA20.
- Stocks near EMA50.
- Stocks near EMA100.
- Stocks near EMA200.
- Stocks near multiple EMAs.
- Bullish opportunities.
- Developing opportunities.
- Strong multi-timeframe setups.
- Stocks with bullish RSI recovery.
- Stocks with bearish warnings.
- Data synchronization status.

Main opportunity table

Create a powerful sortable, searchable and filterable table.

Required columns:

Column| Description
Symbol| NEPSE trading symbol
Company| Company name
LTP| Latest price
Daily Change| Percentage change
EMA20| Daily EMA20
EMA50| Daily EMA50
EMA100| Daily EMA100
EMA200| Daily EMA200
Nearest EMA| Closest EMA
Deviation| Distance in percentage
RSI 30m| 30-minute RSI
RSI 1H| Hourly RSI
RSI 2H| Two-hour RSI
RSI 1D| Daily RSI
RSI 1W| Weekly RSI
Trend| Overall trend
Setup| Detected pattern
Score| Opportunity score
Signal| Current status

Clicking a stock must open its detailed analysis.

Support:

- Sorting.
- Column visibility.
- Search by symbol/company.
- Pagination.
- Export CSV/Excel.
- Saved filters.
- Watchlist.
- Refresh.

---

12. ADVANCED SCREENER FILTERS

Provide configurable filters.

EMA filters

- EMA20.
- EMA50.
- EMA100.
- EMA200.
- Any EMA.
- Multiple EMA proximity.
- EMA deviation minimum/maximum.
- Price above EMA.
- Price below EMA.
- EMA crossover.
- EMA slope.

Timeframe filters

- 30m.
- 1H.
- 2H.
- 1D.
- 1W.
- Any timeframe.
- Multiple timeframe agreement.
- All timeframe agreement.

RSI filters

- RSI below 30.
- RSI 30–40.
- RSI 40–50.
- RSI 50–60.
- RSI 60–70.
- RSI above 70.
- RSI crossing above 50.
- RSI recovery.
- RSI divergence.

Trend filters

- Bullish.
- Bearish.
- Neutral.
- Strong bullish alignment.
- Mixed alignment.
- EMA compression.
- EMA expansion.

Market filters

- Sector.
- Minimum price.
- Minimum turnover.
- Minimum volume.
- Minimum opportunity score.
- Minimum data history.

Allow combinations using AND/OR conditions.

Users should be able to save custom screening strategies.

---

13. DETAILED STOCK ANALYSIS PAGE

Every stock must have a dedicated technical analysis page.

Display:

A. Stock information

- Symbol.
- Company.
- Sector.
- LTP.
- Price change.
- Volume.
- Turnover.
- Last update.

B. Multi-timeframe chart

Allow switching between:

30m | 1H | 2H | 1D | 1W

Overlay:

- EMA20.
- EMA50.
- EMA100.
- EMA200.

Display RSI(14) in a separate chart panel.

Show volume bars.

Allow:

- Candlestick chart.
- Crosshair.
- Zoom.
- Historical navigation.
- Indicator visibility.
- Price and EMA values on hover.

C. Multi-timeframe indicator matrix

Indicator| 30m| 1H| 2H| 1D| 1W
EMA20| | | | | 
EMA50| | | | | 
EMA100| | | | | 
EMA200| | | | | 
RSI14| | | | | 
Trend| | | | | 
Volume| | | | | 
Signal| | | | | 

Show actual values and deviation percentages.

D. Technical interpretation

Generate a structured explanation:

- Short-term trend.
- Medium-term trend.
- Long-term trend.
- EMA support.
- EMA resistance.
- RSI condition.
- Volume condition.
- Important price levels.
- Bullish confirmations.
- Bearish warnings.
- Overall technical assessment.

Keep the interpretation grounded in calculated data.

---

14. GOLDEN GATE OPPORTUNITIES

Create a dedicated page showing the highest-ranked opportunities.

Separate the results into:

1. Near EMA20.
2. Near EMA50.
3. Near EMA100.
4. Near EMA200.
5. Multiple EMA confluence.
6. Daily bullish opportunities.
7. Weekly bullish opportunities.
8. Intraday bullish opportunities.
9. RSI recovery candidates.
10. EMA breakout candidates.
11. Pullback candidates.
12. Potential reversal candidates.

For every result explain:

WHY THIS STOCK IS BEING DISPLAYED.

Example:

NABIL — EMA50 Pullback Watch

- Daily price is 0.65% above EMA50.
- EMA20 is above EMA50.
- 2H RSI is recovering.
- Daily RSI is 54.
- Weekly trend remains bullish.
- Volume confirmation is not yet established.

Assessment: Developing opportunity.

Potential trigger: Bullish confirmation above the recent rejection candle high.

Invalidation: Confirmed breakdown below the defined support structure.

The actual values must always come from the database.

---

15. RISK MANAGEMENT AND BUY DECISION SUPPORT

Do not simply provide buy recommendations.

For every candidate calculate or identify:

- Potential entry zone.
- Technical confirmation level.
- Stop-loss/invalidation level.
- Nearest resistance.
- Potential target zones.
- Risk in percentage.
- Potential reward in percentage.
- Risk/reward ratio.
- ATR-based volatility.
- Liquidity warnings.

Use recent swing lows, relevant EMA levels and market structure to calculate possible invalidation levels.

Never automatically use the nearest EMA as the stop-loss.

A stop-loss should reflect the actual technical structure and the user's configured risk tolerance.

Include configurable minimum risk/reward requirements.

Show the difference between:

- EMA proximity.
- Potential support.
- Confirmed bounce.
- Actual entry trigger.

These are different concepts and must never be conflated.

---

16. HISTORICAL SIGNALS AND BACKTESTING

Implement a historical signal engine.

For each detected setup, store:

- Stock symbol.
- Signal date/time.
- Timeframe.
- EMA values.
- RSI values.
- Price.
- Deviation.
- Opportunity score.
- Setup classification.
- Entry trigger.
- Invalidation level.
- Subsequent price performance.

Backtesting must support:

- Historical EMA proximity.
- RSI conditions.
- Multi-timeframe confirmation.
- Entry rules.
- Exit rules.
- Stop-loss.
- Take-profit.
- Transaction costs.
- Slippage.
- Maximum drawdown.
- Win rate.
- Average return.
- Profit factor.
- Risk/reward.
- Number of trades.

Avoid look-ahead bias.

Only use information that was available at the historical signal timestamp.

Use completed candles for historical signal evaluation.

Account for NEPSE trading costs and market-specific constraints using configurable assumptions.

Clearly distinguish backtested results from live trading performance.

---

17. WATCHLIST AND NOTIFICATION SYSTEM

Allow users to add stocks to a personal watchlist.

Support custom alerts:

- Price enters EMA20 proximity.
- Price enters EMA50 proximity.
- Price enters EMA100 proximity.
- Price enters EMA200 proximity.
- Price crosses an EMA.
- RSI crosses above 50.
- RSI crosses below 50.
- RSI enters oversold territory.
- Multi-timeframe bullish alignment.
- Opportunity score crosses a threshold.
- Setup becomes triggered.
- Setup becomes invalidated.

Notification channels:

- In-app notifications.
- Email, if configured.
- Telegram bot, if configured.

Prevent duplicate notifications for the same event.

Allow users to configure alert cooldown periods.

---

18. DATABASE DESIGN

Design efficient relational tables.

Reuse existing tables wherever possible.

Suggested additional tables:

1. "market_candles"
2. "technical_indicators"
3. "ema_snapshots"
4. "rsi_snapshots"
5. "ema_signals"
6. "opportunity_scores"
7. "detected_setups"
8. "watchlists"
9. "watchlist_items"
10. "screening_strategies"
11. "screening_alerts"
12. "backtest_runs"
13. "backtest_trades"
14. "data_sources"
15. "data_sync_logs"

Important:

Use appropriate composite indexes, foreign keys, unique constraints and timestamps.

Suggested candle uniqueness:

"symbol_id + timeframe + candle_open_time + price_adjustment_type"

Store sufficient decimal precision.

Avoid storing every indicator calculation as an unstructured JSON document.

Keep the schema normalized where practical.

Ensure indicator recalculation can be performed incrementally instead of recalculating the entire historical dataset after every new candle.

---

19. AUTOMATION AND SCHEDULING

Create automatic background jobs.

Intraday

- Synchronize available intraday data.
- Update closed candles.
- Calculate EMA and RSI.
- Run the screener.
- Evaluate alerts.

Daily

- Synchronize daily prices.
- Update historical candles.
- Calculate daily indicators.
- Recalculate opportunity scores.
- Generate daily reports.

Weekly

- Aggregate weekly candles.
- Calculate weekly indicators.
- Evaluate long-term trend alignment.
- Generate weekly opportunity reports.

Implement:

- Retry handling.
- Job monitoring.
- Failure reporting.
- Duplicate protection.
- Incremental updates.
- Manual synchronization.
- Automatic recovery.

All scheduling must use Asia/Kathmandu.

Do not assume the exchange is open merely because a scheduled job runs.

---

20. SYSTEM HEALTH AND DATA QUALITY

Create a Data Sources and System Health dashboard.

Show:

- Connected sources.
- Source availability.
- Last successful synchronization.
- Last failed synchronization.
- API response time.
- Number of stocks updated.
- Missing stocks.
- Missing candles.
- Historical coverage.
- Intraday coverage.
- Indicator calculation status.
- Queue status.
- Failed jobs.

Provide a source-by-source data coverage matrix.

Example:

Source| 30m| 1H| 2H| 1D| 1W
Provider A| | | | | 
Provider B| | | | | 

Display the actual coverage discovered by testing.

Never display a timeframe as operational if it is based on fabricated or unverified data.

---

21. PERFORMANCE AND OPTIMIZATION

The screener must handle the entire NEPSE universe efficiently.

Requirements:

- Batch data ingestion.
- Incremental EMA calculation.
- Incremental RSI calculation.
- Database indexing.
- Cached screener results.
- Background processing.
- API pagination.
- Efficient queries.
- Minimal repeated calculations.
- Proper queue management.

Separate data ingestion, indicator computation, signal detection and presentation.

Avoid recalculating all historical indicators whenever one new candle arrives.

Support future scaling to thousands of securities and multiple users.

---

22. USER EXPERIENCE AND DESIGN

Build a premium financial analytics interface.

Product identity:

GOLDEN GATE STRATEGY

Design characteristics:

- Professional financial-terminal appearance.
- Clean layout.
- High information density without clutter.
- Responsive desktop and mobile design.
- Dark and light themes.
- Clear bullish/bearish visual distinction.
- Consistent chart styling.
- Fast search and filtering.
- Readable tables.
- Clear technical explanations.

Prioritize usability and speed over unnecessary animations.

The most important information should be visible without opening multiple pages.

---

23. TESTING AND VERIFICATION

Write automated tests for:

EMA

- Standard EMA calculations.
- EMA initialization.
- EMA200 warm-up.
- Incremental recalculation.
- Correct candle selection.

RSI

- Wilder RSI calculation.
- Rising market.
- Falling market.
- Flat market.
- Oversold and overbought conditions.

Timeframes

- Correct 30-minute aggregation.
- Correct 1-hour aggregation.
- Correct 2-hour aggregation.
- Correct daily candles.
- Correct weekly aggregation.
- Partial candle exclusion.

Screening

- Positive deviation.
- Negative deviation.
- EMA proximity.
- Multiple EMA proximity.
- Bullish alignment.
- Bearish alignment.
- RSI recovery.
- Multi-timeframe agreement.
- Opportunity scoring.

Data integrity

- Missing data.
- Duplicate candles.
- Incorrect timestamps.
- Stale prices.
- Corporate-action adjustments.
- Source conflicts.

Use independently calculated reference datasets to validate indicator accuracy.

Do not consider the system complete simply because the frontend renders.

---

24. IMPLEMENTATION PHASES

Implement in the following order.

PHASE 1 — Data discovery and validation

- Investigate all potential data sources.
- Test actual endpoints.
- Confirm historical coverage.
- Confirm intraday availability.
- Build data adapters.
- Produce a data coverage report.

PHASE 2 — Market data infrastructure

- Implement candle storage.
- Build ingestion.
- Normalize timeframes.
- Implement historical backfill.
- Implement data quality monitoring.

PHASE 3 — Indicator engine

- Implement EMA20/50/100/200.
- Implement RSI14.
- Calculate all five timeframes.
- Validate calculations.

PHASE 4 — EMA proximity screener

- Implement percentage deviation.
- Implement proximity classifications.
- Implement EMA interaction detection.
- Build the main screener.

PHASE 5 — Multi-timeframe confluence

- Implement EMA alignment.
- Implement RSI analysis.
- Implement timeframe agreement.
- Implement EMA clustering.

PHASE 6 — Opportunity scoring

- Implement the weighted scoring engine.
- Implement setup detection.
- Implement bullish and bearish classifications.
- Explain every score.

PHASE 7 — Dashboard

- Build dashboard.
- Build screener table.
- Build detailed stock page.
- Build charting.
- Build opportunity ranking.

PHASE 8 — Watchlist and alerts

- Implement watchlists.
- Implement configurable alerts.
- Implement notification channels.

PHASE 9 — Backtesting

- Historical signals.
- Entry and exit rules.
- Performance analytics.
- Validation.

PHASE 10 — Production hardening

- Security.
- Performance.
- Error handling.
- Data quality.
- Deployment.
- Documentation.

---

25. NON-NEGOTIABLE DEVELOPMENT RULES

1. Build an operational application, not a UI mockup.
2. Do not use fake stock prices.
3. Do not use random or synthetic indicator values in production.
4. Do not assume an API exists without testing it.
5. Do not fabricate 30m, 1H or 2H historical data.
6. Do not silently mix adjusted and unadjusted price series.
7. Do not use incomplete candles for confirmed signals.
8. Do not calculate EMA200 without adequate history.
9. Do not generate buy signals based only on EMA proximity.
10. Do not treat high RSI as automatically bearish.
11. Do not hide missing data.
12. Do not create duplicate database infrastructure.
13. Do not break existing NEPSE application modules.
14. Do not introduce unnecessary paid AI dependencies.
15. Do not make the AI responsible for numerical indicator calculations.

All numerical calculations must be deterministic and performed by the backend.

If AI is later added, use it only to explain already-calculated technical evidence. It must not invent prices, indicator values or signals.

When a data source is unavailable, report the limitation and continue using verified fallback sources.

---

26. FINAL DELIVERABLES

I expect the following working deliverables:

1. Fully integrated Golden Gate Strategy module.
2. Working multi-source NEPSE data integration.
3. Historical and intraday OHLCV database.
4. Five-timeframe candle engine.
5. EMA20/50/100/200 calculations.
6. RSI14 calculations.
7. EMA proximity scanner.
8. Multi-timeframe confluence engine.
9. Technical opportunity scoring engine.
10. Buy setup detection.
11. Professional dashboard.
12. Detailed stock analysis pages.
13. Watchlists and notifications.
14. Historical signal tracking.
15. Backtesting engine.
16. Data source health dashboard.
17. Automated synchronization.
18. Database migrations.
19. Automated tests.
20. Installation and deployment documentation.

27. FIRST ACTION — DO NOT START CODING BLINDLY

Before implementation:

1. Inspect the complete existing repository.
2. Identify the existing architecture and database schema.
3. Identify reusable NEPSE market-data modules.
4. Investigate and test available data providers.
5. Determine which sources can supply genuine intraday candles.
6. Determine which sources provide historical daily data.
7. Prepare a data-source capability matrix.
8. Identify any missing data that requires collection from deployment onward.
9. Prepare the implementation plan.
10. Start implementation immediately after validating the architecture and data availability.

Do not stop after producing a plan or asking for approval for every phase.

Continue implementing each phase, test it, fix issues and move to the next phase.

If a provider requires payment or API credentials, document the exact requirement and implement the adapter so it can be activated later. Continue building all functionality supported by verified available data.

FINAL SUCCESS CRITERION

When I open Golden Gate Strategy, I should be able to see which NEPSE stocks are approaching EMA20, EMA50, EMA100 and EMA200 across 30m, 1H, 2H, 1D and 1W.

I should immediately understand:

- Which stocks are closest to their EMAs.
- Which EMA is being tested.
- Whether the stock is approaching from above or below.
- What RSI indicates across all timeframes.
- Whether the trend is bullish or bearish.
- Whether multiple timeframes agree.
- Whether volume confirms the setup.
- Which opportunities deserve attention first.
- What technical confirmation is required before considering entry.
- Where the setup becomes invalid.

The final product must help me find high-quality NEPSE trading opportunities systematically, rather than manually checking hundreds of charts.

Build Golden Gate Strategy as a reliable, explainable, data-driven NEPSE technical-analysis platform.