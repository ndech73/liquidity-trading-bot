"""
simulate_10usd_sniper.py
------------------------
Simulation and Verification of the $10/Day Sniper Strategy:
  1. Pre-Trade Guard: Spread check (<= 1.8 pips), max deviation (<= 1.5 pips), rollover blackout.
  2. Cross-Sectional Sniper Entry: High statistical stretch (|Z| >= 2.0) on H1 + momentum confirmation candle ("going our way").
  3. Dynamic Breakeven: Once profit >= +6 pips, stop moves to entry + 1 pip (risk-free).
  4. Anti-Early Exit & Runner: Minimum target +10 pips ($10), trails 5 pips from peak to capture larger moves.
  5. Daily $10 Circuit Breaker: Halts trading once daily realized profit >= $10.00.
"""

import argparse
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))

from app.data.loader import load_candles
from app.evaluation.resample import resample_m15
from app.exit.sniper_exit_manager import SniperExitManager, SniperTradeState
from app.guard.trade_guard import pip_size, validate_pre_trade
from app.market_analyzer.math_analyzer import price_derivatives, rolling_statistics

DATA_DIR = BACKEND / "data_files"

ALL_9_PAIRS = [
    "EURUSD", "GBPUSD", "USDCHF", "USDCAD", "NZDUSD", "EURJPY",
    "AUDUSD", "USDJPY", "EURGBP",
]

CORE_4_PAIRS = ["GBPUSD", "EURJPY", "USDCHF", "EURUSD"]


def load_pairs_data(pairs_to_load: List[str]) -> Dict[str, pd.DataFrame]:
    """Loads and resamples pairs to H1 data strictly before 2025-09-14."""
    data = {}
    for sym in pairs_to_load:
        f_h1 = DATA_DIR / f"{sym}_H1.csv"
        f_m15 = DATA_DIR / f"{sym}_M15.csv"

        if f_h1.exists():
            df = pd.read_csv(f_h1, parse_dates=["time"])
            df = df[df["time"] < pd.Timestamp("2025-09-14")].copy().reset_index(drop=True)
        elif f_m15.exists():
            raw_m15 = load_candles(sym, "M15", part="development")
            df, _ = resample_m15(raw_m15, "H1")
        else:
            continue

        if "spread" not in df.columns:
            if "spread_first" in df.columns:
                df["spread"] = df["spread_first"]
            else:
                df["spread"] = 10.0

        # Precompute indicators
        _, _, z_scores = rolling_statistics(df["close"], window=24)
        vel, _ = price_derivatives(df["close"], step=1)

        df["z_score"] = z_scores
        df["velocity"] = vel
        data[sym] = df

    return data


def run_simulation(
    pairs: List[str] = CORE_4_PAIRS,
    daily_target_usd: float = 10.0,
    lot_size: float = 0.10,
    stop_pips: float = 10.0,
    target_pips: float = 10.0,
    breakeven_trigger_pips: float = 6.0,
    max_spread_pips: float = 1.8,
    max_deviation_pips: float = 1.5,
):
    print("=" * 85)
    print(f"SIMULATING $10/DAY SNIPER STRATEGY (BASKET: {pairs})")
    print(f"Daily Target: ${daily_target_usd:.2f} | Lot Size: {lot_size:.2f} | Stop: {stop_pips:.1f} pips | Target: {target_pips:.1f} pips")
    print(f"Breakeven at: +{breakeven_trigger_pips:.1f} pips -> locks +1.0 pip | Anti-Early Exit: Active")
    print("=" * 85)

    data = load_pairs_data(pairs)
    print(f"Successfully loaded {len(data)} currency pairs on H1 timeframe.")

    # Align timestamps
    common_times = set(data[pairs[0]]["time"])
    for p in pairs[1:]:
        if p in data:
            common_times = common_times.intersection(set(data[p]["time"]))
    sorted_times = sorted(list(common_times))

    print(f"Synchronized simulation across {len(sorted_times)} hourly time-steps.")

    pair_indexed = {sym: df.set_index("time") for sym, df in data.items()}
    exit_manager = SniperExitManager(lot_size=lot_size)

    active_trade: Optional[SniperTradeState] = None
    daily_pnl: Dict[str, float] = defaultdict(float)
    completed_trades: List[dict] = []

    for t in sorted_times:
        t_dt = pd.Timestamp(t)
        date_str = t_dt.strftime("%Y-%m-%d")
        server_hour = t_dt.hour

        # 1. Manage active trade if one exists
        if active_trade is not None:
            sym = active_trade.symbol
            if t in pair_indexed[sym].index:
                row = pair_indexed[sym].loc[t]
                decision = exit_manager.evaluate_bar(
                    trade=active_trade,
                    candle_open=float(row["open"]),
                    candle_high=float(row["high"]),
                    candle_low=float(row["low"]),
                    candle_close=float(row["close"]),
                )
                if decision is not None and decision.should_exit:
                    daily_pnl[date_str] += decision.profit_usd
                    completed_trades.append({
                        "symbol": sym,
                        "time": t_dt,
                        "date": date_str,
                        "year_month": t_dt.strftime("%Y-%m"),
                        "direction": active_trade.direction,
                        "exit_reason": decision.exit_reason,
                        "profit_pips": decision.profit_pips,
                        "profit_usd": decision.profit_usd,
                        "bars_held": active_trade.bars_held,
                    })
                    active_trade = None

        # 2. Check Daily Circuit Breaker: If already reached $10 today, DO NOT open new trades!
        if daily_pnl[date_str] >= daily_target_usd:
            continue

        if active_trade is not None:
            continue

        # 3. Cross-Sectional Scan across the basket for |Z| >= 2.0 with momentum confirmation
        candidates = []
        for sym in pairs:
            if sym not in pair_indexed or t not in pair_indexed[sym].index:
                continue

            row = pair_indexed[sym].loc[t]
            z = float(row["z_score"])
            vel = float(row["velocity"])
            c_open = float(row["open"])
            c_close = float(row["close"])
            spread_pts = float(row["spread"])

            if np.isnan(z) or np.isnan(vel):
                continue

            # Momentum Confirmation ("Going our way"):
            if z <= -2.0 and c_close > c_open and vel > 0:
                guard = validate_pre_trade(
                    symbol=sym,
                    expected_price=c_close,
                    current_price=c_close,
                    spread_points=spread_pts,
                    current_server_hour=server_hour,
                    max_spread_pips=max_spread_pips,
                    max_deviation_pips=max_deviation_pips,
                )
                if guard.is_valid:
                    candidates.append((abs(z), sym, 1, c_close))

            elif z >= 2.0 and c_close < c_open and vel < 0:
                guard = validate_pre_trade(
                    symbol=sym,
                    expected_price=c_close,
                    current_price=c_close,
                    spread_points=spread_pts,
                    current_server_hour=server_hour,
                    max_spread_pips=max_spread_pips,
                    max_deviation_pips=max_deviation_pips,
                )
                if guard.is_valid:
                    candidates.append((abs(z), sym, -1, c_close))

        if candidates:
            candidates.sort(key=lambda x: x[0], reverse=True)
            best_z, best_sym, best_dir, best_price = candidates[0]

            active_trade = exit_manager.init_trade(
                symbol=best_sym,
                direction=best_dir,
                entry_price=best_price,
                stop_pips=stop_pips,
                target_pips=target_pips,
                breakeven_trigger_pips=breakeven_trigger_pips,
            )

    if not completed_trades:
        print("No trades completed.")
        return

    df_tr = pd.DataFrame(completed_trades)
    df_daily = pd.Series(daily_pnl)

    win_trades = df_tr[df_tr["profit_usd"] > 0]
    loss_trades = df_tr[df_tr["profit_usd"] < 0]
    be_trades = df_tr[df_tr["exit_reason"] == "breakeven"]

    total_net_usd = df_tr["profit_usd"].sum()
    win_rate = len(win_trades) / len(df_tr) * 100
    avg_win = win_trades["profit_usd"].mean() if len(win_trades) > 0 else 0.0
    avg_loss = abs(loss_trades["profit_usd"].mean()) if len(loss_trades) > 0 else 0.0

    days_traded = len([d for d, pnl in daily_pnl.items() if pnl != 0])
    days_hit_target = len([d for d, pnl in daily_pnl.items() if pnl >= daily_target_usd])

    # Cumulative equity & drawdown calculation
    df_tr["cum_pnl"] = df_tr["profit_usd"].cumsum()
    df_tr["peak"] = df_tr["cum_pnl"].cummax()
    df_tr["drawdown"] = df_tr["peak"] - df_tr["cum_pnl"]
    max_dd = df_tr["drawdown"].max()

    profit_factor = (win_trades["profit_usd"].sum() / abs(loss_trades["profit_usd"].sum())) if len(loss_trades) > 0 else np.nan

    print("\n" + "=" * 85)
    print("STRATEGY PERFORMANCE REPORT")
    print("=" * 85)
    print(f"Total Trades Taken        : {len(df_tr)}")
    print(f"Total Net Profit          : ${total_net_usd:>+8.2f}")
    print(f"Profit Factor             : {profit_factor:5.2f}")
    print(f"Max Drawdown              : ${max_dd:>8.2f}")
    print(f"Overall Win Rate          : {win_rate:5.1f}%")
    print(f"Breakeven Trades (Saved)  : {len(be_trades)} ({len(be_trades)/len(df_tr)*100:.1f}%)")
    print(f"Average Winning Trade     : ${avg_win:>+6.2f} (Target was ${daily_target_usd:.2f})")
    print(f"Average Losing Trade      : ${avg_loss:>6.2f}")
    print(f"Trading Days Active       : {days_traded} days")
    print(f"Days Target Reached ($10+): {days_hit_target} days ({days_hit_target/max(1, days_traded)*100:.1f}%)")

    print("\nExit Reason Distribution:")
    print(df_tr["exit_reason"].value_counts(normalize=True).mul(100).round(1).astype(str) + "%")

    print("\nPerformance by Currency Pair:")
    for sym, g in df_tr.groupby("symbol"):
        net_sym = g["profit_usd"].sum()
        win_sym = (g["profit_usd"] > 0).mean() * 100
        print(f"  {sym:<8}: {len(g):3d} trades | Net: ${net_sym:>+7.2f} | Win: {win_sym:5.1f}%")

    print("\nRecent Monthly PnL Breakdown:")
    for ym, g in df_tr.groupby("year_month"):
        net_m = g["profit_usd"].sum()
        trades_m = len(g)
        wins_m = (g["profit_usd"] > 0).sum()
        print(f"  {ym}: {trades_m:2d} trades | Net: ${net_m:>+7.2f} | Win: {wins_m/trades_m*100:5.1f}%")

    print("=" * 85 + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--all", action="store_true", help="Run on all 9 pairs instead of 4 core pairs")
    args = parser.parse_args()

    selected = ALL_9_PAIRS if args.all else CORE_4_PAIRS
    run_simulation(pairs=selected)
