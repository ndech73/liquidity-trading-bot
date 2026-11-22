"""
trade_guard.py
--------------
Pre-trade validation module:
Checks spread, maximum price deviation (slippage/gap), and rollover blackout
before ANY trade order is executed.
"""

from dataclasses import dataclass
from typing import Optional, Tuple
import numpy as np


@dataclass(frozen=True)
class GuardCheckResult:
    is_valid: bool
    spread_pips: float
    deviation_pips: float
    rejection_reason: Optional[str] = None


def pip_size(symbol: str) -> float:
    """Returns 0.01 for JPY pairs and 0.0001 for all other currency pairs."""
    return 0.01 if "JPY" in symbol.upper() else 0.0001


def check_spread(
    symbol: str,
    spread_points: float,
    max_spread_pips: float = 1.8,
) -> Tuple[bool, float]:
    """
    Checks if current broker spread is within acceptable pip limits.
    MT5 spread column is given in points (1 point = 0.1 pip for 5-digit brokers).
    """
    p_size = pip_size(symbol)
    point_val = 0.001 if "JPY" in symbol.upper() else 0.00001
    spread_in_price = spread_points * point_val
    spread_pips = spread_in_price / p_size

    is_ok = spread_pips <= max_spread_pips
    return is_ok, float(spread_pips)


def check_price_deviation(
    symbol: str,
    expected_price: float,
    current_price: float,
    max_deviation_pips: float = 1.5,
) -> Tuple[bool, float]:
    """
    Checks if current market price has deviated (slipped or gapped) too far
    from the expected signal price before entry.
    """
    p_size = pip_size(symbol)
    deviation_price = abs(current_price - expected_price)
    deviation_pips = deviation_price / p_size

    is_ok = deviation_pips <= max_deviation_pips
    return is_ok, float(deviation_pips)


def validate_pre_trade(
    symbol: str,
    expected_price: float,
    current_price: float,
    spread_points: float,
    current_server_hour: int,
    max_spread_pips: float = 1.8,
    max_deviation_pips: float = 1.5,
    blackout_hours: Tuple[int, ...] = (0, 1),
) -> GuardCheckResult:
    """
    Master Pre-Trade Gatekeeper:
    Verifies spread, price slippage deviation, and rollover hours.
    Returns GuardCheckResult with is_valid=True only if ALL checks pass.
    """
    # 1. Rollover blackout hour check
    if current_server_hour in blackout_hours:
        return GuardCheckResult(
            is_valid=False,
            spread_pips=0.0,
            deviation_pips=0.0,
            rejection_reason=f"Rollover blackout hour active ({current_server_hour:02d}:00 server time)",
        )

    # 2. Spread tolerance check
    spread_ok, spread_pips = check_spread(
        symbol=symbol,
        spread_points=spread_points,
        max_spread_pips=max_spread_pips,
    )
    if not spread_ok:
        return GuardCheckResult(
            is_valid=False,
            spread_pips=spread_pips,
            deviation_pips=0.0,
            rejection_reason=f"Spread too wide: {spread_pips:.1f} pips > {max_spread_pips:.1f} pips max",
        )

    # 3. Maximum price deviation check
    dev_ok, dev_pips = check_price_deviation(
        symbol=symbol,
        expected_price=expected_price,
        current_price=current_price,
        max_deviation_pips=max_deviation_pips,
    )
    if not dev_ok:
        return GuardCheckResult(
            is_valid=False,
            spread_pips=spread_pips,
            deviation_pips=dev_pips,
            rejection_reason=f"Price deviation/slippage exceeded: {dev_pips:.1f} pips > {max_deviation_pips:.1f} pips max",
        )

    return GuardCheckResult(
        is_valid=True,
        spread_pips=spread_pips,
        deviation_pips=dev_pips,
        rejection_reason=None,
    )
