import pytest
from app.guard.trade_guard import check_price_deviation, check_spread, pip_size, validate_pre_trade


def test_pip_size():
    assert pip_size("EURUSD") == 0.0001
    assert pip_size("GBPUSD") == 0.0001
    assert pip_size("USDJPY") == 0.01
    assert pip_size("EURJPY") == 0.01


def test_check_spread():
    # EURUSD: 10 points = 1.0 pip. Max allowed 1.8 -> OK
    ok, pips = check_spread("EURUSD", spread_points=10.0, max_spread_pips=1.8)
    assert ok is True
    assert pytest.approx(pips, rel=1e-3) == 1.0

    # EURUSD: 25 points = 2.5 pips. Max allowed 1.8 -> REJECT
    ok, pips = check_spread("EURUSD", spread_points=25.0, max_spread_pips=1.8)
    assert ok is False
    assert pytest.approx(pips, rel=1e-3) == 2.5

    # USDJPY: 12 points = 1.2 pips
    ok, pips = check_spread("USDJPY", spread_points=12.0, max_spread_pips=1.5)
    assert ok is True
    assert pytest.approx(pips, rel=1e-3) == 1.2


def test_check_price_deviation():
    # Expected 1.08500, Current 1.08508 (0.8 pips deviation). Max allowed 1.5 -> OK
    ok, pips = check_price_deviation("EURUSD", expected_price=1.08500, current_price=1.08508, max_deviation_pips=1.5)
    assert ok is True
    assert pytest.approx(pips, rel=1e-2) == 0.8

    # Expected 1.08500, Current 1.08525 (2.5 pips deviation). Max allowed 1.5 -> REJECT
    ok, pips = check_price_deviation("EURUSD", expected_price=1.08500, current_price=1.08525, max_deviation_pips=1.5)
    assert ok is False
    assert pytest.approx(pips, rel=1e-2) == 2.5


def test_validate_pre_trade_rollover():
    res = validate_pre_trade(
        symbol="EURUSD",
        expected_price=1.0850,
        current_price=1.0850,
        spread_points=10.0,
        current_server_hour=0,  # Rollover midnight
        blackout_hours=(0, 1),
    )
    assert res.is_valid is False
    assert "Rollover blackout hour active" in res.rejection_reason


def test_validate_pre_trade_all_passed():
    res = validate_pre_trade(
        symbol="EURUSD",
        expected_price=1.08500,
        current_price=1.08505,  # 0.5 pip slip
        spread_points=11.0,     # 1.1 pip spread
        current_server_hour=14, # London/NY active
        max_spread_pips=1.8,
        max_deviation_pips=1.5,
        blackout_hours=(0, 1),
    )
    assert res.is_valid is True
    assert res.rejection_reason is None
    assert pytest.approx(res.spread_pips, rel=1e-2) == 1.1
    assert pytest.approx(res.deviation_pips, rel=1e-2) == 0.5
