"""
test_entry_isolation.py
-----------------------
Stage 2: Entry Module Isolation Test under RULES_v4.md.
Evaluates the RAW Entry Signal in complete isolation on Vault 1:
  - Date Range: 2022-10-15 to 2023-09-30 (Vault 1: First 12 months)
  - Timeframes: H1 (1-Hour) and H4 (4-Hour)
  - Method: Measures RAW forward price drift at +1, +2, +4, and +8 bars.
  - Zero stop loss, zero profit targets, zero exit rules.
Single-use test: Vault 1 is stamped BURNED once evaluated.
"""

import sys
from pathlib import Path
import numpy as np
import pandas as pd

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))

from app.data.loader import load_candles
from app.entry.entry_rules import generate_trap_signals
from app.evaluation.outcomes import point_size
from app.evaluation.resample import resample_m15
from app.market_analyzer.volatility import atr

PAIRS = ["EURUSD", "GBPUSD", "USDCHF", "USDCAD", "NZDUSD", "EURJPY"]
VAULT_START = "2022-10-15"
VAULT_END = "2023-09-30"


def evaluate_raw_drift(timeframe: str, lookback: int, horizons=(1, 2, 4, 8)):
    print("=" * 70)
    print(f"STAGE 2: RAW ENTRY SIGNAL ISOLATION ({timeframe} TIMEFRAME)")
    print(f"Vault 1: {VAULT_START} to {VAULT_END} | Lookback: {lookback} (24h) | Horizons: {horizons}")
    print("=" * 70)

    results_by_horizon = {h: [] for h in horizons}

    for symbol in PAIRS:
        raw_m15 = load_candles(symbol, "M15", part="development")
        candles, _ = resample_m15(raw_m15, timeframe)

        # Slice strictly to Vault 1
        mask = (candles["time"] >= VAULT_START) & (candles["time"] <= VAULT_END)
        c = candles[mask].reset_index(drop=True)
        if len(c) == 0:
            continue

        atr_vals = atr(c, period=14).to_numpy()
        signals = generate_trap_signals(c, symbol=symbol, lookback=lookback, max_cost_ratio=0.15).to_numpy()

        opens = c["open"].to_numpy()
        closes = c["close"].to_numpy()
        n = len(c)

        for h in horizons:
            trades = []
            for i in np.flatnonzero(signals != 0):
                entry = i + 1
                exit_bar = entry + h
                if exit_bar >= n:
                    continue
                if not atr_vals[i] > 0:
                    continue

                direction = int(signals[i])
                entry_price = opens[entry]
                exit_price = closes[exit_bar]

                move_atr = (exit_price - entry_price) / atr_vals[i]
                drift_atr = direction * move_atr
                trades.append(drift_atr)

            mean_drift = float(np.mean(trades)) if len(trades) > 0 else 0.0
            win_pct = float((np.array(trades) > 0).mean() * 100) if len(trades) > 0 else 0.0
            results_by_horizon[h].append({
                "symbol": symbol,
                "count": len(trades),
                "mean_drift": mean_drift,
                "win_pct": win_pct,
            })

    # Summary table across all horizons
    print(f"\n{'Horizon':<10s} {'Total Signals':<15s} {'Average Drift (ATR)':<22s} {'Pairs > 0':<12s} {'Win Rate':<10s}")
    print("-" * 70)

    for h in horizons:
        pair_res = results_by_horizon[h]
        tot_sigs = sum(r["count"] for r in pair_res)
        avg_drift = np.mean([r["mean_drift"] for r in pair_res]) if pair_res else 0.0
        pairs_pos = sum(1 for r in pair_res if r["mean_drift"] > 0)
        avg_win = np.mean([r["win_pct"] for r in pair_res]) if pair_res else 0.0
        print(f"+{h} bars     {tot_sigs:<15d} {avg_drift:>+10.4f} ATR            {pairs_pos}/6         {avg_win:5.1f}%")

    print("\nPair Breakdown at +4 bars (Primary Reaction Window):")
    for r in results_by_horizon[4]:
        print(f"  {r['symbol']:6s}: {r['count']:4d} sigs | Drift: {r['mean_drift']:>+7.4f} ATR | Win: {r['win_pct']:5.1f}%")

    print("=" * 70 + "\n")


def main():
    # 1. Evaluate on H1 (1-Hour, lookback=24)
    evaluate_raw_drift("H1", lookback=24)

    # 2. Evaluate on H4 (4-Hour, lookback=6)
    evaluate_raw_drift("H4", lookback=6)


if __name__ == "__main__":
    main()
