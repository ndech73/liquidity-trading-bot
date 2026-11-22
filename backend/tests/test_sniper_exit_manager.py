import pytest
from app.exit.sniper_exit_manager import SniperExitManager


def test_initial_stop_loss_hit():
    manager = SniperExitManager(lot_size=0.10)
    # Long trade on EURUSD at 1.08000. Stop is 10 pips = 1.07900
    trade = manager.init_trade(
        symbol="EURUSD",
        direction=1,
        entry_price=1.08000,
        stop_pips=10.0,
        target_pips=10.0,
    )
    assert trade.active_stop_price == pytest.approx(1.07900)

    # Bar 1: Price drops to 1.07880 (hits stop)
    decision = manager.evaluate_bar(
        trade=trade,
        candle_open=1.07950,
        candle_high=1.08010,
        candle_low=1.07880,
        candle_close=1.07890,
    )
    assert decision is not None
    assert decision.should_exit is True
    assert decision.exit_reason == "stop_loss"
    assert pytest.approx(decision.exit_price) == 1.07900
    assert pytest.approx(decision.profit_pips) == -10.0
    assert pytest.approx(decision.profit_usd) == -10.0


def test_dynamic_breakeven_triggers_and_protects():
    manager = SniperExitManager(lot_size=0.10)
    trade = manager.init_trade(
        symbol="EURUSD",
        direction=1,
        entry_price=1.08000,
        stop_pips=10.0,
        target_pips=10.0,
        breakeven_trigger_pips=6.0,
        breakeven_lock_pips=1.0,
    )

    # Bar 1: Price pushes up to 1.08065 (+6.5 pips). Breakeven should trigger!
    decision = manager.evaluate_bar(
        trade=trade,
        candle_open=1.08000,
        candle_high=1.08065,
        candle_low=1.07990,
        candle_close=1.08050,
    )
    # Does not exit, but stop is moved to entry + 1 pip (1.08010)
    assert decision is None
    assert trade.breakeven_active is True
    assert pytest.approx(trade.active_stop_price) == 1.08010

    # Bar 2: Market violently reverses down to 1.07950!
    # Instead of taking a -10 pip loss, trade is stopped at breakeven (+1 pip)!
    decision_be = manager.evaluate_bar(
        trade=trade,
        candle_open=1.08040,
        candle_high=1.08045,
        candle_low=1.07950,
        candle_close=1.07960,
    )
    assert decision_be is not None
    assert decision_be.should_exit is True
    assert decision_be.exit_reason == "breakeven"
    assert pytest.approx(decision_be.exit_price) == 1.08010
    assert pytest.approx(decision_be.profit_pips) == 1.0
    assert pytest.approx(decision_be.profit_usd) == 1.0  # Kept $1 profit, avoided $10 loss!


def test_anti_early_exit_and_runner_trailing():
    manager = SniperExitManager(lot_size=0.10)
    trade = manager.init_trade(
        symbol="EURUSD",
        direction=1,
        entry_price=1.08000,
        stop_pips=10.0,
        target_pips=10.0,
        breakeven_trigger_pips=6.0,
        trailing_pullback_pips=5.0,
    )

    # Bar 1: Reaches +8 pips (1.08080). Anti-early exit ensures trade is NOT closed early!
    d1 = manager.evaluate_bar(
        trade=trade,
        candle_open=1.08000,
        candle_high=1.08080,
        candle_low=1.08000,
        candle_close=1.08075,
    )
    assert d1 is None  # Still holding, letting it run!
    assert trade.target_reached is False

    # Bar 2: Explodes to +18 pips (1.08180)!
    # Target reached (+10 pips locked). Trailing stop is peak (1.08180) - 5 pips = 1.08130 (+13 pips)
    d2 = manager.evaluate_bar(
        trade=trade,
        candle_open=1.08075,
        candle_high=1.08180,
        candle_low=1.08070,
        candle_close=1.08160,
    )
    assert d2 is None  # Still holding!
    assert trade.target_reached is True
    assert pytest.approx(trade.active_stop_price) == 1.08130

    # Bar 3: Price pulls back to 1.08125, hitting the 1.08130 trailing stop!
    d3 = manager.evaluate_bar(
        trade=trade,
        candle_open=1.08160,
        candle_high=1.08170,
        candle_low=1.08125,
        candle_close=1.08130,
    )
    assert d3 is not None
    assert d3.should_exit is True
    assert d3.exit_reason == "trailing_runner"
    assert pytest.approx(d3.profit_pips) == 13.0
    assert pytest.approx(d3.profit_usd) == 13.0  # Captured $13.00 (> $10 daily target)!
