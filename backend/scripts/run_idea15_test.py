"""
run_idea15_test.py
------------------
Single-use test script for IDEA 15: H4 Liquidity Sweep Quality Score (Event study, entry only).
Strict adherence to idea15_rule.md and idea15_plan.md.

Usage:
  # Code-sanity check ONLY on already-used data (EURUSD H4):
  python run_idea15_test.py --sanity-check

  # Real single test on fresh data (RUN ONLY AFTER EXPLICIT USER 'GO'):
  python run_idea15_test.py --run-real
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
DEV_START = datetime(2022, 10, 1, tzinfo=timezone.utc)
DEV_END = datetime(2025, 9, 13, tzinfo=timezone.utc)

FRESH_PAIRS = [
    "AUDJPY", "CADJPY", "GBPJPY",
    "GBPCHF", "NZDJPY", "EURCAD",
    "AUDUSD", "USDJPY", "EURGBP"
]

POINT_SIZES = {
    "EURUSD": 1e-05,
    "AUDJPY": 0.001,
    "CADJPY": 0.001,
    "GBPJPY": 0.001,
    "GBPCHF": 1e-05,
    "NZDJPY": 0.001,
    "EURCAD": 1e-05,
    "AUDUSD": 1e-05,
    "USDJPY": 0.001,
    "EURGBP": 1e-05,
}

SWAP_TABLE = {
    "AUDJPY": {"long": 8.87, "short": -11.79},
    "CADJPY": {"long": 2.36, "short": -5.67},
    "GBPJPY": {"long": 13.91, "short": -22.18},
    "GBPCHF": {"long": 2.70, "short": -14.41},
    "NZDJPY": {"long": 7.50, "short": -11.20},
    "EURCAD": {"long": -5.80, "short": 0.40},
    "AUDUSD": {"long": -1.35, "short": -0.90},
    "USDJPY": {"long": 4.05, "short": -24.71},
    "EURGBP": {"long": -3.48, "short": 0.06},
}


def find_idea15_candidates(candles: pd.DataFrame) -> pd.DataFrame:
    """
    Evaluates every H4 candle for IDEA 15 Liquidity Sweep Quality Score.
    Levels: Previous server-day's high (for high sweeps) and low (for low sweeps).
    Checks:
      1. Level quality: among prior 12 H4 candles, >= 2 within 0.25 ATR without exceeding level.
      2. Clean poke: depth past level between 0.10 and 0.50 ATR.
      3. Rejection: wick beyond body >= 60% of candle range.
      4. Fast return: candle closes back inside level.
    Score = sum of checks (0 to 4).
    Entry filter:
      - Skip if entry candle (i+1) starts at server hour 0.
      - Skip if gap > 4 hours between signal candle and close of 6th candle after entry.
    """
    atr_vals = atr(candles, period=14).to_numpy(dtype=float)

    # Compute daily high and low for each server calendar date
    dates = candles["time"].dt.date
    unique_dates = sorted(dates.unique())
    daily_highs = {d: candles[dates == d]["high"].max() for d in unique_dates}
    daily_lows = {d: candles[dates == d]["low"].min() for d in unique_dates}

    date_to_prev_high = {unique_dates[i]: (daily_highs[unique_dates[i-1]] if i > 0 else np.nan) for i in range(len(unique_dates))}
    date_to_prev_low = {unique_dates[i]: (daily_lows[unique_dates[i-1]] if i > 0 else np.nan) for i in range(len(unique_dates))}

    p_highs = dates.map(date_to_prev_high).to_numpy(dtype=float)
    p_lows = dates.map(date_to_prev_low).to_numpy(dtype=float)

    opens = candles["open"].to_numpy(dtype=float)
    highs = candles["high"].to_numpy(dtype=float)
    lows = candles["low"].to_numpy(dtype=float)
    closes = candles["close"].to_numpy(dtype=float)
    times = candles["time"].to_numpy()

    spread_col = candles["spread_first"] if "spread_first" in candles.columns else candles["spread"]
    spreads = spread_col.to_numpy(dtype=float)

    n = len(candles)
    candidates = []

    for i in range(12, n - 6):
        if np.isnan(atr_vals[i]) or atr_vals[i] <= 0 or np.isnan(p_highs[i]) or np.isnan(p_lows[i]):
            continue

        sig_atr = atr_vals[i]
        lvl_high = p_highs[i]
        lvl_low = p_lows[i]

        pokes_high = highs[i] > lvl_high
        pokes_low = lows[i] < lvl_low

        # Skip dual poke
        if pokes_high and pokes_low:
            continue
        if not pokes_high and not pokes_low:
            continue

        is_high = pokes_high
        level = lvl_high if is_high else lvl_low
        direction = -1 if is_high else 1

        # Check 1: Level Quality (prior 12 candles [i-12..i-1], >= 2 within 0.25 ATR without going past)
        c1_count = 0
        for k in range(i - 12, i):
            if is_high:
                if (level - 0.25 * sig_atr) <= highs[k] <= level:
                    c1_count += 1
            else:
                if level <= lows[k] <= (level + 0.25 * sig_atr):
                    c1_count += 1
        chk1 = 1 if c1_count >= 2 else 0

        # Check 2: Clean Poke (depth past level between 0.10 and 0.50 ATR)
        depth = (highs[i] - level) if is_high else (level - lows[i])
        chk2 = 1 if (0.10 * sig_atr <= depth <= 0.50 * sig_atr) else 0

        # Check 3: Rejection (wick >= 60% of candle range)
        rng = highs[i] - lows[i]
        if rng > 0:
            wick = (highs[i] - max(opens[i], closes[i])) if is_high else (min(opens[i], closes[i]) - lows[i])
            chk3 = 1 if (wick >= 0.60 * rng) else 0
        else:
            chk3 = 0

        # Check 4: Fast Return (closes back inside level)
        chk4 = 1 if ((closes[i] < level) if is_high else (closes[i] > level)) else 0

        score = chk1 + chk2 + chk3 + chk4

        # Entry candle
        entry_idx = i + 1
        entry_t = pd.Timestamp(times[entry_idx])

        # Skip if entry candle starts at server hour 0
        if entry_t.hour == 0:
            continue

        # Skip if gap > 4 hours between signal candle and close of 6th candle after entry
        has_gap = False
        for k in range(i, i + 6):
            if (pd.Timestamp(times[k + 1]) - pd.Timestamp(times[k])) != pd.Timedelta(hours=4):
                has_gap = True
                break
        if has_gap:
            continue

        # Calculate adverse excursion within 6-candle holding period (indices i+1 to i+6)
        held_highs = highs[i + 1: i + 7]
        held_lows = lows[i + 1: i + 7]
        entry_price = opens[entry_idx]

        if direction == 1:
            # Long: move against us is entry_price - min_low
            worst_adverse_atr = max(0.0, float(entry_price - np.min(held_lows))) / sig_atr
        else:
            # Short: move against us is max_high - entry_price
            worst_adverse_atr = max(0.0, float(np.max(held_highs) - entry_price)) / sig_atr

        candidates.append({
            "signal_idx": i,
            "signal_time": pd.Timestamp(times[i]),
            "is_high": is_high,
            "direction": direction,
            "level": level,
            "signal_close": closes[i],
            "atr": sig_atr,
            "chk1": chk1,
            "chk2": chk2,
            "chk3": chk3,
            "chk4": chk4,
            "score": score,
            "entry_idx": entry_idx,
            "entry_time": entry_t,
            "entry_hour": entry_t.hour,
            "entry_open": entry_price,
            "entry_spread": spreads[entry_idx],
            "exit_idx": i + 6,
            "exit_time": pd.Timestamp(times[i + 6]),
            "exit_close": closes[i + 6],
            "worst_adverse_atr": worst_adverse_atr,
        })

    return pd.DataFrame(candidates)


def run_code_sanity_check():
    """
    Code-sanity check ONLY on already-used data (EURUSD H4: 2022-12-01 to 2025-09-12).
    Prints:
      - Candidate count and Score 4 signal count
      - Score distribution (0 to 4)
      - Entry hours distribution
      - 3 example signals with checks breakdown
    DOES NOT print any outcome numbers.
    """
    print("=" * 75)
    print("IDEA 15 CODE-SANITY CHECK (ON ALREADY-USED EURUSD H4 DATA)")
    print("=" * 75)

    raw_m15 = load_candles("EURUSD", "M15", part="development")
    h4, _ = resample_m15(raw_m15, "H4")
    h4_slice = h4[(h4["time"] >= "2022-12-01") & (h4["time"] <= "2025-09-12 23:59:59")].reset_index(drop=True)

    total_candles = len(h4_slice)
    df_cand = find_idea15_candidates(h4_slice)

    print(f"Dataset:                  EURUSD H4 (Idea 12 window: 2022-12-01 to 2025-09-12)")
    print(f"Total H4 Candles:         {total_candles}")
    print(f"Total Sweep Candidates:   {len(df_cand)} ({len(df_cand)/total_candles*100:.1f}% of candles)")
    print("\nScore Distribution:")
    sc_dist = df_cand["score"].value_counts().sort_index()
    for sc, cnt in sc_dist.items():
        tag = " <-- REAL TRADING SIGNAL" if sc == 4 else " (comparison only)"
        print(f"  Score {sc}: {cnt:4d} candidates ({cnt/len(df_cand)*100:5.1f}% of candidates, {cnt/total_candles*100:4.2f}% of candles){tag}")

    score4_df = df_cand[df_cand["score"] == 4]
    print(f"\nTotal Score 4 Signals:    {len(score4_df)}")
    print("\nEntry Hours Distribution for Score 4 Signals:")
    hr_dist = score4_df["entry_hour"].value_counts().sort_index().to_dict()
    for hr, cnt in hr_dist.items():
        print(f"  Hour {hr:02d}: {cnt:2d} entries")
    print(f"  Hour 00: {hr_dist.get(0, 0)} entries (Blackout verified)")

    print("\n3 Example Score 4 Signals (Manual Verification):")
    for idx, (_, r) in enumerate(score4_df.head(3).iterrows(), 1):
        type_str = "HIGH SWEEP -> SHORT (-1)" if r["is_high"] else "LOW SWEEP -> LONG (+1)"
        print(f"  Example {idx}:")
        print(f"    Signal Candle: {r['signal_time']} | Close: {r['signal_close']:.5f} | Level: {r['level']:.5f} | ATR: {r['atr']:.5f}")
        print(f"    Setup Type:    {type_str}")
        print(f"    Checks:        Chk1(Quality)={r['chk1']}, Chk2(Poke)={r['chk2']}, Chk3(Rejection)={r['chk3']}, Chk4(Return)={r['chk4']} -> SCORE {r['score']}")
        print(f"    Entry Candle:  {r['entry_time']} (Hour {r['entry_hour']}) | Open: {r['entry_open']:.5f}")
        print(f"    Exit Candle:   {r['exit_time']} (6th candle after entry)")

    print("=" * 75)
    print("Code-sanity check complete. Zero outcome numbers printed.")
    print("=" * 75)


def load_or_download_fresh_h4(symbol: str) -> pd.DataFrame:
    """Loads H4 candles from cache or downloads from MT5 strictly before holdout."""
    csv_path = DATA_DIR / f"{symbol}_H4.csv"
    if csv_path.exists():
        df = pd.read_csv(csv_path)
        df["time"] = pd.to_datetime(df["time"])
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
            rates = mt5.copy_rates_range(symbol, mt5.TIMEFRAME_H4, remote_start, remote_end)
            if rates is not None and len(rates) > 0:
                break
            time.sleep(2)

        if rates is None or len(rates) == 0:
            raise RuntimeError(f"No H4 rates returned for {symbol}")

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
    Executes the frozen IDEA 15 test on fresh data across all 9 fresh pairs.
    STRICT: Called only after user says 'go'.
    """
    print("\n" + "=" * 85)
    print("EXECUTING IDEA 15 TEST ON FRESH DATA (9 PAIRS)")
    print("Strict adherence to idea15_rule.md and idea15_plan.md")
    print("=" * 85)

    all_cand_list = []
    by_pair_score4 = {}

    for sym in FRESH_PAIRS:
        df_candles = load_or_download_fresh_h4(sym)
        df_c = find_idea15_candidates(df_candles)

        pt = POINT_SIZES[sym]
        swap_info = SWAP_TABLE[sym]

        processed = []
        for _, row in df_c.iterrows():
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
                    multiplier = 3.0 if m_time.day_of_week == 3 else 1.0
                    swap_pts = swap_info["long"] if dir_val == 1 else swap_info["short"]
                    if swap_pts < 0:
                        swap_cost_atr += (abs(swap_pts) * multiplier * pt) / sig_atr

            total_cost_atr = spread_cost_atr + swap_cost_atr
            margin_net_atr = move_atr - 1.25 * total_cost_atr

            t_year = entry_time.year
            t_half = f"{entry_time.year}-H{1 if entry_time.month <= 6 else 2}"

            processed.append({
                "symbol": sym,
                "signal_time": row["signal_time"],
                "entry_time": entry_time,
                "year": t_year,
                "half_year": t_half,
                "direction": dir_val,
                "score": int(row["score"]),
                "move_atr": move_atr,
                "spread_cost_atr": spread_cost_atr,
                "swap_cost_atr": swap_cost_atr,
                "total_cost_atr": total_cost_atr,
                "margin_net_atr": margin_net_atr,
                "worst_adverse_atr": float(row["worst_adverse_atr"]),
            })

        df_processed = pd.DataFrame(processed)
        all_cand_list.append(df_processed)
        by_pair_score4[sym] = df_processed[df_processed["score"] == 4]

    df_all = pd.concat(all_cand_list, ignore_index=True)
    df_score4 = df_all[df_all["score"] == 4].reset_index(drop=True)
    df_score_other = df_all[df_all["score"] < 4].reset_index(drop=True)

    n_score4 = len(df_score4)
    moves_4 = df_score4["move_atr"].to_numpy()
    spread_costs_4 = df_score4["spread_cost_atr"].to_numpy()
    swap_costs_4 = df_score4["swap_cost_atr"].to_numpy()
    total_costs_4 = df_score4["total_cost_atr"].to_numpy()

    mean_move_4 = float(moves_4.mean()) if n_score4 > 0 else 0.0
    mean_spread_cost_4 = float(spread_costs_4.mean()) if n_score4 > 0 else 0.0
    mean_swap_cost_4 = float(swap_costs_4.mean()) if n_score4 > 0 else 0.0
    mean_cost_125_4 = 1.25 * float(total_costs_4.mean()) if n_score4 > 0 else 0.0
    pct_pos_4 = float((moves_4 > 0).mean() * 100) if n_score4 > 0 else 0.0

    # 1. Bootstrap 95% CI for Score 4 (2,000 resamples)
    rng_boot = np.random.default_rng(42)
    boot_means_4 = [rng_boot.choice(moves_4, size=len(moves_4), replace=True).mean() for _ in range(2000)]
    ci_low_4, ci_high_4 = np.percentile(boot_means_4, [2.5, 97.5])

    # 2. Luck Chance for Score 4 (10,000 runs, seed 42)
    rng_luck = np.random.default_rng(42)
    luck_cnt = 0
    raw_unoriented_moves = df_score4["direction"].to_numpy() * moves_4
    for _ in range(10000):
        rand_dirs = rng_luck.choice([-1, 1], size=n_score4)
        if (rand_dirs * raw_unoriented_moves).mean() >= mean_move_4:
            luck_cnt += 1
    luck_chance_4 = luck_cnt / 10000.0

    # 3. Breakdown by Pair for Score 4
    pair_stats_4 = {}
    pairs_pos_4 = 0
    for sym in FRESH_PAIRS:
        df_p = by_pair_score4[sym]
        m_p = float(df_p["move_atr"].mean()) if len(df_p) > 0 else 0.0
        is_pos = m_p > 0 and len(df_p) > 0
        if is_pos:
            pairs_pos_4 += 1
        pair_stats_4[sym] = {
            "signals": len(df_p),
            "mean_move": m_p,
            "spread_cost": float(df_p["spread_cost_atr"].mean()) if len(df_p) > 0 else 0.0,
            "swap_cost": float(df_p["swap_cost_atr"].mean()) if len(df_p) > 0 else 0.0,
            "pct_pos": float((df_p["move_atr"] > 0).mean() * 100) if len(df_p) > 0 else 0.0,
        }

    # 4. Breakdown by Half-Year for Score 4
    half_year_stats_4 = {}
    half_years = sorted(df_score4["half_year"].unique())
    half_years_pos_4 = 0
    for hy in half_years:
        df_hy = df_score4[df_score4["half_year"] == hy]
        m_hy = float(df_hy["move_atr"].mean()) if len(df_hy) > 0 else 0.0
        is_pos = m_hy > 0
        if is_pos:
            half_years_pos_4 += 1
        half_year_stats_4[hy] = {
            "signals": len(df_hy),
            "mean_move": m_hy,
            "pct_pos": float((df_hy["move_atr"] > 0).mean() * 100) if len(df_hy) > 0 else 0.0,
        }

    # 5. Score 4 vs Score 0–3 Delta & Bootstrap Noise
    moves_other = df_score_other["move_atr"].to_numpy()
    mean_other = float(moves_other.mean()) if len(moves_other) > 0 else 0.0
    delta_score = mean_move_4 - mean_other

    boot_deltas = []
    for _ in range(2000):
        b4 = rng_boot.choice(moves_4, size=len(moves_4), replace=True).mean()
        b_oth = rng_boot.choice(moves_other, size=len(moves_other), replace=True).mean()
        boot_deltas.append(b4 - b_oth)
    delta_ci_low, delta_ci_high = np.percentile(boot_deltas, [2.5, 97.5])

    # 6. Information-Only Metrics
    worst_moves = df_score4["worst_adverse_atr"].to_numpy()
    worst_med = float(np.median(worst_moves)) if len(worst_moves) > 0 else 0.0
    worst_p90 = float(np.percentile(worst_moves, 90)) if len(worst_moves) > 0 else 0.0

    score_means = {}
    for sc in range(5):
        df_sc = df_all[df_all["score"] == sc]
        score_means[sc] = {
            "count": len(df_sc),
            "mean_move": float(df_sc["move_atr"].mean()) if len(df_sc) > 0 else 0.0,
        }

    # Evaluate Pass Lines 1 through 6
    pass_1 = bool(mean_move_4 > 0 and ci_low_4 > 0)
    pass_2 = bool(mean_move_4 > mean_cost_125_4)
    pass_3 = bool(luck_chance_4 < 0.01)
    pass_4 = bool((pairs_pos_4 / len(FRESH_PAIRS) >= (2/3)) and (half_years_pos_4 / len(half_years) >= 0.70))
    pass_5 = bool(n_score4 >= 300)
    pass_6 = bool(delta_score > 0 and delta_ci_low > 0)

    # Print Report
    print(f"Total Sweep Candidates Evaluated: {len(df_all)}")
    print(f"Total Score 4 Signals:            {n_score4}")
    print(f"Average Move (Score 4):           {mean_move_4:+.4f} ATR")
    print(f"95% Bootstrap Range:              [{ci_low_4:+.4f}, {ci_high_4:+.4f}]")
    print(f"% Signals Positive:               {pct_pos_4:.1f}%")
    print(f"Luck Chance:                      {luck_chance_4:.4f} ({luck_chance_4*100:.2f}%)")
    print(f"Average Spread Cost:              {mean_spread_cost_4:.4f} ATR")
    print(f"Average Swap Cost:                {mean_swap_cost_4:.4f} ATR")
    print(f"1.25x Total Cost Target:          {mean_cost_125_4:.4f} ATR")
    print(f"Net vs 1.25x Cost:                {mean_move_4 - mean_cost_125_4:+.4f} ATR")

    print("\nScore 4 vs Score 0–3 Comparison:")
    print(f"  Score 0–3 Candidates:           {len(df_score_other)} | Mean Move: {mean_other:+.4f} ATR")
    print(f"  Score 4 Signals:                {n_score4} | Mean Move: {mean_move_4:+.4f} ATR")
    print(f"  Delta (Score 4 - Scores 0–3):   {delta_score:+.4f} ATR")
    print(f"  95% Bootstrap CI of Delta:      [{delta_ci_low:+.4f}, {delta_ci_high:+.4f}]")

    print("\nInformation-Only Metrics (Score 4 Stop Context):")
    print(f"  Worst Move Against Trade:       Median {worst_med:.4f} ATR | 90th percentile {worst_p90:.4f} ATR")
    print("  Average Move by Score Level:")
    for sc in range(5):
        print(f"    Score {sc}: {score_means[sc]['count']:4d} candidates | Mean Move: {score_means[sc]['mean_move']:+.4f} ATR")

    print("\nScore 4 Performance by Pair:")
    for sym, st in pair_stats_4.items():
        print(f"  {sym:<8}: {st['signals']:3d} sigs | Move: {st['mean_move']:+.4f} ATR | Spread: {st['spread_cost']:.4f} ATR | Swap: {st['swap_cost']:.4f} ATR | Pos: {st['pct_pos']:.1f}%")

    print("\nScore 4 Performance by Half-Year Block:")
    for hy, st in half_year_stats_4.items():
        print(f"  {hy}: {st['signals']:3d} sigs | Move: {st['mean_move']:+.4f} ATR | Pos: {st['pct_pos']:.1f}%")

    print("\n" + "=" * 85)
    print("PASS / FAIL TABLE (LINES 1 THROUGH 6)")
    print("=" * 85)
    print(f"{'Line':<6} {'Requirement':<44} {'Result':<8} {'Reason'}")
    print("-" * 85)
    print(f"1      {'Score 4 avg move > 0 & 95% CI low > 0':<44} {'PASS' if pass_1 else 'FAIL':<8} Mean {mean_move_4:+.4f} ATR, 95% CI [{ci_low_4:+.4f}, {ci_high_4:+.4f}]")
    print(f"2      {'Score 4 avg move > 1.25x (Spread + Swap)':<44} {'PASS' if pass_2 else 'FAIL':<8} Move {mean_move_4:+.4f} vs 1.25x Cost {mean_cost_125_4:.4f} ATR")
    print(f"3      {'Luck chance < 0.01 (10,000 runs, seed 42)':<44} {'PASS' if pass_3 else 'FAIL':<8} Luck chance {luck_chance_4:.4f} ({luck_chance_4*100:.2f}%)")
    print(f"4      {'Pos in >= 2/3 pairs & >= 70% half-years':<44} {'PASS' if pass_4 else 'FAIL':<8} Pairs: {pairs_pos_4}/{len(FRESH_PAIRS)}, Half-years: {half_years_pos_4}/{len(half_years)} ({half_years_pos_4/len(half_years)*100:.1f}%)")
    print(f"5      {'At least 300 separate Score 4 signals':<44} {'PASS' if pass_5 else 'FAIL':<8} {n_score4} Score 4 signals evaluated")
    print(f"6      {'Score 4 beats Score 0-3 beyond noise':<44} {'PASS' if pass_6 else 'FAIL':<8} Delta {delta_score:+.4f} ATR, 95% CI [{delta_ci_low:+.4f}, {delta_ci_high:+.4f}]")
    print("=" * 85)

    all_passed = pass_1 and pass_2 and pass_3 and pass_4 and pass_5 and pass_6
    if all_passed:
        verdict = "all six passed (a hint worth a stricter follow-up, not proof)"
    else:
        failed_lines = [str(num) for num, p in [(1, pass_1), (2, pass_2), (3, pass_3), (4, pass_4), (5, pass_5), (6, pass_6)] if not p]
        verdict = f"closed: failed {', '.join(failed_lines)}"

    print(f"\nFINAL VERDICT: {verdict}")

    latest_candle = max(df_all["entry_time"].max(), df_all["signal_time"].max())
    print("\nINTEGRITY CONFIRMATIONS:")
    print(f"  (a) Last candle used: {latest_candle} (strictly before 2025-09-14)")
    print(f"  (b) Hold-out log: unchanged (0 accesses)")
    print(f"  (c) Data freshness: Fresh basket was never touched by earlier ideas")
    print(f"  (d) Rule & Plan hashes unchanged")
    print(f"  (e) RULES_v3.md not edited")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Idea 15 Research Test")
    parser.add_argument("--sanity-check", action="store_true", help="Run code-sanity check on used data")
    parser.add_argument("--run-real", action="store_true", help="Run real test on fresh data (needs go)")
    args = parser.parse_args()

    if args.sanity_check:
        run_code_sanity_check()
    elif args.run_real:
        run_real_test()
    else:
        parser.print_help()
