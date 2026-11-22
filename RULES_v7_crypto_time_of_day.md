# RULES v7: Crypto Time-of-Day / Overnight Effect (idea 20, k=20)

## Question
Do specific 8-hour UTC windows (Window A: 00:00–08:00 UTC, Window B: 08:00–16:00 UTC, Window C: 16:00–24:00 UTC) in BTCUSDT or ETHUSDT produce an average directional move larger than round-trip transaction costs (0.14%)?

## Why it might work (honest)
Capital flows, banking settlement hours, regional trading habits, and institutional desk schedules are tied to specific global business hours. A structural time-of-day return drift has been documented in traditional assets (e.g., overnight equity drift). Prior probability in crypto is moderate.

## Data
- Exchange: Binance USDⓈ-M perpetual futures
- Assets: BTCUSDT and ETHUSDT, 1-hour candles, plus funding rate history
- Source: Binance public market data (same local data files downloaded for Idea 19)
- Partitioning:
  - Development period: earliest available date to 2025-09-30
  - Split: Half 1 (first half of development by calendar date) and Half 2 (second half of development)
  - Hold-out: 2025-10-01 to 2026-09-30 (Locked. Unopened).
- Missing data: Days with missing candles in any window are skipped for that window.

## Cost Model
- Taker fee per side: 0.05%
- Slippage per side: 0.02%
- Total cost per round trip = 2 x (0.05% + 0.02%) = 0.14% (14.0 bps)
- Funding: Reported as average rate per 8 hours as extra information only; not included in the initial Cost Gate.

## Windows
- Window A: Open of 00:00 UTC candle to Open of 08:00 UTC candle
- Window B: Open of 08:00 UTC candle to Open of 16:00 UTC candle
- Window C: Open of 16:00 UTC candle to Open of 00:00 UTC candle of next day
- Window return (%) = ((end open / start open) - 1) * 100

## The Cost Gate Protocol (Half 1 of Development Data Only)
- Evaluated strictly on Half 1 of development data. Half 2 is untouched.
- Direction = Long if average return > 0, Short if average return < 0
- Size = |average return %|
- GATE PASS: Size > 0.14% (gross average return is larger than the 0.14% round-trip friction)
- GATE FAIL: Size <= 0.14%

## Action on Gate Result
- If every asset and window FAILS the gate: the idea is permanently closed at the gate. Add k=20 row to IDEA_LOG.md with status CLOSED, update Next idea number to k=21, and commit.
- If any asset and window PASSES the gate: do NOT continue. Do NOT run Half 2. Do NOT edit IDEA_LOG.md. Present results to user and wait.
