"""
signals.py
----------
Generates entry signals for RULES_v3.md (Idea 13: Daily Compression Breakout).
"""

import numpy as np
import pandas as pd


def build_signals(
    candles: pd.DataFrame,
    entry_range: int = 20,
    squeeze_history: int = 252,
    squeeze_cutoff: float = 0.20,
) -> pd.DataFrame:
    """
    Computes compression breakout signals according to RULES_v3.md section 4.

    Returns a DataFrame with columns:
      - high_prev  : H(i), highest high of days i-N to i-1
      - low_prev   : L(i), lowest low of days i-N to i-1
      - squeeze    : S(i), (H(i) - L(i)) / close(i-1)
      - compressed : True when S(i) is in lowest squeeze_cutoff percentile of last squeeze_history days
      - signal     : +1 (Long), -1 (Short), 0 (Flat)
    """
    highs = candles["high"]
    lows = candles["low"]
    closes = candles["close"]

    # 1. H(i) and L(i) for days i-N to i-1 (day i not included)
    high_prev = highs.rolling(window=entry_range).max().shift(1)
    low_prev = lows.rolling(window=entry_range).min().shift(1)

    # 2. Squeeze S(i) = (H(i) - L(i)) / close(i-1)
    close_prev = closes.shift(1)
    squeeze = (high_prev - low_prev) / close_prev

    # 3. Compression: all squeeze_history values exist and percentile <= squeeze_cutoff
    # We require ALL squeeze_history values to be non-null (min_periods=squeeze_history)
    def calc_share(window: np.ndarray) -> float:
        # window has length squeeze_history
        target = window[-1]
        return float(np.mean(window <= target))

    share_le = squeeze.rolling(window=squeeze_history, min_periods=squeeze_history).apply(
        calc_share, raw=True
    )

    compressed = (share_le <= squeeze_cutoff) & share_le.notna()

    # 4. Signals:
    #    Long: close(i) > H(i) and compressed
    #    Short: close(i) < L(i) and compressed
    signals = np.zeros(len(candles), dtype=int)
    long_mask = (closes > high_prev) & compressed
    short_mask = (closes < low_prev) & compressed

    signals[long_mask.fillna(False)] = 1
    signals[short_mask.fillna(False)] = -1

    return pd.DataFrame(
        {
            "high_prev": high_prev,
            "low_prev": low_prev,
            "squeeze": squeeze,
            "compressed": compressed,
            "signal": signals,
        },
        index=candles.index,
    )
