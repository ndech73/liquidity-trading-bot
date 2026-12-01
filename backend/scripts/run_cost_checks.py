"""Run Step 0 of RULES_v10 on EURUSD and GBPUSD, H1, main period only.

Run from the backend folder:
    python scripts/run_cost_checks.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.data.loader import validate_candles                           # noqa: E402
from app.evaluation.cost_checks import format_result, run_cost_checks  # noqa: E402

DATA_DIR = Path(__file__).resolve().parents[1] / "data_files" / "long_history"

MAIN_START = pd.Timestamp("2010-10-01")
MAIN_END = pd.Timestamp("2022-10-02 23:59:59")

# symbol: (pip size, spread in pips frozen in the rules file)
PAIRS = {
    "EURUSD": (0.0001, 0.8),
    "GBPUSD": (0.0001, 0.9),
}


def get_candles(symbol: str) -> pd.DataFrame:
    # Only the pre2022 file is used: it ends before 2022-10-03,
    # so it cannot contain confirmation or hold-out data.
    path = DATA_DIR / f"{symbol}_H1_pre2022.csv"
    if not path.exists():
        raise SystemExit(f"File not found: {path}")

    candles = pd.read_csv(path, parse_dates=["time"])
    validate_candles(candles)

    candles = candles[(candles["time"] >= MAIN_START) &
                      (candles["time"] <= MAIN_END)].reset_index(drop=True)

    if len(candles) < 1000:
        raise SystemExit(f"{symbol}: only {len(candles)} candles in the main period.")
    if candles["time"].max() > MAIN_END:
        raise SystemExit(f"{symbol}: data goes past the main period. Stopping.")
    return candles


def main() -> None:
    print(f"Main period: {MAIN_START.date()} to {MAIN_END.date()} "
          "(confirmation and hold-out untouched)\n")
    for symbol, (pip, spread) in PAIRS.items():
        candles = get_candles(symbol)
        closes = candles["close"].astype(float).tolist()

        print(f"First candle: {candles['time'].iloc[0]}   "
              f"Last candle: {candles['time'].iloc[-1]}   "
              f"Candles: {len(candles)}")
        print(format_result(run_cost_checks(symbol, closes, pip, spread)))

        # Information only. NOT used in the verdict (the rules freeze the spread).
        if "spread" in candles.columns:
            median_pips = candles["spread"].median() / 10.0   # 10 points = 1 pip
            print(f"Info: median spread stored in the file = {median_pips:.2f} pips "
                  f"(rules use {spread} pips)")
        print()


if __name__ == "__main__":
    main()