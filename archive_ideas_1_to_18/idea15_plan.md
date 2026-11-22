# Research Test Plan: Idea 15 (H4 Liquidity Sweep Quality Score)

**Date:** 2026-11-16  
**Status:** FROZEN PLAN (Written BEFORE any results on fresh data)  
**Strict Rule:** Single-execution research test. Never touch hold-out data (>= 2025-09-14). No tuning, no parameter adjustments, no timeframe changes.

---

## 1. The Rule (idea15_rule.md)

```text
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
```

---

## 2. Dataset Selection & Sample Size Analysis

### Freshness Assessment under Rule 4
* The 6 original pairs (`EURUSD`, `GBPUSD`, `USDCHF`, `USDCAD`, `NZDUSD`, `EURJPY`) were already used in Ideas 1–9, Idea 12, Idea 13, and the 7 module slices. They cannot be used for fresh evaluation.
* Candidate fresh pairs available in MT5: `AUDJPY`, `CADJPY`, `GBPJPY`, `GBPCHF`, `NZDJPY`, `EURCAD`, `AUDUSD`, `USDJPY`, `EURGBP`.
* Date Range: `2022-10-03 00:00:00` to `2025-09-12 20:00:00` (development window, strictly prior to `2025-09-14` holdout). Each pair provides ~4,591 H4 candles.

### Critical Sample Size Estimate (Pass Line 5 Check)
* Code-sanity check on EURUSD H4 demonstrated that **Score 4 is a very selective setup**:
  * Candidates (poking previous day high/low): 1,328 candles (~30.8% of candles).
  * Score 4 signals: **33 signals** across 2.8 years (~0.77% of all candles).
* **Signal Projections:**
  * If **6 pairs** are used: Expected Score 4 signals $\approx 6 \times 35 \approx \mathbf{210\text{ signals}}$ (guaranteed **FAIL** on Line 5, which demands $\ge 300$).
  * If **9 pairs** are used: Expected Score 4 signals $\approx 9 \times 35 \approx \mathbf{315\text{ signals}}$ (capable of passing Line 5).
* **Proposed Fresh Basket (9 Pairs):**
  1. `AUDJPY` (point: 0.001)
  2. `CADJPY` (point: 0.001)
  3. `GBPJPY` (point: 0.001)
  4. `GBPCHF` (point: 1e-05)
  5. `NZDJPY` (point: 0.001)
  6. `EURCAD` (point: 1e-05)
  7. `AUDUSD` (point: 1e-05)
  8. `USDJPY` (point: 0.001)
  9. `EURGBP` (point: 1e-05)

---

## 3. Objective Pass Lines (All 6 Must Pass)

1. **Pass Line 1:** Score 4 average move $> 0.0$ ATR, and 95% bootstrap confidence interval (2,000 resamples) lower bound $> 0.0$ ATR.
2. **Pass Line 2:** Score 4 average move $> 1.25 \times (\text{spread cost} + \text{swap crossed})$.
3. **Pass Line 3:** Luck chance (same signals, random long/short, 10,000 runs, fixed seed 42) $< 0.01$ (1%).
4. **Pass Line 4:** Positive in at least $2/3$ of the pairs (at least 6 of 9 pairs) and at least $70\%$ of half-year blocks (at least 5 of 7 half-years).
5. **Pass Line 5:** At least 300 separate Score 4 signals. Fewer than 300 = "not enough data" = FAIL.
6. **Pass Line 6:** Score 4 average beats the combined average of Score 0 to 3 by more than bootstrap noise:
   $$\Delta = \text{Mean}(\text{Score 4}) - \text{Mean}(\text{Scores 0–3}) > 0 \quad \text{AND} \quad \text{CI}_{95\%}^{\text{low}}(\Delta) > 0$$

---

## 4. Information-Only Metrics (Not Pass Lines)

1. **Worst-Case Adverse Excursion:** Maximum move against the trade within the 6-candle holding window:
   - For LONG: $\max_{k \in [1..6]} (\text{entry\_open} - \text{low}_k) / \text{ATR}_{\text{signal}}$
   - For SHORT: $\max_{k \in [1..6]} (\text{high}_k - \text{entry\_open}) / \text{ATR}_{\text{signal}}$
   - Report median and 90th percentile for Score 4.
2. **Average move by score level:** Print mean move in ATR for Score 0, 1, 2, 3, and 4 separately.
