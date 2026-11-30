"""
trade_manager.py

Walks ONE trade forward, candle by candle, and says how it ended.
It handles the stop, the target, the breakeven lock and the no-overnight rule.

Why it is written this way (plain language):
- A buy opens at the ASK price and closes at the BID price.
  A sell opens at the BID price and closes at the ASK price.
  So the spread is always paid, and nothing here hides it.
- Candle data only has open, high, low, close. Inside one candle we do not
  know which came first, so we always assume the WORSE order:
    * if one candle touches both the stop and the target, the stop wins
    * if one candle reaches the breakeven trigger, the new stop only starts
      working from the NEXT candle
- If a candle opens already beyond the stop (a gap), we exit at the open
  price, which is worse than the stop price. A stop is not a promise.
- No overnight: a trade is closed at the close of its last candle before the
  force-close hour, or before the day changes.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import numpy as np

PIP = 0.0001                 # EURUSD and GBPUSD (5-digit pairs)
USD_PER_PIP_PER_LOT = 10.0   # for pairs where USD is the second currency


@dataclass(frozen=True)
class TradeRules:
    stop_pips: float = 15.0
    target_pips: float = 20.0
    be_trigger_pips: Optional[float] = None  # None = breakeven is switched off
    be_lock_pips: float = 10.0               # 10 pips = $1 at 0.01 lot
    lot: float = 0.01
    force_close_hour: int = 22               # server hour, no overnight trades

    def __post_init__(self):
        if self.stop_pips <= 0 or self.target_pips <= 0:
            raise ValueError("stop_pips and target_pips must be above 0")
        if self.be_trigger_pips is not None:
            if self.be_lock_pips < 0:
                raise ValueError("be_lock_pips cannot be negative")
            if self.be_lock_pips >= self.be_trigger_pips:
                raise ValueError("be_lock_pips must be smaller than be_trigger_pips")
            if self.be_trigger_pips >= self.target_pips:
                raise ValueError("be_trigger_pips must be smaller than target_pips")


@dataclass
class Bars:
    """Candle data as plain arrays. Prices are BID prices (MT5 default)."""

    open: np.ndarray
    high: np.ndarray
    low: np.ndarray
    close: np.ndarray
    spread: np.ndarray  # spread in pips, one value per candle
    hour: np.ndarray    # server hour of each candle
    day: np.ndarray     # a whole number that changes every calendar day

    def __post_init__(self):
        sizes = {
            len(self.open), len(self.high), len(self.low), len(self.close),
            len(self.spread), len(self.hour), len(self.day),
        }
        if len(sizes) != 1:
            raise ValueError("all bar arrays must have the same length")


@dataclass(frozen=True)
class TradeResult:
    direction: str
    entry_index: int
    exit_index: int
    entry_price: float
    pips: float
    dollars: float
    reason: str  # "target", "stop", "lock" or "time"


def simulate_trade(bars: Bars, entry_index: int, direction: str,
                   rules: TradeRules) -> TradeResult:
    if direction not in ("buy", "sell"):
        raise ValueError("direction must be 'buy' or 'sell'")
    n = len(bars.open)
    if not 0 <= entry_index < n:
        raise IndexError("entry_index is outside the data")
    if bars.hour[entry_index] >= rules.force_close_hour:
        raise ValueError("entry is at or after the force-close hour")

    is_buy = direction == "buy"

    # Entry happens at the open of the entry candle.
    # Buy pays the ask (bid + spread). Sell gets the bid.
    entry_spread = bars.spread[entry_index] * PIP
    entry_price = bars.open[entry_index] + (entry_spread if is_buy else 0.0)

    def moves(i):
        """(open, best, worst, close) in pips, in OUR favour, measured from
        the entry price, using the price we would EXIT at.
        Exit price for a buy is the bid. Exit price for a sell is the ask."""
        extra = 0.0 if is_buy else bars.spread[i] * PIP
        o = bars.open[i] + extra
        h = bars.high[i] + extra
        l = bars.low[i] + extra
        c = bars.close[i] + extra
        if is_buy:
            return ((o - entry_price) / PIP, (h - entry_price) / PIP,
                    (l - entry_price) / PIP, (c - entry_price) / PIP)
        return ((entry_price - o) / PIP, (entry_price - l) / PIP,
                (entry_price - h) / PIP, (entry_price - c) / PIP)

    stop = -rules.stop_pips      # in pips, in our favour (negative = a loss)
    target = rules.target_pips
    lock_on = False
    day = bars.day[entry_index]
    last_i = entry_index
    exit_i = None
    exit_pips = 0.0
    reason = ""

    for i in range(entry_index, n):
        if bars.day[i] != day or bars.hour[i] >= rules.force_close_hour:
            break
        last_i = i
        open_m, best, worst, _ = moves(i)

        # 1) Stop first (worst case). If the candle opens past the stop,
        #    we are filled at the open price, not at the stop price.
        if open_m <= stop:
            exit_i, exit_pips = i, open_m
            reason = "lock" if lock_on else "stop"
            break
        if worst <= stop:
            exit_i, exit_pips = i, stop
            reason = "lock" if lock_on else "stop"
            break

        # 2) Then the target.
        if best >= target:
            exit_i, exit_pips = i, target
            reason = "target"
            break

        # 3) Then breakeven. The new stop works from the NEXT candle.
        if (rules.be_trigger_pips is not None and not lock_on
                and best >= rules.be_trigger_pips):
            stop = rules.be_lock_pips
            lock_on = True

    if exit_i is None:
        # Nothing hit: close at the end of the last candle we were allowed.
        exit_i = last_i
        exit_pips = moves(last_i)[3]
        reason = "time"

    return TradeResult(
        direction=direction,
        entry_index=entry_index,
        exit_index=exit_i,
        entry_price=float(entry_price),
        pips=float(exit_pips),
        dollars=float(exit_pips * USD_PER_PIP_PER_LOT * rules.lot),
        reason=reason,
    )