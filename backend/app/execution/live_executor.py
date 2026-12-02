"""
live_executor.py
----------------
A safer wrapper around your MT5Executor, used by the live bot.

What it adds (the old executor file is not changed):
  1. connect() refuses any account that is not a DEMO account.
  2. ensure_algo_trading() only WARNS if the Algo Trading button is off.
     It never presses the button itself.
  3. tick_info(): bid, ask, server time and broker stop distance for a symbol.
  4. bot_positions(): only the positions opened by this bot (magic number).
  5. deal_rows(): recent trade history from MT5, used to rebuild the daily
     money rules so a restart cannot reset them.
  6. fetch_candles(): for hourly candles, refuses OLD data. If the newest
     candle is not from the broker's current hour, it first gives MT5 a few
     seconds to download the history. If the data is still old, it returns
     nothing and logs a warning, so the bot skips that pair instead of
     trading on stale prices.
  7. ensure_symbols(): selects every pair and "warms up" its H1 history, so
     no chart has to be opened by hand in MT5 (this is what makes the setup
     work on a server).
"""

from __future__ import annotations

import time
from typing import List

from loguru import logger

from app.execution.mt5_executor import MT5Executor

# Must match the 'magic' number used inside MT5Executor.open_order().
BOT_MAGIC = 100888

# How long to wait for MT5 to download history.
STARTUP_WARMUP_SECONDS = 20.0   # per pair, once when the bot starts
RETRY_WARMUP_SECONDS = 8.0      # per pair, when a scan finds old candles
WARMUP_POLL_SECONDS = 2.0       # pause between tries
MIN_CANDLES = 30                # fewer than this = history not really loaded

# This code runs next to MT5 (inside Wine), the same way your old executor works.
# Each deal becomes a plain tuple:
# (ticket, position_id, time, entry, magic, symbol, profit,
#  commission, swap, fee, reason, deal_type)
_DEAL_ROWS_CODE = """
import MetaTrader5 as mt5
from datetime import datetime, timedelta
_now = datetime.now()
_deals = mt5.history_deals_get(_now - timedelta(days=3), _now + timedelta(days=2))
_deal_err = tuple(mt5.last_error())
if _deals is None:
    _deal_rows = None
else:
    _deal_rows = [
        (
            int(_d.ticket), int(_d.position_id), int(_d.time), int(_d.entry),
            int(_d.magic), str(_d.symbol), float(_d.profit), float(_d.commission),
            float(_d.swap), float(getattr(_d, "fee", 0.0)), int(_d.reason), int(_d.type),
        )
        for _d in _deals
    ]
"""


class LiveExecutor(MT5Executor):
    # The pairs the bot trades. Set by ensure_symbols(). Used to find the
    # broker's current time for the stale-data check.
    _symbols: tuple = ()

    def connect(self, login=None, password=None, server=None) -> bool:
        """Connect, then make sure the account is a DEMO account."""
        if not super().connect(login=login, password=password, server=server):
            return False
        account = self.get_account_info()
        if account is None:
            logger.error("Could not read the MT5 account. Refusing to trade.")
            return False
        if int(getattr(account, "trade_mode", -1)) != 0:  # 0 = demo
            logger.error(
                f"Account {getattr(account, 'login', '?')} is NOT a demo account. "
                "Refusing to trade."
            )
            return False
        logger.success(f"Demo account confirmed: {account.login} on {account.server}")
        return True

    def ensure_algo_trading(self) -> bool:
        """Only checks the Algo Trading button. Never presses it."""
        if not self.mt5:
            return False
        terminal = self.mt5.terminal_info()
        allowed = bool(terminal and getattr(terminal, "trade_allowed", False))
        if not allowed:
            logger.warning(
                "Algo Trading is OFF in MT5. Turn the Algo Trading button green. "
                "Orders will be refused until you do."
            )
        return allowed

    def ensure_symbols(self, symbols, warmup_seconds: float = STARTUP_WARMUP_SECONDS) -> None:
        """
        Makes every pair visible in MT5 Market Watch, then warms up its H1
        history so the bot does not depend on charts being open by hand.
        """
        if not self.mt5:
            raise RuntimeError("MT5 is not connected. Call connect() first.")
        self._symbols = tuple(symbols)

        with MT5Executor._lock:
            for sym in symbols:
                if not self.mt5.symbol_select(sym, True):
                    logger.warning(f"Could not select {sym} in MT5: {self.mt5.last_error()}")

        # Done OUTSIDE the lock, because reading candles takes the lock itself.
        ready = 0
        for sym in symbols:
            if self._warm_up(sym, warmup_seconds):
                ready += 1
        logger.info(f"H1 history ready for {ready} of {len(symbols)} pairs.")

    def _warm_up(self, symbol: str, max_seconds: float) -> bool:
        """
        Asks MT5 for the pair's H1 candles until the newest one starts in the
        broker's current hour (MT5 downloads missing history when asked).
        Returns True when the data is current.
        """
        deadline = time.time() + max_seconds
        while True:
            try:
                # Base-class fetch: no stale check here (that is what we are fixing).
                candles = MT5Executor.fetch_candles(self, symbol, "1h", count=60)
                ref = self._reference_time()
                if candles and len(candles) >= MIN_CANDLES and ref > 0:
                    expected_start = ref - (ref % 3600)
                    if int(candles[-1].timestamp.timestamp()) == expected_start:
                        logger.success(f"[{symbol}] H1 history ready ({len(candles)} candles).")
                        return True
            except Exception as e:
                logger.debug(f"[{symbol}] warm-up try failed: {e}")

            if time.time() >= deadline:
                logger.warning(
                    f"[{symbol}] H1 history is still not current after {max_seconds:.0f}s. "
                    "The bot will skip this pair until it is."
                )
                return False
            time.sleep(WARMUP_POLL_SECONDS)

    def tick_info(self, symbol: str) -> dict:
        """Current bid/ask, SERVER time (as a number of seconds), and stop distance."""
        if not self.mt5:
            raise RuntimeError("MT5 is not connected. Call connect() first.")
        with MT5Executor._lock:
            tick = self.mt5.symbol_info_tick(symbol)
            info = self.mt5.symbol_info(symbol)
            if tick is None or info is None:
                raise RuntimeError(f"No price data for {symbol}: {self.mt5.last_error()}")
            point = float(info.point)
            min_points = max(
                int(getattr(info, "trade_stops_level", 0)),
                int(getattr(info, "trade_freeze_level", 0)),
            )
            return {
                "bid": float(tick.bid),
                "ask": float(tick.ask),
                "time": int(tick.time),
                "point": point,
                "digits": int(info.digits),
                "min_stop_distance": min_points * point,
            }

    def _reference_time(self) -> int:
        """
        The broker's current time: the newest tick across all the bot's pairs.
        (Using the newest one means a single quiet pair cannot fool the check.)
        Returns 0 if no pair has a price.
        """
        newest = 0
        for sym in self._symbols:
            try:
                newest = max(newest, self.tick_info(sym)["time"])
            except Exception:
                continue
        return newest

    def fetch_candles(self, symbol: str, timeframe, count: int = 200):
        """
        Same as the normal fetch_candles, but for hourly candles it refuses
        OLD data: the newest candle (the hour still in progress) must start
        in the broker's current hour. If it does not, MT5 gets a few seconds
        to catch up. If the data is still old, this returns [] and warns.
        """
        candles = super().fetch_candles(symbol, timeframe, count)

        tf = str(getattr(timeframe, "value", timeframe)).lower()
        if tf not in ("1h", "h1"):
            return candles

        if not self._is_current(candles):
            # Give MT5 a short time to download / catch up, then read again.
            if self._warm_up(symbol, RETRY_WARMUP_SECONDS):
                candles = super().fetch_candles(symbol, timeframe, count)

        if not candles:
            logger.warning(f"[{symbol}] No H1 candles available. Skipping this pair.")
            return []

        ref = self._reference_time()
        if ref <= 0:
            logger.warning(f"[{symbol}] Could not read the broker's time. Skipping this pair.")
            return []

        expected_start = ref - (ref % 3600)
        newest_start = int(candles[-1].timestamp.timestamp())
        if newest_start != expected_start:
            logger.warning(
                f"[{symbol}] H1 candles are OLD: newest candle starts "
                f"{candles[-1].timestamp:%Y-%m-%d %H:%M}, but the broker's current hour is "
                f"{expected_start // 3600 * 3600} (seconds). Skipping this pair."
            )
            return []
        return candles

    def _is_current(self, candles) -> bool:
        """True if the newest candle starts in the broker's current hour."""
        if not candles:
            return False
        ref = self._reference_time()
        if ref <= 0:
            return False
        return int(candles[-1].timestamp.timestamp()) == ref - (ref % 3600)

    def bot_positions(self) -> List[dict]:
        """Open positions that belong to this bot (matched by magic number)."""
        if not self.mt5:
            raise RuntimeError("MT5 is not connected. Call connect() first.")
        with MT5Executor._lock:
            raw = self.mt5.positions_get()
            if raw is None:
                err = self.mt5.last_error()
                if err and err[0] != 1:  # 1 = "Success" (just means no positions)
                    raise RuntimeError(f"positions_get failed: {err}")
                return []
            result = []
            for p in raw:
                if int(p.magic) != BOT_MAGIC:
                    continue
                result.append(
                    {
                        "ticket": int(p.ticket),
                        "symbol": str(p.symbol),
                        "type": int(p.type),  # 0 = buy, 1 = sell
                        "volume": float(p.volume),
                        "price_open": float(p.price_open),
                        "price_current": float(p.price_current),
                        "sl": float(p.sl),
                        "tp": float(p.tp),
                        "profit": float(p.profit),
                        "time": int(p.time),  # server time, in seconds
                    }
                )
            return result

    def deal_rows(self) -> list:
        """Recent MT5 deal history as plain tuples (see _DEAL_ROWS_CODE)."""
        if not self.mt5:
            raise RuntimeError("MT5 is not connected. Call connect() first.")
        with MT5Executor._lock:
            if self._conn is not None:
                import rpyc

                self._conn.execute(_DEAL_ROWS_CODE)
                rows = self._conn.namespace.get("_deal_rows")
                err = self._conn.namespace.get("_deal_err")
                err = tuple(rpyc.classic.obtain(err)) if err is not None else ()
                rows = rpyc.classic.obtain(rows) if rows is not None else None
            else:
                namespace: dict = {}
                exec(_DEAL_ROWS_CODE, namespace)
                rows = namespace.get("_deal_rows")
                err = namespace.get("_deal_err", ())

            if rows is None:
                if err and err[0] == 1:  # "Success" with no deals
                    return []
                raise RuntimeError(f"history_deals_get failed: {err}")
            return list(rows)