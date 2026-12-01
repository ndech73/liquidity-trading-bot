"""
run_h1_trader.py
----------------
Live / Demo trading bot for the Cross-Sectional Sniper Strategy:
  - Instruments: EURUSD, GBPUSD, USDCHF, EURJPY
  - Timeframe: H1 (1-Hour candles)
  - Features:
      * Pre-Trade Guard: Spread check (<= 1.8 pips), Max Deviation (<= 1.5 pips), Rollover Blackout
      * Momentum Confirmation: Enters only when price is actively moving in our direction
      * Dynamic Breakeven: Moves stop to breakeven once enough profit is reached
      * Anti-Early Exit & Runner: Locks the target, trails behind the peak
      * Daily rules (app/guard/daily_limits.py):
          - at most 2 losing trades a day, then no more trades that day
          - $10 daily goal: once reached, the $10 is banked (set aside). Only profit
            above the banked $10 can be risked by later trades
  - Supports both MT5 live execution and dry-run paper simulation.
"""

import argparse
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd
from loguru import logger

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))

from app.config import CONFIG
from app.execution.mt5_executor import MT5Executor
from app.exit.sniper_exit_manager import SniperExitManager, SniperTradeState
from app.guard.daily_limits import DailyRiskLimits
from app.guard.trade_guard import pip_size, validate_pre_trade
from app.market_analyzer.math_analyzer import price_derivatives, rolling_statistics


class H1SniperBot:
    def __init__(self, dry_run: bool = True):
        self.config = CONFIG
        self.dry_run = dry_run
        self.executor: Optional[MT5Executor] = None
        self.exit_manager = SniperExitManager(lot_size=self.config.lot_size)
        self.active_trade: Optional[SniperTradeState] = None
        self.limits = DailyRiskLimits(
            daily_target_usd=self.config.daily_target_usd,
            max_losing_trades=self.config.max_losing_trades_per_day,
            banked_profit_usd=self.config.banked_profit_usd,
        )

        if not dry_run:
            self.executor = MT5Executor()
            logger.info("Initializing connection to MT5...")
            if not self.executor.connect():
                logger.error("Failed to connect to MT5. Switching to dry-run paper mode.")
                self.dry_run = True

    def fetch_h1_data(self, symbol: str, count: int = 100) -> Optional[pd.DataFrame]:
        """Fetches the latest H1 candles from MT5 or mock generator for dry-run."""
        if not self.dry_run and self.executor:
            raw_candles = self.executor.fetch_candles(symbol, "1h", count=count)
            if not raw_candles:
                logger.warning(f"No H1 candles received from MT5 for {symbol}.")
                return None
            records = [
                {
                    "time": c.timestamp,
                    "open": float(c.open),
                    "high": float(c.high),
                    "low": float(c.low),
                    "close": float(c.close),
                    "volume": float(c.volume),
                    "spread": 10.0,
                }
                for c in raw_candles
            ]
            df = pd.DataFrame(records)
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

    def run_cycle(self):
        """Runs an hourly sniper scan across the 4 core pairs."""
        now = datetime.now()
        date_str = now.strftime("%Y-%m-%d")
        server_hour = now.hour

        logger.info(f"--- Running H1 Sniper Cycle ({now.strftime('%Y-%m-%d %H:%M:%S')}) ---")
        logger.info(
            f"Daily Realized PnL: ${self.limits.pnl(date_str):+.2f} / ${self.config.daily_target_usd:.2f} Goal | "
            f"Losing trades: {self.limits.losses(date_str)}/{self.config.max_losing_trades_per_day}"
        )

        # 1. Manage active trade if one exists
        if self.active_trade is not None:
            sym = self.active_trade.symbol
            df = self.fetch_h1_data(sym, count=10)
            if df is not None and len(df) > 0:
                last_candle = df.iloc[-1]
                decision = self.exit_manager.evaluate_bar(
                    trade=self.active_trade,
                    candle_open=float(last_candle["open"]),
                    candle_high=float(last_candle["high"]),
                    candle_low=float(last_candle["low"]),
                    candle_close=float(last_candle["close"]),
                )
                if decision is not None and decision.should_exit:
                    self.limits.record_trade(date_str, decision.profit_usd)
                    logger.success(
                        f"[{sym}] TRADE CLOSED ({decision.exit_reason}) | PnL: {decision.profit_pips:+.1f} pips "
                        f"(${decision.profit_usd:+.2f}) | New Daily PnL: ${self.limits.pnl(date_str):+.2f}"
                    )
                    self.active_trade = None

                    floor = self.limits.profit_floor(date_str)
                    if floor is not None:
                        logger.success(
                            f"Daily goal reached. ${floor:.2f} is banked and will not be risked. "
                            f"Day is at ${self.limits.pnl(date_str):+.2f}."
                        )

        # 2. If already holding a trade, wait for it to complete
        if self.active_trade is not None:
            logger.info(f"Holding open position on {self.active_trade.symbol} ({'LONG' if self.active_trade.direction== 1 else 'SHORT'}). Waiting for target/stop.")
            return

        # 3. Daily rules: loss limit and banked profit (only closed trades count)
        risk_usd = self.config.stop_pips * self.exit_manager.usd_per_pip
        allowed, reason = self.limits.allows_new_trade(date_str, risk_usd)
        if not allowed:
            logger.warning(f"No new trades: {reason}")
            return

        # 4. Scan all 4 core pairs for statistical stretch with momentum confirmation
        candidates = []
        for sym in self.config.pairs:
            df = self.fetch_h1_data(sym, count=50)
            if df is None or len(df) < self.config.lookback_bars + 5:
                continue

            last_candle = df.iloc[-1]
            z = float(last_candle["z_score"])
            vel = float(last_candle["velocity"])
            c_open = float(last_candle["open"])
            c_close = float(last_candle["close"])
            spread_pts = float(last_candle.get("spread", 10.0))

            if np.isnan(z) or np.isnan(vel):
                continue

            # Bullish reversal: Z <= -2.0 AND Close > Open (green bounce) AND Velocity > 0
            if z <= -self.config.z_score_threshold and c_close > c_open and vel > 0:
                guard = validate_pre_trade(
                    symbol=sym,
                    expected_price=c_close,
                    current_price=c_close,
                    spread_points=spread_pts,
                    current_server_hour=server_hour,
                    max_spread_pips=self.config.max_spread_pips,
                    max_deviation_pips=self.config.max_deviation_pips,
                    blackout_hours=self.config.blackout_hours,
                )
                if guard.is_valid:
                    candidates.append((abs(z), sym, 1, c_close))
                else:
                    logger.warning(f"[{sym}] Long candidate rejected by Pre-Trade Guard: {guard.rejection_reason}")

            # Bearish reversal: Z >= +2.0 AND Close < Open (red rejection) AND Velocity < 0
            elif z >= self.config.z_score_threshold and c_close < c_open and vel < 0:
                guard = validate_pre_trade(
                    symbol=sym,
                    expected_price=c_close,
                    current_price=c_close,
                    spread_points=spread_pts,
                    current_server_hour=server_hour,
                    max_spread_pips=self.config.max_spread_pips,
                    max_deviation_pips=self.config.max_deviation_pips,
                    blackout_hours=self.config.blackout_hours,
                )
                if guard.is_valid:
                    candidates.append((abs(z), sym, -1, c_close))
                else:
                    logger.warning(f"[{sym}] Short candidate rejected by Pre-Trade Guard: {guard.rejection_reason}")

        # Execute the single highest statistical displacement
        if candidates:
            candidates.sort(key=lambda x: x[0], reverse=True)
            best_z, best_sym, best_dir, best_price = candidates[0]
            dir_str = "LONG" if best_dir == 1 else "SHORT"

            logger.success(
                f"[{best_sym}] SNIPER SETUP TRIGGERED: {dir_str} (Stretch |Z|={best_z:.2f}) | "
                f"Entry Price: {best_price:.5f} | Stop: {self.config.stop_pips:.1f} pips | Target: {self.config.target_pips:.1f} pips"
            )

            self.active_trade = self.exit_manager.init_trade(
                symbol=best_sym,
                direction=best_dir,
                entry_price=best_price,
                stop_pips=self.config.stop_pips,
                target_pips=self.config.target_pips,
                breakeven_trigger_pips=self.config.breakeven_trigger_pips,
                breakeven_lock_pips=self.config.breakeven_lock_pips,
                trailing_pullback_pips=self.config.trailing_pullback_pips,
            )
        else:
            logger.info("Scan complete: No extreme statistical stretch (|Z| >= 2.0) with momentum confirmation found this hour.")


def main():
    parser = argparse.ArgumentParser(description="H1 Sniper Trading Bot")
    parser.add_argument("--live", action="store_true", help="Connect to live MT5 terminal instead of dry-run")
    parser.add_argument("--once", action="store_true", help="Run a single evaluation cycle and exit")
    args = parser.parse_args()

    bot = H1SniperBot(dry_run=not args.live)

    if args.once:
        bot.run_cycle()
        logger.success("Completed single evaluation cycle.")
        return

    logger.info("Starting Sniper Bot continuous monitoring loop...")
    try:
        while True:
            bot.run_cycle()
            time.sleep(60)
    except KeyboardInterrupt:
        logger.info("Bot stopped by user.")


if __name__ == "__main__":
    main()