# RULES_v4.md - H4 False-Breakout Trap with Fixed ATR Target (Idea 14)

Written: 2026-11-14, BEFORE the final run.
Once this file is committed, nothing in sections 1-8 may change.
The only allowed edits are new dated lines in the Test Log (section 9)
and the Changelog (section 10).
RULES.md, RULES_v2.md, and RULES_v3.md stay as they are.

## 1. Why this file exists

In Idea 12 (RULES_v2.md), the H4 false-breakout trap pattern demonstrated
a genuine market edge before costs:
- Gross outcome: +0.0517 ATR
- Win rate: 61.9%
- Test D passed (6/6 pairs positive, 83% of calendar quarters positive)
- Test E passed (2,986 trades)

However, Idea 12 failed Test B (margin net was -0.0260 ATR) because it
exited at the moving average midline (z = 0). This cut winning trades short
at an average of only +0.5585 ATR, making wins too small relative to the
1.5 ATR stop loss to overcome the retail broker spread (0.0622 ATR) plus
the required 1.25x safety margin.

Idea 13 tested daily compression breakouts and failed decisively (-0.1243 ATR
gross).

In Idea 14, we return to the proven H4 trap pattern, but replace the
sliding z = 0 exit with a symmetric Fixed ATR Target (1.5 ATR target vs
1.5 ATR stop loss), giving a 1:1 risk-to-reward ratio. This ensures winning
trades capture a full +1.50 ATR move, making the ~0.06 ATR spread cost
less than 5% of a win.

## 2. Honest record of what went before (k = 14)

Thirteen ideas were tested before this one:
- Idea 1: Sweep study (RULES.md)
- Ideas 2 to 8: Seven ideas in RULES.md
- Ideas 9a, 9b, 9c: Three runs of idea 9 in RULES.md
- Idea 12: H4 trap with z = 0 midline exit (RULES_v2.md)
- Idea 13: Daily compression breakout (RULES_v3.md)

This run is the 14th idea (k = 14).

## 3. The model being tested (frozen)

- Timeframe: H4 only, built from complete M15 candles (16 per H4 candle,
  incomplete ones dropped).
- Pairs: EURUSD, GBPUSD, USDCHF, USDCAD, NZDUSD, EURJPY. All six.
  None may be dropped.
- Entry: generate_trap_signals in app/entry/entry_rules.py with lookback 6
  (24 hours) and max_cost_ratio 0.15, exactly as committed.
- Stop Loss: 1.5 x ATR(14) from entry price, checked FIRST.
- Profit Target: 1.5 x ATR(14) from entry price (Long: entry + 1.5 ATR;
  Short: entry - 1.5 ATR).
- Time Limit: 6 H4 candles (24 hours) after the entry candle.
- The run is only allowed if app/entry, app/exit and app/market_analyzer
  have no uncommitted changes.
- Data: development data only (before 2025-09-14), using the default
  load_candles(). The hold-out is not touched.

## 4. How one trade is measured

1. The signal is made at the close of candle i. Entry is at the OPEN of
   candle i+1.
2. Stop price = entry_price - direction * 1.5 * ATR(14) of candle i.
   Target price = entry_price + direction * 1.5 * ATR(14) of candle i.
3. Starting at the entry candle, each candle j up to entry + 6 is checked
   in this strict order:
   a. Gap: if the candle does not follow the previous one back-to-back
      (time diff != bars_held x 4 hours), exit at that candle's open with
      reason "gap_exit".
   b. Stop FIRST: if the candle's open is already at or past the stop price,
      exit at the open. Otherwise, if the candle's low (long) or high (short)
      touches the stop price, exit at the stop price with reason "stop_loss".
   c. Target: if the candle's open is already at or past the target price,
      exit at the open. Otherwise, if the candle's high (long) or low (short)
      touches the target price, exit at the target price with reason "target_atr".
   d. Time limit: if bars_held >= 6 candles, exit at the candle's close
      with reason "time_limit".
4. Overlap: while a trade is open on a pair, new signals on that pair are
   skipped. A signal on the exit candle of a finished trade is allowed.
5. Outcome = (exit price - entry price) x direction / ATR(14) at signal candle.
6. Cost = the spread of the FIRST M15 candle inside the entry H4 candle
   (spread_first), in ATR.
7. Opposite trade: each trade has a mirrored trade in the opposite direction
   starting at the same entry price and time, with its own 1.5 ATR stop,
   1.5 ATR target, gap, and time limit.

## 5. The tests (development data). k = 14

| Test | Question | Pass mark |
|------|----------|-----------|
| A. Pattern exists | Is the average outcome, before costs, above zero? | The (100 - 5/14)% = 99.643% range, made by resampling whole weeks (with year) 20,000 times, is entirely above zero |
| B. Beats costs | Is the outcome bigger than the cost, with a safety margin? | Average outcome minus 1.25 x average cost (spread_first) is above zero |
| C. Beats random | Does it beat random directions? | For every trade, work out the result of the opposite trade. Run 10,000 coin-flip runs. The real average must beat at least 9,993 of 10,000 (that is 99.929%, or 100 - 1/14) |
| D. Repeats | Does it hold across pairs and time? | Average outcome above zero (before costs) in at least 4 of 6 pairs AND in at least 70% of calendar quarters with at least 5 trades |
| E. Enough data | Are there enough trades? | At least 300 trades in total |
| F. Hold-out | Does it hold on unseen data? | Run ONCE, only after A-E all pass. At least 30 trades. Before-cost average above zero, at least half the size it had on development data, AND average outcome minus 1.25 x average cost above zero |

## 6. Validity checks

The run is INVALID if any of these fails:
- The last candle used is before 2025-09-14, and holdout_access.log has
  no new line.
- All six pairs have trades.
- No two trades overlap on the same pair, and every entry is exactly one
  candle after its signal.
- The unit tests pass, including: stop-first order (with a deliberate-break
  check); gaps fill at open; and no-look-ahead test.
- The number of trades where stop and target were both touched on the exit
  candle is printed (stop-first applied).

If a run is invalid, only the failed check may be fixed. The fix is written
in the Test Log and must not be chosen by looking at which way it moves the result.

## 7. Verdict

- Pass A, B, C, D and E -> run Test F once on the hold-out data.
- Pass F too -> "edge candidate" for forward demo testing.
- Fail any test -> "this idea is closed". No new exit, no dropped pair,
  no re-run. Any new idea starts at k = 15.

## 8. Not allowed

- Changing any mark, setting, pair, exit or cost rule after seeing a result.
- Changing the target from 1.5 ATR or the stop from 1.5 ATR after seeing a result.
- Running the model on H1 or any other timeframe under this file.
- Looking at the hold-out before Test F, or running Test F twice.
- Leaving a run, valid or invalid, out of the Test Log.

## 9. Test Log

| Date | Idea | k | A | B | C | D | E | F | Notes |
|------|------|---|---|---|---|---|---|---|-------|
| 2026-11-14 | H4 Trap with Fixed 1.5 ATR Target | 14 | FAIL | FAIL | FAIL | FAIL | PASS | - | NO EDGE FOUND: failed A, B, C, D |

## 10. Changelog

- 2026-11-14: File created before any code or simulation run. Idea 14 defined with fixed 1.5 ATR target, 1.5 ATR stop, 6-bar time limit.
- 2026-11-14: Single final run on development data completed. All Section 6 checks passed. Total trades: 2,251. Gross: +0.0399 ATR, cost_first: 0.0376 ATR, margin net: -0.0071 ATR. Idea 14 is closed. Any next idea starts at k = 15.
