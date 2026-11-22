# cost_budget.py
# Question: for each pair / timeframe / hold time, how big must the average
# move be (in ATR) just to pay the costs?
# Reads only spread + candle ranges. No returns, no outcomes, no hold-out.

import glob
import os
import numpy as np
import pandas as pd

# ---------- SETTINGS ----------
DATA_DIR = "data_files"
HOLDOUT_START = "2025-09-14"     # never read on or after this date
ATR_PERIOD = 14
BLACKOUT_HOURS = (0, 1)          # rollover hours, ignored for "calm" spread
MARGIN = 1.25                    # safety margin on costs (same as your tests)

# Edge you honestly believe an idea could have, in ATR. Set it by REASONING
# before running. 0.05 is about the biggest gross edge seen in your tests.
ASSUMED_EDGE_ATR = 0.05

# Swap per night, in POINTS, as (swap_long, swap_short). Fill these from MT5
# using get_swaps.py. Missing pairs are treated as zero swap (a warning prints).
SWAP_POINTS = {
    "EURUSD": (-7.7, 2.0),
    "GBPUSD": (-2.91, -1.15),
    "USDCHF": (5.01, -11.97),
    "USDCAD": (-1.17, -2.98),
    "NZDUSD": (-0.55, -1.4),
    "EURJPY": (4.57, -15.71),
}

# timeframe name, resample rule, hours per candle, hold lengths (in candles)
TIMEFRAMES = [
    ("M15", None, 0.25, [4, 16]),
    ("H1", "1h", 1.0, [6, 24]),
    ("H4", "4h", 4.0, [1, 6]),
    ("D1", "1D", 24.0, [1, 5]),
]

WORTH_IF_EDGE_OVER_COST = 2.0    # assumed edge must be at least 2x the cost
BORDERLINE_IF_OVER = 1.25
# ------------------------------


def point_size(symbol):
    return 0.001 if "JPY" in symbol.upper() else 0.00001


def load_m15(path):
    df = pd.read_csv(path)
    df.columns = [c.strip().lower() for c in df.columns]
    tcol = next(c for c in ("time", "date", "datetime") if c in df.columns)
    df["time"] = pd.to_datetime(df[tcol])
    df = df.sort_values("time")
    df = df[df["time"] < pd.Timestamp(HOLDOUT_START)]
    return df.reset_index(drop=True)


def to_timeframe(m15, rule):
    base = m15.set_index("time")[["open", "high", "low", "close"]]
    if rule is None:
        return base
    agg = {"open": "first", "high": "max", "low": "min", "close": "last"}
    return base.resample(rule).agg(agg).dropna()


def median_atr(ohlc):
    prev_close = ohlc["close"].shift()
    tr = pd.concat(
        [
            ohlc["high"] - ohlc["low"],
            (ohlc["high"] - prev_close).abs(),
            (ohlc["low"] - prev_close).abs(),
        ],
        axis=1,
    ).max(axis=1)
    return tr.rolling(ATR_PERIOD).mean().median()


def verdict(edge_over_cost):
    if edge_over_cost >= WORTH_IF_EDGE_OVER_COST:
        return "WORTH TESTING"
    if edge_over_cost >= BORDERLINE_IF_OVER:
        return "BORDERLINE"
    return "DROP"


def main():
    rows = []
    missing_swap = []

    for path in sorted(glob.glob(os.path.join(DATA_DIR, "*_M15.csv"))):
        symbol = os.path.basename(path).split("_")[0]
        m15 = load_m15(path)
        if "spread" not in m15.columns:
            print(f"skip {symbol}: no spread column")
            continue

        ps = point_size(symbol)
        calm = m15[~m15["time"].dt.hour.isin(BLACKOUT_HOURS)]
        spread_price = calm["spread"].median() * ps

        if symbol in SWAP_POINTS:
            swap_long, swap_short = SWAP_POINTS[symbol]
        else:
            swap_long, swap_short = 0.0, 0.0
            missing_swap.append(symbol)
        # use the worse side, so the estimate is cautious
        swap_price_night = max(0.0, -min(swap_long, swap_short)) * ps

        for tf, rule, hours, holds in TIMEFRAMES:
            atr = median_atr(to_timeframe(m15, rule))
            if not atr or np.isnan(atr):
                continue
            spread_ratio = spread_price / atr

            for n in holds:
                nights = (n * hours) / 24.0
                swap_ratio = swap_price_night * nights / atr
                cost = spread_ratio + swap_ratio
                required = MARGIN * cost
                rows.append(
                    {
                        "pair": symbol,
                        "tf": tf,
                        "hold": f"{n} candles",
                        "spread_atr": round(spread_ratio, 4),
                        "swap_atr": round(swap_ratio, 4),
                        "required_atr": round(required, 4),
                        "required_pips": round(required * atr / (ps * 10), 2),
                        "pct_of_hold_move": round(100 * required / np.sqrt(n), 1),
                        "verdict": verdict(ASSUMED_EDGE_ATR / cost),
                    }
                )

    if not rows:
        print(f"No *_M15.csv files found in {DATA_DIR}")
        return

    out = pd.DataFrame(rows)
    print(f"Assumed edge: {ASSUMED_EDGE_ATR} ATR   Margin: {MARGIN}x   "
          f"Data before {HOLDOUT_START}\n")
    print(out.to_string(index=False))

    print("\nMEDIAN REQUIRED EDGE ACROSS PAIRS (ATR of that timeframe)")
    summary = out.groupby(["tf", "hold"])["required_atr"].median().round(4)
    print(summary.to_string())

    print("\nVERDICT COUNTS")
    print(out.groupby(["tf", "hold"])["verdict"].value_counts().unstack(fill_value=0).to_string())

    if missing_swap:
        print("\nWARNING: no swap values for " + ", ".join(sorted(set(missing_swap))) +
              ". Swap was treated as 0, so long holds look cheaper than they are.")
    print("\nNote: a D1 trade entered right at midnight pays about 3x the calm spread.")


if __name__ == "__main__":
    main()
