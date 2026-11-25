# RULES v9: Crypto Extreme Liquidation Reversion (idea 22, k=22)

## Question
When Binance USDⓈ-M perpetual futures (`BTCUSDT`, `ETHUSDT`) suffer a sharp 15-minute Open Interest flush accompanied by a Perp–Spot Basis dislocation larger than round-trip costs, does trading against the forced liquidation flow (exhaustion mean-reversion) produce positive net expectancy after realistic cascade taker fees, slippage, and stop-loss tail risk?

## Why it might work (honest)
Exchange liquidation engines fire price-insensitive market orders into thin books when leveraged accounts breach maintenance margin. That forced flow temporarily pushes the Perpetual price away from Spot fair value (`premiumIndex` decouples) while Open Interest drops sharply. Once the leveraged tier is wiped out, forced selling stops abruptly and arbitrageurs/spot buyers pull futures back toward Spot. Prior is low-to-moderate because HFT firms with near-zero fees may capture most of the rebound before 5-minute snapshots confirm, and "second wave" crashes can trigger heavy stop-loss losses.

## Data & Partition Lock
- Exchange: Binance USDⓈ-M Perpetual Futures (`data.binance.vision` archives)
- Assets: `BTCUSDT` and `ETHUSDT`
- Resolution: 5-minute (`5m`) `klines`, `premiumIndexKlines`, and `metrics` (`sum_open_interest`, `sum_taker_long_short_vol_ratio`), plus `fundingRate`.
  *(Note: 5-minute snapshots are the finest historical resolution Binance archives for Open Interest.)*
- Full Development Range: `2021-12-01` to `2025-09-30`
- **Half 1 (Active Discovery, Gate, Monte Carlo & Sensitivity Diagnostic):** `2021-12-01 00:00 UTC` to `2023-10-31 23:55 UTC` (`700` days)
- **Half 2 (Out-of-Sample Development Validation — UNTOUCHED):** `2023-11-01 00:00 UTC` to `2025-09-30 23:55 UTC`
- **Hold-Out (Locked — UNTOUCHED):** `2025-10-01 00:00 UTC` to `2026-09-30 23:55 UTC`
- Missing bars/metrics in a rolling window skip signal evaluation cleanly without forward-filling fake OI values.

## Primary Pre-Registered Rule (Half 1 Baseline)
Evaluated strictly at the close of 5-minute bar `t`, executing at the **open of bar `t+1`**:
1. **OI Flush Condition (Leverage Deleted):**
   $$\Delta \text{OI}_{15\text{m}} = \frac{\text{OI}_t - \text{OI}_{t-3}}{\text{OI}_{t-3}} \le -1.5\%$$
2. **Perp–Spot Basis Dislocation (Forced Futures Overshoot):**
   - **LONG Signal:** 15-minute price return $r_{15\text{m}} < 0$ AND bar `t` closing `premiumIndex` $\le -0.20\%$ (`-0.0020`).
   - **SHORT Signal:** 15-minute price return $r_{15\text{m}} > 0$ AND bar `t` closing `premiumIndex` $\ge +0.20\%$ (`+0.0020`).
3. **Position & Stacking:** Maximum 1 open trade per asset at a time. No stacking while in a position.
4. **Catastrophe Stop-Loss (Volatility-Scaled):**
   - Realized 1-hour volatility $\sigma_{1\text{h}}$ computed strictly from the prior 24 hours (`288` 5-minute returns $\times \sqrt{12}$).
   - Hard stop placed at $3.0 \times \sigma_{1\text{h}}$ against entry price.
   - Checked conservatively on every bar `k >= t+1` using bar High/Low BEFORE checking exit.
5. **Structural Exit:**
   - Exit at the **open of bar `k+1`** immediately after `premium_close` of bar `k` returns to Spot parity (`>= 0.0` for LONG, `<= 0.0` for SHORT).
   - Safety cap: Force close after `288` bars (24 hours) if basis never crosses parity.

## Cost & Small-Account Risk Model
- **Binance VIP 0 Taker Fee:** $0.05\%$ per side ($0.10\%$ round trip)
- **Cascade Slippage (Base):** $0.05\%$ per side ($0.10\%$ round trip) $\implies$ **Total Base Friction = $0.20\%$ ($20\text{ bps}$) RT**
- **Stressed Slippage:** $0.10\%$ per side ($0.20\%$ round trip) $\implies$ **Total Stress Friction = $0.30\%$ ($30\text{ bps}$) RT**, plus extra $+0.10\%$ gap slippage penalty when a catastrophe stop triggers.
- **Funding:** Exact real 8-hour funding paid/received at `00:00, 08:00, 16:00 UTC` if open at settlement.
- **Exact Breakeven Formula:** $P_{\text{BE}} = P_{\text{entry}} \times (1 \pm C_{\text{RT}})$.
- **Small Account Sizing Reference:** Simulate $\$500$ equity risking fixed $1\%$ equity ($L_{\max} = \$5$) per trade against stop distance + stressed stop slippage + base friction.

## Diagnostic Suite Permitted Strictly on Half 1 ONLY
1. **Primary Pre-Registered Test & Cost Gate** ($0.20\%$ base & $0.30\%$ stress).
2. **Monte Carlo Verification:**
   - **Random-Entry Permutation Test (`5,000` trials):** Randomly sample the same count of Long/Short entries across Half 1 with identical stop/exit rules to measure empirical $p$-value vs. random chance.
   - **Weekly Block Bootstrap (`10,000` trials):** 95% confidence interval of mean net return.
   - **Trade-Sequence Monte Carlo (`10,000` trials):** 95th/99th percentile Maximum Drawdown and max consecutive loss streak.
3. **Parameter Sensitivity Grid (Diagnostic Only — Half 1):**
   Evaluate robustness across neighboring thresholds (OI flush, basis threshold, exit horizon, stop multiplier) solely to diagnose structural stability vs. fragility. **Any parameter adjustment from this grid cannot be validated on Half 1 and would require passing untouched Half 2 as unseen data.**

## If It Fails
If the mechanism fails across both the primary baseline and the parameter sensitivity plateau after cascade costs on Half 1, **Idea 22 is permanently CLOSED without touching Half 2 or Hold-Out**. Next idea gets `k=23`.

## Test Log
- Idea 22 (k=22): written and committed before downloading 5-minute Half 1 metrics or basis data.
