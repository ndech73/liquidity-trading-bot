"""
run_v4_test.py
--------------
Official evaluation script for RULES_v4.md (Idea 14: H4 Trap with Fixed ATR Target, k=14).

Runs once on development data only.
Never accesses the hold-out data.
"""

from pathlib import Path
import sys
import numpy as np
import pandas as pd

BACKEND = Path(__file__).resolve().parent.parent
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app.data.loader import load_candles
from app.entry.entry_rules import generate_trap_signals
from app.evaluation.resample import resample_m15
from app.market_analyzer.volatility import atr
from app.trap_v4.simulator import simulate_pair
from app.trap_v4.stats import evaluate_v4

K = 14
LOOKBACK = 6
PAIRS = ["EURUSD", "GBPUSD", "USDCHF", "USDCAD", "NZDUSD", "EURJPY"]
TIMEFRAME = "H4"
STOP_ATR = 1.5
TARGET_ATR = 1.5
MAX_BARS = 6
MAX_COST_RATIO = 0.15
HOLDOUT_LOG = BACKEND / "data_files" / "holdout_access.log"
REPORT_FILE = BACKEND / "v4_report.txt"


def count_holdout_log_lines() -> int:
    if not HOLDOUT_LOG.exists():
        return 0
    with open(HOLDOUT_LOG, "r") as f:
        return sum(1 for _ in f)


def main():
    output_lines = []

    def out(line: str = ""):
        print(line)
        output_lines.append(line)

    out("================================================================================")
    out("RULES_v4.md - IDEA 14: H4 TRAP WITH FIXED 1.5 ATR TARGET (k=14)")
    out("================================================================================")

    initial_log_lines = count_holdout_log_lines()

    pair_trades = {}
    last_dates = {}

    for sym in PAIRS:
        raw_m15 = load_candles(sym, "M15")
        candles_h4, _ = resample_m15(raw_m15, TIMEFRAME)
        last_dates[sym] = candles_h4["time"].max()

        atr_vals = atr(candles_h4, period=14)
        signals = generate_trap_signals(
            candles_h4,
            symbol=sym,
            lookback=LOOKBACK,
            max_cost_ratio=MAX_COST_RATIO,
        )

        df_trades = simulate_pair(
            symbol=sym,
            candles_h4=candles_h4,
            signals=signals,
            atr_vals=atr_vals,
            stop_loss_atr=STOP_ATR,
            target_atr=TARGET_ATR,
            max_bars=MAX_BARS,
        )
        pair_trades[sym] = df_trades

    all_trades = pd.concat(list(pair_trades.values()), ignore_index=True)

    # Section 6 Validity Checks
    out("\n--- SECTION 6 VALIDITY CHECKS ---")
    valid = True

    cutoff = pd.Timestamp("2025-09-14")
    latest_candle = max(last_dates.values())
    check_date = latest_candle < cutoff
    out(f"Last candle < 2025-09-14            : {'PASS' if check_date else 'FAIL'} (Latest: {latest_candle})")
    if not check_date:
        valid = False

    current_log_lines = count_holdout_log_lines()
    check_log = (current_log_lines == initial_log_lines)
    out(f"holdout_access.log unchanged        : {'PASS' if check_log else 'FAIL'} ({initial_log_lines} -> {current_log_lines} lines)")
    if not check_log:
        valid = False

    pairs_with_trades = set(all_trades["symbol"].unique()) if len(all_trades) > 0 else set()
    check_pairs = all(sym in pairs_with_trades for sym in PAIRS)
    out(f"All 6 pairs have trades             : {'PASS' if check_pairs else 'FAIL'} ({len(pairs_with_trades)}/6)")
    if not check_pairs:
        valid = False

    overlap_ok = True
    for sym in PAIRS:
        df_p = pair_trades[sym].sort_values("entry_pos").reset_index(drop=True)
        for i in range(len(df_p) - 1):
            if df_p.loc[i + 1, "entry_pos"] <= df_p.loc[i, "exit_pos"]:
                overlap_ok = False
                break
        if not overlap_ok:
            break
    out(f"No overlapping trades per pair      : {'PASS' if overlap_ok else 'FAIL'}")
    if not overlap_ok:
        valid = False

    entry_step_ok = bool((all_trades["entry_pos"] == all_trades["signal_pos"] + 1).all()) if len(all_trades) > 0 else False
    out(f"Every entry_pos == signal_pos + 1   : {'PASS' if entry_step_ok else 'FAIL'}")
    if not entry_step_ok:
        valid = False

    if not valid:
        out("\nINVALID RUN: One or more validity checks failed. STOPPING.")
        with open(REPORT_FILE, "w") as f:
            f.write("\n".join(output_lines) + "\n")
        sys.exit(1)

    out("All Section 6 validity checks: PASS")

    # Evaluation
    rep = evaluate_v4(all_trades, k=K, seed=0)

    # Per-pair table
    out("\n--- PERFORMANCE BY PAIR ---")
    out(f"{'Pair':<8} {'Trades':<8} {'Gross (ATR)':<14} {'Cost (ATR)':<14} {'Net (1.25x)':<14} {'Win Rate':<10}")
    out("-" * 72)
    for sym in PAIRS:
        df_p = pair_trades[sym]
        n_p = len(df_p)
        if n_p > 0:
            m_gross = float(df_p["outcome_atr"].mean())
            m_cost = float(df_p["cost_first_atr"].mean())
            m_net = float(m_gross - 1.25 * m_cost)
            win_pct = float((df_p["outcome_atr"] > 0).mean() * 100)
            out(f"{sym:<8} {n_p:<8} {m_gross:+12.4f}  {m_cost:12.4f}  {m_net:+12.4f}  {win_pct:8.1f}%")
        else:
            out(f"{sym:<8} {0:<8} {'N/A':<14} {'N/A':<14} {'N/A':<14} {'N/A':<10}")
    out("-" * 72)
    win_all = float((all_trades["outcome_atr"] > 0).mean() * 100) if rep.n_trades > 0 else 0.0
    out(f"{'Total':<8} {rep.n_trades:<8} {rep.mean_outcome:+12.4f}  {rep.mean_cost_first:12.4f}  {rep.margin_net:+12.4f}  {win_all:8.1f}%")

    # Exit reasons breakdown
    out("\n--- EXIT REASONS BREAKDOWN ---")
    reasons = all_trades["exit_reason"].value_counts().to_dict()
    for r in ["stop_loss", "target_atr", "gap_exit", "time_limit"]:
        cnt = reasons.get(r, 0)
        pct = (cnt / rep.n_trades * 100) if rep.n_trades > 0 else 0.0
        df_r = all_trades[all_trades["exit_reason"] == r]
        avg_gross = float(df_r["outcome_atr"].mean()) if len(df_r) > 0 else 0.0
        out(f"  {r:<14}: {cnt:4d} ({pct:5.1f}%) | Mean Gross: {avg_gross:+.4f} ATR")

    both_count = int(all_trades["both_triggered_on_exit"].sum()) if len(all_trades) > 0 else 0
    out(f"\nTrades where stop and target both triggered on exit candle: {both_count} (stop-first applied)")

    # Official Report
    out("\n--- TESTS SUMMARY (k=14) ---")
    out(rep.report_text)

    # Test Log Row
    mark = lambda t: "PASS" if rep.passed[t] else "FAIL"
    today_str = pd.Timestamp.now().strftime("%Y-%m-%d")
    log_row = (
        f"| {today_str} | H4 Trap with Fixed 1.5 ATR Target | {K} | "
        f"{mark('A')} | {mark('B')} | {mark('C')} | {mark('D')} | {mark('E')} | - | {rep.verdict} |"
    )
    out("\n--- TEST LOG ROW (to paste into RULES_v4.md) ---")
    out(log_row)

    with open(REPORT_FILE, "w") as f:
        f.write("\n".join(output_lines) + "\n")
    out(f"\nReport written to: {REPORT_FILE}")


if __name__ == "__main__":
    main()
