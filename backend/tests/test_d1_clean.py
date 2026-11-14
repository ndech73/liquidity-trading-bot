import pandas as pd
import pytest
from app.data.d1_clean import merge_weekend_candles


def make_candle(time_str, open_, high, low, close, volume=100.0, spread=10.0):
    return {
        "time": pd.Timestamp(time_str),
        "open": float(open_),
        "high": float(high),
        "low": float(low),
        "close": float(close),
        "volume": float(volume),
        "spread": float(spread),
    }


def test_sunday_merge():
    # 2024-01-07 is Sunday, 2024-01-08 is Monday
    sun = make_candle("2024-01-07", open_=1.1000, high=1.1050, low=1.0980, close=1.1020, volume=50.0, spread=25.0)
    mon = make_candle("2024-01-08", open_=1.1020, high=1.1100, low=1.0950, close=1.1080, volume=150.0, spread=12.0)

    df = pd.DataFrame([sun, mon])
    clean, merges = merge_weekend_candles(df)

    assert len(clean) == 1
    assert len(merges) == 1
    assert merges[0]["type"] == "sunday_into_monday"
    assert merges[0]["weekend_date"] == pd.Timestamp("2024-01-07")
    assert merges[0]["merged_into_date"] == pd.Timestamp("2024-01-08")

    row = clean.iloc[0]
    assert row["time"] == pd.Timestamp("2024-01-08")
    assert row["open"] == 1.1000  # Sunday's open
    assert row["high"] == 1.1100  # max(1.1050, 1.1100)
    assert row["low"] == 1.0950   # min(1.0980, 1.0950)
    assert row["close"] == 1.1080 # Monday's close
    assert row["volume"] == 200.0 # 50 + 150
    assert row["spread"] == 12.0  # Monday's spread


def test_saturday_merge():
    # 2024-01-05 is Friday, 2024-01-06 is Saturday
    fri = make_candle("2024-01-05", open_=1.1000, high=1.1050, low=1.0950, close=1.1020, volume=200.0, spread=10.0)
    sat = make_candle("2024-01-06", open_=1.1020, high=1.1070, low=1.0980, close=1.1060, volume=40.0, spread=30.0)

    df = pd.DataFrame([fri, sat])
    clean, merges = merge_weekend_candles(df)

    assert len(clean) == 1
    assert len(merges) == 1
    assert merges[0]["type"] == "saturday_into_friday"
    assert merges[0]["weekend_date"] == pd.Timestamp("2024-01-06")
    assert merges[0]["merged_into_date"] == pd.Timestamp("2024-01-05")

    row = clean.iloc[0]
    assert row["time"] == pd.Timestamp("2024-01-05")
    assert row["open"] == 1.1000  # Friday's open
    assert row["high"] == 1.1070  # max(1.1050, 1.1070)
    assert row["low"] == 1.0950   # min(1.0950, 1.0980)
    assert row["close"] == 1.1060 # Saturday's close
    assert row["volume"] == 240.0 # 200 + 40
    assert row["spread"] == 10.0  # Friday's spread


def test_sunday_without_monday_raises():
    # Sunday at the end of the data with no following Monday
    sun = make_candle("2024-01-07", open_=1.1000, high=1.1050, low=1.0980, close=1.1020)
    df = pd.DataFrame([sun])
    with pytest.raises(ValueError, match="Sunday"):
        merge_weekend_candles(df)

    # Sunday followed by Tuesday (2024-01-09) instead of Monday
    tue = make_candle("2024-01-09", open_=1.1000, high=1.1050, low=1.0980, close=1.1020)
    df_missing_mon = pd.DataFrame([sun, tue])
    with pytest.raises(ValueError, match="Sunday"):
        merge_weekend_candles(df_missing_mon)


def test_saturday_without_friday_raises():
    # Saturday at the beginning of the data with no preceding Friday
    sat = make_candle("2024-01-06", open_=1.1000, high=1.1050, low=1.0980, close=1.1020)
    df = pd.DataFrame([sat])
    with pytest.raises(ValueError, match="Saturday"):
        merge_weekend_candles(df)

    # Saturday preceded by Thursday (2024-01-04) instead of Friday
    thu = make_candle("2024-01-04", open_=1.1000, high=1.1050, low=1.0980, close=1.1020)
    df_missing_fri = pd.DataFrame([thu, sat])
    with pytest.raises(ValueError, match="Saturday"):
        merge_weekend_candles(df_missing_fri)


def test_no_weekend_candles_unchanged():
    # Monday to Friday
    times = pd.date_range("2024-01-01", periods=5, freq="D")
    candles = [make_candle(t.strftime("%Y-%m-%d"), 1.10, 1.11, 1.09, 1.105) for t in times]
    df = pd.DataFrame(candles)

    clean, merges = merge_weekend_candles(df)
    assert len(merges) == 0
    pd.testing.assert_frame_equal(clean, df)
