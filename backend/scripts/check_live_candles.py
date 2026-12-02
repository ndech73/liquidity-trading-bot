"""
Checks that the bot reads LIVE closed hourly candles correctly.
It places no orders and does not need an entry window.

What to look for:
  * The "last closed candle" must START one hour BEFORE the current server
    hour. If it starts in the current hour, the bot is reading the unfinished
    candle and something is wrong.
  * z and vel must be real numbers (not nan).
"""

from run_h1_trader import H1SniperBot

bot = H1SniperBot(live=True, send_orders=False)

server_now = bot._server_now()
print(f"\nBroker server time now: {server_now:%Y-%m-%d %H:%M:%S}")
print(f"Last CLOSED candle should start at: {server_now.replace(minute=0, second=0, microsecond=0) - __import__('datetime').timedelta(hours=1):%Y-%m-%d %H:%M}\n")

for sym in bot.config.pairs:
    df = bot.fetch_closed_h1(sym, count=60)
    if df is None or df.empty:
        print(f"{sym}: NO DATA")
        continue
    last = df.iloc[-1]
    print(
        f"{sym}: {len(df)} candles | last closed candle starts {last['time']:%Y-%m-%d %H:%M} "
        f"| open {last['open']} close {last['close']} "
        f"| z {last['z_score']:.2f} | vel {last['velocity']:.6f}"
    )