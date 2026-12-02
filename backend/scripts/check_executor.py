"""
Test your existing MT5Executor: open one tiny trade, then close it.

It uses open_order() and close_position() from app/execution/mt5_executor.py,
exactly the way the bot would. Demo account only.
"""

import time

from app.execution.mt5_executor import MT5Executor

SYMBOL = "EURUSD"
LOT = 0.01
STOP_PIPS = 15
TARGET_PIPS = 30
MAX_SPREAD_PIPS = 3.0


def main():
    ex = MT5Executor()
    if not ex.connect():
        print("Could not connect to MT5.")
        return
    print("Connected.")

    # Safety: demo only
    account = ex.get_account_info()
    print(f"Account {account.login} on {account.server}, balance {account.balance}")
    if account.trade_mode != 0:  # 0 = demo
        print("STOP: not a demo account. Nothing was traded.")
        return

    # Is Algo Trading on? (we only LOOK here, we do not touch the button)
    terminal = ex.get_terminal_info()
    print("Algo Trading allowed:", terminal.trade_allowed)
    if not terminal.trade_allowed:
        print("STOP: turn the Algo Trading button green in MT5, then run again.")
        return

    # Price and pip size
    mt5 = ex.mt5
    info = mt5.symbol_info(SYMBOL)
    tick = mt5.symbol_info_tick(SYMBOL)
    pip = info.point * 10 if info.digits in (3, 5) else info.point
    spread_pips = (tick.ask - tick.bid) / pip
    print(f"{SYMBOL} spread: {spread_pips:.1f} pips")
    if spread_pips > MAX_SPREAD_PIPS:
        print("STOP: spread too wide right now.")
        return

    # Open a buy with a stop and a target
    entry = tick.ask
    result = ex.open_order(
        symbol=SYMBOL,
        order_type="buy",
        volume=LOT,
        stop_loss=entry - STOP_PIPS * pip,
        take_profit=entry + TARGET_PIPS * pip,
        comment="executor test",
    )
    print("OPEN:", result)
    if not result.get("success"):
        print("The executor could NOT place the order.")
        return

    # Look at the open position
    time.sleep(3)
    positions = ex.get_positions(SYMBOL)
    print("Open positions:", positions)
    mine = [p for p in positions if p["ticket"] == result["ticket"]
            or p.get("ticket") == result.get("ticket")]
    if not positions:
        print("No open position found (stop or target may have hit).")
        return
    pos = mine[0] if mine else positions[0]

    # Close it
    close_result = ex.close_position(
        ticket=pos["ticket"],
        symbol=SYMBOL,
        volume=pos["volume"],
        order_type="buy",
    )
    print("CLOSE:", close_result)
    if close_result.get("success"):
        print("The executor opens and closes trades correctly.")
    else:
        print("Close FAILED. Close the trade by hand in MT5.")


if __name__ == "__main__":
    main()