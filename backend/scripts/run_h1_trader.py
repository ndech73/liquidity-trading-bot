"""
run_h1_trader.py
----------------
H1 Sniper bot. Three ways to run it:

  (no flag)                   Scan STORED data, print "WOULD OPEN". No orders.
  --live --no-orders          Scan LIVE MT5 data, print "WOULD OPEN". No orders.
  --live                      Place REAL orders on the MT5 DEMO account.

Rules the bot follows:
  * Works on CLOSED hourly candles only.
  * Uses the broker's SERVER time.
  * Checks the real spread and price slip before entering.
  * Enters only in the first 10 minutes of a new hour.
  * The stop is placed AT THE BROKER with the order.
  * Daily rules are rebuilt from MT5's own trade history.
  * From Friday 20:00 server time: closes its trade and opens nothing new.
  * Writes down why each pair was traded or skipped.
  * Refuses to trade on any account that is not a demo account.
"""

import argparse
import csv
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd
from loguru import logger

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))

from app.config import CONFIG
from app.execution.live_executor import BOT_MAGIC, LiveExecutor
from app.exit.live_exit import rebuild_trade_state, stop_is_valid, update_after_bar
from app.exit.sniper_exit_manager import SniperExitManager, SniperTradeState
from app.guard.daily_limits import DailyRiskLimits
from app.guard.history_summary import REASON_NAMES, summarize_bot_positions
from app.guard.trade_guard import pip_size, validate_pre_trade
from app.market_analyzer.math_analyzer import price_derivatives, rolling_statistics

ENTRY_WINDOW_MINUTES = 10   # only open trades in the first 10 minutes of an hour
LOOP_SECONDS = 30           # how often the bot wakes up
WEEKEND_CLOSE_HOUR = 20     # Friday, broker server time
LOG_DIR = BACKEND / "data_files"
ENTRIES_CSV = LOG_DIR / "live_entries.csv"
RESULTS_CSV = LOG_DIR / "live_results.csv"
DECISIONS_CSV = LOG_DIR / "live_decisions.csv"
BOT_LOG = LOG_DIR / "bot.log"


def is_weekend_block(server_dt: datetime) -> bool:
    """True from Friday 20:00 until the end of Sunday (server time)."""
    day = server_dt.weekday()  # Monday = 0, Friday = 4, Sunday = 6
    if day == 4:
        return server_dt.hour >= WEEKEND_CLOSE_HOUR
    return day in (5, 6)


def append_csv(path: Path, header: list, row: list) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    is_new = not path.exists()
    with path.open("a", newline="") as f:
        writer = csv.writer(f)
        if is_new:
            writer.writerow(header)
        writer.writerow(row)


class H1SniperBot:
    def __init__(self, live: bool, send_orders: bool = True):
        self.config = CONFIG
        self.live = live
        self.send_orders = live and send_orders
        self.exit_manager = SniperExitManager(lot_size=self.config.lot_size)
        self.executor: Optional[LiveExecutor] = None
        self.active_trade: Optional[SniperTradeState] = None
        self.active_ticket: Optional[int] = None
        self.active_open_epoch: int = 0
        self.last_bar_key: Optional[datetime] = None
        self.last_weekend_key: Optional[datetime] = None
        self.limits = self._new_limits()

        if live:
            self.executor = LiveExecutor()
            logger.info("Connecting to MT5 (demo accounts only)...")
            if not self.executor.connect():
                raise SystemExit("Could not connect to a DEMO MT5 account. Nothing was traded.")
            self.executor.ensure_symbols(self.config.pairs)

    # ------------------------------------------------------------------
    # Small helpers
    # ------------------------------------------------------------------
    def _decide(self, server_dt: datetime, symbol: str, status: str, reason: str) -> None:
        """Write down one decision, on screen and in a CSV file."""
        if not self.live:
            mode = "stored"
        else:
            mode = "live" if self.send_orders else "no-orders"
        logger.info(f"DECISION | {symbol} | {status} | {reason}")
        append_csv(
            DECISIONS_CSV,
            ["server_time", "mode", "symbol", "status", "reason"],
            [server_dt.strftime("%Y-%m-%d %H:%M:%S"), mode, symbol, status, reason],
        )

    def _new_limits(self) -> DailyRiskLimits:
        return DailyRiskLimits(
            daily_target_usd=self.config.daily_target_usd,
            max_losing_trades=self.config.max_losing_trades_per_day,
            banked_profit_usd=self.config.banked_profit_usd,
        )

    def _server_now(self) -> datetime:
        """The broker's clock (live). In stored-data mode, your local clock."""
        if self.executor:
            tick = self.executor.tick_info(self.config.pairs[0])
            return datetime.fromtimestamp(tick["time"], tz=timezone.utc).replace(tzinfo=None)
        return datetime.now()

    def _refresh_limits(self, server_dt: datetime) -> list:
        """Rebuild today's money rules from MT5's own trade history."""
        day = server_dt.strftime("%Y-%m-%d")
        day_start = int(
            server_dt.replace(hour=0, minute=0, second=0, microsecond=0, tzinfo=timezone.utc).timestamp()
        )
        rows = self.executor.deal_rows()
        closed = summarize_bot_positions(rows, BOT_MAGIC, day_start, day_start + 86400)
        limits = self._new_limits()
        for c in closed:
            limits.record_trade(day, c["net_usd"])
        self.limits = limits
        return closed

    def _quote(self, symbol: str, fallback_price: float) -> dict:
        """Real bid/ask and spread (live), or a fixed 1.0 pip spread (stored data)."""
        if self.executor:
            t = self.executor.tick_info(symbol)
            point_val = 0.001 if "JPY" in symbol.upper() else 0.00001
            return {
                "bid": t["bid"],
                "ask": t["ask"],
                "spread_points": (t["ask"] - t["bid"]) / point_val,
            }
        return {"bid": fallback_price, "ask": fallback_price, "spread_points": 10.0}

    def fetch_closed_h1(self, symbol: str, count: int = 60) -> Optional[pd.DataFrame]:
        """Closed H1 candles only, with z_score and velocity added."""
        if self.executor:
            raw = self.executor.fetch_candles(symbol, "1h", count=count + 1)
            if not raw or len(raw) < 2:
                logger.warning(f"No H1 candles received from MT5 for {symbol}.")
                return None
            raw = raw[:-1]  # drop the hour still in progress
            df = pd.DataFrame(
                [
                    {
                        "time": c.timestamp,
                        "epoch": int(c.timestamp.timestamp()),
                        "open": float(c.open),
                        "high": float(c.high),
                        "low": float(c.low),
                        "close": float(c.close),
                        "volume": float(c.volume or 0.0),
                    }
                    for c in raw
                ]
            )
        else:
            from app.data.loader import load_candles
            from app.evaluation.resample import resample_m15

            raw_m15 = load_candles(symbol, "M15", part="development")
            h1, _ = resample_m15(raw_m15, "H1")
            df = h1.tail(count).reset_index(drop=True)

        _, _, z_scores = rolling_statistics(df["close"], window=self.config.lookback_bars)
        vel, _ = price_derivatives(df["close"], step=1)
        df["z_score"] = z_scores
        df["velocity"] = vel
        return df

    # ------------------------------------------------------------------
    # One cycle (runs every LOOP_SECONDS)
    # ------------------------------------------------------------------
    def run_cycle(self):
        server_dt = self._server_now()
        day = server_dt.strftime("%Y-%m-%d")
        bar_key = server_dt.replace(minute=0, second=0, microsecond=0)

        if self.live:
            self._refresh_limits(server_dt)
            if not self._sync_open_position(day):
                return

            if is_weekend_block(server_dt):
                self._handle_weekend(server_dt, bar_key, day)
                return

        if bar_key == self.last_bar_key:
            return
        self.last_bar_key = bar_key
        logger.info(f"--- New hour {bar_key:%Y-%m-%d %H:%M} (server time) ---")

        if self.active_trade is not None:
            self._manage_open_trade(day)
        if self.active_trade is None:
            self._scan_and_enter(server_dt, day)
        else:
            side = "LONG" if self.active_trade.direction == 1 else "SHORT"
            self._decide(server_dt, "ALL", "SKIPPED",
                         f"Already holding {self.active_trade.symbol} {side}")

    def _handle_weekend(self, server_dt: datetime, bar_key: datetime, day: str) -> None:
        """Close any open trade (tries again every cycle if it fails)."""
        if self.active_trade is not None:
            if self.send_orders:
                self._close_now("weekend", day)
            else:
                logger.warning("Weekend: a trade is open but this is no-orders mode. Close it by hand.")
        if bar_key != self.last_weekend_key:
            self.last_weekend_key = bar_key
            self._decide(server_dt, "ALL", "SKIPPED", "Weekend block: no new trades")

    # ------------------------------------------------------------------
    # Keep the bot's memory in step with what MT5 really has
    # ------------------------------------------------------------------
    def _sync_open_position(self, day: str) -> bool:
        positions = self.executor.bot_positions()
        if len(positions) > 1:
            logger.error(
                "More than one bot position is open. The bot is built for one. "
                "Doing nothing. Close the extra trades by hand in MT5."
            )
            return False
        pos = positions[0] if positions else None

        if self.active_trade is not None and pos is None:
            logger.info("Our trade is no longer open in MT5.")
            self._finalize_closed(day)
        elif self.active_trade is None and pos is not None:
            self._recover(pos)
        elif pos is not None and pos["sl"] > 0:
            self.active_trade.active_stop_price = pos["sl"]
        return True

    def _recover(self, pos: dict) -> None:
        """Found an open bot trade (for example after a restart)."""
        symbol = pos["symbol"]
        direction = 1 if pos["type"] == 0 else -1
        open_floor = (pos["time"] // 3600) * 3600
        highs, lows = [], []
        df = self.fetch_closed_h1(symbol, count=60)
        if df is not None:
            since = df[df["epoch"] >= open_floor]
            prior = since.iloc[:-1]
            highs, lows = list(prior["high"]), list(prior["low"])

        self.active_trade = rebuild_trade_state(
            manager=self.exit_manager,
            symbol=symbol,
            direction=direction,
            entry_price=pos["price_open"],
            broker_stop=pos["sl"],
            prior_highs=highs,
            prior_lows=lows,
            stop_pips=self.config.stop_pips,
            target_pips=self.config.target_pips,
            breakeven_trigger_pips=self.config.breakeven_trigger_pips,
            breakeven_lock_pips=self.config.breakeven_lock_pips,
            trailing_pullback_pips=self.config.trailing_pullback_pips,
            max_bars=self.config.max_hold_bars,
        )
        self.active_ticket = pos["ticket"]
        self.active_open_epoch = pos["time"]
        logger.warning(
            f"Found an open bot trade on {symbol} "
            f"({'LONG' if direction == 1 else 'SHORT'}, ticket {pos['ticket']}). "
            "Memory rebuilt from MT5."
        )

    def _finalize_closed(self, day: str) -> None:
        """Our trade is gone from MT5. Read the result, log it, clear memory."""
        st = self.active_trade
        ticket = self.active_ticket
        result = None
        for _ in range(3):
            closed = self._refresh_limits(self._server_now())
            result = next((c for c in closed if c["position_id"] == ticket), None)
            if result:
                break
            time.sleep(1)

        sym = st.symbol if st else "?"
        if result:
            net = result["net_usd"]
            reason = REASON_NAMES.get(result["reason"], str(result["reason"]))
            msg = (
                f"[{sym}] TRADE CLOSED ({reason}) | net ${net:+.2f} | "
                f"Daily PnL ${self.limits.pnl(day):+.2f}"
            )
            (logger.success if net >= 0 else logger.warning)(msg)
            append_csv(
                RESULTS_CSV,
                ["server_time", "position_id", "symbol", "reason", "net_usd", "daily_pnl_after"],
                [
                    datetime.fromtimestamp(result["close_time"], tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
                    ticket, sym, reason, f"{net:.2f}", f"{self.limits.pnl(day):.2f}",
                ],
            )
        else:
            logger.warning(f"[{sym}] Trade is closed but its result is not in MT5 history yet.")

        floor = self.limits.profit_floor(day)
        if floor is not None:
            logger.success(
                f"Daily goal reached. ${floor:.2f} is banked. "
                f"Day is at ${self.limits.pnl(day):+.2f}."
            )
        self.active_trade = None
        self.active_ticket = None

    # ------------------------------------------------------------------
    # Open trade: hourly update
    # ------------------------------------------------------------------
    def _manage_open_trade(self, day: str) -> None:
        st = self.active_trade
        sym = st.symbol
        df = self.fetch_closed_h1(sym, count=60)
        if df is None or df.empty:
            return
        bar = df.iloc[-1]
        open_floor = (self.active_open_epoch // 3600) * 3600
        if int(bar["epoch"]) < open_floor:
            return

        old_stop, old_be = st.active_stop_price, st.breakeven_active
        update = update_after_bar(st, bar_high=float(bar["high"]), bar_low=float(bar["low"]))

        if update.close_now:
            self._close_now(update.reason, day)
            return

        if update.new_stop is None:
            return

        quote = self.executor.tick_info(sym)
        margin = 0.1 * pip_size(sym)
        if not stop_is_valid(st.direction, update.new_stop, quote["bid"], quote["ask"],
                             quote["min_stop_distance"], margin):
            self._close_now("stop_inside_price", day)
            return

        res = self.executor.modify_position(self.active_ticket, sym, stop_loss=update.new_stop)
        if res.get("success"):
            logger.info(f"[{sym}] Stop moved to {update.new_stop:.5f}")
        else:
            st.active_stop_price = old_stop
            st.breakeven_active = old_be
            logger.warning(f"[{sym}] Could not move the stop: {res}")

    def _close_now(self, reason: str, day: str) -> None:
        st = self.active_trade
        res = self.executor.close_position(
            ticket=self.active_ticket,
            symbol=st.symbol,
            volume=self.config.lot_size,
            order_type="buy" if st.direction == 1 else "sell",
        )
        if res.get("success"):
            logger.info(f"[{st.symbol}] Closed by the bot ({reason}).")
            self._finalize_closed(day)
        else:
            logger.error(f"[{st.symbol}] Close FAILED ({reason}): {res}. The broker stop still protects you.")

    # ------------------------------------------------------------------
    # No open trade: look for a setup
    # ------------------------------------------------------------------
    def _scan_and_enter(self, server_dt: datetime, day: str) -> None:
        risk_usd = self.config.stop_pips * self.exit_manager.usd_per_pip
        logger.info(
            f"Daily PnL: ${self.limits.pnl(day):+.2f} / ${self.config.daily_target_usd:.2f} goal | "
            f"Losing trades: {self.limits.losses(day)}/{self.config.max_losing_trades_per_day}"
        )
        allowed, reason = self.limits.allows_new_trade(day, risk_usd)
        if not allowed:
            self._decide(server_dt, "ALL", "SKIPPED", reason)
            return

        if self.live and server_dt.minute >= ENTRY_WINDOW_MINUTES:
            self._decide(server_dt, "ALL", "SKIPPED", "Too late in this hour to enter")
            return

        if self.send_orders:
            terminal = self.executor.get_terminal_info()
            if not getattr(terminal, "trade_allowed", False):
                self._decide(server_dt, "ALL", "SKIPPED", "Algo Trading is OFF in MT5")
                return

        threshold = self.config.z_score_threshold
        candidates = []
        for sym in self.config.pairs:
            df = self.fetch_closed_h1(sym, count=60)
            if df is None or len(df) < self.config.lookback_bars + 5:
                self._decide(server_dt, sym, "SKIPPED", "Not enough candle data")
                continue

            last = df.iloc[-1]
            z = float(last["z_score"])
            vel = float(last["velocity"])
            c_open = float(last["open"])
            c_close = float(last["close"])
            if np.isnan(z) or np.isnan(vel):
                self._decide(server_dt, sym, "SKIPPED", "Z-score or velocity could not be calculated")
                continue

            if abs(z) < threshold:
                self._decide(server_dt, sym, "SKIPPED",
                             f"Not stretched enough: Z={z:+.2f}, needs {threshold} either way")
                continue

            direction = 0
            if z <= -threshold and c_close > c_open and vel > 0:
                direction = 1
            elif z >= threshold and c_close < c_open and vel < 0:
                direction = -1
            else:
                self._decide(server_dt, sym, "SKIPPED",
                             f"Stretched (Z={z:+.2f}) but price has not turned back yet")
                continue

            quote = self._quote(sym, c_close)
            guard = validate_pre_trade(
                symbol=sym,
                expected_price=c_close,
                current_price=quote["bid"],
                spread_points=quote["spread_points"],
                current_server_hour=server_dt.hour,
                max_spread_pips=self.config.max_spread_pips,
                max_deviation_pips=self.config.max_deviation_pips,
                blackout_hours=self.config.blackout_hours,
            )
            if guard.is_valid:
                candidates.append((abs(z), sym, direction, c_close, quote, guard.spread_pips, z))
            else:
                self._decide(server_dt, sym, "SKIPPED", guard.rejection_reason)

        if not candidates:
            logger.info("Scan complete: no trade this hour.")
            return

        candidates.sort(key=lambda x: x[0], reverse=True)
        best_abs_z, sym, direction, signal_price, quote, spread_pips, z = candidates[0]
        for other in candidates[1:]:
            self._decide(server_dt, other[1], "SKIPPED",
                         f"Passed, but {sym} was stronger (Z={z:+.2f})")

        dir_str = "LONG" if direction == 1 else "SHORT"
        logger.success(
            f"[{sym}] SETUP: {dir_str} (|Z|={best_abs_z:.2f}) | signal close {signal_price:.5f} | "
            f"spread {spread_pips:.1f} pips | stop {self.config.stop_pips:.0f} pips"
        )

        if not self.send_orders:
            self._decide(server_dt, sym, "WOULD_OPEN", f"{dir_str}, no order sent")
            return
        self._open_trade(sym, direction, z, signal_price, quote, spread_pips, server_dt)

    def _open_trade(self, sym: str, direction: int, z: float, signal_price: float,
                    quote: dict, spread_pips: float, server_dt: datetime) -> None:
        p = pip_size(sym)
        entry_ref = quote["ask"] if direction == 1 else quote["bid"]

        def new_state(entry: float) -> SniperTradeState:
            return self.exit_manager.init_trade(
                symbol=sym,
                direction=direction,
                entry_price=entry,
                stop_pips=self.config.stop_pips,
                target_pips=self.config.target_pips,
                breakeven_trigger_pips=self.config.breakeven_trigger_pips,
                breakeven_lock_pips=self.config.breakeven_lock_pips,
                trailing_pullback_pips=self.config.trailing_pullback_pips,
                max_bars=self.config.max_hold_bars,
            )

        planned = new_state(entry_ref)
        res = self.executor.open_order(
            symbol=sym,
            order_type="buy" if direction == 1 else "sell",
            volume=self.config.lot_size,
            stop_loss=planned.initial_stop_price,
            take_profit=0.0,
            comment="H1Sniper",
        )
        if not res.get("success"):
            self._decide(server_dt, sym, "ORDER_FAILED", str(res))
            return

        fill = float(res["price"])
        slippage_pips = direction * (fill - entry_ref) / p

        pos = next((x for x in self.executor.bot_positions() if x["symbol"] == sym), None)
        ticket = pos["ticket"] if pos else int(res["ticket"])
        open_epoch = pos["time"] if pos else int(server_dt.replace(tzinfo=timezone.utc).timestamp())

        state = new_state(fill)
        if abs(state.initial_stop_price - planned.initial_stop_price) >= 0.2 * p:
            mod = self.executor.modify_position(ticket, sym, stop_loss=state.initial_stop_price)
            if not mod.get("success"):
                state.active_stop_price = planned.initial_stop_price
                logger.warning(f"[{sym}] Could not fine-tune the stop after the fill: {mod}")

        self.active_trade = state
        self.active_ticket = ticket
        self.active_open_epoch = open_epoch

        self._decide(server_dt, sym, "OPENED",
                     f"{'LONG' if direction == 1 else 'SHORT'}, ticket {ticket}")
        logger.success(
            f"[{sym}] ORDER FILLED @ {fill:.5f} | stop {state.active_stop_price:.5f} | "
            f"slippage {slippage_pips:+.1f} pips | ticket {ticket}"
        )
        append_csv(
            ENTRIES_CSV,
            ["server_time", "ticket", "symbol", "direction", "z_score", "signal_close",
             "quoted_price", "fill_price", "slippage_pips", "spread_pips"],
            [server_dt.strftime("%Y-%m-%d %H:%M:%S"), ticket, sym, direction, f"{z:.2f}",
             f"{signal_price:.5f}", f"{entry_ref:.5f}", f"{fill:.5f}",
             f"{slippage_pips:.2f}", f"{spread_pips:.2f}"],
        )


def main():
    parser = argparse.ArgumentParser(description="H1 Sniper Trading Bot")
    parser.add_argument("--live", action="store_true",
                        help="Use live MT5 data and place REAL orders on the DEMO account")
    parser.add_argument("--no-orders", action="store_true",
                        help="With --live: read live data and show setups, but place no orders")
    parser.add_argument("--once", action="store_true", help="Run one cycle and exit")
    args = parser.parse_args()

    LOG_DIR.mkdir(parents=True, exist_ok=True)
    logger.add(BOT_LOG, rotation="5 MB")  # also save every message to a file

    bot = H1SniperBot(live=args.live, send_orders=not args.no_orders)
    if not args.live:
        mode = "STORED DATA, no orders"
    elif args.no_orders:
        mode = "LIVE DATA, no orders"
    else:
        mode = "LIVE, REAL ORDERS on the demo account"
    logger.info(f"Mode: {mode}")

    if args.once:
        bot.run_cycle()
        logger.success("Completed single cycle.")
        return

    logger.info("Bot loop started. Press Ctrl+C to stop. Open trades keep their broker stop.")
    try:
        while True:
            try:
                bot.run_cycle()
            except KeyboardInterrupt:
                raise
            except Exception as e:
                logger.exception(f"Cycle failed: {e}")
                if bot.executor:
                    try:
                        bot.executor.connect()
                    except Exception:
                        pass
            time.sleep(LOOP_SECONDS)
    except KeyboardInterrupt:
        logger.info("Bot stopped by you. If a trade is open, it keeps its broker stop.")


if __name__ == "__main__":
    main()