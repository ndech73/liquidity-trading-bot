IDEA 14: H1 MEAN REVERSION, ENTRY MODULE ONLY
Reason: price that closes 2 ATR away from its 20-candle average has been
pushed too far by temporary orders and tends to move back toward the average
over the next few hours.
- Timeframe: H1. Signals are read on candle close.
- Mean = average of the last 20 closes, including the signal candle.
- ATR = 14-period ATR on the signal candle.
- LONG signal: close <= mean - 2.0 ATR. SHORT signal: close >= mean + 2.0 ATR.
- One signal per stretch: after a signal, ignore new ones until a close is back
  inside the 2 ATR band.
- Entry = open of the NEXT candle.
- Skip the signal if the entry candle is in the rollover hour (use the same
  blackout hours as Idea 12's entry_rules.py), or if there is a gap bigger
  than 1 hour anywhere between the signal candle and the close of the 6th
  candle after entry (weekends, holidays).
- Measure: direction x (close of the 6th candle after entry - entry open) / ATR
  (ATR from the signal candle). 6 candles is the ONLY judged horizon. No stop,
  no target, no breakeven, no filter.
