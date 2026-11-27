# RULES v10: Intraday G8 Currency Portfolio & Session Flows (idea 23, k=23)

## Question
Across all 28 G8 currency pairs (`USD, EUR, GBP, JPY, CHF, AUD, NZD, CAD`), do intraday institutional session schedules (Asia, London, New York) or intraday G8 cross-sectional basket momentum/reversion generate directional portfolio drift larger than real recorded Forex spread costs?

## Why it might work (honest)
1. **Home-vs-Foreign Session Drift (*Breedon & Ranaldo* effect):** Corporations, importers, and funds settle currency conversions and foreign asset purchases during local business hours, creating slight downward pressure on a currency during its home session and upward pressure during foreign hours.
2. **Portfolio Variance Reduction ($\sqrt{N}$):** Computing equal-volatility / equal-weighted G8 currency indices across all 7 crosses per currency isolates pure currency flows and cancels pair-specific noise. Moreover, `EURUSD`/`USDJPY` round-trip spreads (`~0.008%–0.012%`) are roughly `14x` smaller than Binance VIP 0 crypto taker fees (`0.14%`).
Prior is low-to-moderate because HFT market makers and banks monitor intraday FX seasonality closely.

## Data & Partition Lock
- Source: Existing local MT5 H1 files in `backend/data_files/long_history/` (`16` Group A `*_H1_pre2022.csv` + `12` Group B `*_H1_dev.csv`).
- Common clean window for all 28 pairs: `2015-01-01` to `2022-09-30` (using Group A `pre2022` cutoff `2022-09-30`; filtering Group B `dev` files strictly `<= 2022-09-30` so zero post-2022 data is used).
- **Half 1 (Cost Gate & Diagnostic Only):** `2015-01-01` to `2018-11-15`
- **Half 2 (Out-of-Sample Validation — UNTOUCHED):** `2018-11-16` to `2022-09-30`
- **Post-2022 & Hold-Out Files:** Strictly unopened and untouched.
- Timestamps are MT5 Broker Server Time (`00:00` = `17:00` New York Close, confirmed from lowest hourly volume and `00:00` rollover spread spike).

## Pre-Registered Intraday Session Windows (Zero Rollover Holding)
- **Session A (Asia / Tokyo Hours):** Open of `02:00` candle to Open of `09:00` candle (`7h`; domestic currencies: `JPY, AUD, NZD`).
- **Session B (London / EU Hours):** Open of `09:00` candle to Open of `16:00` candle (`7h`; domestic currencies: `EUR, GBP, CHF`).
- **Session C (New York / US Hours):** Open of `16:00` candle to Open of `22:00` candle (`6h`; domestic currencies: `USD, CAD`; exits strictly before `23:00–00:00` rollover spread expansion).
- Missing candles on a day skip that session cleanly.

## Cost Model (Conservative Real Recorded Spread)
- Each pair `p` has recorded `spread` in points (`point = 0.001` if `JPY` in pair else `0.00001`).
- Trade round-trip spread cost (%) = `1.25 * (spread_points_at_entry * point / entry_open) * 100` (matching `RULES_v8` conservative `1.25x` stress multiplier).
- Stress test also reported at `1.5x` and `2.0x` spread, plus `0.6x` ECN Raw Limit assumption (`~0.5–0.8 pip` effective).

## Two Pre-Registered Sub-Tests on Half 1 Only
1. **Test 1 — Breedon & Ranaldo Domestic-vs-Foreign Currency Session Portfolios:**
   - Compute individual G8 currency index session returns (average across all 7 pairs containing currency `c`, AND separately across Major-USD / tight-spread crosses only).
   - Evaluate the pre-registered theoretical portfolio:
     - Session A (`02:00–09:00`): Short `{JPY, AUD, NZD}` vs Long `{USD, EUR, GBP, CHF}` (plus direct clean Major pairs `USDJPY, AUDUSD, NZDUSD`).
     - Session B (`09:00–16:00`): Short `{EUR, GBP, CHF}` vs Long `{USD, JPY, AUD, NZD, CAD}`.
     - Session C (`16:00–22:00`): Short `{USD, CAD}` vs Long `{EUR, GBP, JPY, CHF, AUD, NZD}`.
   - Also inspect the full `8 currencies x 3 sessions` gross/net matrix to verify sign consistency.
2. **Test 2 — Intraday G8 Cross-Sectional Session Momentum & Reversion Basket:**
   - At `09:00` (using Session A `02:00–09:00` currency ranks) and at `16:00` (using Session B `09:00–16:00` currency ranks), rank all 8 currencies by trailing session return.
   - Trade the direct pair matching **Top-1 Strongest vs Bottom-1 Weakest** (and **Top-2 vs Bottom-2** basket) for **Momentum** (Long Strongest / Short Weakest) over the next session, using real `1.25x` pair spread.

## Pass Lines (Cost Gate on Half 1)
To advance from Half 1 Cost Gate to Half 2:
1. Net portfolio return after `1.25x` recorded spread is strictly `> 0`.
2. Weekly Block Bootstrap (`10,000` resamples) 95% Confidence Interval lower bound is `> 0`.
3. Positive when cost multiplier is raised (`2.0x` spread) AND positive in `> 50%` of Half 1 calendar years (`2015–2018`).
4. Beats `2,000`-trial Random-Direction / Permutation Monte Carlo at `p < 0.05`.

## If It Fails
Closed at Half 1 without touching Half 2 (`2018-11-16` to `2022-09-30`) or post-2022 data. Next idea gets `k=24`.

## Test Log
- Idea 23 (k=23): written and committed before running any FX session return calculations.
