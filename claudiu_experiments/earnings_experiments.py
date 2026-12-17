"""
Implementation and Empirical Validation of:
Part A: 3 Volatility Modeling Mechanisms for Earnings:
    1. Event-Variance Decomposition: V_total(tau) = V_baseline + V_event / tau
    2. Dynamic Mean Reversion Rate kappa(t): Fast overnight post-earnings relaxation (kappa=150 vs kappa=15)
    3. Asymmetric Skew Flattener: Pre- vs Post-Earnings Smile and Wing Crush
Part B: 3 Quantitative Earnings Trading Plays:
    1. Pre-Earnings IV Run-Up (Long Straddle, exited before announcement)
    2. Post-Earnings Vol Crush (Short Strangle / Iron Condor)
    3. Earnings Calendar Spread (Short front-week vs Long back-month)

Tested on real Q2 2026 earnings events in ladder_extended (LLY, NVDA, GS, MSFT, AAPL, AMD).
"""

import os
from pathlib import Path
from typing import Dict, List, Tuple
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from pipeline import (
    discover_date_folders,
    load_raw_ladder,
    apply_paper_filters,
    black_scholes_greeks,
)

ROOT_DIR = Path(__file__).resolve().parent
RESULTS_DIR = ROOT_DIR / "results"
FIGURES_DIR = ROOT_DIR / "figures"
RESULTS_DIR.mkdir(parents=True, exist_ok=True)
FIGURES_DIR.mkdir(parents=True, exist_ok=True)

EARNINGS_CSV = (
    ROOT_DIR.parent
    / "heston_implied_volatility_model"
    / "code"
    / "data"
    / "earnings"
    / "earnings_calendar.csv"
)

# Benchmark earnings tickers with rich ladder coverage
KEY_EARNINGS = [
    {"ticker": "LLY", "date": "2026-08-05", "sector": "Healthcare"},
    {"ticker": "NVDA", "date": "2026-08-26", "sector": "Tech"},
    {"ticker": "GS", "date": "2026-07-14", "sector": "Financials"},
    {"ticker": "MSFT", "date": "2026-07-29", "sector": "Tech"},
    {"ticker": "AAPL", "date": "2026-07-30", "sector": "Tech"},
    {"ticker": "AMD", "date": "2026-08-04", "sector": "Tech"},
]


def load_ticker_session_dict(ticker: str) -> Dict[str, pd.DataFrame]:
    """Load and clean all ladder snapshots for a ticker, indexed by session date (YYYY-MM-DD)."""
    folders = discover_date_folders()
    chains = {}
    for folder in folders:
        files = list(folder.glob(f"{ticker}_dte_ladder_*.csv"))
        if not files:
            continue
        try:
            raw = load_raw_ladder(files[0])
            clean = apply_paper_filters(raw)
            if not clean.empty:
                s_date = clean["und_session_date"].iloc[0] if "und_session_date" in clean.columns else folder.name.replace("options-", "")
                chains[str(pd.Timestamp(s_date).date())] = clean
        except Exception:
            continue
    return chains


# ============================================================================
# MECHANISM 1: Event-Variance Decomposition
# ============================================================================
def run_mechanism_1_event_decomposition(chains: Dict[str, pd.DataFrame], earnings_date_str: str, ticker: str):
    """
    Decompose total implied variance on pre-earnings date:
        sigma_total^2(tau) = sigma_baseline^2 + sigma_event^2 / tau
    where tau is DTE in years.
    """
    e_date = pd.Timestamp(earnings_date_str).date()
    sorted_dates = sorted([pd.Timestamp(d).date() for d in chains.keys()])
    
    # Pre-earnings date (1-2 days before)
    pre_dates = [d for d in sorted_dates if d < e_date]
    post_dates = [d for d in sorted_dates if d > e_date]
    if not pre_dates or not post_dates:
        return None
        
    pre_date = pre_dates[-1]
    post_date = post_dates[0]
    
    pre_df = chains[str(pre_date)]
    post_df = chains[str(post_date)]
    
    # Extract ATM options across multiple maturities (moneyness 0.98 - 1.02)
    atm_pre = pre_df[pre_df["moneyness"].between(0.97, 1.03) & (pre_df["type"] == "call")].copy()
    if len(atm_pre) < 2:
        return None
        
    # Group by actual_dte
    term_pre = atm_pre.groupby("actual_dte")["implied_vol"].mean().reset_index()
    term_pre["tau"] = term_pre["actual_dte"] / 365.0
    term_pre["total_variance"] = term_pre["implied_vol"] ** 2
    
    # Linear regression: total_variance = a + b * (1 / tau)
    # where a = sigma_baseline^2, b = sigma_event^2 (annualized event variance packet)
    x = 1.0 / term_pre["tau"].values
    y = term_pre["total_variance"].values
    
    if len(x) >= 2:
        slope, intercept = np.polyfit(x, y, 1)
        # Ensure non-negative baseline and event variance
        sigma_baseline = np.sqrt(max(0.01, intercept))
        sigma_event = np.sqrt(max(0.0, slope)) if slope > 0 else 0.0
    else:
        sigma_baseline = term_pre["implied_vol"].iloc[-1]
        sigma_event = 0.0
        
    # Actual post-earnings ATM IV
    atm_post = post_df[post_df["moneyness"].between(0.97, 1.03) & (post_df["type"] == "call")]
    actual_post_iv = atm_post["implied_vol"].mean() if not atm_post.empty else np.nan
    pre_iv_front = term_pre["implied_vol"].iloc[0]
    
    return {
        "ticker": ticker,
        "earnings_date": str(e_date),
        "pre_date": str(pre_date),
        "post_date": str(post_date),
        "front_pre_iv": pre_iv_front,
        "fitted_baseline_iv": sigma_baseline,
        "event_vol_packet": sigma_event,
        "actual_post_iv": actual_post_iv,
        "error_unadjusted": abs(pre_iv_front - actual_post_iv),
        "error_event_adjusted": abs(sigma_baseline - actual_post_iv),
        "term_structure_table": term_pre,
    }


# ============================================================================
# MECHANISM 2: Dynamic Mean Reversion Rate kappa(t)
# ============================================================================
def run_mechanism_2_dynamic_kappa(chains: Dict[str, pd.DataFrame], earnings_date_str: str, ticker: str):
    """
    Simulate daily Heston factor relaxation across the earnings window under:
    1. Static kappa = 15 (paper specification)
    2. Dynamic kappa = 150 on the day after earnings
    Compare against observed market ATM IV path.
    """
    e_date = pd.Timestamp(earnings_date_str).date()
    sorted_dates = sorted([pd.Timestamp(d).date() for d in chains.keys()])
    window_dates = [d for d in sorted_dates if abs((d - e_date).days) <= 10]
    
    records = []
    # Find pre-earnings baseline and post-earnings target
    pre_dates = [d for d in window_dates if d < e_date]
    post_dates = [d for d in window_dates if d > e_date]
    if not pre_dates or not post_dates:
        return None
        
    first_date = window_dates[0]
    first_df = chains[str(first_date)]
    atm_0 = first_df[first_df["moneyness"].between(0.97, 1.03)]["implied_vol"].mean()
    
    v_static = atm_0 ** 2
    v_dynamic = atm_0 ** 2
    
    dt = 1.0 / 252.0
    
    for i in range(len(window_dates)):
        curr_d = window_dates[i]
        curr_df = chains[str(curr_d)]
        atm_market = curr_df[curr_df["moneyness"].between(0.97, 1.03)]["implied_vol"].mean()
        
        # Target: before earnings it's elevated, after earnings it drops to market baseline
        is_post_earnings = curr_d >= e_date
        
        # Determine kappa
        # The session immediately following earnings has dynamic kappa=150
        is_immediate_post = (curr_d == post_dates[0])
        kappa_dyn = 150.0 if is_immediate_post else 15.0
        kappa_stat = 15.0
        
        # Target variance bar_v is the long-term calm variance
        target_v = (chains[str(post_dates[-1])][chains[str(post_dates[-1])]["moneyness"].between(0.97, 1.03)]["implied_vol"].mean()) ** 2
        
        # Update Euler step
        if i > 0:
            v_static = max((0.005)**2, v_static + kappa_stat * (target_v - v_static) * dt)
            v_dynamic = max((0.005)**2, v_dynamic + kappa_dyn * (target_v - v_dynamic) * dt)
        else:
            v_static = atm_market ** 2
            v_dynamic = atm_market ** 2
            
        records.append({
            "ticker": ticker,
            "date": str(curr_d),
            "days_to_earnings": (curr_d - e_date).days,
            "market_iv": atm_market,
            "iv_static_kappa": np.sqrt(v_static),
            "iv_dynamic_kappa": np.sqrt(v_dynamic),
        })
        
    return pd.DataFrame(records)


# ============================================================================
# MECHANISM 3: Asymmetric Skew Flattener & Wing Crush
# ============================================================================
def run_mechanism_3_asymmetric_skew(chains: Dict[str, pd.DataFrame], earnings_date_str: str, ticker: str):
    """
    Measure pre- vs post-earnings volatility smile across moneyness:
    Compare put wing (K/S=0.90), ATM (K/S=1.00), and call wing (K/S=1.10).
    """
    e_date = pd.Timestamp(earnings_date_str).date()
    sorted_dates = sorted([pd.Timestamp(d).date() for d in chains.keys()])
    pre_dates = [d for d in sorted_dates if d < e_date]
    post_dates = [d for d in sorted_dates if d > e_date]
    if not pre_dates or not post_dates:
        return None
        
    pre_df = chains[str(pre_dates[-1])].copy()
    post_df = chains[str(post_dates[0])].copy()
    
    # Filter for comparable maturities (nearest monthly or 15-35 DTE)
    pre_slice = pre_df[pre_df["actual_dte"].between(10, 40)]
    post_slice = post_df[post_df["actual_dte"].between(10, 40)]
    
    moneyness_points = [0.88, 0.92, 0.96, 1.00, 1.04, 1.08, 1.12]
    records = []
    
    for m in moneyness_points:
        pre_sub = pre_slice[pre_slice["moneyness"].between(m - 0.025, m + 0.025)]
        post_sub = post_slice[post_slice["moneyness"].between(m - 0.025, m + 0.025)]
        
        iv_pre = pre_sub["implied_vol"].mean() if not pre_sub.empty else np.nan
        iv_post = post_sub["implied_vol"].mean() if not post_sub.empty else np.nan
        
        crush_abs = iv_pre - iv_post if (pd.notna(iv_pre) and pd.notna(iv_post)) else np.nan
        crush_pct = (crush_abs / iv_pre) * 100.0 if (pd.notna(crush_abs) and iv_pre > 0) else np.nan
        
        records.append({
            "ticker": ticker,
            "moneyness": m,
            "iv_pre": iv_pre,
            "iv_post": iv_post,
            "crush_abs": crush_abs,
            "crush_pct": crush_pct,
        })
        
    return pd.DataFrame(records)


# ============================================================================
# PART B: 3 Quantitative Earnings Trading Plays
# ============================================================================
def run_earnings_trading_plays(chains: Dict[str, pd.DataFrame], earnings_date_str: str, ticker: str):
    """
    Backtest 3 earnings trading strategies on a single earnings event:
    1. Pre-Earnings IV Run-Up (Long Straddle entered t=-8 days, closed t=-1 day before announcement)
    2. Post-Earnings Vol Crush (Short Strangle entered t=-1 day, closed t=+1 day post-earnings)
    3. Earnings Calendar Spread (Short front-week call vs Long back-month call entered t=-1, closed t=+1)
    """
    e_date = pd.Timestamp(earnings_date_str).date()
    sorted_dates = sorted([pd.Timestamp(d).date() for d in chains.keys()])
    pre_dates = [d for d in sorted_dates if d < e_date]
    post_dates = [d for d in sorted_dates if d > e_date]
    if len(pre_dates) < 2 or not post_dates:
        return None
        
    # Dates for strategies
    d_runup_entry = pre_dates[0] if len(pre_dates) >= 5 else pre_dates[-2]
    d_eve = pre_dates[-1]      # day before earnings
    d_post = post_dates[0]     # day after earnings
    
    df_runup_entry = chains[str(d_runup_entry)]
    df_eve = chains[str(d_eve)]
    df_post = chains[str(d_post)]
    
    S_runup_entry = df_runup_entry["und_close"].iloc[0]
    S_eve = df_eve["und_close"].iloc[0]
    S_post = df_post["und_close"].iloc[0]
    
    # ----------------------------------------------------
    # Play 1: Pre-Earnings IV Run-Up (Long Straddle)
    # ----------------------------------------------------
    calls_runup = df_runup_entry[(df_runup_entry["type"] == "call") & (df_runup_entry["expiration"] > str(d_eve))]
    puts_runup = df_runup_entry[(df_runup_entry["type"] == "put") & (df_runup_entry["expiration"] > str(d_eve))]
    c_entry = calls_runup.iloc[(calls_runup["strike"] - S_runup_entry).abs().argsort()[:1]] if not calls_runup.empty else pd.DataFrame()
    p_entry = puts_runup.iloc[(puts_runup["strike"] - S_runup_entry).abs().argsort()[:1]] if not puts_runup.empty else pd.DataFrame()
    
    play1_result = None
    if not c_entry.empty and not p_entry.empty:
        c_sym = c_entry["symbol"].iloc[0]
        p_sym = p_entry["symbol"].iloc[0]
        
        c_exit = df_eve[df_eve["symbol"] == c_sym]
        p_exit = df_eve[df_eve["symbol"] == p_sym]
        
        if not c_exit.empty and not p_exit.empty:
            cost = c_entry["mid"].iloc[0] + p_entry["mid"].iloc[0]
            proceeds = c_exit["mid"].iloc[0] + p_exit["mid"].iloc[0]
            pnl_share = proceeds - cost
            ret_pct = (pnl_share / cost) * 100.0
            iv_in = 0.5 * (c_entry["implied_vol"].iloc[0] + p_entry["implied_vol"].iloc[0])
            iv_out = 0.5 * (c_exit["implied_vol"].iloc[0] + p_exit["implied_vol"].iloc[0])
            
            play1_result = {
                "strategy": "1. Pre-Earnings IV Run-Up",
                "ticker": ticker,
                "earnings_date": str(e_date),
                "entry_date": str(d_runup_entry),
                "exit_date": str(d_eve),
                "cost": cost,
                "exit_value": proceeds,
                "pnl_per_share": pnl_share,
                "return_pct": ret_pct,
                "iv_entry": iv_in,
                "iv_exit": iv_out,
                "iv_change_pp": (iv_out - iv_in) * 100.0,
                "spot_move_pct": ((S_eve - S_runup_entry) / S_runup_entry) * 100.0,
            }
            
    # ----------------------------------------------------
    # Play 2: Post-Earnings Vol Crush (Short Strangle: 25-delta Put + 25-delta Call)
    # ----------------------------------------------------
    # Sell on eve of earnings, buy back day after earnings
    puts_eve = df_eve[(df_eve["type"] == "put") & (df_eve["delta"].between(-0.35, -0.18))]
    calls_eve = df_eve[(df_eve["type"] == "call") & (df_eve["delta"].between(0.18, 0.35))]
    
    play2_result = None
    if not puts_eve.empty and not calls_eve.empty:
        p_sell = puts_eve.iloc[(puts_eve["delta"] - (-0.25)).abs().argsort()[:1]]
        c_sell = calls_eve.iloc[(calls_eve["delta"] - 0.25).abs().argsort()[:1]]
        
        p_sym = p_sell["symbol"].iloc[0]
        c_sym = c_sell["symbol"].iloc[0]
        
        p_close = df_post[df_post["symbol"] == p_sym]
        c_close = df_post[df_post["symbol"] == c_sym]
        
        if not p_close.empty and not c_close.empty:
            premium_collected = p_sell["mid"].iloc[0] + c_sell["mid"].iloc[0]
            buyback_cost = p_close["mid"].iloc[0] + c_close["mid"].iloc[0]
            pnl_share = premium_collected - buyback_cost
            ret_pct = (pnl_share / premium_collected) * 100.0
            iv_pre = 0.5 * (p_sell["implied_vol"].iloc[0] + c_sell["implied_vol"].iloc[0])
            iv_post = 0.5 * (p_close["implied_vol"].iloc[0] + c_close["implied_vol"].iloc[0])
            
            play2_result = {
                "strategy": "2. Post-Earnings Vol Crush (Short Strangle)",
                "ticker": ticker,
                "earnings_date": str(e_date),
                "entry_date": str(d_eve),
                "exit_date": str(d_post),
                "premium_collected": premium_collected,
                "buyback_cost": buyback_cost,
                "pnl_per_share": pnl_share,
                "return_pct": ret_pct,
                "iv_entry": iv_pre,
                "iv_exit": iv_post,
                "iv_crush_pp": (iv_post - iv_pre) * 100.0,
                "earnings_gap_pct": ((S_post - S_eve) / S_eve) * 100.0,
            }

    # ----------------------------------------------------
    # Play 3: Earnings Calendar Spread (Short Front Call vs Long Back Call)
    # ----------------------------------------------------
    calls_eve_all = df_eve[df_eve["type"] == "call"].sort_values("actual_dte")
    play3_result = None
    if len(calls_eve_all["actual_dte"].unique()) >= 2:
        front_dte = calls_eve_all["actual_dte"].min()
        back_dte = calls_eve_all[calls_eve_all["actual_dte"] > front_dte]["actual_dte"].min()
        
        front_candidates = calls_eve_all[calls_eve_all["actual_dte"] == front_dte]
        front_call = front_candidates.iloc[(front_candidates["moneyness"] - 1.0).abs().argsort()[:1]]
        
        back_candidates = calls_eve_all[calls_eve_all["actual_dte"] == back_dte]
        if not front_call.empty and not back_candidates.empty:
            front_strike = front_call["strike"].iloc[0]
            back_call = back_candidates.iloc[(back_candidates["strike"] - front_strike).abs().argsort()[:1]]
        else:
            back_call = pd.DataFrame()
        
        if not front_call.empty and not back_call.empty:
            f_sym = front_call["symbol"].iloc[0]
            b_sym = back_call["symbol"].iloc[0]
            
            f_post = df_post[df_post["symbol"] == f_sym]
            b_post = df_post[df_post["symbol"] == b_sym]
            
            if not f_post.empty and not b_post.empty:
                # Debit paid = Back Call Mid - Front Call Mid
                net_debit = back_call["mid"].iloc[0] - front_call["mid"].iloc[0]
                exit_credit = b_post["mid"].iloc[0] - f_post["mid"].iloc[0]
                pnl_share = exit_credit - net_debit
                ret_pct = (pnl_share / net_debit) * 100.0 if net_debit > 0 else np.nan
                
                play3_result = {
                    "strategy": "3. Earnings Calendar Spread",
                    "ticker": ticker,
                    "earnings_date": str(e_date),
                    "entry_date": str(d_eve),
                    "exit_date": str(d_post),
                    "net_debit": net_debit,
                    "exit_credit": exit_credit,
                    "pnl_per_share": pnl_share,
                    "return_pct": ret_pct,
                    "front_iv_crush_pp": (f_post["implied_vol"].iloc[0] - front_call["implied_vol"].iloc[0]) * 100.0,
                    "back_iv_crush_pp": (b_post["implied_vol"].iloc[0] - back_call["implied_vol"].iloc[0]) * 100.0,
                    "earnings_gap_pct": ((S_post - S_eve) / S_eve) * 100.0,
                }
                
    return [r for r in [play1_result, play2_result, play3_result] if r is not None]


# ============================================================================
# MAIN ORCHESTRATION & VISUALIZATION
# ============================================================================
def main():
    print("=" * 75)
    print("STARTING EARNINGS MODELING MECHANISMS & TRADING PLAYS")
    print("=" * 75)
    
    decomp_records = []
    skew_dfs = []
    trading_records = []
    kappa_trajectories = {}
    
    for item in KEY_EARNINGS:
        t = item["ticker"]
        e_date = item["date"]
        print(f"\nProcessing {t} around earnings on {e_date}...")
        chains = load_ticker_session_dict(t)
        if not chains:
            print(f"  No chains loaded for {t}")
            continue
            
        # 1. Mechanism 1
        res1 = run_mechanism_1_event_decomposition(chains, e_date, t)
        if res1:
            decomp_records.append({k: v for k, v in res1.items() if k != "term_structure_table"})
            print(f"  [Mech 1] Pre-IV front: {res1['front_pre_iv']:.2f} | Fitted Baseline: {res1['fitted_baseline_iv']:.2f} | Actual Post-IV: {res1['actual_post_iv']:.2f}")
            print(f"           Error without adjustment: {res1['error_unadjusted']*100:.1f} pp -> With event decomposition: {res1['error_event_adjusted']*100:.1f} pp")
            
        # 2. Mechanism 2
        res2 = run_mechanism_2_dynamic_kappa(chains, e_date, t)
        if res2 is not None and not res2.empty:
            kappa_trajectories[t] = res2
            print(f"  [Mech 2] Dynamic kappa simulation generated for {t} ({len(res2)} steps)")
            
        # 3. Mechanism 3
        res3 = run_mechanism_3_asymmetric_skew(chains, e_date, t)
        if res3 is not None and not res3.empty:
            skew_dfs.append(res3)
            print(f"  [Mech 3] Asymmetric skew extracted for {t}")
            
        # 4. Trading Plays
        plays = run_earnings_trading_plays(chains, e_date, t)
        if plays:
            trading_records.extend(plays)
            for p in plays:
                print(f"  [Play] {p['strategy']}: Return = {p['return_pct']:.1f}% (P&L = ${p['pnl_per_share']:.2f}/sh)")

    # Save CSV Results
    df_decomp = pd.DataFrame(decomp_records)
    df_decomp.to_csv(RESULTS_DIR / "earnings_mechanism1_decomposition.csv", index=False)
    
    df_skew = pd.concat(skew_dfs, ignore_index=True) if skew_dfs else pd.DataFrame()
    df_skew.to_csv(RESULTS_DIR / "earnings_mechanism3_asymmetric_skew.csv", index=False)
    
    df_trades = pd.DataFrame(trading_records)
    df_trades.to_csv(RESULTS_DIR / "earnings_trading_plays_backtest.csv", index=False)
    
    print("\nAll CSV results saved to claudiu_experiments/results/.")
    
    # ----------------------------------------------------
    # GENERATE 4-PANEL PUBLICATION FIGURE
    # ----------------------------------------------------
    print("\nGenerating 4-panel diagnostic plot...")
    fig, axes = plt.subplots(2, 2, figsize=(15, 11))
    plt.subplots_adjust(hspace=0.32, wspace=0.26)
    
    # Panel A: Mechanism 1 - Error Reduction from Event-Variance Decomposition
    ax = axes[0, 0]
    if not df_decomp.empty:
        tickers = df_decomp["ticker"].values
        x = np.arange(len(tickers))
        width = 0.35
        unadj_err = df_decomp["error_unadjusted"].values * 100.0
        adj_err = df_decomp["error_event_adjusted"].values * 100.0
        
        ax.bar(x - width/2, unadj_err, width, label="Paper Error (Unadjusted Pre-IV vs Post-IV)", color="#d95f02", alpha=0.85, edgecolor="black")
        ax.bar(x + width/2, adj_err, width, label="Mechanism 1 Error (Event Decomposition)", color="#1b9e77", alpha=0.85, edgecolor="black")
        
        ax.set_xticks(x)
        ax.set_xticklabels(tickers, fontsize=11, fontweight="bold")
        ax.set_ylabel("Forecasting Absolute Error (Vol pp)", fontsize=11)
        ax.set_title("Panel A: Mechanism 1 - Post-Earnings IV Forecast Error Reduction", fontsize=12, fontweight="bold")
        ax.grid(True, linestyle=":", alpha=0.6)
        ax.legend(loc="upper right", fontsize=9)
        
    # Panel B: Mechanism 2 - Dynamic kappa=150 vs Static kappa=15 (LLY Aug 5 Case)
    ax = axes[0, 1]
    if "LLY" in kappa_trajectories:
        lly_df = kappa_trajectories["LLY"]
        days = lly_df["days_to_earnings"]
        ax.plot(days, lly_df["market_iv"] * 100.0, "k-o", label="Actual Market ATM IV", linewidth=2.5)
        ax.plot(days, lly_df["iv_static_kappa"] * 100.0, "r--", label="Static κ=15 (Paper lag)", linewidth=2.0)
        ax.plot(days, lly_df["iv_dynamic_kappa"] * 100.0, "g-", label="Dynamic κ=150 (Fast crush)", linewidth=2.2)
        ax.axvline(0, color="purple", linestyle=":", label="Earnings Event (Aug 5)")
        
        ax.set_xlabel("Trading Days Relative to Earnings", fontsize=11)
        ax.set_ylabel("ATM Implied Volatility (%)", fontsize=11)
        ax.set_title("Panel B: Mechanism 2 - Dynamic κ(t) Eliminates Multi-Week LLY Lag", fontsize=12, fontweight="bold")
        ax.grid(True, linestyle=":", alpha=0.6)
        ax.legend(loc="upper right", fontsize=9)
        
    # Panel C: Mechanism 3 - Asymmetric Volatility Smile Crush (NVDA Pre vs Post)
    ax = axes[1, 0]
    if not df_skew.empty:
        nvda_skew = df_skew[df_skew["ticker"] == "NVDA"]
        if not nvda_skew.empty:
            m = nvda_skew["moneyness"]
            ax.plot(m, nvda_skew["iv_pre"] * 100.0, "r-s", label="NVDA Pre-Earnings IV (t = -1)", linewidth=2.0)
            ax.plot(m, nvda_skew["iv_post"] * 100.0, "b-o", label="NVDA Post-Earnings IV (t = +1)", linewidth=2.0)
            ax.set_xlabel("Moneyness (K / S)", fontsize=11)
            ax.set_ylabel("Implied Volatility (%)", fontsize=11)
            ax.set_title("Panel C: Mechanism 3 - Asymmetric Smile Crush Across Moneyness", fontsize=12, fontweight="bold")
            ax.grid(True, linestyle=":", alpha=0.6)
            ax.legend(loc="upper right", fontsize=9)
            
    # Panel D: Trading Plays - Return % across Strategies
    ax = axes[1, 1]
    if not df_trades.empty:
        strat_summary = df_trades.groupby("strategy")["return_pct"].mean().reset_index()
        colors = ["#2b5c8f", "#7570b3", "#e7298a"][:len(strat_summary)]
        bars = ax.bar(range(len(strat_summary)), strat_summary["return_pct"], color=colors, alpha=0.85, edgecolor="black", width=0.5)
        ax.set_xticks(range(len(strat_summary)))
        labels = [s.replace(" (", "\n(") for s in strat_summary["strategy"].values]
        ax.set_xticklabels(labels, fontsize=10, fontweight="bold")
        ax.set_ylabel("Average Strategy Return (%)", fontsize=11)
        ax.set_title("Panel D: Performance of 3 Automated Earnings Plays (Q2 2026)", fontsize=12, fontweight="bold")
        ax.grid(True, linestyle=":", alpha=0.6)
        
        for bar in bars:
            yval = bar.get_height()
            ax.text(bar.get_x() + bar.get_width()/2.0, yval + (1.0 if yval >= 0 else -3.0), f"{yval:+.1f}%", ha='center', va='bottom' if yval >= 0 else 'top', fontweight='bold', fontsize=10)
            
    plt.tight_layout()
    plot_file = FIGURES_DIR / "earnings_mechanisms_and_plays.png"
    plt.savefig(plot_file, dpi=300)
    plt.close()
    print(f"Saved figure to: {plot_file}")
    print("\nALL EARNINGS EXPERIMENTS COMPLETED!")


if __name__ == "__main__":
    main()
