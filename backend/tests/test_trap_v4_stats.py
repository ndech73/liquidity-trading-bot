"""
test_trap_v4_stats.py
---------------------
Unit tests for app.trap_v4.stats (evaluate_v4 and V4EdgeReport)
using made-up trades with known boundary answers (k=14).
"""

from unittest.mock import patch
import numpy as np
import pandas as pd
import pytest

from app.trap_v4.stats import evaluate_v4, format_v4_report


def make_v4_trades_df(
    n_trades: int = 300,
    symbols: list[str] | None = None,
    quarters: list[str] | None = None,
    outcome: float = 0.5,
    outcome_opp: float = -0.5,
    cost_first: float = 0.05,
) -> pd.DataFrame:
    if symbols is None:
        symbols = ["EURUSD", "GBPUSD", "USDCHF", "USDCAD", "NZDUSD", "EURJPY"]
    if quarters is None:
        quarters = ["2020Q1", "2020Q2", "2020Q3", "2020Q4", "2021Q1", "2021Q2", "2021Q3", "2021Q4", "2022Q1", "2022Q2"]

    rows = []
    base_t = pd.Timestamp("2020-01-01")
    for i in range(n_trades):
        sym = symbols[i % len(symbols)]
        q = quarters[i % len(quarters)]
        yr = int(q[:4])
        q_num = int(q[5])
        mo = (q_num - 1) * 3 + 1
        t = pd.Timestamp(f"{yr}-{mo:02d}-01") + pd.Timedelta(days=(i % 60))
        wk = str(t.to_period("W"))

        rows.append({
            "symbol": sym,
            "signal_pos": i,
            "entry_pos": i + 1,
            "entry_time": t,
            "direction": 1,
            "exit_pos": i + 2,
            "exit_price": 1.1000 + outcome * 0.01,
            "exit_reason": "target_atr",
            "bars_held": 2,
            "move_atr": outcome,
            "outcome_atr": outcome,
            "outcome_atr_opposite": outcome_opp,
            "cost_first_atr": cost_first,
            "cost_worst_atr": cost_first * 1.15,
            "both_triggered_on_exit": False,
            "week": wk,
            "quarter": q,
        })
    return pd.DataFrame(rows)


def test_confidence_a_k14():
    """Test A uses confidence 1 - 0.05/14 = 99.643%."""
    df = make_v4_trades_df(n_trades=300, outcome=1.0)
    rep = evaluate_v4(df, k=14)
    expected_conf = 1.0 - 0.05 / 14
    assert abs(rep.interval_a_conf - expected_conf) < 1e-9
    assert f"{rep.interval_a_conf:.3%}" == "99.643%"


def test_test_a_pass_and_fail():
    """Test A passes when lower bound > 0, fails when <= 0."""
    df_pos = make_v4_trades_df(n_trades=300, outcome=1.5)
    rep_pos = evaluate_v4(df_pos, k=14, seed=42)
    assert rep_pos.passed["A"] is True
    assert rep_pos.interval_a[0] > 0

    df_neg = make_v4_trades_df(n_trades=300, outcome=-0.5)
    rep_neg = evaluate_v4(df_neg, k=14, seed=42)
    assert rep_neg.passed["A"] is False
    assert rep_neg.interval_a[0] <= 0


def test_test_b_boundary():
    """Test B: mean_outcome - 1.25 * mean_cost > 0."""
    # 0.10 - 1.25 * 0.05 = 0.10 - 0.0625 = +0.0375 > 0 -> PASS
    df_pass = make_v4_trades_df(n_trades=300, outcome=0.10, cost_first=0.05)
    rep_pass = evaluate_v4(df_pass, k=14)
    assert rep_pass.passed["B"] is True
    assert rep_pass.margin_net > 0

    # 0.05 - 1.25 * 0.05 = 0.05 - 0.0625 = -0.0125 <= 0 -> FAIL
    df_fail = make_v4_trades_df(n_trades=300, outcome=0.05, cost_first=0.05)
    rep_fail = evaluate_v4(df_fail, k=14)
    assert rep_fail.passed["B"] is False
    assert rep_fail.margin_net < 0

    # Exactly 0.0 -> FAIL
    df_zero = make_v4_trades_df(n_trades=300, outcome=0.0, cost_first=0.0)
    rep_zero = evaluate_v4(df_zero, k=14)
    assert rep_zero.passed["B"] is False
    assert rep_zero.margin_net == 0.0


_real_rng = np.random.default_rng


class DeterministicRNG:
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
    """Test C: beat_count >= 9993 passes, 9992 fails for k=14."""
    df = make_v4_trades_df(n_trades=300, outcome=1.0, outcome_opp=-1.0)

    # 9,992 beaten -> FAIL
    with patch("app.trap_v4.stats.np.random.default_rng", return_value=DeterministicRNG(9992)):
        rep_9992 = evaluate_v4(df, k=14)
        assert rep_9992.beat_count_c == 9992
        assert rep_9992.passed["C"] is False

    # 9,993 beaten -> PASS
    with patch("app.trap_v4.stats.np.random.default_rng", return_value=DeterministicRNG(9993)):
        rep_9993 = evaluate_v4(df, k=14)
        assert rep_9993.beat_count_c == 9993
        assert rep_9993.passed["C"] is True


def test_test_d_boundary_pairs_and_quarters():
    """Test D: need >= 4 pairs positive AND >= 70% of qualifying quarters positive."""
    pairs = ["EURUSD", "GBPUSD", "USDCHF", "USDCAD", "NZDUSD", "EURJPY"]
    quarters = ["2020Q1", "2020Q2", "2020Q3", "2020Q4", "2021Q1", "2021Q2", "2021Q3", "2021Q4", "2022Q1", "2022Q2"]

    # 3 pairs negative, 3 positive -> FAIL D
    df = make_v4_trades_df(n_trades=300, symbols=pairs, quarters=quarters, outcome=1.0)
    df.loc[df["symbol"].isin(["EURUSD", "GBPUSD", "USDCHF"]), "outcome_atr"] = -0.5
    rep_3p = evaluate_v4(df, k=14)
    assert rep_3p.pairs_positive_d == 3
    assert rep_3p.passed["D"] is False

    # 4 pairs positive -> PASS pairs
    df.loc[df["symbol"] == "USDCHF", "outcome_atr"] = 1.0
    rep_4p = evaluate_v4(df, k=14)
    assert rep_4p.pairs_positive_d == 4
    assert rep_4p.passed["D"] is True

    # Quarters: 7 of 10 positive = 70.0% -> PASS
    df_q = make_v4_trades_df(n_trades=300, symbols=pairs, quarters=quarters, outcome=1.0)
    df_q.loc[df_q["quarter"].isin(["2020Q1", "2020Q2", "2020Q3"]), "outcome_atr"] = -0.5
    rep_70 = evaluate_v4(df_q, k=14)
    assert rep_70.quarter_share_d == pytest.approx(0.70)
    assert rep_70.passed["D"] is True

    # 6 of 10 positive = 60.0% < 70% -> FAIL
    df_q.loc[df_q["quarter"] == "2020Q4", "outcome_atr"] = -0.5
    rep_60 = evaluate_v4(df_q, k=14)
    assert rep_60.quarter_share_d == pytest.approx(0.60)
    assert rep_60.passed["D"] is False


def test_test_e_boundary():
    """Test E: need >= 300 trades."""
    df_299 = make_v4_trades_df(n_trades=299)
    rep_299 = evaluate_v4(df_299, k=14)
    assert rep_299.n_trades == 299
    assert rep_299.passed["E"] is False
    assert "NOT ENOUGH DATA" in rep_299.verdict

    df_300 = make_v4_trades_df(n_trades=300)
    rep_300 = evaluate_v4(df_300, k=14)
    assert rep_300.n_trades == 300
    assert rep_300.passed["E"] is True


def test_verdict_all_pass_and_failure():
    """Test verdict string."""
    df_pass = make_v4_trades_df(n_trades=300, outcome=1.5, outcome_opp=-1.0, cost_first=0.04)
    rep_pass = evaluate_v4(df_pass, k=14, seed=42)
    assert all(rep_pass.passed.values())
    assert rep_pass.verdict == "PASSED A-E: run Test F on the hold-out, ONCE"

    df_fail = make_v4_trades_df(n_trades=300, outcome=-0.5, outcome_opp=0.5, cost_first=0.04)
    rep_fail = evaluate_v4(df_fail, k=14, seed=42)
    assert rep_fail.passed["A"] is False
    assert "NO EDGE FOUND" in rep_fail.verdict
