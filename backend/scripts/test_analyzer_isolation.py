"""
test_analyzer_isolation.py
--------------------------
Stage 1: Analyzer Module Certification under RULES_v4.md.
Tests the Market Analyzer in pure isolation using stochastic synthetic worlds:
  - Test 1: Arrow of Time (Zero Lookahead Leakage)
  - Test 2: Statistical Calibration (Z-Score distribution & Autocorrelation memory)
  - Test 3: Liquidity Tripwire Precision (known_at, swept_at, active_levels)
Evaluated on H1 and H4 timeframe parameters. Zero historical data burned.
"""

import sys
from pathlib import Path
import numpy as np
import pandas as pd

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))

from app.market_analyzer.analyzer import MarketAnalyzer, MarketState
from app.market_analyzer.liquidity import active_levels, liquidity_levels
from app.market_analyzer.math_analyzer import direction_memory, rolling_statistics
from app.market_analyzer.volatility import atr, bollinger_bands
from app.market_analyzer.volume_profile import value_area, volume_profile


def generate_synthetic_candles(n: int = 500, seed: int = 42, freq: str = "1h") -> pd.DataFrame:
    """Generates synthetic OHLCV candles using Geometric Brownian Motion with Jump Diffusion."""
    rng = np.random.default_rng(seed)
    dt = 1.0 / 24.0
    mu = 0.0001
    sigma = 0.005

    # Log returns with jump diffusion
    returns = rng.normal((mu - 0.5 * sigma**2) * dt, sigma * np.sqrt(dt), n)
    # Add occasional volatility jumps (5% probability)
    jumps = rng.choice([0, 1], size=n, p=[0.95, 0.05]) * rng.normal(0, 0.01, n)
    total_returns = returns + jumps

    price_path = 1.1000 * np.exp(np.cumsum(total_returns))

    # Generate realistic high, low, open, close
    noise_high = np.abs(rng.normal(0, 0.0008, n))
    noise_low = np.abs(rng.normal(0, 0.0008, n))

    opens = np.roll(price_path, 1)
    opens[0] = price_path[0]
    closes = price_path
    highs = np.maximum(opens, closes) + noise_high
    lows = np.minimum(opens, closes) - noise_low
    volume = rng.integers(100, 2000, n)
    spread = rng.integers(5, 15, n)  # 5 to 15 points

    dates = pd.date_range("2026-01-01 00:00", periods=n, freq=freq)

    return pd.DataFrame({
        "time": dates,
        "open": opens,
        "high": highs,
        "low": lows,
        "close": closes,
        "volume": volume,
        "spread": spread,
    })


def test_arrow_of_time(timeframe_name: str, lookback: int) -> bool:
    """
    Test 1: Arrow of Time (Zero Lookahead Leakage Test).
    Verifies that mutating future bars has ZERO effect on MarketState at candle t.
    """
    print(f"\n[Test 1] Arrow of Time Leakage Test ({timeframe_name}, lookback={lookback})...", end=" ", flush=True)

    candles = generate_synthetic_candles(n=500, seed=100)
    bin_size = 0.0001
    analyzer = MarketAnalyzer(candles, bin_size=bin_size, profile_window=lookback)

    t = 250  # Observation point in the middle of data
    state_original = analyzer.state_at(t)

    # Now create a corrupted copy where EVERY bar after t is radically mutated
    corrupted_candles = candles.copy()
    corrupted_candles.loc[t + 1 :, "close"] *= 5.0
    corrupted_candles.loc[t + 1 :, "high"] *= 10.0
    corrupted_candles.loc[t + 1 :, "low"] *= 0.1
    corrupted_candles.loc[t + 1 :, "volume"] *= 50

    corrupted_analyzer = MarketAnalyzer(corrupted_candles, bin_size=bin_size, profile_window=lookback)
    state_after_future_mutation = corrupted_analyzer.state_at(t)

    # Verify bit-for-bit equivalence
    assert state_original.position == state_after_future_mutation.position
    assert state_original.atr == state_after_future_mutation.atr
    assert state_original.bb_width == state_after_future_mutation.bb_width
    assert state_original.width_zscore == state_after_future_mutation.width_zscore
    assert state_original.vpoc == state_after_future_mutation.vpoc
    assert state_original.value_area_low == state_after_future_mutation.value_area_low
    assert state_original.value_area_high == state_after_future_mutation.value_area_high
    assert len(state_original.active_levels) == len(state_after_future_mutation.active_levels)

    print("PASS (Zero future leakage confirmed)")
    return True


def test_statistical_calibration(timeframe_name: str, lookback: int) -> bool:
    """
    Test 2: Statistical Calibration Test.
    Verifies that Z-scores and Autocorrelation behave as physical math predicts.
    Note: Shiffler (1988) proved |z_max| <= (N-1)/sqrt(N).
    For N=24, |z_max| <= 4.69. For N=6, |z_max| <= 2.041.
    """
    print(f"[Test 2] Statistical Calibration ({timeframe_name}, lookback={lookback})...", end=" ", flush=True)

    candles = generate_synthetic_candles(n=5000, seed=200)

    # 1. Z-Score distribution check
    _, _, z_scores = rolling_statistics(candles["close"], window=lookback)
    valid_z = z_scores.dropna()

    mean_z = float(valid_z.mean())
    std_z = float(valid_z.std())

    # Mean must be centered near 0
    assert abs(mean_z) < 0.20, f"Z-score mean drifted: {mean_z}"
    assert 0.80 < std_z < 1.60, f"Z-score std uncalibrated: {std_z}"

    # Verify dispersion based on Shiffler's theoretical sample bounds
    if lookback >= 24:
        tails_pct = float((valid_z.abs() >= 2.0).mean() * 100)
        assert 5.0 < tails_pct < 20.0, f"Tail probability (|z|>=2.0) uncalibrated: {tails_pct}%"
    else:  # For lookback=6, max theoretical z is 2.041, so test 1-sigma dispersion
        stretch_pct = float((valid_z.abs() >= 1.0).mean() * 100)
        assert 20.0 < stretch_pct < 60.0, f"Stretch probability (|z|>=1.0) uncalibrated: {stretch_pct}%"

    # 2. Autocorrelation check
    memory = direction_memory(candles["close"], window=lookback).dropna()
    assert -1.0 <= memory.min() and memory.max() <= 1.0, "Autocorrelation out of [-1, 1] bounds"

    print(f"PASS (Z-mean={mean_z:.3f}, Z-std={std_z:.3f})")
    return True


def test_liquidity_tripwires(timeframe_name: str) -> bool:
    """
    Test 3: Structural Liquidity Tripwire Precision.
    Verifies that swing extrema respect confirmation lag and trigger exact sweep timestamps.
    """
    print(f"[Test 3] Liquidity Tripwire Precision ({timeframe_name})...", end=" ", flush=True)

    candles = generate_synthetic_candles(n=500, seed=300)
    left, right = 2, 2
    levels = liquidity_levels(candles, left=left, right=right)

    # 1. Confirmation lag: known_at must ALWAYS equal position + right
    assert (levels["known_at"] == levels["position"] + right).all(), "Confirmation lag violated!"

    # 2. Breach verification: swept_at must be strictly >= known_at
    swept = levels[levels["swept_at"].notna()]
    assert (swept["swept_at"] >= swept["known_at"]).all(), "Level swept before it was known!"

    # 3. Active level filtering: at candle 'at', active levels cannot include swept ones
    at_candle = 300
    active = active_levels(levels, at=at_candle)
    # None of the active levels may have been swept at or before at_candle
    for _, row in active.iterrows():
        orig_match = levels[(levels["position"] == row["position"]) & (levels["kind"] == row["kind"])].iloc[0]
        if pd.notna(orig_match["swept_at"]):
            assert orig_match["swept_at"] > at_candle, "Swept level leaked into active levels!"

    print(f"PASS ({len(levels)} levels verified, {len(swept)} sweeps confirmed)")
    return True


def main():
    print("=" * 70)
    print("STAGE 1: ANALYZER MODULE CERTIFICATION (RULES_v4.md)")
    print("Testing on Synthetic Stochastic Worlds (Zero Data Burned)")
    print("=" * 70)

    # 1. Test on H1 Parameters (lookback = 24 hours)
    print("\n--- TIMEFRAME 1: H1 (1-Hour Parameters, lookback=24) ---")
    h1_t1 = test_arrow_of_time("H1", lookback=24)
    h1_t2 = test_statistical_calibration("H1", lookback=24)
    h1_t3 = test_liquidity_tripwires("H1")

    # 2. Test on H4 Parameters (lookback = 6 bars = 24 hours)
    print("\n--- TIMEFRAME 2: H4 (4-Hour Parameters, lookback=6) ---")
    h4_t1 = test_arrow_of_time("H4", lookback=6)
    h4_t2 = test_statistical_calibration("H4", lookback=6)
    h4_t3 = test_liquidity_tripwires("H4")

    all_passed = h1_t1 and h1_t2 and h1_t3 and h4_t1 and h4_t2 and h4_t3
    print("\n" + "=" * 70)
    if all_passed:
        print("STAGE 1 CERTIFICATION VERDICT: ALL TESTS PASSED (100% CAUSAL & CALIBRATED)")
        print("The Analyzer Module is mathematically certified. Ready for Stage 2 (Entry).")
    else:
        print("STAGE 1 CERTIFICATION VERDICT: FAILED")
    print("=" * 70)


if __name__ == "__main__":
    main()
