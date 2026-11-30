# RULES v9: Volatility filter check

Idea number (k): ____ (next number in IDEA_LOG.md)
Status: written and committed BEFORE the real data is run. No number below may change after the commit. A change means a new idea number.

## 1. Purpose, in plain words
Find out two things:
1. Can we forecast how far price will travel today, using only past days?
2. Does trading only on medium-to-high volatility days improve the average result of the 15/20 plan?

This does NOT test any buy/sell signal. Direction is random on purpose.

## 2. Frozen numbers
- Pairs: EURUSD, GBPUSD (M15 files in data_files, bid prices, real per-candle spread)
- Data: development data only, before 2025-09-14. The hold-out is never opened.
- Volatility measure: ATR with a plain average over 14 days, in pips
- Percentile window: the previous 250 values of that ATR
- Filter band: percentile 30 to 80 (inside the band = trade allowed)
- Entry candles: start hour 10:00 to 16:45 (server time); one random trade per day; random direction; random seed 42
- Stop 15 pips, target 20 pips, lot 0.01 (10 pips = $1), no breakeven
- No overnight: close by 22:00 server time
- Minimum travel-window candles per day: 40 of 48
- Minimum days per year to judge a year: 100
- Minimum trades per group in Claim 2: 100

## 3. Definitions (all formulas, no judgement)
- Day: the server calendar date. Daily candle built from the M15 candles: high = highest high, low = lowest low, close = last close.
- True range: the largest of (high - low), |high - previous close|, |low - previous close|.
- ATR known at the start of a day: the 14-day average of true range, using candles up to the END OF THE PREVIOUS DAY only.
- Percentile of a day: the share of the previous 250 ATR values (same measure) that are lower than that day's value. Past values only.
- Travel of a day: (highest high - lowest low) of the M15 candles from 10:00 to 21:45, in pips.
- Trade: entry at the open of the chosen candle. Buy pays the ask, sell gets the bid. Stop is checked before the target inside a candle. A candle that opens beyond the stop fills at its open price. Closed at the last candle before 22:00.
- The first 264 trading days are used only as history, so the first percentile appears after about one year.

## 4. Claims and pass lines (each pair judged separately)
CLAIM 1: the percentile is linked to the day's travel.
Pass only if ALL are true:
- rank correlation (Spearman) is 0.20 or higher
- the lower end of its 95% range (2000 random re-draws) is above 0
- the correlation is above 0 in every calendar year that has at least 100 days

CLAIM 2: the filter improves the 15/20 plan.
Pass only if:
- each group (inside the band, outside the band) has at least 100 trades
- the lower end of the 95% range of (average $ inside minus average $ outside) is above 0

## 5. What each outcome means
- Claim 1 fails: close the volatility idea completely.
- Claim 1 passes and Claim 2 fails: volatility can be forecast, so it stays as an ingredient (for example to size stops). It is NOT an edge on its own and is never traded alone.
- Both pass: the filter may be used together with a real signal, which must still pass its own test.

## 6. Prediction written before running
- Claim 1 is expected to pass (volatility comes in waves).
- Claim 2 is expected to fail. Random direction has no edge, so every group should average about minus the spread cost (about -$0.08 per trade). If Claim 2 passes, check for a bug before believing it.
- With about 475 trades, only a difference of roughly $0.20 per trade or more can be detected. A fail means "not proven", which under these rules means closed.

## 7. Process
1. Commit this file with the code.
2. Run the script once on the real data.
3. Paste the full output into IDEA_LOG.md with the idea number.
4. Do not change any number after seeing the output.

## Log
(Result goes here after the run.)