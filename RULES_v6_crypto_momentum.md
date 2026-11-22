# RULES v6: Intraday momentum in crypto (idea 19, k=19)

## Question
If BTC or ETH moves in one direction between 00:00 and 12:00 UTC, does it keep moving the same way between 12:00 and 24:00 UTC, by more than costs?

## Why it might work (honest)
News and flows may reach different groups at different hours, and forced traders (stopped out or liquidated) can push price further. This has been measured in stock index futures. Crypto evidence is thinner, so the prior is low to moderate.

## Data
- Exchange: Binance USDⓈ-M perpetual futures
- Assets: BTCUSDT and ETHUSDT, 1-hour candles, plus funding rate history
- Source: Binance public market data (no account used)
- Period: earliest available date to 2025-09-30 (development)
- Hold-out: 2025-10-01 to 2026-09-30. Locked. Opened once, at the end.
- The funding times and interval are read from the data and reported before any test.
- Days with missing candles in either window are skipped.

## Rule (fixed now, never changed)
- Signal window: open of the 00:00 UTC candle to open of the 12:00 UTC candle
- Signal = percentage return over the signal window. If it is exactly 0, skip the day.
- Direction = same as the signal (long if up, short if down)
- Entry = open of the 12:00 UTC candle
- Exit = open of the next day's 00:00 UTC candle
- One trade per asset per day. No stops, no targets, no filters, no minimum move size.

## Cost
- Taker fee per side: 0.05% (regular user rate, to be checked against the current Binance fee page)
- Slippage per side: 0.02% (placeholder, stress test at double)
- Total about 0.14% per round trip
- Funding: if the position is open at a funding time, it pays or receives the real funding rate. A position closing at that exact timestamp counts as still open (conservative).

## What to report (before any pass lines)
- Number of trades
- Average gross result (before costs)
- Average net result (after costs and funding)
- Share of winning trades
- Results by calendar year and by asset

## Pass lines (all must pass, on development data, per asset)
1. Average net result per trade is above 0
2. The 95% range of the average (bootstrap by week) is fully above 0
3. Positive in more than half of the full calendar years
4. Passes for BOTH BTC and ETH
5. Still positive when slippage is doubled

## Final step
If it passes on development data, open the hold-out once with the same rules. It must pass lines 1 and 2 there too. If it fails there, the idea is closed.

## If it fails
Closed. No changes to the windows, the cost model, or the rule. If the average result is clearly negative before costs (price tends to reverse), that is NOT flipped into a new rule here. A reversal rule would be a separate idea with its own number and its own unseen data. Next idea gets k=20.

## Test Log
- Idea 19 (k=19): written and committed before any data is downloaded or opened.
