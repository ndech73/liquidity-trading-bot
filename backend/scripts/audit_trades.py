import json

import rpyc

# This part runs inside Wine, where MT5 lives
REMOTE_CODE = """
import json
from datetime import datetime, timedelta
import MetaTrader5 as mt5

if not mt5.initialize():
    result = json.dumps({"error": str(mt5.last_error())})
else:
    start = datetime.now() - timedelta(days=7)
    end = datetime.now() + timedelta(days=2)
    deals = mt5.history_deals_get(start, end) or []
    orders = mt5.history_orders_get(start, end) or []
    positions = mt5.positions_get() or []
    result = json.dumps({
        "deals": [d._asdict() for d in deals],
        "orders": [o._asdict() for o in orders],
        "open": [p._asdict() for p in positions],
    })
"""

REASONS = {0: "manual", 1: "phone", 2: "web", 3: "bot",
           4: "stop loss", 5: "take profit", 6: "stop out"}


def clock(seconds):
    # MT5 times are broker server time
    from datetime import datetime, timezone
    return datetime.fromtimestamp(seconds, timezone.utc).strftime("%m-%d %H:%M:%S")


def main():
    conn = rpyc.classic.connect("127.0.0.1", 18812)
    conn.execute(REMOTE_CODE)
    data = json.loads(conn.eval("result"))

    if "error" in data:
        print("MT5 error:", data["error"])
        return

    # The first order of a position holds the starting stop and target
    first_order = {}
    for o in sorted(data["orders"], key=lambda x: x["time_setup"]):
        first_order.setdefault(o["position_id"], o)

    # Group buys and sells that belong to the same trade
    trades = {}
    for d in data["deals"]:
        if d["type"] in (0, 1):  # skip deposits and other money moves
            trades.setdefault(d["position_id"], []).append(d)

    print("=== TRADES (server time) ===")
    total = 0.0
    for pid, deals in sorted(trades.items(), key=lambda x: x[1][0]["time"]):
        deals.sort(key=lambda x: x["time"])
        opens = [d for d in deals if d["entry"] == 0]
        closes = [d for d in deals if d["entry"] != 0]
        money = sum(d["profit"] + d["commission"] + d["swap"] + d.get("fee", 0)
                    for d in deals)
        first = opens[0] if opens else deals[0]
        order = first_order.get(pid, {})
        side = ("BUY" if first["type"] == 0 else "SELL") if opens else "?"

        print(f"\n#{pid} {first['symbol']} {side} lot={first['volume']}")
        if opens:
            print(f"  open : {clock(first['time'])} at {first['price']}")
        print(f"  start stop={order.get('sl')} target={order.get('tp')}")
        for c in closes:
            why = REASONS.get(c["reason"], c["reason"])
            print(f"  close: {clock(c['time'])} at {c['price']} "
                  f"lot={c['volume']} why={why}")
        if closes:
            print(f"  money: {money:+.2f}")
            total += money
        else:
            print("  still open (or no close found)")

    print(f"\nTotal for trades with a close: {total:+.2f}")

    print("\n=== OPEN NOW ===")
    for p in data["open"]:
        print(f"{p['symbol']} {'BUY' if p['type'] == 0 else 'SELL'} "
              f"lot={p['volume']} open={p['price_open']} "
              f"stop={p['sl']} target={p['tp']} money={p['profit']:+.2f}")
    if not data["open"]:
        print("none")


if __name__ == "__main__":
    main()