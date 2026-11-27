# IDEA LOG - Cumulative Research & Testing Record

All ideas are tested under pre-registered, frozen rules with strict single-use data boundaries.
Once an idea fails its defined pass lines, it is permanently closed with no parameter tuning or re-running.

---

## Ideas 1 to 18 Record

| Idea (k) | Name / Concept | Timeframe | Instrument(s) | Status | Reason for Closure |
| :---: | :--- | :---: | :--- | :---: | :--- |
| **k=1** | M15 Liquidity-Sweep Reversal Event Study | M15 | 6 FX Pairs | **CLOSED** | Failed Test B & C; 8-candle holding period had zero edge after spread cost (-0.0076 ATR net). |
| **k=2** | M15 Failed Auction Model with Volatility Filter | M15 | 6 FX Pairs | **CLOSED** | Failed Test B & C; gross outcome (+0.0084 ATR) insufficient to overcome M15 retail spread costs (0.0520 ATR). |
| **k=3** | M15 Session-Filtered Failed Auction (London/NY) | M15 | 6 FX Pairs | **CLOSED** | Failed Test B; session filter reduced trade count without increasing win size; net outcome negative (-0.0381 ATR). |
| **k=4** | M15 Structural Failed Auction (Swing Re-tests) | M15 | 6 FX Pairs | **CLOSED** | Failed Test B & E; trade frequency collapsed (<300 trades) while gross edge remained negative (-0.0125 ATR). |
| **k=5** | M15 Session Momentum Breakout | M15 | 6 FX Pairs | **CLOSED** | Failed Test A & B; breakout continuation showed net mean reversion on M15, leading to heavy spread decay (-0.0612 ATR net). |
| **k=6** | M15 Asian Range Sweep at London Open | M15 | 6 FX Pairs | **CLOSED** | Failed Test B & D; inconsistent across pairs and calendar quarters; net outcome negative (-0.0245 ATR). |
| **k=7** | M15 Mathematical Mean Reversion (Z-Score Stretch) | M15 | 6 FX Pairs | **CLOSED** | Failed Test B; high transaction cost drag on M15 overwhelmed gross reversion moves (-0.0310 ATR net). |
| **k=8** | H1 24-Bar Momentum Continuation | H1 | 5 FX Pairs | **CLOSED** | Failed Test A, B & C; gross move (-0.0210 ATR) showed negative price persistence on H1 before costs. |
| **k=9** | H1/H4 24-Hour False Breakout Trap | H1 / H4 | 5 FX Pairs | **CLOSED** | H1 failed Test B (-0.0150 ATR net); H4 preliminary run marginally failed Test B by 0.0041 ATR due to measuring flaws. |
| **k=10** | H1 False Breakout Trap with Dynamic Z=0 Exit | H1 | 5 FX Pairs | **CLOSED** | Failed Test B; exit at moving average midline produced insufficient reward relative to stop loss. |
| **k=11** | H4 False Breakout Trap (Dynamic Midline Exit) | H4 | 5 FX Pairs | **CLOSED** | Subsumed by formalized k=12 protocol; failed cost margin test. |
| **k=12** | H4 False-Breakout Trap (RULES_v2.md) | H4 | 6 FX Pairs | **CLOSED** | Failed Test B (margin net -0.0260 ATR); z=0 midline exit cut winners short (+0.5585 ATR avg), unable to clear 1.25x spread. |
| **k=13** | Daily Compression Breakout (RULES_v3.md) | D1 | 6 FX Pairs | **CLOSED** | Failed Test A, B, C, D; gross outcome negative (-0.1243 ATR); daily compression broke into choppy noise rather than expansion. |
| **k=14** | H4 Trap with Symmetric 1.5 ATR Target (RULES_v4.md) | H4 | EURUSD, USDCHF, GBPUSD | **CLOSED** | Failed Test F on final hold-out (Vault 4 burned); gross outcome +0.0010 ATR evaporated into zero edge on unseen data. |
| **k=15** | H4 Liquidity Sweep 4-Point Quality Score | H4 | 9 FX Pairs | **CLOSED** | Failed development pass lines; quality score criteria failed to demonstrate statistically significant edge over random directions. |
| **k=16** | H1 Overlap Sweep of Previous Day High/Low | H1 | EURUSD, GBPUSD, EURJPY | **CLOSED** | Failed all 5 pass lines on hold-out (gross -0.0456 R, net -0.0760 R after costs; only 15.6% win rate vs 50-pip target). |
| **k=17** | AUDJPY H1 Sweep with ATR Percentile Sizing | H1 | AUDJPY | **CLOSED** | Failed Tests A, B, C, D, E (gross +0.0197 ATR, cost 0.1395 ATR, net -0.1198 ATR, only 203 trades, only 30.15% random beat). |
| **k=18** | Momentum Persistence Check (RULES v5) | H4 & D1 | 6 Unused Pairs | **CLOSED** | Failed all pass lines on both H4 (net -0.1500 ATR) and D1 (net -0.2194 ATR); price exhibited negative persistence (mean reversion). |
| **k=19** | Intraday Momentum in Crypto (RULES v6) | H1 (12h windows) | BTCUSDT, ETHUSDT | **CLOSED** | Failed all 5 pass lines on dev data. Net return negative after costs (BTC: -0.1010%, ETH: -0.0446%). Positive in only 1 of 5 full years (2020). Hold-out remains locked. |
| **k=20** | Crypto Time-of-Day / Overnight Effect (RULES v7) | 8h Windows | BTCUSDT, ETHUSDT | **CLOSED** | Cost Gate passed on ETH (Windows B: +0.1953%, C: +0.1894% > 0.14%) on Half 1, failed on BTC; closed by user before testing Half 2. |
| **k=21** | Forex Pair Spread, EURUSD vs GBPUSD (RULES v8) | D1 & H4 | EURUSD, GBPUSD | **CLOSED** | H4 failed Gate (gross +0.0141% < cost 0.0172%, net -0.0030%); D1 failed Line 0 (86 trades < 100, inconclusive) and Line 2 (95% CI [-0.1081%, +0.5356%]). |
| **k=22** | Crypto Extreme Liquidation Reversion (RULES v9) | 5m | BTCUSDT, ETHUSDT | **CLOSED** | Failed on Half 1 (2021-12 to 2023-10): stressed 30 bps net negative (BTC: -0.0642%, ETH: -0.0979%); MC random-entry p-values failed (BTC p=0.1230, ETH p=0.1075); 23/25 BTC & 22/25 ETH grid cells negative at 30 bps. Half 2 & hold-out untouched. |
| **k=23** | Intraday G8 FX Portfolio & Session Flows (RULES v10) | H1 | 28 G8 FX Pairs | **CLOSED** | Failed Half 1 Cost Gate (2015-01 to 2018-11): Combined 3-session B&R net -0.0798% (all) / -0.0433% (tight); Test 2 rank momentum net -0.0106% to -0.0296%. Session C Tight-Spread got +0.0055% net (MC p=0.0080), but CI [-0.0122%, +0.0231%], 2/4 pos yrs, & 2.0x stress (-0.0035%) failed. Half 2 & post-2022 untouched. |

---

Next idea number: k=24

Note: holdout_access.log contains 36 entries for Group B hold-out files written on 2026-11-23 during data creation. Their contents were not inspected and no test has used them.

