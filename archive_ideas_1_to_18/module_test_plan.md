# Module-by-Module Test Plan: Idea 12 (H4 False-Breakout Trap)

**Date:** 2026-11-16  
**Status:** FROZEN PLAN (Pre-registered before running any test)  
**Target Model:** Idea 12 (H4 False-Breakout Trap under `RULES_v2.md`)  
**Strict Rule:** Each data slice is used by ONE module and looked at ONE time. No re-testing, no tuning.

---

## 1. List of All Modules in Idea 12

Based on `RULES_v2.md` (Section 3), `app/entry/entry_rules.py`, and `app/exit/exit_rules.py`, Idea 12 consists of the following distinct components:

1. **Module 1: Core Entry Signal (24-Hour Breakout Trap)**
   - Pokes outside the prior 24-hour reference fence (lookback = 6 H4 candles) and closes back inside.
   - Pokes floor and closes above &rarr; Bullish Trap (+1).
   - Pokes ceiling and closes below &rarr; Bearish Trap (-1).
   - If both fences are poked, signal is canceled.

2. **Module 2: Filter 1 — Market Regime Shield (Autocorrelation $\rho < 0$)**
   - 24-hour rolling direction memory: $\rho = \text{direction\_memory}(\text{close}, \text{window}=6)$.
   - Only allows trades when $\rho < 0$ (elastic trampoline regime). Drops signals when $\rho \ge 0$.

3. **Module 3: Filter 2 — Cost Toll & Rollover Guard**
   - Checks if entry spread is small: $\text{spread} \times \text{point} / \text{ATR}(14) \le 0.15$ (max cost ratio 15%).
   - Blackout guard: entry candle cannot open in broker server hours 0 or 1.

4. **Module 4: Stop-Loss Module (1.5 $\times$ ATR)**
   - Placed at $1.5 \times \text{ATR}(14)$ from entry price.
   - Checked FIRST on each candle. If open gaps past stop, fills at open.

5. **Module 5: Profit Target / Equilibrium Exit ($z = 0$)**
   - Takes profit at candle close when rolling 6-period z-score reaches 0 ($z \ge 0$ for long, $z \le 0$ for short).

6. **Module 6: Time-Limit Exit (6 H4 Candles / 24 Hours)**
   - If trade has been open for 6 H4 candles without hitting stop or target, forcefully exits at the close of candle 6.

7. **Module 7: Cost & Friction Model (Spread Toll with 1.25$\times$ Margin)**
   - Evaluates whether the gross profit beats transaction costs: $\text{Gross} - 1.25 \times \text{spread\_first} > 0$.

*(Note on Break-even: In `RULES_v2.md` and `app/exit/exit_rules.py`, break-even stops are explicitly NOT implemented: `"NOT implemented: break-even stops and trailing stops"`. Thus, break-even is not an active module of Idea 12 and is not tested here).*

---

## 2. Chronological Data Slices (No Overlap)

The complete available development dataset for all 6 pairs (EURUSD, GBPUSD, USDCHF, USDCAD, NZDUSD, EURJPY) on H4 spans from **2022-12-01 00:00:00 to 2025-09-12 20:00:00** (before the 2025-09-14 hold-out cutoff).

The dataset is partitioned into **7 strictly non-overlapping, chronological slices**, one per module:

| Slice | Module Tested | Start Date | End Date | Duration | Expected Signals |
| :--- | :--- | :---: | :---: | :---: | :---: |
| **Slice 1** | Module 1: Core Entry Signal | 2022-12-01 00:00 | 2023-04-20 23:59 | ~4.7 mos | ~452 signals |
| **Slice 2** | Module 2: Filter 1 (Regime $\rho < 0$) | 2023-04-21 00:00 | 2023-09-10 23:59 | ~4.7 mos | ~445 signals |
| **Slice 3** | Module 3: Filter 2 (Cost Toll Guard) | 2023-09-11 00:00 | 2024-01-31 23:59 | ~4.7 mos | ~423 signals |
| **Slice 4** | Module 4: Stop-Loss (1.5 ATR) | 2024-02-01 00:00 | 2024-06-20 23:59 | ~4.7 mos | ~386 signals |
| **Slice 5** | Module 5: Target Exit ($z = 0$) | 2024-06-21 00:00 | 2024-11-10 23:59 | ~4.7 mos | ~442 signals |
| **Slice 6** | Module 6: Time Limit (6 candles) | 2024-11-11 00:00 | 2025-04-05 23:59 | ~4.7 mos | ~421 signals |
| **Slice 7** | Module 7: Cost & Friction Model | 2025-04-06 00:00 | 2025-09-12 20:00 | ~5.2 mos | ~501 signals |

*Total development signals across all slices: 3,070.*  
*Each slice contains ~400–500 signals, providing strong statistical power.*

---

## 3. Test Designs and Objective Pass Lines

### Test 1: Core Entry Signal (Raw 24h Trap)
- **Slice:** Slice 1 (2022-12-01 to 2023-04-20).
- **Design:** Measure the move in the trade direction (in ATR) at a fixed horizon of **6 H4 candles (24 hours)** with **no stop-loss** and **no profit target**.
  - Entry: Open of candle $i+1$.
  - Exit: Close of candle $i+6$.
  - $\text{Move} = \text{direction} \times (\text{close}[i+6] - \text{open}[i+1]) / \text{ATR}(14)_i$.
- **Pass Line:**
  1. Average move > 0.0 ATR.
  2. 95% bootstrap confidence interval (2,000 resamples) lower bound > 0.0 ATR.
  3. Luck chance (5,000 random-direction coin flips, seed 42) < 0.05 (5%).
  4. Positive in at least 4 of 6 pairs.

---

### Test 2: Filter 1 — Market Regime Shield ($\rho < 0$)
- **Slice:** Slice 2 (2023-04-21 to 2023-09-10).
- **Design:** Compare filtered vs. unfiltered signals on the same slice at the 6-candle horizon (no stop, no target).
  - Unfiltered: Raw 24h trap signals.
  - Filtered: Only traps where $\rho < 0$.
  - Report number of signals removed by the filter.
- **Pass Line:**
  1. Mean move of Filtered signals > Mean move of Unfiltered signals.
  2. The difference ($\Delta = \text{mean}_{\text{filtered}} - \text{mean}_{\text{unfiltered}}$) has a 95% bootstrap CI whose lower bound > 0.0 ATR (gain is statistically significant beyond noise).

---

### Test 3: Filter 2 — Cost Toll & Rollover Guard
- **Slice:** Slice 3 (2023-09-11 to 2024-01-31).
- **Design:** Compare filtered vs. unfiltered signals on the same slice at the 6-candle horizon (no stop, no target).
  - Unfiltered: Signals passing the regime shield ($\rho < 0$).
  - Filtered: Signals passing both the regime shield and the toll guard ($\text{spread} \le 15\%$ ATR and non-blackout hour).
  - Report number of signals removed.
- **Pass Line:**
  1. Mean move of Filtered signals > Mean move of Unfiltered signals.
  2. The difference ($\Delta = \text{mean}_{\text{filtered}} - \text{mean}_{\text{unfiltered}}$) has a 95% bootstrap CI whose lower bound > 0.0 ATR.

---

### Test 4: Stop-Loss Module (1.5 $\times$ ATR)
- **Slice:** Slice 4 (2024-02-01 to 2024-06-20).
- **Design:** Tested with **RANDOM entries** (random direction $\pm 1$, seed 42, at identical entry timestamps), so entry quality cannot mask or distort the stop-loss effect.
  - Stop OFF: Hold random trade for 6 H4 candles (exit at close), no stop.
  - Stop ON: Hold random trade up to 6 H4 candles with 1.5 ATR stop loss active (checked first; fills at stop, or open if gap).
- **Pass Line:**
  1. Mean outcome with Stop ON > Mean outcome with Stop OFF (reduces tail risk and improves expectancy).
  2. The improvement ($\Delta = \text{mean}_{\text{ON}} - \text{mean}_{\text{OFF}}$) has a 95% bootstrap CI whose lower bound > 0.0 ATR.

---

### Test 5: Profit Target / Equilibrium Exit ($z = 0$)
- **Slice:** Slice 5 (2024-06-21 to 2024-11-10).
- **Design:** Tested with **RANDOM entries** (random direction $\pm 1$, seed 42, at identical entry timestamps).
  - Target OFF: Hold random trade up to 6 H4 candles with 1.5 ATR stop loss active.
  - Target ON: Hold random trade up to 6 H4 candles with 1.5 ATR stop loss AND $z = 0$ equilibrium exit active (exits at close when $z$ reaches 0).
- **Pass Line:**
  1. Mean outcome with Target ON > Mean outcome with Target OFF.
  2. The improvement ($\Delta = \text{mean}_{\text{ON}} - \text{mean}_{\text{OFF}}$) has a 95% bootstrap CI whose lower bound > 0.0 ATR.

---

### Test 6: Time-Limit Module (6 H4 Candles / 24 Hours)
- **Slice:** Slice 6 (2024-11-11 to 2025-04-05).
- **Design:** Tested with **RANDOM entries** (random direction $\pm 1$, seed 42, at identical entry timestamps).
  - Time Limit OFF: Allow trades with 1.5 ATR stop and $z = 0$ target to stay open up to 24 H4 candles (96 hours).
  - Time Limit ON: Force exit at close of candle 6 (24 hours).
- **Pass Line:**
  1. Mean outcome with Time Limit ON > Mean outcome with Time Limit OFF.
  2. The improvement ($\Delta = \text{mean}_{\text{ON}} - \text{mean}_{\text{OFF}}$) has a 95% bootstrap CI whose lower bound > 0.0 ATR.

---

### Test 7: Cost & Friction Model (1.25$\times$ Spread Toll)
- **Slice:** Slice 7 (2025-04-06 to 2025-09-12).
- **Design:** Run the full Idea 12 integrated model on Slice 7 with actual trade execution.
  - Measure Gross outcome, `spread_first`, swap fees, and Margin Net: $\text{Gross} - 1.25 \times \text{spread\_first} - \text{swap}$.
- **Pass Line:**
  1. Margin Net outcome > 0.0 ATR (the gross edge survives the broker's spread plus the 25% safety margin).

---

## 4. Execution Integrity Protocol
- No tests will be executed until the user explicitly responds with `"go"`.
- Once approved, each test runs ONCE on its assigned slice. Slices are permanently consumed.
- Final hold-out data ($\ge 2025-09-14$) is NEVER loaded or touched.
