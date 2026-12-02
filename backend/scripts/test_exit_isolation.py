"""
test_exit_isolation.py
----------------------
Stage 3: Exit Module & Payoff Geometry Test under RULES_v4.md.
Evaluates the Exit Module on Vault 2:
  - Date Range: 2023-10-01 to 2024-09-30 (Vault 2: Second 12 months)
  - Timeframe: H1 (1-Hour)
  - Compares:
      1. Baseline: Fixed 1.5 ATR stop, Target z=0.0 (Equilibrium)
      2. Full Swing: Fixed 1.5 ATR stop, Target z=0.8 (Full Swing)
      3. Structural + Full Swing: Structural stop (trap extreme +/- 0.1 ATR), Target z=0.8
      4. Structural + Equilibrium: Structural stop, Target z=0.0
      5. Structural + Breakeven: Structural stop, Breakeven at +0.5 ATR profit, Target z=0.8
Single-use test: Vault 2 is stamped BURNED once evaluated.
"""

import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))

from app.data.loader import load_candles
from app.entry.entry_rules import calculate_invalidation_stop, generate_trap_signals
from app.evaluation.outcomes import point_size
from app.evaluation.resample import resample_m15
from backend.app.exit.live_exit import check_trade_exit
from app.market_analyzer.math_analyzer import rolling_statistics
from app.market_analyzer.volatility import atr

PAIRS = ["EURUSD", "GBPUSD", "USDCHF", "USDCAD", "NZDUSD", "EURJPY"]
VAULT_START = "2023-10-01"
VAULT_END = "2024-09-30"


@dataclass
class ExitConfig:
    name: str
    stop_mode: str        # "fixed" or "structural"
    target_z: float       # 0.0 = equilibrium, 0.8 = full swing
    max_bars: int = 24    # 24 hours on H1
    use_breakeven: bool = False
    be_trigger_atr: float = 0.5


def simulate_trades(
    symbol: str,
    candles: pd.DataFrame,
    signals: pd.Series,
    atr_vals: pd.Series,
    z_scores: pd.Series,
    config: ExitConfig,
) -> list[dict]:
    n = len(candles)
    sig = signals.to_numpy()
    atr_arr = atr_vals.to_numpy(dtype=float)
    z_arr = z_scores.to_numpy(dtype=float)
    times = candles["time"].to_numpy()
    opens = candles["open"].to_numpy(dtype=float)
    highs = candles["high"].to_numpy(dtype=float)
    lows = candles["low"].to_numpy(dtype=float)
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

        # Determine initial stop price
        if config.stop_mode == "structural":
            init_stop = calculate_invalidation_stop(
                direction=direction,
                signal_candle=candles.iloc[i],
                current_atr=current_atr,
                buffer_atr=0.1,
                entry_price=entry_price,
            )
            if init_stop is None:
                continue
        else:
            init_stop = entry_price - direction * 1.5 * current_atr

        active_stop = init_stop
        exit_pos = None
        exit_price = None
        exit_reason = None

        for bar_idx in range(entry, min(n, entry + config.max_bars + 1)):
            bars_held = bar_idx - entry

            # Gap check
            if times[bar_idx] - times[entry] != bars_held * step:
                exit_pos = bar_idx
                exit_price = opens[bar_idx]
                exit_reason = "gap_exit"
                break

            # Breakeven update check (evaluated before bar action)
            if config.use_breakeven:
                unrealized_profit_atr = direction * (closes[bar_idx - 1] - entry_price) / current_atr if bars_held > 0 else 0.0
                if unrealized_profit_atr >= config.be_trigger_atr:
                    # Move stop to entry + small buffer (0.05 ATR) to cover spread
                    be_stop = entry_price + direction * 0.05 * current_atr
                    if direction == 1 and be_stop > active_stop:
                        active_stop = be_stop
                    elif direction == -1 and be_stop < active_stop:
                        active_stop = be_stop

            candle_series = candles.iloc[bar_idx]
            decision = check_trade_exit(
                direction=direction,
                entry_price=entry_price,
                current_candle=candle_series,
                current_z_score=z_arr[bar_idx],
                current_atr=current_atr,
                bars_held=bars_held,
                max_bars=config.max_bars,
                target_z=config.target_z,
                active_stop_price=active_stop,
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

        trades.append({
            "symbol": symbol,
            "entry_time": pd.Timestamp(times[entry]),
            "direction": direction,
            "bars_held": exit_pos - entry,
            "exit_reason": exit_reason,
            "outcome_atr": float(outcome_atr),
            "cost_atr": float(cost_atr),
            "net_atr": float(net_atr),
        })

    return trades


def run_stage3():
    print("=" * 80)
    print("STAGE 3: EXIT MODULE & PAYOFF GEOMETRY EVALUATION (H1 TIMEFRAME)")
    print(f"Vault 2: {VAULT_START} to {VAULT_END} | 6 Major Pairs")
    print("=" * 80)

    # 1. Load and prepare all data once
    prepared_data = {}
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

        prepared_data[symbol] = {
            "candles": c,
            "atr": atr_vals,
            "z_scores": z_scores,
            "signals": signals,
        }

    configs = [
        ExitConfig("1. Baseline (Fixed 1.5 ATR Stop, z=0.0 Equilibrium)", stop_mode="fixed", target_z=0.0),
        ExitConfig("2. Fixed Stop (1.5 ATR) + Full Swing Target (z=0.8)", stop_mode="fixed", target_z=0.8),
        ExitConfig("3. Structural Stop + Full Swing Target (z=0.8)", stop_mode="structural", target_z=0.8),
        ExitConfig("4. Structural Stop + Equilibrium Target (z=0.0)", stop_mode="structural", target_z=0.0),
        ExitConfig("5. Structural Stop + Breakeven (+0.5 ATR) + Full Swing", stop_mode="structural", target_z=0.8, use_breakeven=True),
    ]

    print(f"\n{'Config / Geometry':<52s} {'Trades':<8s} {'Win%':<7s} {'AvgWin':<8s} {'AvgLoss':<9s} {'R':<5s} {'Net ATR/Tr':<12s} {'Total Net':<11s} {'Pairs>0':<7s}")
    print("-" * 125)

    all_config_results = {}

    for cfg in configs:
        cfg_trades = []
        pair_summaries = {}
        for symbol, data in prepared_data.items():
            tr = simulate_trades(
                symbol=symbol,
                candles=data["candles"],
                signals=data["signals"],
                atr_vals=data["atr"],
                z_scores=data["z_scores"],
                config=cfg,
            )
            cfg_trades.extend(tr)
            pair_net = sum(t["net_atr"] for t in tr) if tr else 0.0
            pair_summaries[symbol] = {
                "count": len(tr),
                "net_atr": pair_net,
                "win_pct": (np.array([t["net_atr"] for t in tr]) > 0).mean() * 100 if tr else 0.0,
            }

        if not cfg_trades:
            continue

        df_tr = pd.DataFrame(cfg_trades)
        wins = df_tr[df_tr["net_atr"] > 0]["net_atr"]
        losses = df_tr[df_tr["net_atr"] <= 0]["net_atr"]

        win_pct = len(wins) / len(df_tr) * 100
        avg_win = wins.mean() if len(wins) > 0 else 0.0
        avg_loss = abs(losses.mean()) if len(losses) > 0 else 0.0
        payoff_r = (avg_win / avg_loss) if avg_loss > 0 else 0.0
        mean_net = df_tr["net_atr"].mean()
        total_net = df_tr["net_atr"].sum()
        pos_pairs = sum(1 for p in pair_summaries.values() if p["net_atr"] > 0)

        all_config_results[cfg.name] = (cfg, pair_summaries, df_tr)

        print(f"{cfg.name:<52s} {len(df_tr):<8d} {win_pct:5.1f}% {avg_win:>+7.3f} {avg_loss:>8.3f} {payoff_r:4.2f} {mean_net:>+10.4f} ATR  {total_net:>+9.2f} ATR  {pos_pairs}/6")

    print("=" * 125)

    # Detailed breakdown for the best config
    best_name = max(all_config_results.keys(), key=lambda k: all_config_results[k][1] and sum(p["net_atr"] for p in all_config_results[k][1].values()))
    best_cfg, best_pairs, best_df = all_config_results[best_name]

    print(f"\nDetailed Pair Breakdown for Best Architecture:\n>>> {best_name} <<<")
    for symbol, p in best_pairs.items():
        print(f"  {symbol:6s}: {p['count']:3d} trades | Net: {p['net_atr']:>+7.2f} ATR | Win Rate: {p['win_pct']:5.1f}%")

    print("\nExit Reason Distribution for Best Architecture:")
    print(best_df["exit_reason"].value_counts(normalize=True).mul(100).round(1).astype(str) + "%")
    print("=" * 125 + "\n")


if __name__ == "__main__":
    run_stage3()
