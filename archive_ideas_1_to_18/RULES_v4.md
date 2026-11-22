# RULES_v4.md - Modular Single-Use Vault Protocol (H1 & H4 Only)

Written: 2026-11-16, BEFORE any module isolation test is run.
Once committed, sections 1-7 may not change.
The only allowed edits are dated lines in the Test Log (section 8).

## 1. Why this file exists

Earlier attempts tested whole trading systems (entry + exit + costs) all at once.
When an idea failed, we could not tell which module failed, leading to repeated
tweaking on the same data (the overfitting trap).

This rulebook enforces:
1. Complete isolation of timeframes: ONLY H1 (1-Hour) and H4 (4-Hour) are allowed.
   All M15, M5, and lower timeframes are permanently banished.
2. Independent module testing: Each module is evaluated in isolation before assembly.
3. Single-Use "Burn-After-Reading" Vaults: Historical data is partitioned into
   chronological, non-overlapping vaults. Once a vault is read, it is stamped
   BURNED and can never be re-tested by any modified version of that module.

## 2. Timeframe & Instrument Scope

- Timeframes: H1 (1-Hour) and H4 (4-Hour) only, resampled from complete bars.
- Pairs: EURUSD, GBPUSD, USDCHF, USDCAD, NZDUSD, EURJPY (All 6 majors).
- Transaction Costs: Real broker entry spread in ATR.

## 3. The 4-Stage Modular Pipeline

### Stage 1: Analyzer Module Certification (Zero-Memory Synthetic Worlds)
- Tested using mathematically generated stochastic processes (Geometric Brownian
  Motion with Jump Diffusion and Ornstein-Uhlenbeck mean reversion).
- Because synthetic data is generated dynamically in RAM, zero historical data
  is burned.
- Tests:
  a. Arrow of Time (Zero Lookahead): Mutating future bars (t+1..t+k) must produce
     zero change in MarketState(t).
  b. Statistical Calibration: Z-scores follow N(0,1), autocorrelation rho
     correctly separates mean-reverting vs momentum regimes.
  c. Liquidity Tripwire Precision: swing points must respect confirmation lag
     (known_at = position + right) and breach timestamps (swept_at).

### Stage 2: Entry Module Isolation Test (Vault 1: 2022-10-15 to 2023-09-30)
- Tests the raw signal in pure isolation: NO stop loss, NO profit target, NO exits.
- Metric: Raw Directional Price Drift at +1, +2, +4, and +8 bars after entry.
- Pass Mark: Average directional outcome > +0.05 ATR across at least 4 of 6 pairs.
- Single-Use Rule: Once evaluated, Vault 1 is stamped BURNED.

### Stage 3: Exit Module & Cost Geometry (Vault 2: 2023-10-01 to 2024-09-30)
- Evaluates asymmetric payoff geometry (structural invalidation stop vs full-swing target).
- Metric: Expected Value E[X] after broker spread toll.
- Pass Mark: Net outcome > 0 across at least 4 of 6 pairs.
- Single-Use Rule: Once evaluated, Vault 2 is stamped BURNED.

### Stage 4: Integrated System Verification (Vault 3: 2024-10-01 to 2025-09-13)
- Evaluates the fully assembled bot under live trading conditions.
- Pass Mark: Passes Tests A through E under RULES.md standards.
- Single-Use Rule: Once evaluated, Vault 3 is stamped BURNED.

### Stage 5: Final Cold Hold-Out (Vault 4: 2025-09-14 to 2026-09-13)
- Untouched hold-out data. Run once (Test F).

## 4. The Anti-Overfitting Safeguards

1. No Re-Testing Burned Vaults: If a module fails its stage, that vault is burned.
   Any revision must be tested on a subsequent clean vault.
2. Zero Trading Jargon: All indicators must be expressible in Linear Algebra,
   Calculus, Statistics, or Probability.
3. Fewer Knobs: Maximum 1 or 2 knobs per module.
4. Stop-First Execution: Safety stop losses are always evaluated before targets.

## 5. Test Log

| Date | Stage | Module | Timeframe | Result | Notes |
|------|-------|--------|-----------|--------|-------|
| 2026-11-16 | Stage 1: Certification | Analyzer Module | H1 & H4 | PASS | All 3 tests passed: Arrow of Time (zero future leakage), Statistical Calibration (Z-scores & rho memory), Liquidity Tripwires (139 levels, 121 sweeps). Zero historical data burned. |
| 2026-11-16 | Stage 2: Raw Entry Isolation | Entry Module | H1 & H4 | PASS on H1 / FAIL on H4 | Vault 1 BURNED (2022-10-15 to 2023-09-30). H1 produced strong raw drift (+0.1030 ATR at +4 bars, 6/6 pairs positive, win 52.2%, 1983 sigs). H4 failed primary window (+0.0143 ATR at +4 bars, EURUSD -0.1967 ATR). H1 certified for Stage 3. |
| 2026-11-16 | Stage 3: Exit & Payoff Geometry | Exit Module | H1 | PASS | Vault 2 BURNED (2023-10-01 to 2024-09-30). Evaluated 5 exit architectures across 1334 trades. Configuration 2 (Fixed 1.5 ATR Stop + Full Swing Target z=0.8) passed with +47.70 ATR net profit, 5/6 pairs positive (EURUSD +44.53, GBPUSD +27.74, USDCHF +12.76, USDCAD +10.50, NZDUSD +10.99 ATR). Structural stops and breakeven chokes choked trades (win rate collapsed to 25-29%). Full swing geometry certified. |
| 2026-11-16 | Stage 4: Integrated System | Fully Assembled Bot | H1 | FAIL | Vault 3 BURNED (2024-10-01 to 2025-09-13). Total 1394 trades. Gross outcome +0.0213 ATR (CI [-0.0852, +0.1319]), Net outcome -0.0479 ATR after 0.0692 ATR spread. Failed A, B, C, D (2/4 quarters pos). EURUSD (+9.55 ATR) and USDCHF (+6.55 ATR) remained positive in all 3 vaults, but commodity pairs (USDCAD -58.01 ATR) failed due to strong 2024-2025 macro trends. |
| 2026-11-16 | Stage 5: Final Hold-Out (Test F) | European Majors (EURUSD, USDCHF, GBPUSD) | H1 | FAIL | Vault 4 BURNED (2025-09-14 to 2026-09-13). Total 776 trades. Gross outcome +0.0010 ATR (flat zero). Cost 0.0740 ATR. Net outcome -0.0730 ATR (-56.63 ATR total). Edge evaporated on unseen future data. VERDICT: NO EDGE FOUND. |
