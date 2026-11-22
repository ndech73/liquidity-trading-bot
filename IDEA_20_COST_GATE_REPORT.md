# COST GATE REPORT: IDEA 20 (k=20) — CRYPTO TIME-OF-DAY / OVERNIGHT EFFECT

**Protocol Document:** `RULES_v7_crypto_time_of_day.md`  
**Execution Date:** 2026-11-23  
**Data Partition Used:** Half 1 of Development Data Only (Half 2 Untouched; Hold-out Locked)  
**Script:** `backend/scripts/run_idea20_gate.py`

---

## 1. Step 0: Pre-Flight Checks & Verification

### 1.1 Git Commit Status
Output of `git log --oneline -3`:
```text
4e3b360 (HEAD -> main) Add Cost Gate script for Idea 20 (RULES v7)
b834324 Register RULES v7 (Idea 20, k=20): Crypto Time-of-Day / Overnight Effect
e35f780 Complete test for RULES v6 (Idea 19, k=19): Failed on dev data; closed
```
* `RULES_v7_crypto_time_of_day.md` is committed (`b834324`).
* Cost Gate test runner is committed (`4e3b360`).

### 1.2 Data Files & UTC Timestamp Verification
* **BTCUSDT 1-Hour Candles:**
  * File path: `backend/data_files/crypto/development/BTCUSDT_1h.csv`
  * Row count: `53,144`
  * First timestamp: `2019-09-08 17:00:00+00:00` (UTC candle open)
  * Last timestamp: `2025-10-01 00:00:00+00:00` (UTC candle open)
* **ETHUSDT 1-Hour Candles:**
  * File path: `backend/data_files/crypto/development/ETHUSDT_1h.csv`
  * Row count: `51,234`
  * First timestamp: `2019-11-27 07:00:00+00:00` (UTC candle open)
  * Last timestamp: `2025-10-01 00:00:00+00:00` (UTC candle open)
* **Hold-Out Lock:** Locked files in `backend/data_files/crypto/holdout_locked/` (`2025-10-01` to `2026-09-30`) were **not opened or touched**.

---

## 2. Step 1: Data Partition & Split Dates

Each asset's development dates (`earliest` to `2025-09-30`) were split by calendar date at the exact midpoint:

| Asset | Total Dev Days | Half 1 Days (Used) | Half 1 Date Range | Split Date (Half 2 Start) | Half 2 Days (Untouched) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **BTCUSDT** | 2,215 | 1,107 | 2019-09-08 to 2022-09-18 | **2022-09-19** | 1,108 (2022-09-19 to 2025-09-30) |
| **ETHUSDT** | 2,135 | 1,067 | 2019-11-27 to 2022-10-28 | **2022-10-29** | 1,068 (2022-10-29 to 2025-09-30) |

*Strict Boundary:* Zero computations were performed on Half 2 data.

---

## 3. Step 2: Window Definitions & Returns

* **Window A (Asian Session):** Open of `00:00 UTC` candle to Open of `08:00 UTC` candle
* **Window B (European/US Morning):** Open of `08:00 UTC` candle to Open of `16:00 UTC` candle
* **Window C (US Afternoon/Overnight):** Open of `16:00 UTC` candle to Open of next day `00:00 UTC` candle
* **Formula:** $\text{Window Return (\%)} = \left(\frac{\text{End Open}}{\text{Start Open}} - 1\right) \times 100$

### Skipped Days
* **BTCUSDT:** 1 day skipped across all windows (`2019-09-08`, which began at 17:00 UTC).
* **ETHUSDT:** 1 day skipped for Window A (`2019-11-27`, which began at 07:00 UTC); 0 days skipped for Windows B and C.

---

## 4. Step 3: Cost Gate Results

* **Cost Threshold:** $2 \times (0.05\% \text{ taker fee} + 0.02\% \text{ slippage}) = \mathbf{0.1400\%}$
* **Rule:** GATE PASS if $\text{Size} > 0.1400\%$; otherwise GATE FAIL.

| Asset | Window | UTC Hours | Days Used | Avg Return (%) | Standard Error | 95% Confidence Range | Direction | Size (%) | Gate Result |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **BTCUSDT** | **A** | 00:00 – 08:00 | 1,106 | $-0.0493\%$ | $0.0602\%$ | $[-0.1673\%, +0.0687\%]$ | SHORT | $0.0493\%$ | **GATE FAIL** |
| **BTCUSDT** | **B** | 08:00 – 16:00 | 1,106 | $+0.0889\%$ | $0.0704\%$ | $[-0.0490\%, +0.2269\%]$ | LONG | $0.0889\%$ | **GATE FAIL** |
| **BTCUSDT** | **C** | 16:00 – 24:00 | 1,106 | $+0.0886\%$ | $0.0657\%$ | $[-0.0401\%, +0.2173\%]$ | LONG | $0.0886\%$ | **GATE FAIL** |
| **ETHUSDT** | **A** | 00:00 – 08:00 | 1,066 | $-0.0289\%$ | $0.0817\%$ | $[-0.1890\%, +0.1312\%]$ | SHORT | $0.0289\%$ | **GATE FAIL** |
| **ETHUSDT** | **B** | 08:00 – 16:00 | 1,067 | $\mathbf{+0.1953\%}$ | $0.0903\%$ | $[+0.0183\%, +0.3724\%]$ | LONG | $\mathbf{0.1953\%}$ | **GATE PASS** |
| **ETHUSDT** | **C** | 16:00 – 24:00 | 1,067 | $\mathbf{+0.1894\%}$ | $0.0864\%$ | $[+0.0201\%, +0.3586\%]$ | LONG | $\mathbf{0.1894\%}$ | **GATE PASS** |

---

## 5. Step 4: Sanity Check (BTC Window A — First 3 Days)

| Date | Start Time (UTC) | Start Open | End Time (UTC) | End Open | Manual Formula | Computed Return |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **2019-09-09** | 2019-09-09 00:00:00 | \$10,391.63 | 2019-09-09 08:00:00 | \$10,149.47 | $(10149.47 / 10391.63 - 1) \times 100$ | **$-2.3303\%$** |
| **2019-09-10** | 2019-09-10 00:00:00 | \$10,307.00 | 2019-09-10 08:00:00 | \$10,271.93 | $(10271.93 / 10307.00 - 1) \times 100$ | **$-0.3403\%$** |
| **2019-09-11** | 2019-09-11 00:00:00 | \$10,094.27 | 2019-09-11 08:00:00 | \$10,068.41 | $(10068.41 / 10094.27 - 1) \times 100$ | **$-0.2562\%$** |

---

## 6. Funding Rates on Half 1 (Information Only)

* **BTCUSDT:** Average funding rate per 8 hours = **$+0.0161\%$** ($+1.61\text{ bps}$)
* **ETHUSDT:** Average funding rate per 8 hours = **$+0.0207\%$** ($+2.07\text{ bps}$)

---

## 7. Protocol Enforcement & Status of `IDEA_LOG.md` (Step 5)

Per `RULES_v7_crypto_time_of_day.md` and user instructions:
> *"If any asset and window PASSES the gate: do NOT continue. Do NOT run Half 2. Do NOT edit IDEA_LOG.md. Show me the results and wait."*

* **`IDEA_LOG.md` was NOT edited.**
* **Half 2 was NOT computed or loaded.**
* **Hold-Out dataset remains locked.**

---

## 8. Summary of Findings

1. **Gate Passes:** `ETHUSDT` Window B ($+0.1953\%$) and Window C ($+0.1894\%$) both cleared the $0.1400\%$ hurdle with $95\%$ confidence intervals strictly above $0$.
2. **Gate Fails:** `BTCUSDT` failed across all windows (average moves of $+0.0889\%$ and $+0.0886\%$ in Windows B and C are too small to survive $0.14\%$ taker + slippage). Window A was negative on both assets ($-0.0493\%$ BTC, $-0.0289\%$ ETH) but too small for a profitable short strategy.
3. **Standing by:** Awaiting user instructions before taking any further action.
