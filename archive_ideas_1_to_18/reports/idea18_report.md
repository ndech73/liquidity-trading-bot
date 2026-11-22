# IDEA 18 EVALUATION REPORT (k=18)
## RULES v5: Momentum Persistence Check

- **Strategy:** 10-Candle Momentum Continuation (Past 10 candles direction -> Hold next 10 candles)
- **Pairs Evaluated:** `GBPAUD`, `EURAUD`, `EURNZD`, `AUDCAD`, `AUDNZD`, `EURCHF` (6 pairs, never used by earlier ideas)
- **Timeframes:** H4 and D1, tested separately
- **Data Window:** Development data only (2022-10-03 to 2025-09-12; strictly before 2025-09-14)
- **Sampling:** Non-overlapping windows (one independent sample every 10 candles)
- **Cost Model:** Real spread at entry candle $\times 1.25$ safety margin, in ATR(14) units

---

## 1. Executive Summary & Verdict

| Pass Line Requirement | H4 Result | D1 Result | Pass Mark | H4 Status | D1 Status |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **1. Average result after cost is above 0** | **-0.1500 ATR** | **-0.2194 ATR** | $> 0$ ATR | **FAIL** | **FAIL** |
| **2. 95% range of average fully above 0** | **[-0.2251, -0.0752]** | **[-0.3897, -0.0490]** | Lower bound $> 0$ | **FAIL** | **FAIL** |
| **3. Positive in > 50% of years** | **1/4 (25%)** | **1/4 (25%)** | $> 50\%$ years | **FAIL** | **FAIL** |
| **4. Result not from just one pair** | **1/6 pairs positive** | **1/6 pairs positive** | Multi-pair & net $> 0$ | **FAIL** | **FAIL** |

### **Overall Verdict: BOTH TIMEFRAMES FAIL ALL PASS LINES**
> [!CAUTION]
> **Momentum at this setting is CLOSED.**  
> Gross price moves across 10 candles were negative on both timeframes (**-0.0749 ATR** on H4, **-0.1924 ATR** on D1), demonstrating mean reversion rather than momentum continuation. Net results after $1.25\times$ spread costs are strongly negative.  
> Per RULES v5: No tuning of the 10-candle setting. The next idea gets **k=19**.

---

## 2. H4 Momentum Evaluation

- **Total Non-Overlapping Samples:** 2739
- **Average Gross Outcome:** -0.0749 ATR
- **Average Cost ($1.25 \times \text{Spread}$):** 0.0750 ATR
- **Average Net Outcome:** **-0.1500 ATR**
- **95% Bootstrap Range:** [-0.2251, -0.0752] ATR

### Yearly Breakdown (H4):
| Year | Samples | Gross Move (ATR) | Cost (ATR) | Net Result (ATR) | Status |
| :---: | :---: | :---: | :---: | :---: | :---: |
| **2022** | 222 | -0.3256 | 0.0557 | **-0.3813** | Negative |
| **2023** | 936 | -0.2171 | 0.0732 | **-0.2904** | Negative |
| **2024** | 934 | +0.0990 | 0.0854 | **+0.0135** | Positive |
| **2025** | 647 | -0.0342 | 0.0692 | **-0.1035** | Negative |

### Pair Breakdown (H4):
| Symbol | Samples | Gross Move (ATR) | Cost (ATR) | Net Result (ATR) | Status |
| :---: | :---: | :---: | :---: | :---: | :---: |
| **AUDCAD** | 457 | -0.2599 | 0.1052 | **-0.3651** | Negative |
| **AUDNZD** | 456 | -0.0316 | 0.1128 | **-0.1444** | Negative |
| **EURAUD** | 457 | +0.0438 | 0.0391 | **+0.0048** | Positive |
| **EURCHF** | 455 | -0.0232 | 0.1030 | **-0.1262** | Negative |
| **EURNZD** | 457 | -0.0955 | 0.0500 | **-0.1455** | Negative |
| **GBPAUD** | 457 | -0.0829 | 0.0404 | **-0.1233** | Negative |

---

## 3. D1 Momentum Evaluation

- **Total Non-Overlapping Samples:** 450
- **Average Gross Outcome:** -0.1924 ATR
- **Average Cost ($1.25 \times \text{Spread}$):** 0.0271 ATR
- **Average Net Outcome:** **-0.2194 ATR**
- **95% Bootstrap Range:** [-0.3897, -0.0490] ATR

### Yearly Breakdown (D1):
| Year | Samples | Gross Move (ATR) | Cost (ATR) | Net Result (ATR) | Status |
| :---: | :---: | :---: | :---: | :---: | :---: |
| **2022** | 30 | +0.4008 | 0.0170 | **+0.3838** | Positive |
| **2023** | 156 | -0.3298 | 0.0246 | **-0.3544** | Negative |
| **2024** | 156 | -0.2956 | 0.0320 | **-0.3275** | Negative |
| **2025** | 108 | -0.0096 | 0.0264 | **-0.0360** | Negative |

### Pair Breakdown (D1):
| Symbol | Samples | Gross Move (ATR) | Cost (ATR) | Net Result (ATR) | Status |
| :---: | :---: | :---: | :---: | :---: | :---: |
| **AUDCAD** | 75 | -0.0195 | 0.0386 | **-0.0581** | Negative |
| **AUDNZD** | 75 | +0.1497 | 0.0412 | **+0.1085** | Positive |
| **EURAUD** | 75 | -0.2925 | 0.0143 | **-0.3069** | Negative |
| **EURCHF** | 75 | -0.4421 | 0.0374 | **-0.4795** | Negative |
| **EURNZD** | 75 | -0.3499 | 0.0171 | **-0.3670** | Negative |
| **GBPAUD** | 75 | -0.1998 | 0.0139 | **-0.2137** | Negative |

---

## 4. Methodological Integrity & Protocol Compliance

1. **Zero Data Contamination:** Evaluated exclusively on the 6 candidate pairs from Task 3 that had never been used or screened in Ideas 1 through 17.
2. **Hold-Out Untouched:** Candles strictly restricted to development period (`2022-10-03` to `2025-09-12`); formal hold-out (`2025-09-14` to `2026-09-13`) was never accessed.
3. **Strict Independence:** By stepping 10 candles between samples, every trade window is mutually disjoint (zero bar overlap).
4. **No Parameter Tuning:** As specified, Idea 18 is closed immediately upon failure. Next idea gets $k=19$.
