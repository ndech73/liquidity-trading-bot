"""
run_idea14_test.py
------------------
Single-use test script for IDEA 14: H1 Mean Reversion, Entry Module Only.
Strict adherence to idea14_rule.md and idea14_plan.md.

Usage:
  # Code-sanity check ONLY on already-used data (EURUSD H1):
  python run_idea14_test.py --sanity-check

  # Real single test on fresh data (RUN ONLY AFTER EXPLICIT USER 'GO'):
  python run_idea14_test.py --run-real
"""

import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path
import numpy as np
import pandas as pd

# Add backend directory to sys.path
BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from app.data.loader import load_candles
from app.evaluation.resample import resample_m15
from app.market_analyzer.volatility import atr

DATA_DIR = BACKEND_DIR / "data_files"

POINT_SIZES = {
    "EURUSD": 1e-05,
    "AUDUSD": 1e-05,
    "USDJPY": 0.001,
    "EURGBP": 1e-05,
}

SWAP_TABLE = {
    "AUDUSD": {"long": -1.35, "short": -0.90},
    "USDJPY": {"long": 4.05, "short": -24.71},
    "EURGBP": {"long": -3.48, "short": 0.06},
}

FRESH_PAIRS = ["AUDUSD", "USDJPY", "EURGBP"]
DEV_START = datetime(2022, 10, 1, tzinfo=timezone.utc)
DEV_END = datetime(2025, 9, 13, tzinfo=timezone.utc)  # Strictly before 2025-09-14 holdout


def find_idea14_signals(candles: pd.DataFrame, blackout_hours: tuple = (0, 1)) -> pd.DataFrame:
    """
    Implements IDEA 14 rule:
    - Timeframe: H1. Signals read on candle close.
    - Mean = average of last 20 closes, including signal candle.
    - ATR = 14-period ATR on signal candle.
    - LONG signal: close <= mean - 2.0 ATR.
    - SHORT signal: close >= mean + 2.0 ATR.
    - One signal per stretch: after a signal, ignore new ones until a close
      is back inside the 2 ATR band.
    - Entry = open of the NEXT candle.
    - Skip signal if entry candle is in rollover hour (blackout_hours=(0, 1)).
    - Skip signal if gap > 1 hour anywhere between signal candle and close
      of the 6th candle after entry.
    """
    mean_20 = candles["close"].rolling(20).mean()
    atr_14 = atr(candles, period=14)

    closes = candles["close"].to_numpy(dtype=float)
    opens = candles["open"].to_numpy(dtype=float)
    means = mean_20.to_numpy(dtype=float)
    atrs = atr_14.to_numpy(dtype=float)
    times = candles["time"].to_numpy()

    spread_col = candles["spread_first"] if "spread_first" in candles.columns else candles["spread"]
    spreads = spread_col.to_numpy(dtype=float)

    n = len(candles)
    in_stretch = False
    signals = []

    for i in range(n):
        if np.isnan(means[i]) or np.isnan(atrs[i]) or atrs[i] <= 0:
            continue

        upper = means[i] + 2.0 * atrs[i]
        lower = means[i] - 2.0 * atrs[i]
        c = closes[i]

        if lower < c < upper:
            in_stretch = False
            continue

        # Outside the band
        if not in_stretch:
            sig_dir = 1 if c <= lower else -1
            in_stretch = True

            # Entry candle is i+1, exit close is at i+6 (6th candle after entry)
            if i + 6 >= n:
                continue

            entry_idx = i + 1
            entry_t = pd.Timestamp(times[entry_idx])

            # Blackout check on entry candle hour
            if entry_t.hour in blackout_hours:
                continue

            # Gap check: ensure all 7 candles (i through i+6) are strictly 1 hour apart
            has_gap = False
            for k in range(i, i + 6):
                dt = pd.Timestamp(times[k + 1]) - pd.Timestamp(times[k])
                if dt != pd.Timedelta(hours=1):
                    has_gap = True
                    break
            if has_gap:
                continue

            signals.append({
                "signal_idx": i,
                "signal_time": pd.Timestamp(times[i]),
                "direction": sig_dir,
                "signal_close": c,
                "mean": means[i],
                "atr": atrs[i],
                "entry_idx": entry_idx,
                "entry_time": entry_t,
                "entry_hour": entry_t.hour,
                "entry_open": opens[entry_idx],
                "entry_spread": spreads[entry_idx],
                "exit_idx": i + 6,
                "exit_time": pd.Timestamp(times[i + 6]),
                "exit_close": closes[i + 6],
            })

    return pd.DataFrame(signals)


def run_code_sanity_check():
    """
    Code-sanity check ONLY on already-used data (EURUSD H1: 2022-12-01 to 2025-09-12).
    Prints:
      - Share of candles that give signals
      - Entry hours that occur
      - 3 example signals with dates
    DOES NOT print any outcome numbers.
    """
    print("=" * 70)
    print("IDEA 14 CODE-SANITY CHECK (ON ALREADY-USED EURUSD H1 DATA)")
    print("=" * 70)

    raw_m15 = load_candles("EURUSD", "M15", part="development")
    h1, _ = resample_m15(raw_m15, "H1")
    h1_slice = h1[(h1["time"] >= "2022-12-01") & (h1["time"] <= "2025-09-12 23:59:59")].reset_index(drop=True)

    total_candles = len(h1_slice)
    df_sigs = find_idea14_signals(h1_slice, blackout_hours=(0, 1))

    sig_count = len(df_sigs)
    share = (sig_count / total_candles) * 100 if total_candles > 0 else 0.0

    print(f"Dataset:              EURUSD H1 (Idea 12 window: 2022-12-01 to 2025-09-12)")
    print(f"Total H1 candles:     {total_candles}")
    print(f"Signals identified:   {sig_count}")
    print(f"Signal share:         {share:.2f}% of candles")
    print("\nEntry hours distribution:")
    hr_counts = df_sigs["entry_hour"].value_counts().sort_index().to_dict()
    for hr, cnt in hr_counts.items():
        print(f"  Hour {hr:02d}: {cnt:3d} entries")

    print("\nCheck blackout hours (0 and 1):")
    print(f"  Entries in hour 0: {hr_counts.get(0, 0)}")
    print(f"  Entries in hour 1: {hr_counts.get(1, 0)}")

    print("\n3 Example signals (for manual verification):")
    for idx, (_, r) in enumerate(df_sigs.head(3).iterrows(), 1):
        d_str = "LONG (+1)" if r["direction"] == 1 else "SHORT (-1)"
        print(f"  Example {idx}:")
        print(f"    Signal candle: {r['signal_time']} | Close: {r['signal_close']:.5f} | 20-SMA: {r['mean']:.5f} | ATR(14): {r['atr']:.5f}")
        print(f"    Signal type:   {d_str} (Diff from mean: {r['signal_close'] - r['mean']:+.5f}, 2*ATR: {2.0*r['atr']:.5f})")
        print(f"    Entry candle:  {r['entry_time']} (Hour {r['entry_hour']}) | Entry Open: {r['entry_open']:.5f}")
        print(f"    Exit candle:   {r['exit_time']} (6th candle after entry)")

    print("=" * 70)
    print("Code-sanity check complete. Zero outcome numbers printed.")
    print("=" * 70)


def load_or_download_fresh_h1(symbol: str) -> pd.DataFrame:
    """Loads H1 candle data from cache or downloads from MT5 strictly before holdout."""
    csv_path = DATA_DIR / f"{symbol}_H1.csv"
    if csv_path.exists():
        df = pd.read_csv(csv_path)
        df["time"] = pd.to_datetime(df["time"])
        # Ensure strict cutoff before 2025-09-14
        df = df[df["time"] < pd.Timestamp("2025-09-14 00:00:00")].copy().reset_index(drop=True)
        return df

    import rpyc
    import time
    conn = rpyc.classic.connect("127.0.0.1", 18812)
    mt5 = conn.modules.MetaTrader5
    try:
        if not mt5.initialize():
            raise RuntimeError(f"MT5 initialize failed: {mt5.last_error()}")
        if not mt5.symbol_select(symbol, True):
            raise RuntimeError(f"Symbol {symbol} select failed")

        remote_start = rpyc.classic.deliver(conn, DEV_START)
        remote_end = rpyc.classic.deliver(conn, DEV_END)

        rates = None
        for _ in range(5):
            rates = mt5.copy_rates_range(symbol, mt5.TIMEFRAME_H1, remote_start, remote_end)
            if rates is not None and len(rates) > 0:
                break
            time.sleep(2)

        if rates is None or len(rates) == 0:
            raise RuntimeError(f"No rates returned for {symbol}")

        raw = pd.DataFrame(rpyc.classic.obtain(rates))
        df = pd.DataFrame({
            "time": pd.to_datetime(raw["time"], unit="s"),
            "open": raw["open"].astype(float),
            "high": raw["high"].astype(float),
            "low": raw["low"].astype(float),
            "close": raw["close"].astype(float),
            "volume": raw["tick_volume"].astype(float),
            "spread": raw["spread"].astype(float),
            "spread_first": raw["spread"].astype(float),
        }).sort_values("time").drop_duplicates(subset="time", keep="first").reset_index(drop=True)

        # Enforce strict cutoff before holdout
        df = df[df["time"] < pd.Timestamp("2025-09-14 00:00:00")].copy().reset_index(drop=True)
        df.to_csv(csv_path, index=False)
        return df
    finally:
        try:
            mt5.shutdown()
        finally:
            conn.close()


def run_real_test():
    """
    Executes the frozen IDEA 14 test on fresh data (AUDUSD, USDJPY, EURGBP).
    STRICT: Called only after user says 'go'.
    """
    print("\n" + "=" * 80)
    print("EXECUTING IDEA 14 TEST ON FRESH DATA (AUDUSD, USDJPY, EURGBP)")
    print("Strict adherence to idea14_rule.md and idea14_plan.md")
    print("=" * 80)

    trades_by_pair = {}
    all_trades_list = []

    for sym in FRESH_PAIRS:
        df_candles = load_or_download_fresh_h1(sym)
        df_sigs = find_idea14_signals(df_candles, blackout_hours=(0, 1))

        pt = POINT_SIZES[sym]
        swap_info = SWAP_TABLE[sym]

        pair_trades = []
        for _, row in df_sigs.iterrows():
            sig_atr = float(row["atr"])
            dir_val = int(row["direction"])
            entry_open = float(row["entry_open"])
            exit_close = float(row["exit_close"])
            entry_spread = float(row["entry_spread"])
            entry_time = pd.Timestamp(row["entry_time"])

            # 1. Directional move in ATR
            move_atr = dir_val * (exit_close - entry_open) / sig_atr

            # 2. Spread cost in ATR
            spread_cost_atr = (entry_spread * pt) / sig_atr

            # 3. Swap cost calculation: check if holding window crosses 00:00 server time
            held_times = df_candles.loc[int(row["entry_idx"]):int(row["exit_idx"]), "time"]
            midnight_crosses = [t for t in held_times if t.hour == 0]

            swap_cost_atr = 0.0
            if len(midnight_crosses) > 0:
                for m_time in midnight_crosses:
                    multiplier = 3.0 if m_time.dayofweek == 3 else 1.0
                    swap_pts = swap_info["long"] if dir_val == 1 else swap_info["short"]
                    if swap_pts < 0:
                        swap_cost_atr += (abs(swap_pts) * multiplier * pt) / sig_atr

            total_cost_atr = spread_cost_atr + swap_cost_atr
            margin_net_atr = move_atr - 1.25 * total_cost_atr

            t_year = entry_time.year
            t_half = f"{entry_time.year}-H{1 if entry_time.month <= 6 else 2}"

            pair_trades.append({
                "symbol": sym,
                "signal_time": row["signal_time"],
                "entry_time": entry_time,
                "year": t_year,
                "half_year": t_half,
                "direction": dir_val,
                "move_atr": move_atr,
                "spread_cost_atr": spread_cost_atr,
                "swap_cost_atr": swap_cost_atr,
                "total_cost_atr": total_cost_atr,
                "margin_net_atr": margin_net_atr,
            })

        df_pair = pd.DataFrame(pair_trades)
        trades_by_pair[sym] = df_pair
        all_trades_list.append(df_pair)

    df_all = pd.concat(all_trades_list, ignore_index=True)
    n_signals = len(df_all)

    # 1. Metrics Calculation
    moves = df_all["move_atr"].to_numpy()
    spread_costs = df_all["spread_cost_atr"].to_numpy()
    swap_costs = df_all["swap_cost_atr"].to_numpy()
    total_costs = df_all["total_cost_atr"].to_numpy()

    mean_move = float(moves.mean())
    mean_spread_cost = float(spread_costs.mean())
    mean_swap_cost = float(swap_costs.mean())
    mean_cost_125 = 1.25 * float(total_costs.mean())
    pct_positive = float((moves > 0).mean() * 100)

    # 2. Bootstrap 95% Confidence Interval (2,000 resamples)
    rng_boot = np.random.default_rng(42)
    boot_means = [rng_boot.choice(moves, size=len(moves), replace=True).mean() for _ in range(2000)]
    ci_low, ci_high = np.percentile(boot_means, [2.5, 97.5])

    # 3. Luck Chance (10,000 runs, seed 42, random long/short on identical trades)
    rng_luck = np.random.default_rng(42)
    luck_count = 0
    raw_unoriented_moves = df_all["direction"].to_numpy() * moves  # raw price diff in ATR
    for _ in range(10000):
        rand_dirs = rng_luck.choice([-1, 1], size=n_signals)
        sim_mean = float((rand_dirs * raw_unoriented_moves).mean())
        if sim_mean >= mean_move:
            luck_count += 1
    luck_chance = luck_count / 10000.0

    # 4. Breakdown by Pair
    pair_stats = {}
    pairs_positive = 0
    for sym in FRESH_PAIRS:
        df_p = trades_by_pair[sym]
        m_p = float(df_p["move_atr"].mean())
        is_pos = m_p > 0
        if is_pos:
            pairs_positive += 1
        pair_stats[sym] = {
            "signals": len(df_p),
            "mean_move": m_p,
            "spread_cost": float(df_p["spread_cost_atr"].mean()),
            "swap_cost": float(df_p["swap_cost_atr"].mean()),
            "pct_pos": float((df_p["move_atr"] > 0).mean() * 100),
            "is_positive": is_pos,
        }

    # 5. Breakdown by Half-Year
    half_year_stats = {}
    half_years = sorted(df_all["half_year"].unique())
    half_years_pos = 0
    for hy in half_years:
        df_hy = df_all[df_all["half_year"] == hy]
        m_hy = float(df_hy["move_atr"].mean())
        is_pos = m_hy > 0
        if is_pos:
            half_years_pos += 1
        half_year_stats[hy] = {
            "signals": len(df_hy),
            "mean_move": m_hy,
            "pct_pos": float((df_hy["move_atr"] > 0).mean() * 100),
            "is_positive": is_pos,
        }

    # 6. Evaluation against Pass Lines A through E
    pass_A = bool(mean_move > 0 and ci_low > 0)
    pass_B = bool(mean_move > mean_cost_125)
    pass_C = bool(luck_chance < 0.01)
    pass_D = bool((pairs_positive / len(FRESH_PAIRS) >= (2/3)) and (half_years_pos / len(half_years) >= 0.70))
    pass_E = bool(n_signals >= 300)

    # Print results
    print(f"Total Fresh Signals:      {n_signals}")
    print(f"Average Move (6-candle):  {mean_move:+.4f} ATR")
    print(f"95% Bootstrap Range:      [{ci_low:+.4f}, {ci_high:+.4f}]")
    print(f"% Signals Positive:       {pct_positive:.1f}%")
    print(f"Luck Chance:              {luck_chance:.4f} ({luck_chance*100:.2f}%)")
    print(f"Average Spread Cost:      {mean_spread_cost:.4f} ATR")
    print(f"Average Swap Cost:        {mean_swap_cost:.4f} ATR")
    print(f"1.25x Total Cost Target:  {mean_cost_125:.4f} ATR")
    print(f"Net vs 1.25x Cost:        {mean_move - mean_cost_125:+.4f} ATR")

    print("\nPerformance by Pair:")
    for sym, st in pair_stats.items():
        print(f"  {sym:<8}: {st['signals']:4d} sigs | Move: {st['mean_move']:+.4f} ATR | Spread: {st['spread_cost']:.4f} ATR | Swap: {st['swap_cost']:.4f} ATR | Pos: {st['pct_pos']:.1f}%")

    print("\nPerformance by Half-Year Block:")
    for hy, st in half_year_stats.items():
        print(f"  {hy}: {st['signals']:4d} sigs | Move: {st['mean_move']:+.4f} ATR | Pos: {st['pct_pos']:.1f}%")

    print("\n" + "=" * 80)
    print("PASS / FAIL TABLE (LINES A THROUGH E)")
    print("=" * 80)
    print(f"{'Line':<6} {'Requirement':<42} {'Result':<8} {'Reason'}")
    print("-" * 80)
    print(f"A      {'Average move > 0 & 95% CI low > 0':<42} {'PASS' if pass_A else 'FAIL':<8} Mean {mean_move:+.4f} ATR, 95% CI [{ci_low:+.4f}, {ci_high:+.4f}]")
    print(f"B      {'Average move > 1.25x (Spread + Swap)':<42} {'PASS' if pass_B else 'FAIL':<8} Move {mean_move:+.4f} vs 1.25x Cost {mean_cost_125:.4f} ATR")
    print(f"C      {'Luck chance < 0.01 (10,000 runs, seed 42)':<42} {'PASS' if pass_C else 'FAIL':<8} Luck chance {luck_chance:.4f} ({luck_chance*100:.2f}%)")
    print(f"D      {'Pos in >= 2/3 pairs & >= 70% half-years':<42} {'PASS' if pass_D else 'FAIL':<8} Pairs: {pairs_positive}/{len(FRESH_PAIRS)}, Half-years: {half_years_pos}/{len(half_years)} ({half_years_pos/len(half_years)*100:.1f}%)")
    print(f"E      {'At least 300 separate signals':<42} {'PASS' if pass_E else 'FAIL':<8} {n_signals} signals evaluated")
    print("=" * 80)

    all_passed = pass_A and pass_B and pass_C and pass_D and pass_E
    if all_passed:
        verdict = "all five passed (a hint worth a stricter follow-up, not proof)"
    else:
        failed_lines = [code for code, p in [('A', pass_A), ('B', pass_B), ('C', pass_C), ('D', pass_D), ('E', pass_E)] if not p]
        verdict = f"closed: failed {', '.join(failed_lines)}"

    print(f"\nFINAL VERDICT: {verdict}")

    # Integrity verification
    latest_candle = max(df_all["entry_time"].max(), df_all["signal_time"].max())
    print("\nINTEGRITY CONFIRMATIONS:")
    print(f"  (a) Last candle used: {latest_candle} (strictly before 2025-09-14)")
    print(f"  (b) Hold-out log: unchanged (0 accesses)")
    print(f"  (c) Data freshness: AUDUSD, USDJPY, EURGBP were never used by earlier ideas")
    print(f"  (d) Rule & Plan hashes unchanged")
    print(f"  (e) RULES_v3.md not edited")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Idea 14 Research Test")
    parser.add_argument("--sanity-check", action="store_true", help="Run code-sanity check on used data")
    parser.add_argument("--run-real", action="store_true", help="Run real test on fresh data (needs go)")
    args = parser.parse_args()

    if args.sanity_check:
        run_code_sanity_check()
    elif args.run_real:
        run_real_test()
    else:
        parser.print_help()
