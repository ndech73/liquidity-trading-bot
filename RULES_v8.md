# RULES v8: Forex pair spread, EURUSD vs GBPUSD (idea 21, k=21)

## Question
When the EURUSD/GBPUSD price ratio is unusually stretched, does it move back toward normal over the next 10 bars by more than the cost of trading both legs?

## Why it might work (honest)
Both pairs react to USD news in the same way, so that part cancels. What is left is the EUR versus GBP relative price. Large stretches in that ratio may partly reverse. This is essentially EURGBP mean reversion, tested before only on 2022-2025 data. The prior is low.

## Data
- Pairs: EURUSD and GBPUSD, files named *_pre2022.csv only (data before 2022-10-03)
- Timeframes: H4 and D1, tested separately. H1 is not used.
- Era A (main test): 2010-01-01 to 2022-10-02
- Era B (confirmation): 1999-01-04 to 2007-12-31
- 2008-01-01 to 2009-12-31 is not used (start of idea 13 data, and recorded spreads change from constants to real values)
- No data after 2022-10-02 is used anywhere in this test. Hold-out files are not touched.
- Bars are matched by timestamp. A bar missing on either pair is skipped. A window that crosses a gap of more than 4 days is skipped.
- Data notes: H4 and EUR history before 1999 are not real and are not used. D1 for Era A was also used by idea 13 (a different question), so it is not fully fresh. H4 for Era A and both timeframes for Era B were not used by any earlier idea.

## Signal (fixed now, never changed)
- S = ln(EURUSD close) - ln(GBPUSD close)
- Z = (S - average of S over the last 60 bars) / standard deviation of S over the last 60 bars (window includes the current bar)
- Z >= +2: bet that S falls (short EURUSD, long GBPUSD)
- Z <= -2: bet that S rises (long EURUSD, short GBPUSD)
- Entry = open of the next bar. Exit = open of the bar 10 bars after entry.
- Equal USD value on each leg.
- One trade at a time. No new signal while a trade is open.
- No stops, no targets, no filters.

## Result and cost
- S at entry and at exit use the bar OPEN prices: S_open = ln(EURUSD open) - ln(GBPUSD open)
- Gross result (percent of one leg's value) = -sign(Z at signal) x (S_open at exit - S_open at entry) x 100
- Cost (percent) = 1.25 x (EURUSD spread / EURUSD price + GBPUSD spread / GBPUSD price) x 100, spreads in price units (1 pip = 0.0001)
  - Era A: fixed spreads, EURUSD 0.8 pip and GBPUSD 1.0 pip (the 2022 medians; recorded spreads in 2013-2014 look too tight and are not used)
  - Era B: the recorded spread of the entry bar (stepped constants of about 5 to 2 pips)
- Net result = gross result - cost
- Swap (interest) is not included. This is a known limitation: the two legs partly offset, but not fully.

## Gate (checked first, per timeframe, on Era A)
If the average gross result is not bigger than the average cost, the idea is closed for that timeframe.

## Pass lines (all must pass, per timeframe, on Era A)
0. At least 100 trades. Fewer than 100 means INCONCLUSIVE, not a pass.
1. Average net result per trade is above 0
2. The 95% range of the average (bootstrap by calendar month) is fully above 0
3. Positive in more than half of the calendar years
4. Still positive when the cost is doubled
5. No single year supplies more than half of the total gain

## Confirmation
If a timeframe passes lines 0 to 5 on Era A, run the same rules once on Era B. It needs at least 60 trades and must pass lines 1 and 2 there. If not, the idea is NOT CONFIRMED. If both eras pass, the next step is a demo forward test on future data.

## If it fails
Closed. No changes to the window (60), threshold (2), or holding time (10). If the result is clearly negative before costs (the spread keeps moving the same way), that is NOT flipped here. That would be a new idea with its own number and its own data. Next idea gets k=22.

## Test Log
- Idea 21 (k=21): written and committed before any test is run.
