"""No holding trades over the weekend. All times are broker server time."""
from datetime import datetime

FRIDAY = 4


def allows_new_trade(now: datetime, friday_no_new_hour: int) -> bool:
    if now.weekday() > FRIDAY:
        return False
    return not (now.weekday() == FRIDAY and now.hour >= friday_no_new_hour)


def must_close(now: datetime, opened: datetime, friday_close_hour: int) -> bool:
    weekend = now.weekday() > FRIDAY or (
        now.weekday() == FRIDAY and now.hour >= friday_close_hour
    )
    from_old_week = opened.isocalendar()[:2] != now.isocalendar()[:2]
    return weekend or from_old_week