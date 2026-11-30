import numpy as np
import pytest

from app.evaluation.trade_manager import Bars, TradeRules, simulate_trade

P = 1.1000
PLAIN = TradeRules()  # stop 15, target 20, breakeven off
LOCK = TradeRules(be_trigger_pips=15, be_lock_pips=10)


def bar(o, h, l, c, hour=10, spread=0.0, day=1):
    return (o, h, l, c, spread, hour, day)


def make_bars(rows):
    o, h, l, c, s, hr, d = (np.array(col, dtype=float) for col in zip(*rows))
    return Bars(open=o, high=h, low=l, close=c, spread=s,
                hour=hr.astype(int), day=d.astype(int))


def test_buy_hits_target():
    bars = make_bars([
        bar(P, P + 0.0005, P - 0.0005, P + 0.0002),
        bar(P + 0.0002, P + 0.0021, P + 0.0001, P + 0.0020),
    ])
    r = simulate_trade(bars, 0, "buy", PLAIN)
    assert r.reason == "target"
    assert r.pips == pytest.approx(20)
    assert r.dollars == pytest.approx(2.0)


def test_buy_hits_stop():
    bars = make_bars([
        bar(P, P + 0.0005, P - 0.0005, P + 0.0002),
        bar(P, P + 0.0002, P - 0.0016, P - 0.0015),
    ])
    r = simulate_trade(bars, 0, "buy", PLAIN)
    assert r.reason == "stop"
    assert r.pips == pytest.approx(-15)
    assert r.dollars == pytest.approx(-1.5)


def test_stop_wins_when_one_candle_touches_both():
    bars = make_bars([
        bar(P, P + 0.0001, P - 0.0001, P),
        bar(P, P + 0.0025, P - 0.0020, P),
    ])
    r = simulate_trade(bars, 0, "buy", PLAIN)
    assert r.reason == "stop"
    assert r.pips == pytest.approx(-15)


def test_breakeven_locks_one_dollar():
    bars = make_bars([
        bar(P, P + 0.0005, P - 0.0005, P + 0.0002),
        bar(P + 0.0002, P + 0.0016, P + 0.0001, P + 0.0014),
        bar(P + 0.0012, P + 0.0013, P + 0.0009, P + 0.0010),
    ])
    r = simulate_trade(bars, 0, "buy", LOCK)
    assert r.reason == "lock"
    assert r.pips == pytest.approx(10)
    assert r.dollars == pytest.approx(1.0)
    assert r.exit_index == 2


def test_lock_is_not_guaranteed_when_price_opens_below_it():
    # Candle 1 reaches the trigger, then drops to +5 inside the same candle.
    # The lock only starts next candle, which opens at +6 (below the +10 lock).
    bars = make_bars([
        bar(P, P + 0.0005, P - 0.0005, P + 0.0002),
        bar(P + 0.0002, P + 0.0016, P + 0.0005, P + 0.0006),
        bar(P + 0.0006, P + 0.0008, P + 0.0003, P + 0.0004),
    ])
    r = simulate_trade(bars, 0, "buy", LOCK)
    assert r.reason == "lock"
    assert r.exit_index == 2
    assert r.pips == pytest.approx(6)
    assert r.dollars == pytest.approx(0.6)


def test_breakeven_off_means_no_lock_exit():
    bars = make_bars([
        bar(P, P + 0.0005, P - 0.0005, P + 0.0002),
        bar(P + 0.0002, P + 0.0016, P + 0.0001, P + 0.0014),
        bar(P + 0.0012, P + 0.0013, P + 0.0009, P + 0.0010),
    ])
    r = simulate_trade(bars, 0, "buy", PLAIN)
    assert r.reason == "time"
    assert r.pips == pytest.approx(10)


def test_sell_target_pays_the_spread():
    bars = make_bars([
        bar(P, P + 0.0003, P - 0.0003, P - 0.0001, spread=1),
        bar(P - 0.0002, P - 0.0001, P - 0.0022, P - 0.0020, spread=1),
    ])
    r = simulate_trade(bars, 0, "sell", PLAIN)
    assert r.reason == "target"
    assert r.pips == pytest.approx(20)


def test_sell_needs_one_extra_pip_because_of_spread():
    # Bid low is 19 pips below entry, but we close at the ask (+1 pip), so
    # only 18 pips are available. Target must NOT be hit.
    bars = make_bars([
        bar(P, P + 0.0003, P - 0.0003, P - 0.0001, spread=1),
        bar(P - 0.0002, P - 0.0001, P - 0.0019, P - 0.0018, spread=1),
    ])
    r = simulate_trade(bars, 0, "sell", PLAIN)
    assert r.reason == "time"
    assert r.pips == pytest.approx(17)


def test_buy_pays_the_ask():
    bars = make_bars([
        bar(P, P + 0.0001, P - 0.0001, P, spread=2),
    ])
    r = simulate_trade(bars, 0, "buy", PLAIN)
    assert r.entry_price == pytest.approx(P + 0.0002)
    assert r.reason == "time"
    assert r.pips == pytest.approx(-2)
    assert r.dollars == pytest.approx(-0.2)


def test_gap_through_stop_fills_at_open_not_at_stop():
    bars = make_bars([
        bar(P, P + 0.0001, P - 0.0001, P),
        bar(P - 0.0020, P - 0.0019, P - 0.0022, P - 0.0021),
    ])
    r = simulate_trade(bars, 0, "buy", PLAIN)
    assert r.reason == "stop"
    assert r.pips == pytest.approx(-20)
    assert r.dollars == pytest.approx(-2.0)


def test_no_overnight_force_close_hour():
    bars = make_bars([
        bar(P, P + 0.0002, P - 0.0002, P + 0.0001, hour=20),
        bar(P + 0.0001, P + 0.0004, P - 0.0001, P + 0.0003, hour=21),
        bar(P + 0.0003, P + 0.0050, P + 0.0002, P + 0.0040, hour=22),
    ])
    r = simulate_trade(bars, 0, "buy", PLAIN)
    assert r.reason == "time"
    assert r.exit_index == 1
    assert r.pips == pytest.approx(3)


def test_new_day_closes_the_trade():
    bars = make_bars([
        bar(P, P + 0.0003, P - 0.0003, P + 0.0002, hour=10, day=1),
        bar(P + 0.0002, P + 0.0050, P + 0.0001, P + 0.0040, hour=10, day=2),
    ])
    r = simulate_trade(bars, 0, "buy", PLAIN)
    assert r.reason == "time"
    assert r.exit_index == 0
    assert r.pips == pytest.approx(2)


def test_entry_after_force_close_hour_is_refused():
    bars = make_bars([bar(P, P, P, P, hour=23)])
    with pytest.raises(ValueError):
        simulate_trade(bars, 0, "buy", PLAIN)


def test_bad_rules_are_refused():
    with pytest.raises(ValueError):
        TradeRules(be_trigger_pips=10, be_lock_pips=12)   # lock above trigger
    with pytest.raises(ValueError):
        TradeRules(be_trigger_pips=25, be_lock_pips=10)   # trigger above target
    with pytest.raises(ValueError):
        TradeRules(stop_pips=0)


def test_bad_direction_is_refused():
    bars = make_bars([bar(P, P, P, P)])
    with pytest.raises(ValueError):
        simulate_trade(bars, 0, "long", PLAIN)