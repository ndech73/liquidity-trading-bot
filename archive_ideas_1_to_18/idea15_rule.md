IDEA 15: H4 LIQUIDITY SWEEP QUALITY SCORE (event study, entry only)

REASON (written before any data):
A level that was touched several times has more stop orders behind it. When
price pokes through it, then closes back inside, the stops have been taken,
and price tends to move back from the level. We expect sweeps with more
"quality" to reverse more than ordinary sweeps.

NOTE: this is close to Idea 12 (H4 false-breakout trap), which showed no
edge on fresh data. What is new is the touch count and the score. So it
gets a strict pass line.

TIMEFRAME: H4, broker server time. Signals are read on candle close.
ATR: 14-period ATR on the signal candle.

LEVEL: previous server-day's high (for high sweeps) and low (for low sweeps).

A SWEEP CANDIDATE: an H4 candle whose high is above the level (high sweep)
or whose low is below the level (low sweep). If one candle pokes both
levels, skip it.

THE FOUR CHECKS (1 point each, thresholds fixed now):
1. Level quality: among the 12 H4 candles BEFORE the sweep candle, at least
   2 have an extreme within 0.25 ATR of the level without going past it.
2. Clean poke: the depth past the level is between 0.10 and 0.50 ATR.
3. Rejection: the wick beyond the body is at least 60% of the full candle
   range (high sweep: high - max(open, close); low sweep:
   min(open, close) - low).
4. Fast return: the candle CLOSES back inside the level.

SCORE = sum of the four checks (0 to 4). Equal weights.
Signal = Score 4 only. Score 0 to 3 candidates are kept for comparison only.

DIRECTION: high sweep = SHORT, low sweep = LONG.
ENTRY: open of the NEXT H4 candle. Skip if the entry candle starts at
server hour 0, or if there is a gap bigger than 4 hours between the signal
candle and the close of the 6th candle after entry.

MEASURE (no stop, no target, no breakeven, no filter):
direction x (close of the 6th candle after entry - entry open) / ATR
6 candles is the ONLY judged horizon. No other horizons are judged.

INFORMATION ONLY (not a pass line, not used for tuning):
 - Worst case: the biggest move AGAINST us within the 6 candles (in ATR),
   median and 90th percentile, for Score 4 signals.
 - Average move for each score level 0, 1, 2, 3 and 4.
 These are for deciding a stop LATER on a different slice of data.

PASS LINE (all must be true, tested ONCE on fresh data):
1. Score 4 average move > 0, and the 95% bootstrap range (2,000
   resamples) stays above 0.
2. Score 4 average move > 1.25 x (entry-candle spread + swap crossed).
3. Luck chance (same signals, random long/short, 10,000 runs, seed 42)
   below 0.01.
4. Positive in at least 2/3 of the pairs and at least 70% of half-year
   blocks.
5. At least 300 separate Score 4 signals. Fewer = "not enough data" = FAIL.
6. Score 4 average beats the combined average of Score 0 to 3 by more than
   the bootstrap noise (the score must actually add something).

FAIL ANY LINE = IDEA CLOSED. No re-run, no new numbers, no other timeframe,
no flipped direction.
