"""
config.py
---------
Production configuration for the $10/Day Cross-Sectional Sniper Bot:
  - Instruments: The 4 Core Profitable Pairs (EURUSD, GBPUSD, USDCHF, EURJPY)
  - Timeframe: H1 (1-Hour candles)
  - Daily Target: $10.00 daily profit circuit breaker
  - Lot Size: 0.10 standard lots ($1.00/pip)
  - Invalidation Stop: Strict 10.0 pips (-$10.00)
  - Profit Target: 10.0 pips minimum ($10.00)
  - Breakeven Strategy: +6.0 pips profit triggers stop move to +1.0 pip
  - Anti-Early Exit: Floor locked at +10 pips, trails 5 pips from peak
  - Pre-Trade Guard: Spread <= 1.8 pips, Max Deviation <= 1.5 pips, Rollover blackout
"""

from dataclasses import dataclass
from typing import Tuple


@dataclass(frozen=True)
class BotConfig:
    # Portfolio Scope: The 4 Core Pairs
    pairs: Tuple[str, ...] = ("EURUSD", "GBPUSD", "USDCHF", "EURJPY")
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
    lot_size: float = 0.10            # 0.10 lot ($1.00 per pip)
    stop_pips: float = 10.0           # Strict 10-pip stop loss (-$10.00 risk)
    target_pips: float = 10.0         # 10-pip minimum target ($10.00 profit)
    daily_target_usd: float = 10.0    # Daily profit circuit breaker

    # Breakeven & Runner Trailing
    breakeven_trigger_pips: float = 6.0   # Move stop to breakeven once +6 pips reached
    breakeven_lock_pips: float = 1.0      # Lock in +1.0 pip at breakeven
    trailing_pullback_pips: float = 5.0   # Trail 5 pips behind peak once target reached
    max_hold_bars: int = 24               # Time limit: 24 hours


# Default production instance
CONFIG = BotConfig()
