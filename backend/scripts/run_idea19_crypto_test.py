#!/usr/bin/env python3
"""
run_idea19_crypto_test.py

Evaluation engine for RULES v6: Intraday Momentum in Crypto (Idea 19, k=19)
Pre-registered protocol testing on Binance USD-M Perpetual Futures data.

Strict single-use hold-out protocol:
- By default, ONLY evaluates the development partition (earliest available up to 2025-09-30).
- If and ONLY if all 5 pass lines pass on development data for BOTH BTC and ETH,
  can the hold-out dataset (2025-10-01 to 2026-09-30) be opened.
"""

import os
import sys
import datetime
import numpy as np
import pandas as pd

DEV_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "../data_files/crypto/development"))
HOLDOUT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "../data_files/crypto/holdout_locked"))

TAKER_FEE_SIDE = 0.0005  # 0.05% per side
SLIPPAGE_SIDE_BASE = 0.0002  # 0.02% per side
SLIPPAGE_SIDE_STRESS = 0.0004  # 0.04% per side (doubled)

COST_BASE_RT = (TAKER_FEE_SIDE + SLIPPAGE_SIDE_BASE) * 2  # 0.0014 (0.14%)
COST_STRESS_RT = (TAKER_FEE_SIDE + SLIPPAGE_SIDE_STRESS) * 2  # 0.0018 (0.18%)


def load_data(symbol: str, data_dir: str):
    kline_path = os.path.join(data_dir, f"{symbol}_1h.csv")
    funding_path = os.path.join(data_dir, f"{symbol}_funding.csv")

    if not os.path.exists(kline_path) or not os.path.exists(funding_path):
        raise FileNotFoundError(f"Missing data files for {symbol} in {data_dir}")

    df_klines = pd.read_csv(kline_path)
    df_funding = pd.read_csv(funding_path)

    # Standardize datetime to UTC hourly
    df_klines["dt"] = pd.to_datetime(df_klines["open_time"], unit="ms", utc=True).dt.floor("h")
    df_klines = df_klines.drop_duplicates(subset=["dt"]).sort_values("dt").reset_index(drop=True)

    # Standardize funding datetime to UTC hourly (round/floor to handle slight ms jitter)
    df_funding["dt"] = pd.to_datetime(df_funding["fundingTime"], unit="ms", utc=True).dt.round("h")
    df_funding = df_funding.drop_duplicates(subset=["dt"]).sort_values("dt").reset_index(drop=True)

    return df_klines, df_funding


def analyze_funding_schedule(symbol: str, df_funding: pd.DataFrame):
    """Report funding times and interval read from data before any test."""
    print(f"\n--- Funding Schedule Analysis: {symbol} ---")
    df_sorted = df_funding.sort_values("dt").reset_index(drop=True)
    diffs_h = (df_sorted["dt"].diff().dt.total_seconds() / 3600.0).dropna()

    hours_counts = df_sorted["dt"].dt.hour.value_counts().to_dict()
    print(f"Total funding records: {len(df_sorted)}")
    print(f"Funding records range: {df_sorted['dt'].iloc[0]} to {df_sorted['dt'].iloc[-1]}")
    print(f"Observed settlement hours (UTC): {sorted(list(hours_counts.keys()))} with frequencies {hours_counts}")
    
    interval_mode = diffs_h.mode().iloc[0] if not diffs_h.empty else 0
    print(f"Modal funding interval: {interval_mode:.1f} hours ({diffs_h.value_counts().to_dict()})")


def run_simulation(symbol: str, df_klines: pd.DataFrame, df_funding: pd.DataFrame, partition_name: str = "Development"):
    """
    Simulate Idea 19 on provided dataset.
    
    Rule:
    - Signal window: open of 00:00 UTC candle to open of 12:00 UTC candle
    - Signal = (Open[12:00] - Open[00:00]) / Open[00:00]
    - Direction = Long (+1) if Signal > 0 else Short (-1). Skip if Signal == 0.
    - Entry = Open of 12:00 UTC candle
    - Exit = Open of next day's 00:00 UTC candle
    - Missing candles: if any candle between 00:00 and next day 00:00 is missing, skip day.
    - Funding: position open at 16:00 UTC and 00:00 UTC (conservative exit rule).
    """
    analyze_funding_schedule(symbol, df_funding)

    # Index klines by datetime for fast exact lookup
    kline_map = {row.dt: row for row in df_klines.itertuples()}
    funding_map = {row.dt: row.fundingRate for row in df_funding.itertuples()}

    # Determine unique calendar days
    all_dates = sorted(list(set(df_klines["dt"].dt.date)))
    print(f"\nEvaluating {symbol} on {partition_name} partition ({len(all_dates)} calendar days found)...")

    trades = []
    skipped_missing_candles = 0
    skipped_zero_signal = 0

    for current_date in all_dates:
        # Check if all 25 candles from 00:00 to next day 00:00 are present
        t0 = pd.Timestamp(current_date, tz="UTC")
        t_next0 = t0 + pd.Timedelta(days=1)

        # 25 hourly timestamps: t0 + 0h, 1h, ..., 24h
        required_hours = [t0 + pd.Timedelta(hours=h) for h in range(25)]
        has_all_candles = all(h in kline_map for h in required_hours)
        if not has_all_candles:
            skipped_missing_candles += 1
            continue

        c0 = kline_map[t0]
        c12 = kline_map[t0 + pd.Timedelta(hours=12)]
        c_exit = kline_map[t_next0]

        open0 = c0.open
        open12 = c12.open
        open_exit = c_exit.open

        if open0 <= 0 or open12 <= 0 or open_exit <= 0:
            skipped_missing_candles += 1
            continue

        signal = (open12 - open0) / open0
        if signal == 0.0:
            skipped_zero_signal += 1
            continue

        direction = 1 if signal > 0 else -1  # 1 = Long, -1 = Short

        # Gross return
        if direction == 1:
            gross_ret = (open_exit - open12) / open12
        else:
            gross_ret = (open12 - open_exit) / open12

        # Funding settlements encountered: 16:00 UTC today, and 00:00 UTC next day
        t16 = t0 + pd.Timedelta(hours=16)
        fund_16 = funding_map.get(t16, 0.0)
        fund_00 = funding_map.get(t_next0, 0.0)
        funding_sum = fund_16 + fund_00

        # Long pays funding (loss if positive), Short receives funding (gain if positive)
        if direction == 1:
            funding_return = -funding_sum
        else:
            funding_return = +funding_sum

        net_ret_base = gross_ret - COST_BASE_RT + funding_return
        net_ret_stress = gross_ret - COST_STRESS_RT + funding_return

        trades.append({
            "symbol": symbol,
            "trade_date": current_date,
            "datetime_entry": t0 + pd.Timedelta(hours=12),
            "datetime_exit": t_next0,
            "open_00": open0,
            "open_12": open12,
            "open_exit": open_exit,
            "signal": signal,
            "direction": "LONG" if direction == 1 else "SHORT",
            "gross_return": gross_ret,
            "funding_16": fund_16,
            "funding_00": fund_00,
            "funding_sum": funding_sum,
            "funding_return": funding_return,
            "net_return": net_ret_base,
            "net_return_stress": net_ret_stress,
            "is_win_gross": gross_ret > 0,
            "is_win_net": net_ret_base > 0,
            "year": current_date.year,
        })

    df_trades = pd.DataFrame(trades)
    print(f"Skipped days due to missing candles: {skipped_missing_candles}")
    print(f"Skipped days due to exactly 0 signal: {skipped_zero_signal}")
    print(f"Total simulated trades: {len(df_trades)}")

    return df_trades


def bootstrap_weekly_ci(df_trades: pd.DataFrame, n_iterations: int = 10000, random_seed: int = 42) -> tuple:
    """
    Block bootstrap by week.
    Resamples weeks with replacement, computes the mean of net_return across all trades in the resampled weeks.
    Returns (lower_95_ci, upper_95_ci).
    """
    if len(df_trades) == 0:
        return 0.0, 0.0

    rng = np.random.default_rng(random_seed)
    df_trades = df_trades.copy()
    df_trades["week"] = df_trades["datetime_entry"].dt.to_period("W")
    
    # Group trades by week
    weeks = df_trades["week"].unique()
    n_weeks = len(weeks)
    week_trade_returns = {w: group["net_return"].values for w, group in df_trades.groupby("week")}

    bootstrap_means = np.empty(n_iterations)

    for i in range(n_iterations):
        sampled_weeks = rng.choice(weeks, size=n_weeks, replace=True)
        # Gather all trade returns for sampled weeks
        sampled_returns = np.concatenate([week_trade_returns[w] for w in sampled_weeks])
        bootstrap_means[i] = sampled_returns.mean()

    lower_ci = np.percentile(bootstrap_means, 2.5)
    upper_ci = np.percentile(bootstrap_means, 97.5)
    return lower_ci, upper_ci


def evaluate_asset(symbol: str, df_trades: pd.DataFrame, is_holdout: bool = False):
    """Compute all required metrics and check pass lines."""
    n_trades = len(df_trades)
    if n_trades == 0:
        print(f"ERROR: No trades generated for {symbol}!")
        return False, {}

    avg_gross = df_trades["gross_return"].mean()
    avg_net = df_trades["net_return"].mean()
    avg_funding = df_trades["funding_return"].mean()
    avg_net_stress = df_trades["net_return_stress"].mean()
    win_rate_gross = (df_trades["gross_return"] > 0).mean() * 100.0
    win_rate_net = (df_trades["net_return"] > 0).mean() * 100.0

    lower_ci, upper_ci = bootstrap_weekly_ci(df_trades)

    # Calendar year breakdown
    year_stats = {}
    years = sorted(df_trades["year"].unique())
    full_calendar_years = [y for y in years if y not in (2019, 2025, 2026)]  # 2020 to 2024 are full dev years

    for y in years:
        sub = df_trades[df_trades["year"] == y]
        year_stats[y] = {
            "n_trades": len(sub),
            "avg_gross": sub["gross_return"].mean(),
            "avg_net": sub["net_return"].mean(),
            "win_rate_net": (sub["net_return"] > 0).mean() * 100.0,
        }

    full_year_positives = sum(1 for y in full_calendar_years if year_stats[y]["avg_net"] > 0)
    full_year_total = len(full_calendar_years)
    full_year_pass = (full_year_positives / full_year_total > 0.5) if full_year_total > 0 else False

    # Pass lines
    pass1 = avg_net > 0
    pass2 = lower_ci > 0
    pass3 = full_year_pass
    pass5 = avg_net_stress > 0

    metrics = {
        "n_trades": n_trades,
        "avg_gross": avg_gross,
        "avg_net": avg_net,
        "avg_funding": avg_funding,
        "avg_net_stress": avg_net_stress,
        "win_rate_gross": win_rate_gross,
        "win_rate_net": win_rate_net,
        "lower_ci_95": lower_ci,
        "upper_ci_95": upper_ci,
        "year_stats": year_stats,
        "full_year_positives": full_year_positives,
        "full_year_total": full_year_total,
        "pass1_net_pos": pass1,
        "pass2_ci_pos": pass2,
        "pass3_years_pos": pass3,
        "pass5_stress_pos": pass5,
    }

    print(f"\n=======================================================")
    print(f"Results for {symbol} ({'HOLDOUT' if is_holdout else 'DEVELOPMENT'})")
    print(f"=======================================================")
    print(f"Total Trades:               {n_trades}")
    print(f"Win Rate (Gross):           {win_rate_gross:.2f}%")
    print(f"Win Rate (Net):             {win_rate_net:.2f}%")
    print(f"Average Gross Result:       {avg_gross * 100:.4f}% ({avg_gross:.6f})")
    print(f"Average Funding Impact:     {avg_funding * 100:.4f}% ({avg_funding:.6f})")
    print(f"Fixed Costs (Taker+Slip):  -{(COST_BASE_RT) * 100:.4f}% ({-COST_BASE_RT:.6f})")
    print(f"Average Net Result:         {avg_net * 100:.4f}% ({avg_net:.6f})")
    print(f"95% Bootstrap CI (Weekly): [{lower_ci * 100:.4f}%, {upper_ci * 100:.4f}%]")
    print(f"Stress Net (2x Slippage):   {avg_net_stress * 100:.4f}% ({avg_net_stress:.6f})")
    print(f"\nCalendar Year Breakdown:")
    print(f"{'Year':<6} {'Trades':<8} {'Avg Gross':<12} {'Avg Net':<12} {'Win Rate':<10} {'Status'}")
    print("-" * 55)
    for y in years:
        st = year_stats[y]
        tag = "(Full)" if y in full_calendar_years else "(Partial)"
        pos_str = "POSITIVE" if st['avg_net'] > 0 else "NEGATIVE"
        print(f"{y:<6} {st['n_trades']:<8} {st['avg_gross']*100:>8.4f}%   {st['avg_net']*100:>8.4f}%   {st['win_rate_net']:>6.2f}%   {pos_str} {tag}")

    print("-" * 55)
    print(f"Full Calendar Years Positive: {full_year_positives} / {full_year_total} ({full_year_positives/full_year_total*100:.1f}%)")

    print(f"\nPass Lines Assessment for {symbol}:")
    print(f"  Line 1 (Avg Net > 0):                {'PASS' if pass1 else 'FAIL'} ({avg_net*100:.4f}%)")
    print(f"  Line 2 (Weekly 95% CI lower > 0):    {'PASS' if pass2 else 'FAIL'} (lower bound = {lower_ci*100:.4f}%)")
    print(f"  Line 3 (>50% full years positive):   {'PASS' if pass3 else 'FAIL'} ({full_year_positives}/{full_year_total})")
    print(f"  Line 5 (2x Slippage stress > 0):     {'PASS' if pass5 else 'FAIL'} ({avg_net_stress*100:.4f}%)")

    all_passed = pass1 and pass2 and pass3 and pass5
    return all_passed, metrics


def main():
    print("=" * 70)
    print("PRE-REGISTERED TEST RUN: RULES v6 (Idea 19, k=19)")
    print("Crypto Intraday Momentum on Binance USD-M Perpetuals")
    print("=" * 70)

    symbols = ["BTCUSDT", "ETHUSDT"]
    dev_results = {}
    dev_trades = {}

    for sym in symbols:
        df_klines, df_funding = load_data(sym, DEV_DIR)
        trades = run_simulation(sym, df_klines, df_funding, "Development")
        dev_trades[sym] = trades
        passed, metrics = evaluate_asset(sym, trades, is_holdout=False)
        dev_results[sym] = {"passed": passed, "metrics": metrics}

    # Summary of development pass lines
    btc_passed = dev_results["BTCUSDT"]["passed"]
    eth_passed = dev_results["ETHUSDT"]["passed"]
    pass4 = btc_passed and eth_passed

    print("\n" + "=" * 70)
    print("SUMMARY OF DEVELOPMENT PASS LINES (RULES v6)")
    print("=" * 70)
    print(f"1. Average net result > 0:               BTC: {'PASS' if dev_results['BTCUSDT']['metrics']['pass1_net_pos'] else 'FAIL'} | ETH: {'PASS' if dev_results['ETHUSDT']['metrics']['pass1_net_pos'] else 'FAIL'}")
    print(f"2. 95% Bootstrap CI lower > 0:           BTC: {'PASS' if dev_results['BTCUSDT']['metrics']['pass2_ci_pos'] else 'FAIL'} | ETH: {'PASS' if dev_results['ETHUSDT']['metrics']['pass2_ci_pos'] else 'FAIL'}")
    print(f"3. >50% full calendar years positive:    BTC: {'PASS' if dev_results['BTCUSDT']['metrics']['pass3_years_pos'] else 'FAIL'} | ETH: {'PASS' if dev_results['ETHUSDT']['metrics']['pass3_years_pos'] else 'FAIL'}")
    print(f"4. Passes for BOTH BTC and ETH:          {'PASS' if pass4 else 'FAIL'}")
    print(f"5. Still positive with 2x slippage:      BTC: {'PASS' if dev_results['BTCUSDT']['metrics']['pass5_stress_pos'] else 'FAIL'} | ETH: {'PASS' if dev_results['ETHUSDT']['metrics']['pass5_stress_pos'] else 'FAIL'}")

    if pass4:
        print("\n>>> ALL 5 PASS LINES PASSED ON DEVELOPMENT DATA! <<<")
        print(">>> Protocol allows single-use opening of HOLDOUT data (2025-10-01 to 2026-09-30). <<<")
        # Run holdout
        holdout_results = {}
        for sym in symbols:
            df_klines_h, df_funding_h = load_data(sym, HOLDOUT_DIR)
            trades_h = run_simulation(sym, df_klines_h, df_funding_h, "Holdout")
            h_passed, h_metrics = evaluate_asset(sym, trades_h, is_holdout=True)
            holdout_results[sym] = {"passed": h_passed, "metrics": h_metrics}

        h_pass = holdout_results["BTCUSDT"]["metrics"]["pass1_net_pos"] and holdout_results["BTCUSDT"]["metrics"]["pass2_ci_pos"] and \
                 holdout_results["ETHUSDT"]["metrics"]["pass1_net_pos"] and holdout_results["ETHUSDT"]["metrics"]["pass2_ci_pos"]
        
        print("\n" + "=" * 70)
        print("SUMMARY OF HOLDOUT VERDICT")
        print("=" * 70)
        print(f"Hold-out Pass (Lines 1 & 2 on unseen data): {'PASS' if h_pass else 'FAIL'}")
        if h_pass:
            print("VERDICT: IDEA 19 VALIDATED!")
        else:
            print("VERDICT: IDEA 19 FAILED ON HOLDOUT. CLOSED.")
    else:
        print("\n" + "=" * 70)
        print("VERDICT: IDEA 19 FAILED ON DEVELOPMENT DATA.")
        print("HOLDOUT DATA REMAINS UNOPENED AND LOCKED.")
        print("Idea 19 is permanently CLOSED with no parameter changes. Next idea gets k=20.")
        print("=" * 70)


if __name__ == "__main__":
    main()
