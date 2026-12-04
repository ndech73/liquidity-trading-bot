import csv
from datetime import datetime
from types import SimpleNamespace

import pandas as pd
import pytest

import scripts.run_h1_trader as trader


@pytest.fixture
def bot(tmp_path, monkeypatch):
    monkeypatch.setattr(trader, "DECISIONS_CSV", tmp_path / "decisions.csv")
    return trader.H1SniperBot(live=False)


def read_decisions():
    with trader.DECISIONS_CSV.open() as f:
        return list(csv.DictReader(f))


@pytest.mark.parametrize("when, blocked", [
    (datetime(2026, 12, 4, 19, 59), False),  # Friday before 20:00
    (datetime(2026, 12, 4, 20, 0), True),    # Friday 20:00
    (datetime(2026, 12, 5, 12, 0), True),    # Saturday
    (datetime(2026, 12, 6, 12, 0), True),    # Sunday
    (datetime(2026, 12, 7, 0, 0), False),    # Monday
])
def test_weekend_block(when, blocked):
    assert trader.is_weekend_block(when) is blocked


def prepare_live_cycle(bot, monkeypatch, when):
    calls = []
    bot.live = True
    bot.send_orders = True
    bot.active_trade = SimpleNamespace(symbol="EURUSD", direction=1)
    monkeypatch.setattr(bot, "_server_now", lambda: when)
    monkeypatch.setattr(bot, "_refresh_limits", lambda dt: [])
    monkeypatch.setattr(bot, "_sync_open_position", lambda day: True)
    monkeypatch.setattr(bot, "_close_now", lambda reason, day: calls.append(reason))
    monkeypatch.setattr(bot, "_manage_open_trade", lambda day: calls.append("manage"))
    monkeypatch.setattr(bot, "_scan_and_enter", lambda dt, day: calls.append("scan"))
    return calls


def test_friday_evening_closes_trade_and_does_not_scan(bot, monkeypatch):
    calls = prepare_live_cycle(bot, monkeypatch, datetime(2026, 12, 4, 20, 0))
    bot.run_cycle()
    assert calls == ["weekend"]
    assert read_decisions()[0]["reason"].startswith("Weekend block")


def test_failed_weekend_close_is_tried_again(bot, monkeypatch):
    calls = prepare_live_cycle(bot, monkeypatch, datetime(2026, 12, 4, 20, 0))
    bot.run_cycle()
    bot.run_cycle()  # the fake close leaves the trade open
    assert calls == ["weekend", "weekend"]
    assert len(read_decisions()) == 1


def test_before_20_trade_is_not_closed(bot, monkeypatch):
    calls = prepare_live_cycle(bot, monkeypatch, datetime(2026, 12, 4, 19, 0))
    bot.run_cycle()
    assert calls == ["manage"]


def test_every_pair_gets_a_reason(bot, monkeypatch):
    pairs = list(bot.config.pairs)
    strong = pairs[1]
    threshold = bot.config.z_score_threshold

    def fake_candles(symbol, count=60):
        z = -(threshold + (2 if symbol == strong else 1))
        row = {"open": 1.0, "close": 1.1, "z_score": z, "velocity": 0.1}
        return pd.DataFrame([row] * (bot.config.lookback_bars + 10))

    monkeypatch.setattr(bot, "fetch_closed_h1", fake_candles)
    monkeypatch.setattr(
        trader, "validate_pre_trade",
        lambda **kwargs: SimpleNamespace(is_valid=True, spread_pips=1.0, rejection_reason=None),
    )
    bot._scan_and_enter(datetime(2026, 12, 4, 12, 0), "2026-12-04")

    rows = read_decisions()
    assert sorted(r["symbol"] for r in rows) == sorted(pairs)
    assert [r["symbol"] for r in rows if r["status"] == "WOULD_OPEN"] == [strong]