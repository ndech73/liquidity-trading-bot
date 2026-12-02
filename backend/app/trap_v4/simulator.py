"""
simulator.py
------------
Simulates trades under RULES_v4.md on H4 timeframe:
  - Entry on H4 false-breakout trap signals.
  - Stop loss: 1.5 x ATR(14) checked FIRST.
  - Target: 1.5 x ATR(14) checked second (fill at target price, or open if gap).
  - Time limit: 6 H4 candles (24 hours).
  - Gaps exit at candle open.
  - Mirrored path for opposite direction (outcome_atr_opposite).
  - Spread cost: spread_first in ATR.
"""

from typing import Optional, Tuple
import numpy as np
import pandas as pd

from app.evaluation.outcomes import point_size
from backend.app.exit.live_exit import check_stop_loss_exit


def _simulate_single_path(
    direction: int,
    entry_pos: int,
    signal_atr: float,
    opens: np.ndarray,
    highs: np.ndarray,
    lows: np.ndarray,
    closes: np.ndarray,
    times: np.ndarray,
    max_bars: int = 6,
    stop_loss_atr: float = 1.5,
    target_atr: float = 1.5,
    step: np.timedelta64 = np.timedelta64(4, "h"),
) -> Optional[Tuple[int, float, str, int, bool]]:
    """
    Simulates one trade path from entry_pos.
    Returns: (exit_pos, exit_price, exit_reason, bars_held, both_triggered) or None if unfinished.
    """
    n = len(opens)
    entry_price = float(opens[entry_pos])

    target_price = (
        entry_price + target_atr * signal_atr
        if direction == 1
        else entry_price - target_atr * signal_atr
    )

    for bar_offset in range(max_bars + 1):
        curr = entry_pos + bar_offset
        if curr >= n:
            return None  # Data ended before exit

        bars_held = bar_offset

        # (a) Gap check: candle does not follow back-to-back
        if times[curr] - times[entry_pos] != bars_held * step:
            return (curr, float(opens[curr]), "gap_exit", bars_held, False)

        # (b) Stop FIRST check
        stop_decision = check_stop_loss_exit(
            direction=direction,
            entry_price=entry_price,
            current_high=float(highs[curr]),
            current_low=float(lows[curr]),
            current_atr=signal_atr,
            stop_loss_atr=stop_loss_atr,
        )
        if stop_decision is not None and stop_decision.should_exit:
            # If open was already past the stop, fill at the open
            if direction == 1:
                exit_price = min(float(stop_decision.exit_price), float(opens[curr]))
            else:
                exit_price = max(float(stop_decision.exit_price), float(opens[curr]))

            # Check if target condition was ALSO reached on this candle
            target_reached = (
                (float(highs[curr]) >= target_price)
                if direction == 1
                else (float(lows[curr]) <= target_price)
            )
            return (curr, exit_price, "stop_loss", bars_held, bool(target_reached))

        # (c) Target check
        if direction == 1:
            if float(opens[curr]) >= target_price:
                # Gapped open above target
                return (curr, float(opens[curr]), "target_atr", bars_held, False)
            elif float(highs[curr]) >= target_price:
                return (curr, float(target_price), "target_atr", bars_held, False)
        else:
            if float(opens[curr]) <= target_price:
                # Gapped open below target
                return (curr, float(opens[curr]), "target_atr", bars_held, False)
            elif float(lows[curr]) <= target_price:
                return (curr, float(target_price), "target_atr", bars_held, False)

        # (d) Time limit check
        if bars_held >= max_bars:
            return (curr, float(closes[curr]), "time_limit", bars_held, False)

    return None


def simulate_pair(
    symbol: str,
    candles_h4: pd.DataFrame,
    signals: pd.Series,
    atr_vals: pd.Series,
    stop_loss_atr: float = 1.5,
    target_atr: float = 1.5,
    max_bars: int = 6,
) -> pd.DataFrame:
    """
    Simulates all trades for one symbol under RULES_v4.md.
    """
    opens = candles_h4["open"].to_numpy(dtype=float)
    highs = candles_h4["high"].to_numpy(dtype=float)
    lows = candles_h4["low"].to_numpy(dtype=float)
    closes = candles_h4["close"].to_numpy(dtype=float)
    times = candles_h4["time"].to_numpy(dtype="datetime64[ns]")

    spread_first = candles_h4["spread_first"].to_numpy(dtype=float)
    sig_arr = signals.to_numpy(dtype=int)
    atr_arr = atr_vals.to_numpy(dtype=float)

    point = point_size(symbol)
    step = np.timedelta64(4, "h")
    n = len(opens)

    trades = []
    last_exit_pos = -1

    for i in range(n):
        if sig_arr[i] == 0:
            continue

        entry_pos = i + 1
        if entry_pos >= n:
            continue

        # Skip if previous trade is still open
        if entry_pos <= last_exit_pos:
            continue

        signal_atr = float(atr_arr[i])
        if np.isnan(signal_atr) or signal_atr <= 0:
            continue

        direction = int(sig_arr[i])

        # Real trade path
        real_res = _simulate_single_path(
            direction=direction,
            entry_pos=entry_pos,
            signal_atr=signal_atr,
            opens=opens,
            highs=highs,
            lows=lows,
            closes=closes,
            times=times,
            max_bars=max_bars,
            stop_loss_atr=stop_loss_atr,
            target_atr=target_atr,
            step=step,
        )
        if real_res is None:
            continue

        exit_pos, exit_price, exit_reason, bars_held, both = real_res

        # Opposite mirrored path (for Test C)
        opp_res = _simulate_single_path(
            direction=-direction,
            entry_pos=entry_pos,
            signal_atr=signal_atr,
            opens=opens,
            highs=highs,
            lows=lows,
            closes=closes,
            times=times,
            max_bars=max_bars,
            stop_loss_atr=stop_loss_atr,
            target_atr=target_atr,
            step=step,
        )
        if opp_res is None:
            continue

        opp_exit_pos, opp_exit_price, _, _, _ = opp_res

        entry_price = float(opens[entry_pos])
        move_atr = float(direction * (exit_price - entry_price) / signal_atr)
        outcome_atr = move_atr
        outcome_atr_opp = float((-direction) * (opp_exit_price - entry_price) / signal_atr)

        cost_first_atr = float(spread_first[entry_pos] * point / signal_atr)

        entry_dt = pd.Timestamp(times[entry_pos])
        week_str = str(entry_dt.to_period("W"))
        quarter_str = f"{entry_dt.year}Q{entry_dt.quarter}"

        trades.append({
            "symbol": symbol,
            "signal_pos": i,
            "entry_pos": entry_pos,
            "entry_time": entry_dt,
            "direction": direction,
            "exit_pos": exit_pos,
            "exit_price": exit_price,
            "exit_reason": exit_reason,
            "bars_held": bars_held,
            "move_atr": move_atr,
            "outcome_atr": outcome_atr,
            "outcome_atr_opposite": outcome_atr_opp,
            "cost_first_atr": cost_first_atr,
            "both_triggered_on_exit": both,
            "week": week_str,
            "quarter": quarter_str,
        })

        last_exit_pos = exit_pos

    cols = [
        "symbol", "signal_pos", "entry_pos", "entry_time", "direction",
        "exit_pos", "exit_price", "exit_reason", "bars_held", "move_atr",
        "outcome_atr", "outcome_atr_opposite", "cost_first_atr",
        "both_triggered_on_exit", "week", "quarter",
    ]
    if trades:
        return pd.DataFrame(trades)[cols]
    return pd.DataFrame(columns=cols)
