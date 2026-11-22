# RULES v5: Momentum persistence check (idea 18, k=18)

Written: 2026-11-22, BEFORE any testing.
Once written, nothing in this specification may change during the test.

## Question
After price has moved over the last 10 candles, does it keep moving the same way over the next 10 candles, by more than costs?

## Data
- Pairs: GBPAUD, EURAUD, EURNZD, AUDCAD, AUDNZD, EURCHF (6 pairs, never used by any earlier idea)
- Timeframes: H4 and D1, tested separately
- Development data only (before 2025-09-14). Hold-out stays locked.

## Measurement
- Past move = close now minus close 10 candles ago (close[t] - close[t-10])
- Direction = up (+1) if past move is positive, down (-1) if negative. If zero, skip.
- Entry = open of the next candle (open[t+1])
- Exit = open 10 candles after entry (open[t+11])
- Result = (exit minus entry) in the direction of the past move, divided by ATR(14) at the signal time t
- Only use non-overlapping windows (one sample every 10 candles, step = 10), so samples are independent
- Cost = real spread x 1.25, in ATR units, subtracted from every sample (spread[t+1] x point_size x 1.25 / ATR[t])

## Pass lines (all must pass)
1. Average result after cost is above 0
2. The 95% range of that average is fully above 0 (weekly / block bootstrap resampling, 95% CI lower bound > 0)
3. Positive in more than half of the calendar years (e.g. 2022, 2023, 2024, 2025)
4. Result does not come from just one pair (positive average across multiple pairs, not driven solely by a single outlier)

## If it fails
Momentum at this setting is closed. No tuning of the 10-candle setting. Next idea gets k=19.
