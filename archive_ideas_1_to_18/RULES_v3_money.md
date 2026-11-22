# RULES_v3_money.md
# Money rules for the liquidity bot. Written BEFORE any testing.
# Once committed to git, these numbers do not change during a test.

## 1. What this file is (and is not)
- This file only sets how much we risk and when we stop for the day.
- It does NOT create an edge. Profit is never guaranteed.
- Any profit above the daily target is a bonus, not income.
- The trading idea (the signal) is separate and still to be chosen.
  When it is chosen, it gets its own idea number (k) in the Test Log.

## 2. Account and size
- Lot size: 0.01 (fixed, never raised during a test)
- Max trades per day: 2

## 3. Daily limits
- Daily profit target: $3
- When the day reaches +$3: the bot STOPS for the day.
- Daily loss limit: -$2
- When the day reaches -$2: the bot STOPS for the day.
- Limits reset at the server day change (hour 0 rollover).

## 4. Stop and target sizing (ATR percentile, per pair)
- Each pair is compared with its own past ATR, never a fixed pip number.
- Timeframe: H1 (recommended for compatibility with the 10-pip max stop constraint).
- ATR length: 14 candles
- Percentile window: the last 250 candles, past data only
  (the current candle is NEVER included in the window).
- Trade only if ATR percentile is between 30 and 80.
- Stop size: 0.5 x ATR
- Target size: 1.0 x ATR
- Maximum stop in pips: 10 (if 0.5 x ATR is bigger, skip the trade).

## 5. Costs (always included in every test)
- Real per-candle spread from the data.
- Cost multiplied by 1.25 for safety margin.
- Stop is checked before target inside the same candle.

## 6. Data rules
- Development data: before 2025-09-14 only.
- Hold-out (2025-09-14 to 2026-09-13) is already USED. Do not use it again.
- Any new test needs fresh data not used by ideas 1-16.

## 7. Pass lines (same as earlier rules)
- Tests A-E must pass on development data.
- Test F only if A-E pass, and only once, on fresh data.
- If any test fails, the idea is closed. No tuning and re-running.

## 8. Test Log
- k=17: all-three sweep levels, H1 entry, H4 levels, AUDJPY.

## 9. Signal (idea k=17)

### Pair and data
- Pair(s): AUDJPY
- Data: H1 candles, development data only (before 2025-09-14).
  The hold-out is not touched.

### Levels (all known only AFTER they are complete, never early)
- Level type 1: previous day's high and low (server day).
- Level type 2: H4 swing high/low. A swing high is an H4 high with
  2 lower highs on each side. It becomes known only after the
  2nd candle on its right closes.
- Level type 3: equal highs/lows. Two H4 swing highs (or lows)
  within 0.1 x ATR(H4) of each other. The extreme price is used
  (max of the two swing highs for equal highs; min of the two swing
  lows for equal lows).
- A level is used once. After it is swept, it is removed.
- Levels older than 5 days (120 hours) are removed.

### Sweep and entry (H1)
- High sweep: an H1 candle's high goes above the level by at least
  0.1 x ATR(H1), and the same candle CLOSES back below the level.
- Low sweep: an H1 candle's low goes below the level by at least
  0.1 x ATR(H1), and the same candle CLOSES back above the level.
- If the candle closes beyond the level: no signal (true breakout).
- If one candle sweeps both a high level and a low level: skip (conflicted bar).
- Sell after a high sweep. Buy after a low sweep.
- Entry: the open of the NEXT H1 candle.
- Entry hours: server 10:00 to 19:00 only (open of the entry candle).
- If two levels in the same direction are swept by the same candle:
  count as one signal.

### Exit (from RULES_v3_money.md)
- Stop: 0.5 x ATR(H1).
- Target: 1.0 x ATR(H1).
- Filter: ATR percentile 30 to 80 (rolling 250 H1 candles, past only).
- Maximum stop: 10 pips (if 0.5 x ATR > 10 pips, skip trade).
- Time exit: if neither is hit within 12 H1 candles, close at the
  open of the 13th H1 candle.
- Stop is checked before target inside the same candle.

