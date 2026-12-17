"""
Run Quantitative Experiments for CHEME 4090:
1. Empirical Delta vs. Realized Probability-of-Profit (PoP) on Short Puts
2. Shadow Delta & Shadow Greeks (Skew-Adjusted Sensitivity)
3. Daily Option P&L Attribution & Residual Vega Decomposition
Outputs tables and high-resolution figures to claudiu_experiments/figures/ and results/.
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
    compute_shadow_delta,
    compute_shadow_gamma,
    estimate_ladder_skew_slope,
    decompose_residual_vega_pnl,
)

ROOT_DIR = Path(__file__).resolve().parent
RESULTS_DIR = ROOT_DIR / "results"
FIGURES_DIR = ROOT_DIR / "figures"
RESULTS_DIR.mkdir(parents=True, exist_ok=True)
FIGURES_DIR.mkdir(parents=True, exist_ok=True)

# Tickers to analyze
TICKERS = ["SPY", "NVDA", "GS"]


def load_ticker_time_series(ticker: str) -> Dict[str, pd.DataFrame]:
    """Load and clean all ladder snapshots for a given ticker."""
    folders = discover_date_folders()
    chains_by_date = {}
    for folder in folders:
        files = list(folder.glob(f"{ticker}_dte_ladder_*.csv"))
        if not files:
            continue
        try:
            raw = load_raw_ladder(files[0])
            clean = apply_paper_filters(raw)
            if not clean.empty:
                # Use und_session_date if available, else folder name
                session_date = clean["und_session_date"].iloc[0] if "und_session_date" in clean.columns else folder.name.replace("options-", "")
                chains_by_date[str(session_date)] = clean
        except Exception as e:
            continue
    return chains_by_date


# ============================================================================
# EXPERIMENT 1: Delta-as-PoP Heuristic vs. Realized Win Rate
# ============================================================================
def run_experiment_1_pop(ticker_chains: Dict[str, Dict[str, pd.DataFrame]]) -> pd.DataFrame:
    """
    Test whether Black-Scholes Delta predicts true empirical Probability-of-Profit (PoP)
    for short put strategies (PoP_heuristic = 1 - |Delta|).
    """
    print("\n--- Running Experiment 1: Delta vs. Realized PoP ---")
    records = []
    
    # Delta bins to test
    target_deltas = [
        ("16-Delta (OTM 1-sigma)", -0.22, -0.10, 0.16),
        ("30-Delta (Moderate OTM)", -0.38, -0.23, 0.30),
        ("50-Delta (At-the-Money)", -0.58, -0.42, 0.50),
    ]
    
    for ticker, chains in ticker_chains.items():
        all_dates = sorted(chains.keys())
        
        # Build mapping of expiration date -> final underlying price S_T
        expiration_spot_map = {}
        for d, df in chains.items():
            s_close = df["und_close"].iloc[0]
            # If the session date matches an expiration date, record it
            expiration_spot_map[d] = s_close
            
        for d_idx, d_entry in enumerate(all_dates):
            entry_df = chains[d_entry]
            entry_spot = entry_df["und_close"].iloc[0]
            
            # Select put options with DTE in [20, 45]
            puts = entry_df[(entry_df["type"] == "put") & (entry_df["actual_dte"].between(20, 45))].copy()
            if puts.empty:
                continue
                
            for bin_name, d_min, d_max, nominal_delta in target_deltas:
                bin_puts = puts[puts["delta"].between(d_min, d_max)]
                for _, contract in bin_puts.iterrows():
                    strike = contract["strike"]
                    exp_date = str(contract["expiration"])
                    delta_entry = contract["delta"]
                    
                    # Find terminal spot price S_T at expiration
                    s_terminal = None
                    if exp_date in expiration_spot_map:
                        s_terminal = expiration_spot_map[exp_date]
                    else:
                        # Find closest date on or before expiration
                        prior_dates = [d for d in all_dates if d <= exp_date and d > d_entry]
                        if prior_dates:
                            s_terminal = chains[prior_dates[-1]]["und_close"].iloc[0]
                            
                    if s_terminal is not None:
                        # Short put wins if S_T >= Strike (expires worthless)
                        win = 1 if s_terminal >= strike else 0
                        profit_per_share = contract["mid"] - max(0.0, strike - s_terminal)
                        
                        records.append({
                            "ticker": ticker,
                            "entry_date": d_entry,
                            "expiration": exp_date,
                            "strike": strike,
                            "entry_spot": entry_spot,
                            "terminal_spot": s_terminal,
                            "delta_bin": bin_name,
                            "nominal_delta": nominal_delta,
                            "actual_delta": delta_entry,
                            "heuristic_pop": 1.0 - abs(delta_entry),
                            "win": win,
                            "profit_per_share": profit_per_share,
                        })
                        
    df_pop = pd.DataFrame(records)
    if df_pop.empty:
        print("Warning: No matched contracts for Experiment 1.")
        return df_pop
        
    summary = df_pop.groupby(["ticker", "delta_bin"]).agg(
        n_trades=("win", "count"),
        mean_heuristic_pop=("heuristic_pop", "mean"),
        realized_win_rate=("win", "mean"),
        mean_pnl=("profit_per_share", "mean"),
    ).reset_index()
    
    summary["pop_gap_pct_pts"] = (summary["realized_win_rate"] - summary["mean_heuristic_pop"]) * 100.0
    summary["mean_heuristic_pop"] *= 100.0
    summary["realized_win_rate"] *= 100.0
    
    summary.to_csv(RESULTS_DIR / "pop_heuristic_vs_realized.csv", index=False)
    print(summary.to_string(index=False))
    return summary


# ============================================================================
# EXPERIMENT 2: Shadow Delta & Shadow Gamma vs. Standard Greeks
# ============================================================================
def run_experiment_2_shadow_greeks(ticker_chains: Dict[str, Dict[str, pd.DataFrame]]) -> pd.DataFrame:
    """
    Compare standard Black-Scholes Delta with Shadow Delta (Delta_shadow = Delta_BS + Vega * d_sigma/dS)
    across moneyness and sectors.
    """
    print("\n--- Running Experiment 2: Shadow Delta vs. Black-Scholes Delta ---")
    records = []
    
    for ticker, chains in ticker_chains.items():
        all_dates = sorted(chains.keys())
        # Sample snapshots across the period (early, mid, late)
        sample_dates = [all_dates[len(all_dates)//4], all_dates[len(all_dates)//2], all_dates[-len(all_dates)//4]]
        
        for d in sample_dates:
            df = chains[d].copy()
            S = df["und_close"].iloc[0]
            
            # Select roughly 30-DTE slice
            target_slice = df[df["actual_dte"].between(20, 40)].copy()
            if target_slice.empty:
                continue
                
            slopes = estimate_ladder_skew_slope(target_slice, S)
            target_slice["d_sigma_d_S"] = slopes
            
            for _, row in target_slice.iterrows():
                if pd.isna(row["d_sigma_d_S"]):
                    continue
                K = row["strike"]
                tau = row["actual_dte"] / 365.0
                sigma = row["implied_vol"]
                opt_type = row["type"]
                
                # Compute analytical Greeks
                greeks = black_scholes_greeks(S, K, tau, sigma, option_type=opt_type)
                bs_delta = greeks["delta"]
                raw_vega = greeks["raw_vega"]
                bs_vega = greeks["vega"]
                bs_gamma = greeks["gamma"]
                raw_vanna = greeks["raw_vanna"]
                
                # Shadow Greeks (using raw vega so units match delta: dV/dsigma * dsigma/dS)
                shadow_delta = compute_shadow_delta(bs_delta, raw_vega, row["d_sigma_d_S"])
                shadow_gamma = compute_shadow_gamma(bs_gamma, raw_vanna, row["d_sigma_d_S"])
                
                records.append({
                    "ticker": ticker,
                    "date": d,
                    "type": opt_type,
                    "strike": K,
                    "moneyness": row["moneyness"],
                    "dte": row["actual_dte"],
                    "iv": sigma,
                    "bs_delta": bs_delta,
                    "skew_slope_d_sigma_d_S": row["d_sigma_d_S"],
                    "vega": bs_vega,
                    "shadow_delta": shadow_delta,
                    "delta_adjustment": shadow_delta - bs_delta,
                    "bs_gamma": bs_gamma,
                    "shadow_gamma": shadow_gamma,
                })
                
    df_shadow = pd.DataFrame(records)
    df_shadow.to_csv(RESULTS_DIR / "shadow_greeks_comparison.csv", index=False)
    
    # Aggregated summary by moneyness bins
    df_shadow["moneyness_bin"] = pd.cut(df_shadow["moneyness"], bins=[0.8, 0.95, 1.05, 1.20], labels=["OTM Put / ITM Call", "Near-The-Money", "ITM Put / OTM Call"])
    summary = df_shadow.groupby(["ticker", "type", "moneyness_bin"], observed=False).agg(
        mean_bs_delta=("bs_delta", "mean"),
        mean_shadow_delta=("shadow_delta", "mean"),
        mean_delta_adj=("delta_adjustment", "mean"),
        mean_skew_slope=("skew_slope_d_sigma_d_S", "mean"),
    ).reset_index()
    
    summary.to_csv(RESULTS_DIR / "shadow_delta_summary.csv", index=False)
    print(summary.head(15).to_string(index=False))
    return df_shadow


# ============================================================================
# EXPERIMENT 3: Residual Vega PnL Decomposition
# ============================================================================
def run_experiment_3_residual_vega(ticker_chains: Dict[str, Dict[str, pd.DataFrame]]) -> pd.DataFrame:
    """
    Decompose daily option price transitions into Shadow Delta PnL,
    Residual Vega PnL, Gamma PnL, and Theta PnL.
    """
    print("\n--- Running Experiment 3: Daily Residual Vega P&L Decomposition ---")
    transitions = []
    
    for ticker, chains in ticker_chains.items():
        all_dates = sorted(chains.keys())
        for i in range(len(all_dates) - 1):
            d_t = all_dates[i]
            d_t1 = all_dates[i+1]
            
            df_t = chains[d_t].copy()
            df_t1 = chains[d_t1].copy()
            
            S_t = df_t["und_close"].iloc[0]
            S_t1 = df_t1["und_close"].iloc[0]
            
            # Match exact contract symbols
            merged = pd.merge(df_t, df_t1, on="symbol", suffixes=("_t", "_t1"))
            if merged.empty:
                continue
                
            # Filter to liquid contracts with 15-45 DTE
            merged = merged[merged["actual_dte_t"].between(15, 45)]
            if merged.empty:
                continue
                
            # Estimate skew slope on day t
            slopes_t = estimate_ladder_skew_slope(merged[["expiration_t", "type_t", "strike_t", "implied_vol_t"]].rename(
                columns={"expiration_t": "expiration", "type_t": "type", "strike_t": "strike", "implied_vol_t": "implied_vol"}
            ), S_t)
            
            for idx, row in merged.iterrows():
                d_sigma_d_S = slopes_t.loc[idx] if idx in slopes_t.index else 0.0
                if pd.isna(d_sigma_d_S):
                    d_sigma_d_S = 0.0
                    
                K = row["strike_t"]
                tau_t = row["actual_dte_t"] / 365.0
                sigma_t = row["implied_vol_t"]
                sigma_t1 = row["implied_vol_t1"]
                v_t = row["mid_t"]
                v_t1 = row["mid_t1"]
                opt_type = row["type_t"]
                
                greeks = black_scholes_greeks(S_t, K, tau_t, sigma_t, option_type=opt_type)
                
                decomp = decompose_residual_vega_pnl(
                    v_t=v_t,
                    v_t1=v_t1,
                    S_t=S_t,
                    S_t1=S_t1,
                    sigma_t=sigma_t,
                    sigma_t1=sigma_t1,
                    bs_delta=greeks["delta"],
                    bs_vega=greeks["vega"],
                    bs_gamma=greeks["gamma"],
                    bs_theta=greeks["theta"],
                    d_sigma_d_S=d_sigma_d_S,
                    dt_days=1.0
                )
                
                decomp["ticker"] = ticker
                decomp["date_t"] = d_t
                decomp["date_t1"] = d_t1
                decomp["symbol"] = row["symbol"]
                decomp["type"] = opt_type
                decomp["strike"] = K
                decomp["moneyness"] = row["moneyness_t"]
                decomp["dte"] = row["actual_dte_t"]
                transitions.append(decomp)
                
    df_decomp = pd.DataFrame(transitions)
    df_decomp.to_csv(RESULTS_DIR / "residual_vega_pnl_transitions.csv", index=False)
    
    summary = df_decomp.groupby("ticker").agg(
        total_transitions=("actual_pnl", "count"),
        mean_actual_pnl=("actual_pnl", "mean"),
        std_actual_pnl=("actual_pnl", "std"),
        std_pure_delta_pnl=("pure_delta_pnl", "std"),
        std_shadow_delta_pnl=("shadow_delta_pnl", "std"),
        std_residual_vega_pnl=("residual_vega_pnl", "std"),
        corr_spot_to_residual_vol=("d_sigma_residual", lambda x: np.corrcoef(df_decomp.loc[x.index, "dS"], x)[0, 1] if len(x)>5 else np.nan),
    ).reset_index()
    
    summary.to_csv(RESULTS_DIR / "residual_vega_summary.csv", index=False)
    print(summary.to_string(index=False))
    return df_decomp


# ============================================================================
# VISUALIZATIONS FOR PROFESSOR VARNER
# ============================================================================
def generate_figures(df_pop: pd.DataFrame, df_shadow: pd.DataFrame, df_decomp: pd.DataFrame):
    """Generate publication-ready 4-panel visual summary."""
    print("\n--- Generating Publication Figures in claudiu_experiments/figures/ ---")
    fig, axes = plt.subplots(2, 2, figsize=(14, 10))
    plt.subplots_adjust(hspace=0.32, wspace=0.25)
    
    # ----------------------------------------------------
    # Panel A: Delta-as-PoP vs. Realized Win Rate
    # ----------------------------------------------------
    ax = axes[0, 0]
    tickers = ["SPY", "NVDA", "GS"]
    x = np.arange(len(tickers))
    width = 0.22
    
    delta_bins = [
        ("16-Delta (OTM 1-sigma)", "16-Delta", "#2b5c8f"),
        ("30-Delta (Moderate OTM)", "30-Delta", "#d95f02"),
        ("50-Delta (At-the-Money)", "50-Delta", "#7570b3"),
    ]
    
    for i, (b_full, b_label, color) in enumerate(delta_bins):
        sub = df_pop[df_pop["delta_bin"] == b_full].set_index("ticker")
        heurs = [sub.loc[t, "mean_heuristic_pop"] if t in sub.index else 0 for t in tickers]
        reals = [sub.loc[t, "realized_win_rate"] if t in sub.index else 0 for t in tickers]
        
        # Plot realized bars
        ax.bar(x + (i - 1) * width, reals, width, label=f"Realized {b_label}", color=color, alpha=0.85, edgecolor="black")
        # Plot heuristic marker
        for j, (h, r) in enumerate(zip(heurs, reals)):
            ax.plot([x[j] + (i - 1) * width - width*0.4, x[j] + (i - 1) * width + width*0.4], [h, h], color="black", linestyle="--", linewidth=2.0)
            
    ax.set_xticks(x)
    ax.set_xticklabels(tickers, fontsize=11, fontweight="bold")
    ax.set_ylabel("Win Rate / PoP (%)", fontsize=11)
    ax.set_title("Panel A: Theoretical (Dashed) vs. Realized (Bars) PoP on Short Puts", fontsize=12, fontweight="bold")
    ax.grid(True, linestyle=":", alpha=0.6)
    ax.legend(loc="lower left", fontsize=9)
    
    # ----------------------------------------------------
    # Panel B: Black-Scholes Delta vs. Shadow Delta across Moneyness
    # ----------------------------------------------------
    ax = axes[0, 1]
    dates_available = df_shadow["date"].unique()
    target_date = dates_available[len(dates_available)//2] if len(dates_available) > 0 else None
    
    spy_puts = df_shadow[(df_shadow["ticker"] == "SPY") & (df_shadow["type"] == "put") & (df_shadow["date"] == target_date)].sort_values("moneyness")
    nvda_puts = df_shadow[(df_shadow["ticker"] == "NVDA") & (df_shadow["type"] == "put") & (df_shadow["date"] == target_date)].sort_values("moneyness")
    
    if not spy_puts.empty:
        ax.plot(spy_puts["moneyness"], spy_puts["bs_delta"], label="SPY: Black-Scholes Delta (Dashed)", color="#2b5c8f", linestyle="--", linewidth=2.4)
        ax.plot(spy_puts["moneyness"], spy_puts["shadow_delta"], label="SPY: Shadow Delta (Solid)", color="#2b5c8f", linewidth=2.6)
        ax.fill_between(spy_puts["moneyness"], spy_puts["bs_delta"], spy_puts["shadow_delta"], color="#2b5c8f", alpha=0.18, label="SPY Skew Adjustment")
        
    if not nvda_puts.empty:
        ax.plot(nvda_puts["moneyness"], nvda_puts["bs_delta"], label="NVDA: Black-Scholes Delta (Dashed)", color="#d95f02", linestyle="--", linewidth=2.4)
        ax.plot(nvda_puts["moneyness"], nvda_puts["shadow_delta"], label="NVDA: Shadow Delta (Solid)", color="#d95f02", linewidth=2.6)
        ax.fill_between(nvda_puts["moneyness"], nvda_puts["bs_delta"], nvda_puts["shadow_delta"], color="#d95f02", alpha=0.18, label="NVDA Skew Adjustment")
        
    ax.axvline(1.0, color="gray", linestyle=":", alpha=0.8)
    ax.set_xlabel("Moneyness (K / S)", fontsize=11)
    ax.set_ylabel("Put Delta", fontsize=11)
    ax.set_title("Panel B: Shadow Delta (Solid) vs. Standard Delta (Dashed)", fontsize=12, fontweight="bold")
    ax.grid(True, linestyle=":", alpha=0.6)
    ax.legend(loc="lower right", fontsize=8.5)
    
    # ----------------------------------------------------
    # Panel C: Skew Slope Across Assets
    # ----------------------------------------------------
    ax = axes[1, 0]
    for t, col in [("SPY", "#2b5c8f"), ("NVDA", "#d95f02"), ("GS", "#1b9e77")]:
        sub = df_shadow[(df_shadow["ticker"] == t) & (df_shadow["type"] == "put")].sort_values("moneyness")
        if not sub.empty:
            ax.plot(sub["moneyness"], sub["skew_slope_d_sigma_d_S"] * 100.0, label=f"{t} Skew Slope (dσ/dS × 100)", color=col, linewidth=2.0)
            
    ax.set_xlabel("Moneyness (K / S)", fontsize=11)
    ax.set_ylabel("Local Skew Slope (dσ/dS × 100)", fontsize=11)
    ax.set_title("Panel C: Empirical Volatility Skew Sensitivity Across Sectors", fontsize=12, fontweight="bold")
    ax.grid(True, linestyle=":", alpha=0.6)
    ax.legend(loc="upper right", fontsize=9)
    
    # ----------------------------------------------------
    # Panel D: Residual Vega vs. Shadow Delta PnL Distribution
    # ----------------------------------------------------
    ax = axes[1, 1]
    if not df_decomp.empty:
        spy_decomp = df_decomp[df_decomp["ticker"] == "SPY"]
        ax.hist(spy_decomp["shadow_delta_pnl"], bins=40, range=(-3, 3), alpha=0.6, label="Shadow Delta PnL ($)", color="#2b5c8f", edgecolor="black")
        ax.hist(spy_decomp["residual_vega_pnl"], bins=40, range=(-3, 3), alpha=0.6, label="Residual Vega PnL ($)", color="#e7298a", edgecolor="black")
        
    ax.set_xlabel("Daily P&L per Share ($)", fontsize=11)
    ax.set_ylabel("Frequency", fontsize=11)
    ax.set_title("Panel D: P&L Attribution: Shadow Delta vs. Residual Vega (SPY)", fontsize=12, fontweight="bold")
    ax.grid(True, linestyle=":", alpha=0.6)
    ax.legend(loc="upper right", fontsize=9)
    
    plt.tight_layout()
    plot_path = FIGURES_DIR / "professor_briefing_shadow_greeks.png"
    plt.savefig(plot_path, dpi=300)
    plt.close()
    print(f"Saved figure to: {plot_path}")


def main():
    print("=" * 70)
    print("STARTING CHEME 4090 QUANT RESEARCH EXPERIMENTS")
    print("Universe: SPY (Index), NVDA (High-IV), GS (Financials)")
    print("=" * 70)
    
    ticker_chains = {}
    for t in TICKERS:
        print(f"Loading extended ladders for {t}...")
        ticker_chains[t] = load_ticker_time_series(t)
        print(f"  Loaded {len(ticker_chains[t])} dates for {t}")
        
    df_pop = run_experiment_1_pop(ticker_chains)
    df_shadow = run_experiment_2_shadow_greeks(ticker_chains)
    df_decomp = run_experiment_3_residual_vega(ticker_chains)
    
    if not df_pop.empty and not df_shadow.empty:
        generate_figures(df_pop, df_shadow, df_decomp)
        
    print("\nALL EXPERIMENTS COMPLETED SUCCESSFULLY!")


if __name__ == "__main__":
    main()
