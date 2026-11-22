#!/usr/bin/env python3
"""
run_idea20_gate.py

Executes the COST GATE for Idea 20 (k=20): Crypto Time-of-Day / Overnight Effect
Under RULES_v7_crypto_time_of_day.md.

Strict constraints:
- Uses ONLY Half 1 of development data.
- Does NOT compute anything on Half 2.
- Does NOT touch or open the hold-out data.
- Cost threshold: 0.14% round trip (2 x (0.05% taker + 0.02% slippage)).
"""

import os
import sys
import numpy as np
import pandas as pd

DEV_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "../data_files/crypto/development"))
COST_THRESHOLD_PCT = 0.14  # 0.14% round trip friction


def get_half1_data(symbol: str):
    kline_path = os.path.join(DEV_DIR, f"{symbol}_1h.csv")
    funding_path = os.path.join(DEV_DIR, f"{symbol}_funding.csv")

    if not os.path.exists(kline_path) or not os.path.exists(funding_path):
        raise FileNotFoundError(f"Missing data files for {symbol} in {DEV_DIR}")

    df_klines = pd.read_csv(kline_path)
    df_klines["dt"] = pd.to_datetime(df_klines["open_time"], unit="ms", utc=True).dt.floor("h")
    df_klines = df_klines.drop_duplicates(subset=["dt"]).sort_values("dt").reset_index(drop=True)

    df_funding = pd.read_csv(funding_path)
    df_funding["dt"] = pd.to_datetime(df_funding["fundingTime"], unit="ms", utc=True).dt.round("h")
    df_funding = df_funding.drop_duplicates(subset=["dt"]).sort_values("dt").reset_index(drop=True)

    # All development trade dates (development period ends 2025-09-30)
    all_dates = sorted(list(set(df_klines["dt"].dt.date)))
    trade_dates = [d for d in all_dates if d <= pd.to_datetime("2025-09-30").date()]

    n_total = len(trade_dates)
    midpoint_idx = n_total // 2

    half1_dates = trade_dates[:midpoint_idx]
    half2_dates = trade_dates[midpoint_idx:]

    split_date = half2_dates[0]

    return df_klines, df_funding, trade_dates, half1_dates, half2_dates, split_date


def compute_window_returns(symbol: str, df_klines: pd.DataFrame, df_funding: pd.DataFrame, half1_dates: list):
    kline_map = {row.dt: row for row in df_klines.itertuples()}

    windows = {"A": [], "B": [], "C": []}
    skipped = {"A": 0, "B": 0, "C": 0}
    sanity_rows = []

    for d in half1_dates:
        t0 = pd.Timestamp(d, tz="UTC")
        t8 = t0 + pd.Timedelta(hours=8)
        t16 = t0 + pd.Timedelta(hours=16)
        t_next0 = t0 + pd.Timedelta(days=1)

        # Window A: open of 00:00 to open of 08:00
        if t0 in kline_map and t8 in kline_map:
            p_start = kline_map[t0].open
            p_end = kline_map[t8].open
            if p_start > 0 and p_end > 0:
                ret = ((p_end / p_start) - 1.0) * 100.0
                windows["A"].append({
                    "date": d,
                    "start_dt": t0,
                    "start_open": p_start,
                    "end_dt": t8,
                    "end_open": p_end,
                    "return_pct": ret
                })
                if symbol == "BTCUSDT" and len(sanity_rows) < 3:
                    sanity_rows.append({
                        "date": d,
                        "start_dt": str(t0),
                        "start_open": p_start,
                        "end_dt": str(t8),
                        "end_open": p_end,
                        "return_pct": ret
                    })
            else:
                skipped["A"] += 1
        else:
            skipped["A"] += 1

        # Window B: open of 08:00 to open of 16:00
        if t8 in kline_map and t16 in kline_map:
            p_start = kline_map[t8].open
            p_end = kline_map[t16].open
            if p_start > 0 and p_end > 0:
                ret = ((p_end / p_start) - 1.0) * 100.0
                windows["B"].append({
                    "date": d,
                    "start_dt": t8,
                    "start_open": p_start,
                    "end_dt": t16,
                    "end_open": p_end,
                    "return_pct": ret
                })
            else:
                skipped["B"] += 1
        else:
            skipped["B"] += 1

        # Window C: open of 16:00 to open of 00:00 next day
        if t16 in kline_map and t_next0 in kline_map:
            p_start = kline_map[t16].open
            p_end = kline_map[t_next0].open
            if p_start > 0 and p_end > 0:
                ret = ((p_end / p_start) - 1.0) * 100.0
                windows["C"].append({
                    "date": d,
                    "start_dt": t16,
                    "start_open": p_start,
                    "end_dt": t_next0,
                    "end_open": p_end,
                    "return_pct": ret
                })
            else:
                skipped["C"] += 1
        else:
            skipped["C"] += 1

    # Funding rate on Half 1 (for information only)
    # Filter funding records within Half 1 date range
    t_min = pd.Timestamp(half1_dates[0], tz="UTC")
    t_max = pd.Timestamp(half1_dates[-1], tz="UTC") + pd.Timedelta(days=1)
    df_f_half1 = df_funding[(df_funding["dt"] >= t_min) & (df_funding["dt"] <= t_max)]
    avg_funding_8h_pct = df_f_half1["fundingRate"].mean() * 100.0 if not df_f_half1.empty else 0.0

    return windows, skipped, sanity_rows, avg_funding_8h_pct


def analyze_gate(windows: dict):
    results = {}
    for w, rows in windows.items():
        n = len(rows)
        if n == 0:
            continue
        rets = np.array([r["return_pct"] for r in rows])
        avg_ret = np.mean(rets)
        std_err = np.std(rets, ddof=1) / np.sqrt(n)
        ci_lower = avg_ret - 1.96 * std_err
        ci_upper = avg_ret + 1.96 * std_err
        direction = "LONG" if avg_ret > 0 else "SHORT"
        size = abs(avg_ret)
        passed = size > COST_THRESHOLD_PCT

        results[w] = {
            "days_used": n,
            "avg_return_pct": avg_ret,
            "std_err": std_err,
            "ci_95": (ci_lower, ci_upper),
            "direction": direction,
            "size": size,
            "passed": passed
        }
    return results


def main():
    print("=" * 75)
    print("RUNNING COST GATE ONLY: IDEA 20 (k=20) — CRYPTO TIME-OF-DAY")
    print("RULES_v7_crypto_time_of_day.md | STRICTLY HALF 1 OF DEVELOPMENT DATA")
    print("=" * 75)

    symbols = ["BTCUSDT", "ETHUSDT"]
    all_gate_results = {}
    all_sanity = []
    all_funding = {}

    for sym in symbols:
        df_klines, df_funding, trade_dates, half1_dates, half2_dates, split_date = get_half1_data(sym)

        print(f"\n--- {sym} Data Partitioning ---")
        print(f"Total development trade dates: {len(trade_dates)} ({trade_dates[0]} to {trade_dates[-1]})")
        print(f"Half 1: {len(half1_dates)} days ({half1_dates[0]} to {half1_dates[-1]})")
        print(f"Split date (Half 2 start): {split_date}")
        print(f"Half 2: {len(half2_dates)} days ({half2_dates[0]} to {half2_dates[-1]}) [UNTOUCHED / NOT COMPUTED]")

        windows, skipped, sanity_rows, avg_fund = compute_window_returns(sym, df_klines, df_funding, half1_dates)
        gate_res = analyze_gate(windows)
        all_gate_results[sym] = gate_res
        all_funding[sym] = avg_fund
        if sym == "BTCUSDT":
            all_sanity = sanity_rows

        print(f"Skipped days: Window A={skipped['A']}, Window B={skipped['B']}, Window C={skipped['C']}")
        print(f"Average funding rate per 8 hours (Half 1): {avg_fund:.4f}% ({avg_fund*10:.2f} bps)")

    # Print Sanity Check Rows
    print("\n" + "=" * 75)
    print("STEP 4: SANITY CHECK (BTCUSDT Window A — First 3 Days)")
    print("=" * 75)
    for r in all_sanity:
        print(f"Date: {r['date']} | Start: {r['start_dt']} @ {r['start_open']:.2f} | End: {r['end_dt']} @ {r['end_open']:.2f} | Return: {r['return_pct']:.4f}%")

    # Gate Results Table
    print("\n" + "=" * 75)
    print("STEP 3: THE COST GATE RESULTS (Half 1 Only, Threshold = 0.14%)")
    print("=" * 75)
    print(f"{'Asset':<10} {'Window':<8} {'Days':<8} {'Avg Return (%)':<16} {'95% Range':<24} {'Direction':<10} {'Size (%)':<10} {'Gate Result'}")
    print("-" * 105)

    any_passed = False

    for sym in symbols:
        for w in ["A", "B", "C"]:
            res = all_gate_results[sym][w]
            ci_str = f"[{res['ci_95'][0]:.4f}%, {res['ci_95'][1]:.4f}%]"
            pass_str = "GATE PASS" if res["passed"] else "GATE FAIL"
            if res["passed"]:
                any_passed = True
            print(f"{sym:<10} {w:<8} {res['days_used']:<8} {res['avg_return_pct']:>9.4f}%      {ci_str:<24} {res['direction']:<10} {res['size']:>6.4f}%    {pass_str}")

    print("-" * 105)

    print("\n" + "=" * 75)
    print("STEP 5: VERDICT ON COST GATE")
    print("=" * 75)
    if any_passed:
        print(">>> ONE OR MORE WINDOWS PASSED THE COST GATE! <<<")
        print("Protocol constraint: Do NOT continue. Do NOT run Half 2. Do NOT edit IDEA_LOG.md. Waiting for user guidance.")
    else:
        print(">>> EVERY ASSET AND WINDOW FAILED THE COST GATE (Size <= 0.14%). <<<")
        print("Idea 20 is CLOSED at the gate. Next idea gets k=21.")

    return any_passed, all_gate_results


if __name__ == "__main__":
    main()
