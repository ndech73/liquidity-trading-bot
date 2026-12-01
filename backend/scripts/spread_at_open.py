import sys
import pandas as pd

# Usage: python spread_at_open.py path/to/EURUSD_M15.csv
path = sys.argv[1]
df = pd.read_csv(path)

# Find the time column and the spread column by name
time_col = next(c for c in df.columns if "time" in c.lower() or "date" in c.lower())
spread_col = next(c for c in df.columns if "spread" in c.lower())

df[time_col] = pd.to_datetime(df[time_col])
df = df.sort_values(time_col).reset_index(drop=True)

# MT5 gives spread in points. 10 points = 1 pip for 5-digit pairs like EURUSD.
df["spread_pips"] = df[spread_col] / 10.0

# A "weekly open" is the first bar after a gap of more than 40 hours (the weekend)
gap = df[time_col].diff()
open_idx = df.index[gap > pd.Timedelta(hours=40)]

# Take the first 8 bars (8 x 15 minutes = 2 hours) after each weekly open
rows = []
for i in open_idx:
    chunk = df.iloc[i : i + 8].copy()
    chunk["bar_number"] = range(1, len(chunk) + 1)
    rows.append(chunk)
opening = pd.concat(rows)

summary = opening.groupby("bar_number")["spread_pips"].agg(
    typical="median", wide=lambda s: s.quantile(0.9), worst="max"
)
summary.index = [f"{(n - 1) * 15}-{n * 15} min" for n in summary.index]

print("Spread in pips during the first 2 hours after the weekly open")
print(summary.round(2))
print()
print("Normal spread for the rest of the data (median):",
      round(df["spread_pips"].median(), 2), "pips")
print("Weekly opens found:", len(open_idx))