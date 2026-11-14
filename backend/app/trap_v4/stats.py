"""
stats.py
--------
Evaluation statistics for RULES_v4.md (Idea 14: H4 False-Breakout Trap with Fixed ATR Target, k=14).
"""

from dataclasses import dataclass
from typing import Dict, Tuple
import numpy as np
import pandas as pd

from app.evaluation.edge_stats import repeat_check, weekly_bootstrap_interval


@dataclass
class V4EdgeReport:
    k: int
    n_trades: int
    mean_outcome: float
    mean_cost_first: float
    margin_net: float
    interval_a: Tuple[float, float]
    interval_a_conf: float
    beat_count_c: int
    beat_fraction_c: float
    beat_required_c: float
    pairs_positive_d: int
    pairs_total_d: int
    quarter_share_d: float
    passed: Dict[str, bool]
    verdict: str
    report_text: str = ""

    def __str__(self) -> str:
        return self.report_text


def format_v4_report(rep: V4EdgeReport) -> str:
    mark = lambda name: "PASS" if rep.passed[name] else "FAIL"
    low, high = rep.interval_a
    lines = [
        f"Trades: {rep.n_trades}    ideas tried (k): {rep.k}",
        f"Average outcome: {rep.mean_outcome:+.4f} ATR    average cost (first): {rep.mean_cost_first:.4f} ATR",
        "",
        f"A  pattern exists   {mark('A')}   {rep.interval_a_conf:.3%} range: {low:+.4f} to {high:+.4f} (low end must be above 0)",
        f"B  beats costs      {mark('B')}   outcome minus 1.25x cost: {rep.margin_net:+.4f} (must be above 0)",
        f"C  beats random     {mark('C')}   beat {rep.beat_count_c} of 10000 random runs ({rep.beat_fraction_c:.2%}, need >= {rep.beat_required_c:.3%})",
        f"D  repeats          {mark('D')}   pairs above 0: {rep.pairs_positive_d}/{rep.pairs_total_d} (need 4), quarters above 0: {rep.quarter_share_d:.1%} (need 70%)",
        f"E  enough data      {mark('E')}   {rep.n_trades} trades (need 300)",
        "",
        f"VERDICT: {rep.verdict}",
    ]
    return "\n".join(lines)


def evaluate_v4(trades: pd.DataFrame, k: int = 14, seed: int = 0) -> V4EdgeReport:
    """
    Evaluates Tests A to E according to RULES_v4.md section 5.
    """
    conf_a = 1.0 - 0.05 / k
    beat_required_c = 1.0 - 0.01 / k
    need_beaten_c = int(np.ceil(beat_required_c * 10000))  # 9,993 for k=14
    n_trades = len(trades)

    if n_trades == 0:
        passed = {t: False for t in "ABCDE"}
        verdict = "NOT ENOUGH DATA: 0 trades"
        rep = V4EdgeReport(
            k=k,
            n_trades=0,
            mean_outcome=0.0,
            mean_cost_first=0.0,
            margin_net=0.0,
            interval_a=(0.0, 0.0),
            interval_a_conf=conf_a,
            beat_count_c=0,
            beat_fraction_c=0.0,
            beat_required_c=beat_required_c,
            pairs_positive_d=0,
            pairs_total_d=0,
            quarter_share_d=0.0,
            passed=passed,
            verdict=verdict,
        )
        rep.report_text = format_v4_report(rep)
        return rep

    outcomes = trades["outcome_atr"].to_numpy(dtype=float)
    outcomes_opp = trades["outcome_atr_opposite"].to_numpy(dtype=float)
    costs = trades["cost_first_atr"].to_numpy(dtype=float)

    mean_outcome = float(outcomes.mean())
    mean_cost = float(costs.mean())
    margin_net = float(mean_outcome - 1.25 * mean_cost)

    # Test A: weekly_bootstrap_interval on whole weeks with year (20,000 resamples)
    interval_a = weekly_bootstrap_interval(
        trades["outcome_atr"], trades["week"], confidence=conf_a, n_boot=20000, seed=seed
    )
    pass_a = bool(interval_a[0] > 0.0)

    # Test B: mean_outcome - 1.25 * mean_cost > 0
    pass_b = bool(margin_net > 0.0)

    # Test C: 10,000 coin-flip runs picking outcome_atr vs outcome_atr_opposite
    rng = np.random.default_rng(seed)
    n_runs = 10000
    chunk = 1000
    beaten = 0
    done = 0
    diff = outcomes - outcomes_opp
    base_mean = float(outcomes_opp.mean())

    while done < n_runs:
        batch = min(chunk, n_runs - done)
        picks = rng.integers(0, 2, size=(batch, n_trades))
        random_means = base_mean + (picks @ diff) / n_trades
        beaten += int((random_means < mean_outcome).sum())
        done += batch

    beat_frac = float(beaten / n_runs)
    pass_c = bool(beaten >= need_beaten_c)

    # Test D: repeats across pairs and quarters
    pairs_pos, pairs_tot, quarter_share = repeat_check(trades)
    pass_d = bool(pairs_pos >= 4 and quarter_share >= 0.70)

    # Test E: enough data (>= 300 trades)
    pass_e = bool(n_trades >= 300)

    passed = {
        "A": pass_a,
        "B": pass_b,
        "C": pass_c,
        "D": pass_d,
        "E": pass_e,
    }

    if not pass_e:
        verdict = f"NOT ENOUGH DATA: only {n_trades} trades (need 300)"
    elif all(passed.values()):
        verdict = "PASSED A-E: run Test F on the hold-out, ONCE"
    else:
        failed = ", ".join(name for name in "ABCDE" if not passed[name])
        verdict = f"NO EDGE FOUND: failed {failed}"

    rep = V4EdgeReport(
        k=k,
        n_trades=n_trades,
        mean_outcome=mean_outcome,
        mean_cost_first=mean_cost,
        margin_net=margin_net,
        interval_a=interval_a,
        interval_a_conf=conf_a,
        beat_count_c=beaten,
        beat_fraction_c=beat_frac,
        beat_required_c=beat_required_c,
        pairs_positive_d=pairs_pos,
        pairs_total_d=pairs_tot,
        quarter_share_d=quarter_share,
        passed=passed,
        verdict=verdict,
    )
    rep.report_text = format_v4_report(rep)
    return rep
