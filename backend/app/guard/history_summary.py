"""
history_summary.py
------------------
Turns MT5 deal rows into one line per CLOSED bot trade, so the daily money
rules always come from the broker's own record (real profit, with spread
and swap included).

Row format (one per deal):
(ticket, position_id, time, entry, magic, symbol, profit,
 commission, swap, fee, reason, deal_type)

entry: 0 = opening deal, 1 / 2 / 3 = closing deal.
"""

from __future__ import annotations

from typing import Dict, List, Sequence

REASON_NAMES = {
    0: "client",
    1: "mobile",
    2: "web",
    3: "bot",
    4: "stop_loss",
    5: "take_profit",
    6: "stop_out",
}


def summarize_bot_positions(
    rows: Sequence[tuple],
    magic: int,
    window_start: int,
    window_end: int,
) -> List[dict]:
    """
    Returns closed trades of this bot whose closing deal falls inside
    [window_start, window_end) (server time, in seconds), oldest first.
    net_usd = profit + commission + swap + fee over ALL deals of the trade.
    """
    # The opening deal carries the bot's magic number. That tells us which
    # positions are ours.
    bot_ids = {r[1] for r in rows if r[4] == magic and r[3] == 0}

    by_position: Dict[int, list] = {}
    for r in rows:
        if r[1] in bot_ids:
            by_position.setdefault(r[1], []).append(r)

    result = []
    for position_id, deals in by_position.items():
        closing = [d for d in deals if d[3] in (1, 2, 3)]
        if not closing:
            continue  # still open
        last_close = max(closing, key=lambda d: d[2])
        close_time = last_close[2]
        if not (window_start <= close_time < window_end):
            continue
        net = sum(d[6] + d[7] + d[8] + d[9] for d in deals)
        result.append(
            {
                "position_id": position_id,
                "symbol": deals[0][5],
                "close_time": close_time,
                "net_usd": float(net),
                "reason": last_close[10],
            }
        )
    result.sort(key=lambda x: x["close_time"])
    return result