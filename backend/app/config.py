"""
config.py
---------
Settings for the H1 sniper bot.

  - 10 pairs, H1 candles, lot 0.01
  - Stop 15 pips, target 30 pips (about $0.10 per pip on USD-quoted pairs;
    other pairs differ)
  - At most 2 losing trades a day, $10 daily goal
  - At most 2 open trades, which must not share a currency
  - Overnight trades allowed, weekend trades not
"""

from dataclasses import dataclass
from typing import Tuple


@dataclass(frozen=True)
class BotConfig:
    # Pairs and timeframe
    pairs: Tuple[str, ...] = (
        "EURUSD", "GBPUSD", "USDCHF", "EURJPY",
        "USDJPY", "USDCAD", "NZDUSD", "AUDUSD", "EURGBP", "GBPJPY",
    )
    timeframe: str = "H1"
    candle_minutes: int = 60

    # Entry rule
    lookback_bars: int = 24
    z_score_threshold: float = 2.0

    # Pre-trade guard
    max_spread_pips: float = 1.8
    max_deviation_pips: float = 1.5
    blackout_hours: Tuple[int, ...] = (0, 1)  # server time

    # Size, stop, target
    lot_size: float = 0.01
    stop_pips: float = 15.0
    target_pips: float = 30.0

    # Daily rules
    daily_target_usd: float = 10.0
    max_losing_trades_per_day: int = 2
    banked_profit_usd: float = 10.0

    # Open trades
    max_open_trades: int = 2

    # Weekend rule (server time)
    friday_no_new_hour: int = 20
    friday_close_hour: int = 22

    # Exit
    breakeven_trigger_pips: float = 18.0
    breakeven_lock_pips: float = 3.0
    trailing_pullback_pips: float = 15.0
    max_hold_bars: int = 24


CONFIG = BotConfig()