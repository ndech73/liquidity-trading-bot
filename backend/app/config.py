"""
config.py
---------
Production configuration for the Cross-Sectional Sniper Bot:
  - Instruments: 10 pairs (EURUSD, GBPUSD, USDCHF, EURJPY, USDJPY, USDCAD,
    NZDUSD, AUDUSD, EURGBP, GBPJPY)
  - Timeframe: H1 (1-Hour candles)
  - Lot Size: 0.01 standard lots ($0.10 per pip)
  - Stop Loss: 15 pips   = $1.50 per losing trade
  - Profit Target: 30 pips = $3.00 per winning trade
  - Daily rules: at most 2 losing trades a day, then no more trades that day
  - Daily goal: $10.00. Profit above it is welcome, but not required.
    Once $10 is reached, a profit floor protects the day (see daily_limits.py)
  - Pre-Trade Guard: Spread <= 1.8 pips, Max Deviation <= 1.5 pips, Rollover blackout

The dollar values above are right only for lot 0.01 and USD-quoted pairs.
If you change lot_size, change the pip numbers too.
"""

from dataclasses import dataclass
from typing import Tuple


@dataclass(frozen=True)
class BotConfig:
    # Portfolio Scope: the original 4 pairs, then the 6 added on 2026-12-02
    pairs: Tuple[str, ...] = (
        "EURUSD", "GBPUSD", "USDCHF", "EURJPY",
        "USDJPY", "USDCAD", "NZDUSD", "AUDUSD", "EURGBP", "GBPJPY",
    )
    timeframe: str = "H1"
    candle_minutes: int = 60

    # Analyzer & Reference Boundary
    lookback_bars: int = 24           # 24 hours on H1
    z_score_threshold: float = 2.0    # Statistical stretch |Z| >= 2.0

    # Pre-Trade Guard
    max_spread_pips: float = 1.8      # Maximum allowed spread in pips
    max_deviation_pips: float = 1.5   # Maximum allowed price deviation / slippage
    blackout_hours: Tuple[int, ...] = (0, 1)  # Server hours 0 and 1 (midnight rollover)

    # Risk & Sizing Geometry
    lot_size: float = 0.01            # 0.01 lot ($0.10 per pip)
    stop_pips: float = 15.0           # 15-pip stop loss (-$1.50 per losing trade)
    target_pips: float = 30.0         # 30-pip target (+$3.00 per winning trade)

    # Daily rules
    daily_target_usd: float = 10.0        # Goal. Above it is fine, below it is fine
    max_losing_trades_per_day: int = 2    # After 2 losing trades: no trading that day
    banked_profit_usd: float = 10.0       # Once the goal is hit, this much is set aside and never risked

    # Breakeven & Runner Trailing (same shape as before, scaled to the 30-pip target)
    breakeven_trigger_pips: float = 18.0  # Move stop to breakeven once +18 pips reached
    breakeven_lock_pips: float = 3.0      # Lock in +3 pips at breakeven
    trailing_pullback_pips: float = 15.0  # Trail 15 pips behind peak once target reached
    max_hold_bars: int = 24               # Time limit: 24 hours


# Default production instance
CONFIG = BotConfig()