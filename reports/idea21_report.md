# IDEA 21 EVALUATION REPORT (k=21)
## RULES v8: Forex Pair Spread, EURUSD vs GBPUSD

- **Concept:** Mean reversion of the relative ratio spread $S = \ln(\text{EURUSD}) - \ln(\text{GBPUSD})$ when $|Z| \ge 2$ (60-bar rolling window)
- **Instruments:** EURUSD and GBPUSD (matched bars from `*_pre2022.csv`)
- **Timeframes:** D1 and H4 (evaluated separately; H1 not used)
- **Era A (Main Test):** 2010-01-01 to 2022-10-02 (2008-2009 excluded; hold-out untouched)
- **Era B (Confirmation):** 1999-01-04 to 2007-12-31 (only formal if Era A passes lines 0 to 5)
- **Trade Parameters:** Enter open of $t+1$, hold 10 bars, exit open of $t+11$. One trade at a time.
- **Cost Model:** $1.25 \times (\text{EURUSD spread}/\text{EUR price} + \text{GBPUSD spread}/\text{GBP price}) \times 100$

---

## 1. Executive Summary & Gate Status

| Criterion | D1 Era A | H4 Era A | Requirement | D1 Status | H4 Status |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Gate: Gross > Cost** | Gross: 0.2289% vs Cost: 0.0171% | Gross: 0.0141% vs Cost: 0.0172% | Gross > Cost | **PASS** | **FAIL** |
| **Line 0: Trade Count** | 86 trades | 525 trades | $\ge 100$ trades | **FAIL (INCONCLUSIVE)** | **PASS** |
| **Line 1: Net Result > 0** | +0.2118% | -0.0030% | Net $> 0$ | **PASS** | **FAIL** |
| **Line 2: 95% Bootstrap CI** | [-0.1081%, +0.5356%] | [-0.0618%, +0.0543%] | Lower bound $> 0$ | **FAIL** | **FAIL** |
| **Line 3: Positive Years** | 8/13 (61.5%) | 9/13 (69.2%) | > 50% years | **PASS** | **PASS** |
| **Line 4: Double Cost Net** | +0.1946% | -0.0202% | Net > 0 | **PASS** | **FAIL** |
| **Line 5: Max Year Gain Share** | 31.8% | N/A (Total net < 0) | <= 50% of total gain | **PASS** | **FAIL** |

### **Overall Verdict: BOTH TIMEFRAMES FAIL — IDEA 21 CLOSED**

> [!CAUTION]
> **Idea 21 is CLOSED.**
> - **H4 Era A FAILS AT THE GATE:** Average gross move is only **+0.0141%**, which fails to exceed the retail transaction cost hurdle of **0.0172%** (Net: **-0.0030%**). All secondary pass lines (1, 2, 4, 5) fail as well.
> - **D1 Era A FAILS PASS LINE 0 & LINE 2:** While D1 passed the initial gate with a positive average return (+0.2118%), it generated only **86 trades** over the entire 12.75-year era (falling below the mandatory 100-trade threshold: **INCONCLUSIVE**). Furthermore, its 95% bootstrap confidence interval spans $[-0.1081\%, +0.5356\%]$, failing Pass Line 2.
> - Per RULES v8: Neither timeframe passed lines 0 to 5 on Era A. Era B confirmation is therefore not triggered, and Idea 21 is closed permanently without parameter modification. Next idea gets **k=22**.

---

## 2. Era A (Main Test: 2010-01-01 to 2022-10-02) Detailed Results

### 2.1 H4 Timeframe Performance

- **Total Trades:** 525
- **Average Gross Move:** 0.0141%
- **Average Cost ($1.25\times$ Spread):** 0.0172%
- **Average Net Result:** **-0.0030%**
- **Average Net (Double Cost):** -0.0202%
- **95% Bootstrap Range (Clustered by Month):** [-0.0618%, +0.0543%]

#### H4 Directional Breakdown:
| Direction | Trades | Gross (%) | Cost (%) | Net (%) |
| :--- | :---: | :---: | :---: | :---: |
| **LONG_S** | 262 | -0.0049% | 0.0170% | -0.0219% |
| **SHORT_S** | 263 | +0.0331% | 0.0173% | +0.0157% |


#### H4 Yearly Breakdown:
| Year | Trades | Gross (%) | Cost (%) | Net (%) | Cumulative Net (%) | Status |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **2010** | 41 | +0.0167% | 0.0157% | +0.0010% | +0.0396% | Positive |
| **2011** | 39 | +0.0727% | 0.0150% | +0.0577% | +2.2889% | Positive |
| **2012** | 37 | -0.0395% | 0.0156% | -0.0552% | +0.2473% | Negative |
| **2013** | 40 | +0.0947% | 0.0156% | +0.0791% | +3.4118% | Positive |
| **2014** | 43 | +0.0432% | 0.0151% | +0.0281% | +4.6203% | Positive |
| **2015** | 40 | -0.1026% | 0.0171% | -0.1198% | -0.1705% | Negative |
| **2016** | 45 | -0.2509% | 0.0183% | -0.2692% | -12.2823% | Negative |
| **2017** | 39 | +0.1055% | 0.0186% | +0.0869% | -8.8928% | Positive |
| **2018** | 43 | +0.0796% | 0.0179% | +0.0617% | -6.2385% | Positive |
| **2019** | 46 | +0.0589% | 0.0188% | +0.0402% | -4.3908% | Positive |
| **2020** | 41 | +0.1018% | 0.0185% | +0.0834% | -0.9731% | Positive |
| **2021** | 39 | +0.0351% | 0.0176% | +0.0176% | -0.2882% | Positive |
| **2022** | 32 | -0.0214% | 0.0194% | -0.0408% | -1.5944% | Negative |


### 2.2 D1 Timeframe Performance

- **Total Trades:** 86 *(Fails Line 0: threshold is $\ge 100$)*
- **Average Gross Move:** 0.2289%
- **Average Cost ($1.25\times$ Spread):** 0.0171%
- **Average Net Result:** **+0.2118%**
- **Average Net (Double Cost):** +0.1946%
- **95% Bootstrap Range (Clustered by Month):** [-0.1081%, +0.5356%]

#### D1 Directional Breakdown:
| Direction | Trades | Gross (%) | Cost (%) | Net (%) |
| :--- | :---: | :---: | :---: | :---: |
| **LONG_S** | 47 | +0.4640% | 0.0168% | +0.4472% |
| **SHORT_S** | 39 | -0.0544% | 0.0175% | -0.0719% |


#### D1 Yearly Breakdown:
| Year | Trades | Gross (%) | Cost (%) | Net (%) | Cumulative Net (%) | Status |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **2010** | 5 | +0.1939% | 0.0160% | +0.1779% | +0.8897% | Positive |
| **2011** | 7 | +0.7770% | 0.0152% | +0.7619% | +6.2229% | Positive |
| **2012** | 8 | -0.1776% | 0.0156% | -0.1932% | +4.6776% | Negative |
| **2013** | 6 | -0.0646% | 0.0155% | -0.0801% | +4.1971% | Negative |
| **2014** | 7 | +0.3300% | 0.0149% | +0.3151% | +6.4031% | Positive |
| **2015** | 7 | -0.0412% | 0.0170% | -0.0582% | +5.9955% | Negative |
| **2016** | 6 | -1.1278% | 0.0181% | -1.1459% | -0.8798% | Negative |
| **2017** | 6 | +0.5548% | 0.0186% | +0.5363% | +2.3378% | Positive |
| **2018** | 9 | +0.6611% | 0.0179% | +0.6432% | +8.1270% | Positive |
| **2019** | 7 | -0.0494% | 0.0188% | -0.0682% | +7.6495% | Negative |
| **2020** | 5 | +1.0977% | 0.0188% | +1.0789% | +13.0443% | Positive |
| **2021** | 7 | +0.3979% | 0.0176% | +0.3803% | +15.7061% | Positive |
| **2022** | 6 | +0.4370% | 0.0196% | +0.4174% | +18.2108% | Positive |

---

## 3. Era B (Informational Reference: 1999-01-04 to 2007-12-31)

*Note: Under RULES v8, Era B is only a formal confirmation step if Era A passes lines 0 to 5. Since Era A failed, Era B is presented strictly for complete historical record.*
- Cost model in Era B: Recorded spread of entry bar (stepped historical spreads of 2 to 5 pips).

| Timeframe | Trades | Min Required | Gross (%) | Cost (%) | Net (%) | 95% Bootstrap CI |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **D1 Era B** | 58 | $\ge 60$ | +0.1226% | 0.0813% | +0.0413% | [-0.2868%, +0.3356%] |
| **H4 Era B** | 384 | $\ge 60$ | -0.0441% | 0.0811% | -0.1252% | [-0.1722%, -0.0776%] |

*Observation on Era B:* D1 had only 58 trades (< 60) and its 95% CI spanned $[-0.35\%, +0.44\%]$. H4 had a negative gross return ($-0.0441\%$) and suffered heavily under wider historical spreads (Net: $-0.1252\%$). Thus, neither timeframe would have passed Era B either.

---

## 4. Methodological Verification & Protocol Compliance

1. **Data Partitions & Integrity:**
   - Used only `*_pre2022.csv` files from `backend/data_files/long_history/`.
   - Era A strictly bounded to `2010-01-01` to `2022-10-02`.
   - 2008-01-01 to 2009-12-31 excluded.
   - Hold-out files (`*_holdout.csv`) were **never accessed or loaded**.
2. **No Data Gaps:**
   - Matched candles had 0 gaps $> 4$ days across both D1 and H4 series.
3. **Execution Rules:**
   - Rolling 60-bar lookback for $Z$-score using sample standard deviation.
   - Signal at close of bar $t$, entry at open of $t+1$, exit at open of $t+11$ (10 bars held).
   - One trade at a time strictly enforced: no new signals while trade active.
4. **Protocol Discipline:**
   - Zero parameter tuning or threshold adjustments.
   - Idea 21 permanently closed.
   - Next idea gets **k=22**.