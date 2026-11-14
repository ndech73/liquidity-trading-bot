import numpy as np
import pandas as pd
import pytest
from app.breakout_v3.signals import build_signals


def make_clean_candles(n: int, base_price: float = 1.1000, daily_range: float = 0.0050) -> pd.DataFrame:
    times = pd.date_range("2020-01-01", periods=n, freq="D")
    opens = np.full(n, base_price)
    highs = base_price + daily_range / 2
    lows = base_price - daily_range / 2
    closes = np.full(n, base_price)
    return pd.DataFrame(
        {
            "time": times,
            "open": opens,
            "high": np.full(n, highs),
            "low": np.full(n, lows),
            "close": closes,
            "volume": np.full(n, 1000.0),
            "spread": np.full(n, 10.0),
        }
    )


def test_no_signal_before_enough_history():
    # Squeeze requires 20 earlier candles, so first S is at index 20.
    # Compression requires 252 consecutive S values, so first compressed candle is at index 20 + 252 - 1 = 271.
    candles = make_clean_candles(271)  # indices 0 to 270 (271 candles total)
    sigs = build_signals(candles, entry_range=20, squeeze_history=252)

    # Day 270 cannot have 252 S values (it only has 251 S values from index 20 to 270)
    assert not sigs["compressed"].any()
    assert (sigs["signal"] == 0).all()

    # Day 271 (272nd candle) has exactly 252 S values
    candles_272 = make_clean_candles(272)
    sigs_272 = build_signals(candles_272, entry_range=20, squeeze_history=252)
    # The 252nd S value exists at index 271
    assert sigs_272["squeeze"].iloc[271] > 0
    # Because all 252 S values are equal, rank share is 252/252 = 1.0 > 0.20, so not compressed
    assert not sigs_272["compressed"].iloc[271]


def test_squeeze_compressed_vs_uncompressed():
    # 280 candles total.
    # First 270 candles have wide range (0.0200).
    # Then candles from 271 onwards have narrow range (0.0010).
    candles = make_clean_candles(280, base_price=1.1000, daily_range=0.0200)

    # Change candles 270..275 to be very tight
    for idx in range(250, 280):
        candles.loc[idx, "high"] = 1.1005
        candles.loc[idx, "low"] = 1.0995

    sigs = build_signals(candles, entry_range=20, squeeze_history=252, squeeze_cutoff=0.20)
    # At index 275, recent 20-day range is 0.0010 vs past 230 days of 0.0200 -> compressed!
    assert bool(sigs["compressed"].iloc[275]) is True


def test_exact_20_percent_boundary():
    # Test boundary with entry_range=2, squeeze_history=10, squeeze_cutoff=0.20
    # First S is at index 2.
    # With entry_range=2, candles 10, 11, 12 narrow give 2 narrow S values at index 12 and 13.
    # At index 13, rolling window of 10 S values (indices 4..13) has 8 wide, 2 narrow.
    # 2 / 10 = 0.20 <= 0.20 -> compressed is True!
    candles = make_clean_candles(20, daily_range=0.0100)
    for idx in [10, 11, 12]:
        candles.loc[idx, "high"] = 1.1010
        candles.loc[idx, "low"] = 1.0990

    sigs = build_signals(candles, entry_range=2, squeeze_history=10, squeeze_cutoff=0.20)
    assert bool(sigs["compressed"].iloc[13]) is True

    # With 4 narrow candles (10, 11, 12, 13), index 14 has 3 narrow S values out of 10 (30%).
    # 3 / 10 = 0.30 > 0.20 -> compressed is False!
    candles.loc[13, "high"] = 1.1010
    candles.loc[13, "low"] = 1.0990
    sigs2 = build_signals(candles, entry_range=2, squeeze_history=10, squeeze_cutoff=0.20)
    assert bool(sigs2["compressed"].iloc[14]) is False


def test_signals_long_and_short():
    n = 280
    candles = make_clean_candles(n, base_price=1.1000, daily_range=0.0200)
    # Compress from day 250
    for idx in range(250, 275):
        candles.loc[idx, "high"] = 1.1005
        candles.loc[idx, "low"] = 1.0995
        candles.loc[idx, "close"] = 1.1000

    # Day 274 is compressed. Make day 274 break out HIGHER than H(274)
    h_274 = candles.loc[254:273, "high"].max()
    candles.loc[274, "close"] = h_274 + 0.0050  # Bullish breakout

    sigs = build_signals(candles, entry_range=20, squeeze_history=252)
    assert sigs["signal"].iloc[274] == 1  # Long signal!

    # Now make day 274 break out LOWER than L(274)
    l_274 = candles.loc[254:273, "low"].min()
    candles.loc[274, "close"] = l_274 - 0.0050  # Bearish breakout
    sigs_short = build_signals(candles, entry_range=20, squeeze_history=252)
    assert sigs_short["signal"].iloc[274] == -1  # Short signal!


def test_no_lookahead():
    # 400 candles with random walk
    rng = np.random.default_rng(seed=42)
    n = 400
    times = pd.date_range("2020-01-01", periods=n, freq="D")
    changes = rng.normal(0, 0.0050, n)
    closes = 1.1000 + np.cumsum(changes)
    highs = closes + np.abs(rng.normal(0, 0.0030, n))
    lows = closes - np.abs(rng.normal(0, 0.0030, n))
    opens = closes + rng.normal(0, 0.0010, n)

    candles = pd.DataFrame(
        {
            "time": times,
            "open": opens,
            "high": highs,
            "low": lows,
            "close": closes,
            "volume": 1000.0,
            "spread": 10.0,
        }
    )

    base_sigs = build_signals(candles, entry_range=20, squeeze_history=252)

    # Change EVERY candle after day i = 300
    i = 300
    tampered_candles = candles.copy()
    for j in range(i + 1, n):
        tampered_candles.loc[j, "open"] = 2.5000 + j
        tampered_candles.loc[j, "high"] = 2.6000 + j
        tampered_candles.loc[j, "low"] = 2.4000 + j
        tampered_candles.loc[j, "close"] = 2.5500 + j

    tampered_sigs = build_signals(tampered_candles, entry_range=20, squeeze_history=252)

    # Verify signals up to and including day i are 100% IDENTICAL
    pd.testing.assert_series_equal(base_sigs["signal"].iloc[: i + 1], tampered_sigs["signal"].iloc[: i + 1])
    pd.testing.assert_series_equal(base_sigs["compressed"].iloc[: i + 1], tampered_sigs["compressed"].iloc[: i + 1])
    pd.testing.assert_series_equal(base_sigs["squeeze"].iloc[: i + 1], tampered_sigs["squeeze"].iloc[: i + 1])
