"""
simulator.py
------------
Simulates trades for RULES_v3.md (Idea 13: Daily Compression Breakout).
"""

from typing import Any, Dict, List, Optional, Tuple
import numpy as np
import pandas as pd

from app.evaluation.outcomes import point_size
from backend.app.exit.live_exit import check_stop_loss_exit

WEEKDAY_NAME_TO_INT = {
    "monday": 0,
    "tuesday": 1,
    "wednesday": 2,
    "thursday": 3,
    "friday": 4,
    "saturday": 5,
    "sunday": 6,
}


def _walk_single_path(
    direction: int,
    entry_pos: int,
    entry_price: float,
    signal_atr: float,
    stop_atr: float,
    exit_range: int,
    opens: np.ndarray,
    highs: np.ndarray,
    lows: np.ndarray,
    closes: np.ndarray,
    times: np.ndarray,
) -> Tuple[int, float, str]:
    """
    Simulates forward path from entry_pos for a single direction:
      1. Data gap (> 4 days from previous candle): exit at open of j, exit_pos = j
      2. Stop FIRST: check_stop_loss_exit, exit_pos = j
      3. End of data: exit at close of j (last candle), exit_pos = j
      4. Channel exit: close beyond 10-day extreme, exit at open of j+1, exit_pos = j+1

    Returns:
      (exit_pos, exit_price, exit_reason)
    """
    n = len(opens)
    step_4d = np.timedelta64(4, "D")

    for j in range(entry_pos, n):
        # 1. Data gap (> 4 days from previous candle)
        if j > entry_pos:
            if times[j] - times[j - 1] > step_4d:
                return j, float(opens[j]), "gap_exit"

        # 2. Stop FIRST
        stop_dec = check_stop_loss_exit(
            direction=direction,
            entry_price=entry_price,
            current_high=float(highs[j]),
            current_low=float(lows[j]),
            current_atr=signal_atr,
            stop_loss_atr=stop_atr,
            current_open=float(opens[j]),
        )
        if stop_dec is not None and stop_dec.should_exit:
            return j, float(stop_dec.exit_price), "stop_loss"

        # 3. End of data
        if j == n - 1:
            return j, float(closes[j]), "data_end"

        # 4. Channel exit
        # Long: close[j] < lowest low of candles j-exit_range to j-1
        # Short: close[j] > highest high of candles j-exit_range to j-1
        chan_start = max(0, j - exit_range)
        if direction == 1:
            lowest_low = float(np.min(lows[chan_start:j]))
            if closes[j] < lowest_low:
                return j + 1, float(opens[j + 1]), "channel_exit"
        else:
            highest_high = float(np.max(highs[chan_start:j]))
            if closes[j] > highest_high:
                return j + 1, float(opens[j + 1]), "channel_exit"

    # Should not reach here because j == n-1 exits on data_end
    return n - 1, float(closes[-1]), "data_end"


def simulate_pair(
    symbol: str,
    candles: pd.DataFrame,
    signals: pd.DataFrame | pd.Series,
    atr_values: pd.Series,
    cost_points: float,
    swap_long_points: float,
    swap_short_points: float,
    rollover3_weekday_name: str,
    exit_range: int = 10,
    stop_atr: float = 2.0,
    part1_end: pd.Timestamp = pd.Timestamp("2022-10-01"),
    part1_cost_multiplier: float = 2.0,
) -> pd.DataFrame:
    """
    Simulates trades for one symbol according to RULES_v3.md sections 4 and 5.
    """
    if isinstance(signals, pd.DataFrame):
        sig_arr = signals["signal"].to_numpy(dtype=int)
    else:
        sig_arr = signals.to_numpy(dtype=int)

    atr_arr = atr_values.to_numpy(dtype=float)
    opens = candles["open"].to_numpy(dtype=float)
    highs = candles["high"].to_numpy(dtype=float)
    lows = candles["low"].to_numpy(dtype=float)
    closes = candles["close"].to_numpy(dtype=float)
    times = candles["time"].to_numpy()

    point = point_size(symbol)
    rollover_dow = WEEKDAY_NAME_TO_INT[rollover3_weekday_name.lower()]

    n = len(candles)
    rows: List[Dict[str, Any]] = []
    last_exit_pos = -1

    for i in np.flatnonzero(sig_arr != 0):
        # ATR at day i must be above 0
        signal_atr = float(atr_arr[i])
        if not (signal_atr > 0):
            continue

        # Overlap: a signal on day i is allowed only when i >= previous trade's exit_pos
        if i < last_exit_pos:
            continue

        entry_pos = i + 1
        if entry_pos >= n:
            continue

        direction = int(sig_arr[i])
        entry_price = float(opens[entry_pos])

        # 1. Real trade path
        exit_pos, exit_price, exit_reason = _walk_single_path(
            direction=direction,
            entry_pos=entry_pos,
            entry_price=entry_price,
            signal_atr=signal_atr,
            stop_atr=stop_atr,
            exit_range=exit_range,
            opens=opens,
            highs=highs,
            lows=lows,
            closes=closes,
            times=times,
        )

        # 2. Opposite trade path (mirrored, same signal day and entry candle)
        opp_exit_pos, opp_exit_price, _ = _walk_single_path(
            direction=-direction,
            entry_pos=entry_pos,
            entry_price=entry_price,
            signal_atr=signal_atr,
            stop_atr=stop_atr,
            exit_range=exit_range,
            opens=opens,
            highs=highs,
            lows=lows,
            closes=closes,
            times=times,
        )

        # Outcomes in ATR
        outcome_atr = float(direction * (exit_price - entry_price) / signal_atr)
        outcome_atr_opposite = float((-direction) * (opp_exit_price - entry_price) / signal_atr)

        entry_dt = pd.Timestamp(times[entry_pos])
        exit_dt = pd.Timestamp(times[exit_pos])

        # Part 1 vs Part 2
        is_part1 = entry_dt < part1_end
        part_str = "part1" if is_part1 else "part2"

        # Spread cost in ATR
        spread_multiplier = part1_cost_multiplier if is_part1 else 1.0
        cost_spread_atr = float((cost_points * point / signal_atr) * spread_multiplier)

        # Swap cost in ATR
        # Nights from entry date up to (not including) exit date, Monday-Friday only
        swap_points = swap_long_points if direction == 1 else swap_short_points
        d_entry = entry_dt.normalize()
        d_exit = exit_dt.normalize()

        total_swap_pts = 0.0
        if d_exit > d_entry:
            dates = pd.date_range(d_entry, d_exit - pd.Timedelta(days=1), freq="D")
            for d in dates:
                dow = d.day_of_week
                if dow < 5:  # Monday to Friday only
                    w = 3.0 if dow == rollover_dow else 1.0
                    total_swap_pts += w * max(0.0, -float(swap_points))

        cost_swap_atr = float(total_swap_pts * point / signal_atr)

        rows.append(
            {
                "symbol": symbol,
                "signal_pos": int(i),
                "entry_pos": int(entry_pos),
                "exit_pos": int(exit_pos),
                "entry_time": entry_dt,
                "exit_time": exit_dt,
                "direction": int(direction),
                "exit_reason": str(exit_reason),
                "bars_held": int(exit_pos - entry_pos),
                "outcome_atr": outcome_atr,
                "outcome_atr_opposite": outcome_atr_opposite,
                "cost_spread_atr": cost_spread_atr,
                "cost_swap_atr": cost_swap_atr,
                "part": part_str,
                "month": entry_dt.strftime("%Y-%m"),
                "year": int(entry_dt.year),
            }
        )

        last_exit_pos = exit_pos

    return pd.DataFrame(rows)
