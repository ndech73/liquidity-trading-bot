#!/usr/bin/env python3
"""
download_binance_crypto.py

Downloads historical 1-hour klines and funding rate history for BTCUSDT and ETHUSDT
from Binance USD-M Perpetual Futures public API (fapi.binance.com).

Strictly partitions data into:
- Development: Earliest available up to 2025-09-30 (exit at 2025-10-01 00:00 UTC)
- Hold-out: 2025-10-01 00:00 UTC to 2026-09-30 (exit at 2026-10-01 00:00 UTC)
- Post-Holdout: 2026-10-01 00:00 UTC up to current date
- Full History: Continuous historical series from inception up to current date
"""

import argparse
import datetime
import os
import sys
import time
import httpx
import pandas as pd

BASE_URL = "https://fapi.binance.com"
DEFAULT_SYMBOLS = ["BTCUSDT", "ETHUSDT"]

# UTC timestamps in milliseconds
DEV_START_MS = 1  # Earliest available
# Development trades end on 2025-09-30, whose exit candle is 2025-10-01 00:00:00 UTC
DEV_END_MS = int(datetime.datetime(2025, 10, 1, 0, 0, 0, tzinfo=datetime.timezone.utc).timestamp() * 1000)
# Hold-out trade entries start on 2025-10-01, whose last exit candle is 2026-10-01 00:00:00 UTC
HOLDOUT_START_MS = int(datetime.datetime(2025, 10, 1, 0, 0, 0, tzinfo=datetime.timezone.utc).timestamp() * 1000)
HOLDOUT_END_MS = int(datetime.datetime(2026, 10, 1, 0, 0, 0, tzinfo=datetime.timezone.utc).timestamp() * 1000)

OUTPUT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "../data_files/crypto"))
DEV_DIR = os.path.join(OUTPUT_DIR, "development")
HOLDOUT_DIR = os.path.join(OUTPUT_DIR, "holdout_locked")
POST_HOLDOUT_DIR = os.path.join(OUTPUT_DIR, "post_holdout")
FULL_DIR = os.path.join(OUTPUT_DIR, "full_history")

os.makedirs(DEV_DIR, exist_ok=True)
os.makedirs(HOLDOUT_DIR, exist_ok=True)
os.makedirs(POST_HOLDOUT_DIR, exist_ok=True)
os.makedirs(FULL_DIR, exist_ok=True)


def fetch_klines(symbol: str, start_time_ms: int, end_time_ms: int) -> pd.DataFrame:
    """Fetch 1h klines paginating forward from start_time_ms to end_time_ms."""
    start_dt_str = datetime.datetime.fromtimestamp(max(1, start_time_ms) / 1000, datetime.timezone.utc).strftime("%Y-%m-%d %H:%M")
    end_dt_str = datetime.datetime.fromtimestamp(end_time_ms / 1000, datetime.timezone.utc).strftime("%Y-%m-%d %H:%M")
    print(f"Fetching 1h klines for {symbol} from {start_dt_str} to {end_dt_str} UTC...")
    klines = []
    current_start = max(1, start_time_ms)
    client = httpx.Client(timeout=30.0)

    while True:
        params = {
            "symbol": symbol,
            "interval": "1h",
            "startTime": current_start,
            "endTime": end_time_ms,
            "limit": 1500,
        }

        try:
            resp = client.get(f"{BASE_URL}/fapi/v1/klines", params=params)
            resp.raise_for_status()
            data = resp.json()
        except Exception as e:
            print(f"Error fetching klines: {e}. Retrying in 2 seconds...")
            time.sleep(2)
            continue

        if not data:
            break

        klines.extend(data)
        last_open_time = data[-1][0]
        current_start = last_open_time + 1
        dt_str = datetime.datetime.fromtimestamp(last_open_time / 1000, datetime.timezone.utc).strftime("%Y-%m-%d %H:%M")
        print(f"  Fetched up to {dt_str} UTC ({len(klines)} total candles)")

        if len(data) < 1500 or current_start >= end_time_ms:
            break
        time.sleep(0.05)

    client.close()

    if not klines:
        return pd.DataFrame()

    df = pd.DataFrame(klines, columns=[
        "open_time", "open", "high", "low", "close", "volume",
        "close_time", "quote_asset_volume", "number_of_trades",
        "taker_buy_base_asset_volume", "taker_buy_quote_asset_volume", "ignore"
    ])
    df["open_time"] = pd.to_numeric(df["open_time"])
    for col in ["open", "high", "low", "close", "volume"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df = df.drop_duplicates(subset=["open_time"]).sort_values("open_time").reset_index(drop=True)
    df["datetime_utc"] = pd.to_datetime(df["open_time"], unit="ms", utc=True)
    return df


def fetch_funding_rates(symbol: str, start_time_ms: int, end_time_ms: int) -> pd.DataFrame:
    """Fetch funding rate history paginating forward from start_time_ms to end_time_ms."""
    start_dt_str = datetime.datetime.fromtimestamp(max(1, start_time_ms) / 1000, datetime.timezone.utc).strftime("%Y-%m-%d %H:%M")
    end_dt_str = datetime.datetime.fromtimestamp(end_time_ms / 1000, datetime.timezone.utc).strftime("%Y-%m-%d %H:%M")
    print(f"Fetching funding rates for {symbol} from {start_dt_str} to {end_dt_str} UTC...")
    rates = []
    current_start = max(1, start_time_ms)
    client = httpx.Client(timeout=30.0)

    while True:
        params = {
            "symbol": symbol,
            "startTime": current_start,
            "endTime": end_time_ms,
            "limit": 1000,
        }

        try:
            resp = client.get(f"{BASE_URL}/fapi/v1/fundingRate", params=params)
            resp.raise_for_status()
            data = resp.json()
        except Exception as e:
            print(f"Error fetching funding rate: {e}. Retrying in 2 seconds...")
            time.sleep(2)
            continue

        if not data:
            break

        rates.extend(data)
        last_funding_time = data[-1]["fundingTime"]
        current_start = last_funding_time + 1
        dt_str = datetime.datetime.fromtimestamp(last_funding_time / 1000, datetime.timezone.utc).strftime("%Y-%m-%d %H:%M")
        print(f"  Fetched up to {dt_str} UTC ({len(rates)} total records)")

        if len(data) < 1000 or current_start >= end_time_ms:
            break
        time.sleep(0.05)

    client.close()

    if not rates:
        return pd.DataFrame()

    df = pd.DataFrame(rates)
    df["fundingTime"] = pd.to_numeric(df["fundingTime"])
    df["fundingRate"] = pd.to_numeric(df["fundingRate"], errors="coerce")
    df = df.drop_duplicates(subset=["fundingTime"]).sort_values("fundingTime").reset_index(drop=True)
    df["datetime_utc"] = pd.to_datetime(df["fundingTime"], unit="ms", utc=True)
    return df


def main():
    parser = argparse.ArgumentParser(description="Binance USD-M Perpetual Data Downloader")
    parser.add_argument("--symbols", nargs="+", default=DEFAULT_SYMBOLS, help="Symbols to download")
    parser.add_argument("--end-date", type=str, default=None, help="End date in YYYY-MM-DD (defaults to now)")
    args = parser.parse_args()

    if args.end_date:
        end_dt = datetime.datetime.strptime(args.end_date, "%Y-%m-%d").replace(tzinfo=datetime.timezone.utc)
        target_end_ms = int(end_dt.timestamp() * 1000)
    else:
        target_end_ms = int(datetime.datetime.now(datetime.timezone.utc).timestamp() * 1000)

    target_dt_str = datetime.datetime.fromtimestamp(target_end_ms / 1000, datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    print("=" * 60)
    print(f"Binance USD-M Perpetual Data Downloader")
    print(f"Target End Date: {target_dt_str}")
    print(f"Symbols: {args.symbols}")
    print("=" * 60)

    for symbol in args.symbols:
        print(f"\n==========================================")
        print(f"Processing {symbol}")
        print(f"==========================================")

        # 1. Download complete history up to target_end_ms
        df_klines = fetch_klines(symbol, 1, target_end_ms)
        df_funding = fetch_funding_rates(symbol, 1, target_end_ms)

        print(f"\n--- Total Download Summary for {symbol} ---")
        print(f"Total klines: {len(df_klines)} | Range: {df_klines['datetime_utc'].iloc[0]} -> {df_klines['datetime_utc'].iloc[-1]}")
        print(f"Total funding: {len(df_funding)} | Range: {df_funding['datetime_utc'].iloc[0]} -> {df_funding['datetime_utc'].iloc[-1]}")

        # Partitions
        dev_klines = df_klines[df_klines["open_time"] <= DEV_END_MS].copy()
        holdout_klines = df_klines[(df_klines["open_time"] >= HOLDOUT_START_MS) & (df_klines["open_time"] <= HOLDOUT_END_MS)].copy()
        post_holdout_klines = df_klines[df_klines["open_time"] >= HOLDOUT_END_MS].copy()
        full_klines = df_klines.copy()

        dev_funding = df_funding[df_funding["fundingTime"] <= DEV_END_MS].copy()
        holdout_funding = df_funding[(df_funding["fundingTime"] >= HOLDOUT_START_MS) & (df_funding["fundingTime"] <= HOLDOUT_END_MS)].copy()
        post_holdout_funding = df_funding[df_funding["fundingTime"] >= HOLDOUT_END_MS].copy()
        full_funding = df_funding.copy()

        # Save Development data (frozen)
        dev_kline_path = os.path.join(DEV_DIR, f"{symbol}_1h.csv")
        dev_funding_path = os.path.join(DEV_DIR, f"{symbol}_funding.csv")
        dev_klines.to_csv(dev_kline_path, index=False)
        dev_funding.to_csv(dev_funding_path, index=False)
        print(f"Saved DEV klines ({len(dev_klines)} rows) -> {dev_kline_path}")
        print(f"Saved DEV funding ({len(dev_funding)} rows) -> {dev_funding_path}")

        # Save Holdout data (locked)
        holdout_kline_path = os.path.join(HOLDOUT_DIR, f"{symbol}_1h.csv")
        holdout_funding_path = os.path.join(HOLDOUT_DIR, f"{symbol}_funding.csv")
        holdout_klines.to_csv(holdout_kline_path, index=False)
        holdout_funding.to_csv(holdout_funding_path, index=False)
        print(f"Saved HOLDOUT klines ({len(holdout_klines)} rows) -> {holdout_kline_path}")
        print(f"Saved HOLDOUT funding ({len(holdout_funding)} rows) -> {holdout_funding_path}")

        # Save Post-Holdout data (new extended data)
        post_kline_path = os.path.join(POST_HOLDOUT_DIR, f"{symbol}_1h.csv")
        post_funding_path = os.path.join(POST_HOLDOUT_DIR, f"{symbol}_funding.csv")
        post_holdout_klines.to_csv(post_kline_path, index=False)
        post_holdout_funding.to_csv(post_funding_path, index=False)
        print(f"Saved POST-HOLDOUT klines ({len(post_holdout_klines)} rows: {post_holdout_klines['datetime_utc'].iloc[0]} -> {post_holdout_klines['datetime_utc'].iloc[-1]}) -> {post_kline_path}")
        print(f"Saved POST-HOLDOUT funding ({len(post_holdout_funding)} rows: {post_holdout_funding['datetime_utc'].iloc[0]} -> {post_holdout_funding['datetime_utc'].iloc[-1]}) -> {post_funding_path}")

        # Save Full continuous history
        full_kline_path = os.path.join(FULL_DIR, f"{symbol}_1h.csv")
        full_funding_path = os.path.join(FULL_DIR, f"{symbol}_funding.csv")
        full_klines.to_csv(full_kline_path, index=False)
        full_funding.to_csv(full_funding_path, index=False)
        print(f"Saved FULL klines ({len(full_klines)} rows: {full_klines['datetime_utc'].iloc[0]} -> {full_klines['datetime_utc'].iloc[-1]}) -> {full_kline_path}")
        print(f"Saved FULL funding ({len(full_funding)} rows: {full_funding['datetime_utc'].iloc[0]} -> {full_funding['datetime_utc'].iloc[-1]}) -> {full_funding_path}")

    print("\nAll downloads, extensions, and partitions successfully completed.")


if __name__ == "__main__":
    main()
