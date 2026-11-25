#!/usr/bin/env python3
"""
download_binance_liq_half1.py

Downloads STRICTLY Half 1 of Development Data (2021-12-01 to 2023-10-31 UTC)
for BTCUSDT and ETHUSDT from data.binance.vision public archives:
  - 5m klines
  - 5m premiumIndexKlines (Perp-vs-Index Basis)
  - 5m metrics (Open Interest, Long/Short ratios, Taker buy/sell ratio)

Strictly aligns metrics `create_time = T` with kline `open_time = T - 5m`
(so both are known simultaneously at bar close T / next bar open T).
Half 2 (2023-11-01 onward) and Hold-out are NOT downloaded or touched.
"""

import asyncio
import datetime
import io
import os
import zipfile
import httpx
import pandas as pd

SYMBOLS = ["BTCUSDT", "ETHUSDT"]
START_DATE = datetime.date(2021, 12, 1)
END_DATE = datetime.date(2023, 10, 31)

MONTHS = []
y, m = 2021, 12
while (y, m) <= (2023, 10):
    MONTHS.append(f"{y:04d}-{m:02d}")
    m += 1
    if m > 12:
        m = 1
        y += 1

DATES = []
d = START_DATE
while d <= END_DATE:
    DATES.append(d.strftime("%Y-%m-%d"))
    d += datetime.timedelta(days=1)

OUT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "../data_files/crypto/half1_liq"))
os.makedirs(OUT_DIR, exist_ok=True)


def parse_kline_csv(raw_bytes: bytes, prefix: str = "") -> pd.DataFrame:
    text = raw_bytes.decode("utf-8")
    first_line = text.splitlines()[0] if text else ""
    has_header = not first_line[0].isdigit() if first_line else False
    cols = [
        "open_time", f"{prefix}open", f"{prefix}high", f"{prefix}low", f"{prefix}close",
        f"{prefix}volume", "close_time", f"{prefix}quote_volume", f"{prefix}count",
        f"{prefix}taker_buy_vol", f"{prefix}taker_buy_quote_vol", "ignore"
    ]
    df = pd.read_csv(io.StringIO(text), header=0 if has_header else None, names=cols)
    df["open_time"] = pd.to_numeric(df["open_time"])
    for c in [f"{prefix}open", f"{prefix}high", f"{prefix}low", f"{prefix}close", f"{prefix}volume", f"{prefix}taker_buy_vol"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    return df[["open_time", f"{prefix}open", f"{prefix}high", f"{prefix}low", f"{prefix}close", f"{prefix}volume", f"{prefix}taker_buy_vol"]]


async def fetch_zip(client: httpx.AsyncClient, sem: asyncio.Semaphore, url: str) -> bytes | None:
    async with sem:
        for attempt in range(3):
            try:
                r = await client.get(url)
                if r.status_code == 200:
                    return r.content
                if r.status_code == 404:
                    return None
            except Exception:
                await asyncio.sleep(1.0 * (attempt + 1))
        return None


async def download_symbol(symbol: str):
    print(f"\n=== Downloading Half 1 (2021-12 to 2023-10) for {symbol} ===")
    sem = asyncio.Semaphore(30)
    timeout = httpx.Timeout(30.0)
    async with httpx.AsyncClient(timeout=timeout) as client:
        # 1. Monthly klines & premiumIndexKlines
        kline_urls = [
            f"https://data.binance.vision/data/futures/um/monthly/klines/{symbol}/5m/{symbol}-5m-{ym}.zip"
            for ym in MONTHS
        ]
        prem_urls = [
            f"https://data.binance.vision/data/futures/um/monthly/premiumIndexKlines/{symbol}/5m/{symbol}-5m-{ym}.zip"
            for ym in MONTHS
        ]
        metric_urls = [
            f"https://data.binance.vision/data/futures/um/daily/metrics/{symbol}/{symbol}-metrics-{dt}.zip"
            for dt in DATES
        ]

        print(f"Fetching {len(kline_urls)} monthly klines, {len(prem_urls)} monthly premiumIndex, {len(metric_urls)} daily metrics...")
        k_blobs, p_blobs, m_blobs = await asyncio.gather(
            asyncio.gather(*(fetch_zip(client, sem, u) for u in kline_urls)),
            asyncio.gather(*(fetch_zip(client, sem, u) for u in prem_urls)),
            asyncio.gather(*(fetch_zip(client, sem, u) for u in metric_urls)),
        )

    # Parse klines
    k_frames = []
    for ym, blob in zip(MONTHS, k_blobs):
        if blob is None:
            print(f"  WARN: missing kline month {ym}")
            continue
        with zipfile.ZipFile(io.BytesIO(blob)) as z:
            k_frames.append(parse_kline_csv(z.read(z.namelist()[0]), prefix=""))
    df_k = pd.concat(k_frames, ignore_index=True).drop_duplicates("open_time").sort_values("open_time")

    # Parse premiumIndexKlines
    p_frames = []
    for ym, blob in zip(MONTHS, p_blobs):
        if blob is None:
            print(f"  WARN: missing premium month {ym}")
            continue
        with zipfile.ZipFile(io.BytesIO(blob)) as z:
            df_p_m = parse_kline_csv(z.read(z.namelist()[0]), prefix="prem_")
            p_frames.append(df_p_m[["open_time", "prem_open", "prem_high", "prem_low", "prem_close"]])
    df_p = pd.concat(p_frames, ignore_index=True).drop_duplicates("open_time").sort_values("open_time")

    # Parse metrics
    m_frames = []
    missing_metrics = 0
    for dt, blob in zip(DATES, m_blobs):
        if blob is None:
            missing_metrics += 1
            continue
        with zipfile.ZipFile(io.BytesIO(blob)) as z:
            text = z.read(z.namelist()[0]).decode("utf-8")
            m_frames.append(pd.read_csv(io.StringIO(text)))
    df_m = pd.concat(m_frames, ignore_index=True)
    # create_time T is snapshot at close of bar [T-5m, T), so shift -5m to match kline open_time
    df_m["metrics_ms"] = (
        (pd.to_datetime(df_m["create_time"], utc=True) - pd.Timestamp("1970-01-01", tz="UTC"))
        // pd.Timedelta(milliseconds=1)
    )
    df_m["open_time"] = df_m["metrics_ms"] - 300_000
    for col in ["sum_open_interest", "sum_open_interest_value", "count_toptrader_long_short_ratio",
                "sum_toptrader_long_short_ratio", "count_long_short_ratio", "sum_taker_long_short_vol_ratio"]:
        df_m[col] = pd.to_numeric(df_m[col], errors="coerce")
    df_m = df_m.drop_duplicates("open_time").sort_values("open_time")

    print(f"Parsed for {symbol}: klines={len(df_k)}, prem={len(df_p)}, metrics={len(df_m)} (missing metric days={missing_metrics})")

    # Merge on open_time
    merged = df_k.merge(df_p, on="open_time", how="inner").merge(
        df_m[["open_time", "sum_open_interest", "sum_open_interest_value",
              "count_toptrader_long_short_ratio", "count_long_short_ratio", "sum_taker_long_short_vol_ratio"]],
        on="open_time",
        how="left",
    )
    merged["dt_open"] = pd.to_datetime(merged["open_time"], unit="ms", utc=True)

    # Verify alignment empirically on taker ratio
    taker_sell = merged["volume"] - merged["taker_buy_vol"]
    valid = merged[(taker_sell > 0) & merged["sum_taker_long_short_vol_ratio"].notna()].head(100)
    calc_ratio = valid["taker_buy_vol"] / (valid["volume"] - valid["taker_buy_vol"])
    max_diff = (calc_ratio - valid["sum_taker_long_short_vol_ratio"]).abs().max()
    print(f"Alignment check ({symbol}): max taker-ratio diff across first 100 bars = {max_diff:.8f}")

    out_path = os.path.join(OUT_DIR, f"{symbol}_5m_half1.csv")
    merged.to_csv(out_path, index=False)
    print(f"Saved -> {out_path} ({len(merged)} rows, {merged['dt_open'].iloc[0]} -> {merged['dt_open'].iloc[-1]})")


async def main():
    for sym in SYMBOLS:
        await download_symbol(sym)
    print("\nHalf 1 5m liquidation dataset ready.")


if __name__ == "__main__":
    asyncio.run(main())
