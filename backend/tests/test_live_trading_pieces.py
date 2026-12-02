import pytest

from app.exit.live_exit import rebuild_trade_state, stop_is_valid, update_after_bar
from app.exit.sniper_exit_manager import SniperExitManager
from app.guard.history_summary import summarize_bot_positions


def make_trade(symbol="EURUSD", direction=1, entry=1.1000, max_bars=24):
    mgr = SniperExitManager(lot_size=0.01)
    return mgr.init_trade(
        symbol=symbol, direction=direction, entry_price=entry,
        stop_pips=15, target_pips=30, breakeven_trigger_pips=18,
        breakeven_lock_pips=3, trailing_pullback_pips=15, max_bars=max_bars,
    )


def test_small_move_changes_nothing():
    t = make_trade()
    u = update_after_bar(t, bar_high=1.1010, bar_low=1.0995)
    assert u.new_stop is None and not u.close_now
    assert t.bars_held == 1
    assert t.peak_price == pytest.approx(1.1010)


def test_breakeven_long():
    t = make_trade()
    assert t.initial_stop_price == pytest.approx(1.0985)
    u = update_after_bar(t, bar_high=1.1019, bar_low=1.1000)  # +19 pips
    assert u.new_stop == pytest.approx(1.1003)
    assert t.breakeven_active


def test_target_floor_long():
    t = make_trade()
    u = update_after_bar(t, bar_high=1.1031, bar_low=1.1000)  # +31 pips
    assert u.new_stop == pytest.approx(1.1030)
    assert t.target_reached


def test_trailing_long():
    t = make_trade()
    update_after_bar(t, bar_high=1.1031, bar_low=1.1000)
    u = update_after_bar(t, bar_high=1.1060, bar_low=1.1035)
    assert u.new_stop == pytest.approx(1.1045)  # 15 pips below the peak


def test_breakeven_short():
    t = make_trade(direction=-1)
    assert t.initial_stop_price == pytest.approx(1.1015)
    u = update_after_bar(t, bar_high=1.1000, bar_low=1.0981)  # +19 pips
    assert u.new_stop == pytest.approx(1.0997)
    assert t.breakeven_active


def test_jpy_pip_size():
    t = make_trade(symbol="EURJPY", entry=160.00)
    assert t.initial_stop_price == pytest.approx(159.85)
    u = update_after_bar(t, bar_high=160.19, bar_low=160.00)  # +19 pips
    assert u.new_stop == pytest.approx(160.03)


def test_time_limit():
    t = make_trade(max_bars=2)
    first = update_after_bar(t, bar_high=1.1005, bar_low=1.0998)
    assert not first.close_now
    second = update_after_bar(t, bar_high=1.1005, bar_low=1.0998)
    assert second.close_now and second.reason == "time_limit"


def test_stop_is_valid():
    assert stop_is_valid(1, 1.0990, bid=1.1000, ask=1.1001, min_distance=0.0, margin=0.00001)
    assert not stop_is_valid(1, 1.1002, bid=1.1000, ask=1.1001, min_distance=0.0, margin=0.00001)
    assert stop_is_valid(-1, 1.1010, bid=1.1000, ask=1.1001, min_distance=0.0, margin=0.00001)
    assert not stop_is_valid(-1, 1.0995, bid=1.1000, ask=1.1001, min_distance=0.0, margin=0.00001)


def test_rebuild_fresh_trade():
    mgr = SniperExitManager(lot_size=0.01)
    t = rebuild_trade_state(
        mgr, "EURUSD", 1, 1.1000, broker_stop=1.0985,
        prior_highs=[], prior_lows=[],
        stop_pips=15, target_pips=30, breakeven_trigger_pips=18,
        breakeven_lock_pips=3, trailing_pullback_pips=15, max_bars=24,
    )
    assert t.peak_price == pytest.approx(1.1000)
    assert t.bars_held == 0
    assert not t.breakeven_active and not t.target_reached


def test_rebuild_trade_after_target():
    mgr = SniperExitManager(lot_size=0.01)
    t = rebuild_trade_state(
        mgr, "EURUSD", 1, 1.1000, broker_stop=1.1030,
        prior_highs=[1.1010, 1.1042], prior_lows=[1.0995, 1.1020],
        stop_pips=15, target_pips=30, breakeven_trigger_pips=18,
        breakeven_lock_pips=3, trailing_pullback_pips=15, max_bars=24,
    )
    assert t.peak_price == pytest.approx(1.1042)
    assert t.bars_held == 2
    assert t.breakeven_active and t.target_reached
    assert t.active_stop_price == pytest.approx(1.1030)


def test_history_summary():
    M = 100888
    # (ticket, position_id, time, entry, magic, symbol, profit,
    #  commission, swap, fee, reason, deal_type)
    rows = [
        (1, 500, 1000, 0, M, "EURUSD", 0.0, 0.0, 0.0, 0.0, 3, 0),
        (2, 500, 2000, 1, M, "EURUSD", -1.40, 0.0, -0.05, 0.0, 4, 1),   # stop hit
        (3, 600, 1100, 0, M, "GBPUSD", 0.0, 0.0, 0.0, 0.0, 3, 1),
        (4, 600, 3000, 1, M, "GBPUSD", 3.00, 0.0, 0.0, 0.0, 3, 0),      # bot closed
        (5, 700, 1200, 0, 0, "USDCHF", 0.0, 0.0, 0.0, 0.0, 0, 0),       # manual trade
        (6, 700, 3100, 1, 0, "USDCHF", -9.0, 0.0, 0.0, 0.0, 0, 1),
        (7, 0, 1500, 2, 0, "", 100.0, 0.0, 0.0, 0.0, 0, 2),             # deposit
        (8, 800, 1300, 0, M, "EURJPY", 0.0, 0.0, 0.0, 0.0, 3, 0),       # still open
        (9, 900, 100, 0, M, "EURUSD", 0.0, 0.0, 0.0, 0.0, 3, 0),
        (10, 900, 150, 1, M, "EURUSD", -1.0, 0.0, 0.0, 0.0, 4, 1),      # before the window
    ]
    result = summarize_bot_positions(rows, M, window_start=1000, window_end=4000)
    assert len(result) == 2
    assert result[0]["position_id"] == 500
    assert result[0]["net_usd"] == pytest.approx(-1.45)
    assert result[0]["reason"] == 4
    assert result[1]["position_id"] == 600
    assert result[1]["net_usd"] == pytest.approx(3.00)