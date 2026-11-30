"""
volatility.py

Small maths helpers for the volatility check.
Every function that says "past only" uses ONLY earlier values. The tests prove it.
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def true_range(high, low, close):
    """How far price travelled in each candle, including any gap from the
    previous close. The first candle has no previous close, so it is high-low."""
    high = np.asarray(high, dtype=float)
    low = np.asarray(low, dtype=float)
    close = np.asarray(close, dtype=float)
    prev_close = np.r_[np.nan, close[:-1]]
    a = high - low
    b = np.abs(high - prev_close)
    c = np.abs(low - prev_close)
    return np.fmax(np.fmax(a, b), c)  # fmax ignores the NaN in the first slot


def atr_sma(high, low, close, period=14):
    """Average true range = plain average of the last `period` true ranges.
    The first period-1 values are NaN (not enough history yet)."""
    tr = true_range(high, low, close)
    out = np.full(len(tr), np.nan)
    if len(tr) < period:
        return out
    csum = np.cumsum(np.insert(tr, 0, 0.0))
    out[period - 1:] = (csum[period:] - csum[:-period]) / period
    return out


def past_only_percentile(values, window):
    """For each position i: the share (0 to 100) of the previous `window` values
    that are below values[i]. Uses ONLY earlier values, never values[i] itself
    or anything after it. NaN until `window` earlier valid values exist."""
    v = np.asarray(values, dtype=float)
    out = np.full(len(v), np.nan)
    for i in range(window, len(v)):
        if np.isnan(v[i]):
            continue
        past = v[i - window:i]
        if np.isnan(past).any():
            continue
        out[i] = 100.0 * np.mean(past < v[i])
    return out


def spearman(x, y):
    """Rank correlation: +1 means they always rise together, 0 means no link,
    -1 means one rises when the other falls."""
    rx = pd.Series(np.asarray(x, dtype=float)).rank(method="average").to_numpy()
    ry = pd.Series(np.asarray(y, dtype=float)).rank(method="average").to_numpy()
    return float(np.corrcoef(rx, ry)[0, 1])


def spearman_ci(x, y, n_boot=2000, seed=1):
    """95% range for the Spearman value, by re-drawing the pairs at random."""
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    n = len(x)
    rng = np.random.default_rng(seed)
    draws = rng.integers(0, n, size=(n_boot, n))
    vals = [spearman(x[idx], y[idx]) for idx in draws]
    low, high = np.nanpercentile(vals, [2.5, 97.5])
    return float(low), float(high)


def mean_diff_range(a, b):
    """mean(a) - mean(b) with a 95% range (1.96 standard errors, Welch)."""
    a = np.asarray(a, dtype=float)
    b = np.asarray(b, dtype=float)
    diff = a.mean() - b.mean()
    se = np.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b))
    return float(diff), float(diff - 1.96 * se), float(diff + 1.96 * se)