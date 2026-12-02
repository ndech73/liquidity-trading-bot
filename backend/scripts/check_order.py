"""
Order test: can Python open and close a trade on the MT5 DEMO account?

What it does, in order:
1. Connects to MT5 through the bridge.
2. Refuses to continue if the account is not a demo account.
3. Checks the spread (the cost to enter). Stops if it is too big.
4. Opens ONE tiny buy trade (0.01 lot) with a stop and a target.
5. Waits 5 seconds, then closes it.
6. Prints every step so you can see what worked.
"""

import time
import rpyc

SYMBOL = "EURUSD"
LOT = 0.01
STOP_PIPS = 15
TARGET_PIPS = 20
MAX_SPREAD_PIPS = 3.0   # do not trade if the spread is bigger than this
DEVIATION = 20          # how many points of price movement we accept
MAGIC = 987654          # a number that marks trades as "made by this test"
BRIDGE_HOST = "127.0.0.1"
BRIDGE_PORT = 18812


def main():
    # 1. Connect to the bridge
    conn = rpyc.classic.connect(BRIDGE_HOST, BRIDGE_PORT)
    mt5 = conn.modules.MetaTrader5
    print("Connected to the bridge.")

    if not mt5.initialize():
        print("MT5 initialize failed:", mt5.last_error())
        return

    # 2. Safety: demo accounts only
    account = mt5.account_info()
    if account is None:
        print("Could not read the account:", mt5.last_error())
        return
    print(f"Account {account.login} on {account.server}, balance {account.balance}")
    if account.trade_mode != 0:  # 0 = demo, 1 = contest, 2 = real
        print("STOP: this is not a demo account. Nothing was traded.")
        return

    # 3. Get the symbol and check the spread
    if not mt5.symbol_select(SYMBOL, True):
        print(f"Could not select {SYMBOL}:", mt5.last_error())
        return
    info = mt5.symbol_info(SYMBOL)
    tick = mt5.symbol_info_tick(SYMBOL)
    if info is None or tick is None:
        print("No price data for", SYMBOL)
        return

    point = info.point
    pip = point * 10 if info.digits in (3, 5) else point
    spread_pips = (tick.ask - tick.bid) / pip
    print(f"{SYMBOL}: bid {tick.bid}, ask {tick.ask}, spread {spread_pips:.1f} pips")
    if spread_pips > MAX_SPREAD_PIPS:
        print("STOP: spread is too wide right now. Try again later.")
        return

    # Pick a fill type the broker accepts
    if info.filling_mode & 1:
        filling = mt5.ORDER_FILLING_FOK
    elif info.filling_mode & 2:
        filling = mt5.ORDER_FILLING_IOC
    else:
        filling = mt5.ORDER_FILLING_RETURN

    # 4. Open one buy trade with a stop and a target
    price = tick.ask
    open_request = {
        "action": mt5.TRADE_ACTION_DEAL,
        "symbol": SYMBOL,
        "volume": LOT,
        "type": mt5.ORDER_TYPE_BUY,
        "price": price,
        "sl": round(price - STOP_PIPS * pip, info.digits),
        "tp": round(price + TARGET_PIPS * pip, info.digits),
        "deviation": DEVIATION,
        "magic": MAGIC,
        "comment": "order test",
        "type_time": mt5.ORDER_TIME_GTC,
        "type_filling": filling,
    }

    # The ** sends every detail by name (this is the fix)
    result = mt5.order_send(**open_request)
    if result is None:
        print("order_send returned nothing:", mt5.last_error())
        return
    print(f"OPEN result: code {result.retcode}, comment '{result.comment}'")
    if result.retcode != mt5.TRADE_RETCODE_DONE:
        print("The order was NOT placed. See the code above.")
        return

    print(f"Order placed. Ticket {result.order}, filled at {result.price}")

    # 5. Wait, then close it
    time.sleep(5)
    positions = mt5.positions_get(symbol=SYMBOL)
    mine = [p for p in positions if p.magic == MAGIC] if positions else []
    if not mine:
        print("The trade is already closed (stop or target was hit).")
        return

    pos = mine[0]
    tick = mt5.symbol_info_tick(SYMBOL)
    close_request = {
        "action": mt5.TRADE_ACTION_DEAL,
        "symbol": SYMBOL,
        "volume": pos.volume,
        "type": mt5.ORDER_TYPE_SELL,   # selling closes a buy
        "position": pos.ticket,
        "price": tick.bid,
        "deviation": DEVIATION,
        "magic": MAGIC,
        "comment": "order test close",
        "type_time": mt5.ORDER_TIME_GTC,
        "type_filling": filling,
    }

    result = mt5.order_send(**close_request)
    if result is None:
        print("close returned nothing:", mt5.last_error())
        return
    print(f"CLOSE result: code {result.retcode}, comment '{result.comment}'")
    if result.retcode == mt5.TRADE_RETCODE_DONE:
        print("Trade closed. The full open + close cycle works.")
    else:
        print("Close FAILED. Close it by hand in MT5.")


if __name__ == "__main__":
    main()