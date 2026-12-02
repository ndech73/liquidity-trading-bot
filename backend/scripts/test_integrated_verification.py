"""
test_integrated_verification.py
--------------------------------
Stage 4: Integrated System Verification under RULES_v4.md.
Evaluates the fully assembled trading system on Vault 3:
  - Date Range: 2024-10-01 to 2025-09-13 (Vault 3: Third 12 months)
  - Timeframe: H1 (1-Hour)
  - Pairs: All 6 pairs (EURUSD, GBPUSD, USDCHF, USDCAD, NZDUSD, EURJPY)
  - Integrated Architecture:
      * Analyzer: 24h rolling mu, sigma, z-score, autocorrelation rho
      * Entry: 24h false-breakout trap, rho < 0 regime shield, spread <= 15% ATR, blackout hours
      * Exit: Fixed 1.5 ATR stop loss, Full Swing Target (z >= 0.8), max 24 bars
  - Evaluation: Tests A, B, C, D, and E under RULES.md standards.
Single-use test: Vault 3 is stamped BURNED once evaluated.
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

PAIRS = ["EURUSD", "GBPUSD", "USDCHF", "USDCAD", "NZDUSD", "EURJPY"]
VAULT_START = "2024-10-01"
VAULT_END = "2025-09-13"


def simulate_vault3_pair(
    symbol: str,
    candles: pd.DataFrame,
    signals: pd.Series,
    atr_vals: pd.Series,
    z_scores: pd.Series,
    stop_loss_atr: float = 1.5,
    target_z: float = 0.8,
    max_bars: int = 24,
) -> list[dict]:
    n = len(candles)
    sig = signals.to_numpy()
    atr_arr = atr_vals.to_numpy(dtype=float)
    z_arr = z_scores.to_numpy(dtype=float)
    times = candles["time"].to_numpy()
    opens = candles["open"].to_numpy(dtype=float)
    closes = candles["close"].to_numpy(dtype=float)
    spreads = candles["spread"].to_numpy(dtype=float)
    point = point_size(symbol)
    step = np.timedelta64(1, "h")

    trades = []
    busy_until = 0

    for i in np.flatnonzero(sig != 0):
        entry = i + 1
        if entry >= n - 1:
            break
        if entry < busy_until:
            continue
        if not atr_arr[i] > 0:
            continue

        direction = int(sig[i])
        entry_price = opens[entry]
        current_atr = atr_arr[i]
        cost_atr = (spreads[entry] * point) / current_atr

        exit_pos = None
        exit_price = None
        exit_reason = None

        for bar_idx in range(entry, min(n, entry + max_bars + 1)):
            bars_held = bar_idx - entry

            # Gap check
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
                max_bars=max_bars,
                stop_loss_atr=stop_loss_atr,
                target_z=target_z,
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
        outcome_atr = direction * move_atr
        net_atr = outcome_atr - cost_atr

        t_dt = pd.Timestamp(times[entry])
        trades.append({
            "symbol": symbol,
            "signal_pos": i,
            "entry_time": t_dt,
            "direction": direction,
            "bars_held": exit_pos - entry,
            "exit_reason": exit_reason,
            "move_atr": float(move_atr),
            "outcome_atr": float(outcome_atr),
            "cost_atr": float(cost_atr),
            "net_atr": float(net_atr),
            "week": int(t_dt.isocalendar().week),
            "quarter": f"{t_dt.year}Q{t_dt.quarter}",
        })

    return trades


def run_stage4():
    print("=" * 80)
    print("STAGE 4: INTEGRATED SYSTEM VERIFICATION (H1 TIMEFRAME)")
    print(f"Vault 3: {VAULT_START} to {VAULT_END} | 6 Major Pairs")
    print("Full Architecture: 24h Trap Entry + rho<0 + 1.5 ATR Stop + Full Swing Target (z=0.8)")
    print("=" * 80)

    all_trades = []
    pair_summaries = {}

    for symbol in PAIRS:
        raw_m15 = load_candles(symbol, "M15", part="development")
        h1, _ = resample_m15(raw_m15, "H1")
        mask = (h1["time"] >= VAULT_START) & (h1["time"] <= VAULT_END)
        c = h1[mask].reset_index(drop=True)
        if len(c) == 0:
            continue

        atr_vals = atr(c, period=14)
        _, _, z_scores = rolling_statistics(c["close"], window=24)
        signals = generate_trap_signals(c, symbol=symbol, lookback=24, max_cost_ratio=0.15)

        tr = simulate_vault3_pair(
            symbol=symbol,
            candles=c,
            signals=signals,
            atr_vals=atr_vals,
            z_scores=z_scores,
            stop_loss_atr=1.5,
            target_z=0.8,
            max_bars=24,
        )

        all_trades.extend(tr)
        pair_net = sum(t["net_atr"] for t in tr) if tr else 0.0
        pair_gross = sum(t["outcome_atr"] for t in tr) if tr else 0.0
        pair_wins = sum(1 for t in tr if t["net_atr"] > 0)
        pair_summaries[symbol] = {
            "count": len(tr),
            "gross_atr": pair_gross,
            "net_atr": pair_net,
            "win_rate": (pair_wins / len(tr) * 100) if tr else 0.0,
        }

    if not all_trades:
        print("ERROR: No trades generated on Vault 3!")
        return

    df_trades = pd.DataFrame(all_trades)

    # Run official edge evaluation (k=1 under Vault protocol since Vault 3 is virgin)
    report = evaluate_edge(df_trades, k=1, seed=42)

    print("\nPair Breakdown on Vault 3:")
    for symbol, s in pair_summaries.items():
        print(f"  {symbol:6s}: {s['count']:3d} trades | Gross: {s['gross_atr']:>+7.2f} ATR | Net: {s['net_atr']:>+7.2f} ATR | Win: {s['win_rate']:5.1f}%")

    print("\nQuarter Breakdown on Vault 3:")
    for q, q_df in df_trades.groupby("quarter"):
        q_gross = q_df["outcome_atr"].sum()
        q_net = q_df["net_atr"].sum()
        q_win = (q_df["net_atr"] > 0).mean() * 100
        print(f"  {q}: {len(q_df):3d} trades | Gross: {q_gross:>+7.2f} ATR | Net: {q_net:>+7.2f} ATR | Win: {q_win:5.1f}%")

    print("\nExit Reason Breakdown:")
    print(df_trades["exit_reason"].value_counts(normalize=True).mul(100).round(1).astype(str) + "%")

    print("\n" + "=" * 80)
    print("OFFICIAL RULES.md TEST RESULTS (TESTS A - E):")
    print("=" * 80)
    print(f"Total Trades Evaluated (Test E)   : {report.n_trades} (Required: >= 300) -> {'PASS' if report.passed['E'] else 'FAIL'}")
    print(f"Mean Outcome Gross (Test A)        : {report.mean_outcome:>+7.4f} ATR | 95% CI: [{report.interval[0]:>+7.4f}, {report.interval[1]:>+7.4f}] -> {'PASS' if report.passed['A'] else 'FAIL'}")
    print(f"Mean Outcome Net of Costs (Test B) : {report.mean_outcome - report.mean_cost:>+7.4f} ATR (Cost: {report.mean_cost:.4f} ATR) -> {'PASS' if report.passed['B'] else 'FAIL'}")
    print(f"Beats Random Direction (Test C)    : {report.beat_fraction*100:5.1f}% (Required: >= {report.beat_required*100:4.1f}%) -> {'PASS' if report.passed['C'] else 'FAIL'}")
    print(f"Positive Pairs (Test D1)           : {report.pairs_positive}/{report.pairs_total} (Required: >= 4/6) -> {'PASS' if report.pairs_positive >= 4 else 'FAIL'}")
    print(f"Positive Quarters (Test D2)        : {report.quarter_share_positive*100:5.1f}% (Required: >= 70.0%) -> {'PASS' if report.quarter_share_positive >= 0.70 else 'FAIL'}")
    print(f"Overall Test D Verdict             : {'PASS' if report.passed['D'] else 'FAIL'}")
    print(f"\nFINAL VERDICT                      : {report.verdict}")
    print("=" * 80)


if __name__ == "__main__":
    run_stage4()
