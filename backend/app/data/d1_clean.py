"""
d1_clean.py
-----------
Cleans daily (D1) data by merging anomalous weekend candles according to RULES_v3.md:
  - Sunday candle -> merged into the following Monday candle.
  - Saturday candle -> merged into the preceding Friday candle.
"""

from typing import Any, Dict, List, Tuple
import pandas as pd


def merge_weekend_candles(candles: pd.DataFrame) -> Tuple[pd.DataFrame, List[Dict[str, Any]]]:
    """
    Merges weekend candles into their adjacent trading day candle:
      - Sunday (day_of_week=6) into the following Monday (day_of_week=0).
      - Saturday (day_of_week=5) into the preceding Friday (day_of_week=4).

    Returns:
      (clean_candles, merges)
    """
    if candles.empty:
        return candles.copy(), []

    df = candles.sort_values("time").reset_index(drop=True).copy()
    merges: List[Dict[str, Any]] = []
    dropped_indices = set()
    n = len(df)

    for i in range(n):
        dow = df.loc[i, "time"].day_of_week

        if dow == 5:  # Saturday -> merge into previous Friday
            if i - 1 < 0 or df.loc[i - 1, "time"].day_of_week != 4:
                prev_str = df.loc[i - 1, "time"].strftime("%Y-%m-%d %a") if i - 1 >= 0 else "None"
                raise ValueError(
                    f"Saturday candle at {df.loc[i, 'time']} has no preceding Friday candle (found: {prev_str})"
                )

            fri_idx = i - 1
            # Friday gets: open = Friday open, high = max, low = min, close = Saturday close, vol = sum, spread = Friday spread, time = Friday time
            df.loc[fri_idx, "high"] = max(df.loc[fri_idx, "high"], df.loc[i, "high"])
            df.loc[fri_idx, "low"] = min(df.loc[fri_idx, "low"], df.loc[i, "low"])
            df.loc[fri_idx, "close"] = df.loc[i, "close"]
            df.loc[fri_idx, "volume"] = df.loc[fri_idx, "volume"] + df.loc[i, "volume"]

            dropped_indices.add(i)
            merges.append(
                {
                    "type": "saturday_into_friday",
                    "weekend_date": df.loc[i, "time"],
                    "merged_into_date": df.loc[fri_idx, "time"],
                }
            )

        elif dow == 6:  # Sunday -> merge into next Monday
            if i + 1 >= n or df.loc[i + 1, "time"].day_of_week != 0:
                next_str = df.loc[i + 1, "time"].strftime("%Y-%m-%d %a") if i + 1 < n else "None"
                raise ValueError(
                    f"Sunday candle at {df.loc[i, 'time']} has no following Monday candle (found: {next_str})"
                )

            mon_idx = i + 1
            # Monday gets: open = Sunday open, high = max, low = min, close = Monday close, vol = sum, spread = Monday spread, time = Monday time
            df.loc[mon_idx, "open"] = df.loc[i, "open"]
            df.loc[mon_idx, "high"] = max(df.loc[mon_idx, "high"], df.loc[i, "high"])
            df.loc[mon_idx, "low"] = min(df.loc[mon_idx, "low"], df.loc[i, "low"])
            df.loc[mon_idx, "volume"] = df.loc[mon_idx, "volume"] + df.loc[i, "volume"]

            dropped_indices.add(i)
            merges.append(
                {
                    "type": "sunday_into_monday",
                    "weekend_date": df.loc[i, "time"],
                    "merged_into_date": df.loc[mon_idx, "time"],
                }
            )

    clean_df = df.drop(index=list(dropped_indices)).sort_values("time").reset_index(drop=True)

    # Sanity check: Ensure no weekend candles remain
    remaining_weekends = int(clean_df["time"].dt.day_of_week.isin([5, 6]).sum())
    if remaining_weekends > 0:
        raise RuntimeError(f"Unexpected: {remaining_weekends} weekend candles remain after merge!")

    return clean_df, merges
