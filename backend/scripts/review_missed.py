"""Shows setups and near-setups from past H1 candles. Places no orders."""
import pandas as pd

from run_h1_trader import CONFIG, H1SniperBot

START = pd.Timestamp("2026-12-02 00:00")  # candle time
NEAR = 1.7  # "almost" stretched enough


def main():
    bot = H1SniperBot(live=True, send_orders=False)
    limit = CONFIG.z_score_threshold
    found = []

    for sym in CONFIG.pairs:
        df = bot.fetch_closed_h1(sym, count=200)
        if df is None:
            print(f"No data for {sym}")
            continue

        for _, row in df.iterrows():
            time = pd.Timestamp(row["time"])
            if time.tzinfo is not None:
                time = time.tz_localize(None)
            z = float(row["z_score"])
            vel = float(row["velocity"])
            if time < START or pd.isna(z) or pd.isna(vel) or abs(z) < NEAR:
                continue

            if z < 0:
                side = "LONG"
                turned = row["close"] > row["open"] and vel > 0
            else:
                side = "SHORT"
                turned = row["close"] < row["open"] and vel < 0

            if abs(z) >= limit and turned:
                verdict = "FULL SETUP"
            elif abs(z) >= limit:
                verdict = "stretched, but not turning back"
            elif turned:
                verdict = "turning, but not stretched enough"
            else:
                continue

            found.append((time, sym, side, z, verdict))

    print("\ncandle time      pair    side   z      result")
    for time, sym, side, z, verdict in sorted(found):
        print(f"{time:%m-%d %H:%M}      {sym}  {side:5}  {z:+.2f}  {verdict}")
    print(f"\nTotal rows: {len(found)}")


if __name__ == "__main__":
    main()