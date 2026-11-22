# IDEA 17 EVALUATION REPORT (k=17)

**Strategy:** H1 Entry with H4 Levels Sweep Reversal  
**Pair:** AUDJPY  
**Timeframe:** H1 entry, H4 levels  
**Data Period:** Development data only (2022-10-03 to 2025-09-12, 18,339 H1 bars)  
**Rules Reference:** RULES_v3_money.md (Sections 4 to 9), evaluated under RULES_v2.md (k=17)  

---

## 1. Executive Summary & Verdict

| Metric | Result | Pass Requirement | Pass/Fail |
| :--- | :---: | :---: | :---: |
| **Total Trades** | **203** | $\ge 300$ trades | **FAIL (Test E)** |
| **Gross Outcome** | **+0.0197 ATR** | $> 0$ ATR | - |
| **Cost (1.25x Spread)** | **0.1395 ATR** | Real spread $\times 1.25$ | - |
| **Net Outcome (Gross - Cost)** | **-0.1198 ATR** | $> 0$ ATR | **FAIL (Test B)** |
| **Swap (Separate Number)** | **-0.0003 ATR** (+0.00 pips) | Explicitly reported | - |
| **Test A (Pattern Exists)** | [-0.1134, +0.1505] ATR | Lower bound $> 0$ (99.71% CI) | **FAIL (Test A)** |
| **Test B (Beats Costs)** | **-0.1546 ATR** | Net $> 0$ | **FAIL (Test B)** |
| **Test C (Beats Random)** | **30.15%** | $\ge 99.94%$ (10,000 runs) | **FAIL (Test C)** |
| **Test D (Repeats)** | Quarters: 50% | $\ge 4$ pairs & $\ge 70\%$ quarters | **FAIL (Test D)** |
| **Test E (Enough Data)** | **203 trades** | $\ge 300$ trades | **FAIL (Test E)** |

**VERDICT: NOT ENOUGH DATA: only 203 trades (need 300)**  
*Idea 17 is CLOSED per RULES_v3_money.md Section 7 and RULES_v2.md. No tuning, re-running, or Test F.*

---

## 2. Trade Counts & Performance by Pair

| Symbol | Trades | Gross Outcome (ATR) | Cost (1.25x Spread) | Swap (ATR) | Net Outcome (ATR) | Win Rate (Target Hits) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **AUDJPY** | **203** | **+0.0197** | **0.1395** | **-0.0003** | **-0.1198** | **34.5%** |
| **Total** | **203** | **+0.0197** | **0.1395** | **-0.0003** | **-0.1198** | **34.5%** |

### Exit Reasons Breakdown:
- **Stop Loss Touched:** 132 (65.0%)
- **Stop Loss Gap:** 1 (0.5%)
- **Target Touched:** 67 (33.0%)
- **Target Gap:** 3 (1.5%)
- **12-Candle Time Exit:** 0 (0.0%)

---

## 3. Results by Level Type (Information Only)

> [!NOTE]
> Per user instructions, this split is provided for information only and was NOT used for any trading decision.

| Level Type | Trades | Gross Outcome (ATR) | Cost (ATR) | Net Outcome (ATR) | Swap (ATR) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Daily Only** | 37 | +0.1081 | 0.1443 | -0.0362 | +0.0038 |
| **H4 Swing Only** | 85 | -0.0144 | 0.1399 | -0.1543 | -0.0022 |
| **Both (Multi-Level)** | 81 | +0.0151 | 0.1368 | -0.1217 | -0.0002 |

---

## 4. Tests A to E Pass Line Audit (k = 17)

- **Test A (Pattern Exists): FAIL**
  - Resampling 20,000 whole calendar weeks (with year) at confidence $(100 - 5/17)\% = 99.71\%$.
  - 99.71% Confidence Range: **-0.1134 to +0.1505 ATR**.
  - Lower bound is $\le 0$ (-0.1134 ATR).

- **Test B (Beats Costs): FAIL**
  - Real spread $\times 1.25$ safety margin.
  - Average Gross Outcome: **+0.0197 ATR**.
  - Average Cost ($1.25 \times \text{Spread}$): **0.1395 ATR**.
  - Net Margin: **-0.1546 ATR** (Must be $> 0$).

- **Test C (Beats Random Directions): FAIL**
  - 10,000 random-direction runs with mirrored opposite execution under identical stop and target sizing.
  - Beat fraction: **30.15%** (Need $(100 - 1/17)\% = 99.94\%$).

- **Test D (Repeats Across Pairs & Quarters): FAIL**
  - Single pair test (AUDJPY): Positive pairs = 1/1.
  - Positive Quarters Share: **50.0%** (Need $\ge 70\%$).

- **Test E (Enough Data): FAIL**
  - Sample size: **203 trades** (Need $\ge 300$ trades).

---

## 5. No-Lookahead Verification Results

- **Check 1 (ATR Percentile Window): PASS**
  - Window strictly spans the last 250 past completed candles `[t-250 : t-1]`.
  - Current candle `t` and future candles `t+1...` are 100% excluded.
- **Check 2 (H4 Swing Level Discovery): PASS**
  - An H4 swing at bar $j$ requires 2 lower highs on left and 2 on right ($j-2, j-1, j, j+1, j+2$).
  - The level is strictly withheld until candle $j+2$ closes ($+12$ hours from swing bar open).
  - Verified: No H1 candle before `time[j+2] + 4h` accessed or swept any H4 swing.
- **Check 3 (Cutoff Invariance): PASS**
  - Evaluated at multiple test candles across development data.
  - Signal emitted on truncated data $1 \dots t$ is 100% identical in timestamp, direction, ATR, and level price to the full-dataset signal at $t$.

---

## 6. Swap Reporting (Separate Accounting)

- **MT5 Broker Rates (AUDJPY):**
  - `swap_long` = **+8.87 points** (+0.89 pips / night)
  - `swap_short` = **-11.79 points** (-1.18 pips / night)
  - Triple swap charged on Wednesday night rollover (Thursday 00:00 server).
- **Observed Trade Holding:**
  - Most trades hit 0.5 ATR stop or 1.0 ATR target within 1 to 4 hours.
  - Very few trades crossed hour 0 rollover.
  - Total nights held across all 203 trades: 12 rollover nights.
  - Average swap impact: **-0.0003 ATR** (+0.00 pips).
