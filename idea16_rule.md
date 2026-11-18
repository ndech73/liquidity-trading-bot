# IDEA 16: OVERLAP SWEEP OF THE PREVIOUS DAY'S HIGH OR LOW (H1)

## REASON (written before any data)
Stop orders sit just beyond the previous day's high and low. In the London
and New York overlap, volume is highest. If price pokes through the level
and a candle closes back inside with a long wick, those stops were taken
and price tends to move back from the level.

NOTE: close to Idea 12 and Idea 15, which showed no edge on average.
What is new here is the overlap-session filter and the fixed stop/target
exit.

## DATA AND TIME
- Candles: H1 for the signal, M15 for entry and exit simulation (both
  built from the MT5 M15 files with the existing resample code).
- Times are broker server time (rollover at hour 0). The server follows
  New York daylight saving, so the London/New York overlap is server
  15:00 to 19:00 all year. The agent must confirm this from the spread
  pattern by hour before running anything.
- ATR = 14-period ATR on H1 candles, taken at the signal candle.

## LEVEL
The previous server-day's high (for high sweeps) and low (for low sweeps).

## SIGNAL (read at the close of an H1 candle that OPENED at server hour 15, 16 or 17)
 1. The candle's high is above the previous day's high (high sweep), or its
    low is below the previous day's low (low sweep). If it pokes both,
    skip.
 2. The candle CLOSES back inside the level. A close beyond the level =
    skip (a real breakout).
 3. Wick beyond the body is at least 60% of the full candle range
    (high sweep: high - max(open, close); low sweep: min(open, close) - low).
 4. At most ONE trade per pair per server day (the first valid signal).

## DIRECTION
High sweep = SHORT, low sweep = LONG.

## ENTRY
Open of the next H1 candle (first M15 open of that hour).

## STOP
Beyond the sweep candle's extreme:
- High sweep: high + 0.1 ATR
- Low sweep: low - 0.1 ATR
Skip the trade if the stop distance from entry is more than 2.0 ATR (or <= 0).

## TARGET
50 pips from entry (1 pip = 0.0001, or 0.01 for JPY pairs).

## TIME EXIT
At server 19:00 (close of the last M15 candle before 19:00, i.e., close of 18:45 candle).

## ORDER OF CHECKS
M15 candle by candle. If one candle touches both the stop and the target, count the STOP.
NO breakeven, no trailing, no partial exits, no other filters.

## COST MODEL (fixed now)
- Spread = the entry M15 candle's spread column, paid once per trade.
- No swap (every trade closes the same day).
- Costs are multiplied by 1.25 in the pass line.

## OUTCOME
Result in R, where R = the stop distance for that trade:
- A stop-out = -1R minus 1.25x spread cost.
- A 50-pip win = (50 pips / stop pips) minus 1.25x spread cost.
- Time exit = (directional price move / stop distance) minus 1.25x spread cost.

## PAIRS (frozen by cost only, before any outcome is seen)
Start with the six pairs that have M15 files through 2026-09-14:
EURUSD, GBPUSD, EURJPY, USDCAD, USDCHF, NZDUSD.
Include a pair only if its H1 median spread/ATR during server hours 15 to 18 is at most 0.06.
Excluded pairs are reported, never replaced.
GBPUSD is reported separately for information.
The pass line is judged on all included pairs together.

## TEST DATA
The hold-out (2025-09-14 to 2026-09-13), opened ONCE.
Before that, a signal-count check on the 2022-10 to 2025-09 data (counts only, no
outcomes) decides whether the hold-out is big enough to use.

## PASS LINE (all must be true, tested ONCE)
 1. Average net outcome in R (after 1.25x spread cost) > 0, and the 95%
    range from resampling whole DAYS (2,000 resamples) stays above 0.
 2. Luck chance below 0.01: for every signal also simulate the opposite
    direction with the same stop distance, 50-pip target and time exit,
    then draw 10,000 random-direction sets (seed 42). Luck chance = share
    of sets with an average at least as high as the real one.
 3. Positive in at least 2/3 of included pairs and in at least 3 of the 4
    quarters.
 4. At least 100 trades in total. Fewer = "not enough data" = FAIL.
 5. The average stays above 0 after removing the 3 biggest winning trades.

## INFORMATION ONLY
- Share of trades ending by stop, target and time exit.
- Average R for each exit type.
- Median time in the trade.
- Average stop size in pips.

## STRICT DISCIPLINE
FAIL ANY LINE = IDEA CLOSED. No re-run, no new numbers, no other timeframe,
no flipped direction, no other session, no pair added or dropped after
seeing outcomes.
