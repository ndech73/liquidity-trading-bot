# RULES_v4_h4_reversion.md - Complete Specification of the H4 Statistical Mean-Reversion Strategy

**Date Written:** 2026-11-20  
**Status:** FROZEN BEFORE TESTING (k = 21).  
**Constraint:** Sections 1 through 9 are permanently locked. No parameter, timeframe, pair selection, cost rule, or data window may be altered after reviewing test outputs.

---

## 1. Scope, Purpose & Core Principles

This specification formalizes the **H4 Statistical Mean-Reversion Strategy** (designated **Idea 21**, cumulative counter $k = 21$) into a deterministic, mathematical set of rules.

### Core Principles
1. **Mathematical Objectivity:** Every rule is defined strictly in terms of statistics, linear algebra, and calculus. Zero subjective patterns or discretionary chart drawings.
2. **Realistic Friction Modeling:** All performance is evaluated net of broker bid/ask spread (multiplied by a $1.25\times$ safety buffer), overnight swap financing, and pair-specific pip values.
3. **Pure ATR Measurement:** Outlier dollar profits driven by high volatility or large lot sizes are invalid for edge detection. Every outcome and cost is measured strictly in units of normalized volatility: $\text{ATR}(14)$.
4. **Strict Isolation of Data:** The strategy must be tested exclusively on uncontaminated historical data. Any data used during strategy discovery, parameter tuning, or hold-out verification is strictly blacklisted.

---

## 2. Data Window, Archives & Instrument Scope

### 2.1 Allowed Historical Data Partition
* **Permitted Historical Window:** **2022-10-01 00:00:00 to 2025-04-13 23:59:59 (Broker Server Time)**.
* **Warm-Up Allowance:** The first 24 H4 bars prior to 2022-10-01 (or starting from 2022-10-01 with the first valid signal occurring at bar 24) are strictly utilized for rolling indicator calibration ($\mu_{24}, \sigma_{24}, \text{ATR}_{14}$).

### 2.2 Date Range of Earlier Archive & Overlap Disclosure
* In previous discussion turns, the term "parquet archive" was used loosely to refer to the project's local historical candle database stored in `backend/data_files/` (consisting of broker-exported CSV files `_H1.csv`, `_H4.csv`, and `_M15.csv`).
* **Date Range of the Earlier Local Archive:**
  * For H4 and H1 files: **2022-10-03 00:00:00 to 2025-09-12 20:00:00**.
  * For M15 files: **2022-10-14 00:00:00 to 2026-09-14 00:00:00**.
  * The earlier fixed 10-pip sniper simulation conducted on this archive spanned **2022-11-30 to 2025-09-12** (497 active trading days).
* **Overlap Statement:**
  * **YES, IT OVERLAPS.** The proposed development window (**2022-10-01 to 2025-04-13**) directly overlaps with the earlier archive; in fact, it is an exact chronological subset (the first 2.5 years) of that archive. While it strictly excludes the tuning period (post April 14, 2025) and the hold-out period, the historical data itself has been parsed during earlier project ideas.

### 2.3 Strictly Banned / Contaminated Data (Zero Access Permitted)
1. **The Discovery / Tuning Period (2025-04-14 to 2026-11-20):**
   * *Reason:* The preliminary 2,500-bar H4 simulation ($+\$518.16$) was evaluated on candles spanning April 14, 2025 to November 20, 2026. This data has already been seen by the model and is contaminated.
2. **The Formal Cold Hold-Out Period (2025-09-14 to 2026-09-13):**
   * *Reason:* Established in `RULES.md` and `RULES_v4.md` as the untouched final hold-out. It must never be touched during development or calibration.

### 2.4 Eligible Currency Pairs & First H4 Candle Dates (15 Pairs)
All currency pairs with available H4 broker data must be evaluated as an aggregate portfolio. Cherry-picking or removing losing pairs is forbidden.

The table below lists all 15 eligible pairs, the source file in our repository, the exact date of the first available H4 candle, the last available candle date, and the total bar count:

| # | Pair | Data Source | First H4 Candle Date | Last H4 Candle Date | Total H4 Bars |
| :- | :--- | :--- | :--- | :--- | :--- |
| 1 | **AUDJPY** | `backend/data_files/AUDJPY_H4.csv` | **2022-10-03 00:00:00** | 2025-09-12 20:00:00 | 4,591 |
| 2 | **AUDUSD** | `backend/data_files/AUDUSD_H4.csv` | **2022-10-03 00:00:00** | 2025-09-12 20:00:00 | 4,591 |
| 3 | **CADJPY** | `backend/data_files/CADJPY_H4.csv` | **2022-10-03 00:00:00** | 2025-09-12 20:00:00 | 4,591 |
| 4 | **EURCAD** | `backend/data_files/EURCAD_H4.csv` | **2022-10-03 00:00:00** | 2025-09-12 20:00:00 | 4,591 |
| 5 | **EURGBP** | `backend/data_files/EURGBP_H4.csv` | **2022-10-03 00:00:00** | 2025-09-12 20:00:00 | 4,591 |
| 6 | **GBPCHF** | `backend/data_files/GBPCHF_H4.csv` | **2022-10-03 00:00:00** | 2025-09-12 20:00:00 | 4,591 |
| 7 | **GBPJPY** | `backend/data_files/GBPJPY_H4.csv` | **2022-10-03 00:00:00** | 2025-09-12 20:00:00 | 4,591 |
| 8 | **NZDJPY** | `backend/data_files/NZDJPY_H4.csv` | **2022-10-03 00:00:00** | 2025-09-12 20:00:00 | 4,591 |
| 9 | **USDJPY** | `backend/data_files/USDJPY_H4.csv` | **2022-10-03 00:00:00** | 2025-09-12 20:00:00 | 4,591 |
| 10 | **GBPUSD** | `backend/data_files/GBPUSD_M15.csv` (resampled H4) | **2022-10-14 00:00:00** | 2026-09-11 20:00:00 | 6,049 |
| 11 | **USDCHF** | `backend/data_files/USDCHF_M15.csv` (resampled H4) | **2022-10-14 00:00:00** | 2026-09-11 20:00:00 | 6,046 |
| 12 | **EURUSD** | `backend/data_files/EURUSD_M15.csv` (resampled H4) | **2022-10-19 00:00:00** | 2026-09-11 20:00:00 | 6,031 |
| 13 | **USDCAD** | `backend/data_files/USDCAD_M15.csv` (resampled H4) | **2022-10-20 00:00:00** | 2026-09-11 20:00:00 | 6,024 |
| 14 | **EURJPY** | `backend/data_files/EURJPY_M15.csv` (resampled H4) | **2022-10-21 00:00:00** | 2026-09-11 20:00:00 | 6,020 |
| 15 | **NZDUSD** | `backend/data_files/NZDUSD_M15.csv` (resampled H4) | **2022-11-30 00:00:00** | 2026-09-11 20:00:00 | 5,816 |

---

## 3. Entry Module Specification

Signals are evaluated at the discrete close of every completed H4 candle $t$. If confirmed, execution occurs at the exact open of candle $t+1$.

### 3.1 Stretch Calculation (Statistical Z-Score)
For each currency pair, price displacement is measured using a rolling 24-period window ($N = 24$ bars $\times 4\text{ hours} = 96\text{ trading hours}$, representing four 24-hour trading days):

1. **Rolling Mean ($\mu_{24,t}$):**
   $$\mu_{24,t} = \frac{1}{24} \sum_{i=0}^{23} C_{t-i}$$
   where $C_{t-i}$ is the closing price of candle $t-i$.

2. **Rolling Sample Standard Deviation ($\sigma_{24,t}$):**
   $$\sigma_{24,t} = \sqrt{\frac{1}{23} \sum_{i=0}^{23} (C_{t-i} - \mu_{24,t})^2}$$

3. **Statistical Stretch ($Z_t$):**
   $$Z_t = \frac{C_t - \mu_{24,t}}{\sigma_{24,t}}$$

4. **Displacement Threshold:**
   * Potential Long Setup: $Z_t \le -2.000$ (price is at least 2 sample standard deviations below its 4-day rolling mean).
   * Potential Short Setup: $Z_t \ge +2.000$ (price is at least 2 sample standard deviations above its 4-day rolling mean).

### 3.2 Exact Definition of "Reversal Candle"
A candle is classified as a directional reversal candle if and only if the closing price confirms re-engagement in the direction of mean reversion:
* **For Long ($Z_t \le -2.000$):**
  $$\text{Close}_t > \text{Open}_t$$
  The candle must close strictly higher than its open (bullish body).
* **For Short ($Z_t \ge +2.000$):**
  $$\text{Close}_t < \text{Open}_t$$
  The candle must close strictly lower than its open (bearish body).
* **Doji Invalidation:** If $\text{Close}_t == \text{Open}_t$, the candle is rejected; no entry is permitted.

### 3.3 Exact Definition of "Velocity"
Velocity is defined as the discrete first derivative of price with respect to time over a 1-bar step ($\Delta t = 1$ H4 bar):
$$\text{velocity}_t = \frac{dP}{dt} \approx \frac{C_t - C_{t-1}}{\Delta t} = C_t - C_{t-1}$$

* **For Long:**
  $$\text{velocity}_t > 0 \iff C_t > C_{t-1}$$
  Price velocity must be strictly positive.
* **For Short:**
  $$\text{velocity}_t < 0 \iff C_t < C_{t-1}$$
  Price velocity must be strictly negative.

### 3.4 Cross-Sectional Ranking & Conflict Resolution
When multiple currency pairs simultaneously satisfy $|Z_t| \ge 2.000$, the reversal candle rule, and the directional velocity rule on bar $t$:
1. **Primary Selection Criterion:** Rank all qualifying candidate pairs by absolute Z-score $|Z_t|$ in descending order:
   $$\text{Selected Pair} = \arg\max_{s \in \text{Candidates}} |Z_{s,t}|$$
2. **Tie-Breaker:** If two or more pairs possess identical $|Z_t|$ up to 4 decimal places, the pair with the highest volatility-normalized velocity is selected:
   $$\text{Tie-Breaker} = \arg\max_{s} \frac{|\text{velocity}_{s,t}|}{\text{ATR}_{s,t}}$$
3. **Portfolio Concurrency Rule:** Maximum **1 active trade portfolio-wide**.
   * If an active trade is open on any pair, all subsequent signals across all 15 pairs are skipped until the active trade is completely exited.

### 3.5 Execution Timing
* **Signal Timestamp:** Close of candle $t$.
* **Execution Timestamp:** Open of candle $t+1$.
* **Execution Price:** Raw open price $O_{t+1}$ plus adverse spread friction.

---

## 4. Exit Module Specification

All exit parameters are scaled dynamically by the 14-period Average True Range ($\text{ATR}_{14,t}$) calculated on H4 candles up to and including signal candle $t$.

### 4.1 Closed-Candle Ratchet Rule (Strict Lag Axiom)
* **Axiom:** **Breakeven triggers, runner floor activations, and trailing stop updates are decided ONLY from candles that have already closed.**
* **Next-Candle Application:** A new stop level applies strictly from the **NEXT candle** (candle $k+1$).
* **Intrabar Prohibition:** A stop level is **NEVER** raised or tightened in the same candle whose price movement qualified it. During any active candle $k$, only the stop price established at or before the close of candle $k-1$ is active and enforceable.

### 4.2 Initial Protective Stop Loss
* **Distance:** $0.50 \times \text{ATR}_{14,t}$ from entry price $P_{\text{entry}} = O_{t+1}$.
* **Long Stop Price:**
  $$P_{\text{stop, initial}} = P_{\text{entry}} - (0.50 \times \text{ATR}_{14,t})$$
* **Short Stop Price:**
  $$P_{\text{stop, initial}} = P_{\text{entry}} + (0.50 \times \text{ATR}_{14,t})$$

### 4.3 Dynamic Breakeven Trigger and Lock
* **Evaluation:** Evaluated at the **close** of candle $k$.
* **Trigger Condition:** Candle $k$'s favorable price extreme reaches or exceeds $+0.30 \times \text{ATR}_{14,t}$ from entry:
  * Long: $\text{High}_k \ge P_{\text{entry}} + (0.30 \times \text{ATR}_{14,t})$
  * Short: $\text{Low}_k \le P_{\text{entry}} - (0.30 \times \text{ATR}_{14,t})$
* **Stop Ratchet (Effective at Open of Candle $k+1$):**
  * Long: $P_{\text{stop}} \leftarrow \max(P_{\text{stop}}, P_{\text{entry}} + 0.05 \times \text{ATR}_{14,t})$
  * Short: $P_{\text{stop}} \leftarrow \min(P_{\text{stop}}, P_{\text{entry}} - 0.05 \times \text{ATR}_{14,t})$
* **Non-Reversible Ratchet Rule:** Once adjusted, a stop loss can never be widened or moved backward.

### 4.4 Anti-Early Exit Guard and Runner Trailing
* **Evaluation:** Evaluated at the **close** of candle $k$.
* **Target / Runner Trigger:** Candle $k$'s favorable price extreme reaches or exceeds $+0.60 \times \text{ATR}_{14,t}$:
  * Long: $\text{High}_k \ge P_{\text{entry}} + (0.60 \times \text{ATR}_{14,t})$
  * Short: $\text{Low}_k \le P_{\text{entry}} - (0.60 \times \text{ATR}_{14,t})$
* **Anti-Early Exit Rule:** Premature exits triggered by secondary indicator oscillations prior to reaching $+0.60 \times \text{ATR}_{14,t}$ are strictly prohibited. The trade must be allowed to either hit its active stop loss, lock breakeven, or achieve the runner threshold.
* **Profit Floor (Effective at Open of Candle $k+1$):**
  * Long Floor: $P_{\text{floor}} = P_{\text{entry}} + (0.50 \times \text{ATR}_{14,t})$
  * Short Floor: $P_{\text{floor}} = P_{\text{entry}} - (0.50 \times \text{ATR}_{14,t})$
* **Trailing Pullback Distance (Effective at Open of Candle $k+1$):**
  * Long Trailing Stop: $P_{\text{trail}} = \text{Peak High}_{\le k} - (0.25 \times \text{ATR}_{14,t})$
  * Short Trailing Stop: $P_{\text{trail}} = \text{Peak Low}_{\le k} + (0.25 \times \text{ATR}_{14,t})$
* **Active Stop in Runner Mode (Starting at Candle $k+1$):**
  * Long: $P_{\text{stop}} \leftarrow \max(P_{\text{stop}}, P_{\text{floor}}, P_{\text{trail}})$
  * Short: $P_{\text{stop}} \leftarrow \min(P_{\text{stop}}, P_{\text{floor}}, P_{\text{trail}})$

### 4.5 Maximum Hold Time (Time-Based Invalidation)
* **Maximum Duration:** **12 completed H4 candles** (exactly 48 trading hours).
* If neither the protective stop loss nor the trailing stop has terminated the trade within 12 candles, the position is closed at the exact close of the 12th candle ($C_{t+12}$).

---

## 5. Intrabar Execution Hierarchy (Stop-First Protocol)

Because all stop adjustments take effect strictly at the start of the *next* candle, intrabar ambiguity within candle $k$ is eliminated:

```mermaid
flowchart TD
    A["Bar k Opens with Active Stop from Candle k-1"] --> B{"Open gaps beyond Stop?"}
    B -->|Yes| C["Adverse Gap Fill at Open Price (Trade Terminated)"]
    B -->|No| D{"Low <= Stop (Long) or High >= Stop (Short)?"}
    D -->|Yes| E["Stop Loss Exit at Active Stop Price (Trade Terminated)"]
    D -->|No| F["Bar k Completes without Stop Hit"]
    F --> G{"Bars Held == 12?"}
    G -->|Yes| H["Time Exit at Candle k Close"]
    G -->|No| I["Evaluate Bar k Close: Peak Excursion >= +0.30 or +0.60 ATR?"]
    I -->|Yes| J["Calculate New Ratchet Stop for Bar k+1"]
    I -->|No| K["Maintain Current Stop for Bar k+1"]
    J --> L["Advance to Bar k+1"]
    K --> L
```

### Deterministic Rules:
1. **Adverse Gap Check:** If candle open $O_k$ gaps past the active stop ($O_k \le P_{\text{stop}}$ for Long, $O_k \ge P_{\text{stop}}$ for Short), exit immediately at $O_k$.
2. **Stop Checked FIRST:** If $L_k \le P_{\text{stop}}$ (Long) or $H_k \ge P_{\text{stop}}$ (Short), the stop loss is executed at $P_{\text{stop}}$. The trade terminates immediately.
3. **No Same-Candle Conflict:** A candle that pushes into breakeven or runner territory cannot raise the stop to protect itself on that same candle. The higher stop takes effect only for candle $k+1$.

---

## 6. Rollover Blackout Hours

Broker rollover exhibits extreme illiquidity, spread widening, and artificial tick volatility.
* **Blackout Hours:** **Server Hours 00:00 and 01:00**.
* **Signal Prohibition:** Any H4 candle whose close timestamp falls at server hour 00:00 or 01:00 cannot generate a valid entry signal.
* **Execution Prohibition:** No trade entry may be executed at open of server hours 00:00 or 01:00.
* **Existing Positions:** Active trades continue to be monitored through rollover hours, subjecting open stops to real market spreads.

---

## 7. Cost Accounting, Pip Values & Overnight Swap Rates

### 7.1 Broker Spread Toll ($1.25\times$ Multiplier)
* Every trade pays the real recorded spread at the entry candle, inflated by a **$1.25\times$ safety margin** to account for live slippage:
  $$\text{Cost}_{\text{spread}} = \frac{\text{Spread}_{\text{entry}} \times 1.25}{\text{ATR}_{14,t}}$$

### 7.2 Exact Contract Specifications & Pip Values
Pip values differ across quote currencies. For a standard 1.0 lot ($100,000$ units), tick values from the MT5 broker terminal are:

| Currency Pair | Base / Quote | Digits | Point Size | 1 Pip Size | MT5 Tick Value (1.0 Lot) | USD Pip Value (0.10 Lot) |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **EURUSD** | EUR / USD | 5 | $10^{-5}$ | $0.00010$ | $\$1.0000$ / pt | **$\$1.00$** |
| **GBPUSD** | GBP / USD | 5 | $10^{-5}$ | $0.00010$ | $\$1.0000$ / pt | **$\$1.00$** |
| **AUDUSD** | AUD / USD | 5 | $10^{-5}$ | $0.00010$ | $\$1.0000$ / pt | **$\$1.00$** |
| **NZDUSD** | NZD / USD | 5 | $10^{-5}$ | $0.00010$ | $\$1.0000$ / pt | **$\$1.00$** |
| **USDCHF** | USD / CHF | 5 | $10^{-5}$ | $0.00010$ | $\$1.1875$ / pt | **$\$1.19$** |
| **GBPCHF** | GBP / CHF | 5 | $10^{-5}$ | $0.00010$ | $\$1.1875$ / pt | **$\$1.19$** |
| **EURJPY** | EUR / JPY | 3 | $10^{-3}$ | $0.010$ | $\$0.6287$ / pt | **$\$0.63$** |
| **USDJPY** | USD / JPY | 3 | $10^{-3}$ | $0.010$ | $\$0.6287$ / pt | **$\$0.63$** |
| **AUDJPY** | AUD / JPY | 3 | $10^{-3}$ | $0.010$ | $\$0.6287$ / pt | **$\$0.63$** |
| **CADJPY** | CAD / JPY | 3 | $10^{-3}$ | $0.010$ | $\$0.6287$ / pt | **$\$0.63$** |
| **GBPJPY** | GBP / JPY | 3 | $10^{-3}$ | $0.010$ | $\$0.6287$ / pt | **$\$0.63$** |
| **NZDJPY** | NZD / JPY | 3 | $10^{-3}$ | $0.010$ | $\$0.6287$ / pt | **$\$0.63$** |
| **USDCAD** | USD / CAD | 5 | $10^{-5}$ | $0.00010$ | $\$0.6984$ / pt | **$\$0.70$** |
| **EURCAD** | EUR / CAD | 5 | $10^{-5}$ | $0.00010$ | $\$0.6984$ / pt | **$\$0.70$** |
| **EURGBP** | EUR / GBP | 5 | $10^{-5}$ | $0.00010$ | $\$1.3118$ / pt | **$\$1.31$** |

### 7.3 Overnight Financing (MT5 Swap Rates)
Swaps are deducted for each night held across the 00:00 server rollover:
$$\text{Cost}_{\text{swap}} = \frac{\sum_{\text{nights}} (\text{Swap Points} \times \text{Point Size})}{\text{ATR}_{14,t}}$$
* **Triple Swap Day:** Wednesday night (positions held across Wednesday midnight incur $3\times$ swap charges).

**Official MT5 Broker Swap Schedule:**

| Symbol | Long Swap (pts) | Short Swap (pts) | 3-Day Rollover Day |
| :--- | :--- | :--- | :--- |
| **EURUSD** | -7.70 | +2.00 | Wednesday |
| **GBPUSD** | -2.91 | -1.15 | Wednesday |
| **USDCHF** | +5.01 | -11.97 | Wednesday |
| **EURJPY** | +4.57 | -15.71 | Wednesday |
| **AUDUSD** | -1.35 | -0.90 | Wednesday |
| **USDJPY** | +4.05 | -24.71 | Wednesday |
| **USDCAD** | -1.17 | -2.98 | Wednesday |
| **NZDUSD** | -0.55 | -1.40 | Wednesday |
| **AUDJPY** | +8.87 | -11.79 | Wednesday |
| **CADJPY** | +2.36 | -5.67 | Wednesday |
| **EURCAD** | -4.68 | -0.53 | Wednesday |
| **EURGBP** | -3.48 | +0.06 | Wednesday |
| **GBPCHF** | +2.70 | -14.41 | Wednesday |
| **GBPJPY** | +5.03 | -28.31 | Wednesday |
| **NZDJPY** | +1.60 | -6.56 | Wednesday |

---

## 8. Performance Measurement in Normalized ATR

To prevent distortion from varying currency values, pair volatility differences, and non-USD quote currencies, **all results must be reported in normalized ATR units**:

1. **Gross Trade Outcome ($R_{\text{gross}}$):**
   $$R_{\text{gross}} = \frac{d \cdot (P_{\text{exit}} - P_{\text{entry}})}{\text{ATR}_{14,t}}$$
   where $d = +1$ for Long, $d = -1$ for Short.

2. **Net Trade Outcome ($R_{\text{net}}$):**
   $$R_{\text{net}} = R_{\text{gross}} - \text{Cost}_{\text{spread}} - \text{Cost}_{\text{swap}}$$

3. **Rejection of Dollar Metric:**
   * Dollar PnL is invalid as a pass/fail metric.
   * A strategy that makes money in USD by running massive winners on high-volatility pairs while losing consistently in normalized terms has zero statistical edge.

---

## 9. Formal Verification Protocol & Pass Marks (k = 21)

Every idea or parameter variation tested on the data increases the cumulative count $k$. For this evaluation, **$k = 21$**.

The pass marks below are mathematically fixed and cannot be loosened:

| Test | Question | Exact Mathematical Pass Line (for k = 21) |
| :--- | :--- | :--- |
| **Test A: Pattern Exists** | Is the gross outcome statistically above zero? | The $(100 - 5/21)\% = \mathbf{99.76\%}$ confidence interval of weekly mean gross ATR (generated via 20,000 whole-week resamples with year label) must be **entirely strictly positive ($> 0.000\text{ ATR}$)**. |
| **Test B: Beats Real Friction** | Does the edge survive broker spread and swap? | Mean Net Outcome across all trades: $$\mathbf{\bar{R}_{\text{net}} = \bar{R}_{\text{gross}} - (1.25 \times \text{Cost}_{\text{spread}} + \text{Cost}_{\text{swap}}) > 0.000\text{ ATR}}$$ |
| **Test C: Directional Edge** | Does the signal beat random direction assignment? | For every trade, calculate counterfactual outcome under identical exit rules. Across 10,000 random-direction Monte Carlo runs (coin-flip per trade), the real strategy average must beat at least $(100 - 1/21)\% = \mathbf{99.95\%}$ of runs (**$\ge 9,996$ of 10,000 runs**). |
| **Test D: Robust Consistency** | Does the pattern hold across pairs and regimes? | Mean gross outcome $> 0.000\text{ ATR}$ in at least $\mathbf{65\%}$ of tested pairs ($\ge 10$ of 15 pairs) **AND** in at least $\mathbf{70\%}$ of calendar quarters. |
| **Test E: Statistical Power** | Are there sufficient trades to trust the sample? | Total completed trades $\mathbf{N \ge 300}$. **If trades < 300, Test E fails, the idea is closed as inconclusive, and it is NOT re-run with more pairs or other changes.** |

---

## 10. Complete Historical Log of Earlier Attempts (Ideas 1 to 20)

Below is the complete, honest chronology of all parameter changes, strategy ideas, and test outcomes conducted across this project to date:

| Idea / Try | Date | Timeframe | Strategy Description & Parameter Changes | Outcome & Detailed Results | Verdict |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Idea 1** | 2022–2025 | M15 | Liquidity-sweep reversal event study. | Win rate 50.1%, no better than a coin flip. | **FAIL** |
| **Idea 2** | 2026-11-02 | M15 | Failed Auction: Sweep swing low & close > VAL (long) / sweep high & close < VAH (short); 8-bar fixed hold. | Gross $+0.061\text{ ATR}$ across 6 pairs, but spread cost $0.253\text{ ATR}$ created net $-0.192\text{ ATR}$. | **FAIL** (Failed B) |
| **Idea 3** | 2026-11-02 | M15 | Added 10:00–19:00 server session filter to Idea 2. | Cost dropped to $0.157\text{ ATR}$, but gross dropped to $+0.035\text{ ATR}$. EURJPY negative. | **FAIL** (Failed A, B, C, D) |
| **Idea 4** | 2026-11-02 | M15 | Major structural swing points (left=10, right=10 bars) instead of minor swings. | USD pairs positive ($+0.10$ to $+0.14\text{ ATR}$), but NZDUSD/EURJPY heavily negative; spread $0.233\text{ ATR}$ exceeded gain. | **FAIL** (Failed A, B, C) |
| **Idea 5** | 2026-11-02 | M15 | Session Momentum Breakout: sweep high/low & close outside Value Area. | EURJPY ($+0.055$) and GBPUSD ($+0.022$) positive, but aggregate gross $+0.040\text{ ATR}$ failed cost ($0.144\text{ ATR}$). | **FAIL** (Failed A, B, C, D) |
| **Idea 6** | 2026-11-02 | M15 | Asian Range Sweep at London Open (08:00–12:00 server time). | EURUSD $+0.047\text{ ATR}$ net, but GBPUSD/EURJPY trended adversely; aggregate cost $0.208\text{ ATR}$ ate edge. | **FAIL** (Failed A, B, C, D) |
| **Idea 7** | 2026-11-03 | M15 | Mathematical Mean Reversion: $|Z| \ge 2.0$, memory $\rho < 0$, acceleration brake, toll guard $\le 15\%$ ATR. | Cost cut to $0.123\text{ ATR}$. Passed C, D, E. Test A near zero ($-0.003\text{ ATR}$). Net negative. | **FAIL** (Failed A, B) |
| **Study** | 2026-11-03 | M15/H1/H4 | Cost Feasibility Study: Fee in ATR vs typical moves. | Proved M15 spread fee ($15\text{--}25\%\text{ ATR}$) is mathematically insurmountable. Required move to H1/H4. | **INFO ONLY** |
| **Idea 8** | 2026-11-03 | H1 | 24-bar momentum: Close > Close[24], 8-bar fixed exit, 5 pairs, no NZDUSD. | 10,462 trades. Gross $-0.030\text{ ATR}$, fee $0.092\text{ ATR}$, net $-0.122\text{ ATR}$. Beat only 8.5% of random runs. | **FAIL** (Failed A, B, C, D) |
| **Idea 9** | 2026-11-12 | H1 | 24-hour false breakout trap: poke 24h extreme & close back inside, $\rho < 0$, dynamic exit ($Z=0$, stop 1.5 ATR, 6-bar hold). | Fee dropped to $0.069\text{ ATR}$. Gross $+0.056\text{ ATR}$, but net $-0.0127\text{ ATR}$. Beat 98.4% random (needed 99.9%). | **FAIL** (Failed A, B, C) |
| **Idea 10** | 2026-11-12 | H4 | Transferred Idea 9 to H4 bars; lookback 6 (24h), dynamic exit ($Z=0$, 1.5 ATR stop, 6-bar hold), dropped NZDUSD. | Gross $+0.0517\text{ ATR}$. Passed A, C, D, E. Failed Test B by $-0.0041\text{ ATR}$. Target was checked before stop. | **INVALID** (Flawed protocol) |
| **Idea 12** | 2026-11-12 | H4 | Audited final run under `RULES_v2.md`: stop-first fix, reinstated NZDUSD, first M15 spread, $1.25\times$ toll. | Gross $+0.0517\text{ ATR}$, cost $0.0622\text{ ATR}$, net $-0.0260\text{ ATR}$. 19 stop-first corrections. | **FAIL** (Failed A, B, C) |
| **Idea 13** | 2026-11-14 | D1 | Daily Compression Breakout (`RULES_v3.md`): 20-day breakout after 252-day squeeze, 10-day channel exit, 2 ATR stop. | Failed A, B, C, D, G, H, I. Breakouts had negative expectancy across daily charts. | **FAIL** |
| **Idea 14** | 2026-11-16 | H1 & H4 | Modular Single-Use Vault Protocol (`RULES_v4.md`): 4 non-overlapping temporal vaults. | Vault 1 passed H1 raw drift ($+0.103\text{ ATR}$), Vault 2 passed full swing exit ($+47.7\text{ ATR}$), Vault 3 failed assembly (net $-0.048\text{ ATR}$), Vault 4 failed hold-out (net $-0.073\text{ ATR}$). | **FAIL** (No Edge) |
| **Idea 15** | 2026-11-17 | H1 | Liquidity sweep of prior day high/low without session filters. | Showed zero statistical edge on average; negative net expectancy. | **FAIL** |
| **Idea 16** | 2026-11-18 | H1 | Overlap Sweep (`idea16_rule.md`): London/NY overlap (15:00–19:00 server), wick $\ge 60\%$, stop beyond wick $+0.1\text{ ATR}$, 50-pip target. | 32 trades. Mean Net R: $-0.3707\text{ R}$. Stop loss hit in 53.1% of trades. Failed lines 1, 2, 3, 4, 5. | **FAIL** |
| **Idea 17** | 2026-11-19 | H1 | AUDJPY multi-level liquidity sweep with $\$3/\$2$ daily circuit breaker (`RULES_v3_money.md`). | Swings and equal highs/lows on AUDJPY. Tight dollar constraints led to severe trade starvation. | **CLOSED** |
| **Idea 18** | 2026-11-20 | H1 | Fixed 10-pip Sniper Strategy on 9 pairs with dynamic breakeven and $\$10$ daily stop. | 1,126 trades. Net $-\$554.50$. 4 core pairs were positive ($+\$249.00$), but USDJPY, EURGBP, USDCAD dragged down portfolio. | **FAIL** |
| **Idea 19** | 2026-11-20 | H1 | Post-hoc cherry-picking: dropped 5 losing pairs from Idea 18, keeping only 4 pairs. | 706 trades. Net $+\$483.90$. Dropping losing pairs after the fact identified as blatant curve-fitting/overfitting. | **REJECTED** (Overfitting) |
| **Idea 20** | 2026-11-20 | H1 | Volatility-Normalized ATR Sniper on 7 pairs on MT5 2026 data. Stop $0.50\times\text{ATR}$, Target $0.50\times\text{ATR}$, Breakeven $+0.30\to+0.05\times\text{ATR}$. | 292 trades. Net $-\$27.64$. Win rate 45.9% (70 breakeven exits). Essentially flat before costs, negative net. | **FAIL** |
| **Preliminary H4 Run** | 2026-11-20 | H4 | Switched Idea 20 to H4 bars (2,500 bars, Apr 2025 – Nov 2026). Target $+0.60\times\text{ATR}$, trailing runner $0.25\times\text{ATR}$. | 130 trades. $+\$518.16$ gross profit, 53.1% win rate (69 breakeven/runner wins). Flawed: overlapped cold hold-out, zero spread/swap deducted. | **CONTAMINATED** (Tuned/Gross) |
