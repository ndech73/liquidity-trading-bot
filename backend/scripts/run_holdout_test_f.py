"""
run_holdout_test_f.py
---------------------
Official Test F on the Cold Hold-Out Data (RULES.md / RULES_v4.md).
Evaluates the final 3-pair European Majors model on untouched data:
  - Date Range: 2025-09-14 to 2026-09-13 (The 1-Year Cold Hold-Out)
  - Pairs: EURUSD, USDCHF, GBPUSD
  - Architecture: H1 24h Trap Entry, rho < 0, 1.5 ATR Stop, Full Swing Target (z >= 0.8)
  - Requirement:
      1. Mean gross outcome > 0
      2. Mean gross outcome >= 0.5 * dev_mean (+0.0426 ATR)
      3. Mean net outcome > 0
Single-use test: This is the ONE final test.
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))

from app.data.loader import load_candles
from app.entry.entry_rules import generate_trap_signals
from app.evaluation.edge_stats import holdout_test
from app.evaluation.outcomes import point_size
from app.evaluation.resample import resample_m15
from backend.app.exit.live_exit import check_trade_exit
from app.market_analyzer.math_analyzer import rolling_statistics
from app.market_analyzer.volatility import atr

PAIRS = ["EURUSD", "USDCHF", "GBPUSD"]
DEV_MEAN_GROSS = 0.0852  # Benchmark from development data


def simulate_holdout_pair(symbol: str, candles: pd.DataFrame) -> list[dict]:
    n = len(candles)
    atr_vals = atr(candles, period=14)
    _, _, z_scores = rolling_statistics(candles["close"], window=24)
    signals = generate_trap_signals(candles, symbol=symbol, lookback=24, max_cost_ratio=0.15)

    sig = signals.to_numpy()
    atr_arr = atr_vals.to_numpy(dtype=float)
    z_arr = z_scores.to_numpy(dtype=float)
    times = candles["time"].to_numpy()
    opens = candles["open"].to_numpy(dtype=float)
    spreads = candles["spread"].to_numpy(dtype=float)
    point = point_size(symbol)
    step = np.timedelta64(1, "h")

    trades = []
    busy_until = 0

    for i in np.flatnonzero(sig != 0):
        entry = i + 1
        if entry >= n - 1 or entry < busy_until or not atr_arr[i] > 0:
            continue

        direction = int(sig[i])
        entry_price = opens[entry]
        current_atr = atr_arr[i]
        cost_atr = (spreads[entry] * point) / current_atr

        exit_pos = None
        exit_price = None
        exit_reason = None

        for bar_idx in range(entry, min(n, entry + 25)):
            bars_held = bar_idx - entry

            if times[bar_idx] - times[entry] != bars_held * step:
                exit_pos = bar_idx
                exit_price = opens[bar_idx]
                exit_reason = "gap_exit"
                break

            candle_series = candles.iloc[bar_idx]
            decision = check_trade_exit(
                direction=direction,
                entry_price=entry_price,
                current_candle=candle_series,
                current_z_score=z_arr[bar_idx],
                current_atr=current_atr,
                bars_held=bars_held,
                max_bars=24,
                stop_loss_atr=1.5,
                target_z=0.8,
            )

            if decision is not None:
                exit_pos = bar_idx
                exit_price = decision.exit_price
                exit_reason = decision.exit_reason
                break

        if exit_pos is None:
            continue

        busy_until = exit_pos + 1
        move_atr = (exit_price - entry_price) / current_atr
        gross_atr = direction * move_atr
        net_atr = gross_atr - cost_atr
        t_dt = pd.Timestamp(times[entry])

        trades.append({
            "symbol": symbol,
            "entry_time": t_dt,
            "direction": direction,
            "bars_held": exit_pos - entry,
            "exit_reason": exit_reason,
            "move_atr": float(move_atr),
            "outcome_atr": float(gross_atr),
            "cost_atr": float(cost_atr),
            "net_atr": float(net_atr),
            "quarter": f"{t_dt.year}Q{t_dt.quarter}",
        })

    return trades


def run_holdout():
    print("=" * 80)
    print("OFFICIAL TEST F: THE COLD HOLD-OUT EVALUATION")
    print("Data Range: 2025-09-14 to 2026-09-13 (1 Untouched Year)")
    print("Basket: EURUSD, USDCHF, GBPUSD (H1 Timeframe)")
    print("=" * 80)

    all_trades = []
    pair_summaries = {}

    for symbol in PAIRS:
        # Load untouched hold-out data with explicit confirmation
        raw_m15 = load_candles(symbol, "M15", part="holdout", confirm_final_test=True)
        h1, _ = resample_m15(raw_m15, "H1")
        if len(h1) == 0:
            continue

        tr = simulate_holdout_pair(symbol, h1)
        all_trades.extend(tr)

        pair_gross = sum(t["outcome_atr"] for t in tr) if tr else 0.0
        pair_cost = sum(t["cost_atr"] for t in tr) if tr else 0.0
        pair_net = sum(t["net_atr"] for t in tr) if tr else 0.0
        pair_wins = sum(1 for t in tr if t["net_atr"] > 0)
        pair_summaries[symbol] = {
            "count": len(tr),
            "gross": pair_gross,
            "cost": pair_cost,
            "net": pair_net,
            "win_rate": (pair_wins / len(tr) * 100) if tr else 0.0,
        }

    if not all_trades:
        print("ERROR: No trades generated on holdout!")
        return

    df = pd.DataFrame(all_trades).sort_values("entry_time").reset_index(drop=True)

    holdout_outcomes = df["outcome_atr"].to_numpy(dtype=float)
    ht_result = holdout_test(dev_mean_outcome=DEV_MEAN_GROSS, holdout_outcomes=holdout_outcomes)

    mean_gross = float(df["outcome_atr"].mean())
    mean_cost = float(df["cost_atr"].mean())
    mean_net = float(df["net_atr"].mean())
    total_net = float(df["net_atr"].sum())
    win_pct = float((df["net_atr"] > 0).mean() * 100)

    print("\nHOLDOUT RESULTS BY PAIR:")
    print("-" * 80)
    for symbol, s in pair_summaries.items():
        print(f"  {symbol:6s}: {s['count']:3d} trades | Gross: {s['gross']:>+7.2f} ATR | Cost: {s['cost']:>5.2f} ATR | Net: {s['net']:>+7.2f} ATR | Win: {s['win_rate']:5.1f}%")

    print("\nHOLDOUT RESULTS BY QUARTER:")
    print("-" * 80)
    for q, q_df in df.groupby("quarter"):
        q_gross = q_df["outcome_atr"].sum()
        q_net = q_df["net_atr"].sum()
        q_win = (q_df["net_atr"] > 0).mean() * 100
        print(f"  {q}: {len(q_df):3d} trades | Gross: {q_gross:>+7.2f} ATR | Net: {q_net:>+7.2f} ATR | Win: {q_win:5.1f}%")

    print("\nEXIT REASONS ON HOLDOUT:")
    print("-" * 80)
    print(df["exit_reason"].value_counts(normalize=True).mul(100).round(1).astype(str) + "%")

    print("\n" + "=" * 80)
    print("FINAL TEST F VERDICT:")
    print("=" * 80)
    print(f"Total Holdout Trades          : {len(df)}")
    print(f"Development Mean Gross        : {DEV_MEAN_GROSS:>+7.4f} ATR")
    print(f"Holdout Mean Gross            : {mean_gross:>+7.4f} ATR (Required: >= +{0.5 * DEV_MEAN_GROSS:.4f} ATR)")
    print(f"Holdout Mean Cost             :  {mean_cost:.4f} ATR")
    print(f"Holdout Mean Net Outcome      : {mean_net:>+7.4f} ATR per trade")
    print(f"Holdout Total Net Profit      : {total_net:>+7.2f} ATR")
    print(f"Holdout Overall Win Rate      : {win_pct:5.1f}%")
    print(f"\nTEST F PASSED                 : {ht_result['passed']}")
    if ht_result['passed'] and mean_net > 0:
        print("OFFICIAL VERDICT              : *** EDGE CANDIDATE CERTIFIED ***")
        print("Next step                     : 3-month forward demo testing on live MT5.")
    else:
        print("OFFICIAL VERDICT              : NO EDGE ON HOLDOUT")
    print("=" * 80 + "\n")


if __name__ == "__main__":
    run_holdout()
