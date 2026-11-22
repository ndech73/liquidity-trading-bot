# Research Test Plan: Idea 14 (H1 Mean Reversion Entry Module)

**Date:** 2026-11-16  
**Status:** FROZEN PLAN (Written BEFORE any results on fresh data)  
**Strict Rule:** Single-execution research test. Never peek at or touch hold-out data (>= 2025-09-14). No tuning, no parameter search, no timeframe switching.

---

## 1. The Rule (idea14_rule.md)

```text
IDEA 14: H1 MEAN REVERSION, ENTRY MODULE ONLY
Reason: price that closes 2 ATR away from its 20-candle average has been
pushed too far by temporary orders and tends to move back toward the average
over the next few hours.
- Timeframe: H1. Signals are read on candle close.
- Mean = average of the last 20 closes, including the signal candle.
- ATR = 14-period ATR on the signal candle.
- LONG signal: close <= mean - 2.0 ATR. SHORT signal: close >= mean + 2.0 ATR.
- One signal per stretch: after a signal, ignore new ones until a close is back
  inside the 2 ATR band.
- Entry = open of the NEXT candle.
- Skip the signal if the entry candle is in the rollover hour (use the same
  blackout hours as Idea 12's entry_rules.py), or if there is a gap bigger
  than 1 hour anywhere between the signal candle and the close of the 6th
  candle after entry (weekends, holidays).
- Measure: direction x (close of the 6th candle after entry - entry open) / ATR
  (ATR from the signal candle). 6 candles is the ONLY judged horizon. No stop,
  no target, no breakeven, no filter.
```

---

## 2. Dataset Inventory & Freshness Assessment

### Existing Datasets on Disk (backend/data_files)

| Symbol | Timeframe | First Date | Last Date | Has Spread | Fresh under Rule 4? | Reason |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **EURUSD** | H1 (resampled M15) | 2022-10-19 00:00 | 2025-09-12 23:00 | Yes (`spread_first`) | **NO** | Used in Ideas 1-9, Idea 12, Idea 13 (D1), and 7 Module Slices. |
| **GBPUSD** | H1 (resampled M15) | 2022-10-14 00:00 | 2025-09-12 23:00 | Yes (`spread_first`) | **NO** | Used in Ideas 1-9, Idea 12, Idea 13 (D1), and 7 Module Slices. |
| **USDCHF** | H1 (resampled M15) | 2022-10-14 00:00 | 2025-09-12 23:00 | Yes (`spread_first`) | **NO** | Used in Ideas 1-9, Idea 12, Idea 13 (D1), and 7 Module Slices. |
| **USDCAD** | H1 (resampled M15) | 2022-10-20 00:00 | 2025-09-12 23:00 | Yes (`spread_first`) | **NO** | Used in Ideas 1-9, Idea 12, Idea 13 (D1), and 7 Module Slices. |
| **EURJPY** | H1 (resampled M15) | 2022-10-21 00:00 | 2025-09-12 23:00 | Yes (`spread_first`) | **NO** | Used in Ideas 1-9, Idea 12, Idea 13 (D1), and 7 Module Slices. |
| **NZDUSD** | H1 (resampled M15) | 2022-11-30 00:00 | 2025-09-12 23:00 | Yes (`spread_first`) | **NO** | Used in Ideas 1-9, Idea 12, Idea 13 (D1), and 7 Module Slices. |

*Conclusion:* None of the existing 6 pairs on disk are fresh under Rule 4.

### Proposed Fresh Datasets (Never touched by any previous idea)

We download 3 major, liquid FX pairs via MT5 broker history spanning the development period up to 2025-09-12 (strictly before the 2025-09-14 hold-out):

| Symbol | Timeframe | First Date | Last Date | Has Spread | Fresh under Rule 4? |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **AUDUSD** | H1 | 2022-10-03 00:00 | 2025-09-12 23:00 | Yes (real broker spread) | **YES** (100% fresh, never touched) |
| **USDJPY** | H1 | 2022-10-03 00:00 | 2025-09-12 23:00 | Yes (real broker spread) | **YES** (100% fresh, never touched) |
| **EURGBP** | H1 | 2022-10-03 00:00 | 2025-09-12 23:00 | Yes (real broker spread) | **YES** (100% fresh, never touched) |

### Expected Signal Count (Estimate based on Candle Count ONLY)
- Each pair contains ~18,340 H1 candles in the development window.
- Total candles across all 3 fresh pairs = ~55,020 candles.
- Using the baseline signal frequency of ~4.89% (measured on the already-used EURUSD H1 sanity check), and accounting for blackout and gap skips (conservative ~2.5% to 3.5% net yield):
  - Expected signals per pair: ~450 to ~650 signals.
  - Total expected signals: ~1,350 to ~1,950 signals.
- **Pass Line E Check:** Expected count (> 1,300) comfortably exceeds the required 300 minimum separate signals.

---

## 3. Cost Model Specification

Spread and swap are calculated using the exact formulas from earlier project reports:

1. **Spread Cost per Trade (in ATR):**
   $$\text{Spread Cost (ATR)} = \frac{\text{Spread}_{\text{entry}} \times \text{Point Size}}{\text{ATR}_{\text{signal}}}$$
   Where $\text{Spread}_{\text{entry}}$ is the broker spread recorded on the exact entry candle ($i+1$).

2. **Swap Cost per Trade (in ATR):**
   If a trade's 6-candle holding window crosses broker midnight (00:00 server time), overnight financing applies:
   $$\text{Swap Cost (ATR)} = \frac{\max(0, -\text{Swap Points}) \times \text{Multiplier} \times \text{Point Size}}{\text{ATR}_{\text{signal}}}$$
   - Wednesday overnight rollover applies a $3\times$ multiplier.
   - Broker swap points per lot:
     - AUDUSD: Long -1.35 pts, Short -0.90 pts
     - USDJPY: Long +4.05 pts (0 cost), Short -24.71 pts
     - EURGBP: Long -3.48 pts, Short +0.06 pts (0 cost)

3. **Margin Cost Threshold (Pass Line B):**
   $$\text{Threshold} = 1.25 \times (\text{Spread Cost} + \text{Swap Cost})$$

---

## 4. Objective Pass Lines (All must be true)

- **A:** Average move $> 0$ and the 95% bootstrap range (resample 2,000 times) stays above 0.
- **B:** Average move $> 1.25 \times (\text{spread cost} + \text{swap crossed})$.
- **C:** Luck chance (same signals, random long/short directions, 10,000 runs, fixed seed 42) $< 0.01$ (1%).
- **D:** Positive in at least $2/3$ of the pairs (at least 2 of 3 pairs) and at least $70\%$ of the half-year blocks (at least 5 of 6 half-years).
- **E:** At least 300 separate signals. Fewer than 300 = "not enough data" = FAIL.

---

## 5. Execution Protocol

- Write standalone script `backend/scripts/run_idea14_test.py`.
- Download and cache the 3 fresh datasets to `backend/data_files/` strictly up to `2025-09-12 23:00:00`.
- Run ONCE only after user provides explicit "go".
