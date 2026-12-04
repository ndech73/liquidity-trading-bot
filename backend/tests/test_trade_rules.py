from datetime import datetime

from app.guard.currency_rule import free_pairs
from app.guard.weekend_rule import allows_new_trade, must_close

THURSDAY = datetime(2026, 12, 3, 23, 0)
FRIDAY_EARLY = datetime(2026, 12, 4, 19, 0)
FRIDAY_LATE = datetime(2026, 12, 4, 22, 0)
NEXT_MONDAY = datetime(2026, 12, 7, 3, 0)


def test_new_trades_stop_late_friday():
    assert allows_new_trade(FRIDAY_EARLY, 20)
    assert not allows_new_trade(datetime(2026, 12, 4, 20, 0), 20)


def test_overnight_is_allowed():
    assert not must_close(THURSDAY, datetime(2026, 12, 2, 18, 0), 22)


def test_close_late_friday():
    assert must_close(FRIDAY_LATE, THURSDAY, 22)


def test_close_trade_left_from_last_week():
    assert must_close(NEXT_MONDAY, THURSDAY, 22)


def test_shared_currency_is_blocked():
    pairs = ("EURUSD", "USDJPY", "AUDCAD", "EURGBP", "GBPJPY")
    assert free_pairs(pairs, ["USDCAD"]) == ("EURGBP", "GBPJPY")