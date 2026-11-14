"""
test_breakout_v3_stats.py
-------------------------
Unit tests for app.breakout_v3.stats (evaluate_v3 and V3EdgeReport)
using made-up trades with known boundary answers.
"""

from unittest.mock import patch
import numpy as np
import pandas as pd
import pytest

from app.breakout_v3.stats import evaluate_v3, format_v3_report


def make_trades_df(
    n_trades: int = 300,
    n_part1: int = 150,
    symbols: list[str] | None = None,
    years: list[int] | None = None,
    outcome: float = 0.5,
    outcome_opp: float = -0.5,
    spread_cost: float = 0.1,
    swap_cost: float = 0.05,
) -> pd.DataFrame:
    """Creates a synthetic trades DataFrame with known properties."""
    if symbols is None:
        symbols = ["EURUSD", "GBPUSD", "USDCHF", "USDCAD", "NZDUSD", "EURJPY"]
    if years is None:
        years = [2015, 2016, 2017, 2018, 2019, 2020, 2021, 2022, 2023, 2024]

    rows = []
    for i in range(n_trades):
        sym = symbols[i % len(symbols)]
        yr = years[i % len(years)]
        mo = f"{yr}-{((i % 12) + 1):02d}"
        part = "part1" if i < n_part1 else "part2"
        rows.append({
            "symbol": sym,
            "signal_pos": i,
            "entry_pos": i + 1,
            "entry_time": pd.Timestamp(f"{yr}-01-01") + pd.Timedelta(days=i),
            "direction": 1,
            "exit_pos": i + 2,
            "exit_price": 1.1000 + outcome * 0.01,
            "exit_reason": "channel_exit",
            "bars_held": 2,
            "outcome_atr": outcome,
            "outcome_atr_opposite": outcome_opp,
            "cost_spread_atr": spread_cost,
            "cost_swap_atr": swap_cost,
            "month": mo,
            "year": yr,
            "part": part,
        })
    return pd.DataFrame(rows)


def test_confidence_a_calculation():
    """Test A uses confidence 1 - 0.05/13 = 99.615%."""
    df = make_trades_df(n_trades=300, outcome=1.0)
    rep = evaluate_v3(df, neighbour_means=[0.1] * 6, k=13)
    expected_conf = 1.0 - 0.05 / 13
    assert abs(rep.interval_a_conf - expected_conf) < 1e-9
    assert f"{rep.interval_a_conf:.3%}" == "99.615%"


def test_test_a_pass_and_fail():
    """Test A passes when lower bound > 0, fails when <= 0."""
    # Clearly positive outcomes across all months
    df_pos = make_trades_df(n_trades=300, outcome=2.0)
    rep_pos = evaluate_v3(df_pos, neighbour_means=[0.1] * 6, k=13, seed=42)
    assert rep_pos.passed["A"] is True
    assert rep_pos.interval_a[0] > 0

    # Negative outcomes across all months
    df_neg = make_trades_df(n_trades=300, outcome=-1.0)
    rep_neg = evaluate_v3(df_neg, neighbour_means=[0.1] * 6, k=13, seed=42)
    assert rep_neg.passed["A"] is False
    assert rep_neg.interval_a[0] <= 0


def test_test_b_boundary():
    """Test B: mean_outcome - 1.25 * spread - swap > 0."""
    # Net = 0.20 - 1.25 * 0.10 - 0.05 = 0.20 - 0.125 - 0.05 = +0.025 > 0 -> PASS
    df_pass = make_trades_df(n_trades=300, outcome=0.20, spread_cost=0.10, swap_cost=0.05)
    rep_pass = evaluate_v3(df_pass, neighbour_means=[0.1] * 6)
    assert rep_pass.passed["B"] is True
    assert rep_pass.net_b > 0

    # Net = 0.17 - 1.25 * 0.10 - 0.05 = 0.17 - 0.175 = -0.005 <= 0 -> FAIL
    df_fail = make_trades_df(n_trades=300, outcome=0.17, spread_cost=0.10, swap_cost=0.05)
    rep_fail = evaluate_v3(df_fail, neighbour_means=[0.1] * 6)
    assert rep_fail.passed["B"] is False
    assert rep_fail.net_b < 0

    # Net exactly 0.0 -> FAIL
    df_zero = make_trades_df(n_trades=300, outcome=0.0, spread_cost=0.0, swap_cost=0.0)
    rep_zero = evaluate_v3(df_zero, neighbour_means=[0.1] * 6)
    assert rep_zero.passed["B"] is False
    assert rep_zero.net_b == 0.0


_real_rng = np.random.default_rng


class DeterministicRNG:
    """Mock RNG yielding exact number of beaten coin-flip iterations."""
    def __init__(self, total_beaten: int):
        self.remaining_beaten = total_beaten

    def integers(self, low, high, size):
        batch, n_trades = size
        if (low, high) == (0, 2):
            arr = np.ones((batch, n_trades), dtype=int)
            give = min(self.remaining_beaten, batch)
            if give > 0:
                arr[:give, :] = 0
                self.remaining_beaten -= give
            return arr
        return _real_rng(0).integers(low, high, size=size)


def test_test_c_boundary_9992_vs_9993():
    """Test C: beat_count >= 9993 passes, 9992 fails."""
    df = make_trades_df(n_trades=300, outcome=1.0, outcome_opp=-1.0)

    # 1. Exactly 9,992 beaten -> FAIL
    with patch("app.breakout_v3.stats.np.random.default_rng", return_value=DeterministicRNG(9992)):
        rep_9992 = evaluate_v3(df, neighbour_means=[0.1] * 6)
        assert rep_9992.beat_count_c == 9992
        assert rep_9992.passed["C"] is False

    # 2. Exactly 9,993 beaten -> PASS
    with patch("app.breakout_v3.stats.np.random.default_rng", return_value=DeterministicRNG(9993)):
        rep_9993 = evaluate_v3(df, neighbour_means=[0.1] * 6)
        assert rep_9993.beat_count_c == 9993
        assert rep_9993.passed["C"] is True


def test_test_d_boundary_pairs_and_years():
    """Test D: need >= 4 pairs positive AND >= 70% of qualifying years positive."""
    # 1. Test pairs boundary: 3 positive (FAIL) vs 4 positive (PASS)
    # 6 pairs total
    pairs = ["EURUSD", "GBPUSD", "USDCHF", "USDCAD", "NZDUSD", "EURJPY"]
    years = [2015, 2016, 2017, 2018, 2019, 2020, 2021, 2022, 2023, 2024]  # 10 years

    df = make_trades_df(n_trades=300, symbols=pairs, years=years, outcome=1.0)
    # Set pairs: 3 pairs negative, 3 pairs positive
    neg_pairs = ["EURUSD", "GBPUSD", "USDCHF"]
    df.loc[df["symbol"].isin(neg_pairs), "outcome_atr"] = -0.5
    # 3 pairs positive -> FAIL D
    rep_3p = evaluate_v3(df, neighbour_means=[0.1] * 6)
    assert rep_3p.pairs_positive_d == 3
    assert rep_3p.passed["D"] is False

    # Set 4 pairs positive, 2 negative -> PASS pairs
    df.loc[df["symbol"] == "USDCHF", "outcome_atr"] = 1.0
    rep_4p = evaluate_v3(df, neighbour_means=[0.1] * 6)
    assert rep_4p.pairs_positive_d == 4
    assert rep_4p.year_share_d >= 0.70
    assert rep_4p.passed["D"] is True

    # 2. Test years boundary: 10 qualifying years (each has 30 trades >= 5)
    # 7 of 10 positive = 70.0% -> PASS
    # 6 of 10 positive = 60.0% -> FAIL
    df_yr = make_trades_df(n_trades=300, symbols=pairs, years=years, outcome=1.0)
    # Make 3 years negative (years 2015, 2016, 2017) -> 7 positive / 10 = 70.0%
    df_yr.loc[df_yr["year"].isin([2015, 2016, 2017]), "outcome_atr"] = -0.5
    rep_70 = evaluate_v3(df_yr, neighbour_means=[0.1] * 6)
    assert rep_70.years_positive_d == 7
    assert rep_70.years_total_d == 10
    assert rep_70.year_share_d == 0.70
    assert rep_70.passed["D"] is True

    # Make a 4th year negative (2018) -> 6 positive / 10 = 60.0% < 70% -> FAIL
    df_yr.loc[df_yr["year"] == 2018, "outcome_atr"] = -0.5
    rep_60 = evaluate_v3(df_yr, neighbour_means=[0.1] * 6)
    assert rep_60.years_positive_d == 6
    assert rep_60.year_share_d == 0.60
    assert rep_60.passed["D"] is False


def test_test_e_boundary_trade_counts():
    """Test E: need >= 300 total trades AND >= 100 Part 1 trades."""
    # 299 total trades, 100 part1 -> FAIL
    df_299 = make_trades_df(n_trades=299, n_part1=100)
    rep_299 = evaluate_v3(df_299, neighbour_means=[0.1] * 6)
    assert rep_299.n_trades == 299
    assert rep_299.passed["E"] is False
    assert "NOT ENOUGH DATA" in rep_299.verdict

    # 300 total trades, 99 part1 -> FAIL
    df_99p1 = make_trades_df(n_trades=300, n_part1=99)
    rep_99p1 = evaluate_v3(df_99p1, neighbour_means=[0.1] * 6)
    assert rep_99p1.n_trades == 300
    assert rep_99p1.n_part1 == 99
    assert rep_99p1.passed["E"] is False
    assert "NOT ENOUGH DATA" in rep_99p1.verdict

    # 300 total trades, 100 part1 -> PASS
    df_300 = make_trades_df(n_trades=300, n_part1=100)
    rep_300 = evaluate_v3(df_300, neighbour_means=[0.1] * 6)
    assert rep_300.n_trades == 300
    assert rep_300.n_part1 == 100
    assert rep_300.passed["E"] is True


def test_test_g_boundary():
    """Test G: need >= 4 of 6 neighbour means > 0."""
    df = make_trades_df(n_trades=300)

    # 3 of 6 positive -> FAIL
    rep_3 = evaluate_v3(df, neighbour_means=[0.1, 0.2, 0.3, -0.1, -0.2, -0.3])
    assert rep_3.neighbour_positive_g == 3
    assert rep_3.passed["G"] is False

    # 4 of 6 positive -> PASS
    rep_4 = evaluate_v3(df, neighbour_means=[0.1, 0.2, 0.3, 0.05, -0.1, -0.2])
    assert rep_4.neighbour_positive_g == 4
    assert rep_4.passed["G"] is True


def test_test_h_boundary():
    """Test H: Part 1 net > 0 and Part 2 gross > 0."""
    # Both positive -> PASS
    df = make_trades_df(n_trades=300, n_part1=150, outcome=0.5, spread_cost=0.1, swap_cost=0.05)
    rep = evaluate_v3(df, neighbour_means=[0.1] * 6)
    assert rep.p1_net_h > 0
    assert rep.p2_gross_h > 0
    assert rep.passed["H"] is True

    # Part 1 net <= 0 -> FAIL
    df_p1_neg = make_trades_df(n_trades=300, n_part1=150, outcome=0.5, spread_cost=0.1, swap_cost=0.05)
    df_p1_neg.loc[df_p1_neg["part"] == "part1", "outcome_atr"] = 0.10  # net: 0.10 - 0.125 - 0.05 = -0.075 < 0
    rep_p1_neg = evaluate_v3(df_p1_neg, neighbour_means=[0.1] * 6)
    assert rep_p1_neg.p1_net_h < 0
    assert rep_p1_neg.passed["H"] is False

    # Part 2 gross <= 0 -> FAIL
    df_p2_neg = make_trades_df(n_trades=300, n_part1=150, outcome=0.5, spread_cost=0.1, swap_cost=0.05)
    df_p2_neg.loc[df_p2_neg["part"] == "part2", "outcome_atr"] = -0.10
    rep_p2_neg = evaluate_v3(df_p2_neg, neighbour_means=[0.1] * 6)
    assert rep_p2_neg.p2_gross_h < 0
    assert rep_p2_neg.passed["H"] is False


def test_test_i_boundary_50_percent():
    """Test I: best year share <= 50.0% and best pair share <= 50.0%."""
    # 2 pairs (EURUSD, GBPUSD), 2 years (2020, 2021)
    # Total outcome = 100. Each year has 50.0 (50.0%), each pair has 50.0 (50.0%)
    pairs = ["EURUSD", "GBPUSD"]
    years = [2020, 2021]
    df = make_trades_df(n_trades=300, symbols=pairs, years=years, outcome=1.0)
    # With balanced distribution, each pair has 150 * 1.0 = 150 out of 300 = 50.0%
    # Each year has 150 * 1.0 = 150 out of 300 = 50.0%
    rep_50 = evaluate_v3(df, neighbour_means=[0.1] * 6)
    assert abs(rep_50.best_year_share_i - 0.50) < 1e-6
    assert abs(rep_50.best_pair_share_i - 0.50) < 1e-6
    assert rep_50.passed["I"] is True

    # Best year has 50.1% -> FAIL
    # Give 2020 a tiny bit more:
    total_trades = 300
    df_yr_high = make_trades_df(n_trades=total_trades, symbols=pairs, years=years, outcome=1.0)
    # Bump 2020 so its share is 50.1%
    df_yr_high.loc[df_yr_high["year"] == 2020, "outcome_atr"] = 1.005
    rep_yr_fail = evaluate_v3(df_yr_high, neighbour_means=[0.1] * 6)
    assert rep_yr_fail.best_year_share_i > 0.50
    assert rep_yr_fail.passed["I"] is False

    # Best pair has 50.1% -> FAIL
    df_pr_high = make_trades_df(n_trades=total_trades, symbols=pairs, years=years, outcome=1.0)
    df_pr_high.loc[df_pr_high["symbol"] == "EURUSD", "outcome_atr"] = 1.005
    rep_pr_fail = evaluate_v3(df_pr_high, neighbour_means=[0.1] * 6)
    assert rep_pr_fail.best_pair_share_i > 0.50
    assert rep_pr_fail.passed["I"] is False


def test_verdict_all_pass_and_failures():
    """Test overall verdict string for passing and failing runs."""
    # When all pass:
    df_all_pass = make_trades_df(
        n_trades=300,
        n_part1=150,
        outcome=1.5,
        outcome_opp=-1.0,
        spread_cost=0.05,
        swap_cost=0.02,
    )
    rep_pass = evaluate_v3(df_all_pass, neighbour_means=[0.1] * 6, k=13, seed=42)
    assert all(rep_pass.passed.values())
    assert rep_pass.verdict == "PASSED A-E, G, H, I: run Test F on the hold-out, ONCE"

    # When failing some tests (e.g. failing G)
    rep_fail_g = evaluate_v3(df_all_pass, neighbour_means=[-0.1] * 6, k=13, seed=42)
    assert rep_fail_g.passed["G"] is False
    assert "NO EDGE FOUND: failed G" in rep_fail_g.verdict
