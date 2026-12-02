"""
live_exit.py
------------
Exit rules for REAL orders.

The broker holds the stop loss and closes the trade the moment it is hit.
So this file does NOT check for stop hits. At the end of each closed hour it
only does steps 2, 3 and 4 of SniperExitManager.evaluate_bar (same formulas):
  2. breakeven   3. target floor + trailing stop   4. time limit
It returns the new stop price to send to the broker, or says "close now".
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Sequence

from app.exit.sniper_exit_manager import SniperExitManager, SniperTradeState
from app.guard.trade_guard import pip_size


@dataclass(frozen=True)
class LiveExitUpdate:
    new_stop: Optional[float]  # stop price to send to the broker, None = leave as is
    close_now: bool
    reason: str


def update_after_bar(trade: SniperTradeState, bar_high: float, bar_low: float) -> LiveExitUpdate:
    """Call once for each newly CLOSED hour while the trade is open."""
    p = pip_size(trade.symbol)
    d = trade.direction
    stop_before = trade.active_stop_price
    trade.bars_held += 1

    # Best price reached so far
    if d == 1:
        if bar_high > trade.peak_price:
            trade.peak_price = bar_high
    else:
        if trade.peak_price == 0.0 or bar_low < trade.peak_price:
            trade.peak_price = bar_low

    favorable_pips = (
        (trade.peak_price - trade.entry_price) / p
        if d == 1
        else (trade.entry_price - trade.peak_price) / p
    )

    # Breakeven
    if not trade.breakeven_active and favorable_pips >= trade.breakeven_trigger_pips:
        be_price = trade.entry_price + d * trade.breakeven_lock_pips * p
        if d == 1 and be_price > trade.active_stop_price:
            trade.active_stop_price = be_price
            trade.breakeven_active = True
        elif d == -1 and be_price < trade.active_stop_price:
            trade.active_stop_price = be_price
            trade.breakeven_active = True

    # Target floor + trailing stop
    if favorable_pips >= trade.target_pips:
        trade.target_reached = True
        target_floor = trade.entry_price + d * trade.target_pips * p
        trailing = (
            trade.peak_price - trade.trailing_pullback_pips * p
            if d == 1
            else trade.peak_price + trade.trailing_pullback_pips * p
        )
        if d == 1:
            new_stop = max(target_floor, trailing)
            if new_stop > trade.active_stop_price:
                trade.active_stop_price = new_stop
        else:
            new_stop = min(target_floor, trailing)
            if new_stop < trade.active_stop_price:
                trade.active_stop_price = new_stop

    # Time limit
    if trade.bars_held >= trade.max_bars:
        return LiveExitUpdate(new_stop=None, close_now=True, reason="time_limit")

    moved = trade.active_stop_price != stop_before
    return LiveExitUpdate(
        new_stop=trade.active_stop_price if moved else None,
        close_now=False,
        reason="",
    )


def stop_is_valid(
    direction: int,
    new_stop: float,
    bid: float,
    ask: float,
    min_distance: float,
    margin: float,
) -> bool:
    """
    A stop must sit BELOW the price for a buy and ABOVE it for a sell,
    at least the broker's minimum distance away. If it does not, the broker
    refuses it (and the price has already gone past it).
    """
    if direction == 1:
        return new_stop < bid - min_distance - margin
    return new_stop > ask + min_distance + margin


def rebuild_trade_state(
    manager: SniperExitManager,
    symbol: str,
    direction: int,
    entry_price: float,
    broker_stop: float,
    prior_highs: Sequence[float],
    prior_lows: Sequence[float],
    *,
    stop_pips: float,
    target_pips: float,
    breakeven_trigger_pips: float,
    breakeven_lock_pips: float,
    trailing_pullback_pips: float,
    max_bars: int,
) -> SniperTradeState:
    """
    Rebuilds the trade's memory after a restart, from the broker's real stop
    and the closed hours since entry. Pass the hours BEFORE the latest closed
    hour. The normal hourly step then processes the latest one.
    """
    trade = manager.init_trade(
        symbol=symbol,
        direction=direction,
        entry_price=entry_price,
        stop_pips=stop_pips,
        target_pips=target_pips,
        breakeven_trigger_pips=breakeven_trigger_pips,
        breakeven_lock_pips=breakeven_lock_pips,
        trailing_pullback_pips=trailing_pullback_pips,
        max_bars=max_bars,
    )
    p = pip_size(symbol)

    if broker_stop and broker_stop > 0:
        trade.active_stop_price = broker_stop

    if direction == 1 and len(prior_highs) > 0:
        trade.peak_price = max(entry_price, max(prior_highs))
    elif direction == -1 and len(prior_lows) > 0:
        trade.peak_price = min(entry_price, min(prior_lows))

    trade.bars_held = len(prior_highs)

    locked_pips = direction * (trade.active_stop_price - entry_price) / p
    trade.breakeven_active = locked_pips >= breakeven_lock_pips - 0.05

    favorable_pips = direction * (trade.peak_price - entry_price) / p
    trade.target_reached = favorable_pips >= target_pips
    return trade