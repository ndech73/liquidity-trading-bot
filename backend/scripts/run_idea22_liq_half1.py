#!/usr/bin/env python3
"""
run_idea22_liq_half1.py

Runs the pre-registered evaluation for Idea 22 (k=22):
Crypto Extreme Liquidation Reversion under RULES_v9_crypto_liquidation_reversion.md

STRICT DATA BOUNDARY:
- Operates ONLY on Half 1 of Development Data (2021-12-01 to 2023-10-31 UTC).
- Half 2 (2023-11-01 to 2025-09-30) and Hold-out (2025-10-01 to 2026-09-30) are untouched.

Includes:
1. Pre-registered Primary Rule + Cost Gate (20 bps base cascade friction, 30 bps stress + stop gap).
2. Small-Account ($500, 1% risk cap) Position Sizing, Breakeven Price, & Exchange Minimum Check.
3. Monte Carlo Verification:
   - Random-Entry Permutation Null Benchmark (2,000 non-overlapping simulations)
   - Weekly Block Bootstrap 95% CI (10,000 resamples)
   - Trade-Order Path-Risk & Drawdown Monte Carlo (10,000 paths)
4. Parameter Sensitivity Grid (Half 1 Diagnostic Only — checks plateau vs. fragility).
"""

import os
import sys
import numpy as np
import pandas as pd

HALF1_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "../data_files/crypto/half1_liq"))
FUNDING_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "../data_files/crypto/development"))

TAKER_FEE_SIDE = 0.0005         # 0.05% per side
SLIPPAGE_BASE_SIDE = 0.0005     # 0.05% per side (cascade base)
SLIPPAGE_STRESS_SIDE = 0.0010   # 0.10% per side (cascade stress)
STOP_GAP_PENALTY = 0.0010       # +0.10% extra slippage when a catastrophe stop fires (stress model)

COST_BASE_RT = 2.0 * (TAKER_FEE_SIDE + SLIPPAGE_BASE_SIDE)       # 0.0020 (0.20%)
COST_STRESS_RT = 2.0 * (TAKER_FEE_SIDE + SLIPPAGE_STRESS_SIDE)   # 0.0030 (0.30%)

MAX_END_MS = int(pd.Timestamp("2023-10-31 23:55:00", tz="UTC").timestamp() * 1000)

BINANCE_MIN_NOTIONAL = {"BTCUSDT": 50.0, "ETHUSDT": 20.0}
BINANCE_MIN_QTY = {"BTCUSDT": 0.001, "ETHUSDT": 0.001}


def load_half1_dataset(symbol: str):
    path = os.path.join(HALF1_DIR, f"{symbol}_5m_half1.csv")
    fund_path = os.path.join(FUNDING_DIR, f"{symbol}_funding.csv")
    if not os.path.exists(path):
        raise FileNotFoundError(f"Missing Half 1 data: {path}")

    df = pd.read_csv(path)
    df = df[df["open_time"] <= MAX_END_MS].sort_values("open_time").reset_index(drop=True)

    # Funding limited strictly to Half 1
    df_fund = pd.read_csv(fund_path)
    df_fund = df_fund[df_fund["fundingTime"] <= MAX_END_MS + 300_000].sort_values("fundingTime").reset_index(drop=True)
    # Round fundingTime to exact hour ms (00:00, 08:00, 16:00 UTC)
    fund_dt = pd.to_datetime(df_fund["fundingTime"], unit="ms", utc=True).dt.round("h")
    fund_ms = ((fund_dt - pd.Timestamp("1970-01-01", tz="UTC")) // pd.Timedelta(milliseconds=1)).astype(np.int64)
    funding_map = dict(zip(fund_ms.values, df_fund["fundingRate"].values))

    # Precompute causal indicators on consecutive 5m bars
    ot = df["open_time"].values.astype(np.int64)
    o = df["open"].values.astype(np.float64)
    h = df["high"].values.astype(np.float64)
    l = df["low"].values.astype(np.float64)
    c = df["close"].values.astype(np.float64)
    prem_c = df["prem_close"].values.astype(np.float64)
    oi = df["sum_open_interest"].values.astype(np.float64)

    n = len(df)
    # 5m bar-to-bar return strictly where consecutive
    consec_1 = np.zeros(n, dtype=bool)
    consec_1[1:] = (ot[1:] - ot[:-1]) == 300_000

    ret_5m = np.full(n, np.nan)
    ret_5m[1:] = np.where(consec_1[1:] & (c[:-1] > 0), (c[1:] / c[:-1]) - 1.0, np.nan)

    # Rolling 24h (288 bars) 1h-scaled volatility sigma_1h = std(5m ret) * sqrt(12)
    sigma_5m = pd.Series(ret_5m).rolling(window=288, min_periods=200).std().values
    sigma_1h = sigma_5m * np.sqrt(12.0)

    # 15m (3-bar) return and OI change strictly requiring exact 15m span (no gap skipping)
    ret_15m = np.full(n, np.nan)
    d_oi_15m = np.full(n, np.nan)
    valid_15m = np.zeros(n, dtype=bool)
    valid_15m[3:] = (ot[3:] - ot[:-3]) == 900_000
    valid_ret = valid_15m[3:] & (c[:-3] > 0) & np.isfinite(c[3:]) & np.isfinite(c[:-3])
    np.divide(c[3:], c[:-3], out=ret_15m[3:], where=valid_ret)
    ret_15m[3:] = np.where(valid_ret, ret_15m[3:] - 1.0, np.nan)

    valid_oi = (
        valid_15m[3:]
        & np.isfinite(oi[3:]) & (oi[3:] > 0)
        & np.isfinite(oi[2:-1]) & (oi[2:-1] > 0)
        & np.isfinite(oi[1:-2]) & (oi[1:-2] > 0)
        & np.isfinite(oi[:-3]) & (oi[:-3] > 0)
    )
    np.divide(oi[3:], oi[:-3], out=d_oi_15m[3:], where=valid_oi)
    d_oi_15m[3:] = np.where(valid_oi, d_oi_15m[3:] - 1.0, np.nan)

    # Check bar t+1 is consecutive (valid next-bar entry)
    has_next = np.zeros(n, dtype=bool)
    has_next[:-1] = (ot[1:] - ot[:-1]) == 300_000

    return {
        "symbol": symbol,
        "n": n,
        "ot": ot,
        "o": o,
        "h": h,
        "l": l,
        "c": c,
        "prem_c": prem_c,
        "oi": oi,
        "ret_15m": ret_15m,
        "d_oi_15m": d_oi_15m,
        "sigma_1h": sigma_1h,
        "has_next": has_next,
        "funding_map": funding_map,
    }


def simulate_trade_at(data: dict, signal_idx: int, direction: int, exit_mode: str, stop_sigma: float | None):
    """
    Execute a single trade entering at open of signal_idx + 1.
    Returns dict with entry/exit bar indices and returns, or None if at end-of-sample.
    """
    n = data["n"]
    ot = data["ot"]
    o = data["o"]
    h = data["h"]
    l = data["l"]
    prem_c = data["prem_c"]
    sigma_1h = data["sigma_1h"]
    funding_map = data["funding_map"]

    entry_idx = signal_idx + 1
    if entry_idx >= n - 1 or not data["has_next"][signal_idx]:
        return None

    sig = sigma_1h[signal_idx]
    if not np.isfinite(sig) or sig <= 0:
        return None

    entry_px = o[entry_idx]
    if entry_px <= 0:
        return None

    stop_dist = stop_sigma * sig if stop_sigma is not None else None
    stop_px = None
    if stop_dist is not None:
        stop_px = entry_px * (1.0 - stop_dist) if direction == 1 else entry_px * (1.0 + stop_dist)

    max_hold = 288  # 24h cap for basis_heal
    fixed_bars = None
    if exit_mode.startswith("fixed_"):
        fixed_bars = int(exit_mode.split("_")[1])
        max_hold = fixed_bars

    stopped_out = False
    exit_px = None
    exit_idx = None

    k = entry_idx
    while k < n - 1:
        bars_held = k - entry_idx + 1

        # 1. Conservative Stop Check FIRST using bar High/Low
        if stop_px is not None:
            if direction == 1 and l[k] <= stop_px:
                exit_px = min(o[k], stop_px)
                exit_idx = k
                stopped_out = True
                break
            elif direction == -1 and h[k] >= stop_px:
                exit_px = max(o[k], stop_px)
                exit_idx = k
                stopped_out = True
                break

        # 2. Structural Basis Heal or Fixed Horizon Check at bar k close -> exit at open[k+1]
        should_exit = False
        if exit_mode == "basis_heal":
            if direction == 1 and prem_c[k] >= 0.0:
                should_exit = True
            elif direction == -1 and prem_c[k] <= 0.0:
                should_exit = True
            elif bars_held >= max_hold:
                should_exit = True
        elif fixed_bars is not None and bars_held >= fixed_bars:
            should_exit = True

        if should_exit:
            exit_idx = k + 1
            exit_px = o[exit_idx]
            break

        # Stop safely if data gap breaks bar continuity
        if not data["has_next"][k]:
            exit_idx = k
            exit_px = data["c"][k]
            break

        k += 1

    if exit_px is None:
        # Hit very end of Half 1 without closing -> drop incomplete tail trade cleanly
        return None

    if direction == 1:
        gross_ret = (exit_px - entry_px) / entry_px
    else:
        gross_ret = (entry_px - exit_px) / entry_px

    # Real 8h funding settlements strictly in (entry_time, exit_time]
    t_start = ot[entry_idx]
    t_end = ot[exit_idx]
    # Step through 8h timestamps aligned to 28_800_000 ms
    step = 28_800_000
    first_f = ((t_start // step) + 1) * step
    fund_sum = 0.0
    ft = first_f
    while ft <= t_end:
        fund_sum += funding_map.get(int(ft), 0.0)
        ft += step

    funding_ret = (-fund_sum) if direction == 1 else (+fund_sum)

    net_base = gross_ret - COST_BASE_RT + funding_ret
    extra_stop = STOP_GAP_PENALTY if stopped_out else 0.0
    net_stress = gross_ret - COST_STRESS_RT - extra_stop + funding_ret

    return {
        "signal_idx": signal_idx,
        "entry_idx": entry_idx,
        "exit_idx": exit_idx,
        "entry_ms": int(t_start),
        "exit_ms": int(t_end),
        "direction": direction,
        "entry_px": entry_px,
        "exit_px": exit_px,
        "prem_at_signal": prem_c[signal_idx],
        "d_oi_15m": data["d_oi_15m"][signal_idx],
        "sigma_1h": sig,
        "stop_dist": stop_dist if stop_dist is not None else np.nan,
        "stopped_out": stopped_out,
        "hold_bars": exit_idx - entry_idx,
        "gross_ret": gross_ret,
        "funding_ret": funding_ret,
        "net_base": net_base,
        "net_stress": net_stress,
    }


def run_strategy(data: dict, oi_thresh: float, basis_thresh: float, exit_mode: str, stop_sigma: float | None):
    n = data["n"]
    d_oi = data["d_oi_15m"]
    ret15 = data["ret_15m"]
    prem = data["prem_c"]
    sig = data["sigma_1h"]

    trades = []
    i = 288
    while i < n - 2:
        if (
            np.isfinite(d_oi[i])
            and np.isfinite(ret15[i])
            and np.isfinite(prem[i])
            and np.isfinite(sig[i])
            and d_oi[i] <= oi_thresh
        ):
            direction = 0
            if ret15[i] < 0 and prem[i] <= -basis_thresh:
                direction = 1
            elif ret15[i] > 0 and prem[i] >= basis_thresh:
                direction = -1

            if direction != 0:
                tr = simulate_trade_at(data, i, direction, exit_mode, stop_sigma)
                if tr is not None:
                    trades.append(tr)
                    # Enforce 1 open trade at a time: jump past exit bar
                    i = max(i + 1, tr["exit_idx"])
                    continue
        i += 1

    return pd.DataFrame(trades)


def summarize_trades(df: pd.DataFrame):
    if df.empty:
        return {
            "n": 0, "n_long": 0, "n_short": 0, "win_rate_net": 0.0, "stop_rate": 0.0,
            "avg_gross": 0.0, "avg_fund": 0.0, "avg_net_base": 0.0, "avg_net_stress": 0.0,
            "pf_base": 0.0, "avg_hold_h": 0.0
        }
    wins = df[df["net_base"] > 0]["net_base"].sum()
    losses = abs(df[df["net_base"] < 0]["net_base"].sum())
    pf = wins / losses if losses > 0 else np.inf
    return {
        "n": len(df),
        "n_long": int((df["direction"] == 1).sum()),
        "n_short": int((df["direction"] == -1).sum()),
        "win_rate_net": float((df["net_base"] > 0).mean() * 100.0),
        "stop_rate": float(df["stopped_out"].mean() * 100.0),
        "avg_gross": float(df["gross_ret"].mean() * 100.0),
        "avg_fund": float(df["funding_ret"].mean() * 100.0),
        "avg_net_base": float(df["net_base"].mean() * 100.0),
        "avg_net_stress": float(df["net_stress"].mean() * 100.0),
        "pf_base": float(pf),
        "avg_hold_h": float(df["hold_bars"].mean() * 5.0 / 60.0),
    }


def small_account_simulation(symbol: str, df: pd.DataFrame, start_equity: float = 500.0, risk_pct: float = 0.01):
    """Simulate a $500 account capping max planned loss per stop-out at 1% equity."""
    if df.empty:
        return {}
    equity = start_equity
    peak = start_equity
    max_dd = 0.0
    below_min_notional = 0
    worst_dollar_loss = 0.0
    sample_be = []

    min_notional = max(BINANCE_MIN_NOTIONAL[symbol], BINANCE_MIN_QTY[symbol] * df["entry_px"].median())

    for idx, row in df.iterrows():
        l_max = equity * risk_pct
        risk_dist = row["stop_dist"] + STOP_GAP_PENALTY + COST_BASE_RT
        q_notional = l_max / risk_dist
        # Cap leverage safely at 5x max
        q_notional = min(q_notional, equity * 5.0)

        min_order_here = max(BINANCE_MIN_NOTIONAL[symbol], BINANCE_MIN_QTY[symbol] * row["entry_px"])
        if q_notional < min_order_here:
            below_min_notional += 1

        pnl_dollar = q_notional * row["net_base"]
        equity += pnl_dollar
        if pnl_dollar < worst_dollar_loss:
            worst_dollar_loss = pnl_dollar
        if equity > peak:
            peak = equity
        dd = (peak - equity) / peak * 100.0
        if dd > max_dd:
            max_dd = dd

        if len(sample_be) < 3:
            be_px = row["entry_px"] * (1.0 + COST_BASE_RT) if row["direction"] == 1 else row["entry_px"] * (1.0 - COST_BASE_RT)
            sample_be.append({
                "dt": str(pd.to_datetime(row["entry_ms"], unit="ms", utc=True)),
                "dir": "LONG" if row["direction"] == 1 else "SHORT",
                "entry": row["entry_px"],
                "be_px": be_px,
                "stop_pct": row["stop_dist"] * 100.0,
                "q_notional": q_notional,
                "net_pct": row["net_base"] * 100.0,
                "pnl_usd": pnl_dollar,
            })

    return {
        "start_equity": start_equity,
        "end_equity": equity,
        "total_ret_pct": (equity / start_equity - 1.0) * 100.0,
        "max_dd_pct": max_dd,
        "worst_dollar_loss": worst_dollar_loss,
        "below_min_notional_count": below_min_notional,
        "min_order_approx_usd": min_notional,
        "sample_be": sample_be,
    }


def monte_carlo_suite(data: dict, df_trades: pd.DataFrame, exit_mode: str, stop_sigma: float | None,
                      n_null_trials: int = 2000, n_boot: int = 10000, seed: int = 42):
    """
    1. Random-Entry Permutation Null Test: Sample exact same Long & Short counts randomly across Half 1.
    2. Weekly Block Bootstrap 95% CI on observed trades.
    3. Trade-Order Path-Risk Monte Carlo for $500 1%-risk account drawdown distribution.
    """
    if df_trades.empty:
        return {}

    rng = np.random.default_rng(seed)

    # 1. Weekly block bootstrap
    dt_series = pd.to_datetime(df_trades["entry_ms"], unit="ms", utc=True).dt.tz_localize(None)
    weeks = dt_series.dt.to_period("W")
    unique_weeks = weeks.unique()
    week_groups = {w: df_trades.loc[weeks == w, "net_base"].values for w in unique_weeks}
    boot_means = np.empty(n_boot)
    n_w = len(unique_weeks)
    for b in range(n_boot):
        picked = rng.choice(unique_weeks, size=n_w, replace=True)
        arr = np.concatenate([week_groups[w] for w in picked])
        boot_means[b] = arr.mean() * 100.0
    ci_low, ci_high = np.percentile(boot_means, [2.5, 97.5])

    # 2. Trade-sequence Path-Risk Monte Carlo (1%-risk scaled returns)
    r_multiples = (df_trades["net_base"] / (df_trades["stop_dist"] + STOP_GAP_PENALTY + COST_BASE_RT)).values
    # Account return per trade at 1% risk = 0.01 * R_multiple
    acct_rets = 0.01 * r_multiples
    n_tr = len(acct_rets)
    max_dds = np.empty(n_boot)
    max_streaks = np.empty(n_boot, dtype=int)
    for b in range(n_boot):
        sample = rng.choice(acct_rets, size=n_tr, replace=True)
        eq = np.cumprod(1.0 + sample)
        eq_full = np.concatenate(([1.0], eq))
        peaks = np.maximum.accumulate(eq_full)
        dd = (peaks - eq_full) / peaks * 100.0
        max_dds[b] = dd.max()
        # Consecutive losses
        is_loss = sample < 0
        streak = 0
        best_s = 0
        for flag in is_loss:
            if flag:
                streak += 1
                if streak > best_s:
                    best_s = streak
            else:
                streak = 0
        max_streaks[b] = best_s

    dd_p50, dd_p95, dd_p99 = np.percentile(max_dds, [50, 95, 99])
    streak_p95 = int(np.percentile(max_streaks, 95))

    # 3. Random-Entry Null Benchmark (same Long/Short counts randomly in Half 1)
    n_long = int((df_trades["direction"] == 1).sum())
    n_short = int((df_trades["direction"] == -1).sum())
    n_total = n_long + n_short

    valid_idx = np.where(
        data["has_next"] & np.isfinite(data["sigma_1h"]) & (np.arange(data["n"]) >= 288) & (np.arange(data["n"]) < data["n"] - 300)
    )[0]

    null_means = np.empty(n_null_trials)
    obs_mean = float(df_trades["net_base"].mean() * 100.0)
    directions_template = np.array([1] * n_long + [-1] * n_short)

    for t in range(n_null_trials):
        picks = rng.choice(valid_idx, size=n_total, replace=False)
        rng.shuffle(directions_template)
        rets = []
        for idx_bar, d_dir in zip(picks, directions_template):
            tr = simulate_trade_at(data, int(idx_bar), int(d_dir), exit_mode, stop_sigma)
            if tr is not None:
                rets.append(tr["net_base"])
        null_means[t] = (np.mean(rets) * 100.0) if rets else -100.0

    p_value = float((null_means >= obs_mean).mean())

    return {
        "ci_95_low": float(ci_low),
        "ci_95_high": float(ci_high),
        "dd_p50": float(dd_p50),
        "dd_p95": float(dd_p95),
        "dd_p99": float(dd_p99),
        "streak_p95": streak_p95,
        "null_mean_avg": float(null_means.mean()),
        "null_p95": float(np.percentile(null_means, 95)),
        "obs_mean": obs_mean,
        "mc_p_value": p_value,
        "n_null_trials": n_null_trials,
    }


def main():
    print("=" * 80)
    print("IDEA 22 (k=22): CRYPTO EXTREME LIQUIDATION REVERSION — HALF 1 EVALUATION")
    print("RULES_v9 | STRICTLY HALF 1 (2021-12-01 to 2023-10-31 UTC) | HALF 2 & HOLDOUT LOCKED")
    print("=" * 80)

    symbols = ["BTCUSDT", "ETHUSDT"]
    datasets = {}

    for sym in symbols:
        data = load_half1_dataset(sym)
        datasets[sym] = data
        t0 = pd.to_datetime(data["ot"][0], unit="ms", utc=True)
        t1 = pd.to_datetime(data["ot"][-1], unit="ms", utc=True)
        oi_valid = np.isfinite(data["d_oi_15m"]).sum()
        print(f"\nLoaded {sym} Half 1: {data['n']:,} bars ({t0} -> {t1}), valid 15m OI bars={oi_valid:,}")

    # =====================================================================
    # PART A & B: PRE-REGISTERED PRIMARY BASELINE + SMALL ACCOUNT + MONTE CARLO
    # =====================================================================
    print("\n" + "=" * 80)
    print("PART 1: PRE-REGISTERED PRIMARY RULE (OI<=-1.5%, |Basis|>=0.20%, Basis Heal Exit, 3.0 Sigma Stop)")
    print("=" * 80)

    for sym in symbols:
        data = datasets[sym]
        df_tr = run_strategy(data, oi_thresh=-0.015, basis_thresh=0.0020, exit_mode="basis_heal", stop_sigma=3.0)
        st = summarize_trades(df_tr)
        acct = small_account_simulation(sym, df_tr, start_equity=500.0, risk_pct=0.01)
        mc = monte_carlo_suite(data, df_tr, exit_mode="basis_heal", stop_sigma=3.0, n_null_trials=2000, n_boot=10000)

        print(f"\n--- {sym} PRIMARY BASELINE RESULTS (Half 1) ---")
        print(f"Total Trades:          {st['n']} (LONG={st['n_long']}, SHORT={st['n_short']})")
        print(f"Avg Hold Duration:     {st['avg_hold_h']:.2f} hours")
        print(f"Win Rate (Net 20bps):  {st['win_rate_net']:.2f}% | Stopped Out: {st['stop_rate']:.2f}%")
        print(f"Avg Gross Return:      {st['avg_gross']:+.4f}%")
        print(f"Avg Funding Impact:    {st['avg_fund']:+.4f}%")
        print(f"Avg Net (20 bps):      {st['avg_net_base']:+.4f}%  | Profit Factor: {st['pf_base']:.2f}")
        print(f"Avg Net (30 bps+gap):  {st['avg_net_stress']:+.4f}%")

        if not df_tr.empty:
            for side_lbl, d_val in [("LONG (post-crash)", 1), ("SHORT (post-squeeze)", -1)]:
                sub = df_tr[df_tr["direction"] == d_val]
                if not sub.empty:
                    print(f"  {side_lbl:<22} N={len(sub):<4} Win={ (sub['net_base']>0).mean()*100:5.1f}% Gross={sub['gross_ret'].mean()*100:+.4f}% Net20={sub['net_base'].mean()*100:+.4f}%")

        if acct:
            print(f"\n  [Small Account $500 Risk Simulation | 1% ($5) Risk Cap per Trade]")
            print(f"  End Equity: ${acct['end_equity']:.2f} ({acct['total_ret_pct']:+.2f}%) | Max DD: {acct['max_dd_pct']:.2f}% | Worst Loss: ${acct['worst_dollar_loss']:.2f}")
            print(f"  Binance Min Order Check (~${acct['min_order_approx_usd']:.2f} min): {acct['below_min_notional_count']} / {st['n']} trades sized below exchange min!")
            print("  First 3 Trades Exact Breakeven & Risk Sizing:")
            for r in acct["sample_be"]:
                print(f"    {r['dt']} {r['dir']:<5} Entry=${r['entry']:.2f} BE=${r['be_px']:.2f} Stop={r['stop_pct']:.2f}% Size=${r['q_notional']:.1f} Net={r['net_pct']:+.3f}% (${r['pnl_usd']:+.2f})")

        if mc:
            print(f"\n  [Monte Carlo Verification]")
            print(f"  Weekly Bootstrap 95% CI (10k):      [{mc['ci_95_low']:+.4f}%, {mc['ci_95_high']:+.4f}%]")
            print(f"  Random-Entry Null ({mc['n_null_trials']} trials):    Null Mean={mc['null_mean_avg']:+.4f}%, 95th pct={mc['null_p95']:+.4f}% vs Obs={mc['obs_mean']:+.4f}% -> p-value={mc['mc_p_value']:.4f}")
            print(f"  Path Drawdown MC (10k @ 1% risk):   Median DD={mc['dd_p50']:.2f}%, 95th DD={mc['dd_p95']:.2f}%, 99th DD={mc['dd_p99']:.2f}%, 95th Loss Streak={mc['streak_p95']}")

    # =====================================================================
    # PART C: PARAMETER SENSITIVITY MATRIX (HALF 1 DIAGNOSTIC ONLY)
    # =====================================================================
    print("\n" + "=" * 80)
    print("PART 2: PARAMETER SENSITIVITY DIAGNOSTIC (HALF 1 ONLY — DO NOT OVERFIT)")
    print("Testing across neighboring settings to check structural plateau vs. fragility.")
    print("=" * 80)

    for sym in symbols:
        data = datasets[sym]
        print(f"\n--- {sym} Grid 1: OI Flush x Basis Dislocation (Exit=Basis Heal, Stop=3.0 sigma) ---")
        print(f"{'OI 15m <= ':<11} {'|Basis| >= ':<11} {'Trades':<7} {'Win%':<7} {'Gross%':<10} {'Net20%':<10} {'Net30%':<10} {'PF':<6}")
        print("-" * 76)
        for oi_t in [-0.005, -0.010, -0.015, -0.020, -0.030]:
            for bas_t in [0.0010, 0.0015, 0.0020, 0.0030, 0.0040]:
                df_g = run_strategy(data, oi_thresh=oi_t, basis_thresh=bas_t, exit_mode="basis_heal", stop_sigma=3.0)
                st = summarize_trades(df_g)
                if st["n"] == 0:
                    print(f"{oi_t*100:>6.1f}%     {bas_t*100:>6.2f}%     {st['n']:<7} {'-':<7} {'-':<10} {'-':<10} {'-':<10} {'-'}")
                else:
                    print(f"{oi_t*100:>6.1f}%     {bas_t*100:>6.2f}%     {st['n']:<7} {st['win_rate_net']:>5.1f}%  {st['avg_gross']:>+8.4f}%  {st['avg_net_base']:>+8.4f}%  {st['avg_net_stress']:>+8.4f}%  {st['pf_base']:>5.2f}")

        print(f"\n--- {sym} Grid 2: Exit Mode x Stop Width (Fixed OI<=-1.5%, |Basis|>=0.20%) ---")
        print(f"{'Exit Mode':<14} {'Stop':<10} {'Trades':<7} {'Win%':<7} {'Stop%':<7} {'Gross%':<10} {'Net20%':<10} {'Net30%':<10}")
        print("-" * 80)
        for ex in ["basis_heal", "fixed_12", "fixed_48", "fixed_96"]:
            for sp in [2.0, 3.0, 4.0, None]:
                df_g = run_strategy(data, oi_thresh=-0.015, basis_thresh=0.0020, exit_mode=ex, stop_sigma=sp)
                st = summarize_trades(df_g)
                sp_lbl = f"{sp:.1f} sig" if sp is not None else "NoStop"
                print(f"{ex:<14} {sp_lbl:<10} {st['n']:<7} {st['win_rate_net']:>5.1f}%  {st['stop_rate']:>5.1f}%  {st['avg_gross']:>+8.4f}%  {st['avg_net_base']:>+8.4f}%  {st['avg_net_stress']:>+8.4f}%")


if __name__ == "__main__":
    main()
