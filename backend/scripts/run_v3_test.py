"""
run_v3_test.py
--------------
Main evaluation script for RULES_v3.md (Idea 13: Daily Compression Breakout).

THIS SCRIPT RUNS ONCE ON DEVELOPMENT DATA ONLY (D1CLEAN).
NEVER RUNS ON THE HOLD-OUT DATA (confirm_final_test=True is forbidden).
"""

from pathlib import Path
import json
import sys
import pandas as pd
import numpy as np

# Add backend directory to sys.path if not already present
BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.data.loader import load_candles
from app.market_analyzer.volatility import atr
from app.breakout_v3.signals import build_signals
from app.breakout_v3.simulator import simulate_pair
from app.breakout_v3.stats import evaluate_v3, format_v3_report

# Constants as specified in RULES_v3.md
K = 13
PAIRS = ["EURUSD", "GBPUSD", "USDCHF", "USDCAD", "NZDUSD", "EURJPY"]
STOP_ATR = 2.0
ATR_PERIOD = 14
DEFAULT_ENTRY_RANGE = 20
DEFAULT_EXIT_RANGE = 10
DEFAULT_SQUEEZE_CUTOFF = 0.20
SQUEEZE_HISTORY = 252
HOLDOUT_LOG = BACKEND_DIR / "data_files" / "holdout_access.log"
COST_FILE = BACKEND_DIR / "data_files" / "cost_table_v3.json"
SWAP_FILE = BACKEND_DIR / "data_files" / "swap_table_v3.json"
REPORT_FILE = BACKEND_DIR / "v3_report.txt"


def count_holdout_log_lines() -> int:
    """Returns number of lines in holdout_access.log, or 0 if missing."""
    if not HOLDOUT_LOG.exists():
        return 0
    with open(HOLDOUT_LOG, "r") as f:
        return sum(1 for _ in f)


def run_simulation_pipeline(
    candles_dict: dict[str, pd.DataFrame],
    atr_dict: dict[str, pd.Series],
    cost_data: dict,
    swap_data: dict,
    entry_range: int = DEFAULT_ENTRY_RANGE,
    exit_range: int = DEFAULT_EXIT_RANGE,
    squeeze_cutoff: float = DEFAULT_SQUEEZE_CUTOFF,
) -> pd.DataFrame:
    """Runs signals and simulation across all pairs for given parameters."""
    all_trades = []
    for sym in PAIRS:
        candles = candles_dict[sym]
        atr_vals = atr_dict[sym]

        signals = build_signals(
            candles,
            entry_range=entry_range,
            squeeze_history=SQUEEZE_HISTORY,
            squeeze_cutoff=squeeze_cutoff,
        )

        cost_pts = float(cost_data["pairs"][sym]["median_spread_points"])
        swap_long_pts = float(swap_data["pairs"][sym]["swap_long"])
        swap_short_pts = float(swap_data["pairs"][sym]["swap_short"])
        rollover_day = str(swap_data["pairs"][sym]["swap_rollover3days_name"])

        df_trades = simulate_pair(
            symbol=sym,
            candles=candles,
            signals=signals,
            atr_values=atr_vals,
            cost_points=cost_pts,
            swap_long_points=swap_long_pts,
            swap_short_points=swap_short_pts,
            rollover3_weekday_name=rollover_day,
            exit_range=exit_range,
            stop_atr=STOP_ATR,
        )
        if len(df_trades) > 0:
            all_trades.append(df_trades)

    if all_trades:
        return pd.concat(all_trades, ignore_index=True)
    return pd.DataFrame()


def main():
    output_lines = []

    def out(line: str = ""):
        print(line)
        output_lines.append(line)

    out("================================================================================")
    out("RULES_v3.md - IDEA 13: DAILY COMPRESSION BREAKOUT (FINAL RUN)")
    out("================================================================================")

    # Initial holdout log check
    initial_log_lines = count_holdout_log_lines()

    # Load cost and swap tables
    if not COST_FILE.exists():
        out(f"FATAL: Missing cost file {COST_FILE}")
        sys.exit(1)
    if not SWAP_FILE.exists():
        out(f"FATAL: Missing swap file {SWAP_FILE}")
        sys.exit(1)

    with open(COST_FILE, "r") as f:
        cost_data = json.load(f)
    with open(SWAP_FILE, "r") as f:
        swap_data = json.load(f)

    # Load cleaned candles for all pairs (defaults only: development data)
    candles_dict = {}
    atr_dict = {}
    last_dates = {}

    for sym in PAIRS:
        candles = load_candles(sym, "D1CLEAN")
        candles_dict[sym] = candles
        atr_dict[sym] = atr(candles, ATR_PERIOD)
        last_dates[sym] = candles["time"].max()

    # 1. Main Run
    trades = run_simulation_pipeline(
        candles_dict=candles_dict,
        atr_dict=atr_dict,
        cost_data=cost_data,
        swap_data=swap_data,
        entry_range=DEFAULT_ENTRY_RANGE,
        exit_range=DEFAULT_EXIT_RANGE,
        squeeze_cutoff=DEFAULT_SQUEEZE_CUTOFF,
    )

    # 2. Six Neighbour Runs (Test G)
    neighbour_configs = [
        ("Breakout range 10 days", 10, DEFAULT_EXIT_RANGE, DEFAULT_SQUEEZE_CUTOFF),
        ("Breakout range 30 days", 30, DEFAULT_EXIT_RANGE, DEFAULT_SQUEEZE_CUTOFF),
        ("Exit range 5 days", DEFAULT_ENTRY_RANGE, 5, DEFAULT_SQUEEZE_CUTOFF),
        ("Exit range 15 days", DEFAULT_ENTRY_RANGE, 15, DEFAULT_SQUEEZE_CUTOFF),
        ("Squeeze cut-off 10%", DEFAULT_ENTRY_RANGE, DEFAULT_EXIT_RANGE, 0.10),
        ("Squeeze cut-off 30%", DEFAULT_ENTRY_RANGE, DEFAULT_EXIT_RANGE, 0.30),
    ]

    neighbour_means = []
    neighbour_details = []
    for name, er, xr, sq in neighbour_configs:
        neigh_trades = run_simulation_pipeline(
            candles_dict=candles_dict,
            atr_dict=atr_dict,
            cost_data=cost_data,
            swap_data=swap_data,
            entry_range=er,
            exit_range=xr,
            squeeze_cutoff=sq,
        )
        if len(neigh_trades) > 0:
            m = float(neigh_trades["outcome_atr"].mean())
        else:
            m = 0.0
        neighbour_means.append(m)
        neighbour_details.append((name, len(neigh_trades), m))

    # 3. Validity Checks (RULES_v3.md section 8)
    out("\n--- VALIDITY CHECKS (RULES_v3.md Section 8) ---")
    valid = True

    # Check (a): Last candle is before 2025-09-14
    cutoff_date = pd.Timestamp("2025-09-14")
    latest_candle = max(last_dates.values())
    candle_check = latest_candle < cutoff_date
    out(f"Last development candle < 2025-09-14: {'PASS' if candle_check else 'FAIL'} (latest: {latest_candle})")
    if not candle_check:
        valid = False

    # Check (b): Hold-out log line count is unchanged
    current_log_lines = count_holdout_log_lines()
    log_check = (current_log_lines == initial_log_lines)
    out(f"Hold-out log line count unchanged: {'PASS' if log_check else 'FAIL'} (lines: {current_log_lines})")
    if not log_check:
        valid = False

    # Check (c): All six pairs have trades
    pairs_with_trades = set(trades["symbol"].unique()) if len(trades) > 0 else set()
    pairs_check = all(sym in pairs_with_trades for sym in PAIRS)
    out(f"All six pairs have trades: {'PASS' if pairs_check else 'FAIL'} ({len(pairs_with_trades)}/6)")
    if not pairs_check:
        valid = False

    # Check (d): No two trades overlap per pair
    overlap_check = True
    for sym in PAIRS:
        sym_trades = trades[trades["symbol"] == sym].sort_values("entry_pos").reset_index(drop=True)
        for i in range(len(sym_trades) - 1):
            if sym_trades.loc[i + 1, "entry_pos"] <= sym_trades.loc[i, "exit_pos"]:
                overlap_check = False
                break
        if not overlap_check:
            break
    out(f"No two trades overlap on same pair: {'PASS' if overlap_check else 'FAIL'}")
    if not overlap_check:
        valid = False

    # Check (e): Every entry is day after signal
    if len(trades) > 0:
        entry_step_check = bool((trades["entry_pos"] == trades["signal_pos"] + 1).all())
    else:
        entry_step_check = False
    out(f"Every entry is day after its signal: {'PASS' if entry_step_check else 'FAIL'}")
    if not entry_step_check:
        valid = False

    if not valid:
        out("\nINVALID RUN: One or more validity checks failed. STOPPING.")
        with open(REPORT_FILE, "w") as f:
            f.write("\n".join(output_lines) + "\n")
        sys.exit(1)

    out("All validity checks: PASS")

    # 4. Statistics and Edge Evaluation
    rep = evaluate_v3(trades, neighbour_means=neighbour_means, k=K, seed=0)

    # 5. Output Per-Pair Summary Table
    out("\n--- PERFORMANCE BY PAIR ---")
    out(f"{'Symbol':<8} {'Trades':<8} {'Gross (ATR)':<14} {'Spread (ATR)':<14} {'Swap (ATR)':<14} {'Net (ATR)':<12}")
    out("-" * 72)
    for sym in PAIRS:
        df_p = trades[trades["symbol"] == sym]
        n_p = len(df_p)
        if n_p > 0:
            m_gross = float(df_p["outcome_atr"].mean())
            m_sp = float(df_p["cost_spread_atr"].mean())
            m_sw = float(df_p["cost_swap_atr"].mean())
            net_p = float(m_gross - 1.25 * m_sp - m_sw)
            out(f"{sym:<8} {n_p:<8} {m_gross:+12.4f}  {m_sp:12.4f}  {m_sw:12.4f}  {net_p:+10.4f}")
        else:
            out(f"{sym:<8} {0:<8} {'N/A':<14} {'N/A':<14} {'N/A':<14} {'N/A':<12}")
    out("-" * 72)
    out(f"{'Total':<8} {rep.n_trades:<8} {rep.mean_outcome:+12.4f}  {rep.mean_spread_cost:12.4f}  {rep.mean_swap_cost:12.4f}  {rep.net_b:+10.4f}")

    # 6. Exit Reasons Breakdown
    out("\n--- EXIT REASONS ---")
    reason_counts = trades["exit_reason"].value_counts().to_dict()
    for r in ["stop_loss", "channel_exit", "data_end", "gap_exit"]:
        cnt = reason_counts.get(r, 0)
        pct = (cnt / rep.n_trades * 100) if rep.n_trades > 0 else 0.0
        out(f"  {r:<14}: {cnt:4d} ({pct:5.1f}%)")

    # 7. Neighbour Runs Detail (Test G)
    out("\n--- TEST G NEIGHBOUR RUNS ---")
    for name, cnt, m in neighbour_details:
        status = "PASS" if m > 0 else "FAIL"
        out(f"  {name:<25}: {m:+.4f} ATR ({cnt} trades) -> {status}")

    # 8. Tests A through I Detail
    out("\n--- TESTS SUMMARY ---")
    out(rep.report_text)

    # 9. Test Log Row (for user to paste into RULES_v3.md)
    mark = lambda t: "PASS" if rep.passed[t] else "FAIL"
    today_str = pd.Timestamp.now().strftime("%Y-%m-%d")
    log_row = (
        f"| {today_str} | Daily Compression Breakout | {K} | "
        f"{mark('A')} | {mark('B')} | {mark('C')} | {mark('D')} | {mark('E')} | "
        f"{mark('G')} | {mark('H')} | {mark('I')} | - | {rep.verdict} |"
    )
    out("\n--- TEST LOG ROW (to paste into RULES_v3.md) ---")
    out(log_row)

    # 10. Save report to file
    with open(REPORT_FILE, "w") as f:
        f.write("\n".join(output_lines) + "\n")
    out(f"\nReport written to: {REPORT_FILE}")


if __name__ == "__main__":
    main()
