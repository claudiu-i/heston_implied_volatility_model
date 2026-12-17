"""
Data Ingestion, Filtering, and Quantitative Greeks Pipeline for Options Ladders.
Designed for research in CHEME 4090 (Cornell University / Varner Lab).
Reads directly from heston_implied_volatility_model/code/data/ladder_extended/.
"""

import os
import glob
from pathlib import Path
from typing import Dict, List, Optional, Tuple
import numpy as np
import pandas as pd
from scipy.stats import norm

# Path to the extended ladder corpus
DATA_DIR = Path(__file__).resolve().parent.parent / "heston_implied_volatility_model" / "code" / "data" / "ladder_extended"

# Risk-free rate assumed in the Varner lab paper
RISK_FREE_RATE = 0.0425


def discover_date_folders() -> List[Path]:
    """Find and chronologically sort all snapshot date folders in ladder_extended."""
    folders = sorted(DATA_DIR.glob("options-*"))
    return [f for f in folders if f.is_dir()]


def load_raw_ladder(filepath: Path) -> pd.DataFrame:
    """Load a single option ladder CSV file."""
    if not filepath.exists():
        raise FileNotFoundError(f"File not found: {filepath}")
    return pd.read_csv(filepath)


def apply_paper_filters(df: pd.DataFrame) -> pd.DataFrame:
    """
    Apply standard data hygiene filters as defined in the Varner lab paper
    (methods.tex: lines 33-43):
    1. Positive bids, ask >= bid, positive bid and ask sizes
    2. Meaningful implied vol: 0.01 < IV < 2.0 (1% to 200%)
    3. Moneyness range: 0.8 <= K / S <= 1.2
    4. Positive calendar DTE: actual_dte > 0
    5. Positive underlying price and strike
    """
    clean = df.copy()
    
    # Calculate moneyness if not present
    if "moneyness" not in clean.columns and "und_close" in clean.columns and "strike" in clean.columns:
        clean["moneyness"] = clean["strike"] / clean["und_close"]
    
    # Core validity mask
    mask = (
        (clean["strike"] > 0) &
        (clean["und_close"] > 0) &
        (clean["bid"] > 0) &
        (clean["ask"] >= clean["bid"]) &
        (clean["bid_size"] > 0) &
        (clean["ask_size"] > 0) &
        (clean["actual_dte"] > 0) &
        clean["implied_vol"].notna() &
        (clean["implied_vol"] > 0.01) &
        (clean["implied_vol"] < 2.00) &
        clean["moneyness"].between(0.80, 1.20)
    )
    
    filtered = clean[mask].copy()
    # Add mid price if missing
    if "mid" not in filtered.columns or filtered["mid"].isna().any():
        filtered["mid"] = 0.5 * (filtered["bid"] + filtered["ask"])
        
    return filtered


def black_scholes_greeks(
    S: float,
    K: float,
    tau: float,
    sigma: float,
    r: float = RISK_FREE_RATE,
    option_type: str = "call"
) -> Dict[str, float]:
    """
    Calculate Black-Scholes price and analytical Greeks.
    tau: time to maturity in years (DTE / 365)
    sigma: annual implied volatility
    """
    if tau <= 0 or sigma <= 0 or S <= 0 or K <= 0:
        return {"price": np.nan, "delta": np.nan, "gamma": np.nan, "vega": np.nan, "theta": np.nan, "vanna": np.nan}
    
    sqrt_tau = np.sqrt(tau)
    d1 = (np.log(S / K) + (r + 0.5 * sigma**2) * tau) / (sigma * sqrt_tau)
    d2 = d1 - sigma * sqrt_tau
    
    pdf_d1 = norm.pdf(d1)
    cdf_d1 = norm.cdf(d1)
    cdf_d2 = norm.cdf(d2)
    
    gamma = pdf_d1 / (S * sigma * sqrt_tau)
    vega = S * sqrt_tau * pdf_d1  # per 100% vol
    vanna = -pdf_d1 * d2 / sigma
    
    if option_type.lower() == "call":
        price = S * cdf_d1 - K * np.exp(-r * tau) * cdf_d2
        delta = cdf_d1
        theta = (- (S * pdf_d1 * sigma) / (2 * sqrt_tau) - r * K * np.exp(-r * tau) * cdf_d2) / 365.0
    else:
        price = K * np.exp(-r * tau) * norm.cdf(-d2) - S * norm.cdf(-d1)
        delta = cdf_d1 - 1.0  # -norm.cdf(-d1)
        theta = (- (S * pdf_d1 * sigma) / (2 * sqrt_tau) + r * K * np.exp(-r * tau) * norm.cdf(-d2)) / 365.0
        
    return {
        "price": price,
        "delta": delta,
        "gamma": gamma,
        "raw_vega": vega,              # dV / d_sigma (where sigma is decimal, matching d_sigma/dS)
        "vega": vega / 100.0,          # normalized per 1 vol percentage point (trading screen)
        "theta": theta,                # per calendar day
        "raw_vanna": vanna,            # dDelta / d_sigma
        "vanna": vanna / 100.0,
    }


def compute_shadow_delta(
    bs_delta: float,
    bs_vega: float,
    d_sigma_d_S: float
) -> float:
    """
    Shadow Delta (Total / Skew-Adjusted Delta):
        Delta_shadow = dV / dS = dV/dS|_sigma + (dV/dsigma) * (d_sigma / dS)
                     = Delta_BS + Vega * (d_sigma / dS)
    
    Note: bs_vega is per 1 unit of vol (e.g. 0.01 or 1.0) and d_sigma_d_S is in matching units.
    """
    return bs_delta + bs_vega * d_sigma_d_S


def compute_shadow_gamma(
    bs_gamma: float,
    bs_vanna: float,
    d_sigma_d_S: float
) -> float:
    """
    Shadow Gamma (Total Gamma to first order in skew slope):
        Gamma_shadow = d^2V / dS^2 approx Gamma_BS + 2 * Vanna * (d_sigma / dS)
    """
    return bs_gamma + 2.0 * bs_vanna * d_sigma_d_S


def estimate_ladder_skew_slope(chain_df: pd.DataFrame, S: float) -> pd.Series:
    """
    Estimate local smile skew slope d(sigma)/dS for each strike across the option chain.
    On a fixed maturity slice:
      m = K / S  =>  dm/dS = -K / S^2
      d(sigma)/dS = d(sigma)/dm * dm/dS = - (K / S^2) * d(sigma)/dm
    Using numerical finite differences across adjacent strikes.
    """
    slopes = pd.Series(index=chain_df.index, dtype=float)
    
    # Group by expiration and option type to compute smooth cross-strike derivatives
    for (exp, opt_type), group in chain_df.groupby(["expiration", "type"]):
        if len(group) < 3:
            continue
        sorted_grp = group.sort_values("strike")
        strikes = sorted_grp["strike"].values
        ivs = sorted_grp["implied_vol"].values
        moneyness = strikes / S
        
        # Central differences for d_sigma / d_m
        d_m = np.gradient(moneyness)
        d_iv = np.gradient(ivs)
        
        # Avoid division by zero
        valid_idx = np.abs(d_m) > 1e-6
        d_iv_d_m = np.zeros_like(d_iv)
        d_iv_d_m[valid_idx] = d_iv[valid_idx] / d_m[valid_idx]
        
        # d_sigma / d_S = - (moneyness / S) * d_iv / d_m
        d_sigma_d_S = - (strikes / (S**2)) * d_iv_d_m
        
        slopes.loc[sorted_grp.index] = d_sigma_d_S
        
    return slopes


def decompose_residual_vega_pnl(
    v_t: float,
    v_t1: float,
    S_t: float,
    S_t1: float,
    sigma_t: float,
    sigma_t1: float,
    bs_delta: float,
    bs_vega: float,
    bs_gamma: float,
    bs_theta: float,
    d_sigma_d_S: float,
    dt_days: float = 1.0
) -> Dict[str, float]:
    """
    Decompose daily option PnL (v_t1 - v_t) into:
    1. Shadow Delta PnL: (Delta_BS + Vega * (d_sigma/dS)) * Delta_S
       - Pure Delta PnL: Delta_BS * Delta_S
       - Skew Slide PnL: Vega * (d_sigma/dS) * Delta_S
    2. Residual Vega PnL: Vega * (Delta_sigma - (d_sigma/dS) * Delta_S)
       (isolates pure volatility shift independent of spot move)
    3. Gamma PnL: 0.5 * Gamma * (Delta_S)^2
    4. Theta PnL: Theta * dt_days
    5. Higher-Order / Unexplained PnL
    """
    dS = S_t1 - S_t
    d_sigma = sigma_t1 - sigma_t
    actual_pnl = v_t1 - v_t
    
    # Expected vol change due to underlying move sliding along skew
    expected_d_sigma = d_sigma_d_S * dS
    residual_d_sigma = d_sigma - expected_d_sigma
    
    # PnL components
    pure_delta_pnl = bs_delta * dS
    skew_slide_pnl = bs_vega * expected_d_sigma
    shadow_delta_pnl = pure_delta_pnl + skew_slide_pnl
    
    residual_vega_pnl = bs_vega * residual_d_sigma
    gamma_pnl = 0.5 * bs_gamma * (dS**2)
    theta_pnl = bs_theta * dt_days
    
    modeled_pnl = shadow_delta_pnl + residual_vega_pnl + gamma_pnl + theta_pnl
    unexplained_pnl = actual_pnl - modeled_pnl
    
    return {
        "actual_pnl": actual_pnl,
        "pure_delta_pnl": pure_delta_pnl,
        "skew_slide_pnl": skew_slide_pnl,
        "shadow_delta_pnl": shadow_delta_pnl,
        "residual_vega_pnl": residual_vega_pnl,
        "gamma_pnl": gamma_pnl,
        "theta_pnl": theta_pnl,
        "modeled_pnl": modeled_pnl,
        "unexplained_pnl": unexplained_pnl,
        "dS": dS,
        "d_sigma_actual": d_sigma,
        "d_sigma_expected": expected_d_sigma,
        "d_sigma_residual": residual_d_sigma,
    }
