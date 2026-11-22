"""
run_cost_screen.py
------------------
Comprehensive Cost Screen across all available pairs and timeframes.
STRICT RULE: NO outcome numbers of any kind (returns, win rates, forward moves, signals).
Costs, spreads, ATR volatility, and swap fees only.
Data strictly prior to 2025-09-14.
"""

import json
from pathlib import Path
import numpy as np
import pandas as pd

from app.evaluation.outcomes import point_size
from app.evaluation.resample import resample_m15
from app.market_analyzer.volatility import atr

DATA_DIR = Path(__file__).resolve().parents[1] / "data_files"
HOLDOUT_CUTOFF = pd.Timestamp("2025-09-14 00:00:00")

# Swap table from swap_table_v3.json plus MT5 readings for fresh pairs
SWAP_DATA = {
    "EURUSD": {"long": -7.70, "short": 2.00, "point": 1e-05},
    "GBPUSD": {"long": -2.91, "short": -1.15, "point": 1e-05},
    "USDCHF": {"long": 5.01, "short": -11.97, "point": 1e-05},
    "USDCAD": {"long": -1.17, "short": -2.98, "point": 1e-05},
    "NZDUSD": {"long": -0.55, "short": -1.40, "point": 1e-05},
    "EURJPY": {"long": 4.57, "short": -15.71, "point": 0.001},
    "AUDUSD": {"long": -1.35, "short": -0.90, "point": 1e-05},
    "USDJPY": {"long": 4.05, "short": -24.71, "point": 0.001},
    "EURGBP": {"long": -3.48, "short": 0.06, "point": 1e-05},
}


def main():
    print("=" * 90)
    print("STEP 1: INVENTORY OF ALL FILES ON DISK")
    print("=" * 90)

    csv_files = sorted(DATA_DIR.glob("*.csv"))
    inventory_records = []

    for f in csv_files:
        size_kb = f.stat().st_size / 1024.0
        # Read header and count rows
        df = pd.read_csv(f)
        row_count = len(df)
        first_date = str(df["time"].iloc[0])
        last_date = str(df["time"].iloc[-1])
        has_spread = "spread" in df.columns or "spread_first" in df.columns

        # Creation provenance
        if f.name.endswith("_M15.csv"):
            provenance = "MT5 direct export (scripts/start_mt5_bridge.sh -> app.data.downloader)"
        elif f.name.endswith("_D1CLEAN.csv"):
            provenance = "scripts/clean_d1.py (derived from MT5 D1 export, filtered Sunday bars)"
        elif f.name.endswith("_D1.csv"):
            provenance = "MT5 direct export (app.data.downloader)"
        elif f.name in ["AUDUSD_H1.csv", "USDJPY_H1.csv", "EURGBP_H1.csv"]:
            provenance = "MT5 export via Wine bridge listener (run_idea14_test.py)"
        else:
            provenance = "MT5 export"

        inventory_records.append({
            "filename": f.name,
            "path": str(f),
            "size_kb": size_kb,
            "row_count": row_count,
            "first_date": first_date[:19],
            "last_date": last_date[:19],
            "has_spread": has_spread,
            "provenance": provenance,
        })

    # Print Inventory Table
    print(f"{'Filename':<20} {'Size (KB)':<10} {'Rows':<8} {'First Date':<19} {'Last Date':<19} {'Spread':<7} {'Creation / Provenance'}")
    print("-" * 125)
    for r in inventory_records:
        print(f"{r['filename']:<20} {r['size_kb']:<10.1f} {r['row_count']:<8d} {r['first_date']:<19} {r['last_date']:<19} {str(r['has_spread']):<7} {r['provenance']}")

    print("\nNote on Derived Timeframes (H1 & H4):")
    print("  Complete H1 (4 x M15) and H4 (16 x M15) candles for EURUSD, GBPUSD, USDCHF, USDCAD, NZDUSD, EURJPY")
    print("  are dynamically generated on demand from the MT5 M15 exports using app.evaluation.resample.resample_m15.")
    print("  Every dataset analyzed was built directly from real broker MT5 data. Zero synthetic or simulated data.")

    # =========================================================================
    # STEP 2: COST TABLE
    # =========================================================================
    print("\n" + "=" * 90)
    print("STEP 2: COST TABLE (MEDIAN, MEAN, P90 SPREAD/ATR, MEDIAN POINTS, SWAP)")
    print("Cutoff for CHEAP: Median Spread/ATR <= 0.0300 AND 90th percentile <= 0.0600")
    print("Data strictly filtered before 2025-09-14 (hold-out lock)")
    print("=" * 90)

    cost_results = []
    cheap_series_hourly = {}

    # Define all combinations to screen
    # 1. M15 (6 pairs)
    # 2. H1 (6 resampled pairs + 3 MT5 pairs)
    # 3. H4 (6 resampled pairs)
    # 4. D1 (6 pairs from D1CLEAN)

    combos = []
    base_pairs = ["EURUSD", "GBPUSD", "USDCHF", "USDCAD", "NZDUSD", "EURJPY"]

    # M15
    for p in base_pairs:
        combos.append((p, "M15", DATA_DIR / f"{p}_M15.csv", "M15"))

    # H1 resampled
    for p in base_pairs:
        combos.append((p, "H1 (resampled)", DATA_DIR / f"{p}_M15.csv", "H1_resampled"))

    # H1 direct MT5
    for p in ["AUDUSD", "USDJPY", "EURGBP"]:
        combos.append((p, "H1 (MT5)", DATA_DIR / f"{p}_H1.csv", "H1_direct"))

    # H4 resampled
    for p in base_pairs:
        combos.append((p, "H4 (resampled)", DATA_DIR / f"{p}_M15.csv", "H4_resampled"))

    # D1 (clean)
    for p in base_pairs:
        combos.append((p, "D1", DATA_DIR / f"{p}_D1CLEAN.csv", "D1"))

    max_candle_time = pd.Timestamp.min

    for sym, tf_label, fpath, mode in combos:
        df_raw = pd.read_csv(fpath)
        df_raw["time"] = pd.to_datetime(df_raw["time"])

        # Filter before holdout cutoff
        df_raw = df_raw[df_raw["time"] < HOLDOUT_CUTOFF].copy().reset_index(drop=True)

        if mode == "M15":
            df = df_raw
            spread_col = df["spread"].to_numpy(dtype=float)
        elif mode == "H1_resampled":
            df, _ = resample_m15(df_raw, "H1")
            spread_col = df["spread_first"].to_numpy(dtype=float)
        elif mode == "H1_direct":
            df = df_raw
            spread_col = df["spread"].to_numpy(dtype=float)
        elif mode == "H4_resampled":
            df, _ = resample_m15(df_raw, "H4")
            spread_col = df["spread_first"].to_numpy(dtype=float)
        elif mode == "D1":
            df = df_raw
            spread_col = df["spread"].to_numpy(dtype=float)
        else:
            continue

        if len(df) == 0:
            continue

        if df["time"].max() > max_candle_time:
            max_candle_time = df["time"].max()

        pt = point_size(sym)
        atr_vals = atr(df, period=14).to_numpy(dtype=float)

        valid_mask = (atr_vals > 0) & (~np.isnan(atr_vals)) & (spread_col > 0)
        df_valid = df[valid_mask].copy()
        spread_valid = spread_col[valid_mask]
        atr_valid = atr_vals[valid_mask]

        spread_in_price = spread_valid * pt
        fee_in_atr = spread_in_price / atr_valid

        med_fee_atr = float(np.median(fee_in_atr))
        mean_fee_atr = float(np.mean(fee_in_atr))
        p90_fee_atr = float(np.percentile(fee_in_atr, 90))
        share_under_03 = float((fee_in_atr <= 0.03).mean() * 100)

        med_spread_pts = float(np.median(spread_valid))
        med_atr = float(np.median(atr_valid))

        # Swap for 1 night in ATR units
        swap_info = SWAP_DATA[sym]
        swap_long_pts = swap_info["long"]
        swap_short_pts = swap_info["short"]

        # Swap in ATR units (fee if negative, credit if positive)
        swap_long_atr = (swap_long_pts * pt) / med_atr
        swap_short_atr = (swap_short_pts * pt) / med_atr

        is_cheap = (med_fee_atr <= 0.0300) and (p90_fee_atr <= 0.0600)

        combo_name = f"{sym} {tf_label}"
        cost_results.append({
            "symbol": sym,
            "tf_label": tf_label,
            "combo_name": combo_name,
            "candles": len(df_valid),
            "med_spread_pts": med_spread_pts,
            "median_atr": med_atr,
            "med_fee_atr": med_fee_atr,
            "mean_fee_atr": mean_fee_atr,
            "p90_fee_atr": p90_fee_atr,
            "share_under_03": share_under_03,
            "swap_long_atr": swap_long_atr,
            "swap_short_atr": swap_short_atr,
            "is_cheap": is_cheap,
        })

        if is_cheap:
            df_valid["fee_atr"] = fee_in_atr
            df_valid["hour"] = df_valid["time"].dt.hour
            cheap_series_hourly[combo_name] = df_valid.groupby("hour")["fee_atr"].median().to_dict()

    # Print Cost Table
    print(f"{'Combo':<20} {'Candles':<8} {'Spread(pts)':<12} {'Med Spread/ATR':<15} {'Mean Spread/ATR':<16} {'P90 Spread/ATR':<15} {'% <= 0.03':<10} {'Swap Long':<11} {'Swap Short':<11} {'Status'}")
    print("-" * 130)
    for r in cost_results:
        st_str = "CHEAP" if r["is_cheap"] else "NOT CHEAP"
        print(f"{r['combo_name']:<20} {r['candles']:<8d} {r['med_spread_pts']:<12.1f} {r['med_fee_atr']:<15.4f} {r['mean_fee_atr']:<16.4f} {r['p90_fee_atr']:<15.4f} {r['share_under_03']:<10.1f}% {r['swap_long_atr']:<+11.4f} {r['swap_short_atr']:<+11.4f} {st_str}")

    # =========================================================================
    # STEP 3: COST BY HOUR OF DAY (FOR CHEAP COMBOS)
    # =========================================================================
    print("\n" + "=" * 90)
    print("STEP 3: HOURLY SPREAD/ATR BREAKDOWN FOR CHEAP COMBINATIONS (HOURS 00 TO 23)")
    print("Cutoff: median spread/ATR <= 0.0300. Hours > 0.0300 break the cutoff.")
    print("=" * 90)

    if not cheap_series_hourly:
        print("No combination qualified as CHEAP under the median <= 0.03 and p90 <= 0.06 rule.")
    else:
        for cname, hr_dict in cheap_series_hourly.items():
            print(f"\n--- {cname} ---")
            header_line = "Hour:   " + " ".join(f"{h:02d}" for h in range(24))
            print(header_line)
            val_line = "Median: " + " ".join(f"{hr_dict.get(h, np.nan)*1000:2.0f}m" for h in range(24))
            # print exact values
            print("Spread/ATR by hour:")
            breaking_hours = []
            for h in range(24):
                val = hr_dict.get(h, np.nan)
                breaks = val > 0.0300
                if breaks:
                    breaking_hours.append(h)
                flag = " [BREAKS > 0.03]" if breaks else ""
                print(f"  Hour {h:02d}: {val:.4f} ATR{flag}")
            print(f"Hours breaking <= 0.03 cutoff: {breaking_hours if breaking_hours else 'None'}")

    print("\n" + "=" * 90)
    print(f"Latest Candle Loaded: {max_candle_time} (Strictly before 2025-09-14)")
    print("=" * 90)


if __name__ == "__main__":
    main()
