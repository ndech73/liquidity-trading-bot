"""
clean_d1.py
-----------
Creates SYMBOL_D1CLEAN.csv by merging weekend candles according to RULES_v3.md.
"""

import sys
from pathlib import Path
import pandas as pd

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))

from app.data.d1_clean import merge_weekend_candles
from app.data.downloader import DATA_DIR
from app.data.loader import HOLDOUT_START, load_candles, validate_candles

PAIRS = ["EURUSD", "GBPUSD", "USDCHF", "USDCAD", "NZDUSD", "EURJPY"]

EXPECTED_DEV_COUNTS = {
    "EURUSD": 4337,
    "GBPUSD": 4596,
    "USDCHF": 4077,
    "USDCAD": 4337,
    "NZDUSD": 4596,
    "EURJPY": 4596,
}


def main():
    print("=" * 70)
    print("CLEANING D1 DATA: MERGING WEEKEND CANDLES")
    print("=" * 70)

    for symbol in PAIRS:
        raw_path = DATA_DIR / f"{symbol}_D1.csv"
        raw_df = pd.read_csv(raw_path)
        raw_df["time"] = pd.to_datetime(raw_df["time"])

        clean_df, merges = merge_weekend_candles(raw_df)
        validate_candles(clean_df)

        clean_path = DATA_DIR / f"{symbol}_D1CLEAN.csv"
        clean_df.to_csv(clean_path, index=False)

        # Printing rules:
        # - Number of merged candles
        # - For merges dated < 2025-09-14: only the dates
        # - For merges dated >= 2025-09-14: ONLY the count
        print(f"\n{symbol}: {len(merges)} weekend candles merged.")

        dev_merges = [m for m in merges if m["weekend_date"] < HOLDOUT_START]
        holdout_merges = [m for m in merges if m["weekend_date"] >= HOLDOUT_START]

        print(f"  Development period (< 2025-09-14): {len(dev_merges)} merges")
        for m in dev_merges:
            w_str = m["weekend_date"].strftime("%Y-%m-%d (%a)")
            into_str = m["merged_into_date"].strftime("%Y-%m-%d (%a)")
            print(f"     - {m['type']}: {w_str} -> {into_str}")

        print(f"  Hold-out period (>= 2025-09-14): {len(holdout_merges)} merges (dates withheld)")

    print("\n" + "=" * 70)
    print("VERIFICATION VIA load_candles(symbol, 'D1CLEAN')")
    print("=" * 70)

    for symbol in PAIRS:
        candles = load_candles(symbol, "D1CLEAN")  # default = development data only
        weekend_count = int(candles["time"].dt.day_of_week.isin([5, 6]).sum())
        dev_count = len(candles)
        expected = EXPECTED_DEV_COUNTS[symbol]

        print(f"{symbol:8s}: {dev_count} development candles (expected: {expected}), weekend candles: {weekend_count}")

        if weekend_count != 0:
            print(f"ERROR: {symbol} has {weekend_count} remaining weekend candles!")
            sys.exit(1)

        if dev_count != expected:
            print(f"ERROR: {symbol} count mismatch! Got {dev_count}, expected {expected}")
            sys.exit(1)

    print("\nALL D1CLEAN FILES VERIFIED SUCCESSFULLY.")


if __name__ == "__main__":
    main()
