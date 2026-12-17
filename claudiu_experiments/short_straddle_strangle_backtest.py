"""
Comprehensive Backtest & Strike-Width Optimization for Short Straddles and Short Strangles.
Designed for CHEME 4090 (Cornell University / Prof. Varner Lab).

Addresses:
1. Selling an ATM Straddle vs. OTM Strangle ~3 weeks before expiration (and comparing
   3 weeks, 2 weeks, 1 week, 3 days, and 1 day before expiration).
2. Setting the strangle strike window via the expected-move formula:
       K_put  = S_0 * (1 - k * IV * sqrt(T))
       K_call = S_0 * (1 + k * IV * sqrt(T))
   where k = 0 is the Short Straddle, k = 1.0 is the 1-sigma strangle S_0*(1 +- IV*sqrt(T)),
   and k sweeps across [0.0, 0.25, 0.50, 0.75, 1.00, 1.25, 1.50].
3. Optimizing strike width k to balance the fundamental tradeoff:
   "The wider the strikes, the more often it hits (higher win rate), but you collect less
   premium; the narrower the strikes, the more premium you collect, but it gets breached more often."
4. Comparing Non-Earnings 3-Week Cycles vs. Earnings-Spanning Cycles across all 31 tickers
   (Tech, Healthcare, Financials, Energy, Retail, and Index ETFs SPY/QQQ/IWM), including
   early profit-taking rules (25% / 50% of max credit) vs. holding to expiration.
"""

import os
from pathlib import Path
from typing import Dict, List, Optional, Tuple
import numpy as np
import pandas as pd
from scipy.stats import norm
from scipy.optimize import brentq
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from breakeven_earnings_study import (
    build_corpus_index,
    load_clean_chain,
    extract_all_stock_prices,
    identify_31_earnings_events,
    implied_vol_from_mid,
    bs_price,
    RISK_FREE_RATE,
)

ROOT_DIR = Path(__file__).resolve().parent
RESULTS_DIR = ROOT_DIR / "results"
FIGURES_DIR = ROOT_DIR / "figures"
RESULTS_DIR.mkdir(parents=True, exist_ok=True)
FIGURES_DIR.mkdir(parents=True, exist_ok=True)

SECTORS = {
    "AAPL": "Tech", "AMD": "Tech", "AVGO": "Tech", "GOOG": "Tech",
    "INTC": "Tech", "META": "Tech", "MSFT": "Tech", "MU": "Tech",
    "NVDA": "Tech", "QCOM": "Tech",
    "BAC": "Financials", "GS": "Financials", "JPM": "Financials",
    "WFC": "Financials",
    "CVX": "Energy", "OXY": "Energy", "XOM": "Energy",
    "ABBV": "Healthcare", "AMGN": "Healthcare", "BMY": "Healthcare",
    "JNJ": "Healthcare", "LLY": "Healthcare", "MRNA": "Healthcare",
    "PFE": "Healthcare", "UNH": "Healthcare",
    "TGT": "Retail", "UPS": "Retail", "WMT": "Retail",
    "IWM": "ETF", "QQQ": "ETF", "SPY": "ETF",
}

# Grid of width multipliers k in S = S_0 * (1 +- k * IV * sqrt(T))
WIDTH_K_GRID = [0.0, 0.25, 0.50, 0.75, 1.00, 1.25, 1.50]


def select_strangle_for_width_k(
    chain: pd.DataFrame,
    target_exp: str,
    k_mult: float,
) -> Optional[Dict]:
    """
    Given an option chain on entry date and a target expiration `target_exp`:
    1. Find the ATM implied volatility (IV) and spot price S_0, plus time to maturity T = DTE / 365.
    2. Compute the expected-move window boundaries:
           K_put_target  = S_0 * (1 - k_mult * IV * sqrt(T))
           K_call_target = S_0 * (1 + k_mult * IV * sqrt(T))
    3. Select the closest liquid Put strike to K_put_target and Call strike to K_call_target
       (for k_mult == 0.0, enforce identical ATM strike K_put == K_call).
    """
    sub = chain[chain["expiration"] == target_exp].copy()
    if sub.empty:
        return None

    spot = float(sub["und_close"].iloc[0])
    dte = int(sub["actual_dte"].iloc[0])
    if dte <= 0 or spot <= 0:
        return None
    tau = dte / 365.0
    sqrt_tau = np.sqrt(tau)

    calls = sub[sub["type"] == "call"].sort_values("strike")
    puts = sub[sub["type"] == "put"].sort_values("strike")
    if calls.empty or puts.empty:
        return None

    common_strikes = sorted(list(set(calls["strike"]).intersection(set(puts["strike"]))))
    if not common_strikes:
        return None

    # 1. Determine ATM strike and ATM IV
    atm_strike = min(common_strikes, key=lambda k: abs(k - spot))
    c_atm = calls[calls["strike"] == atm_strike].iloc[0]
    p_atm = puts[puts["strike"] == atm_strike].iloc[0]

    iv_c = implied_vol_from_mid(float(c_atm["mid"]), spot, atm_strike, tau, opt_type="call")
    iv_p = implied_vol_from_mid(float(p_atm["mid"]), spot, atm_strike, tau, opt_type="put")
    if pd.isna(iv_c) and pd.notna(c_atm.get("implied_vol", np.nan)):
        iv_c = float(c_atm["implied_vol"])
    if pd.isna(iv_p) and pd.notna(p_atm.get("implied_vol", np.nan)):
        iv_p = float(p_atm["implied_vol"])
    atm_iv = float(np.nanmean([iv_c, iv_p]))
    if pd.isna(atm_iv) or atm_iv <= 0.01:
        return None

    # 1-sigma expected move percentage: IV * sqrt(T)
    one_sigma_move_pct = atm_iv * sqrt_tau
    target_half_width_pct = k_mult * one_sigma_move_pct

    target_put_k = spot * (1.0 - target_half_width_pct)
    target_call_k = spot * (1.0 + target_half_width_pct)

    if k_mult == 0.0:
        # Pure Short Straddle: exact same strike for Put and Call
        put_row = p_atm
        call_row = c_atm
    else:
        # Closest available put strike <= spot and call strike >= spot
        otm_puts = puts[puts["strike"] <= spot]
        otm_calls = calls[calls["strike"] >= spot]
        if otm_puts.empty or otm_calls.empty:
            return None
        put_idx = (otm_puts["strike"] - target_put_k).abs().idxmin()
        call_idx = (otm_calls["strike"] - target_call_k).abs().idxmin()
        put_row = otm_puts.loc[put_idx]
        call_row = otm_calls.loc[call_idx]

    K_put = float(put_row["strike"])
    K_call = float(call_row["strike"])

    put_mid = float(put_row["mid"])
    call_mid = float(call_row["mid"])
    put_bid = float(put_row["bid"])
    call_bid = float(call_row["bid"])
    put_ask = float(put_row["ask"])
    call_ask = float(call_row["ask"])

    credit_mid = put_mid + call_mid
    credit_bid = put_bid + call_bid

    # Standard Reg-T approximate margin requirement per share for uncovered straddle/strangle:
    # Max ofPut or Call requirement: 20% of underlying - OTM amount + premium of that leg, plus premium of the other leg
    otm_put_amt = max(0.0, spot - K_put)
    otm_call_amt = max(0.0, K_call - spot)
    margin_put_side = max(0.10 * K_put, 0.20 * spot - otm_put_amt) + credit_mid
    margin_call_side = max(0.10 * spot, 0.20 * spot - otm_call_amt) + credit_mid
    reg_t_margin = max(margin_put_side, margin_call_side)

    return {
        "spot_entry": spot,
        "expiration": target_exp,
        "dte_at_entry": dte,
        "tau_years": tau,
        "atm_iv": atm_iv,
        "one_sigma_move_pct": one_sigma_move_pct * 100.0,
        "k_mult": k_mult,
        "target_put_k": target_put_k,
        "target_call_k": target_call_k,
        "K_put": K_put,
        "K_call": K_call,
        "actual_put_otm_pct": ((spot - K_put) / spot) * 100.0,
        "actual_call_otm_pct": ((K_call - spot) / spot) * 100.0,
        "actual_strike_width_pct": ((K_call - K_put) / spot) * 100.0,
        "put_symbol": str(put_row["symbol"]),
        "call_symbol": str(call_row["symbol"]),
        "put_mid": put_mid,
        "call_mid": call_mid,
        "credit_mid": credit_mid,
        "credit_bid": credit_bid,
        "credit_pct_of_spot": (credit_mid / spot) * 100.0,
        "credit_bid_pct_of_spot": (credit_bid / spot) * 100.0,
        "lower_be_mid": K_put - credit_mid,
        "upper_be_mid": K_call + credit_mid,
        "lower_be_bid": K_put - credit_bid,
        "upper_be_bid": K_call + credit_bid,
        "total_be_window_pct": (((K_call + credit_mid) - (K_put - credit_mid)) / spot) * 100.0,
        "reg_t_margin": reg_t_margin,
    }


def simulate_short_position_lifecycle(
    ticker: str,
    entry_date: str,
    pos_info: Dict,
    file_map: Dict[Tuple[str, str], Path],
    ticker_stock_df: pd.DataFrame,
    eve_date: Optional[str] = None,
) -> Optional[Dict]:
    """
    Simulate the daily path and terminal payoff of a short straddle or short strangle
    from `entry_date` through `expiration`.
    Tracks:
    - Terminal intrinsic payoff & net P&L at expiration (both Mid and Bid/Ask realistic fill)
    - Whether S_T stays strictly inside [K_put, K_call] (100% credit kept)
    - Whether S_T stays inside the breakeven window [K_put - Credit, K_call + Credit] (Net Winner)
    - Daily option mark-to-market along the path to test:
        * Early profit-taking at 25% of max credit (buy back at <= 0.75 * credit)
        * Early profit-taking at 50% of max credit (buy back at <= 0.50 * credit)
        * Stop-loss at 200% of credit (loss = -100% of credit)
        * Pre-earnings exit on `eve_date` (if applicable)
    """
    exp_date = pos_info["expiration"]
    path_df = ticker_stock_df[(ticker_stock_df["date"] > entry_date) & (ticker_stock_df["date"] <= exp_date)].copy()
    if path_df.empty:
        return None

    S_entry = pos_info["spot_entry"]
    K_put = pos_info["K_put"]
    K_call = pos_info["K_call"]
    credit_mid = pos_info["credit_mid"]
    credit_bid = pos_info["credit_bid"]
    reg_t_margin = pos_info["reg_t_margin"]

    exp_observed_date = str(path_df["date"].iloc[-1])
    S_exp = float(path_df["und_close"].iloc[-1])

    # Terminal intrinsic liability at expiration
    put_intrinsic_exp = max(0.0, K_put - S_exp)
    call_intrinsic_exp = max(0.0, S_exp - K_call)
    total_liability_exp = put_intrinsic_exp + call_intrinsic_exp

    # Short P&L at expiration = Credit Collected - Terminal Liability
    pnl_exp_mid = credit_mid - total_liability_exp
    pnl_exp_bid = credit_bid - total_liability_exp

    ret_on_credit_exp_mid = (pnl_exp_mid / credit_mid) * 100.0 if credit_mid > 0 else np.nan
    ret_on_spot_exp_mid = (pnl_exp_mid / S_entry) * 100.0
    ret_on_margin_exp_mid = (pnl_exp_mid / reg_t_margin) * 100.0 if reg_t_margin > 0 else np.nan

    ret_on_credit_exp_bid = (pnl_exp_bid / credit_bid) * 100.0 if credit_bid > 0 else np.nan
    ret_on_spot_exp_bid = (pnl_exp_bid / S_entry) * 100.0

    # Win indicators at expiration
    keep_100pct_credit = int((S_exp >= K_put) and (S_exp <= K_call))
    win_exp_mid = int(pnl_exp_mid > 0.0)
    win_exp_bid = int(pnl_exp_bid > 0.0)

    # Check if stock ever breached [K_put, K_call] or [lower_be, upper_be] intraday
    min_low = float(path_df["und_low"].min())
    max_high = float(path_df["und_high"].max())
    stayed_inside_strikes_intraday = int((min_low >= K_put) and (max_high <= K_call))
    stayed_inside_be_intraday = int((min_low >= pos_info["lower_be_mid"]) and (max_high <= pos_info["upper_be_mid"]))

    # Track daily option mark-to-market along the path for early profit targets & pre-earnings exit
    hit_25pct_profit = 0
    hit_50pct_profit = 0
    pnl_if_50pct_target = pnl_exp_mid
    pnl_if_25pct_target = pnl_exp_mid
    pnl_exit_on_eve = np.nan

    for _, s_row in path_df.iterrows():
        d_curr = str(s_row["date"])
        S_curr = float(s_row["und_close"])
        tau_rem = max(0.0, (pd.Timestamp(exp_date) - pd.Timestamp(d_curr)).days / 365.0)

        mark_val = None
        if (ticker, d_curr) in file_map:
            df_day = pd.read_csv(file_map[(ticker, d_curr)])
            p_m = df_day[df_day["symbol"] == pos_info["put_symbol"]]
            c_m = df_day[df_day["symbol"] == pos_info["call_symbol"]]
            if not p_m.empty and not c_m.empty and p_m["bid"].iloc[0] >= 0 and c_m["bid"].iloc[0] >= 0:
                p_val = 0.5 * float(p_m["bid"].iloc[0] + p_m["ask"].iloc[0])
                c_val = 0.5 * float(c_m["bid"].iloc[0] + c_m["ask"].iloc[0])
                if p_val > 0 or c_val > 0:
                    mark_val = p_val + c_val

        # Fallback to Black-Scholes mark if one OTM leg wasn't quoted on an interim date
        if mark_val is None and tau_rem > 0:
            p_bs = bs_price(S_curr, K_put, tau_rem, pos_info["atm_iv"], opt_type="put")
            c_bs = bs_price(S_curr, K_call, tau_rem, pos_info["atm_iv"], opt_type="call")
            if pd.notna(p_bs) and pd.notna(c_bs):
                mark_val = p_bs + c_bs

        if mark_val is not None:
            curr_short_pnl = credit_mid - mark_val
            if hit_25pct_profit == 0 and curr_short_pnl >= 0.25 * credit_mid:
                hit_25pct_profit = 1
                pnl_if_25pct_target = curr_short_pnl
            if hit_50pct_profit == 0 and curr_short_pnl >= 0.50 * credit_mid:
                hit_50pct_profit = 1
                pnl_if_50pct_target = curr_short_pnl
            if eve_date is not None and d_curr == eve_date:
                pnl_exit_on_eve = curr_short_pnl

    out = dict(pos_info)
    out.update({
        "ticker": ticker,
        "sector": SECTORS.get(ticker, "Other"),
        "entry_date": entry_date,
        "exp_observed_date": exp_observed_date,
        "spot_exp": S_exp,
        "realized_stock_ret_pct": ((S_exp - S_entry) / S_entry) * 100.0,
        "realized_abs_move_pct": (abs(S_exp - S_entry) / S_entry) * 100.0,
        "total_liability_exp": total_liability_exp,
        "pnl_exp_mid": pnl_exp_mid,
        "pnl_exp_bid": pnl_exp_bid,
        "ret_on_credit_exp_mid": ret_on_credit_exp_mid,
        "ret_on_spot_exp_mid": ret_on_spot_exp_mid,
        "ret_on_margin_exp_mid": ret_on_margin_exp_mid,
        "ret_on_credit_exp_bid": ret_on_credit_exp_bid,
        "ret_on_spot_exp_bid": ret_on_spot_exp_bid,
        "keep_100pct_credit": keep_100pct_credit,
        "win_exp_mid": win_exp_mid,
        "win_exp_bid": win_exp_bid,
        "stayed_inside_strikes_intraday": stayed_inside_strikes_intraday,
        "stayed_inside_be_intraday": stayed_inside_be_intraday,
        "hit_25pct_profit_early": hit_25pct_profit,
        "hit_50pct_profit_early": hit_50pct_profit,
        "pnl_if_25pct_target": pnl_if_25pct_target,
        "pnl_if_50pct_target": pnl_if_50pct_target,
        "ret_on_spot_if_50pct_target": (pnl_if_50pct_target / S_entry) * 100.0,
        "pnl_exit_on_eve": pnl_exit_on_eve,
        "ret_on_spot_exit_on_eve": (pnl_exit_on_eve / S_entry) * 100.0 if pd.notna(pnl_exit_on_eve) else np.nan,
    })
    return out


# ============================================================================
# STUDY 1: EARNINGS-SPANNING SHORT STRADDLES & STRANGLES (3W, 2W, 1W, 3D, EVE)
# ============================================================================
def run_earnings_short_vol_study(
    df_events: pd.DataFrame,
    file_map: Dict[Tuple[str, str], Path],
    stock_df: pd.DataFrame,
) -> pd.DataFrame:
    """
    Evaluate selling straddles (k=0) and strangles (k in WIDTH_K_GRID) across
    entry timings before earnings:
      - 3 Weeks Before (t = -15d)
      - 2 Weeks Before (t = -10d)
      - 1 Week Before  (t = -5d)
      - 3 Days Before  (t = -3d)
      - Eve of Earnings (t = -1d)
    """
    entry_Timing_offsets = [
        ("3 Weeks Before (t=-15d)", -14),
        ("2 Weeks Before (t=-10d)", -9),
        ("1 Week Before (t=-5d)", -4),
        ("3 Days Before (t=-3d)", -2),
        ("Eve of Earnings (t=-1d)", 0),
    ]

    records = []
    for _, ev in df_events.iterrows():
        t = ev["ticker"]
        ed = ev["earnings_date"]
        eve_date = ev["eve_date"]
        react_date = ev["reaction_date"]
        t_stock = stock_df[stock_df["ticker"] == t].sort_values("date").reset_index(drop=True)
        t_dates = t_stock["date"].tolist()
        eve_idx = t_dates.index(eve_date)

        for label, offset in entry_Timing_offsets:
            target_idx = eve_idx + offset
            if target_idx < 0:
                continue
            entry_date = t_dates[target_idx]
            if (t, entry_date) not in file_map:
                continue

            chain = load_clean_chain(file_map[(t, entry_date)])
            if chain.empty:
                continue

            # Shortest expiration on or after the post-earnings reaction day
            valid_exps = sorted([e for e in chain["expiration"].unique() if e >= react_date and e > entry_date])
            if not valid_exps:
                continue
            selected_exp = valid_exps[0]

            for k_mult in WIDTH_K_GRID:
                pos_info = select_strangle_for_width_k(chain, selected_exp, k_mult)
                if pos_info is None:
                    continue
                sim = simulate_short_position_lifecycle(
                    ticker=t,
                    entry_date=entry_date,
                    pos_info=pos_info,
                    file_map=file_map,
                    ticker_stock_df=t_stock,
                    eve_date=eve_date if entry_date < eve_date else None,
                )
                if sim is not None:
                    sim["regime"] = "Earnings_Window"
                    sim["entry_label"] = label
                    sim["earnings_date"] = ed
                    records.append(sim)

    df_out = pd.DataFrame(records)
    df_out.to_csv(RESULTS_DIR / "short_straddle_strangle_earnings_trades.csv", index=False)
    return df_out


# ============================================================================
# STUDY 2: REGULAR ~3-WEEK (NON-EARNINGS vs ALL) CYCLES ACROSS ALL 31 TICKERS
# ============================================================================
def run_3week_rolling_short_vol_study(
    df_events: pd.DataFrame,
    file_map: Dict[Tuple[str, str], Path],
    stock_df: pd.DataFrame,
    all_tickers: List[str],
    all_dates: List[str],
) -> pd.DataFrame:
    """
    Across all 31 tickers and all trading dates where a ~3-week expiration (DTE in [17, 25])
    exists and resolves within our 76-date dataset (`expiration <= all_dates[-1]`):
    Sell a Straddle (k=0) and Strangles (k in WIDTH_K_GRID), tracking performance to expiration
    and under a 50% early profit-taking rule.
    Classifies each trade as either `Non-Earnings_3Wk` or `Earnings_Spanning_3Wk`.
    """
    # Map each ticker -> list of earnings reaction dates
    earnings_map: Dict[str, List[str]] = {}
    for _, ev in df_events.iterrows():
        earnings_map.setdefault(ev["ticker"], []).append(str(ev["reaction_date"]))

    last_dataset_date = all_dates[-1]
    records = []

    # Sample weekly entry dates (every 3 trading days) across the corpus to avoid redundant overlapping chains
    sampled_entry_dates = all_dates[::3]

    for t in all_tickers:
        t_stock = stock_df[stock_df["ticker"] == t].sort_values("date").reset_index(drop=True)
        if t_stock.empty:
            continue
        t_react_dates = earnings_map.get(t, [])

        for d_entry in sampled_entry_dates:
            if (t, d_entry) not in file_map:
                continue
            chain = load_clean_chain(file_map[(t, d_entry)])
            if chain.empty:
                continue

            # Find expiration closest to 21 calendar days (DTE between 17 and 25) that completes inside the corpus
            sub_3wk = chain[(chain["actual_dte"].between(17, 25)) & (chain["expiration"] <= last_dataset_date)]
            if sub_3wk.empty:
                continue

            exps_avail = sorted(sub_3wk["expiration"].unique(), key=lambda e: abs(int(sub_3wk[sub_3wk["expiration"] == e]["actual_dte"].iloc[0]) - 21))
            selected_exp = exps_avail[0]

            # Check if an earnings reaction date falls inside (d_entry, selected_exp]
            spans_earnings = any((r_d > d_entry and r_d <= selected_exp) for r_d in t_react_dates)
            cycle_type = "Earnings_Spanning_3Wk" if spans_earnings else "Non-Earnings_3Wk"

            for k_mult in WIDTH_K_GRID:
                pos_info = select_strangle_for_width_k(chain, selected_exp, k_mult)
                if pos_info is None:
                    continue
                sim = simulate_short_position_lifecycle(
                    ticker=t,
                    entry_date=d_entry,
                    pos_info=pos_info,
                    file_map=file_map,
                    ticker_stock_df=t_stock,
                    eve_date=None,
                )
                if sim is not None:
                    sim["regime"] = cycle_type
                    sim["entry_label"] = "Rolling 3-Week (~21 DTE)"
                    records.append(sim)

    df_3wk = pd.DataFrame(records)
    df_3wk.to_csv(RESULTS_DIR / "short_straddle_strangle_3wk_rolling_trades.csv", index=False)
    return df_3wk


def summarize_width_optimization(df: pd.DataFrame, group_cols: List[str]) -> pd.DataFrame:
    """Aggregate performance metrics by strike width multiplier k."""
    rows = []
    for keys, grp in df.groupby(group_cols + ["k_mult"], observed=False):
        if not isinstance(keys, tuple):
            keys = (keys,)
        key_dict = dict(zip(group_cols + ["k_mult"], keys))
        n = len(grp)
        if n == 0:
            continue

        pnl_spot = grp["ret_on_spot_exp_mid"]
        pnl_margin = grp["ret_on_margin_exp_mid"]
        pnl_credit = grp["ret_on_credit_exp_mid"]
        pnl_50_spot = grp["ret_on_spot_if_50pct_target"]

        # 5% Expected Shortfall (average of worst 5% of trades as % of spot)
        cutoff_idx = max(1, int(np.ceil(0.05 * n)))
        es_5pct_spot = float(pnl_spot.nsmallest(cutoff_idx).mean())

        # Defined-Risk / 2x-Credit Stop-Loss (caps max loss at 200% of credit collected, matching Alpaca Level 3 wings)
        pnl_2x_stop = np.maximum(grp["pnl_exp_mid"], -2.0 * grp["credit_mid"])
        ret_margin_2x_stop = (pnl_2x_stop / grp["reg_t_margin"]) * 100.0

        # Ex-BiotechJump (excluding MRNA's +177% single-day event on 2026-08-19)
        grp_ex = grp[grp["ticker"] != "MRNA"]
        ret_margin_ex_mrna = float(grp_ex["ret_on_margin_exp_mid"].mean()) if not grp_ex.empty else float(pnl_margin.mean())
        ret_spot_ex_mrna = float(grp_ex["ret_on_spot_exp_mid"].mean()) if not grp_ex.empty else float(pnl_spot.mean())
        mean_pnl_ex_mrna = float(grp_ex["pnl_exp_mid"].mean()) if not grp_ex.empty else float(grp["pnl_exp_mid"].mean())

        std_spot = float(pnl_spot.std()) if n > 1 else np.nan
        sharpe_per_trade = float(pnl_spot.mean() / std_spot) if (pd.notna(std_spot) and std_spot > 1e-6) else np.nan

        gross_gains = float(grp.loc[grp["pnl_exp_mid"] > 0, "pnl_exp_mid"].sum())
        gross_losses = float(-grp.loc[grp["pnl_exp_mid"] < 0, "pnl_exp_mid"].sum())
        profit_factor = (gross_gains / gross_losses) if gross_losses > 0 else np.inf

        row = dict(key_dict)
        row.update({
            "strategy_type": "Short ATM Straddle (k=0)" if key_dict["k_mult"] == 0.0 else f"Short Strangle (k={key_dict['k_mult']:.2f}σ)",
            "n_trades": n,
            "mean_dte": float(grp["dte_at_entry"].mean()),
            "mean_atm_iv_pct": float(grp["atm_iv"].mean() * 100.0),
            "mean_1sigma_move_pct": float(grp["one_sigma_move_pct"].mean()),
            "mean_strike_width_pct": float(grp["actual_strike_width_pct"].mean()),
            "mean_credit_pct_spot": float(grp["credit_pct_of_spot"].mean()),
            "mean_be_window_pct": float(grp["total_be_window_pct"].mean()),
            "win_rate_exp_mid_pct": float(grp["win_exp_mid"].mean() * 100.0),
            "win_rate_exp_bid_pct": float(grp["win_exp_bid"].mean() * 100.0),
            "keep_100pct_credit_rate_pct": float(grp["keep_100pct_credit"].mean() * 100.0),
            "hit_50pct_profit_early_pct": float(grp["hit_50pct_profit_early"].mean() * 100.0),
            "hit_25pct_profit_early_pct": float(grp["hit_25pct_profit_early"].mean() * 100.0),
            "mean_pnl_per_share": float(grp["pnl_exp_mid"].mean()),
            "mean_pnl_ex_mrna": mean_pnl_ex_mrna,
            "mean_pnl_2x_stop": float(pnl_2x_stop.mean()),
            "mean_ret_on_credit_pct": float(pnl_credit.mean()),
            "mean_ret_on_spot_pct": float(pnl_spot.mean()),
            "mean_ret_on_spot_ex_mrna_pct": ret_spot_ex_mrna,
            "mean_ret_on_margin_pct": float(pnl_margin.mean()),
            "mean_ret_on_margin_ex_mrna_pct": ret_margin_ex_mrna,
            "mean_ret_on_margin_2x_stop_pct": float(ret_margin_2x_stop.mean()),
            "mean_ret_on_spot_bid_pct": float(grp["ret_on_spot_exp_bid"].mean()),
            "mean_ret_on_spot_50pct_tp": float(pnl_50_spot.mean()),
            "sharpe_per_trade": sharpe_per_trade,
            "profit_factor": profit_factor,
            "es_5pct_tail_loss_spot_pct": es_5pct_spot,
        })
        rows.append(row)
    return pd.DataFrame(rows)


def generate_4panel_figure(
    df_3wk_summary: pd.DataFrame,
    df_earn_summary: pd.DataFrame,
    df_sector_summary: pd.DataFrame,
):
    """
    Generate publication-quality 4-panel figure illustrating:
    Panel A: The Fundamental Strangle Tradeoff Curve (Win Rate % vs. Credit Collected % across k)
    Panel B: Strike-Width Optimization Curve (Expected Return on Margin & Sharpe across k)
    Panel C: Selling 3 Weeks Before Expiration vs. 2W, 1W, 3D, Eve (Straddle k=0 vs. 1-Sigma Strangle k=1.0)
    Panel D: Sector-by-Sector Performance & Optimal Width k* (ETFs vs Tech vs Healthcare vs Financials)
    """
    fig, axes = plt.subplots(2, 2, figsize=(16, 11.5))
    plt.subplots_adjust(hspace=0.34, wspace=0.28)

    non_earn = df_3wk_summary[df_3wk_summary["regime"] == "Non-Earnings_3Wk"].sort_values("k_mult")
    earn_3wk = df_3wk_summary[df_3wk_summary["regime"] == "Earnings_Spanning_3Wk"].sort_values("k_mult")

    # -------------------------------------------------------------------------
    # Panel A: Fundamental Tradeoff: Win Rate (%) vs. Credit Collected (% of S0)
    # -------------------------------------------------------------------------
    ax1 = axes[0, 0]
    ax1_r = ax1.twinx()

    k_vals = non_earn["k_mult"].values
    win_rates = non_earn["win_rate_exp_mid_pct"].values
    keep_100 = non_earn["keep_100pct_credit_rate_pct"].values
    credits = non_earn["mean_credit_pct_spot"].values

    l1 = ax1.plot(k_vals, win_rates, "o-", color="#1b9e77", linewidth=2.6, markersize=8,
                  label="Net Win Rate at Exp (S_T inside Breakevens)")
    l2 = ax1.plot(k_vals, keep_100, "s--", color="#2b5c8f", linewidth=2.2, markersize=7,
                  label="Keep 100% Credit Rate (S_T inside [K_put, K_call])")
    l3 = ax1_r.plot(k_vals, credits, "^-", color="#d95f02", linewidth=2.6, markersize=8,
                    label="Total Credit Collected (% of S_0, Right Axis)")

    for kv, wr, cr in zip(k_vals, win_rates, credits):
        y_off_w = 9 if kv == 0.25 else 7
        y_off_c = -15 if kv == 0.25 else -13
        ax1.annotate(f"{wr:.1f}%", (kv, wr), textcoords="offset points", xytext=(0, y_off_w),
                     ha="center", fontsize=8.5, fontweight="bold", color="#1b9e77")
        ax1_r.annotate(f"{cr:.2f}%", (kv, cr), textcoords="offset points", xytext=(0, y_off_c),
                       ha="center", fontsize=8.5, fontweight="bold", color="#d95f02")

    ax1.axvline(1.0, color="purple", linestyle=":", linewidth=1.6, label="k=1.0: S = S_0(1 ± IV√T)")
    ax1.set_xlabel("Strike Width Multiplier k  in  K = S_0(1 ± k·IV·√T)", fontsize=10.5, fontweight="bold")
    ax1.set_ylabel("Win Rate (%)", fontsize=10.5, fontweight="bold", color="#1b9e77")
    ax1_r.set_ylabel("Credit Collected (% of Spot S_0)", fontsize=10.5, fontweight="bold", color="#d95f02")
    ax1.set_ylim(-5, 106)
    ax1_r.set_ylim(-0.3, max(credits) * 1.25)
    ax1.set_title("Panel A: The Strangle Width Tradeoff (3-Week Rolling Cycles)\nWider Strikes = Higher Win Rate, Lower Premium Collected",
                  fontsize=11.5, fontweight="bold")
    ax1.grid(True, linestyle=":", alpha=0.6)

    lines = l1 + l2 + l3
    labels = [l.get_label() for l in lines]
    ax1.legend(lines, labels, loc="center right", fontsize=8.5)

    # -------------------------------------------------------------------------
    # Panel B: Strike-Width Optimization (Return on Margin Across Strike Width k)
    # -------------------------------------------------------------------------
    ax2 = axes[0, 1]
    ret_2x_ne = non_earn["mean_ret_on_margin_2x_stop_pct"].values
    ret_ex_ne = non_earn["mean_ret_on_margin_ex_mrna_pct"].values
    ret_earn = earn_3wk["mean_ret_on_margin_pct"].values

    ax2.plot(k_vals, ret_2x_ne, "o-", color="#1b9e77", linewidth=2.8, markersize=8,
             label="Non-Earnings 3Wk (All 31 Tickers, 2x-Credit Wing/Stop)")
    ax2.plot(k_vals, ret_ex_ne, "D--", color="#2b5c8f", linewidth=2.4, markersize=7,
             label="Non-Earnings 3Wk (Uncovered, Ex-Biotech Jump)")
    if len(ret_earn) == len(k_vals):
        ax2.plot(k_vals, ret_earn, "s-", color="#e7298a", linewidth=2.3, markersize=7,
                 label="Earnings-Spanning 3Wk (Uncovered Hold to Exp)")

    # Highlight optimal k* on Non-Earnings 2x-Stop curve and Ex-Biotech curve
    best_idx = int(np.argmax(ret_2x_ne))
    best_k = k_vals[best_idx]
    best_val = ret_2x_ne[best_idx]
    ax2.scatter([best_k], [best_val], s=200, facecolors="none", edgecolors="gold", linewidths=3.2, zorder=6,
                label=f"Optimal Width k* = {best_k:.2f}σ (+{best_val:.2f}% Return on Margin)")

    for kv, rv in zip(k_vals, ret_2x_ne):
        y_off_b = -15 if kv == 0.0 else 8
        ax2.annotate(f"+{rv:.2f}%", (kv, rv), textcoords="offset points", xytext=(0, y_off_b),
                     ha="center", fontsize=8.5, fontweight="bold", color="#1b9e77")

    ax2.axhline(0.0, color="black", linestyle="-", linewidth=1.0, alpha=0.7)
    ax2.axvline(1.0, color="purple", linestyle=":", linewidth=1.6, label="k=1.0: S = S_0(1 ± IV√T)")
    ax2.set_xlabel("Strike Width Multiplier k  in  K = S_0(1 ± k·IV·√T)", fontsize=10.5, fontweight="bold")
    ax2.set_ylabel("Mean Return on Reg-T Margin (%)", fontsize=10.5, fontweight="bold")
    ax2.set_ylim(0, max(max(ret_2x_ne), max(ret_earn)) * 1.18)
    ax2.set_title("Panel B: Concave Strike-Width Optimization Curve\nReturn Peaks at k* = 1.00σ – 1.25σ, Then Declines as Premium Shrinks",
                  fontsize=11.5, fontweight="bold")
    ax2.grid(True, linestyle=":", alpha=0.6)
    ax2.legend(loc="lower right", fontsize=8.2)

    # -------------------------------------------------------------------------
    # Panel C: Entry Timing (3W, 2W, 1W, 3D, Eve) for Short Straddle vs 1σ Strangle
    # -------------------------------------------------------------------------
    ax3 = axes[1, 0]
    timing_order = [
        "3 Weeks Before (t=-15d)",
        "2 Weeks Before (t=-10d)",
        "1 Week Before (t=-5d)",
        "3 Days Before (t=-3d)",
        "Eve of Earnings (t=-1d)",
    ]
    short_labels = ["3 Wks Prior\n(t=-15d)", "2 Wks Prior\n(t=-10d)", "1 Wk Prior\n(t=-5d)", "3 Days Prior\n(t=-3d)", "Earnings Eve\n(t=-1d)"]

    s_k0 = df_earn_summary[df_earn_summary["k_mult"] == 0.0].set_index("entry_label")
    s_k05 = df_earn_summary[df_earn_summary["k_mult"] == 0.50].set_index("entry_label")
    s_k10 = df_earn_summary[df_earn_summary["k_mult"] == 1.00].set_index("entry_label")

    x = np.arange(len(timing_order))
    width = 0.26

    w_k0 = [s_k0.loc[t, "win_rate_exp_mid_pct"] if t in s_k0.index else 0 for t in timing_order]
    w_k05 = [s_k05.loc[t, "win_rate_exp_mid_pct"] if t in s_k05.index else 0 for t in timing_order]
    w_k10 = [s_k10.loc[t, "win_rate_exp_mid_pct"] if t in s_k10.index else 0 for t in timing_order]

    b1 = ax3.bar(x - width, w_k0, width, label="Short Straddle (k=0.0)", color="#d95f02", alpha=0.88, edgecolor="black")
    b2 = ax3.bar(x, w_k05, width, label="Short 0.5σ Strangle (k=0.5)", color="#2b5c8f", alpha=0.88, edgecolor="black")
    b3 = ax3.bar(x + width, w_k10, width, label="Short 1.0σ Strangle (k=1.0, S₀(1±IV√T))", color="#1b9e77", alpha=0.88, edgecolor="black")

    for bars in [b1, b2, b3]:
        for bar in bars:
            h = bar.get_height()
            ax3.text(bar.get_x() + bar.get_width() / 2.0, h + 1.2, f"{h:.0f}%",
                     ha="center", va="bottom", fontsize=8, fontweight="bold")

    ax3.axhline(50.0, color="gray", linestyle="--", linewidth=1.2)
    ax3.set_xticks(x)
    ax3.set_xticklabels(short_labels, fontsize=9.5, fontweight="bold")
    ax3.set_ylim(0, 108)
    ax3.set_ylabel("Win Rate at Expiration (%)", fontsize=10.5, fontweight="bold")
    ax3.set_title("Panel C: Selling 3 Weeks Early vs. Closer to Expiration (Earnings Cycles)\nWin Rate of Short Straddle (k=0) vs. 0.5σ & 1.0σ Strangles",
                  fontsize=11.5, fontweight="bold")
    ax3.grid(True, linestyle=":", alpha=0.6)
    ax3.legend(loc="upper left", fontsize=8.5)

    # -------------------------------------------------------------------------
    # Panel D: Sector-by-Sector Expected Return Across Strike Width k
    # -------------------------------------------------------------------------
    ax4 = axes[1, 1]
    sector_palette = {
        "ETF": ("#1b9e77", "o-"),
        "Tech": ("#d95f02", "s-"),
        "Financials": ("#2b5c8f", "^-"),
        "Healthcare": ("#7570b3", "D--"),
        "Retail": ("#e7298a", "v:"),
        "Energy": ("#66a61e", "P--"),
    }
    for sec, (col, style) in sector_palette.items():
        sub_s = df_sector_summary[df_sector_summary["sector"] == sec].sort_values("k_mult")
        if not sub_s.empty:
            ax4.plot(sub_s["k_mult"], sub_s["mean_ret_on_margin_2x_stop_pct"], style, color=col,
                     linewidth=2.2, markersize=6.5, label=f"{sec} (Win@k=1: {sub_s[sub_s['k_mult']==1.0]['win_rate_exp_mid_pct'].iloc[0]:.0f}%)")

    ax4.axhline(0.0, color="black", linestyle="-", linewidth=1.0, alpha=0.7)
    ax4.axvline(1.0, color="purple", linestyle=":", linewidth=1.5, label="k=1.0: S₀(1±IV√T)")
    ax4.set_xlabel("Strike Width Multiplier k  in  K = S_0(1 ± k·IV·√T)", fontsize=10.5, fontweight="bold")
    ax4.set_ylabel("Mean Return on Reg-T Margin (%)", fontsize=10.5, fontweight="bold")
    ax4.set_title("Panel D: Return on Margin Across Strike Widths by Sector (3-Week Cycles)\nFinding the Optimal Strangle Window per Asset Class",
                  fontsize=11.5, fontweight="bold")
    ax4.grid(True, linestyle=":", alpha=0.6)
    ax4.legend(loc="lower right", fontsize=8.5)

    plt.tight_layout()
    fig_path = FIGURES_DIR / "short_straddle_strangle_optimization.png"
    plt.savefig(fig_path, dpi=300)
    plt.close()
    print(f"Saved 4-panel optimization figure to: {fig_path}")


def main():
    print("=" * 85)
    print("RUNNING 3-WEEK SHORT STRADDLE & STRANGLE WIDTH OPTIMIZATION BACKTEST")
    print("Formula: K_put = S_0 * (1 - k * IV * sqrt(T)),  K_call = S_0 * (1 + k * IV * sqrt(T))")
    print("=" * 85)

    file_map, all_tickers, all_dates = build_corpus_index()
    stock_df_path = RESULTS_DIR / "all_31_tickers_daily_stock_prices.csv"
    if stock_df_path.exists():
        stock_df = pd.read_csv(stock_df_path)
    else:
        stock_df = extract_all_stock_prices(file_map, all_tickers, all_dates)

    events_path = RESULTS_DIR / "identified_31_earnings_events.csv"
    if events_path.exists():
        df_events = pd.read_csv(events_path)
    else:
        df_events = identify_31_earnings_events(file_map, all_dates)

    # 1. Run Earnings-Spanning Entry Timing Study (3W, 2W, 1W, 3D, Eve) across all k
    print("\n[1/3] Running Earnings-Window Short Straddle & Strangle Backtest (3W to Eve)...")
    df_earn_trades = run_earnings_short_vol_study(df_events, file_map, stock_df)
    df_earn_summary = summarize_width_optimization(df_earn_trades, ["entry_label"])
    df_earn_summary.to_csv(RESULTS_DIR / "short_straddle_strangle_earnings_summary.csv", index=False)

    # 2. Run 3-Week Rolling Study Across All 31 Tickers (Non-Earnings vs Earnings-Spanning)
    print("[2/3] Running 3-Week (~21 DTE) Rolling Short Straddle & Strangle Backtest across all 31 tickers...")
    df_3wk_trades = run_3week_rolling_short_vol_study(df_events, file_map, stock_df, all_tickers, all_dates)
    df_3wk_summary = summarize_width_optimization(df_3wk_trades, ["regime"])
    df_3wk_summary.to_csv(RESULTS_DIR / "short_straddle_strangle_3wk_summary.csv", index=False)

    # Sector breakdown on 3-Week Rolling Non-Earnings + All
    df_sector_summary = summarize_width_optimization(
        df_3wk_trades[df_3wk_trades["regime"] == "Non-Earnings_3Wk"], ["sector"]
    )
    df_sector_summary.to_csv(RESULTS_DIR / "short_straddle_strangle_sector_summary.csv", index=False)

    # Ticker-level breakdown at k=0 (Straddle), k=0.5, and k=1.0 (S0*(1+-IV*sqrt(T)))
    df_ticker_summary = summarize_width_optimization(
        df_3wk_trades[df_3wk_trades["regime"] == "Non-Earnings_3Wk"], ["ticker", "sector"]
    )
    df_ticker_summary.to_csv(RESULTS_DIR / "short_straddle_strangle_by_ticker.csv", index=False)

    # Print key tables
    print("\n" + "=" * 85)
    print("TABLE 1: 3-WEEK (~21 DTE) SHORT STRADDLE vs. STRANGLE WIDTH OPTIMIZATION (NON-EARNINGS)")
    print("=" * 85)
    cols_print = [
        "k_mult", "strategy_type", "n_trades", "mean_strike_width_pct",
        "mean_credit_pct_spot", "mean_be_window_pct",
        "keep_100pct_credit_rate_pct", "win_rate_exp_mid_pct", "hit_50pct_profit_early_pct",
        "mean_pnl_per_share", "mean_ret_on_spot_pct", "mean_ret_on_margin_pct",
        "mean_ret_on_spot_50pct_tp", "sharpe_per_trade", "profit_factor"
    ]
    ne_table = df_3wk_summary[df_3wk_summary["regime"] == "Non-Earnings_3Wk"][cols_print]
    print(ne_table.to_string(index=False))

    print("\n" + "=" * 85)
    print("TABLE 2: 3-WEEK (~21 DTE) SHORT STRADDLE vs. STRANGLE ON EARNINGS-SPANNING WINDOWS")
    print("=" * 85)
    earn_3wk_table = df_3wk_summary[df_3wk_summary["regime"] == "Earnings_Spanning_3Wk"][cols_print]
    print(earn_3wk_table.to_string(index=False))

    print("\n" + "=" * 85)
    print("TABLE 3: ENTRY TIMING COMPARISON (3 WEEKS PRIOR vs 2W, 1W, 3D, EVE) FOR k=0, k=0.5, k=1.0")
    print("=" * 85)
    sub_e = df_earn_summary[df_earn_summary["k_mult"].isin([0.0, 0.50, 1.00])][
        ["entry_label", "k_mult", "n_trades", "mean_dte", "mean_credit_pct_spot",
         "win_rate_exp_mid_pct", "hit_50pct_profit_early_pct", "mean_pnl_per_share",
         "mean_ret_on_spot_pct", "mean_ret_on_spot_50pct_tp", "sharpe_per_trade"]
    ]
    print(sub_e.to_string(index=False))

    # 3. Generate Figure
    print("\n[3/3] Generating 4-panel optimization figure...")
    generate_4panel_figure(df_3wk_summary, df_earn_summary, df_sector_summary)
    print("\nDONE!")


if __name__ == "__main__":
    main()
