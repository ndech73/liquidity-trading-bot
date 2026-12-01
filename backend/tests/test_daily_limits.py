import pytest

from app.guard.daily_limits import DailyRiskLimits

DAY = "2026-12-01"
RISK = 1.5


def make():
    return DailyRiskLimits(daily_target_usd=10.0, max_losing_trades=2,
                           banked_profit_usd=10.0)


def test_new_day_allows_trading():
    ok, reason = make().allows_new_trade(DAY, RISK)
    assert ok and reason == ""


def test_one_loss_still_allowed():
    lim = make()
    lim.record_trade(DAY, -1.5)
    assert lim.allows_new_trade(DAY, RISK)[0]


def test_two_losses_stop_the_day():
    lim = make()
    lim.record_trade(DAY, -1.5)
    lim.record_trade(DAY, -1.5)
    ok, reason = lim.allows_new_trade(DAY, RISK)
    assert not ok and "losing trades" in reason


def test_wins_do_not_count_as_losses():
    lim = make()
    for _ in range(3):
        lim.record_trade(DAY, 3.0)
    assert lim.losses(DAY) == 0
    assert lim.pnl(DAY) == pytest.approx(9.0)


def test_tiny_breakeven_win_is_not_a_loss():
    lim = make()
    lim.record_trade(DAY, 0.1)
    assert lim.losses(DAY) == 0


def test_zero_trade_is_not_a_loss():
    lim = make()
    lim.record_trade(DAY, 0.0)
    assert lim.losses(DAY) == 0


def test_no_floor_before_target():
    lim = make()
    lim.record_trade(DAY, 9.9)
    assert lim.profit_floor(DAY) is None
    assert not lim.target_reached(DAY)


def test_below_target_trading_is_not_restricted_by_the_bank():
    lim = make()
    lim.record_trade(DAY, 9.0)
    assert lim.allows_new_trade(DAY, RISK)[0]


def test_floor_is_the_banked_amount_after_target():
    lim = make()
    lim.record_trade(DAY, 10.0)
    assert lim.target_reached(DAY)
    assert lim.profit_floor(DAY) == pytest.approx(10.0)


def test_exactly_target_counts_as_reached():
    lim = make()
    for _ in range(2):
        lim.record_trade(DAY, 5.0)
    assert lim.profit_floor(DAY) is not None


def test_at_exactly_ten_no_new_trade_because_nothing_is_spare():
    lim = make()
    lim.record_trade(DAY, 10.0)
    ok, reason = lim.allows_new_trade(DAY, RISK)
    assert not ok and "Banked" in reason


def test_a_little_above_ten_is_still_not_enough_to_risk():
    lim = make()
    lim.record_trade(DAY, 11.0)                        # 11 - 1.5 = 9.5 < 10
    assert not lim.allows_new_trade(DAY, RISK)[0]


def test_spare_profit_above_bank_can_be_risked():
    lim = make()
    lim.record_trade(DAY, 11.5)                        # 11.5 - 1.5 = 10.0 >= 10
    assert lim.allows_new_trade(DAY, RISK)[0]


def test_a_runner_win_past_the_target_opens_the_door_again():
    lim = make()
    lim.record_trade(DAY, 7.0)
    lim.record_trade(DAY, 5.5)                         # 12.5
    assert lim.allows_new_trade(DAY, RISK)[0]


def test_bank_does_not_move_up_with_the_peak():
    lim = make()
    lim.record_trade(DAY, 14.0)
    assert lim.profit_floor(DAY) == pytest.approx(10.0)
    lim.record_trade(DAY, -1.5)                        # 12.5
    assert lim.profit_floor(DAY) == pytest.approx(10.0)
    assert lim.allows_new_trade(DAY, RISK)[0]          # 11.0 >= 10


def test_loss_limit_still_wins_after_target():
    lim = make()
    lim.record_trade(DAY, -1.5)
    lim.record_trade(DAY, 13.0)                        # 11.5
    lim.record_trade(DAY, -1.5)                        # 10.0, second loss
    ok, reason = lim.allows_new_trade(DAY, RISK)
    assert not ok and "losing trades" in reason


def test_banked_amount_is_never_risked_by_design():
    # Walk a day: whenever the bot is allowed to trade and the trade stops out,
    # the day must still be at or above the banked amount.
    lim = make()
    lim.record_trade(DAY, 13.0)
    while True:
        ok, _ = lim.allows_new_trade(DAY, RISK)
        if not ok:
            break
        lim.record_trade(DAY, -RISK)                   # worst case: stop-out
        assert lim.pnl(DAY) >= 10.0 - 1e-9


def test_days_are_separate():
    lim = make()
    lim.record_trade("2026-12-01", -1.5)
    lim.record_trade("2026-12-01", -1.5)
    assert not lim.allows_new_trade("2026-12-01", RISK)[0]
    assert lim.allows_new_trade("2026-12-02", RISK)[0]


def test_float_rounding_does_not_block_a_valid_trade():
    lim = make()
    lim.record_trade(DAY, 10.0 + 0.1 * 15)             # 11.5 with float noise
    assert lim.allows_new_trade(DAY, 0.1 * 15)[0]


def test_lower_bank_allows_one_more_stop_out():
    lim = DailyRiskLimits(10.0, 2, banked_profit_usd=8.5)
    lim.record_trade(DAY, 10.0)
    assert lim.allows_new_trade(DAY, RISK)[0]          # 8.5 >= 8.5


def test_bad_settings_rejected():
    with pytest.raises(ValueError):
        DailyRiskLimits(0, 2, 10.0)
    with pytest.raises(ValueError):
        DailyRiskLimits(10.0, 0, 10.0)
    with pytest.raises(ValueError):
        DailyRiskLimits(10.0, 2, -1.0)
    with pytest.raises(ValueError):
        DailyRiskLimits(10.0, 2, 10.5)