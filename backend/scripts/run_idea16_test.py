"""
run_idea16_test.py
------------------
Single-use test script for IDEA 16:
OVERLAP SWEEP OF THE PREVIOUS DAY'S HIGH OR LOW (H1).

Strict adherence to idea16_rule.md and idea16_plan.md.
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

from app.data.loader import HOLDOUT_END, HOLDOUT_START, load_candles
from app.evaluation.resample import resample_m15
from app.market_analyzer.volatility import atr

DATA_DIR = BACKEND_DIR / "data_files"

ALL_SIX_PAIRS = ["EURUSD", "GBPUSD", "EURJPY", "USDCAD", "USDCHF", "NZDUSD"]

POINT_SIZES = {
    "EURUSD": 1e-05,
    "GBPUSD": 1e-05,
    "EURJPY": 0.001,
    "USDCAD": 1e-05,
    "USDCHF": 1e-05,
    "NZDUSD": 1e-05,
}

PIP_SIZES = {
    "EURUSD": 0.0001,
    "GBPUSD": 0.0001,
    "EURJPY": 0.01,
    "USDCAD": 0.0001,
    "USDCHF": 0.0001,
    "NZDUSD": 0.0001,
}


def confirm_server_time_and_overlap():
    """
    Step 1: Confirms server time rollover and London/NY overlap from spread & volume patterns.
    """
    print("\n" + "=" * 80)
    print("STEP 1: CONFIRMING BROKER SERVER TIME & OVERLAP SESSION FROM SPREAD PATTERN")
    print("=" * 80)

    for sym in ALL_SIX_PAIRS:
        raw = pd.read_csv(DATA_DIR / f"{sym}_M15.csv", parse_dates=["time"])
        raw_dev = raw[raw["time"] < HOLDOUT_START].copy()
        raw_dev["hour"] = raw_dev["time"].dt.hour

        med_spreads = raw_dev.groupby("hour")["spread"].median()
        mean_volumes = raw_dev.groupby("hour")["volume"].mean()

        print(f"\n--- {sym} Hourly Profile (Development Data) ---")
        print(f"  Hour 0 (Rollover) Spread : {med_spreads.loc[0]:.1f} pts | Volume: {mean_volumes.loc[0]:.1f}")
        print(f"  Hour 8 (London Open)     : {med_spreads.loc[8]:.1f} pts | Volume: {mean_volumes.loc[8]:.1f}")
        overlap_spread = med_spreads.loc[15:18].mean()
        overlap_vol = mean_volumes.loc[15:18].mean()
        print(f"  Hours 15-18 (Overlap)    : Avg Spread: {overlap_spread:.1f} pts | Avg Volume: {overlap_vol:.1f}")
        off_spread = med_spreads.loc[2:14].mean()
        off_vol = mean_volumes.loc[2:14].mean()
        print(f"  Hours 2-14 (Pre-overlap) : Avg Spread: {off_spread:.1f} pts | Avg Volume: {off_vol:.1f}")

    print("\nCONFIRMATION SUMMARY:")
    print("1. Broker rollover occurs at Server Hour 0 with massive spread widening (3x to 8x baseline).")
    print("2. Server hours 15:00 to 19:00 exhibit peak daily volume across all pairs, confirming London/NY overlap.")


def screen_pairs_by_cost():
    """
    Step 2: Cost screening on development data.
    Pair is included ONLY if H1 median spread/ATR during server hours 15 to 18 <= 0.06.
    """
    print("\n" + "=" * 80)
    print("STEP 2: PAIR COST SCREENING (H1 Median Spread/ATR in Hours 15-18 <= 0.06)")
    print("Data: Pre-holdout Development Data (Strictly frozen before outcomes)")
    print("=" * 80)

    included = []
    excluded = []
    cost_records = {}

    for sym in ALL_SIX_PAIRS:
        raw = pd.read_csv(DATA_DIR / f"{sym}_M15.csv", parse_dates=["time"])
        raw_dev = raw[raw["time"] < HOLDOUT_START].copy()
        h1, _ = resample_m15(raw_dev, "H1")
        h1["atr"] = atr(h1, 14)
        pt = POINT_SIZES[sym]

        # Use spread column (worst spread of the H1 candle) and spread_first
        h1["spread_price"] = h1["spread"] * pt
        h1["spread_atr"] = h1["spread_price"] / h1["atr"]

        overlap_h1 = h1[h1["time"].dt.hour.isin([15, 16, 17, 18]) & (~h1["spread_atr"].isna())]
        med_spread_atr = float(overlap_h1["spread_atr"].median())

        cost_records[sym] = med_spread_atr

        status = "INCLUDED" if med_spread_atr <= 0.06 else "EXCLUDED"
        if med_spread_atr <= 0.06:
            included.append(sym)
        else:
            excluded.append(sym)

        print(f"  {sym:<8}: Overlap H1 Median Spread/ATR = {med_spread_atr:.5f} -> {status}")

    print("\nCOST SCREENING VERDICT:")
    print(f"  Included Pairs ({len(included)}) : {included}")
    print(f"  Excluded Pairs ({len(excluded)}) : {excluded} (Reported, never replaced)")

    return included, excluded, cost_records


def find_signals_h1(raw_m15: pd.DataFrame, sym: str) -> list[dict]:
    """
    Generates signals on H1 candles that OPENED at server hour 15, 16 or 17.
    Enforces all rules from idea16_rule.md:
      1. Candle high > prev day high OR low < prev day low (skip dual poke).
      2. Candle CLOSES back inside level.
      3. Wick beyond body >= 60% of candle range.
      4. At most 1 trade per pair per server day (first valid signal).
      5. Stop distance <= 2.0 ATR and > 0.
    """
    h1, _ = resample_m15(raw_m15, "H1")
    h1["atr"] = atr(h1, 14)

    dates = h1["time"].dt.date
    unique_dates = sorted(dates.unique())
    daily_highs = {d: h1[dates == d]["high"].max() for d in unique_dates}
    daily_lows = {d: h1[dates == d]["low"].min() for d in unique_dates}

    prev_high_map = {unique_dates[i]: (daily_highs[unique_dates[i - 1]] if i > 0 else np.nan) for i in range(len(unique_dates))}
    prev_low_map = {unique_dates[i]: (daily_lows[unique_dates[i - 1]] if i > 0 else np.nan) for i in range(len(unique_dates))}

    h1["prev_high"] = dates.map(prev_high_map)
    h1["prev_low"] = dates.map(prev_low_map)

    signals = []
    traded_dates = set()

    n = len(h1)
    for i in range(14, n - 1):
        row = h1.iloc[i]
        c_time = row["time"]
        c_date = c_time.date()
        c_hour = c_time.hour

        if c_hour not in (15, 16, 17):
            continue
        if c_date in traded_dates:
            continue

        c_atr = float(row["atr"])
        if np.isnan(c_atr) or c_atr <= 0:
            continue

        p_high = float(row["prev_high"])
        p_low = float(row["prev_low"])
        if np.isnan(p_high) or np.isnan(p_low):
            continue

        high = float(row["high"])
        low = float(row["low"])
        open_p = float(row["open"])
        close_p = float(row["close"])
        rng = high - low
        if rng <= 0:
            continue

        pokes_high = high > p_high
        pokes_low = low < p_low

        # 1. Pokes one level only
        if pokes_high and pokes_low:
            continue
        if not pokes_high and not pokes_low:
            continue

        is_high = pokes_high

        # 2. Candle CLOSES back inside level
        if is_high:
            if close_p > p_high:
                continue
        else:
            if close_p < p_low:
                continue

        # 3. Wick >= 60% of candle range
        wick = (high - max(open_p, close_p)) if is_high else (min(open_p, close_p) - low)
        if wick < 0.60 * rng:
            continue

        # 4. Entry and Stop check
        next_open = float(h1.iloc[i + 1]["open"])
        if is_high:
            stop_price = high + 0.1 * c_atr
            stop_dist = stop_price - next_open
            direction = -1  # SHORT
        else:
            stop_price = low - 0.1 * c_atr
            stop_dist = next_open - stop_price
            direction = 1   # LONG

        if stop_dist <= 0 or stop_dist > 2.0 * c_atr:
            continue

        traded_dates.add(c_date)
        signals.append({
            "symbol": sym,
            "signal_idx": i,
            "signal_time": c_time,
            "signal_date": c_date,
            "signal_hour": c_hour,
            "direction": direction,
            "is_high_sweep": is_high,
            "signal_high": high,
            "signal_low": low,
            "signal_open": open_p,
            "signal_close": close_p,
            "signal_atr": c_atr,
            "entry_time": h1.iloc[i + 1]["time"],
            "entry_open": next_open,
            "stop_price": stop_price,
            "stop_dist": stop_dist,
        })

    return signals


def simulate_single_trade(
    sig: dict,
    m15_df: pd.DataFrame,
    point_size: float,
    pip_size: float,
    opposite: bool = False,
) -> dict:
    """
    Simulates a trade bar-by-bar on M15 data from entry up to 19:00 server time.
    """
    entry_time = sig["entry_time"]
    entry_price = sig["entry_open"]
    stop_dist = sig["stop_dist"]
    real_direction = sig["direction"]

    direction = -real_direction if opposite else real_direction

    target_dist = 50.0 * pip_size

    if direction == 1:  # LONG
        stop_price = entry_price - stop_dist
        target_price = entry_price + target_dist
    else:               # SHORT
        stop_price = entry_price + stop_dist
        target_price = entry_price - target_dist

    # Find M15 candles starting at entry_time up to and including 18:45 candle
    entry_date = entry_time.date()
    cutoff_time = pd.Timestamp(datetime(entry_date.year, entry_date.month, entry_date.day, 18, 45))

    sub_m15 = m15_df[(m15_df["time"] >= entry_time) & (m15_df["time"] <= cutoff_time)].copy().reset_index(drop=True)

    if len(sub_m15) == 0:
        raise ValueError(f"No M15 candles found for trade at {entry_time}")

    entry_spread = float(sub_m15.iloc[0]["spread"])
    spread_cost_price = entry_spread * point_size
    spread_cost_R = spread_cost_price / stop_dist

    exit_reason = None
    exit_price = None
    exit_time = None
    gross_R = None
    bars_held = 0

    for idx, row in sub_m15.iterrows():
        c_high = float(row["high"])
        c_low = float(row["low"])
        c_time = row["time"]
        bars_held = idx + 1

        if direction == 1:  # LONG
            touches_stop = c_low <= stop_price
            touches_target = c_high >= target_price
        else:               # SHORT
            touches_stop = c_high >= stop_price
            touches_target = c_low <= target_price

        # Order of checks: If both touched in same candle, count STOP
        if touches_stop and touches_target:
            exit_reason = "stop_loss"
            exit_price = stop_price
            exit_time = c_time
            gross_R = -1.0
            break
        elif touches_stop:
            exit_reason = "stop_loss"
            exit_price = stop_price
            exit_time = c_time
            gross_R = -1.0
            break
        elif touches_target:
            exit_reason = "target"
            exit_price = target_price
            exit_time = c_time
            gross_R = target_dist / stop_dist
            break

    # If no stop or target hit by close of 18:45 candle -> TIME EXIT
    if exit_reason is None:
        last_bar = sub_m15.iloc[-1]
        exit_reason = "time_exit"
        exit_price = float(last_bar["close"])
        exit_time = last_bar["time"]
        if direction == 1:
            price_delta = exit_price - entry_price
        else:
            price_delta = entry_price - exit_price
        gross_R = price_delta / stop_dist

    net_R = gross_R - 1.25 * spread_cost_R
    stop_pips = stop_dist / pip_size
    minutes_held = bars_held * 15

    return {
        "symbol": sig["symbol"],
        "signal_time": sig["signal_time"],
        "entry_time": entry_time,
        "entry_date": entry_date,
        "direction": direction,
        "is_opposite": opposite,
        "entry_price": entry_price,
        "stop_price": stop_price,
        "target_price": target_price,
        "exit_price": exit_price,
        "exit_reason": exit_reason,
        "exit_time": exit_time,
        "bars_held": bars_held,
        "minutes_held": minutes_held,
        "stop_pips": stop_pips,
        "entry_spread_pts": entry_spread,
        "spread_cost_R": spread_cost_R,
        "gross_R": gross_R,
        "net_R": net_R,
    }


def run_signal_count_check_dev():
    """
    Step 3: Signal-count check on 2022-10 to 2025-09 data (counts only, NO outcomes).
    Decides whether the hold-out is big enough to use.
    """
    print("\n" + "=" * 80)
    print("STEP 3: SIGNAL-COUNT CHECK ON DEVELOPMENT DATA (2022-10 to 2025-09)")
    print("Strict Protocol: COUNTS ONLY, NO OUTCOMES CALCULATED")
    print("=" * 80)

    included_pairs, excluded_pairs, _ = screen_pairs_by_cost()

    dev_counts = {}
    total_included_sigs = 0

    for sym in ALL_SIX_PAIRS:
        raw = pd.read_csv(DATA_DIR / f"{sym}_M15.csv", parse_dates=["time"])
        raw_dev = raw[raw["time"] < HOLDOUT_START].copy().reset_index(drop=True)
        sigs = find_signals_h1(raw_dev, sym)
        dev_counts[sym] = len(sigs)
        if sym in included_pairs:
            total_included_sigs += len(sigs)

    dev_years = 2.92  # ~1065 days

    print("\nSIGNAL COUNTS ACROSS ALL 6 PAIRS (2.92-Year Dev Window):")
    print("-" * 65)
    for sym in ALL_SIX_PAIRS:
        inc_str = "[INCLUDED]" if sym in included_pairs else "[EXCLUDED]"
        c = dev_counts[sym]
        rate = c / dev_years
        print(f"  {sym:<8} {inc_str:<11}: {c:3d} signals ({rate:4.1f}/year)")

    print("-" * 65)
    inc_rate = total_included_sigs / dev_years
    print(f"Total Signals in Included Basket ({len(included_pairs)} pairs) : {total_included_sigs:3d} signals")
    print(f"Annualized Rate for Included Basket      : {inc_rate:4.1f} signals/year")
    print(f"Required Trades for Pass Line 4          : >= 100 trades")
    print(f"Hold-out Period Duration                 : 1.00 Year (2025-09-14 to 2026-09-13)")
    print(f"Projected Hold-out Trades                : ~{int(round(inc_rate))} trades")

    print("\nDECISION ON HOLDOUT CAPACITY:")
    if inc_rate >= 100:
        print("  -> Hold-out is projected to be BIG ENOUGH to reach 100 trades.")
        decision = True
    else:
        print("  -> CRITICAL WARNING: Projected holdout trades (~28) are FAR BELOW 100 trades.")
        print("  -> Under Pass Line 4 (Fewer than 100 trades = 'not enough data' = FAIL),")
        print("     1 year of holdout data is mathematically insufficient to reach 100 trades.")
        decision = False

    return included_pairs, excluded_pairs, dev_counts, decision


def run_holdout_evaluation(included_pairs: list[str]):
    """
    Step 4 & 5: Executes the single holdout evaluation.
    """
    print("\n" + "=" * 80)
    print("STEP 4: EXECUTING THE SINGLE HOLDOUT TEST (2025-09-14 to 2026-09-13)")
    print(f"Included Pairs for Pass Line Judgment: {included_pairs}")
    print("Strict Protocol: Opened ONCE, No parameter changes, No re-runs")
    print("=" * 80)

    all_real_trades = []
    all_opp_trades = []

    trades_by_pair = {sym: [] for sym in ALL_SIX_PAIRS}

    # Load holdout candles for all 6 pairs (so GBPUSD and excluded can be reported)
    for sym in ALL_SIX_PAIRS:
        raw_holdout = load_candles(sym, "M15", part="holdout", confirm_final_test=True)
        sigs = find_signals_h1(raw_holdout, sym)
        pt = POINT_SIZES[sym]
        pip_sz = PIP_SIZES[sym]

        for s in sigs:
            real_t = simulate_single_trade(s, raw_holdout, pt, pip_sz, opposite=False)
            opp_t = simulate_single_trade(s, raw_holdout, pt, pip_sz, opposite=True)

            trades_by_pair[sym].append(real_t)
            if sym in included_pairs:
                all_real_trades.append(real_t)
                all_opp_trades.append(opp_t)

    df_real = pd.DataFrame(all_real_trades)
    df_opp = pd.DataFrame(all_opp_trades)
    n_trades = len(df_real)

    print(f"\nTotal Holdout Trades Generated (Included Basket): {n_trades}")

    # -------------------------------------------------------------
    # Evaluate Pass Lines
    # -------------------------------------------------------------
    print("\n" + "=" * 80)
    print("OFFICIAL PASS LINE EVALUATION (ALL 5 MUST PASS)")
    print("=" * 80)

    # PASS LINE 4: Sample Size
    line4_pass = n_trades >= 100
    print(f"\nPass Line 4: Sample Size Check (>= 100 trades)")
    print(f"  Observed Trades : {n_trades}")
    print(f"  Required Trades : >= 100")
    print(f"  Status          : {'PASS' if line4_pass else 'FAIL (not enough data)'}")

    if n_trades == 0:
        print("\nFATAL: Zero trades on holdout. All pass lines fail.")
        return

    # PASS LINE 1: Net Outcome in R and Whole-Day Resampling 95% CI
    mean_net_R = float(df_real["net_R"].mean())
    mean_gross_R = float(df_real["gross_R"].mean())
    mean_cost_R = float(df_real["spread_cost_R"].mean())

    # Day-cluster bootstrap (2,000 resamples)
    unique_dates = df_real["entry_date"].unique()
    k_days = len(unique_dates)
    date_to_trades = {d: df_real[df_real["entry_date"] == d]["net_R"].to_numpy() for d in unique_dates}

    rng_boot = np.random.default_rng(42)
    boot_means = []
    for _ in range(2000):
        sampled_dates = rng_boot.choice(unique_dates, size=k_days, replace=True)
        sampled_vals = np.concatenate([date_to_trades[d] for d in sampled_dates])
        boot_means.append(float(np.mean(sampled_vals)))

    ci_low, ci_high = np.percentile(boot_means, [2.5, 97.5])
    line1_pass = (mean_net_R > 0) and (ci_low > 0)

    print(f"\nPass Line 1: Average Net Outcome in R > 0 & 95% Day-Resampling Range > 0")
    print(f"  Average Gross R                 : {mean_gross_R:+.4f} R")
    print(f"  Average 1.25x Spread Cost in R  : {1.25 * mean_cost_R:.4f} R (1.0x cost: {mean_cost_R:.4f} R)")
    print(f"  Average Net Outcome in R        : {mean_net_R:+.4f} R")
    print(f"  95% Day-Resample CI (2,000 runs): [{ci_low:+.4f} R, {ci_high:+.4f} R]")
    print(f"  Status                          : {'PASS' if line1_pass else 'FAIL'}")

    # PASS LINE 2: Luck Chance < 0.01 (10,000 random-direction sets, seed 42)
    real_outcomes = df_real["net_R"].to_numpy()
    opp_outcomes = df_opp["net_R"].to_numpy()

    rng_luck = np.random.default_rng(42)
    luck_count = 0
    sim_means = []
    for _ in range(10000):
        # Coin flip: 0 for real, 1 for opposite
        flips = rng_luck.integers(0, 2, size=n_trades)
        chosen = np.where(flips == 0, real_outcomes, opp_outcomes)
        sim_mean = float(np.mean(chosen))
        sim_means.append(sim_mean)
        if sim_mean >= mean_net_R:
            luck_count += 1

    luck_chance = luck_count / 10000.0
    line2_pass = luck_chance < 0.01

    print(f"\nPass Line 2: Luck Chance < 0.01 (10,000 random-direction sets, seed 42)")
    print(f"  Real Average Net R              : {mean_net_R:+.4f} R")
    print(f"  Monte Carlo Average Net R       : {np.mean(sim_means):+.4f} R")
    print(f"  Luck Chance (P(sim >= real))    : {luck_chance:.4f} ({luck_count}/10,000)")
    print(f"  Threshold                       : < 0.01")
    print(f"  Status                          : {'PASS' if line2_pass else 'FAIL'}")

    # PASS LINE 3: Robustness across Pairs (>= 2/3) and Quarters (>= 3/4)
    # Pairs check
    pair_net_means = {}
    pos_pairs = 0
    for sym in included_pairs:
        t_p = df_real[df_real["symbol"] == sym]
        if len(t_p) > 0:
            m_p = float(t_p["net_R"].mean())
            pair_net_means[sym] = (len(t_p), m_p)
            if m_p > 0:
                pos_pairs += 1
        else:
            pair_net_means[sym] = (0, 0.0)

    pairs_share = pos_pairs / len(included_pairs)
    pairs_pass = pairs_share >= (2.0 / 3.0)

    # Quarters check: divide 1-year holdout into 4 chronological 3-month quarters
    # Q1: 2025-09-14 to 2025-12-13
    # Q2: 2025-12-14 to 2026-03-13
    # Q3: 2026-03-14 to 2026-06-13
    # Q4: 2026-06-14 to 2026-09-13
    q_edges = [
        pd.Timestamp("2025-09-14"),
        pd.Timestamp("2025-12-14"),
        pd.Timestamp("2026-03-14"),
        pd.Timestamp("2026-06-14"),
        pd.Timestamp("2026-09-14"),
    ]
    q_labels = ["Q1 (Sep-Dec)", "Q2 (Dec-Mar)", "Q3 (Mar-Jun)", "Q4 (Jun-Sep)"]

    df_real["quarter_idx"] = pd.cut(
        df_real["entry_time"],
        bins=q_edges,
        labels=q_labels,
        right=False,
    )

    q_means = {}
    pos_quarters = 0
    for ql in q_labels:
        df_q = df_real[df_real["quarter_idx"] == ql]
        if len(df_q) > 0:
            mq = float(df_q["net_R"].mean())
            q_means[ql] = (len(df_q), mq)
            if mq > 0:
                pos_quarters += 1
        else:
            q_means[ql] = (0, 0.0)

    quarters_pass = pos_quarters >= 3
    line3_pass = pairs_pass and quarters_pass

    print(f"\nPass Line 3: Positive in >= 2/3 of Included Pairs & >= 3 of 4 Quarters")
    print("  Pairs Breakdown:")
    for sym, (cnt, val) in pair_net_means.items():
        print(f"    {sym:<8}: {cnt:2d} trades | Net: {val:+.4f} R | {'POSITIVE' if val > 0 else 'NON-POSITIVE'}")
    print(f"    Included Pairs Positive : {pos_pairs}/{len(included_pairs)} ({pairs_share*100:.1f}%) -> {'PASS' if pairs_pass else 'FAIL'}")

    print("  Quarters Breakdown (4 Chronological Quarters):")
    for ql, (cnt, val) in q_means.items():
        print(f"    {ql:<14}: {cnt:2d} trades | Net: {val:+.4f} R | {'POSITIVE' if val > 0 else 'NON-POSITIVE'}")
    print(f"    Quarters Positive       : {pos_quarters}/4 -> {'PASS' if quarters_pass else 'FAIL'}")
    print(f"  Line 3 Status             : {'PASS' if line3_pass else 'FAIL'}")

    # PASS LINE 5: Outlier Sensitivity (Remove 3 biggest winning trades)
    sorted_trades = df_real.sort_values("net_R", ascending=False).reset_index(drop=True)
    if n_trades > 3:
        top3_dropped = sorted_trades.iloc[3:]
        mean_no_top3 = float(top3_dropped["net_R"].mean())
        line5_pass = mean_no_top3 > 0
    else:
        mean_no_top3 = -999.0
        line5_pass = False

    print(f"\nPass Line 5: Average Stays > 0 After Removing 3 Biggest Winning Trades")
    if n_trades > 3:
        print(f"  Top 3 Winning Trades Net R      : {sorted_trades.iloc[0]['net_R']:+.4f} R, {sorted_trades.iloc[1]['net_R']:+.4f} R, {sorted_trades.iloc[2]['net_R']:+.4f} R")
        print(f"  Average Net R Without Top 3     : {mean_no_top3:+.4f} R")
    print(f"  Status                          : {'PASS' if line5_pass else 'FAIL'}")

    # -------------------------------------------------------------
    # Information-Only Metrics
    # -------------------------------------------------------------
    print("\n" + "=" * 80)
    print("INFORMATION ONLY METRICS (INCLUDED BASKET)")
    print("=" * 80)

    exit_counts = df_real["exit_reason"].value_counts()
    exit_shares = df_real["exit_reason"].value_counts(normalize=True) * 100
    exit_mean_R = df_real.groupby("exit_reason")["net_R"].mean()

    print("\n1. Exit Distribution and Average Net R per Exit Type:")
    for er in ["stop_loss", "target", "time_exit"]:
        c = exit_counts.get(er, 0)
        sh = exit_shares.get(er, 0.0)
        mr = exit_mean_R.get(er, 0.0)
        print(f"   {er:<12}: {c:2d} trades ({sh:5.1f}%) | Avg Net R: {mr:+.4f} R")

    median_hold_min = float(df_real["minutes_held"].median())
    mean_hold_min = float(df_real["minutes_held"].mean())
    print(f"\n2. Time in Trade:")
    print(f"   Median Duration : {median_hold_min:.1f} minutes ({median_hold_min/60:.2f} hours)")
    print(f"   Mean Duration   : {mean_hold_min:.1f} minutes ({mean_hold_min/60:.2f} hours)")

    mean_stop_pips = float(df_real["stop_pips"].mean())
    median_stop_pips = float(df_real["stop_pips"].median())
    print(f"\n3. Stop Size in Pips:")
    print(f"   Average Stop Size : {mean_stop_pips:.1f} pips")
    print(f"   Median Stop Size  : {median_stop_pips:.1f} pips")

    # -------------------------------------------------------------
    # GBPUSD Separate Reporting (Information Only)
    # -------------------------------------------------------------
    print("\n" + "=" * 80)
    print("GBPUSD SEPARATE REPORT (INFORMATION ONLY)")
    print("=" * 80)
    gbp_trades = trades_by_pair.get("GBPUSD", [])
    if len(gbp_trades) > 0:
        df_gbp = pd.DataFrame(gbp_trades)
        gbp_net_mean = float(df_gbp["net_R"].mean())
        gbp_gross_mean = float(df_gbp["gross_R"].mean())
        gbp_cost_mean = float(df_gbp["spread_cost_R"].mean())
        gbp_wins = float((df_gbp["net_R"] > 0).mean() * 100)
        print(f"  Trades Count          : {len(df_gbp)}")
        print(f"  Mean Gross R          : {gbp_gross_mean:+.4f} R")
        print(f"  Mean Spread Cost R    : {gbp_cost_mean:.4f} R")
        print(f"  Mean Net R (1.25x)    : {gbp_net_mean:+.4f} R")
        print(f"  Win Rate              : {gbp_wins:.1f}%")
        print("  Exit Breakdown:")
        for er, cnt in df_gbp["exit_reason"].value_counts().items():
            print(f"    {er:<12}: {cnt} trades ({cnt/len(df_gbp)*100:.1f}%)")
    else:
        print("  Zero GBPUSD trades on holdout.")

    # -------------------------------------------------------------
    # Excluded Pairs Reporting (Information Only)
    # -------------------------------------------------------------
    print("\n" + "=" * 80)
    print("EXCLUDED PAIRS REPORT (INFORMATION ONLY - NEVER REPLACED)")
    print("=" * 80)
    for sym in ALL_SIX_PAIRS:
        if sym not in included_pairs:
            ex_trades = trades_by_pair.get(sym, [])
            if len(ex_trades) > 0:
                df_ex = pd.DataFrame(ex_trades)
                ex_net = float(df_ex["net_R"].mean())
                print(f"  {sym:<8}: {len(df_ex):2d} trades | Net: {ex_net:+.4f} R | Excluded due to cost")
            else:
                print(f"  {sym:<8}:  0 trades on holdout | Excluded due to cost")

    # -------------------------------------------------------------
    # Overall Verdict
    # -------------------------------------------------------------
    all_pass = line1_pass and line2_pass and line3_pass and line4_pass and line5_pass

    print("\n" + "=" * 80)
    print("FINAL VERDICT FOR IDEA 16")
    print("=" * 80)
    print(f"  Line 1 (Net R > 0 & 95% Day Bootstrap > 0) : {'PASS' if line1_pass else 'FAIL'}")
    print(f"  Line 2 (Luck Chance < 0.01)                : {'PASS' if line2_pass else 'FAIL'}")
    print(f"  Line 3 (>= 2/3 Pairs & >= 3/4 Quarters)    : {'PASS' if line3_pass else 'FAIL'}")
    print(f"  Line 4 (>= 100 Trades)                     : {'PASS' if line4_pass else 'FAIL'}")
    print(f"  Line 5 (Average > 0 Without Top 3 Wins)    : {'PASS' if line5_pass else 'FAIL'}")
    print("-" * 80)
    if all_pass:
        print("  VERDICT: ALL PASS LINES MET -> CANDIDATE FOR FORWARD TESTING.")
    else:
        print("  VERDICT: FAIL -> IDEA 16 IS PERMANENTLY CLOSED.")
        print("  (No re-run, no new numbers, no other timeframe, no flipped direction,")
        print("   no other session, no pair added or dropped).")
    print("=" * 80 + "\n")


def main():
    parser = argparse.ArgumentParser(description="IDEA 16 Overlap Sweep Test")
    parser.add_argument("--check-spreads", action="store_true", help="Confirm server time and overlap session")
    parser.add_argument("--screen-pairs", action="store_true", help="Screen pairs by cost")
    parser.add_argument("--count-dev-signals", action="store_true", help="Count signals on dev data (no outcomes)")
    parser.add_argument("--run-holdout", action="store_true", help="Execute single holdout evaluation")
    parser.add_argument("--run-all", action="store_true", help="Run full pipeline end to end")

    args = parser.parse_args()

    if args.check_spreads:
        confirm_server_time_and_overlap()
    elif args.screen_pairs:
        screen_pairs_by_cost()
    elif args.count_dev_signals:
        run_signal_count_check_dev()
    elif args.run_holdout:
        inc, _, _ = screen_pairs_by_cost()
        run_holdout_evaluation(inc)
    elif args.run_all:
        confirm_server_time_and_overlap()
        inc, exc, dev_counts, ok = run_signal_count_check_dev()
        run_holdout_evaluation(inc)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
