"""
run_volatility_check.py

Two claims, both written down in RULES_v9_volatility_filter.md BEFORE running:

CLAIM 1 (can we forecast volatility?)
  The daily ATR percentile known at the start of the day is linked to how far
  price travels between 10:00 and 21:45 that day (high minus low, in pips).

CLAIM 2 (does a volatility filter help the 15/20 plan?)
  On random entries with stop 15 / target 20, trades taken when the percentile
  is inside 30-80 do better, on average, than trades taken outside it.

Development data only (before 2025-09-14). The hold-out is never read.

Run from the backend folder:
    python scripts/run_volatility_check.py
    python scripts/run_volatility_check.py EURUSD
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from app.evaluation.trade_manager import PIP, Bars, TradeRules, simulate_trade  # noqa: E402
from app.evaluation.volatility import (  # noqa: E402
    atr_sma,
    mean_diff_range,
    past_only_percentile,
    spearman,
    spearman_ci,
)

# ---- frozen numbers (same as RULES_v9_volatility_filter.md) -----------------
DATA_DIR = BACKEND / "data_files"
DEV_END = pd.Timestamp("2025-09-14")   # hold-out starts here, never read
ATR_PERIOD = 14                        # days
PCT_WINDOW = 250                       # past days used for the percentile
BAND_LOW = 30
BAND_HIGH = 80
ENTRY_FIRST_HOUR = 10
ENTRY_LAST_HOUR = 16
FORCE_CLOSE_HOUR = 22
STOP_PIPS = 15
TARGET_PIPS = 20
LOT = 0.01
SEED = 42
MIN_RHO = 0.20
MIN_WINDOW_BARS = 40                   # of 48 M15 candles between 10:00 and 21:45
MIN_DAYS_PER_YEAR = 100
MIN_TRADES_PER_GROUP = 100
# -----------------------------------------------------------------------------


def find_col(df, names):
    lower = {c.lower(): c for c in df.columns}
    for name in names:
        if name in lower:
            return lower[name]
    raise KeyError(f"None of {names} found. Columns are: {list(df.columns)}")


def load_frame(pair):
    df = pd.read_csv(DATA_DIR / f"{pair}_M15.csv")
    time_col = next(c for c in df.columns if "time" in c.lower() or "date" in c.lower())
    out = pd.DataFrame({
        "time": pd.to_datetime(df[time_col]),
        "open": df[find_col(df, ["open", "o"])].astype(float),
        "high": df[find_col(df, ["high", "h"])].astype(float),
        "low": df[find_col(df, ["low", "l"])].astype(float),
        "close": df[find_col(df, ["close", "c"])].astype(float),
        "spread": df[find_col(df, ["spread"])].astype(float) / 10.0,  # points -> pips
    })
    out = out.sort_values("time")
    out = out[out["time"] < DEV_END].reset_index(drop=True)
    out["hour"] = out["time"].dt.hour
    out["year"] = out["time"].dt.year
    out["day"] = (out["time"].dt.normalize() - pd.Timestamp("1970-01-01")).dt.days
    return out


def to_bars(f):
    return Bars(
        open=f["open"].to_numpy(), high=f["high"].to_numpy(),
        low=f["low"].to_numpy(), close=f["close"].to_numpy(),
        spread=f["spread"].to_numpy(), hour=f["hour"].to_numpy(),
        day=f["day"].to_numpy(),
    )


def daily_table(f):
    """One row per day: the volatility percentile known at the START of the day,
    and how far price travelled between 10:00 and 21:45."""
    g = f.groupby("day")
    d = pd.DataFrame({
        "high": g["high"].max(),
        "low": g["low"].min(),
        "close": g["close"].last(),
        "year": g["year"].first(),
    })
    atr_pips = atr_sma(d["high"], d["low"], d["close"], ATR_PERIOD) / PIP
    # shift(1): the value for a day uses candles up to the END OF THE PREVIOUS day only
    d["atr_known"] = pd.Series(atr_pips, index=d.index).shift(1)
    d["pct"] = past_only_percentile(d["atr_known"].to_numpy(), PCT_WINDOW)

    win = f[(f["hour"] >= ENTRY_FIRST_HOUR) & (f["hour"] < FORCE_CLOSE_HOUR)]
    gw = win.groupby("day")
    d["window_range"] = (gw["high"].max() - gw["low"].min()) / PIP
    d["window_bars"] = gw.size()
    return d


def pick_entries(bars, seed):
    """One random entry candle and one random direction per day."""
    rng = np.random.default_rng(seed)
    eligible = np.where((bars.hour >= ENTRY_FIRST_HOUR) & (bars.hour <= ENTRY_LAST_HOUR))[0]
    days = bars.day[eligible]
    entries = []
    for day in np.unique(days):
        idx = eligible[days == day]
        i = int(rng.choice(idx))
        direction = "buy" if rng.random() < 0.5 else "sell"
        entries.append((i, direction))
    return entries


def claim1(d):
    ok = d.dropna(subset=["pct", "window_range"])
    ok = ok[ok["window_bars"] >= MIN_WINDOW_BARS]
    x = ok["pct"].to_numpy()
    y = ok["window_range"].to_numpy()
    rho = spearman(x, y)
    low, high = spearman_ci(x, y)
    years = {int(yr): spearman(g["pct"], g["window_range"])
             for yr, g in ok.groupby("year") if len(g) >= MIN_DAYS_PER_YEAR}

    print(f"\nCLAIM 1: does the volatility percentile forecast the day's travel?  ({len(ok)} days)")
    print(f"  rank correlation = {rho:+.3f}   95% range [{low:+.3f}, {high:+.3f}]")
    for yr, v in years.items():
        print(f"  year {yr}: {v:+.3f}")
    print(f"  average travel by percentile group (pips between 10:00 and 21:45):")
    edges = [0, 20, 40, 60, 80, 100.0001]
    labels = ["0-20", "20-40", "40-60", "60-80", "80-100"]
    group = pd.cut(ok["pct"], bins=edges, labels=labels, right=False)
    for lab in labels:
        sel = ok.loc[group == lab, "window_range"]
        if len(sel):
            print(f"    {lab:>7}: {sel.mean():6.1f} pips   ({len(sel)} days)")

    passed = rho >= MIN_RHO and low > 0 and len(years) > 0 and all(v > 0 for v in years.values())
    print(f"  pass line: rho >= {MIN_RHO}, 95% range above 0, positive in every year with "
          f">= {MIN_DAYS_PER_YEAR} days")
    print(f"  RESULT: {'PASS' if passed else 'FAIL'}")
    return passed


def claim2(f, d):
    bars = to_bars(f)
    entries = pick_entries(bars, SEED)
    rules = TradeRules(stop_pips=STOP_PIPS, target_pips=TARGET_PIPS,
                       lot=LOT, force_close_hour=FORCE_CLOSE_HOUR)  # breakeven off
    pct, dollars, reasons, spreads = [], [], [], []
    for i, direction in entries:
        p = d["pct"].get(int(bars.day[i]), np.nan)
        if np.isnan(p):
            continue
        r = simulate_trade(bars, i, direction, rules)
        pct.append(p)
        dollars.append(r.dollars)
        reasons.append(r.reason)
        spreads.append(bars.spread[i])
    pct = np.array(pct)
    dollars = np.array(dollars)
    reasons = np.array(reasons)
    spreads = np.array(spreads)

    inside = (pct >= BAND_LOW) & (pct <= BAND_HIGH)
    print(f"\nCLAIM 2: does trading only at percentile {BAND_LOW}-{BAND_HIGH} help the "
          f"{STOP_PIPS}/{TARGET_PIPS} plan?  ({len(dollars)} random trades)")
    print(f"  {'group':<14}{'trades':>7}{'avg $':>9}{'+/-':>8}{'avg spread':>12}   "
          f"{'target':>6}{'stop':>6}{'time':>6}")

    def row(name, mask):
        if mask.sum() < 2:
            print(f"  {name:<14}{int(mask.sum()):>7}   (too few)")
            return
        x = dollars[mask]
        two_se = 2 * x.std(ddof=1) / np.sqrt(len(x))
        share = {k: 100 * np.mean(reasons[mask] == k) for k in ("target", "stop", "time")}
        print(f"  {name:<14}{len(x):>7}{x.mean():+9.3f}{two_se:8.3f}{spreads[mask].mean():11.2f}p   "
              f"{share['target']:5.0f}%{share['stop']:5.0f}%{share['time']:5.0f}%")

    row("all", np.ones(len(dollars), dtype=bool))
    row(f"inside {BAND_LOW}-{BAND_HIGH}", inside)
    row("outside", ~inside)
    print("  by percentile group:")
    edges = [0, 20, 40, 60, 80, 100.0001]
    labels = ["0-20", "20-40", "40-60", "60-80", "80-100"]
    which = np.digitize(pct, edges[1:-1])
    for k, lab in enumerate(labels):
        row(f"  {lab}", which == k)

    if inside.sum() < MIN_TRADES_PER_GROUP or (~inside).sum() < MIN_TRADES_PER_GROUP:
        print(f"  RESULT: FAIL (inconclusive, fewer than {MIN_TRADES_PER_GROUP} trades in a group)")
        return False
    diff, low, high = mean_diff_range(dollars[inside], dollars[~inside])
    print(f"  inside minus outside = {diff:+.3f} $/trade   95% range [{low:+.3f}, {high:+.3f}]")
    passed = low > 0
    print(f"  pass line: the 95% range of (inside minus outside) is above 0")
    print(f"  RESULT: {'PASS' if passed else 'FAIL'}")
    return passed


def run_pair(pair):
    print(f"\n==================== {pair} ====================")
    f = load_frame(pair)
    d = daily_table(f)
    p1 = claim1(d)
    p2 = claim2(f, d)
    return p1, p2


def main():
    pairs = sys.argv[1:] or ["EURUSD", "GBPUSD"]
    outcome = {pair: run_pair(pair) for pair in pairs}
    print("\n==================== SUMMARY ====================")
    for pair, (p1, p2) in outcome.items():
        print(f"{pair}: claim 1 {'PASS' if p1 else 'FAIL'}, claim 2 {'PASS' if p2 else 'FAIL'}")
    print("\nHow to read this:")
    print("- Claim 1 PASS means volatility can be forecast from the past. That makes it a")
    print("  usable ingredient (for example to size stops), but it does not pick buy or sell.")
    print("- Claim 2 uses random-direction trades, so it cannot show profit by itself.")
    print("  It only shows whether the filter changes the average result of the 15/20 plan.")


if __name__ == "__main__":
    main()