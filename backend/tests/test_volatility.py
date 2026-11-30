import numpy as np
import pytest

from app.evaluation.volatility import (
    atr_sma,
    mean_diff_range,
    past_only_percentile,
    spearman,
    spearman_ci,
    true_range,
)


def test_true_range_includes_the_gap_from_previous_close():
    high = [1.1010, 1.1200]
    low = [1.1000, 1.1100]
    close = [1.1005, 1.1150]
    tr = true_range(high, low, close)
    assert tr[0] == pytest.approx(0.0010)          # first candle: high - low
    assert tr[1] == pytest.approx(0.0195)          # |1.1200 - 1.1005|, bigger than high-low


def test_atr_is_nan_at_first_then_the_plain_average():
    n = 20
    high = np.full(n, 1.1010)
    low = np.full(n, 1.1000)
    close = np.full(n, 1.1005)
    atr = atr_sma(high, low, close, period=14)
    assert np.isnan(atr[:13]).all()
    assert atr[13:] == pytest.approx(0.0010)


def test_atr_matches_a_hand_calculation():
    high = np.array([2.0, 3.0, 5.0, 4.0])
    low = np.array([1.0, 2.0, 3.0, 3.0])
    close = np.array([1.5, 2.5, 4.0, 3.5])
    # true ranges: 1 (first candle), 1.5 (|3-1.5|), 2.5 (|5-2.5|), 1 (|3-4.0|)
    atr = atr_sma(high, low, close, period=2)
    assert np.isnan(atr[0])
    assert atr[1] == pytest.approx(1.25)   # (1 + 1.5) / 2
    assert atr[2] == pytest.approx(2.0)    # (1.5 + 2.5) / 2
    assert atr[3] == pytest.approx(1.75)   # (2.5 + 1) / 2


def test_percentile_known_value():
    v = [1, 2, 3, 4, 5, 3]
    out = past_only_percentile(v, window=5)
    assert np.isnan(out[:5]).all()
    # previous 5 values are 1,2,3,4,5. Below 3: only 1 and 2 -> 40
    assert out[5] == pytest.approx(40.0)


def test_percentile_extremes():
    v = [1, 2, 3, 4, 5, 10, 0]
    out = past_only_percentile(v, window=5)
    assert out[5] == pytest.approx(100.0)  # 10 is above all of 1..5
    assert out[6] == pytest.approx(0.0)    # 0 is below all of 2,3,4,5,10


def test_percentile_never_looks_at_the_future():
    rng = np.random.default_rng(0)
    base = rng.normal(size=60)
    changed = base.copy()
    changed[40:] = rng.normal(size=20) * 100   # rewrite the future after index 40
    a = past_only_percentile(base, window=10)
    b = past_only_percentile(changed, window=10)
    assert np.array_equal(a[:40], b[:40], equal_nan=True)


def test_percentile_is_nan_if_history_has_nan():
    v = [np.nan, 1, 2, 3, 4, 5, 6]
    out = past_only_percentile(v, window=5)
    assert np.isnan(out[5])      # the window still contains the NaN
    assert not np.isnan(out[6])  # window is now 1..5, all valid


def test_spearman_perfect_and_reversed():
    x = [1, 2, 3, 4, 5, 6]
    assert spearman(x, [v ** 3 for v in x]) == pytest.approx(1.0)
    assert spearman(x, [-v for v in x]) == pytest.approx(-1.0)


def test_spearman_ci_is_above_zero_for_a_strong_link():
    rng = np.random.default_rng(1)
    x = rng.normal(size=300)
    y = x + rng.normal(size=300) * 0.5
    low, high = spearman_ci(x, y, n_boot=300, seed=2)
    assert 0 < low < high <= 1


def test_spearman_ci_contains_zero_for_pure_noise():
    rng = np.random.default_rng(3)
    x = rng.normal(size=300)
    y = rng.normal(size=300)
    low, high = spearman_ci(x, y, n_boot=300, seed=4)
    assert low < 0 < high


def test_mean_diff_range_hand_check():
    a = [2.0, 4.0]
    b = [1.0, 1.0]
    diff, low, high = mean_diff_range(a, b)
    assert diff == pytest.approx(2.0)
    # se = sqrt(2/2 + 0/2) = 1.0
    assert low == pytest.approx(2.0 - 1.96)
    assert high == pytest.approx(2.0 + 1.96)