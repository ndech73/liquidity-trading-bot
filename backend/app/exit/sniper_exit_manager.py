"""
sniper_exit_manager.py
----------------------
Advanced Trade Lifecycle and Exit Manager for the $10 Sniper Strategy:
  1. Strict 10-Pip Stop Loss (checked FIRST on every tick/candle).
  2. Dynamic Breakeven Strategy:
     - Once trade reaches +6 pips profit, stop is moved to entry + 1 pip (risk-free).
  3. Anti-Early Exit / Full Move Capture:
     - Forbids premature indicator exits while profit is below target (10 pips).
     - Once target (+10 pips = $10 profit at 0.10 lot) is reached, locks in the
       +10 pip floor and trails 5 pips behind the peak to ride extended moves.
"""

from dataclasses import dataclass
from typing import Optional
from app.guard.trade_guard import pip_size


@dataclass
class SniperTradeState:
    symbol: str
    direction: int            # +1 for Long, -1 for Short
    entry_price: float
    initial_stop_price: float
    active_stop_price: float
    target_pips: float = 10.0
    breakeven_trigger_pips: float = 6.0
    breakeven_lock_pips: float = 1.0
    trailing_pullback_pips: float = 5.0
    bars_held: int = 0
    max_bars: int = 24
    peak_price: float = 0.0
    breakeven_active: bool = False
    target_reached: bool = False


@dataclass(frozen=True)
class SniperExitDecision:
    should_exit: bool
    exit_price: float
    exit_reason: str  # "stop_loss", "breakeven", "target_locked", "trailing_runner", "time_limit"
    profit_pips: float
    profit_usd: float  # Based on 0.10 lot ($1.00/pip)


class SniperExitManager:
    def __init__(self, lot_size: float = 0.10):
        self.lot_size = lot_size
        self.usd_per_pip = lot_size * 10.0  # At 0.10 lot, 1 pip = $1.00

    def init_trade(
        self,
        symbol: str,
        direction: int,
        entry_price: float,
        stop_pips: float = 10.0,
        target_pips: float = 10.0,
        breakeven_trigger_pips: float = 6.0,
        breakeven_lock_pips: float = 1.0,
        trailing_pullback_pips: float = 5.0,
        max_bars: int = 24,
    ) -> SniperTradeState:
        """Initializes a new sniper trade with strict 10-pip stop loss."""
        p_size = pip_size(symbol)
        stop_dist = stop_pips * p_size

        if direction == 1:
            initial_stop = entry_price - stop_dist
        elif direction == -1:
            initial_stop = entry_price + stop_dist
        else:
            raise ValueError(f"direction must be +1 or -1, got {direction}")

        return SniperTradeState(
            symbol=symbol,
            direction=direction,
            entry_price=entry_price,
            initial_stop_price=initial_stop,
            active_stop_price=initial_stop,
            target_pips=target_pips,
            breakeven_trigger_pips=breakeven_trigger_pips,
            breakeven_lock_pips=breakeven_lock_pips,
            trailing_pullback_pips=trailing_pullback_pips,
            bars_held=0,
            max_bars=max_bars,
            peak_price=entry_price,
            breakeven_active=False,
            target_reached=False,
        )

    def evaluate_bar(
        self,
        trade: SniperTradeState,
        candle_open: float,
        candle_high: float,
        candle_low: float,
        candle_close: float,
    ) -> Optional[SniperExitDecision]:
        """
        Evaluates active trade once per candle/tick in strict safety order:
          1. Stop Loss check FIRST (fills at open if gapped).
          2. Breakeven state transition (locks in +1 pip once +6 pips reached).
          3. Full Move Capture (locks in +10 pips once target reached, trails peak).
          4. Time limit exit.
        """
        trade.bars_held += 1
        p_size = pip_size(trade.symbol)
        d = trade.direction

        # Update peak excursion price
        if d == 1:
            if candle_high > trade.peak_price:
                trade.peak_price = candle_high
        else:
            if trade.peak_price == 0.0 or candle_low < trade.peak_price:
                trade.peak_price = candle_low

        # ------------------------------------------------------------------
        # 1. STOP LOSS CHECK FIRST
        # ------------------------------------------------------------------
        stop_hit = False
        fill_price = trade.active_stop_price

        if d == 1 and candle_low <= trade.active_stop_price:
            stop_hit = True
            # Handle gap down at candle open
            fill_price = min(candle_open, trade.active_stop_price)
        elif d == -1 and candle_high >= trade.active_stop_price:
            stop_hit = True
            # Handle gap up at candle open
            fill_price = max(candle_open, trade.active_stop_price)

        if stop_hit:
            profit_pips = d * (fill_price - trade.entry_price) / p_size
            profit_usd = profit_pips * self.usd_per_pip

            reason = "breakeven" if trade.breakeven_active and profit_pips >= 0 else "stop_loss"
            if trade.target_reached and profit_pips >= trade.target_pips:
                reason = "trailing_runner"

            return SniperExitDecision(
                should_exit=True,
                exit_price=float(fill_price),
                exit_reason=reason,
                profit_pips=float(profit_pips),
                profit_usd=float(profit_usd),
            )

        # ------------------------------------------------------------------
        # 2. DYNAMIC BREAKEVEN CHECK (Halfway to target)
        # ------------------------------------------------------------------
        # Calculate current favorable excursion in pips
        favorable_pips = (
            (trade.peak_price - trade.entry_price) / p_size
            if d == 1
            else (trade.entry_price - trade.peak_price) / p_size
        )

        if not trade.breakeven_active and favorable_pips >= trade.breakeven_trigger_pips:
            # Move stop to entry + lock_in_pips (e.g. +1 pip)
            be_price = trade.entry_price + (d * trade.breakeven_lock_pips * p_size)
            if d == 1 and be_price > trade.active_stop_price:
                trade.active_stop_price = be_price
                trade.breakeven_active = True
            elif d == -1 and be_price < trade.active_stop_price:
                trade.active_stop_price = be_price
                trade.breakeven_active = True

        # ------------------------------------------------------------------
        # 3. ANTI-EARLY EXIT & FULL MOVE CAPTURE (Trailing the Runner)
        # ------------------------------------------------------------------
        # Once target is reached (+10 pips = $10 profit):
        if favorable_pips >= trade.target_pips:
            trade.target_reached = True

            # Floor is locked at target_pips (+10 pips)
            target_floor = trade.entry_price + (d * trade.target_pips * p_size)

            # Trail 5 pips behind the peak
            trailing_stop = (
                trade.peak_price - (trade.trailing_pullback_pips * p_size)
                if d == 1
                else trade.peak_price + (trade.trailing_pullback_pips * p_size)
            )

            # Active stop is the higher of target floor and trailing stop
            if d == 1:
                new_stop = max(target_floor, trailing_stop)
                if new_stop > trade.active_stop_price:
                    trade.active_stop_price = new_stop
            else:
                new_stop = min(target_floor, trailing_stop)
                if new_stop < trade.active_stop_price:
                    trade.active_stop_price = new_stop

        # ------------------------------------------------------------------
        # 4. TIME LIMIT (Maximum Hold Duration)
        # ------------------------------------------------------------------
        if trade.bars_held >= trade.max_bars:
            profit_pips = d * (candle_close - trade.entry_price) / p_size
            profit_usd = profit_pips * self.usd_per_pip
            return SniperExitDecision(
                should_exit=True,
                exit_price=float(candle_close),
                exit_reason="time_limit",
                profit_pips=float(profit_pips),
                profit_usd=float(profit_usd),
            )

        return None
