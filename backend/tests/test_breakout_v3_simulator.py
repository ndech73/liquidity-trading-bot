import numpy as np
import pandas as pd
import pytest

from app.breakout_v3.simulator import simulate_pair


def make_d1_candles(opens, highs, lows, closes, start_date="2023-01-02", freq="D"):
    n = len(opens)
    times = pd.date_range(start_date, periods=n, freq=freq)
    return pd.DataFrame(
        {
            "time": times,
            "open": np.array(opens, dtype=float),
            "high": np.array(highs, dtype=float),
            "low": np.array(lows, dtype=float),
            "close": np.array(closes, dtype=float),
            "volume": np.full(n, 1000.0),
            "spread": np.full(n, 10.0),
        }
    )


# ----------------------------------------------------------------------
# (i) Stop touches AND closes beyond channel -> exits by stop (Stop FIRST)
# ----------------------------------------------------------------------
def test_stop_first_long():
    # 15 candles. Entry range = 10.
    # Day 0: signal = 1, atr = 10.0
    # Day 1: entry, open = 100. Stop = 100 - 2 * 10 = 80.
    # Day 11: lowest low of last 10 days (1..10) is 90.
    # Day 11 touches low = 78 (stop hit!) AND closes at 75 (below lowest low, channel exit!).
    # Must exit on day 11 by stop_loss at 80.0!
    n = 15
    opens = [100.0] * n
    highs = [105.0] * n
    lows = [90.0] * n
    closes = [95.0] * n

    # At day 11:
    lows[11] = 78.0   # hits stop 80
    closes[11] = 75.0  # triggers channel exit

    candles = make_d1_candles(opens, highs, lows, closes)
    signals = pd.Series([1] + [0] * (n - 1))
    atr_vals = pd.Series([10.0] * n)

    trades = simulate_pair(
        "EURUSD", candles, signals, atr_vals, cost_points=10.0,
        swap_long_points=-1.0, swap_short_points=1.0, rollover3_weekday_name="Wednesday",
        exit_range=10, stop_atr=2.0
    )
    assert len(trades) == 1
    t = trades.iloc[0]
    assert t["exit_reason"] == "stop_loss"
    assert t["exit_pos"] == 11
    # Outcome: (80 - 100) / 10 = -2.0 ATR
    assert pytest.approx(t["outcome_atr"], 0.001) == -2.0


def test_stop_first_short():
    # Short: Entry open = 100, Stop = 100 + 2 * 10 = 120.
    # Day 11: touches high = 122 (stop hit!) AND closes at 125 (above highest high).
    # Must exit on day 11 by stop_loss at 120.0!
    n = 15
    opens = [100.0] * n
    highs = [110.0] * n
    lows = [95.0] * n
    closes = [105.0] * n

    highs[11] = 122.0  # hits stop 120
    closes[11] = 125.0 # triggers channel exit

    candles = make_d1_candles(opens, highs, lows, closes)
    signals = pd.Series([-1] + [0] * (n - 1))
    atr_vals = pd.Series([10.0] * n)

    trades = simulate_pair(
        "EURUSD", candles, signals, atr_vals, cost_points=10.0,
        swap_long_points=1.0, swap_short_points=-1.0, rollover3_weekday_name="Wednesday",
        exit_range=10, stop_atr=2.0
    )
    assert len(trades) == 1
    t = trades.iloc[0]
    assert t["exit_reason"] == "stop_loss"
    assert t["exit_pos"] == 11
    # Outcome: -1 * (120 - 100) / 10 = -2.0 ATR
    assert pytest.approx(t["outcome_atr"], 0.001) == -2.0


# ----------------------------------------------------------------------
# (ii) Candle opens past stop -> fills at open
# ----------------------------------------------------------------------
def test_open_past_stop_long():
    # Long: Stop = 80. Day 2 opens at 75!
    n = 5
    opens = [100.0, 100.0, 75.0, 75.0, 75.0]
    highs = [105.0, 105.0, 78.0, 78.0, 78.0]
    lows = [95.0, 95.0, 72.0, 72.0, 72.0]
    closes = [100.0, 95.0, 74.0, 74.0, 74.0]

    candles = make_d1_candles(opens, highs, lows, closes)
    signals = pd.Series([1, 0, 0, 0, 0])
    atr_vals = pd.Series([10.0] * n)

    trades = simulate_pair(
        "EURUSD", candles, signals, atr_vals, cost_points=10.0,
        swap_long_points=0, swap_short_points=0, rollover3_weekday_name="Wednesday",
        stop_atr=2.0
    )
    assert len(trades) == 1
    t = trades.iloc[0]
    assert t["exit_reason"] == "stop_loss"
    assert t["exit_pos"] == 2
    # Fill at open 75: (75 - 100) / 10 = -2.5 ATR
    assert pytest.approx(t["outcome_atr"], 0.001) == -2.5


def test_open_past_stop_short():
    # Short: Stop = 120. Day 2 opens at 125!
    n = 5
    opens = [100.0, 100.0, 125.0, 125.0, 125.0]
    highs = [105.0, 105.0, 128.0, 128.0, 128.0]
    lows = [95.0, 95.0, 122.0, 122.0, 122.0]
    closes = [100.0, 105.0, 126.0, 126.0, 126.0]

    candles = make_d1_candles(opens, highs, lows, closes)
    signals = pd.Series([-1, 0, 0, 0, 0])
    atr_vals = pd.Series([10.0] * n)

    trades = simulate_pair(
        "EURUSD", candles, signals, atr_vals, cost_points=10.0,
        swap_long_points=0, swap_short_points=0, rollover3_weekday_name="Wednesday",
        stop_atr=2.0
    )
    assert len(trades) == 1
    t = trades.iloc[0]
    assert t["exit_reason"] == "stop_loss"
    assert t["exit_pos"] == 2
    # Fill at open 125: -1 * (125 - 100) / 10 = -2.5 ATR
    assert pytest.approx(t["outcome_atr"], 0.001) == -2.5


# ----------------------------------------------------------------------
# (iii) Channel exit fills at NEXT candle's open
# ----------------------------------------------------------------------
def test_channel_exit_long():
    # Long: exit_range = 3.
    # Day 0: signal. Day 1: entry open = 100.
    # Days 1..3: lows around 95.
    # Day 4: close = 90 (< lowest low of days 1..3).
    # Day 5: opens at 89.0 -> exits at open of day 5!
    n = 8
    opens = [100.0] * n
    highs = [105.0] * n
    lows = [95.0] * n
    closes = [100.0] * n

    closes[4] = 90.0
    opens[5] = 89.0

    candles = make_d1_candles(opens, highs, lows, closes)
    signals = pd.Series([1] + [0] * (n - 1))
    atr_vals = pd.Series([10.0] * n)

    trades = simulate_pair(
        "EURUSD", candles, signals, atr_vals, cost_points=10.0,
        swap_long_points=0, swap_short_points=0, rollover3_weekday_name="Wednesday",
        exit_range=3, stop_atr=2.0
    )
    assert len(trades) == 1
    t = trades.iloc[0]
    assert t["exit_reason"] == "channel_exit"
    assert t["exit_pos"] == 5
    # Exit price = 89.0. Outcome: (89 - 100) / 10 = -1.1 ATR
    assert pytest.approx(t["outcome_atr"], 0.001) == -1.1


def test_channel_exit_short():
    # Short: exit_range = 3.
    # Day 4: close = 110 (> highest high of days 1..3).
    # Day 5: opens at 112.0 -> exits at open of day 5!
    n = 8
    opens = [100.0] * n
    highs = [105.0] * n
    lows = [95.0] * n
    closes = [100.0] * n

    closes[4] = 110.0
    opens[5] = 112.0

    candles = make_d1_candles(opens, highs, lows, closes)
    signals = pd.Series([-1] + [0] * (n - 1))
    atr_vals = pd.Series([10.0] * n)

    trades = simulate_pair(
        "EURUSD", candles, signals, atr_vals, cost_points=10.0,
        swap_long_points=0, swap_short_points=0, rollover3_weekday_name="Wednesday",
        exit_range=3, stop_atr=2.0
    )
    assert len(trades) == 1
    t = trades.iloc[0]
    assert t["exit_reason"] == "channel_exit"
    assert t["exit_pos"] == 5
    # Exit price = 112.0. Outcome: -1 * (112 - 100) / 10 = -1.2 ATR
    assert pytest.approx(t["outcome_atr"], 0.001) == -1.2


# ----------------------------------------------------------------------
# (iv) data_end exits at last close
# ----------------------------------------------------------------------
def test_data_end_exit():
    n = 6
    opens = [100.0] * n
    highs = [105.0] * n
    lows = [95.0] * n
    closes = [102.0] * n
    closes[-1] = 104.0

    candles = make_d1_candles(opens, highs, lows, closes)
    signals = pd.Series([1] + [0] * (n - 1))
    atr_vals = pd.Series([10.0] * n)

    trades = simulate_pair(
        "EURUSD", candles, signals, atr_vals, cost_points=10.0,
        swap_long_points=0, swap_short_points=0, rollover3_weekday_name="Wednesday",
        exit_range=10, stop_atr=2.0
    )
    assert len(trades) == 1
    t = trades.iloc[0]
    assert t["exit_reason"] == "data_end"
    assert t["exit_pos"] == n - 1
    # Outcome: (104 - 100) / 10 = +0.4 ATR
    assert pytest.approx(t["outcome_atr"], 0.001) == 0.4


# ----------------------------------------------------------------------
# (v) Gap > 4 days gives gap_exit at open
# ----------------------------------------------------------------------
def test_gap_exit():
    times = [
        pd.Timestamp("2023-01-02"),  # Day 0: signal
        pd.Timestamp("2023-01-03"),  # Day 1: entry open = 100
        pd.Timestamp("2023-01-10"),  # Day 2: 7 days later! (> 4 calendar days)
    ]
    candles = pd.DataFrame(
        {
            "time": times,
            "open": [100.0, 100.0, 108.0],
            "high": [105.0, 105.0, 110.0],
            "low": [95.0, 95.0, 105.0],
            "close": [100.0, 102.0, 109.0],
            "volume": [1000.0] * 3,
            "spread": [10.0] * 3,
        }
    )
    signals = pd.Series([1, 0, 0])
    atr_vals = pd.Series([10.0] * 3)

    trades = simulate_pair(
        "EURUSD", candles, signals, atr_vals, cost_points=10.0,
        swap_long_points=0, swap_short_points=0, rollover3_weekday_name="Wednesday",
        exit_range=10, stop_atr=2.0
    )
    assert len(trades) == 1
    t = trades.iloc[0]
    assert t["exit_reason"] == "gap_exit"
    assert t["exit_pos"] == 2
    # Exit price = 108.0. Outcome: (108 - 100) / 10 = +0.8 ATR
    assert pytest.approx(t["outcome_atr"], 0.001) == 0.8


# ----------------------------------------------------------------------
# (vi) Overlap: skipped if < exit_pos, allowed if == exit_pos
# ----------------------------------------------------------------------
def test_overlap_rules():
    # Trade 1 enters at 1, exits at 3.
    # Signal at 2 is skipped (2 < 3).
    # Signal at 3 is allowed (3 >= 3), enters at 4.
    n = 8
    opens = [100.0] * n
    highs = [105.0] * n
    lows = [95.0] * n
    closes = [100.0] * n

    # Make candle 3 hit stop for trade 1
    lows[3] = 75.0

    candles = make_d1_candles(opens, highs, lows, closes)
    signals = pd.Series([1, 0, 1, 1, 0, 0, 0, 0])  # signals at 0, 2, 3
    atr_vals = pd.Series([10.0] * n)

    trades = simulate_pair(
        "EURUSD", candles, signals, atr_vals, cost_points=10.0,
        swap_long_points=0, swap_short_points=0, rollover3_weekday_name="Wednesday",
        stop_atr=2.0
    )
    # Signal at 0 produced Trade 1 (exit_pos = 3).
    # Signal at 2 was skipped because 2 < 3.
    # Signal at 3 was allowed because 3 >= 3 (enters at 4).
    assert len(trades) == 2
    assert trades.iloc[0]["signal_pos"] == 0
    assert trades.iloc[0]["exit_pos"] == 3
    assert trades.iloc[1]["signal_pos"] == 3
    assert trades.iloc[1]["entry_pos"] == 4


# ----------------------------------------------------------------------
# (vii) outcome_atr_opposite has its own exit path
# ----------------------------------------------------------------------
def test_opposite_direction_has_own_path():
    # Long trade: entry 100. Stop 80.
    # Candle 2: high touches 125, low 90, close 100.
    # Real Long does not exit.
    # Opposite Short: entry 100. Stop is 120. Candle 2 high 125 STOPS IT OUT at 120!
    n = 6
    opens = [100.0] * n
    highs = [105.0] * n
    lows = [95.0] * n
    closes = [100.0] * n

    highs[2] = 125.0

    candles = make_d1_candles(opens, highs, lows, closes)
    signals = pd.Series([1] + [0] * (n - 1))
    atr_vals = pd.Series([10.0] * n)

    trades = simulate_pair(
        "EURUSD", candles, signals, atr_vals, cost_points=10.0,
        swap_long_points=0, swap_short_points=0, rollover3_weekday_name="Wednesday",
        exit_range=10, stop_atr=2.0
    )
    assert len(trades) == 1
    t = trades.iloc[0]
    # Opposite Short stopped out at 120: outcome_atr_opposite = -1 * (120 - 100) / 10 = -2.0 ATR
    assert pytest.approx(t["outcome_atr_opposite"], 0.001) == -2.0
    # Real Long exited on data_end at candle 5 with close 100: (100 - 100) / 10 = 0.0 ATR
    assert pytest.approx(t["outcome_atr"], 0.001) == 0.0


# ----------------------------------------------------------------------
# (viii) Swap cost: Wednesday counts 3x, weekend skipped, positive is 0
# ----------------------------------------------------------------------
def test_swap_cost_calculation():
    # 2023-01-09 is Monday (entry). Exits Friday 2023-01-13 (exit date NOT counted).
    # Days counted: Mon (1x), Tue (1x), Wed (3x), Thu (1x). Total = 6 nights!
    times = [
        pd.Timestamp("2023-01-06"),  # Fri: signal
        pd.Timestamp("2023-01-09"),  # Mon: entry
        pd.Timestamp("2023-01-10"),  # Tue
        pd.Timestamp("2023-01-11"),  # Wed (triple rollover)
        pd.Timestamp("2023-01-12"),  # Thu
        pd.Timestamp("2023-01-13"),  # Fri: exit
    ]
    candles = pd.DataFrame(
        {
            "time": times,
            "open": [100.0] * 6,
            "high": [105.0] * 6,
            "low": [95.0] * 6,
            "close": [100.0, 100.0, 100.0, 100.0, 100.0, 70.0],  # hits stop on Fri
            "volume": [1000.0] * 6,
            "spread": [10.0] * 6,
        }
    )
    signals = pd.Series([1, 0, 0, 0, 0, 0])
    atr_vals = pd.Series([10.0] * 6)

    # Negative swap: -2.0 points. Point = 0.00001. Signal ATR = 10.0 points (0.00010).
    # 6 nights x 2.0 pts = 12.0 pts. In ATR = 12.0 * 0.00001 / 0.00010 = 1.20 ATR.
    trades = simulate_pair(
        "EURUSD", candles, signals, atr_vals, cost_points=10.0,
        swap_long_points=-2.0, swap_short_points=5.0, rollover3_weekday_name="Wednesday",
        stop_atr=2.0
    )
    assert len(trades) == 1
    t = trades.iloc[0]
    # For EURUSD point_size is 0.00001. signal_atr = 10.0, so point/atr = 0.00001 / 10.0 = 1e-6.
    # Total swap pts = 6 x 2.0 = 12.0 pts.
    expected_swap = 12.0 * 0.00001 / 10.0
    assert pytest.approx(t["cost_swap_atr"], 1e-6) == expected_swap

    # If swap is positive, cost is 0.0
    trades_pos = simulate_pair(
        "EURUSD", candles, signals, atr_vals, cost_points=10.0,
        swap_long_points=5.0, swap_short_points=-2.0, rollover3_weekday_name="Wednesday",
        stop_atr=2.0
    )
    assert trades_pos.iloc[0]["cost_swap_atr"] == 0.0


# ----------------------------------------------------------------------
# (ix) Part 1 spread cost is doubled, Part 2 is not
# ----------------------------------------------------------------------
def test_part1_vs_part2_spread_cost():
    # Part 1 trade: entry before 2022-10-01
    times_p1 = [pd.Timestamp("2021-01-01"), pd.Timestamp("2021-01-04"), pd.Timestamp("2021-01-05")]
    candles_p1 = pd.DataFrame(
        {
            "time": times_p1,
            "open": [100.0] * 3,
            "high": [105.0] * 3,
            "low": [95.0] * 3,
            "close": [100.0, 100.0, 70.0],
            "volume": [1000.0] * 3,
            "spread": [10.0] * 3,
        }
    )
    signals = pd.Series([1, 0, 0])
    atr_vals = pd.Series([10.0] * 3)

    t_p1 = simulate_pair(
        "EURUSD", candles_p1, signals, atr_vals, cost_points=8.0,
        swap_long_points=0, swap_short_points=0, rollover3_weekday_name="Wednesday",
        part1_cost_multiplier=2.0
    ).iloc[0]
    assert t_p1["part"] == "part1"
    # Cost = 8.0 * 0.00001 / 10.0 * 2.0 = 1.6e-5
    assert pytest.approx(t_p1["cost_spread_atr"], 1e-7) == (8.0 * 0.00001 / 10.0) * 2.0

    # Part 2 trade: entry after 2022-10-01
    times_p2 = [pd.Timestamp("2023-01-02"), pd.Timestamp("2023-01-03"), pd.Timestamp("2023-01-04")]
    candles_p2 = pd.DataFrame(
        {
            "time": times_p2,
            "open": [100.0] * 3,
            "high": [105.0] * 3,
            "low": [95.0] * 3,
            "close": [100.0, 100.0, 70.0],
            "volume": [1000.0] * 3,
            "spread": [10.0] * 3,
        }
    )
    t_p2 = simulate_pair(
        "EURUSD", candles_p2, signals, atr_vals, cost_points=8.0,
        swap_long_points=0, swap_short_points=0, rollover3_weekday_name="Wednesday",
        part1_cost_multiplier=2.0
    ).iloc[0]
    assert t_p2["part"] == "part2"
    # Cost = 8.0 * 0.00001 / 10.0 * 1.0 = 8.0e-6
    assert pytest.approx(t_p2["cost_spread_atr"], 1e-7) == (8.0 * 0.00001 / 10.0) * 1.0


# ----------------------------------------------------------------------
# (x) Month and year labels
# ----------------------------------------------------------------------
def test_month_and_year_labels():
    times = [pd.Timestamp("2019-04-01"), pd.Timestamp("2019-04-02"), pd.Timestamp("2019-04-03")]
    candles = pd.DataFrame(
        {
            "time": times,
            "open": [100.0] * 3,
            "high": [105.0] * 3,
            "low": [95.0] * 3,
            "close": [100.0, 100.0, 70.0],
            "volume": [1000.0] * 3,
            "spread": [10.0] * 3,
        }
    )
    signals = pd.Series([1, 0, 0])
    atr_vals = pd.Series([10.0] * 3)

    t = simulate_pair(
        "EURUSD", candles, signals, atr_vals, cost_points=10.0,
        swap_long_points=0, swap_short_points=0, rollover3_weekday_name="Wednesday",
    ).iloc[0]
    assert t["month"] == "2019-04"
    assert t["year"] == 2019
