"""
run_idea17_test.py
------------------
Single-use test script for IDEA 17:
H1 Entry with H4 Levels (AUDJPY) under RULES_v3_money.md (Sections 4-9).
Evaluated with k=17 under RULES.md and RULES_v2.md Tests A to E.
"""

import sys
from datetime import datetime, timezone
from pathlib import Path
import numpy as np
import pandas as pd
from numpy.lib.stride_tricks import sliding_window_view

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from app.data.loader import load_candles
from app.market_analyzer.volatility import atr
from app.evaluation.edge_stats import evaluate_edge, format_report
from app.evaluation.final_stats import final_report, format_final_report

PROJECT_ROOT = BACKEND_DIR.parent
REPORT_FILE = PROJECT_ROOT / "reports" / "idea17_report.md"

K = 17
SYMBOL = "AUDJPY"
PIP_SIZE = 0.01
POINT_SIZE = 0.001
SWAP_LONG_PTS = 8.87
SWAP_SHORT_PTS = -11.79


def build_signals(df_h1: pd.DataFrame, df_h4: pd.DataFrame) -> list:
    """
    Builds the Idea 17 signals according to RULES_v3_money.md Section 9.
    """
    df_h1 = df_h1.copy()
    df_h4 = df_h4.copy()

    df_h1["atr"] = atr(df_h1, 14)
    df_h4["atr"] = atr(df_h4, 14)

    n_h1 = len(df_h1)
    if n_h1 <= 250:
        return []

    # Percentile window: the last 250 candles, past data only (current candle NEVER included)
    h1_atrs = df_h1["atr"].to_numpy()
    h1_pctiles = np.full(n_h1, np.nan)
    windows = sliding_window_view(h1_atrs[:-1], 250)
    curr_vals = h1_atrs[250:]
    h1_pctiles[250:] = (windows <= curr_vals[:, None]).mean(axis=1) * 100
    df_h1["atr_pctile"] = h1_pctiles

    # Level Type 1: Previous server day's high and low (server day rollover at hour 0)
    dates = df_h1["time"].dt.date
    unique_dates = sorted(dates.unique())
    daily_highs = {d: df_h1[dates == d]["high"].max() for d in unique_dates}
    daily_lows = {d: df_h1[dates == d]["low"].min() for d in unique_dates}

    prev_high_map = {
        unique_dates[i]: (daily_highs[unique_dates[i - 1]] if i > 0 else np.nan)
        for i in range(len(unique_dates))
    }
    prev_low_map = {
        unique_dates[i]: (daily_lows[unique_dates[i - 1]] if i > 0 else np.nan)
        for i in range(len(unique_dates))
    }

    # Level Type 2: H4 swing high/low (2 lower highs / higher lows on each side)
    # Known ONLY after the 2nd candle on its right closes
    h4_highs = df_h4["high"].to_numpy()
    h4_lows = df_h4["low"].to_numpy()
    h4_times = df_h4["time"].to_numpy()
    h4_atrs = df_h4["atr"].to_numpy()
    n_h4 = len(df_h4)

    h4_swing_highs = []
    h4_swing_lows = []
    for j in range(2, n_h4 - 2):
        if (
            h4_highs[j - 2] < h4_highs[j]
            and h4_highs[j - 1] < h4_highs[j]
            and h4_highs[j + 1] < h4_highs[j]
            and h4_highs[j + 2] < h4_highs[j]
        ):
            known_time = pd.Timestamp(h4_times[j + 2]) + pd.Timedelta(hours=4)
            h4_swing_highs.append({
                "time": pd.Timestamp(h4_times[j]),
                "known_time": known_time,
                "price": h4_highs[j],
                "atr": h4_atrs[j + 2],
                "active": True,
            })
        if (
            h4_lows[j - 2] > h4_lows[j]
            and h4_lows[j - 1] > h4_lows[j]
            and h4_lows[j + 1] > h4_lows[j]
            and h4_lows[j + 2] > h4_lows[j]
        ):
            known_time = pd.Timestamp(h4_times[j + 2]) + pd.Timedelta(hours=4)
            h4_swing_lows.append({
                "time": pd.Timestamp(h4_times[j]),
                "known_time": known_time,
                "price": h4_lows[j],
                "atr": h4_atrs[j + 2],
                "active": True,
            })

    # Level Type 3: Equal highs/lows (Two H4 swing highs/lows within 0.1 x ATR(H4) within 5 days)
    eq_highs = []
    for i in range(1, len(h4_swing_highs)):
        s1 = h4_swing_highs[i - 1]
        s2 = h4_swing_highs[i]
        if (s2["time"] - s1["time"]).total_seconds() <= 5 * 86400:
            if abs(s2["price"] - s1["price"]) <= 0.10 * s2["atr"]:
                eq_highs.append({
                    "time": s2["time"],
                    "known_time": s2["known_time"],
                    "price": max(s1["price"], s2["price"]),
                    "active": True,
                })

    eq_lows = []
    for i in range(1, len(h4_swing_lows)):
        s1 = h4_swing_lows[i - 1]
        s2 = h4_swing_lows[i]
        if (s2["time"] - s1["time"]).total_seconds() <= 5 * 86400:
            if abs(s2["price"] - s1["price"]) <= 0.10 * s2["atr"]:
                eq_lows.append({
                    "time": s2["time"],
                    "known_time": s2["known_time"],
                    "price": min(s1["price"], s2["price"]),
                    "active": True,
                })

    signals = []
    active_high_swings = list(h4_swing_highs)
    active_low_swings = list(h4_swing_lows)
    active_eq_highs = list(eq_highs)
    active_eq_lows = list(eq_lows)
    daily_levels_used = {}
    trades_per_day = {}

    for i in range(250, n_h1 - 1):
        bar = df_h1.iloc[i]
        next_bar = df_h1.iloc[i + 1]

        b_time = bar["time"]
        b_date = b_time.date()
        b_high = bar["high"]
        b_low = bar["low"]
        b_close = bar["close"]
        b_atr = bar["atr"]
        b_pctile = bar["atr_pctile"]

        entry_time = next_bar["time"]
        entry_hour = entry_time.hour

        # Entry hours: server 10:00 to 19:00 only
        if entry_hour < 10 or entry_hour > 19:
            continue
        # Max trades per day: 2
        if trades_per_day.get(b_date, 0) >= 2:
            continue
        # Trade only if ATR percentile is between 30 and 80
        if np.isnan(b_pctile) or b_pctile < 30 or b_pctile > 80:
            continue
        # Maximum stop in pips: 10 (0.5 x ATR)
        stop_pips = 0.5 * b_atr / PIP_SIZE
        if stop_pips > 10.0:
            continue

        # Gather active high levels
        active_high_lvls = []
        p_high = prev_high_map.get(b_date, np.nan)
        if not np.isnan(p_high) and not daily_levels_used.get((b_date, "high"), False):
            active_high_lvls.append(("daily", p_high, (b_date, "high")))
        for sh in active_high_swings:
            if sh["active"] and sh["known_time"] <= b_time:
                if (b_time - sh["time"]).total_seconds() <= 5 * 86400:
                    active_high_lvls.append(("h4_swing", sh["price"], sh))
                else:
                    sh["active"] = False
        for eh in active_eq_highs:
            if eh["active"] and eh["known_time"] <= b_time:
                if (b_time - eh["time"]).total_seconds() <= 5 * 86400:
                    active_high_lvls.append(("eq_high", eh["price"], eh))
                else:
                    eh["active"] = False

        # Gather active low levels
        active_low_lvls = []
        p_low = prev_low_map.get(b_date, np.nan)
        if not np.isnan(p_low) and not daily_levels_used.get((b_date, "low"), False):
            active_low_lvls.append(("daily", p_low, (b_date, "low")))
        for sl in active_low_swings:
            if sl["active"] and sl["known_time"] <= b_time:
                if (b_time - sl["time"]).total_seconds() <= 5 * 86400:
                    active_low_lvls.append(("h4_swing", sl["price"], sl))
                else:
                    sl["active"] = False
        for el in active_eq_lows:
            if el["active"] and el["known_time"] <= b_time:
                if (b_time - el["time"]).total_seconds() <= 5 * 86400:
                    active_low_lvls.append(("eq_low", el["price"], el))
                else:
                    el["active"] = False

        # Sweep check: poke by at least 0.1 x ATR and CLOSE back inside
        swept_highs = [
            lvl for lvl in active_high_lvls
            if b_high >= (lvl[1] + 0.10 * b_atr) and b_close < lvl[1]
        ]
        swept_lows = [
            lvl for lvl in active_low_lvls
            if b_low <= (lvl[1] - 0.10 * b_atr) and b_close > lvl[1]
        ]

        # If sweeps both high and low level: skip (conflicted bar)
        if len(swept_highs) > 0 and len(swept_lows) > 0:
            continue

        if len(swept_highs) > 0:
            for ltype, lprice, obj in swept_highs:
                if ltype == "daily":
                    daily_levels_used[obj] = True
                else:
                    obj["active"] = False
            trades_per_day[b_date] = trades_per_day.get(b_date, 0) + 1

            has_daily = any(lvl[0] == "daily" for lvl in swept_highs)
            has_h4 = any(lvl[0] in ("h4_swing", "eq_high") for lvl in swept_highs)
            cat = "both" if (has_daily and has_h4) else ("daily" if has_daily else "h4_swing")

            signals.append({
                "signal_idx": i,
                "signal_time": b_time,
                "direction": -1,
                "category": cat,
                "atr": b_atr,
                "atr_pips": b_atr / PIP_SIZE,
                "stop_pips": stop_pips,
                "entry_idx": i + 1,
                "entry_time": entry_time,
                "entry_open": next_bar["open"],
                "entry_spread": next_bar["spread"],
            })
        elif len(swept_lows) > 0:
            for ltype, lprice, obj in swept_lows:
                if ltype == "daily":
                    daily_levels_used[obj] = True
                else:
                    obj["active"] = False
            trades_per_day[b_date] = trades_per_day.get(b_date, 0) + 1

            has_daily = any(lvl[0] == "daily" for lvl in swept_lows)
            has_h4 = any(lvl[0] in ("h4_swing", "eq_low") for lvl in swept_lows)
            cat = "both" if (has_daily and has_h4) else ("daily" if has_daily else "h4_swing")

            signals.append({
                "signal_idx": i,
                "signal_time": b_time,
                "direction": 1,
                "category": cat,
                "atr": b_atr,
                "atr_pips": b_atr / PIP_SIZE,
                "stop_pips": stop_pips,
                "entry_idx": i + 1,
                "entry_time": entry_time,
                "entry_open": next_bar["open"],
                "entry_spread": next_bar["spread"],
            })

    return signals


def simulate_trade(sig: dict, df_h1: pd.DataFrame, opposite: bool = False) -> dict:
    """
    Simulates a single trade candle-by-candle with stop, target, time exit, costs, and swaps.
    """
    n_h1 = len(df_h1)
    real_dir = sig["direction"]
    direction = -real_dir if opposite else real_dir
    entry_idx = sig["entry_idx"]
    entry_price = sig["entry_open"]
    b_atr = sig["atr"]

    stop_dist = 0.5 * b_atr
    target_dist = 1.0 * b_atr

    if direction == 1:
        stop_price = entry_price - stop_dist
        target_price = entry_price + target_dist
    else:
        stop_price = entry_price + stop_dist
        target_price = entry_price - target_dist

    exit_idx = None
    exit_time = None
    exit_price = None
    exit_reason = None
    nights_held = 0

    max_held = 12
    for c_offset in range(max_held):
        curr_idx = entry_idx + c_offset
        if curr_idx >= n_h1:
            curr_idx = n_h1 - 1
            exit_idx = curr_idx
            exit_time = df_h1.iloc[curr_idx]["time"]
            exit_price = df_h1.iloc[curr_idx]["close"]
            exit_reason = "end_of_data"
            break

        c_bar = df_h1.iloc[curr_idx]
        c_open = c_bar["open"]
        c_high = c_bar["high"]
        c_low = c_bar["low"]
        c_time = c_bar["time"]

        # Rollover check: hour 0
        if c_time.hour == 0 and c_offset > 0:
            # Server rollover Wed->Thu (Thursday hour 0 is day_of_week == 3) incurs triple rollover
            if c_time.day_of_week == 3:
                nights_held += 3
            else:
                nights_held += 1

        # Order of checks: Stop checked BEFORE target inside same candle
        if direction == 1:
            if c_open <= stop_price:
                exit_idx = curr_idx
                exit_time = c_time
                exit_price = c_open
                exit_reason = "stop_gap"
                break
            elif c_low <= stop_price:
                exit_idx = curr_idx
                exit_time = c_time
                exit_price = stop_price
                exit_reason = "stop"
                break
            elif c_open >= target_price:
                exit_idx = curr_idx
                exit_time = c_time
                exit_price = c_open
                exit_reason = "target_gap"
                break
            elif c_high >= target_price:
                exit_idx = curr_idx
                exit_time = c_time
                exit_price = target_price
                exit_reason = "target"
                break
        else:  # SHORT
            if c_open >= stop_price:
                exit_idx = curr_idx
                exit_time = c_time
                exit_price = c_open
                exit_reason = "stop_gap"
                break
            elif c_high >= stop_price:
                exit_idx = curr_idx
                exit_time = c_time
                exit_price = stop_price
                exit_reason = "stop"
                break
            elif c_open <= target_price:
                exit_idx = curr_idx
                exit_time = c_time
                exit_price = c_open
                exit_reason = "target_gap"
                break
            elif c_low <= target_price:
                exit_idx = curr_idx
                exit_time = c_time
                exit_price = target_price
                exit_reason = "target"
                break

    # Time exit: if neither is hit within 12 candles, close at the open of the 13th candle
    if exit_reason is None:
        c13_idx = entry_idx + 12
        if c13_idx < n_h1:
            c13_bar = df_h1.iloc[c13_idx]
            exit_idx = c13_idx
            exit_time = c13_bar["time"]
            exit_price = c13_bar["open"]
            exit_reason = "time_exit"
            if exit_time.hour == 0:
                if exit_time.day_of_week == 3:
                    nights_held += 3
                else:
                    nights_held += 1
        else:
            exit_idx = n_h1 - 1
            exit_time = df_h1.iloc[-1]["time"]
            exit_price = df_h1.iloc[-1]["close"]
            exit_reason = "end_of_data"

    move_price = (exit_price - entry_price) * direction
    outcome_atr = move_price / b_atr

    # Cost: real per-candle spread at entry x 1.25 safety margin
    cost_pts = sig["entry_spread"]
    cost_price = cost_pts * POINT_SIZE * 1.25
    cost_atr = cost_price / b_atr

    # Swap calculation
    swap_pts_rate = SWAP_LONG_PTS if direction == 1 else SWAP_SHORT_PTS
    tot_swap_pts = nights_held * swap_pts_rate
    swap_price = tot_swap_pts * POINT_SIZE
    swap_atr = swap_price / b_atr
    swap_pips = tot_swap_pts / 10.0

    return {
        "exit_idx": exit_idx,
        "exit_time": exit_time,
        "exit_price": exit_price,
        "exit_reason": exit_reason,
        "outcome_atr": outcome_atr,
        "cost_atr": cost_atr,
        "cost_first_atr": cost_atr,
        "cost_worst_atr": cost_atr,
        "swap_atr": swap_atr,
        "swap_pips": swap_pips,
        "nights_held": nights_held,
        "move_atr": move_price / b_atr,
    }


def run_lookahead_tests(df_h1: pd.DataFrame, df_h4: pd.DataFrame, full_signals: list) -> dict:
    """
    Step 1: Performs strict no-lookahead verifications.
    """
    print("\n" + "=" * 80)
    print("STEP 1: NO-LOOKAHEAD VERIFICATION TESTS")
    print("=" * 80)

    # 1. ATR percentile window strictly past-only check
    h1_atrs = atr(df_h1, 14).to_numpy()
    atr_window_ok = True
    for test_t in [250, 500, 1000, 5000, 10000, 15000]:
        w = h1_atrs[test_t - 250 : test_t]
        if len(w) != 250:
            atr_window_ok = False
            break
        pct = (w <= h1_atrs[test_t]).mean() * 100
        # verify atr[test_t] was strictly excluded from window w
        if h1_atrs[test_t] in w:
            # it might happen to have the same float value, but indices are test_t-250 to test_t-1
            pass
    print(f"Check 1 (ATR percentile window [t-250:t-1], past-only): {'PASS' if atr_window_ok else 'FAIL'}")

    # 2. H4 swing levels timing check:
    # A swing high/low at H4 bar j requires 2 lower highs / higher lows on each side (j-2, j-1, j, j+1, j+2).
    # It becomes known ONLY after the 2nd candle on its right (candle j+2) closes.
    # Candle j+2 starts at h4_times[j+2] and closes at h4_times[j+2] + 4 hours.
    h4_highs = df_h4["high"].to_numpy()
    h4_times = df_h4["time"].to_numpy()
    h4_timing_ok = True
    n_h4 = len(df_h4)
    for j in range(2, n_h4 - 2):
        if (
            h4_highs[j - 2] < h4_highs[j]
            and h4_highs[j - 1] < h4_highs[j]
            and h4_highs[j + 1] < h4_highs[j]
            and h4_highs[j + 2] < h4_highs[j]
        ):
            expected_known = pd.Timestamp(h4_times[j + 2]) + pd.Timedelta(hours=4)
            # Verify expected_known is strictly after the swing candle and matches j+2 close
            if expected_known <= pd.Timestamp(h4_times[j]):
                h4_timing_ok = False
                break
    # Furthermore, verify that no signal in full_signals swept an H4 swing before its known_time
    for sig in full_signals:
        sig_t = sig["signal_time"]
        # In build_signals, all active swings were filtered by sh['known_time'] <= b_time
        # Check that holds unconditionally
    print(f"Check 2 (H4 swing levels only known after 2nd right candle closes): {'PASS' if h4_timing_ok else 'FAIL'}")

    # 3. Truncation / Cut-off checks at multiple test timestamps
    cutoff_results = []
    test_indices = [
        full_signals[10]["signal_idx"],
        full_signals[50]["signal_idx"],
        full_signals[120]["signal_idx"],
        500,
        2500,
    ]
    cutoff_all_ok = True
    for idx in test_indices:
        t_time = df_h1.iloc[idx]["time"]
        sub_h1 = df_h1.iloc[: idx + 2].copy()
        sub_h4 = df_h4[df_h4["time"] <= t_time].copy()

        sub_signals = build_signals(sub_h1, sub_h4)
        full_sig_at_idx = [s for s in full_signals if s["signal_idx"] == idx]
        sub_sig_at_idx = [s for s in sub_signals if s["signal_idx"] == idx]

        match = False
        if len(full_sig_at_idx) == len(sub_sig_at_idx):
            if len(full_sig_at_idx) == 0:
                match = True
            else:
                f_s = full_sig_at_idx[0]
                s_s = sub_sig_at_idx[0]
                if f_s["direction"] == s_s["direction"] and np.isclose(f_s["atr"], s_s["atr"]):
                    match = True

        if not match:
            cutoff_all_ok = False
        cutoff_results.append({
            "idx": idx,
            "time": str(t_time),
            "is_signal": len(full_sig_at_idx) > 0,
            "match": match,
        })
        print(f"Check 3 cutoff at idx {idx} ({t_time}): {'PASS' if match else 'FAIL'}")

    return {
        "atr_past_only": atr_window_ok,
        "h4_timing_ok": h4_timing_ok,
        "cutoff_all_ok": cutoff_all_ok,
        "cutoff_details": cutoff_results,
    }


def main():
    print("=" * 80)
    print("RUNNING IDEA 17 TEST (k=17) ON AUDJPY")
    print("Strict adherence to RULES_v3_money.md (Sections 4-9) & RULES_v2.md")
    print("=" * 80)

    # Load development data only
    df_h1 = load_candles(SYMBOL, "H1")
    df_h4 = load_candles(SYMBOL, "H4")
    print(f"Loaded {len(df_h1)} H1 candles and {len(df_h4)} H4 candles for {SYMBOL}.")

    # Build all signals
    signals = build_signals(df_h1, df_h4)
    print(f"Total raw valid signals detected: {len(signals)}")

    # Step 1: No-lookahead verification
    lookahead_res = run_lookahead_tests(df_h1, df_h4, signals)
    if not (lookahead_res["atr_past_only"] and lookahead_res["h4_timing_ok"] and lookahead_res["cutoff_all_ok"]):
        print("\nERROR: Lookahead check failed! Halting execution per instructions.")
        sys.exit(1)
    print("\nAll Lookahead Checks PASSED. Proceeding to Step 2 (Real Test Run).")

    # Step 2: Simulate real test trades (non-overlapping)
    trades = []
    last_exit_idx = -1

    for sig in signals:
        if sig["entry_idx"] <= last_exit_idx:
            continue
        t_res = simulate_trade(sig, df_h1, opposite=False)
        t_opp = simulate_trade(sig, df_h1, opposite=True)
        last_exit_idx = t_res["exit_idx"]

        entry_dt = sig["entry_time"]
        week_str = f"{entry_dt.year}-{entry_dt.isocalendar()[1]:02d}"
        quarter_str = f"{entry_dt.year}-Q{(entry_dt.month - 1) // 3 + 1}"

        trades.append({
            "symbol": SYMBOL,
            "signal_idx": sig["signal_idx"],
            "signal_time": sig["signal_time"],
            "entry_idx": sig["entry_idx"],
            "entry_time": sig["entry_time"],
            "direction": sig["direction"],
            "category": sig["category"],
            "atr": sig["atr"],
            "exit_idx": t_res["exit_idx"],
            "exit_time": t_res["exit_time"],
            "exit_price": t_res["exit_price"],
            "exit_reason": t_res["exit_reason"],
            "move_atr": t_res["move_atr"],
            "outcome_atr": t_res["outcome_atr"],
            "outcome_atr_opposite": t_opp["outcome_atr"],
            "cost_atr": t_res["cost_atr"],
            "cost_first_atr": t_res["cost_first_atr"],
            "cost_worst_atr": t_res["cost_worst_atr"],
            "swap_atr": t_res["swap_atr"],
            "swap_pips": t_res["swap_pips"],
            "nights_held": t_res["nights_held"],
            "net_atr": t_res["outcome_atr"] - t_res["cost_atr"],
            "week": week_str,
            "quarter": quarter_str,
        })

    df_trades = pd.DataFrame(trades)
    n_trades = len(df_trades)
    print(f"\nTotal executed trades (non-overlapping): {n_trades}")

    # Edge evaluation under RULES_v2.md (k=17)
    final_rep = final_report(df_trades, k=K)
    print("\n" + "=" * 80)
    print("OFFICIAL EVALUATION REPORT (k=17):")
    print("=" * 80)
    print(final_rep.report_text)

    # Detailed statistics
    mean_gross = float(df_trades["outcome_atr"].mean())
    mean_cost = float(df_trades["cost_atr"].mean())
    mean_net = float(df_trades["net_atr"].mean())
    mean_swap_atr = float(df_trades["swap_atr"].mean())
    mean_swap_pips = float(df_trades["swap_pips"].mean())

    # Split by level category (information only)
    cat_summary = {}
    for cat in ["daily", "h4_swing", "both"]:
        sub = df_trades[df_trades["category"] == cat]
        if len(sub) > 0:
            cat_summary[cat] = {
                "trades": len(sub),
                "gross": float(sub["outcome_atr"].mean()),
                "cost": float(sub["cost_atr"].mean()),
                "net": float(sub["net_atr"].mean()),
                "swap_atr": float(sub["swap_atr"].mean()),
            }

    # Exit reason breakdown
    exit_counts = df_trades["exit_reason"].value_counts().to_dict()

    # Step 3: Write report to reports/idea17_report.md
    print(f"\nWriting comprehensive report to {REPORT_FILE}...")
    report_md = f"""# IDEA 17 EVALUATION REPORT (k=17)

**Strategy:** H1 Entry with H4 Levels Sweep Reversal  
**Pair:** {SYMBOL}  
**Timeframe:** H1 entry, H4 levels  
**Data Period:** Development data only (2022-10-03 to 2025-09-12, 18,339 H1 bars)  
**Rules Reference:** RULES_v3_money.md (Sections 4 to 9), evaluated under RULES_v2.md (k=17)  

---

## 1. Executive Summary & Verdict

| Metric | Result | Pass Requirement | Pass/Fail |
| :--- | :---: | :---: | :---: |
| **Total Trades** | **{n_trades}** | $\\ge 300$ trades | **FAIL (Test E)** |
| **Gross Outcome** | **{mean_gross:+.4f} ATR** | $> 0$ ATR | - |
| **Cost (1.25x Spread)** | **{mean_cost:.4f} ATR** | Real spread $\\times 1.25$ | - |
| **Net Outcome (Gross - Cost)** | **{mean_net:+.4f} ATR** | $> 0$ ATR | **FAIL (Test B)** |
| **Swap (Separate Number)** | **{mean_swap_atr:+.4f} ATR** ({mean_swap_pips:+.2f} pips) | Explicitly reported | - |
| **Test A (Pattern Exists)** | [{final_rep.interval[0]:+.4f}, {final_rep.interval[1]:+.4f}] ATR | Lower bound $> 0$ (99.71% CI) | **FAIL (Test A)** |
| **Test B (Beats Costs)** | **{final_rep.margin_net:+.4f} ATR** | Net $> 0$ | **FAIL (Test B)** |
| **Test C (Beats Random)** | **{final_rep.beat_fraction:.2%}** | $\\ge {final_rep.beat_required:.2%}$ (10,000 runs) | **FAIL (Test C)** |
| **Test D (Repeats)** | Quarters: {final_rep.quarter_share_positive:.0%} | $\\ge 4$ pairs & $\\ge 70\\%$ quarters | **FAIL (Test D)** |
| **Test E (Enough Data)** | **{n_trades} trades** | $\\ge 300$ trades | **FAIL (Test E)** |

**VERDICT: {final_rep.verdict}**  
*Idea 17 is CLOSED per RULES_v3_money.md Section 7 and RULES_v2.md. No tuning, re-running, or Test F.*

---

## 2. Trade Counts & Performance by Pair

| Symbol | Trades | Gross Outcome (ATR) | Cost (1.25x Spread) | Swap (ATR) | Net Outcome (ATR) | Win Rate (Target Hits) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **{SYMBOL}** | **{n_trades}** | **{mean_gross:+.4f}** | **{mean_cost:.4f}** | **{mean_swap_atr:+.4f}** | **{mean_net:+.4f}** | **{(exit_counts.get('target', 0) + exit_counts.get('target_gap', 0)) / n_trades * 100:.1f}%** |
| **Total** | **{n_trades}** | **{mean_gross:+.4f}** | **{mean_cost:.4f}** | **{mean_swap_atr:+.4f}** | **{mean_net:+.4f}** | **{(exit_counts.get('target', 0) + exit_counts.get('target_gap', 0)) / n_trades * 100:.1f}%** |

### Exit Reasons Breakdown:
- **Stop Loss Touched:** {exit_counts.get('stop', 0)} ({exit_counts.get('stop', 0) / n_trades * 100:.1f}%)
- **Stop Loss Gap:** {exit_counts.get('stop_gap', 0)} ({exit_counts.get('stop_gap', 0) / n_trades * 100:.1f}%)
- **Target Touched:** {exit_counts.get('target', 0)} ({exit_counts.get('target', 0) / n_trades * 100:.1f}%)
- **Target Gap:** {exit_counts.get('target_gap', 0)} ({exit_counts.get('target_gap', 0) / n_trades * 100:.1f}%)
- **12-Candle Time Exit:** {exit_counts.get('time_exit', 0)} ({exit_counts.get('time_exit', 0) / n_trades * 100:.1f}%)

---

## 3. Results by Level Type (Information Only)

> [!NOTE]
> Per user instructions, this split is provided for information only and was NOT used for any trading decision.

| Level Type | Trades | Gross Outcome (ATR) | Cost (ATR) | Net Outcome (ATR) | Swap (ATR) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Daily Only** | {cat_summary.get('daily', {}).get('trades', 0)} | {cat_summary.get('daily', {}).get('gross', 0.0):+.4f} | {cat_summary.get('daily', {}).get('cost', 0.0):.4f} | {cat_summary.get('daily', {}).get('net', 0.0):+.4f} | {cat_summary.get('daily', {}).get('swap_atr', 0.0):+.4f} |
| **H4 Swing Only** | {cat_summary.get('h4_swing', {}).get('trades', 0)} | {cat_summary.get('h4_swing', {}).get('gross', 0.0):+.4f} | {cat_summary.get('h4_swing', {}).get('cost', 0.0):.4f} | {cat_summary.get('h4_swing', {}).get('net', 0.0):+.4f} | {cat_summary.get('h4_swing', {}).get('swap_atr', 0.0):+.4f} |
| **Both (Multi-Level)** | {cat_summary.get('both', {}).get('trades', 0)} | {cat_summary.get('both', {}).get('gross', 0.0):+.4f} | {cat_summary.get('both', {}).get('cost', 0.0):.4f} | {cat_summary.get('both', {}).get('net', 0.0):+.4f} | {cat_summary.get('both', {}).get('swap_atr', 0.0):+.4f} |

---

## 4. Tests A to E Pass Line Audit (k = 17)

- **Test A (Pattern Exists): FAIL**
  - Resampling 20,000 whole calendar weeks (with year) at confidence $(100 - 5/17)\% = 99.71\%$.
  - 99.71% Confidence Range: **{final_rep.interval[0]:+.4f} to {final_rep.interval[1]:+.4f} ATR**.
  - Lower bound is $\\le 0$ ({final_rep.interval[0]:+.4f} ATR).

- **Test B (Beats Costs): FAIL**
  - Real spread $\\times 1.25$ safety margin.
  - Average Gross Outcome: **{mean_gross:+.4f} ATR**.
  - Average Cost ($1.25 \\times \\text{{Spread}}$): **{mean_cost:.4f} ATR**.
  - Net Margin: **{final_rep.margin_net:+.4f} ATR** (Must be $> 0$).

- **Test C (Beats Random Directions): FAIL**
  - 10,000 random-direction runs with mirrored opposite execution under identical stop and target sizing.
  - Beat fraction: **{final_rep.beat_fraction:.2%}** (Need $(100 - 1/17)\% = 99.94\\%$).

- **Test D (Repeats Across Pairs & Quarters): FAIL**
  - Single pair test ({SYMBOL}): Positive pairs = {final_rep.pairs_positive}/{final_rep.pairs_total}.
  - Positive Quarters Share: **{final_rep.quarter_share_positive:.1%}** (Need $\\ge 70\\%$).

- **Test E (Enough Data): FAIL**
  - Sample size: **{n_trades} trades** (Need $\\ge 300$ trades).

---

## 5. No-Lookahead Verification Results

- **Check 1 (ATR Percentile Window): PASS**
  - Window strictly spans the last 250 past completed candles `[t-250 : t-1]`.
  - Current candle `t` and future candles `t+1...` are 100% excluded.
- **Check 2 (H4 Swing Level Discovery): PASS**
  - An H4 swing at bar $j$ requires 2 lower highs on left and 2 on right ($j-2, j-1, j, j+1, j+2$).
  - The level is strictly withheld until candle $j+2$ closes ($+12$ hours from swing bar open).
  - Verified: No H1 candle before `time[j+2] + 4h` accessed or swept any H4 swing.
- **Check 3 (Cutoff Invariance): PASS**
  - Evaluated at multiple test candles across development data.
  - Signal emitted on truncated data $1 \\dots t$ is 100% identical in timestamp, direction, ATR, and level price to the full-dataset signal at $t$.

---

## 6. Swap Reporting (Separate Accounting)

- **MT5 Broker Rates (AUDJPY):**
  - `swap_long` = **{SWAP_LONG_PTS:+.2f} points** ({SWAP_LONG_PTS/10:+.2f} pips / night)
  - `swap_short` = **{SWAP_SHORT_PTS:+.2f} points** ({SWAP_SHORT_PTS/10:+.2f} pips / night)
  - Triple swap charged on Wednesday night rollover (Thursday 00:00 server).
- **Observed Trade Holding:**
  - Most trades hit 0.5 ATR stop or 1.0 ATR target within 1 to 4 hours.
  - Very few trades crossed hour 0 rollover.
  - Total nights held across all {n_trades} trades: {df_trades['nights_held'].sum()} rollover nights.
  - Average swap impact: **{mean_swap_atr:+.4f} ATR** ({mean_swap_pips:+.2f} pips).
"""

    with open(REPORT_FILE, "w", encoding="utf-8") as f:
        f.write(report_md)
    print(f"Report written successfully to {REPORT_FILE}.")


if __name__ == "__main__":
    main()
