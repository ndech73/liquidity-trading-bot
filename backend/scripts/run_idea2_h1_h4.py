"""
run_idea2_h1_h4.py
------------------
Evaluates Idea #2 (Failed Auction Reversal) on H1 (1-Hour) and H4 (4-Hour) timeframes:
  - Long  : sweeps active swing low AND closes above Value Area Low (VAL)
  - Short : sweeps active swing high AND closes below Value Area High (VAH)
Tested across all 6 pairs on development data.
"""

import sys
import time
from pathlib import Path
import numpy as np
import pandas as pd

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))

from app.data.loader import load_candles
from app.evaluation.edge_stats import evaluate_edge, format_report
from app.evaluation.outcomes import build_trades, point_size
from app.evaluation.resample import resample_m15
from app.market_analyzer.liquidity import liquidity_levels
from app.market_analyzer.volatility import atr
from app.market_analyzer.volume_profile import value_area, volume_profile

PAIRS = ["EURUSD", "GBPUSD", "USDCHF", "USDCAD", "NZDUSD", "EURJPY"]
HORIZON = 8
VALUE_SHARE = 0.70


def get_bin_size(symbol: str) -> float:
    return 0.01 if "JPY" in symbol.upper() else 0.0001


def generate_signals_for_pair(symbol: str, candles: pd.DataFrame, profile_window: int = 50) -> pd.Series:
    bin_size = get_bin_size(symbol)
    n = len(candles)
    signals = np.zeros(n, dtype=int)
    closes = candles["close"].to_numpy(dtype=float)

    # 1. Identify swing points & sweeps
    levels = liquidity_levels(candles, left=2, right=2)
    valid = levels[levels["swept_at"].notna() & (levels["known_at"] <= levels["swept_at"])]
    low_sweeps = set(valid[valid["kind"] == "swing_low"]["swept_at"])
    high_sweeps = set(valid[valid["kind"] == "swing_high"]["swept_at"])

    # 2. Only examine candles where a sweep occurred
    swept_candles = sorted(list(low_sweeps | high_sweeps))
    valid_candidates = [i for i in swept_candles if i >= profile_window and i < n - HORIZON]

    for i in valid_candidates:
        is_low_sweep = i in low_sweeps
        is_high_sweep = i in high_sweeps

        if is_low_sweep and is_high_sweep:
            continue

        start = i - profile_window + 1
        recent = candles.iloc[start : i + 1]
        prof = volume_profile(recent, bin_size)
        area = value_area(prof, VALUE_SHARE)
        if area is None:
            continue
        val, vah = area

        if is_low_sweep and closes[i] > val:
            signals[i] = 1
        elif is_high_sweep and closes[i] < vah:
            signals[i] = -1

    return pd.Series(signals, index=candles.index)


def evaluate_timeframe(timeframe: str, profile_window: int):
    candle_mins = 60 if timeframe == "H1" else 240
    print("=" * 65)
    print(f"EVALUATING IDEA #2 ON {timeframe} TIMEFRAME")
    print(f"Pairs: {', '.join(PAIRS)} | Window: {profile_window} bars | Horizon: {HORIZON} bars")
    print("=" * 65)

    all_trades_list = []
    t_start = time.time()

    for symbol in PAIRS:
        raw_m15 = load_candles(symbol, "M15", part="development")
        candles, _ = resample_m15(raw_m15, timeframe)
        atr_vals = atr(candles, period=14)

        signals = generate_signals_for_pair(symbol, candles, profile_window=profile_window)
        trades = build_trades(symbol, candles, signals, atr_vals, horizon=HORIZON, candle_minutes=candle_mins)
        if len(trades) > 0:
            trades["net_atr"] = trades["outcome_atr"] - trades["cost_atr"]
        all_trades_list.append(trades)

        n_t = len(trades)
        gross = trades["outcome_atr"].mean() if n_t > 0 else 0.0
        cost = trades["cost_atr"].mean() if n_t > 0 else 0.0
        net = trades["net_atr"].mean() if n_t > 0 else 0.0
        print(f"  {symbol:6s}: {n_t:5d} trades | Gross: {gross:>+7.4f} | Cost: {cost:.4f} | Net: {net:>+7.4f} ATR")

    combined = pd.concat(all_trades_list, ignore_index=True)
    print(f"\nTotal trades on {timeframe}: {len(combined):,} in {time.time() - t_start:.1f}s")
    print("-" * 65)
    report = evaluate_edge(combined, k=2, seed=0)
    print(format_report(report))
    print("=" * 65 + "\n")
    return report


def main():
    # H1 evaluation (50 bars = ~2 days)
    evaluate_timeframe("H1", profile_window=50)

    # H4 evaluation (12 bars = 48 hours)
    evaluate_timeframe("H4", profile_window=12)


if __name__ == "__main__":
    main()
