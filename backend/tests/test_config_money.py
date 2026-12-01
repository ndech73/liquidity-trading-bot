import pytest

from app.config import CONFIG


def test_stop_is_one_and_a_half_dollars():
    assert CONFIG.stop_pips * CONFIG.lot_size * 10 == pytest.approx(1.5)


def test_target_is_three_dollars():
    assert CONFIG.target_pips * CONFIG.lot_size * 10 == pytest.approx(3.0)


def test_two_losing_trades_a_day():
    assert CONFIG.max_losing_trades_per_day == 2


def test_stop_is_wider_than_allowed_spread():
    assert CONFIG.stop_pips > 3 * CONFIG.max_spread_pips


def test_breakeven_comes_before_target():
    assert CONFIG.breakeven_trigger_pips < CONFIG.target_pips


def test_banked_profit_is_not_above_the_daily_goal():
    assert CONFIG.banked_profit_usd <= CONFIG.daily_target_usd