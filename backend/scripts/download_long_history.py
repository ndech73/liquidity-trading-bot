"""
download_long_history.py
------------------------
Downloads the longest available historical price data for D1, H4, and H1
for Group A (16 pairs) and Group B (12 pairs) via MT5 RPyC bridge.

Saves data to backend/data_files/long_history/ with standard format:
  <PAIR>_<TF>.csv
Group A:
  <PAIR>_<TF>_pre2022.csv (time < 2022-10-03 00:00:00)
Group B:
  <PAIR>_<TF>_dev.csv (time < 2025-09-14 00:00:00)
  <PAIR>_<TF>_holdout.csv (2025-09-14 00:00:00 <= time < 2026-09-14 00:00:00)
  Logged via app.data.loader._log_holdout_access without inspecting contents.
"""

import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
import pandas as pd
import rpyc

# Paths
BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from app.data.downloader import rates_to_candles, CANDLE_COLUMNS
from app.data.loader import _log_holdout_access

OUTPUT_DIR = BACKEND_DIR / "data_files" / "long_history"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
DATA_DIR = BACKEND_DIR / "data_files"

GROUP_A = [
    "EURUSD", "GBPUSD", "USDCHF", "USDCAD", "NZDUSD", "EURJPY",
    "AUDUSD", "USDJPY", "EURGBP", "AUDJPY", "GBPAUD", "EURAUD",
    "EURNZD", "AUDCAD", "AUDNZD", "EURCHF"
]

GROUP_B = [
    "GBPJPY", "CADJPY", "NZDJPY", "EURCAD", "GBPCAD", "GBPCHF",
    "GBPNZD", "AUDCHF", "CADCHF", "NZDCAD", "NZDCHF", "CHFJPY"
]

END_DATE = datetime(2026, 9, 14, 0, 0, 0, tzinfo=timezone.utc)
PRE2022_CUTOFF = pd.Timestamp("2022-10-03 00:00:00")
HOLDOUT_START = pd.Timestamp("2025-09-14 00:00:00")
HOLDOUT_END = pd.Timestamp("2026-09-14 00:00:00")


def connect_mt5(host="127.0.0.1", port=18812):
    conn = rpyc.classic.connect(host, port)
    conn._config["sync_request_timeout"] = 300
    mt5 = conn.modules.MetaTrader5
    if not mt5.initialize():
        raise RuntimeError(f"Could not connect to MT5: {mt5.last_error()}")
    return conn, mt5


def download_series(mt5, conn, symbol: str, tf_name: str, tf_attr: str, chunk_days: int, start_date: datetime):
    tf_constant = getattr(mt5, tf_attr)
    chunk_start = start_date
    pieces = []

    while chunk_start < END_DATE:
        chunk_end = min(chunk_start + timedelta(days=chunk_days), END_DATE)
        r_start = rpyc.classic.deliver(conn, chunk_start)
        r_end = rpyc.classic.deliver(conn, chunk_end)

        rates = None
        for attempt in range(3):
            try:
                rates = mt5.copy_rates_range(symbol, tf_constant, r_start, r_end)
                if rates is not None and len(rates) > 0:
                    break
            except Exception as e:
                print(f"    Warning: copy_rates_range attempt {attempt+1} failed: {e}")
            time.sleep(1.0)

        if rates is not None and len(rates) > 0:
            obtained = rpyc.classic.obtain(rates)
            pieces.append(pd.DataFrame(obtained))

        chunk_start = chunk_end

    if not pieces:
        return None

    raw_df = pd.concat(pieces, ignore_index=True)
    df = rates_to_candles(raw_df)
    # Filter up to END_DATE inclusive of 2026-09-14 00:00:00 bar
    df = df[df["time"] <= pd.Timestamp("2026-09-14 00:00:00")].reset_index(drop=True)
    return df


def main():
    print("Connecting to MT5 bridge...")
    conn, mt5 = connect_mt5()
    print("MT5 connected successfully with 300s sync timeout.")

    all_pairs = [(sym, "A") for sym in GROUP_A] + [(sym, "B") for sym in GROUP_B]

    # Verify all symbols exist
    print("Checking symbol availability...")
    for symbol, group in all_pairs:
        if not mt5.symbol_select(symbol, True):
            print(f"ERROR: Symbol {symbol} not recognized by MT5!")
            mt5.shutdown()
            conn.close()
            sys.exit(1)
    print(f"All {len(all_pairs)} symbols exist on broker.")

    results = []
    gap_records = []

    for idx, (symbol, group) in enumerate(all_pairs, 1):
        print(f"\n[{idx}/{len(all_pairs)}] Processing {symbol} (Group {group})...")

        # 1. Download or load D1 first to establish the symbol's inception date
        d1_path = OUTPUT_DIR / f"{symbol}_D1.csv"
        t0 = time.time()
        if d1_path.exists():
            df_d1 = pd.read_csv(d1_path, parse_dates=["time"])
            print(f"  D1: (cached) {len(df_d1)} bars from {df_d1['time'].iloc[0].date()} to {df_d1['time'].iloc[-1].date()}")
        else:
            df_d1 = download_series(mt5, conn, symbol, "D1", "TIMEFRAME_D1", 1825, datetime(1990, 1, 1, tzinfo=timezone.utc))
            if df_d1 is None or len(df_d1) == 0:
                print(f"ERROR: No D1 data returned for {symbol}!")
                sys.exit(1)
            df_d1.to_csv(d1_path, index=False)
            print(f"  D1: {len(df_d1)} bars from {df_d1['time'].iloc[0].date()} to {df_d1['time'].iloc[-1].date()} in {time.time()-t0:.1f}s")

        d1_start = df_d1["time"].iloc[0].to_pydatetime().replace(tzinfo=timezone.utc)
        h4_start = d1_start
        h1_start = max(d1_start, datetime(2005, 1, 1, tzinfo=timezone.utc))

        tf_configs = [
            ("D1", df_d1),
            ("H4", None),
            ("H1", None),
        ]

        for tf_name, existing_df in tf_configs:
            main_path = OUTPUT_DIR / f"{symbol}_{tf_name}.csv"
            t_tf = time.time()

            if existing_df is not None:
                df = existing_df
            elif main_path.exists():
                df = pd.read_csv(main_path, parse_dates=["time"])
                print(f"  {tf_name}: (cached) {len(df)} bars from {df['time'].iloc[0]} to {df['time'].iloc[-1]}")
            else:
                if tf_name == "H4":
                    chunk_days = 1095
                    start_date = h4_start
                    tf_attr = "TIMEFRAME_H4"
                elif tf_name == "H1":
                    chunk_days = 365
                    start_date = h1_start
                    tf_attr = "TIMEFRAME_H1"

                df = download_series(mt5, conn, symbol, tf_name, tf_attr, chunk_days, start_date)
                if df is None or len(df) == 0:
                    print(f"ERROR: No data returned for {symbol} {tf_name}!")
                    sys.exit(1)
                df.to_csv(main_path, index=False)
                print(f"  {tf_name}: {len(df)} bars from {df['time'].iloc[0]} to {df['time'].iloc[-1]} in {time.time()-t_tf:.1f}s")

            # Check history length >= 5 years
            t_start = df["time"].iloc[0]
            t_end = df["time"].iloc[-1]
            span_years = (t_end - t_start).days / 365.25
            if span_years < 5.0:
                print(f"ERROR: {symbol} {tf_name} has only {span_years:.1f} years history (< 5 years)!")
                sys.exit(1)

            # Splits
            if group == "A":
                pre_path = OUTPUT_DIR / f"{symbol}_{tf_name}_pre2022.csv"
                if not pre_path.exists():
                    pre2022_df = df[df["time"] < PRE2022_CUTOFF].reset_index(drop=True)
                    pre2022_df.to_csv(pre_path, index=False)
            elif group == "B":
                dev_path = OUTPUT_DIR / f"{symbol}_{tf_name}_dev.csv"
                if not dev_path.exists():
                    dev_df = df[df["time"] < HOLDOUT_START].reset_index(drop=True)
                    dev_df.to_csv(dev_path, index=False)

                holdout_path = OUTPUT_DIR / f"{symbol}_{tf_name}_holdout.csv"
                if not holdout_path.exists():
                    holdout_df = df[(df["time"] >= HOLDOUT_START) & (df["time"] < HOLDOUT_END)].reset_index(drop=True)
                    holdout_df.to_csv(holdout_path, index=False)
                    _log_holdout_access(symbol, tf_name, DATA_DIR)

            # Sanity checks on the full series
            dt = df["time"].diff()
            gap_mask = dt > pd.Timedelta(days=4)
            gap_count = gap_mask.sum()
            if gap_count > 0:
                gap_indices = df.index[gap_mask].tolist()
                for g_idx in gap_indices:
                    prev_time = df["time"].iloc[g_idx - 1]
                    curr_time = df["time"].iloc[g_idx]
                    gap_days = (curr_time - prev_time).total_seconds() / 86400.0
                    gap_records.append({
                        "pair": symbol,
                        "timeframe": tf_name,
                        "gap_start": str(prev_time),
                        "gap_end": str(curr_time),
                        "gap_days": round(gap_days, 1),
                    })

            duplicates = df["time"].duplicated().sum()
            spread_has_na = df["spread"].isna().any()
            spread_all_zero = (df["spread"] == 0).all()
            clean = (duplicates == 0) and (not spread_has_na) and (not spread_all_zero)

            results.append({
                "pair": symbol,
                "group": group,
                "timeframe": tf_name,
                "start_date": t_start.strftime("%Y-%m-%d %H:%M:%S" if tf_name != "D1" else "%Y-%m-%d"),
                "end_date": t_end.strftime("%Y-%m-%d %H:%M:%S" if tf_name != "D1" else "%Y-%m-%d"),
                "row_count": len(df),
                "gaps_gt_4d": gap_count,
                "duplicates": duplicates,
                "spread_valid": not spread_has_na and not spread_all_zero,
                "clean": clean,
            })

    try:
        mt5.shutdown()
        conn.close()
    except Exception:
        pass
    print("\nMT5 connection closed.")

    # Save summary checks and gap records
    res_df = pd.DataFrame(results)
    summary_path = OUTPUT_DIR / "download_sanity_summary.csv"
    res_df.to_csv(summary_path, index=False)
    print(f"\nAll downloads completed successfully. Summary saved to {summary_path}")

    if gap_records:
        gaps_df = pd.DataFrame(gap_records)
        gaps_path = OUTPUT_DIR / "detected_gaps.csv"
        gaps_df.to_csv(gaps_path, index=False)
        print(f"Detected {len(gap_records)} gaps > 4 days across all series. Saved to {gaps_path}")
    else:
        print("No gaps > 4 days detected across any series.")


if __name__ == "__main__":
    main()
