# RULES_v9_carry.md  (idea 22, k=22)

## The idea (one sentence)
Each month, hold the pairs that pay the most swap per night, in the
direction that pays, and see if swap plus price move beats the costs.

## Data
- Pairs: the 28 pairs in data_files/long_history/, D1 candles
- Development data: everything before 2025-09-14
- Hold-out (2025-09-14 to 2026-09-13): LOCKED, used once at most,
  only if every test below passes

## Step 0: swap gate (uses no price data)
- Read swap_long and swap_short for all 28 pairs from FBS-Demo
- Convert each to pips per night
- STOP if fewer than 5 pairs have a positive swap in some direction
- Result is logged in IDEA_LOG.md before Step 1 starts

## Step 1: history test
- Past swap = (interest rate of bought currency - interest rate of
  sold currency) / 365 per night, minus a fixed broker cut
- Broker cut = set from Step 0: the gap between today's real FBS swap
  and today's interest-rate difference, held fixed for all years
- Rebalance: first trading day of each month, enter at next D1 open
- Pick: the 5 pairs with the highest positive swap (best direction);
  if fewer than 5 are positive, hold fewer
- Equal size on each pair, hold one month, then close and re-pick
- Wednesday swap counts triple (as MT5 does)
- Costs: real spread from the data x 1.25 margin, paid on entry and exit
- No stop loss, no tuning, no changing numbers after seeing results

## Pass lines (all must pass)
1. Average net result per month (price + swap - spread) is above 0
2. 95% range for that average is entirely above 0
3. Positive in at least 60% of calendar years
4. No single pair gives more than 40% of total profit
5. Worst drawdown is below 25% at fixed size
6. Result is not only from one crisis year (remove the best year,
   the average must stay above 0)

## If any pass line fails
Idea 22 is closed in IDEA_LOG.md. Hold-out stays locked. Next idea is k=23.

## Numbers frozen
5 pairs, monthly rebalance, 1.25 cost margin, 60% years, 40% single
pair, 25% drawdown. Nothing else may change.
