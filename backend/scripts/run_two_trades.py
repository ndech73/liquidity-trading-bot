"""
H1 sniper bot, demo account:
  * Up to 2 open trades, and they must not share a currency
  * Friday 20:00 server time: no new trades
  * Friday 22:00 server time: close open trades
"""
from dataclasses import replace
from datetime import datetime, timezone

from loguru import logger

import run_h1_trader as base

MAX_TRADES = 2
NO_NEW_TRADES_HOUR = 20
CLOSE_HOUR = 22


def currencies(symbol):
    return {symbol[:3], symbol[3:6]}


class TwoTradeBot(base.H1SniperBot):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.trades = {}  # ticket -> (trade state, open time)

    # The old code works on ONE trade. We load one, use it, then save it.
    def _load(self, ticket):
        self.active_ticket = ticket
        self.active_trade, self.active_open_epoch = self.trades[ticket]

    def _save(self, ticket):
        if self.active_trade is None:  # it was closed
            self.trades.pop(ticket, None)
        else:
            self.trades[ticket] = (self.active_trade, self.active_open_epoch)
        self.active_trade, self.active_ticket = None, None

    def _sync(self, day):
        positions = {p["ticket"]: p for p in self.executor.bot_positions()}

        for ticket in list(self.trades):
            self._load(ticket)
            if ticket not in positions:
                self._finalize_closed(day)  # broker closed it
            elif positions[ticket]["sl"] > 0:
                self.active_trade.active_stop_price = positions[ticket]["sl"]
            self._save(ticket)

        for ticket, pos in positions.items():
            if ticket not in self.trades:  # for example after a restart
                self._recover(pos)
                self._save(ticket)

    def run_cycle(self):
        if not self.send_orders:
            raise SystemExit("Run this file with --live (demo account).")

        now = self._server_now()
        day = now.strftime("%Y-%m-%d")
        bar_key = now.replace(minute=0, second=0, microsecond=0)
        self._refresh_limits(now)
        self._sync(day)

        weekend = now.weekday() >= 5 or (now.weekday() == 4 and now.hour >= CLOSE_HOUR)
        for ticket in list(self.trades):
            self._load(ticket)
            opened = datetime.fromtimestamp(self.active_open_epoch, tz=timezone.utc)
            old_week = opened.isocalendar()[:2] != now.isocalendar()[:2]
            if weekend or old_week:
                self._close_now("weekend", day)
            self._save(ticket)

        if weekend or bar_key == self.last_bar_key:
            return
        self.last_bar_key = bar_key
        logger.info(f"--- New hour {bar_key:%Y-%m-%d %H:%M} (server time) ---")

        for ticket in list(self.trades):
            self._load(ticket)
            self._manage_open_trade(day)
            self._save(ticket)

        if now.weekday() == 4 and now.hour >= NO_NEW_TRADES_HOUR:
            logger.info("Late Friday: no new trades.")
            return
        self._fill_free_places(now, day)

    def _fill_free_places(self, now, day):
        full_config = self.config
        risk_one = full_config.stop_pips * self.exit_manager.usd_per_pip

        while len(self.trades) < MAX_TRADES:
            open_count = len(self.trades)

            # Count open trades as possible losses, to respect the daily limit
            if self.limits.losses(day) + open_count >= full_config.max_losing_trades_per_day:
                logger.info("Daily loss limit leaves no room for another trade.")
                return
            allowed, why = self.limits.allows_new_trade(day, risk_one * (open_count + 1))
            if not allowed:
                logger.info(f"No new trade: {why}")
                return

            used = set()
            for state, _ in self.trades.values():
                used |= currencies(state.symbol)
            free = tuple(s for s in full_config.pairs if not currencies(s) & used)
            if not free:
                return

            self.config = replace(full_config, pairs=free)
            try:
                self._scan_and_enter(now, day)
            finally:
                self.config = full_config

            if self.active_trade is None:  # nothing opened
                return
            self._save(self.active_ticket)


if __name__ == "__main__":
    base.H1SniperBot = TwoTradeBot
    base.main()