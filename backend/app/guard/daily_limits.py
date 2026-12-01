"""
daily_limits.py
---------------
Daily safety rules for the sniper bot (money rules only, no chart logic):
  1. Loss limit : after N losing trades in a day, no new trades that day.
  2. Banked profit: once the day's realized profit has reached the daily target,
     that amount is set aside. A new trade is only opened if even a full
     stop-out would leave the day at or above the banked amount. So only the
     profit ABOVE the banked amount is ever put at risk.

Profit is not capped: the bot may keep trading above the target, but only with
money that is above the banked amount. The bot never has to trade.
Only closed trades count. A trade that is still open is not in the numbers.
"""
from __future__ import annotations

from typing import Optional

_EPS = 1e-9


class DailyRiskLimits:
    def __init__(self, daily_target_usd: float, max_losing_trades: int,
                 banked_profit_usd: float):
        if daily_target_usd <= 0:
            raise ValueError("daily_target_usd must be positive")
        if max_losing_trades < 1:
            raise ValueError("max_losing_trades must be at least 1")
        if banked_profit_usd < 0:
            raise ValueError("banked_profit_usd must not be negative")
        if banked_profit_usd > daily_target_usd:
            raise ValueError("banked_profit_usd cannot be above daily_target_usd")
        self.daily_target_usd = daily_target_usd
        self.max_losing_trades = max_losing_trades
        self.banked_profit_usd = banked_profit_usd
        self._pnl: dict[str, float] = {}
        self._losses: dict[str, int] = {}
        self._peak: dict[str, float] = {}

    # ---- numbers for one day -------------------------------------------
    def pnl(self, day: str) -> float:
        return self._pnl.get(day, 0.0)

    def losses(self, day: str) -> int:
        return self._losses.get(day, 0)

    def peak(self, day: str) -> float:
        return self._peak.get(day, 0.0)

    def target_reached(self, day: str) -> bool:
        return self.peak(day) >= self.daily_target_usd - _EPS

    def profit_floor(self, day: str) -> Optional[float]:
        """The banked amount once the target was reached today, else None.

        It is fixed. It does not move with the day's best profit.
        """
        if self.target_reached(day):
            return self.banked_profit_usd
        return None

    # ---- events ----------------------------------------------------------
    def record_trade(self, day: str, profit_usd: float) -> None:
        """Call once for every CLOSED trade. A loss is any trade below zero."""
        new_pnl = self.pnl(day) + profit_usd
        self._pnl[day] = new_pnl
        if profit_usd < 0:
            self._losses[day] = self.losses(day) + 1
        self._peak[day] = max(self.peak(day), new_pnl)

    # ---- the question the bot asks before opening a trade ----------------
    def allows_new_trade(self, day: str, risk_usd: float) -> tuple[bool, str]:
        """risk_usd = money lost if the new trade hits its stop."""
        if self.losses(day) >= self.max_losing_trades:
            return False, (f"{self.losses(day)} losing trades today "
                           f"(limit {self.max_losing_trades}). Paused until tomorrow.")

        floor = self.profit_floor(day)
        if floor is not None and self.pnl(day) - risk_usd < floor - _EPS:
            return False, (f"Banked ${floor:.2f} is protected: day is at "
                           f"${self.pnl(day):+.2f} and a stop-out costs ${risk_usd:.2f}. "
                           "Waiting for more profit above the banked amount, "
                           "or tomorrow.")
        return True, ""