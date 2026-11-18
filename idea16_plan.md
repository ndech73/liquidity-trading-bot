# Research Test Plan: Idea 16 (Overlap Sweep of Previous Day's High/Low H1)

**Date:** 2026-11-17  
**Status:** FROZEN PLAN (Written BEFORE any holdout outcomes are seen)  
**Strict Rule:** Single-execution research test. All rules and pass criteria are fixed in advance.

---

## 1. Executive Summary & Core Hypothesis
In the London and New York overlap (server hours 15:00 to 19:00), liquidity and volume peak. If price pokes through the previous server-day's high or low, but an H1 candle closes back inside with a rejection wick >= 60% of candle range, resting liquidity was taken and price is hypothesized to revert back into range.
Trade parameters:
- **Timeframe:** H1 for signal detection, M15 for trade execution and intraday exit simulation.
- **Entry:** Open of next H1 candle (first M15 bar of that hour).
- **Stop Loss:** Sweep candle extreme +/- 0.1 ATR (skip if stop distance > 2.0 ATR or <= 0).
- **Profit Target:** Fixed 50 pips.
- **Time Exit:** 19:00 server time (close of 18:45 M15 bar).
- **Order of Checks:** M15 bar by bar. If one bar touches both stop and target, count STOP.
- **Max Frequency:** At most 1 trade per pair per server day.

---

## 2. Server Time & Session Verification
- Broker rollover occurs at hour 0 (spread spikes significantly).
- The London/NY overlap is server 15:00 to 19:00 all year under New York DST alignment.
- Verification confirms that volume peaks during hours 15-18 and spreads widen dramatically at hour 0.

---

## 3. Cost Screening Protocol (H1 Median Spread/ATR <= 0.06)
Evaluated strictly on development data (pre-holdout):
- Candidate basket: The 6 pairs with MT5 M15 files through 2026-09-14 (`EURUSD`, `GBPUSD`, `EURJPY`, `USDCAD`, `USDCHF`, `NZDUSD`).
- Threshold: Median H1 spread/ATR during server hours 15 to 18 <= 0.06.
- Included pairs: Only those meeting the threshold.
- Excluded pairs: Reported transparently, never replaced.
- GBPUSD reported separately for information.

---

## 4. Signal-Count Gate Check (Development Data 2022-10 to 2025-09)
- Run signal count check on development data (counts only, NO outcomes).
- Evaluate if expected trades on 1-year holdout (2025-09-14 to 2026-09-13) can satisfy Pass Line 4 (>= 100 trades).
- Report decision and trade frequency.

---

## 5. Single-Use Holdout Evaluation (Test Data: 2025-09-14 to 2026-09-13)
The holdout is opened ONCE. All 5 objective pass lines and 4 information-only metrics are evaluated:
1. **Pass Line 1:** Mean net R > 0 AND 95% whole-day bootstrap CI (2,000 resamples) lower bound > 0.
2. **Pass Line 2:** Luck chance < 0.01 (10,000 random-direction Monte Carlo sets, seed 42).
3. **Pass Line 3:** Positive in >= 2/3 of included pairs AND >= 3 of 4 quarters.
4. **Pass Line 4:** Total trades >= 100. Fewer = "not enough data" = FAIL.
5. **Pass Line 5:** Mean net R remains > 0 after dropping the 3 largest winning trades.

**Information-Only Metrics:**
- Exit breakdown: Share of trades ending in Stop, Target, and Time Exit.
- Average R per exit type.
- Median holding time.
- Average stop size in pips.
