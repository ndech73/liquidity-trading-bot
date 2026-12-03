"""
Runs the H1 sniper bot with a weekend rule (broker SERVER time):
  * Friday from 20:00 : no new trades
  * Friday from 22:00 : close the open trade
  * Overnight trades Monday to Thursday are still allowed
"""
from datetime import datetime, timezone

from loguru import logger

import run_h1_trader as base

NO_NEW_TRADES_HOUR = 20
CLOSE_HOUR = 22


class WeekendSafeBot(base.H1SniperBot):
    def run_cycle(self):
        if not self.send_orders:
            return super().run_cycle()

        now = self._server_now()
        day = now.strftime("%Y-%m-%d")
        self._refresh_limits(now)
        if not self._sync_open_position(day):
            return

        weekend = now.weekday() >= 5 or (now.weekday() == 4 and now.hour >= CLOSE_HOUR)

        # A trade left over from an earlier week (laptop was off on Friday)
        old_trade = False
        if self.active_trade is not None:
            opened = datetime.fromtimestamp(self.active_open_epoch, tz=timezone.utc)
            old_trade = opened.isocalendar()[:2] != now.isocalendar()[:2]

        if self.active_trade is not None and (weekend or old_trade):
            logger.warning("Weekend rule: closing the open trade.")
            self._close_now("weekend", day)
            return

        if weekend:
            return

        super().run_cycle()

    def _scan_and_enter(self, server_dt, day):
        if server_dt.weekday() == 4 and server_dt.hour >= NO_NEW_TRADES_HOUR:
            logger.info("Weekend rule: no new trades late on Friday.")
            return
        super()._scan_and_enter(server_dt, day)


if __name__ == "__main__":
    base.H1SniperBot = WeekendSafeBot
    base.main()