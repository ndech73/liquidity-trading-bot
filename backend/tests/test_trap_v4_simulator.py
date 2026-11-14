"""
test_trap_v4_simulator.py
-------------------------
Unit tests for app.trap_v4.simulator using made-up candles with known answers.
"""

import numpy as np
import pandas as pd
import pytest

from app.trap_v4.simulator import simulate_pair


def make_h4_candles(
    n: int = 15,
    base_price: float = 1.1000,
    daily_range: float = 0.0100,
    start_time: str = "2023-01-02 00:00:00",
) -> pd.DataFrame:
    rows = []
    t = pd.Timestamp(start_time)
    for i in range(n):
        rows.append({
            "time": t + pd.Timedelta(hours=4 * i),
            "open": base_price,
            "high": base_price + daily_range / 2,
            "low": base_price - daily_range / 2,
            "close": base_price,
            "volume": 100,
            "spread_first": 10.0,
            "spread_worst": 15.0,
            "spread": 15.0,
        })
    return pd.DataFrame(rows)


def test_stop_first_long():
    """Candle touching both stop and target exits on stop_loss with both_triggered=True."""
    candles = make_h4_candles(10)
    signals = pd.Series([0] * 10)
    signals.iloc[0] = 1  # Long signal
    atr_vals = pd.Series([0.0100] * 10)

    # Entry at candle 1 open (1.1000). Stop is 1.1000 - 1.5*0.01 = 1.0850.
    # Target is 1.1000 + 1.5*0.01 = 1.1150.
    # Candle 1 has low 1.0840 (stop hit) AND high 1.1160 (target hit).
    candles.loc[1, "low"] = 1.0840
    candles.loc[1, "high"] = 1.1160

    df = simulate_pair("EURUSD", candles, signals, atr_vals)
    assert len(df) == 1
    trade = df.iloc[0]
    assert trade["exit_reason"] == "stop_loss"
    assert trade["exit_pos"] == 1
    assert trade["exit_price"] == pytest.approx(1.0850)
    assert bool(trade["both_triggered_on_exit"]) is True


def test_stop_first_short():
    """Short trade touching both stop and target exits on stop_loss with both_triggered=True."""
    candles = make_h4_candles(10)
    signals = pd.Series([0] * 10)
    signals.iloc[0] = -1  # Short signal
    atr_vals = pd.Series([0.0100] * 10)

    # Entry at candle 1 open (1.1000). Stop is 1.1000 + 1.5*0.01 = 1.1150.
    # Target is 1.1000 - 1.5*0.01 = 1.0850.
    candles.loc[1, "high"] = 1.1160
    candles.loc[1, "low"] = 1.0840

    df = simulate_pair("EURUSD", candles, signals, atr_vals)
    assert len(df) == 1
    trade = df.iloc[0]
    assert trade["exit_reason"] == "stop_loss"
    assert trade["exit_pos"] == 1
    assert trade["exit_price"] == pytest.approx(1.1150)
    assert bool(trade["both_triggered_on_exit"]) is True


def test_open_past_stop():
    """Candle opening past the stop fills at the open."""
    candles = make_h4_candles(10)
    signals = pd.Series([0] * 10)
    signals.iloc[0] = 1  # Long
    atr_vals = pd.Series([0.0100] * 10)

    # Entry at candle 1 (open 1.1000). Stop is 1.0850.
    # Candle 1 is quiet. Candle 2 opens at 1.0800 (past stop).
    candles.loc[1, "open"] = 1.1000
    candles.loc[1, "high"] = 1.1010
    candles.loc[1, "low"] = 1.0990
    candles.loc[1, "close"] = 1.1000

    candles.loc[2, "open"] = 1.0800
    candles.loc[2, "high"] = 1.0810
    candles.loc[2, "low"] = 1.0780
    candles.loc[2, "close"] = 1.0790

    df = simulate_pair("EURUSD", candles, signals, atr_vals)
    assert len(df) == 1
    trade = df.iloc[0]
    assert trade["exit_reason"] == "stop_loss"
    assert trade["exit_pos"] == 2
    assert trade["exit_price"] == pytest.approx(1.0800)


def test_target_hit_long():
    """Long trade hitting target fills at target price."""
    candles = make_h4_candles(10)
    signals = pd.Series([0] * 10)
    signals.iloc[0] = 1
    atr_vals = pd.Series([0.0100] * 10)

    # Target is 1.1000 + 0.0150 = 1.1150. Candle 1 high reaches 1.1160, low 1.0960 (no stop).
    candles.loc[1, "high"] = 1.1160
    candles.loc[1, "low"] = 1.0960

    df = simulate_pair("EURUSD", candles, signals, atr_vals)
    assert len(df) == 1
    trade = df.iloc[0]
    assert trade["exit_reason"] == "target_atr"
    assert trade["exit_pos"] == 1
    assert trade["exit_price"] == pytest.approx(1.1150)
    assert trade["outcome_atr"] == pytest.approx(1.50)


def test_target_hit_short():
    """Short trade hitting target fills at target price."""
    candles = make_h4_candles(10)
    signals = pd.Series([0] * 10)
    signals.iloc[0] = -1
    atr_vals = pd.Series([0.0100] * 10)

    # Target is 1.1000 - 0.0150 = 1.0850. Candle 1 low reaches 1.0840, high 1.1040 (no stop).
    candles.loc[1, "low"] = 1.0840
    candles.loc[1, "high"] = 1.1040

    df = simulate_pair("EURUSD", candles, signals, atr_vals)
    assert len(df) == 1
    trade = df.iloc[0]
    assert trade["exit_reason"] == "target_atr"
    assert trade["exit_pos"] == 1
    assert trade["exit_price"] == pytest.approx(1.0850)
    assert trade["outcome_atr"] == pytest.approx(1.50)


def test_open_past_target():
    """Candle opening past target fills at open."""
    candles = make_h4_candles(10)
    signals = pd.Series([0] * 10)
    signals.iloc[0] = 1
    atr_vals = pd.Series([0.0100] * 10)

    # Entry at candle 1 (open 1.1000). Target is 1.1150.
    # Candle 1 is quiet. Candle 2 opens at 1.1200 (past target).
    candles.loc[1, "open"] = 1.1000
    candles.loc[1, "high"] = 1.1010
    candles.loc[1, "low"] = 1.0990
    candles.loc[1, "close"] = 1.1000

    candles.loc[2, "open"] = 1.1200
    candles.loc[2, "high"] = 1.1250
    candles.loc[2, "low"] = 1.1190
    candles.loc[2, "close"] = 1.1220

    df = simulate_pair("EURUSD", candles, signals, atr_vals)
    assert len(df) == 1
    trade = df.iloc[0]
    assert trade["exit_reason"] == "target_atr"
    assert trade["exit_pos"] == 2
    assert trade["exit_price"] == pytest.approx(1.1200)


def test_gap_exit():
    """Gap of more than 4 hours exits at open with gap_exit."""
    candles = make_h4_candles(10)
    signals = pd.Series([0] * 10)
    signals.iloc[0] = 1
    atr_vals = pd.Series([0.0100] * 10)

    # Normal entry at candle 1. Candle 2 has a weekend gap (adds 48 hours).
    candles.loc[2, "time"] = candles.loc[1, "time"] + pd.Timedelta(hours=48)
    candles.loc[2, "open"] = 1.1050

    df = simulate_pair("EURUSD", candles, signals, atr_vals)
    assert len(df) == 1
    trade = df.iloc[0]
    assert trade["exit_reason"] == "gap_exit"
    assert trade["exit_pos"] == 2
    assert trade["exit_price"] == pytest.approx(1.1050)


def test_time_limit_exit():
    """Trade open for 6 candles exits on the 6th candle close."""
    candles = make_h4_candles(12, daily_range=0.0040)
    signals = pd.Series([0] * 12)
    signals.iloc[0] = 1
    atr_vals = pd.Series([0.0100] * 12)

    # Candle 1 is entry (bars_held=0). Candle 7 is entry+6 (bars_held=6).
    # All candles remain inside +/- 0.0020 (never touches +/- 0.0150).
    candles.loc[7, "close"] = 1.1030

    df = simulate_pair("EURUSD", candles, signals, atr_vals)
    assert len(df) == 1
    trade = df.iloc[0]
    assert trade["exit_reason"] == "time_limit"
    assert trade["bars_held"] == 6
    assert trade["exit_pos"] == 7
    assert trade["exit_price"] == pytest.approx(1.1030)


def test_overlap_rules():
    """Overlapping signals are skipped; signal on exit candle is allowed."""
    candles = make_h4_candles(15, daily_range=0.0040)
    signals = pd.Series([0] * 15)
    signals.iloc[0] = 1   # Entry at candle 1. Exits at candle 1+6 = candle 7 on time_limit.
    signals.iloc[2] = 1   # Overlapping signal, must be skipped.
    signals.iloc[7] = 1   # Signal on exit candle of first trade! Must be allowed, entry at candle 8.
    atr_vals = pd.Series([0.0100] * 15)

    df = simulate_pair("EURUSD", candles, signals, atr_vals)
    assert len(df) == 2
    assert df.iloc[0]["entry_pos"] == 1
    assert df.iloc[0]["exit_pos"] == 7
    assert df.iloc[1]["entry_pos"] == 8
