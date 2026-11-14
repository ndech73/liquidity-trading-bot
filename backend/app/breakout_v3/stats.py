"""
stats.py
--------
Evaluation statistics for RULES_v3.md (Idea 13: Daily Compression Breakout, k=13).
"""

from dataclasses import dataclass
from typing import Dict, List, Tuple
import numpy as np
import pandas as pd

from app.evaluation.edge_stats import weekly_bootstrap_interval


@dataclass
class V3EdgeReport:
    k: int
    n_trades: int
    n_part1: int
    n_part2: int
    mean_outcome: float
    mean_spread_cost: float
    mean_swap_cost: float
    net_b: float
    interval_a: Tuple[float, float]
    interval_a_conf: float
    beat_count_c: int
    pairs_positive_d: int
    pairs_total_d: int
    years_positive_d: int
    years_total_d: int
    year_share_d: float
    neighbour_positive_g: int
    neighbour_total_g: int
    p1_net_h: float
    p2_gross_h: float
    total_outcome_i: float
    best_year_share_i: float
    best_pair_share_i: float
    passed: Dict[str, bool]
    verdict: str
    report_text: str = ""

    def __str__(self) -> str:
        return self.report_text


def format_v3_report(rep: V3EdgeReport) -> str:
    mark = lambda name: "PASS" if rep.passed[name] else "FAIL"
    low, high = rep.interval_a

    lines = [
        f"Trades: {rep.n_trades} (Part 1: {rep.n_part1}, Part 2: {rep.n_part2})    ideas tried (k): {rep.k}",
        f"Average outcome: {rep.mean_outcome:+.4f} ATR    average spread cost: {rep.mean_spread_cost:.4f} ATR    average swap cost: {rep.mean_swap_cost:.4f} ATR",
        "",
        f"A  pattern exists           {mark('A')}   {rep.interval_a_conf:.3%} range: {low:+.4f} to {high:+.4f} (low end must be above 0)",
        f"B  beats costs              {mark('B')}   outcome minus 1.25x spread - swap: {rep.net_b:+.4f} (must be above 0)",
        f"C  beats random             {mark('C')}   beat {rep.beat_count_c} of 10000 random runs (need >= 9993)",
        f"D  repeats                  {mark('D')}   pairs above 0: {rep.pairs_positive_d}/{rep.pairs_total_d} (need 4), years above 0: {rep.year_share_d:.1%} ({rep.years_positive_d}/{rep.years_total_d}, need 70%)",
        f"E  enough data              {mark('E')}   {rep.n_trades} trades (need 300) and {rep.n_part1} in Part 1 (need 100)",
        f"G  stable (neighbours)      {mark('G')}   {rep.neighbour_positive_g}/{rep.neighbour_total_g} neighbour settings above 0 (need 4)",
        f"H  fresh data stands alone  {mark('H')}   Part 1 net: {rep.p1_net_h:+.4f} (need > 0), Part 2 gross: {rep.p2_gross_h:+.4f} (need > 0)",
        f"I  not one lucky slice      {mark('I')}   best year: {rep.best_year_share_i:.1%} of total, best pair: {rep.best_pair_share_i:.1%} of total (both must be <= 50%)",
        "",
        f"VERDICT: {rep.verdict}",
    ]
    return "\n".join(lines)


def evaluate_v3(
    trades: pd.DataFrame,
    neighbour_means: List[float],
    k: int = 13,
    seed: int = 0,
) -> V3EdgeReport:
    """
    Evaluates Tests A to E, G, H, and I according to RULES_v3.md section 6.
    """
    conf_a = 1.0 - 0.05 / k
    n_trades = len(trades)
    n_p1 = int((trades["part"] == "part1").sum()) if n_trades > 0 else 0
    n_p2 = int((trades["part"] == "part2").sum()) if n_trades > 0 else 0

    if n_trades == 0:
        passed = {t: False for t in ["A", "B", "C", "D", "E", "G", "H", "I"]}
        verdict = "NOT ENOUGH DATA: 0 trades"
        rep = V3EdgeReport(
            k=k,
            n_trades=0,
            n_part1=0,
            n_part2=0,
            mean_outcome=0.0,
            mean_spread_cost=0.0,
            mean_swap_cost=0.0,
            net_b=0.0,
            interval_a=(0.0, 0.0),
            interval_a_conf=conf_a,
            beat_count_c=0,
            pairs_positive_d=0,
            pairs_total_d=0,
            years_positive_d=0,
            years_total_d=0,
            year_share_d=0.0,
            neighbour_positive_g=0,
            neighbour_total_g=len(neighbour_means),
            p1_net_h=0.0,
            p2_gross_h=0.0,
            total_outcome_i=0.0,
            best_year_share_i=0.0,
            best_pair_share_i=0.0,
            passed=passed,
            verdict=verdict,
        )
        rep.report_text = format_v3_report(rep)
        return rep

    outcomes = trades["outcome_atr"].to_numpy(dtype=float)
    outcomes_opp = trades["outcome_atr_opposite"].to_numpy(dtype=float)
    spread_costs = trades["cost_spread_atr"].to_numpy(dtype=float)
    swap_costs = trades["cost_swap_atr"].to_numpy(dtype=float)

    mean_outcome = float(np.mean(outcomes))
    mean_spread_cost = float(np.mean(spread_costs))
    mean_swap_cost = float(np.mean(swap_costs))
    net_b = float(mean_outcome - 1.25 * mean_spread_cost - mean_swap_cost)

    # Test A: weekly_bootstrap_interval on whole months (20,000 resamples)
    interval_a = weekly_bootstrap_interval(
        trades["outcome_atr"], trades["month"], confidence=conf_a, n_boot=20000, seed=seed
    )
    pass_a = bool(interval_a[0] > 0.0)

    # Test B: mean outcome - 1.25 x spread - swap > 0
    pass_b = bool(net_b > 0.0)

    # Test C: 10,000 coin-flip runs picking outcome_atr or outcome_atr_opposite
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

    pass_c = bool(beaten >= 9993)

    # Test D: repeats across pairs and years
    pair_means = trades.groupby("symbol")["outcome_atr"].mean()
    pairs_pos = int((pair_means > 0).sum())
    pairs_tot = len(pair_means)

    year_counts = trades.groupby("year")["outcome_atr"].count()
    qual_years = year_counts[year_counts >= 5].index
    if len(qual_years) > 0:
        year_means = trades[trades["year"].isin(qual_years)].groupby("year")["outcome_atr"].mean()
        years_pos = int((year_means > 0).sum())
        years_tot = len(year_means)
        year_share = float(years_pos / years_tot)
    else:
        years_pos, years_tot, year_share = 0, 0, 0.0

    pass_d = bool(pairs_pos >= 4 and year_share >= 0.70)

    # Test E: enough data (>= 300 total and >= 100 Part 1)
    pass_e = bool(n_trades >= 300 and n_p1 >= 100)

    # Test G: neighbour stability (>= 4 of 6 positive)
    neigh_pos = int(sum(1 for m in neighbour_means if m > 0))
    neigh_tot = len(neighbour_means)
    pass_g = bool(neigh_pos >= 4)

    # Test H: fresh data stands alone
    t_p1 = trades[trades["part"] == "part1"]
    if len(t_p1) > 0:
        p1_out = float(t_p1["outcome_atr"].mean())
        p1_sp = float(t_p1["cost_spread_atr"].mean())
        p1_sw = float(t_p1["cost_swap_atr"].mean())
        p1_net = float(p1_out - 1.25 * p1_sp - p1_sw)
    else:
        p1_net = 0.0

    t_p2 = trades[trades["part"] == "part2"]
    p2_gross = float(t_p2["outcome_atr"].mean()) if len(t_p2) > 0 else 0.0
    pass_h = bool(p1_net > 0.0 and p2_gross > 0.0)

    # Test I: not one lucky slice
    total_outcome = float(np.sum(outcomes))
    if total_outcome <= 0:
        pass_i = False
        best_yr_share = 0.0
        best_pr_share = 0.0
    else:
        best_yr_sum = float(trades.groupby("year")["outcome_atr"].sum().max())
        best_pr_sum = float(trades.groupby("symbol")["outcome_atr"].sum().max())
        best_yr_share = float(best_yr_sum / total_outcome)
        best_pr_share = float(best_pr_sum / total_outcome)
        pass_i = bool(best_yr_share <= 0.50 and best_pr_share <= 0.50)

    passed = {
        "A": pass_a,
        "B": pass_b,
        "C": pass_c,
        "D": pass_d,
        "E": pass_e,
        "G": pass_g,
        "H": pass_h,
        "I": pass_i,
    }

    if not pass_e:
        verdict = f"NOT ENOUGH DATA: {n_trades} trades (need 300) and {n_p1} Part 1 trades (need 100)"
    elif all(passed.values()):
        verdict = "PASSED A-E, G, H, I: run Test F on the hold-out, ONCE"
    else:
        failed = ", ".join(name for name in ["A", "B", "C", "D", "E", "G", "H", "I"] if not passed[name])
        verdict = f"NO EDGE FOUND: failed {failed}"

    rep = V3EdgeReport(
        k=k,
        n_trades=n_trades,
        n_part1=n_p1,
        n_part2=n_p2,
        mean_outcome=mean_outcome,
        mean_spread_cost=mean_spread_cost,
        mean_swap_cost=mean_swap_cost,
        net_b=net_b,
        interval_a=interval_a,
        interval_a_conf=conf_a,
        beat_count_c=beaten,
        pairs_positive_d=pairs_pos,
        pairs_total_d=pairs_tot,
        years_positive_d=years_pos,
        years_total_d=years_tot,
        year_share_d=year_share,
        neighbour_positive_g=neigh_pos,
        neighbour_total_g=neigh_tot,
        p1_net_h=p1_net,
        p2_gross_h=p2_gross,
        total_outcome_i=total_outcome,
        best_year_share_i=best_yr_share,
        best_pair_share_i=best_pr_share,
        passed=passed,
        verdict=verdict,
    )
    rep.report_text = format_v3_report(rep)
    return rep
