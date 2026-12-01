import random

import pytest

from app.evaluation.cost_checks import (
    VERDICT_PASS, VERDICT_TOO_COSTLY, VERDICT_UNDECIDABLE,
    horizon_moves, run_cost_checks, samples_needed,
)


def test_horizon_moves_simple_values():
    closes = [1.0000, 1.0001, 1.0003, 1.0006]
    moves = horizon_moves(closes, pip_size=0.0001, horizon=2)
    assert moves == pytest.approx([3.0, 5.0])


def test_horizon_moves_count():
    assert len(horizon_moves([1.0] * 30, 0.0001, 12)) == 18


def test_horizon_moves_bad_inputs():
    with pytest.raises(ValueError):
        horizon_moves([1.0] * 5, 0.0, 2)
    with pytest.raises(ValueError):
        horizon_moves([1.0] * 5, 0.0001, 0)


def test_samples_needed_matches_hand_calc():
    # (3.92 x 20 / 1.0) squared = 6146.56 -> 6147
    assert samples_needed(20.0, 1.0) == 6147


def test_samples_needed_grows_when_cost_shrinks():
    assert samples_needed(20.0, 0.5) > samples_needed(20.0, 1.0)


def test_samples_needed_bad_cost():
    with pytest.raises(ValueError):
        samples_needed(20.0, 0.0)


def _walk(n, step, seed=1):
    rnd = random.Random(seed)
    p, out = 1.1, []
    for _ in range(n):
        p += rnd.gauss(0, step)
        out.append(p)
    return out


def test_check1_fails_when_moves_tiny():
    closes = _walk(5000, 0.000001)          # almost flat
    r = run_cost_checks("TEST", closes, 0.0001, 0.8)
    assert not r.check1_pass
    assert r.verdict == VERDICT_TOO_COSTLY


def test_check2_fails_with_little_data():
    closes = _walk(600, 0.0003)             # big moves, few candles
    r = run_cost_checks("TEST", closes, 0.0001, 0.8)
    assert r.check1_pass
    assert not r.check2_pass
    assert r.verdict == VERDICT_UNDECIDABLE


def test_pass_with_lots_of_data_and_big_moves():
    closes = _walk(200000, 0.0005)
    r = run_cost_checks("TEST", closes, 0.0001, 0.8)
    assert r.check1_pass and r.check2_pass
    assert r.verdict == VERDICT_PASS


def test_cost_includes_margin():
    r = run_cost_checks("TEST", _walk(2000, 0.0003), 0.0001, 0.8, margin=1.25)
    assert r.cost_pips == pytest.approx(1.0)


def test_possible_is_non_overlapping_windows():
    r = run_cost_checks("TEST", _walk(1201, 0.0003), 0.0001, 0.8)
    assert r.n_possible == 100


def test_known_numbers_hand_checked():
    # Alternating +1 pip / 0 steps; 12-candle move is always 0.
    closes = [1.0 + (0.0001 if i % 2 else 0.0) for i in range(100)]
    r = run_cost_checks("TEST", closes, 0.0001, 0.8)
    assert r.mean_abs_move == pytest.approx(0.0, abs=1e-9)
    assert not r.check1_pass