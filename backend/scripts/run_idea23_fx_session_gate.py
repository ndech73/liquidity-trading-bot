#!/usr/bin/env python3
"""
run_idea23_fx_session_gate.py

Evaluates Idea 23 (k=23): Intraday G8 Currency Portfolio & Session Flows
under RULES_v10_fx_session_basket.md.

STRICT DATA PARTITION LOCK:
- Uses ONLY Half 1 of common 28-pair clean window: 2015-01-01 to 2018-11-15 (MT5 Server Time).
- Half 2 (2018-11-16 to 2022-09-30) and all post-2022 / holdout files are strictly untouched.

Includes:
- Sanity verification of broker server session prices & JPY vs non-JPY pip/spread conversion.
- Test 1: Breedon & Ranaldo Domestic-vs-Foreign Intraday Currency Session Portfolios
  (8-currency x 3-session matrix + Composite G8 Portfolio + Major-Only Tight-Spread Portfolio).
- Test 2: Intraday G8 Cross-Sectional Session Momentum Basket (09:00 and 16:00 rebalances).
- Cost stress tests (1.0x, 1.25x base, 1.5x, 2.0x spread, plus 0.6x ECN Raw Limit reference).
- Weekly block bootstrap 95% CI (10,000 resamples) + Random-Direction Monte Carlo (2,000 trials).
"""

import glob
import os
import numpy as np
import pandas as pd

DATA_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "../data_files/long_history"))

HALF1_START = pd.Timestamp("2015-01-01 00:00:00")
HALF1_END = pd.Timestamp("2018-11-15 23:59:59")

CURRENCIES = ["USD", "EUR", "GBP", "JPY", "CHF", "AUD", "NZD", "CAD"]

GROUP_A_PAIRS = [
    "EURUSD", "GBPUSD", "USDCHF", "USDCAD", "NZDUSD", "EURJPY",
    "AUDUSD", "USDJPY", "EURGBP", "AUDJPY", "GBPAUD", "EURAUD",
    "EURNZD", "AUDCAD", "AUDNZD", "EURCHF"
]
GROUP_B_PAIRS = [
    "GBPJPY", "CADJPY", "NZDJPY", "EURCAD", "GBPCAD", "GBPCHF",
    "GBPNZD", "AUDCHF", "CADCHF", "NZDCAD", "NZDCHF", "CHFJPY"
]
ALL_28_PAIRS = GROUP_A_PAIRS + GROUP_B_PAIRS

# Build bidirectional ordered lookup: PAIR_MAP[(LongCcy, ShortCcy)] = (PairName, Sign)
PAIR_MAP = {}
for p in ALL_28_PAIRS:
    b, q = p[:3], p[3:]
    PAIR_MAP[(b, q)] = (p, 1.0)
    PAIR_MAP[(q, b)] = (p, -1.0)

assert len(PAIR_MAP) == 56, f"Expected 56 ordered pairs, got {len(PAIR_MAP)}"


def point_size(pair: str) -> float:
    return 0.001 if "JPY" in pair else 0.00001


def load_half1_sessions():
    """
    Load Half 1 H1 data for all 28 pairs strictly from *_pre2022.csv / *_dev.csv,
    and extract intraday open-to-open returns and entry spreads for:
      - Session A: 02:00 -> 09:00
      - Session B: 09:00 -> 16:00
      - Session C: 16:00 -> 22:00
    Returns dict[session] -> DataFrame indexed by trading date with multi-pair returns & costs.
    """
    pair_frames = {}
    pair_med_spread_pct = {}

    for p in ALL_28_PAIRS:
        suffix = "pre2022" if p in GROUP_A_PAIRS else "dev"
        fpath = os.path.join(DATA_DIR, f"{p}_H1_{suffix}.csv")
        if not os.path.exists(fpath):
            raise FileNotFoundError(f"Missing expected Half 1 source file: {fpath}")

        df = pd.read_csv(fpath, usecols=["time", "open", "spread"])
        df["dt"] = pd.to_datetime(df["time"])
        df = df[(df["dt"] >= HALF1_START) & (df["dt"] <= HALF1_END)].copy()
        df["date"] = df["dt"].dt.date
        df["hour"] = df["dt"].dt.hour
        df = df[df["hour"].isin([2, 9, 16, 22])].copy()

        # Pivot hours onto trading date
        piv_open = df.pivot_table(index="date", columns="hour", values="open", aggfunc="first")
        piv_spr = df.pivot_table(index="date", columns="hour", values="spread", aggfunc="first")

        pt = point_size(p)
        res = pd.DataFrame(index=piv_open.index)
        for sess, h0, h1 in [("A", 2, 9), ("B", 9, 16), ("C", 16, 22)]:
            if h0 in piv_open.columns and h1 in piv_open.columns:
                o0 = piv_open[h0]
                o1 = piv_open[h1]
                s0 = piv_spr[h0]
                valid = (o0 > 0) & (o1 > 0) & np.isfinite(o0) & np.isfinite(o1) & np.isfinite(s0)
                res[f"{sess}_ret"] = np.where(valid, (o1 / o0 - 1.0) * 100.0, np.nan)
                res[f"{sess}_spr_pct"] = np.where(valid, (s0 * pt / o0) * 100.0, np.nan)
                res[f"{sess}_o0"] = o0
                res[f"{sess}_o1"] = o1
                res[f"{sess}_s0_pts"] = s0
            else:
                res[f"{sess}_ret"] = np.nan
                res[f"{sess}_spr_pct"] = np.nan

        pair_frames[p] = res
        all_spr = pd.concat([res["A_spr_pct"], res["B_spr_pct"], res["C_spr_pct"]]).dropna()
        pair_med_spread_pct[p] = float(all_spr.median())

    # Sanity check printout for EURUSD and USDJPY on first 2 days
    print("\n--- SANITY CHECK: Spread & Return Conversion (First 2 Dates in Half 1) ---")
    for p in ["EURUSD", "USDJPY"]:
        sub = pair_frames[p].dropna(subset=["A_ret"]).head(2)
        for dt_idx, row in sub.iterrows():
            print(f"  {p} {dt_idx} Session A (02->09): Open0={row['A_o0']:.5f} Open1={row['A_o1']:.5f} "
                  f"Ret={row['A_ret']:+.4f}% | Spread={row['A_s0_pts']:.1f} pts ({row['A_spr_pct']:.4f}%, 1.25x={1.25*row['A_spr_pct']:.4f}%)")

    # Build aligned panel across all 28 pairs for each session
    common_dates = sorted(set.intersection(*(set(df.index) for df in pair_frames.values())))
    print(f"\nCommon Half 1 trading dates across all 28 pairs: {len(common_dates)} ({common_dates[0]} -> {common_dates[-1]})")

    session_panels = {}
    for sess in ["A", "B", "C"]:
        rets = pd.DataFrame({p: pair_frames[p].loc[common_dates, f"{sess}_ret"] for p in ALL_28_PAIRS}, index=common_dates)
        sprs = pd.DataFrame({p: pair_frames[p].loc[common_dates, f"{sess}_spr_pct"] for p in ALL_28_PAIRS}, index=common_dates)
        # Drop dates with any NaN across 28 pairs for clean aligned currency decomposition
        valid_mask = rets.notna().all(axis=1) & sprs.notna().all(axis=1)
        rets_clean = rets[valid_mask]
        sprs_clean = sprs[valid_mask]
        # Compute rolling causal 20-day session return volatility per pair (shifted by 1 day!)
        vols_clean = rets_clean.rolling(window=20, min_periods=15).std().shift(1)
        session_panels[sess] = {
            "rets": rets_clean,
            "sprs": sprs_clean,
            "vols": vols_clean,
        }
        print(f"  Session {sess} valid aligned days (all 28 pairs complete): {len(rets_clean)}")

    return session_panels, pair_med_spread_pct


def compute_currency_indices(rets: pd.DataFrame, sprs: pd.DataFrame):
    """
    For each of 8 currencies c, compute average signed return across its 7 pairs:
      r_c = (1/7) * sum(sign * r_pair)
    and average spread cost across those 7 pairs.
    """
    ccy_rets = pd.DataFrame(index=rets.index)
    ccy_sprs = pd.DataFrame(index=rets.index)
    for c in CURRENCIES:
        cols_r = []
        cols_s = []
        for other in CURRENCIES:
            if other == c:
                continue
            p, sgn = PAIR_MAP[(c, other)]
            cols_r.append(sgn * rets[p])
            cols_s.append(sprs[p])
        ccy_rets[c] = pd.concat(cols_r, axis=1).mean(axis=1)
        ccy_sprs[c] = pd.concat(cols_s, axis=1).mean(axis=1)
    return ccy_rets, ccy_sprs


def weekly_bootstrap_ci(dates_index, values: np.ndarray, n_boot: int = 10000, seed: int = 42):
    if len(values) == 0:
        return 0.0, 0.0
    rng = np.random.default_rng(seed)
    dt = pd.to_datetime(dates_index)
    weeks = dt.to_period("W")
    unique_w = weeks.unique()
    week_map = {w: values[weeks == w] for w in unique_w}
    n_w = len(unique_w)
    means = np.empty(n_boot)
    for b in range(n_boot):
        picked = rng.choice(unique_w, size=n_w, replace=True)
        arr = np.concatenate([week_map[w] for w in picked])
        means[b] = arr.mean()
    lo, hi = np.percentile(means, [2.5, 97.5])
    return float(lo), float(hi)


def random_direction_mc(pair_rets: pd.DataFrame, pair_sprs: pd.DataFrame, trade_pairs: list[tuple[str, float]],
                        obs_net_mean: float, cost_mult: float = 1.25, n_trials: int = 2000, seed: int = 42):
    """
    Null test: On each trading day, randomly assign +1/-1 signs across the exact same traded pairs
    (or randomly choose direction of portfolio each day) and measure p-value of beating observed mean.
    """
    rng = np.random.default_rng(seed)
    p_names = [tp[0] for tp in trade_pairs]
    r_mat = pair_rets[p_names].values  # shape (T, K)
    c_mat = pair_sprs[p_names].values * cost_mult
    n_days = r_mat.shape[0]
    null_means = np.empty(n_trials)
    # Daily portfolio return for random day-level sign (+1 or -1) on the basket:
    # Actually better: independent random signs per pair per day OR per-trade random sign
    # Here we assign fixed random direction (+1/-1) to the basket each day so cross-pair structure is preserved!
    base_signs = np.array([tp[1] for tp in trade_pairs])
    daily_gross = (r_mat * base_signs).mean(axis=1)
    daily_cost = c_mat.mean(axis=1)
    for t in range(n_trials):
        flips = rng.choice([-1.0, 1.0], size=n_days)
        null_means[t] = (flips * daily_gross - daily_cost).mean()
    p_val = float((null_means >= obs_net_mean).mean())
    return float(null_means.mean()), float(np.percentile(null_means, 95)), p_val


def evaluate_basket_portfolio(name: str, dates_index, gross_daily: np.ndarray, cost_daily_1x: np.ndarray,
                              mc_p_val: float | None = None):
    n = len(gross_daily)
    gross_avg = float(np.mean(gross_daily))
    cost_125_avg = float(np.mean(cost_daily_1x * 1.25))

    net_06 = gross_daily - 0.60 * cost_daily_1x
    net_10 = gross_daily - 1.00 * cost_daily_1x
    net_125 = gross_daily - 1.25 * cost_daily_1x
    net_15 = gross_daily - 1.50 * cost_daily_1x
    net_20 = gross_daily - 2.00 * cost_daily_1x

    ci_lo, ci_hi = weekly_bootstrap_ci(dates_index, net_125)
    win_rate = float((net_125 > 0).mean() * 100.0)
    std_d = float(np.std(net_125, ddof=1))
    sharpe_ann = (np.mean(net_125) / std_d * np.sqrt(252.0)) if std_d > 0 else 0.0

    # Yearly breakdown
    years = pd.to_datetime(dates_index).year
    yr_lines = []
    pos_years = 0
    uniq_yrs = sorted(years.unique())
    for y in uniq_yrs:
        m = net_125[years == y].mean()
        if m > 0:
            pos_years += 1
        yr_lines.append(f"{y}:{m:+.4f}%")

    print(f"\n=== {name} (N={n} days) ===")
    print(f"  Avg Gross:       {gross_avg:+.5f}% | 1.25x Spread Cost: {cost_125_avg:.5f}%")
    print(f"  Avg Net (1.25x): {np.mean(net_125):+.5f}% | WinRate: {win_rate:.2f}% | Ann Sharpe: {sharpe_ann:+.2f}")
    print(f"  Weekly 95% CI:   [{ci_lo:+.5f}%, {ci_hi:+.5f}%]")
    print(f"  Cost Stress Net: 0.6x(ECN)={np.mean(net_06):+.5f}% | 1.0x={np.mean(net_10):+.5f}% | 1.5x={np.mean(net_15):+.5f}% | 2.0x={np.mean(net_20):+.5f}%")
    print(f"  Years ({pos_years}/{len(uniq_yrs)} pos):  " + " | ".join(yr_lines))
    if mc_p_val is not None:
        print(f"  MC Random-Flip p-value (2000 trials): {mc_p_val:.4f}")

    passed = (np.mean(net_125) > 0) and (ci_lo > 0) and (np.mean(net_20) > 0) and (pos_years > len(uniq_yrs) / 2.0) and (mc_p_val is None or mc_p_val < 0.05)
    print(f"  HALF 1 GATE STATUS: {'PASS' if passed else 'FAIL'}")
    return passed, float(np.mean(net_125))


def main():
    print("=" * 88)
    print("IDEA 23 (k=23): INTRADAY G8 CURRENCY PORTFOLIO & SESSION FLOWS — HALF 1 COST GATE")
    print("RULES_v10 | HALF 1 (2015-01-01 to 2018-11-15) | HALF 2 & POST-2022 UNTOUCHED")
    print("=" * 88)

    session_panels, pair_med_spr = load_half1_sessions()

    # =========================================================================
    # TEST 1A: 8 CURRENCIES x 3 SESSIONS GROSS & NET MATRIX (EQUAL CROSS BASKET)
    # =========================================================================
    print("\n" + "=" * 88)
    print("TEST 1A: G8 INDIVIDUAL CURRENCY BASKET MATRIX (ALL 7 CROSSES PER CURRENCY)")
    print("Positive return = Currency Strengthened | Direction tested = Long (>0) or Short (<0)")
    print("=" * 88)
    print(f"{'Session':<10} {'CCY':<5} {'Days':<6} {'AvgGross%':<12} {'AvgSpr1.25%':<13} {'Net(BestSign)%':<16} {'95% CI (Gross)':<24} {'ClearCost?'}")
    print("-" * 102)

    for sess, sess_desc in [("A", "Asia 02-09"), ("B", "Lon  09-16"), ("C", "NY   16-22")]:
        rets = session_panels[sess]["rets"]
        sprs = session_panels[sess]["sprs"]
        ccy_r, ccy_s = compute_currency_indices(rets, sprs)
        for c in CURRENCIES:
            vals = ccy_r[c].values
            cost_vals = ccy_s[c].values * 1.25
            g_avg = float(vals.mean())
            c_avg = float(cost_vals.mean())
            best_net = abs(g_avg) - c_avg
            ci_lo, ci_hi = weekly_bootstrap_ci(rets.index, vals, n_boot=3000)
            tag = "GROSS>COST" if best_net > 0 else "FAIL"
            sign_lbl = "LONG " if g_avg > 0 else "SHORT"
            print(f"{sess_desc:<10} {c:<5} {len(vals):<6} {g_avg:>+9.5f}%  {c_avg:>10.5f}%   {sign_lbl} {best_net:>+8.5f}%  [{ci_lo:>+8.5f}%, {ci_hi:>+8.5f}%]  {tag}")

    # =========================================================================
    # TEST 1B: PRE-REGISTERED BREEDON & RANALDO PORTFOLIOS (HALF 1)
    # =========================================================================
    print("\n" + "=" * 88)
    print("TEST 1B: PRE-REGISTERED BREEDON & RANALDO PORTFOLIOS (Short Domestic vs Long Foreign)")
    print("=" * 88)

    # Pre-registered Domestic sets:
    # A (Asia): Domestic = {JPY, AUD, NZD}; Foreign = {USD, EUR, GBP, CHF}
    # B (London): Domestic = {EUR, GBP, CHF}; Foreign = {USD, JPY, AUD, NZD, CAD}
    # C (NY): Domestic = {USD, CAD}; Foreign = {EUR, GBP, JPY, CHF, AUD, NZD}
    session_specs = {
        "A": (["USD", "EUR", "GBP", "CHF"], ["JPY", "AUD", "NZD"]),
        "B": (["USD", "JPY", "AUD", "NZD", "CAD"], ["EUR", "GBP", "CHF"]),
        "C": (["EUR", "GBP", "JPY", "CHF", "AUD", "NZD"], ["USD", "CAD"]),
    }

    # Also test USD-Majors / Tight-Spread Sub-Portfolio (median spread <= 0.020%)
    tight_pairs = {p for p, s in pair_med_spr.items() if s <= 0.022}
    print(f"Tight-Spread Pairs (<= 0.022% median spread): {sorted(tight_pairs)}")

    daily_combined_all_g = None
    daily_combined_all_c = None
    daily_combined_tight_g = None
    daily_combined_tight_c = None
    daily_combined_invvol_g = None
    daily_combined_invvol_c = None
    common_all_dates = sorted(set.intersection(*(set(session_panels[s]["rets"].index) for s in ["A", "B", "C"])))

    for sess in ["A", "B", "C"]:
        rets = session_panels[sess]["rets"].loc[common_all_dates]
        sprs = session_panels[sess]["sprs"].loc[common_all_dates]
        vols = session_panels[sess]["vols"].loc[common_all_dates]

        foreign_ccys, dom_ccys = session_specs[sess]
        trade_pairs_all = [PAIR_MAP[(f, d)] for f in foreign_ccys for d in dom_ccys]
        trade_pairs_tight = [tp for tp in trade_pairs_all if tp[0] in tight_pairs]

        # Equal-weight all domestic-vs-foreign crosses
        p_names_all = [tp[0] for tp in trade_pairs_all]
        signs_all = np.array([tp[1] for tp in trade_pairs_all])
        g_all = (rets[p_names_all].values * signs_all).mean(axis=1)
        c_all = sprs[p_names_all].values.mean(axis=1)
        _, _, p_mc_all = random_direction_mc(rets, sprs, trade_pairs_all, float((g_all - 1.25 * c_all).mean()))
        evaluate_basket_portfolio(f"Session {sess} — B&R All Crosses ({len(trade_pairs_all)} pairs)", common_all_dates, g_all, c_all, p_mc_all)

        # Tight-spread crosses only
        p_names_t = [tp[0] for tp in trade_pairs_tight]
        signs_t = np.array([tp[1] for tp in trade_pairs_tight])
        g_t = (rets[p_names_t].values * signs_t).mean(axis=1)
        c_t = sprs[p_names_t].values.mean(axis=1)
        _, _, p_mc_t = random_direction_mc(rets, sprs, trade_pairs_tight, float((g_t - 1.25 * c_t).mean()))
        evaluate_basket_portfolio(f"Session {sess} — B&R Tight-Spread Only ({len(trade_pairs_tight)} pairs)", common_all_dates, g_t, c_t, p_mc_t)

        # Accumulate combined intraday 3-session daily rotation
        daily_combined_all_g = g_all if daily_combined_all_g is None else (daily_combined_all_g + g_all)
        daily_combined_all_c = c_all if daily_combined_all_c is None else (daily_combined_all_c + c_all)
        daily_combined_tight_g = g_t if daily_combined_tight_g is None else (daily_combined_tight_g + g_t)
        daily_combined_tight_c = c_t if daily_combined_tight_c is None else (daily_combined_tight_c + c_t)

        # Inverse-volatility weighted tight-spread portfolio (causal 20d rolling vol)
        valid_vol_mask = vols[p_names_t].notna().all(axis=1).values
        inv_v = 1.0 / vols[p_names_t].values
        w_inv = inv_v / inv_v.sum(axis=1, keepdims=True)
        g_iv = np.sum(w_inv[valid_vol_mask] * rets[p_names_t].values[valid_vol_mask] * signs_t, axis=1)
        c_iv = np.sum(w_inv[valid_vol_mask] * sprs[p_names_t].values[valid_vol_mask], axis=1)
        if daily_combined_invvol_g is None:
            daily_combined_invvol_g = pd.Series(g_iv, index=np.array(common_all_dates)[valid_vol_mask])
            daily_combined_invvol_c = pd.Series(c_iv, index=np.array(common_all_dates)[valid_vol_mask])
        else:
            s_g = pd.Series(g_iv, index=np.array(common_all_dates)[valid_vol_mask])
            s_c = pd.Series(c_iv, index=np.array(common_all_dates)[valid_vol_mask])
            daily_combined_invvol_g = daily_combined_invvol_g.add(s_g, fill_value=np.nan).dropna()
            daily_combined_invvol_c = daily_combined_invvol_c.add(s_c, fill_value=np.nan).dropna()

    evaluate_basket_portfolio("COMBINED 3-SESSION DAILY B&R (All Crosses Summed)", common_all_dates, daily_combined_all_g, daily_combined_all_c)
    evaluate_basket_portfolio("COMBINED 3-SESSION DAILY B&R (Tight-Spread Only Summed)", common_all_dates, daily_combined_tight_g, daily_combined_tight_c)
    evaluate_basket_portfolio("COMBINED 3-SESSION DAILY B&R (Inv-Vol Tight-Spread)", daily_combined_invvol_g.index, daily_combined_invvol_g.values, daily_combined_invvol_c.values)

    # =========================================================================
    # TEST 2: INTRADAY G8 CROSS-SECTIONAL SESSION MOMENTUM BASKET
    # =========================================================================
    print("\n" + "=" * 88)
    print("TEST 2: INTRADAY G8 CROSS-SECTIONAL RANK MOMENTUM (09:00 & 16:00 REBALANCES)")
    print("Rank all 8 currencies on prior session; go Long Strongest vs Short Weakest on next session.")
    print("=" * 88)

    for prev_s, next_s, label in [("A", "B", "Asia->London (09:00->16:00)"), ("B", "C", "London->NY (16:00->22:00)")]:
        rets_prev = session_panels[prev_s]["rets"].loc[common_all_dates]
        sprs_prev = session_panels[prev_s]["sprs"].loc[common_all_dates]
        rets_next = session_panels[next_s]["rets"].loc[common_all_dates]
        sprs_next = session_panels[next_s]["sprs"].loc[common_all_dates]

        ccy_prev, _ = compute_currency_indices(rets_prev, sprs_prev)

        g_top1, c_top1 = [], []
        g_top2, c_top2 = [], []
        g_tight1, c_tight1 = [], []
        valid_dates_t2 = []

        for d in common_all_dates:
            scores = ccy_prev.loc[d].sort_values(ascending=False)
            top1, bot1 = scores.index[0], scores.index[-1]
            top2, bot2 = list(scores.index[:2]), list(scores.index[-2:])

            # Top1 vs Bot1 direct pair
            p1, s1 = PAIR_MAP[(top1, bot1)]
            g_top1.append(s1 * rets_next.loc[d, p1])
            c_top1.append(sprs_next.loc[d, p1])

            # Top2 vs Bot2 (4 direct pairs)
            g2_list, c2_list = [], []
            for tc in top2:
                for bc in bot2:
                    px, sx = PAIR_MAP[(tc, bc)]
                    g2_list.append(sx * rets_next.loc[d, px])
                    c2_list.append(sprs_next.loc[d, px])
            g_top2.append(np.mean(g2_list))
            c_top2.append(np.mean(c2_list))

            # Strongest vs Weakest pair restricted to tight_pairs (rank by score difference)
            best_tight_pair = None
            best_diff = -1e9
            for tp in tight_pairs:
                b, q = tp[:3], tp[3:]
                diff_bq = scores[b] - scores[q]
                if diff_bq > best_diff:
                    best_diff = diff_bq
                    best_tight_pair = (tp, 1.0)
                if -diff_bq > best_diff:
                    best_diff = -diff_bq
                    best_tight_pair = (tp, -1.0)
            p_t, s_t = best_tight_pair
            g_tight1.append(s_t * rets_next.loc[d, p_t])
            c_tight1.append(sprs_next.loc[d, p_t])
            valid_dates_t2.append(d)

        evaluate_basket_portfolio(f"Test 2 Momentum {label} — Top1 vs Bot1", valid_dates_t2, np.array(g_top1), np.array(c_top1))
        evaluate_basket_portfolio(f"Test 2 Momentum {label} — Top2 vs Bot2 (4-pair basket)", valid_dates_t2, np.array(g_top2), np.array(c_top2))
        evaluate_basket_portfolio(f"Test 2 Momentum {label} — Tight-Spread Top vs Bot", valid_dates_t2, np.array(g_tight1), np.array(c_tight1))


if __name__ == "__main__":
    main()
