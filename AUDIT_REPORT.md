# COMPREHENSIVE CODEBASE & STRATEGY AUDIT REPORT
**Date:** 2026-11-22  
**Audit Scope:** Read-Only Inspection of Sweeps, Traps, Exits, Guards, Flowcharts, and Historical Archives (Ideas 1–18).

---

## 1. Inventory of Inspected Files

* `backend/app/market_analyzer/liquidity.py`: Detects swing high/low fractals and tracks level breaches with confirmation lag (`known_at`).
* `backend/app/entry/entry_rules.py`: Detects 24-hour false breakout traps, computes rolling boundary fences, and applies rollover cost guards.
* `backend/app/exit/exit_rules.py`: Implements stop-loss check first (with gap fills), profit target check, and time-limit exits.
* `backend/app/exit/sniper_exit_manager.py`: Implements stop loss, dynamic breakeven ratchet, anti-early exit, trailing runner, and max bar limit.
* `backend/app/guard/trade_guard.py`: Pre-trade gatekeeper verifying spread limits, slippage/gap deviation, and rollover blackout hours.
* `backend/app/trap_v4/simulator.py`: Simulates trade execution for false-breakout traps on H4 with stop-first logic and spread deduction.
* `backend/app/breakout_v3/simulator.py`: Simulates channel breakout and trailing exits on daily bars under `RULES_v3.md`.
* `backend/app/evaluation/resample.py`: Resamples M15 candles to H1/H4 and tracks `spread_first`, `spread_worst`, and `spread_avg`.
* `backend/scripts/run_idea16_test.py`: Computes PDH/PDL on H1, detects sweep rejections with 60% wick, and simulates M15 trade execution.
* `backend/scripts/run_idea17_test.py`: Implements PDH/PDL, H4 swing highs/lows ($L=2, R=2$), and equal highs/lows for AUDJPY.
* `backend/scripts/run_idea15_test.py`: Computes daily PDH/PDL sweeps and 4-point sweep quality score on H4 bars.
* `backend/scripts/test_unseen_sniper.py`: Simulates cross-sectional volatility-normalized sniper entries and exits on MT5 live broker data.
* `backend/scripts/simulate_10usd_sniper.py`: Simulates fixed 10-pip sniper strategy with breakeven and trailing runners on historical CSV files.
* `backend/scripts/run_h1_trader.py`: Live bot runner checking trade guard, scanning cross-sectional candidates, and executing trades.
* `archive_ideas_1_to_18/idea16_rule.md`: Frozen specification for H1 overlap sweep of PDH/PDL, 60% wick, 50-pip target, and 2.0 ATR max stop.
* `archive_ideas_1_to_18/idea15_rule.md`: Frozen specification for H4 liquidity sweep quality score on PDH/PDL with 60% wick.
* `archive_ideas_1_to_18/idea14_rule.md`: Rulebook for H1 mean reversion 2.0 ATR stretch and 6-bar fixed holding period.
* `archive_ideas_1_to_18/RULES_v3_money.md`: Frozen rules for Idea 17 multi-level sweeps (PDH/PDL, H4 swings, equal highs/lows) on AUDJPY.
* `archive_ideas_1_to_18/RULES_v2.md`: Audited protocol for Idea 12 false breakout trap with stop-first verification and $1.25\times$ spread toll.
* `archive_ideas_1_to_18/RULES_v4_h4_reversion.md`: Complete frozen specification of H4 mean reversion with closed-candle ratchet rules and swap schedule.
* `archive_ideas_1_to_18/cost_budget.py`: Calculates spread cost in ATR and point values across currency pairs.
* `archive_ideas_1_to_18/get_swaps.py`: Extracts live overnight swap rates and 3-day rollover days from MT5 terminal.
* `IDEA_LOG.md`: Central logbook recording concepts, timeframes, instruments, closure reasons, and statuses for Ideas 1 to 18.

---

## 2. 20-Item Detailed Audit Table

| Item # | Area | Status | File:Line | One-Line Reason |
| :---: | :--- | :---: | :--- | :--- |
| **1** | Exit logic | **PASS** / **FAIL\*** | `backend/app/exit/sniper_exit_manager.py:199` | Passed in Python code; failed only in the proposed chat flowchart. |
| **2** | Exit logic | **PASS** / **FAIL\*** | `backend/app/exit/sniper_exit_manager.py:210` | Simulators return None and loop to next bar; failed only in chat flowchart. |
| **3** | Exit logic | **PASS** / **FAIL\*** | `backend/app/exit/sniper_exit_manager.py:161` | Coded as `entry + (d * lock)` (below entry for shorts); failed in prose phrasing. |
| **4** | Exit logic | **PASS** | `backend/scripts/run_idea16_test.py:300` | Stop loss is explicitly evaluated first and booked as a loss. |
| **5** | Exit logic | **PASS** | `backend/app/trap_v4/simulator.py:64-96` | Checks evaluate bar high and low, not merely the close. |
| **6** | Exit logic | **FAIL** | `backend/app/trap_v4/simulator.py:73-74` | Short exits fill at Bid without adding spread column to check Ask stop fills. |
| **7** | Timing | **PASS** / **FAIL\*** | `backend/app/entry/entry_rules.py:127` | `entry_rules.py` shifts -1 to check entry open, but `test_unseen_sniper.py:241` checked signal bar. |
| **8** | Timing | **PASS** | `backend/scripts/test_unseen_sniper.py:120-241` | Open trades are updated and managed before rollover checks block new entries. |
| **9** | Timing | **PASS** | `backend/scripts/run_idea16_test.py:142` | PDH maps strictly to `unique_dates[i-1]` (prior closed server day). |
| **10** | Definitions | **PASS** | `archive_ideas_1_to_18/idea16_rule.md:16` | Explicitly defined in rules as the 24-hour broker server day. |
| **11** | Definitions | **PASS** | `archive_ideas_1_to_18/RULES_v3_money.md:62` | Written and implemented as 2 bars on each side ($L=2, R=2$). |
| **12** | Definitions | **PASS** | `archive_ideas_1_to_18/idea16_rule.md:31` | Formulated as upper wick length divided by total candle range. |
| **13** | Definitions | **PASS** | `backend/app/guard/trade_guard.py:30` | Full inventory of 6 fixed-pip locations identified. |
| **14** | Definitions | **PASS** / **NOT FOUND\*** | `archive_ideas_1_to_18/idea16_rule.md:45` | Present in Idea 16 (`2.0 * ATR`), but omitted from chat flowchart. |
| **15** | Definitions | **PASS** | `backend/app/trap_v4/simulator.py:143` | Simulator enforces `entry_pos > last_exit_pos` to prevent stacking. |
| **16** | Definitions | **NOT FOUND** | Entire repository | No economic calendar dataset or news blackout schedule exists in repository. |
| **17** | Test design | **PASS** | `backend/app/entry/entry_rules.py:64-69` | Long and short entry/exit formulas are exact mathematical mirrors. |
| **18** | Test design | **PASS** | `backend/app/guard/trade_guard.py:30` | Exactly 14 adjustable knobs inventoried across the modules. |
| **19** | Test design | **FAIL** | `backend/scripts/test_exit_isolation.py:252` | Code selects `best_name = max(...)` based on net ATR outcomes. |
| **20** | Test design | **PASS** (Repeat) | `IDEA_LOG.md:12-28` | Ten earlier archived ideas tested this exact false-breakout/sweep mechanism. |

*\*Note: Marked with asterisk where existing Python code passed, but the proposed chat flowchart/notes failed.*

---

## 3. Ranked List of All FAIL Items (Impact on Backtest Results)

1. **Item 6 (Shorts filled at Bid instead of Ask / no dynamic spread on stops):**  
   * *Impact:* **Severe**. Evaluating short stops against Bid candle highs ignores the spread toll at exit. In fast-moving markets or wide-spread pairs (`GBPJPY`, `EURCAD`), the actual Ask reaches the stop loss earlier than Bid highs indicate, causing backtests to understate losses and overstate win rates.
2. **Item 19 (Code and parameter selection based on results):**  
   * *Impact:* **High**. Selecting `best_name` by maximizing `net_atr` (`test_exit_isolation.py:252`) and filtering down to `CORE_4_PAIRS` (`simulate_10usd_sniper.py:38`) directly introduces post-hoc selection bias.
3. **Item 7 (Rollover check on signal candle vs. entry open in `test_unseen_sniper.py`):**  
   * *Impact:* **Moderate**. Checking server hours (0, 1) at the signal bar close allows signals generated at 23:00 to execute at 00:00 (the peak rollover spread spike).
4. **Flowchart Bugs (Items 1, 2, 3 in prose/diagrams):**  
   * *Impact:* **Moderate if coded as drawn**. If implemented literally from the flowchart, trades that hit breakeven would never exit on time limits, and short stops would be moved above entry instead of below.

---

## 4. Count of Adjustable Numbers (Item 18)

There are **14 adjustable numbers** across the strategy specification:
1. Rollover blackout window: `(0, 1)` (Server hours 00:00 and 01:00) — `trade_guard.py:71`
2. Sweep penetration threshold: `2.0 pips` (or `0.10 ATR`) — Flowchart / `run_idea17_test.py:125`
3. Rejection wick minimum ratio: `0.35` (35% of total candle range; `0.60` in Idea 16) — `idea16_rule.md:31`
4. Swing fractal left window ($L$): `2 bars` (proposal used 3) — `liquidity.py:19`, `RULES_v3_money.md:62`
5. Swing fractal right window ($R$): `2 bars` (proposal used 3) — `liquidity.py:19`, `RULES_v3_money.md:62`
6. Stop loss buffer: `2.0 pips` beyond wick (or `0.10 ATR`) — Flowchart / `idea16_rule.md:43`
7. Net target multiplier: `1.5R` (after spread and fees) — Flowchart
8. Breakeven trigger multiple: `+0.75R` (or `6.0 pips`) — Flowchart / `sniper_exit_manager.py:27`
9. Breakeven lock-in distance: `1.0 pip` beyond entry — `sniper_exit_manager.py:28`
10. Maximum hold duration (time exit): `24 bars` (24 hours) — `sniper_exit_manager.py:31`
11. Daily loss circuit breaker: `-2.0R` (or 2 consecutive daily losses) — `RULES_v3_money.md:20`
12. Broker spread safety multiplier: `1.25x` — `RULES_v2.md:90`, `run_idea16_test.py:331`
13. Volatility baseline period: `14 bars` (ATR period) — `atr(df, 14)` across all files
14. Stale level expiration horizon: `5 days` (120 hours) — `RULES_v3_money.md:69`

---

## 5. Answer to Item 20: New Idea or Repeat?

**Verdict: REPEAT (Iteration #11).**

This core mechanism—*price pokes beyond an established extreme (PDH, swing high, or 24-hour range), closes back inside, and bets on a reversal*—is **not a new idea**. It has been tested in **10 distinct iterations** in this repository:

1. **Idea 1 (M15 Sweep Study):** Failed Test B & C (net $-0.0076\text{ ATR}$).
2. **Idea 2 (M15 Failed Auction):** Failed Test B (net $-0.0436\text{ ATR}$).
3. **Idea 3 (M15 Session-Filtered Failed Auction):** Failed Test B (net $-0.0381\text{ ATR}$).
4. **Idea 4 (M15 Major Structural Failed Auction):** Failed Test B & E (net $-0.0125\text{ ATR}$).
5. **Idea 6 (M15 Asian Range Sweep):** Failed Test B & D (net $-0.0245\text{ ATR}$).
6. **Idea 9 (H1/H4 24-Hour False Breakout Trap):** Failed Test B (net $-0.0150\text{ ATR}$).
7. **Idea 10 (H1 False Breakout with $Z=0$ Exit):** Failed Test B.
8. **Idea 12 (H4 False Breakout Trap under `RULES_v2.md`):** Failed Test B (net $-0.0260\text{ ATR}$).
9. **Idea 15 (H4 Sweep 4-Point Quality Score on PDH/PDL):** Failed development pass lines; no edge over random.
10. **Idea 16 (H1 Overlap Sweep of PDH/PDL with 60% Wick):** Failed all 5 pass lines on hold-out (net $-0.0760\text{ R}$; only 15.6% win rate vs 50-pip target).
11. **Idea 17 (AUDJPY Multi-Level H1/H4 Sweep):** Failed Tests A through E (net $-0.1198\text{ ATR}$).

---

## 6. Items Not Found or Unsure

1. **News Blackout Source (Item 16):** Completely **NOT FOUND**. There is no economic calendar feed, table, or CSV anywhere in the codebase.
2. **Fractal Setting $L=3, R=3$ (Item 11):** **NOT FOUND** in any existing committed code or rules file. All committed code uses $L=2, R=2$.
3. **Maximum Stop Distance Limit in Proposed Flowchart (Item 14):** **NOT FOUND**. While Idea 16 limited stops to $2.0\times\text{ATR}$, the proposed H1 flowchart omitted any cap on initial stop distance.
