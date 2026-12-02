"""
evaluate_3pair_basket.py
------------------------
Official Edge Evaluation for the 3 European Majors Basket:
  - Pairs: EURUSD, USDCHF, GBPUSD
  - Timeframe: H1 (1-Hour)
  - Strategy: 24h Trap Entry, rho < 0, 1.5 ATR Stop, Full Swing Target (z >= 0.8)
  - Period: 2022-10-15 to 2025-09-13 (Full Development History)
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))

from app.data.loader import load_candles
from app.entry.entry_rules import generate_trap_signals
from app.evaluation.edge_stats import evaluate_edge
from app.evaluation.outcomes import point_size
from app.evaluation.resample import resample_m15
from backend.app.exit.live_exit import check_trade_exit
from app.market_analyzer.math_analyzer import rolling_statistics
from app.market_analyzer.volatility import atr

PAIRS = ["EURUSD", "USDCHF", "GBPUSD"]


def main():
    all_trades = []

    for symbol in PAIRS:
        raw = load_candles(symbol, "M15", part="development")
        c, _ = resample_m15(raw, "H1")
        atr_vals = atr(c, period=14)
        _, _, z_scores = rolling_statistics(c["close"], window=24)
        signals = generate_trap_signals(c, symbol=symbol, lookback=24, max_cost_ratio=0.15)

        n = len(c)
        sig = signals.to_numpy()
        atr_arr = atr_vals.to_numpy(dtype=float)
        z_arr = z_scores.to_numpy(dtype=float)
        times = c["time"].to_numpy()
        opens = c["open"].to_numpy(dtype=float)
        spreads = c["spread"].to_numpy(dtype=float)
        point = point_size(symbol)
        step = np.timedelta64(1, "h")

        busy_until = 0
        for i in np.flatnonzero(sig != 0):
            entry = i + 1
            if entry >= n - 1 or entry < busy_until or not atr_arr[i] > 0:
                continue
            direction = int(sig[i])
            entry_price = opens[entry]
            cost_atr = (spreads[entry] * point) / atr_arr[i]

            exit_pos = None
            exit_price = None
            for b in range(entry, min(n, entry + 25)):
                bars_held = b - entry
                if times[b] - times[entry] != bars_held * step:
                    exit_pos = b
                    exit_price = opens[b]
                    break
                dec = check_trade_exit(
                    direction=direction,
                    entry_price=entry_price,
                    current_candle=c.iloc[b],
                    current_z_score=z_arr[b],
                    current_atr=atr_arr[i],
                    bars_held=bars_held,
                    max_bars=24,
                    stop_loss_atr=1.5,
                    target_z=0.8,
                )
                if dec is not None:
                    exit_pos = b
                    exit_price = dec.exit_price
                    break
            if exit_pos is None:
                continue
            busy_until = exit_pos + 1
            move_atr = (exit_price - entry_price) / atr_arr[i]
            gross_atr = direction * move_atr
            net_atr = gross_atr - cost_atr
            t_dt = pd.Timestamp(times[entry])
            all_trades.append({
                "symbol": symbol,
                "entry_time": t_dt,
                "direction": direction,
                "move_atr": float(move_atr),
                "outcome_atr": float(gross_atr),
                "cost_atr": float(cost_atr),
                "net_atr": float(net_atr),
                "week": int(t_dt.isocalendar().week),
                "quarter": f"{t_dt.year}Q{t_dt.quarter}",
            })

    df = pd.DataFrame(all_trades).sort_values("entry_time").reset_index(drop=True)
    report = evaluate_edge(df, k=1, seed=42)

    pass_a = "PASS" if report.passed["A"] else "FAIL"
    pass_b = "PASS" if report.passed["B"] else "FAIL"
    pass_c = "PASS" if report.passed["C"] else "FAIL"
    pass_d = "PASS" if report.passed["D"] else "FAIL"
    pass_e = "PASS" if report.passed["E"] else "FAIL"

    print("\n" + "=" * 80)
    print("3-PAIR EUROPEAN MAJORS SCORECARD (EURUSD, USDCHF, GBPUSD)")
    print("=" * 80)
    print(f"Total Trades Evaluated (Test E)   : {report.n_trades} -> {pass_e}")
    print(f"Mean Gross Outcome (Test A)        : {report.mean_outcome:>+7.4f} ATR | 95% CI: [{report.interval[0]:>+7.4f}, {report.interval[1]:>+7.4f}] -> {pass_a}")
    print(f"Mean Spread Cost                   : {report.mean_cost:>7.4f} ATR")
    print(f"Mean Net Outcome (Test B)          : {report.mean_outcome - report.mean_cost:>+7.4f} ATR -> {pass_b}")
    print(f"Total Net PnL                      : {df['net_atr'].sum():>+7.2f} ATR")
    print(f"Win Rate                           : {(df['net_atr'] > 0).mean() * 100:5.1f}%")
    print(f"Beats Random Direction (Test C)    : {report.beat_fraction * 100:5.1f}% (Needed: >= 99.0%) -> {pass_c}")
    print(f"Positive Pairs (Gross)             : {report.pairs_positive}/{report.pairs_total}")
    print(f"Positive Quarters                  : {report.quarter_share_positive * 100:5.1f}%")
    print(f"Overall Test D Verdict             : {pass_d}")
    print(f"\nFINAL VERDICT                      : {report.verdict}")
    print("=" * 80 + "\n")


if __name__ == "__main__":
    main()
