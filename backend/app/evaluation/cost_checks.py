"""Step 0 cost checks for RULES_v10 (idea k=23).

Uses plain price moves only. No trading signal is used here, so this
step does not spend any test or any hold-out data.
"""
from __future__ import annotations

import math
import statistics
from dataclasses import dataclass
from typing import Sequence

HORIZON = 12          # candles a trade can last (frozen in the rules file)
ROOM_FACTOR = 4.0     # Check 1: average move must be >= 4 x cost (frozen)
Z95 = 1.96            # 95% range factor (frozen)

VERDICT_PASS = "PASS - go on and run the signal"
VERDICT_TOO_COSTLY = "COST TOO HIGH FOR THIS HORIZON"
VERDICT_UNDECIDABLE = "CANNOT BE DECIDED WITH THIS DATA"


@dataclass(frozen=True)
class CostCheckResult:
    symbol: str
    cost_pips: float          # C = spread x safety margin
    n_moves: int
    mean_abs_move: float      # M, in pips
    sd_signed_move: float     # SD, in pips
    room_ratio: float         # M / C
    check1_pass: bool
    n_needed: int
    n_possible: int
    check2_pass: bool
    verdict: str


def horizon_moves(closes: Sequence[float], pip_size: float,
                  horizon: int = HORIZON) -> list[float]:
    """Signed price move over `horizon` candles, in pips, for every start candle."""
    if pip_size <= 0:
        raise ValueError("pip_size must be positive")
    if horizon < 1:
        raise ValueError("horizon must be at least 1")
    return [(closes[i + horizon] - closes[i]) / pip_size
            for i in range(len(closes) - horizon)]


def samples_needed(sd_pips: float, cost_pips: float) -> int:
    """Trades needed so the 95% range is no wider than the cost.

    Range width = 2 x 1.96 x SD / sqrt(N). Setting width <= C gives
    N >= (3.92 x SD / C) squared.
    """
    if cost_pips <= 0:
        raise ValueError("cost_pips must be positive")
    return math.ceil((2 * Z95 * sd_pips / cost_pips) ** 2)


def run_cost_checks(symbol: str, closes: Sequence[float], pip_size: float,
                    spread_pips: float, margin: float = 1.25,
                    horizon: int = HORIZON) -> CostCheckResult:
    moves = horizon_moves(closes, pip_size, horizon)
    if len(moves) < 2:
        raise ValueError("not enough candles to measure moves")

    cost = spread_pips * margin
    mean_abs = sum(abs(m) for m in moves) / len(moves)
    sd = statistics.stdev(moves)
    room = mean_abs / cost

    check1 = room >= ROOM_FACTOR
    needed = samples_needed(sd, cost)
    possible = (len(closes) - 1) // horizon   # non-overlapping windows, an upper bound
    check2 = possible >= needed

    if not check1:
        verdict = VERDICT_TOO_COSTLY
    elif not check2:
        verdict = VERDICT_UNDECIDABLE
    else:
        verdict = VERDICT_PASS

    return CostCheckResult(symbol, cost, len(moves), mean_abs, sd, room,
                           check1, needed, possible, check2, verdict)


def format_result(r: CostCheckResult) -> str:
    return "\n".join([
        f"=== {r.symbol} ===",
        f"Cost C (spread x margin):        {r.cost_pips:.3f} pips",
        f"12-candle moves measured:        {r.n_moves}",
        f"Average move size M:             {r.mean_abs_move:.2f} pips",
        f"Spread of moves SD:              {r.sd_signed_move:.2f} pips",
        f"Check 1: M / C = {r.room_ratio:.1f} (need >= {ROOM_FACTOR:.0f})  -> "
        f"{'PASS' if r.check1_pass else 'FAIL'}",
        f"Check 2: trades needed {r.n_needed}, possible {r.n_possible}  -> "
        f"{'PASS' if r.check2_pass else 'FAIL'}",
        f"VERDICT: {r.verdict}",
    ])