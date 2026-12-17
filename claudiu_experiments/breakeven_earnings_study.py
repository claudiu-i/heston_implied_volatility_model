"""
Comprehensive Backtest & Breakeven Study Across 31 Tickers and 31 Earnings Events.
Designed for CHEME 4090 (Cornell University / Prof. Varner Lab).

Addresses four core research questions:
1. Across 31 tickers and 31 earnings instances, how many times do we make money at
   expiration (i.e., share price moves past the option breakeven point)?
2. Holding Risk vs. AI Watcher: What are the odds of hitting a price target / breakeven
   beforehand (intraday or daily close) vs. holding until expiration and losing money?
   How much edge does an automated AI watcher provide for vol plays and target exits?
3. Pre-Earnings Volatility Amplification & Entry Timing: How far before earnings (3 weeks,
   2 weeks, 1 week, 3 days, 1 day) does IV amp up the most, and when is the optimal entry?
4. Post-Earnings Horizon (+5 Days) vs. Day-After Closest Option Play (t = +1): Should you
   put the trade on pre-earnings and let it run 5 days after earnings, or wait until the
   day after earnings (post-IV crush) and buy the closest-expiration options?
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

ROOT_DIR = Path(__file__).resolve().parent
DATA_DIR = ROOT_DIR.parent / "heston_implied_volatility_model" / "code" / "data" / "ladder_extended"
EARNINGS_CSV = ROOT_DIR.parent / "heston_implied_volatility_model" / "code" / "data" / "earnings" / "earnings_calendar.csv"
RESULTS_DIR = ROOT_DIR / "results"
FIGURES_DIR = ROOT_DIR / "figures"
RESULTS_DIR.mkdir(parents=True, exist_ok=True)
FIGURES_DIR.mkdir(parents=True, exist_ok=True)

RISK_FREE_RATE = 0.0425


# ============================================================================
# 1. BLACK-SCHOLES IV SOLVER & DATA INGESTION FOR ALL 31 TICKERS
# ============================================================================
def bs_price(S: float, K: float, tau: float, sigma: float, r: float = RISK_FREE_RATE, opt_type: str = "call") -> float:
    if tau <= 0 or sigma <= 0 or S <= 0 or K <= 0:
        return np.nan
    sqrt_t = np.sqrt(tau)
    d1 = (np.log(S / K) + (r + 0.5 * sigma**2) * tau) / (sigma * sqrt_t)
    d2 = d1 - sigma * sqrt_t
    if opt_type == "call":
        return float(S * norm.cdf(d1) - K * np.exp(-r * tau) * norm.cdf(d2))
    else:
        return float(K * np.exp(-r * tau) * norm.cdf(-d2) - S * norm.cdf(-d1))


def implied_vol_from_mid(mid: float, S: float, K: float, tau: float, r: float = RISK_FREE_RATE, opt_type: str = "call") -> float:
    if tau <= 0 or mid <= 0 or S <= 0 or K <= 0:
        return np.nan
    intrinsic = max(0.0, S - K * np.exp(-r * tau)) if opt_type == "call" else max(0.0, K * np.exp(-r * tau) - S)
    if mid <= intrinsic + 1e-4:
        return np.nan
    try:
        return float(brentq(lambda sig: bs_price(S, K, tau, sig, r, opt_type) - mid, 0.01, 6.0, xtol=1e-4))
    except Exception:
        return np.nan


def build_corpus_index() -> Tuple[Dict[Tuple[str, str], Path], List[str], List[str]]:
    """Index all (ticker, date) ladder files across all 31 tickers and 76 dates."""
    folders = sorted(DATA_DIR.glob("options-*"))
    file_map: Dict[Tuple[str, str], Path] = {}
    dates_set = set()
    tickers_set = set()

    for folder in folders:
        if not folder.is_dir():
            continue
        parts = folder.name.replace("options-", "").split("-")
        dt_str = f"{parts[2]}-{parts[0]}-{parts[1]}"
        dates_set.add(dt_str)
        for f in folder.glob("*_dte_ladder_*.csv"):
            ticker = f.name.split("_")[0]
            tickers_set.add(ticker)
            file_map[(ticker, dt_str)] = f

    return file_map, sorted(tickers_set), sorted(dates_set)


def load_clean_chain(filepath: Path) -> pd.DataFrame:
    """
    Load option chain and apply quote validity filters without artificially
    dropping high-IV (>200%) earnings eve contracts.
    """
    df = pd.read_csv(filepath)
    if df.empty:
        return df
    df["mid"] = 0.5 * (df["bid"] + df["ask"])
    df["moneyness"] = df["strike"] / df["und_close"]
    mask = (
        (df["strike"] > 0) &
        (df["und_close"] > 0) &
        (df["bid"] > 0) &
        (df["ask"] >= df["bid"]) &
        (df["bid_size"] > 0) &
        (df["ask_size"] > 0) &
        (df["actual_dte"] > 0) &
        df["moneyness"].between(0.75, 1.25)
    )
    return df[mask].copy()


def extract_all_stock_prices(file_map: Dict[Tuple[str, str], Path], tickers: List[str], dates: List[str]) -> pd.DataFrame:
    """Extract daily OHLCV + VWAP underlying stock prices for all 31 tickers across all 76 dates."""
    records = []
    for t in tickers:
        for d in dates:
            if (t, d) not in file_map:
                continue
            df = pd.read_csv(file_map[(t, d)], nrows=5)
            if df.empty:
                continue
            row = df.iloc[0]
            records.append({
                "ticker": t,
                "date": d,
                "und_open": float(row.get("und_open", np.nan)),
                "und_high": float(row.get("und_high", np.nan)),
                "und_low": float(row.get("und_low", np.nan)),
                "und_close": float(row.get("und_close", np.nan)),
                "und_volume": float(row.get("und_volume", np.nan)),
                "und_vwap": float(row.get("und_vwap", np.nan)),
            })
    stock_df = pd.DataFrame(records).sort_values(["ticker", "date"]).reset_index(drop=True)
    stock_df.to_csv(RESULTS_DIR / "all_31_tickers_daily_stock_prices.csv", index=False)
    return stock_df


# ============================================================================
# 2. IDENTIFY THE 31 EARNINGS INSTANCES & EXACT BMO/AMC TIMING
# ============================================================================
def get_atm_straddle_for_expiration(chain: pd.DataFrame, target_exp: Optional[str] = None, min_dte: int = 1, max_dte: int = 45) -> Optional[Dict]:
    """
    Find the ATM Call + Put straddle on `chain` for either a specific `target_exp`
    or the closest valid expiration in [min_dte, max_dte].
    """
    if chain.empty:
        return None
    spot = float(chain["und_close"].iloc[0])

    if target_exp is not None:
        sub = chain[chain["expiration"] == target_exp].copy()
    else:
        sub = chain[chain["actual_dte"].between(min_dte, max_dte)].copy()
        if sub.empty:
            return None
        for dte_val in sorted(sub["actual_dte"].unique()):
            cand = sub[sub["actual_dte"] == dte_val]
            calls_k = set(cand[cand["type"] == "call"]["strike"])
            puts_k = set(cand[cand["type"] == "put"]["strike"])
            if calls_k.intersection(puts_k):
                sub = cand.copy()
                break

    if sub.empty:
        return None

    calls = sub[sub["type"] == "call"]
    puts = sub[sub["type"] == "put"]
    common_strikes = sorted(list(set(calls["strike"]).intersection(set(puts["strike"]))))
    if not common_strikes:
        return None

    # Closest strike to spot
    best_strike = min(common_strikes, key=lambda k: abs(k - spot))
    c_row = calls[calls["strike"] == best_strike].iloc[0]
    p_row = puts[puts["strike"] == best_strike].iloc[0]

    dte = int(c_row["actual_dte"])
    tau = dte / 365.0
    c_mid = float(c_row["mid"])
    p_mid = float(p_row["mid"])
    c_ask = float(c_row["ask"])
    p_ask = float(p_row["ask"])

    iv_c = implied_vol_from_mid(c_mid, spot, best_strike, tau, opt_type="call")
    iv_p = implied_vol_from_mid(p_mid, spot, best_strike, tau, opt_type="put")
    if pd.isna(iv_c) and pd.notna(c_row["implied_vol"]):
        iv_c = float(c_row["implied_vol"])
    if pd.isna(iv_p) and pd.notna(p_row["implied_vol"]):
        iv_p = float(p_row["implied_vol"])
    atm_iv = float(np.nanmean([iv_c, iv_p]))

    straddle_mid = c_mid + p_mid
    straddle_ask = c_ask + p_ask

    return {
        "spot": spot,
        "strike": float(best_strike),
        "expiration": str(c_row["expiration"]),
        "dte": dte,
        "call_symbol": str(c_row["symbol"]),
        "put_symbol": str(p_row["symbol"]),
        "call_mid": c_mid,
        "put_mid": p_mid,
        "call_ask": c_ask,
        "put_ask": p_ask,
        "straddle_mid": straddle_mid,
        "straddle_ask": straddle_ask,
        "atm_iv": atm_iv,
        # Breakevens (Mid basis)
        "straddle_be_up": float(best_strike + straddle_mid),
        "straddle_be_down": float(best_strike - straddle_mid),
        "straddle_be_pct": (straddle_mid / spot) * 100.0,
        # Breakevens (Ask basis - realistic fill)
        "straddle_ask_be_up": float(best_strike + straddle_ask),
        "straddle_ask_be_down": float(best_strike - straddle_ask),
        "straddle_ask_be_pct": (straddle_ask / spot) * 100.0,
        # Single-leg breakevens (Mid basis)
        "call_be_up": float(best_strike + c_mid),
        "call_be_pct": ((best_strike + c_mid - spot) / spot) * 100.0,
        "put_be_down": float(best_strike - p_mid),
        "put_be_pct": ((spot - (best_strike - p_mid)) / spot) * 100.0,
    }


def identify_31_earnings_events(file_map: Dict[Tuple[str, str], Path], all_dates: List[str]) -> pd.DataFrame:
    """
    Identify the 31 complete earnings events in the May 12 - Sep 4, 2026 corpus,
    automatically detecting BMO vs AMC release timing from the overnight IV crush.
    """
    ec = pd.read_csv(EARNINGS_CSV)
    in_win = ec[(ec["earnings_date"] >= all_dates[0]) & (ec["earnings_date"] <= all_dates[-1])].copy()

    events = []
    for _, r in in_win.iterrows():
        t = r["ticker"]
        ed = str(r["earnings_date"])
        t_dates = sorted([d for (tk, d) in file_map.keys() if tk == t])
        pre_dates = [d for d in t_dates if d < ed]
        post_dates = [d for d in t_dates if d > ed]

        # Exclude boundary event with < 5 post-earnings sessions (AVGO 2026-09-03 has only 1 post day)
        if len(pre_dates) < 3 or len(post_dates) < 5:
            continue

        d_m1 = pre_dates[-1]
        d_0 = ed if ed in t_dates else None
        d_p1 = post_dates[0]

        chain_m1 = load_clean_chain(file_map[(t, d_m1)])
        chain_0 = load_clean_chain(file_map[(t, d_0)]) if d_0 else pd.DataFrame()
        chain_p1 = load_clean_chain(file_map[(t, d_p1)])

        st_m1 = get_atm_straddle_for_expiration(chain_m1, min_dte=2)
        st_0 = get_atm_straddle_for_expiration(chain_0, min_dte=2) if not chain_0.empty else None
        st_p1 = get_atm_straddle_for_expiration(chain_p1, min_dte=2)

        iv_m1 = st_m1["atm_iv"] if st_m1 else np.nan
        iv_0 = st_0["atm_iv"] if st_0 else np.nan
        iv_p1 = st_p1["atm_iv"] if st_p1 else np.nan

        drop_m1_to_0 = (iv_m1 - iv_0) if (pd.notna(iv_m1) and pd.notna(iv_0)) else -999.0
        drop_0_to_p1 = (iv_0 - iv_p1) if (pd.notna(iv_0) and pd.notna(iv_p1)) else -999.0

        # If d_0 is missing or the big IV crush happens between d_m1 and d_0, it's BMO on ed
        if d_0 is None or drop_m1_to_0 > drop_0_to_p1:
            release_timing = "BMO"
            eve_date = d_m1
            reaction_date = d_0 if d_0 is not None else d_p1
        else:
            release_timing = "AMC"
            eve_date = d_0
            reaction_date = d_p1

        eve_idx = t_dates.index(eve_date)
        react_idx = t_dates.index(reaction_date)

        events.append({
            "ticker": t,
            "earnings_date": ed,
            "release_timing": release_timing,
            "eve_date": eve_date,
            "reaction_date": reaction_date,
            "eve_idx": eve_idx,
            "react_idx": react_idx,
            "n_pre_sessions": eve_idx + 1,
            "n_post_sessions": len(t_dates) - react_idx,
        })

    df_events = pd.DataFrame(events).reset_index(drop=True)
    return df_events


# ============================================================================
# 3. CORE SIMULATION OF AN OPTION ENTRY -> PATH -> EXPIRATION
# ============================================================================
def evaluate_option_trade(
    ticker: str,
    earnings_date: str,
    release_timing: str,
    entry_label: str,
    entry_date: str,
    eve_date: str,
    reaction_date: str,
    target_horizon_mode: str,
    file_map: Dict[Tuple[str, str], Path],
    ticker_stock_df: pd.DataFrame,
) -> Optional[Dict]:
    """
    Evaluate an ATM option trade entered on `entry_date`:
    - target_horizon_mode:
        * 'closest_post_earnings': shortest expiration that is >= reaction_date
        * 'run_5_days_post': expiration that is >= 5 trading days after reaction_date
        * 'day_after_closest': entered on reaction_date, shortest expiration (dte >= 2)
    Tracks:
    - Share price vs. Breakeven at expiration
    - Share price vs. Breakeven at t = +1 (reaction day) and t = +5 trading days
    - Interim path: Daily close touch & Intraday High/Low touch (AI Watcher)
    - Partial price target hits (50%, 75%, 100% of breakeven move)
    - Option mark value before earnings (Pre-Earnings Vol Play exit on eve_date)
    """
    if (ticker, entry_date) not in file_map:
        return None

    chain_entry = load_clean_chain(file_map[(ticker, entry_date)])
    if chain_entry.empty:
        return None

    t_dates = sorted(ticker_stock_df["date"].tolist())
    react_idx = t_dates.index(reaction_date)
    day_plus_5_date = t_dates[min(len(t_dates) - 1, react_idx + 4)]  # 5th post-earnings session (react_idx is +1)

    # Determine target expiration
    available_exps = sorted(chain_entry["expiration"].unique())
    selected_exp = None

    if target_horizon_mode == "closest_post_earnings":
        valid_exps = [e for e in available_exps if e >= reaction_date and e > entry_date]
        if valid_exps:
            selected_exp = valid_exps[0]
    elif target_horizon_mode == "run_5_days_post":
        valid_exps = [e for e in available_exps if e >= day_plus_5_date and e > entry_date]
        if valid_exps:
            selected_exp = valid_exps[0]
    elif target_horizon_mode == "day_after_closest":
        # On reaction_date, pick closest expiration strictly after entry_date that spans >= 1 future trading session
        future_trading_dates = [d for d in t_dates if d > entry_date]
        min_future_date = future_trading_dates[0] if future_trading_dates else entry_date
        valid_exps = [e for e in available_exps if e >= min_future_date and e > entry_date]
        if valid_exps:
            selected_exp = valid_exps[0]

    if selected_exp is None:
        return None

    straddle_info = get_atm_straddle_for_expiration(chain_entry, target_exp=selected_exp)
    if straddle_info is None:
        return None

    S_entry = straddle_info["spot"]
    K = straddle_info["strike"]
    straddle_mid = straddle_info["straddle_mid"]
    straddle_ask = straddle_info["straddle_ask"]
    c_mid = straddle_info["call_mid"]
    p_mid = straddle_info["put_mid"]

    # Path of underlying stock from after entry_date up to expiration (or last available date <= expiration)
    path_df = ticker_stock_df[(ticker_stock_df["date"] > entry_date) & (ticker_stock_df["date"] <= selected_exp)].copy()
    if path_df.empty:
        return None

    exp_observed_date = str(path_df["date"].iloc[-1])
    S_exp = float(path_df["und_close"].iloc[-1])

    # Reaction day (+1) and Day +5 prices
    react_rows = ticker_stock_df[ticker_stock_df["date"] == reaction_date]
    S_react = float(react_rows["und_close"].iloc[0]) if not react_rows.empty else S_exp

    p5_rows = ticker_stock_df[ticker_stock_df["date"] == day_plus_5_date]
    S_day5 = float(p5_rows["und_close"].iloc[0]) if not p5_rows.empty else S_exp

    # Eve price
    eve_rows = ticker_stock_df[ticker_stock_df["date"] == eve_date]
    S_eve = float(eve_rows["und_close"].iloc[0]) if not eve_rows.empty else S_entry

    # 1. Terminal Outcomes at Expiration (Share Price vs Breakeven)
    abs_move_from_K_exp = abs(S_exp - K)
    straddle_win_exp_mid = int(abs_move_from_K_exp > straddle_mid)
    straddle_win_exp_ask = int(abs_move_from_K_exp > straddle_ask)
    straddle_intrinsic_exp = abs_move_from_K_exp
    straddle_pnl_exp_mid = straddle_intrinsic_exp - straddle_mid
    straddle_ret_exp_mid = (straddle_pnl_exp_mid / straddle_mid) * 100.0

    # Single-leg wins at expiration
    call_win_exp = int((S_exp - K) > c_mid)
    put_win_exp = int((K - S_exp) > p_mid)
    either_single_leg_win_exp = int(call_win_exp == 1 or put_win_exp == 1)

    # 2. Outcomes at Day +1 (Immediate Reaction) and Day +5 (Share price vs Breakeven)
    straddle_win_day1 = int(abs(S_react - K) > straddle_mid)
    straddle_win_day5 = int(abs(S_day5 - K) > straddle_mid)
    straddle_pnl_day5_intrinsic = abs(S_day5 - K) - straddle_mid

    # 3. Interim Path Tracking (Daily Close vs Intraday High/Low - AI Watcher)
    max_close_excursion = float((path_df["und_close"] - K).abs().max())
    max_high_excursion = float((path_df["und_high"] - K).abs().max())
    max_low_excursion = float((K - path_df["und_low"]).abs().max())
    max_intraday_excursion = max(max_high_excursion, max_low_excursion, max_close_excursion)

    touch_be_close_anytime = int(max_close_excursion > straddle_mid)
    touch_be_intraday_anytime = int(max_intraday_excursion > straddle_mid)

    # Partial targets (50% and 75% of the straddle breakeven distance)
    touch_50pct_be_close = int(max_close_excursion >= 0.50 * straddle_mid)
    touch_75pct_be_close = int(max_close_excursion >= 0.75 * straddle_mid)
    touch_50pct_be_intraday = int(max_intraday_excursion >= 0.50 * straddle_mid)
    touch_75pct_be_intraday = int(max_intraday_excursion >= 0.75 * straddle_mid)

    # Single-leg touch anytime (Close and Intraday)
    call_touch_close = int((path_df["und_close"] - K).max() > c_mid)
    put_touch_close = int((K - path_df["und_close"]).max() > p_mid)
    call_touch_intraday = int((path_df["und_high"] - K).max() > c_mid)
    put_touch_intraday = int((K - path_df["und_low"]).max() > p_mid)

    # Holding Risk: Hit breakeven before expiration, but lost at expiration!
    hit_close_then_lost_exp = int(touch_be_close_anytime == 1 and straddle_win_exp_mid == 0)
    hit_intraday_then_lost_exp = int(touch_be_intraday_anytime == 1 and straddle_win_exp_mid == 0)

    # 4. Pre-Earnings Option Mark Tracking (Vol Play: enter before eve_date, check option value on/before eve_date)
    pre_vol_play_ret_eve = np.nan
    pre_vol_play_max_ret = np.nan
    pre_vol_play_win_eve = np.nan
    pre_vol_play_hit_10pct = np.nan
    pre_vol_play_hit_20pct = np.nan

    if entry_date < eve_date:
        pre_Option_dates = [d for d in t_dates if entry_date < d <= eve_date]
        pre_marks = []
        for d_pre in pre_Option_dates:
            if (ticker, d_pre) in file_map:
                df_p = pd.read_csv(file_map[(ticker, d_pre)])
                df_p["mid"] = 0.5 * (df_p["bid"] + df_p["ask"])
                c_m = df_p[df_p["symbol"] == straddle_info["call_symbol"]]
                p_m = df_p[df_p["symbol"] == straddle_info["put_symbol"]]
                if not c_m.empty and not p_m.empty and c_m["bid"].iloc[0] > 0 and p_m["bid"].iloc[0] > 0:
                    mark_val = float(c_m["mid"].iloc[0] + p_m["mid"].iloc[0])
                    pre_marks.append((d_pre, mark_val))
        if pre_marks:
            max_mark = max(m for _, m in pre_marks)
            eve_mark = pre_marks[-1][1]
            pre_vol_play_ret_eve = ((eve_mark - straddle_mid) / straddle_mid) * 100.0
            pre_vol_play_max_ret = ((max_mark - straddle_mid) / straddle_mid) * 100.0
            pre_vol_play_win_eve = int(eve_mark > straddle_mid)
            pre_vol_play_hit_10pct = int(pre_vol_play_max_ret >= 10.0)
            pre_vol_play_hit_20pct = int(pre_vol_play_max_ret >= 20.0)

    return {
        "ticker": ticker,
        "earnings_date": earnings_date,
        "release_timing": release_timing,
        "entry_label": entry_label,
        "entry_date": entry_date,
        "eve_date": eve_date,
        "reaction_date": reaction_date,
        "day_plus_5_date": day_plus_5_date,
        "expiration": selected_exp,
        "exp_observed_date": exp_observed_date,
        "target_horizon_mode": target_horizon_mode,
        "dte_at_entry": straddle_info["dte"],
        "spot_entry": S_entry,
        "strike": K,
        "call_mid": c_mid,
        "put_mid": p_mid,
        "straddle_mid": straddle_mid,
        "straddle_ask": straddle_ask,
        "atm_iv_entry": straddle_info["atm_iv"],
        "straddle_be_up": straddle_info["straddle_be_up"],
        "straddle_be_down": straddle_info["straddle_be_down"],
        "straddle_be_pct": straddle_info["straddle_be_pct"],
        "straddle_ask_be_pct": straddle_info["straddle_ask_be_pct"],
        "call_be_pct": straddle_info["call_be_pct"],
        "put_be_pct": straddle_info["put_be_pct"],
        "spot_eve": S_eve,
        "spot_react_day1": S_react,
        "spot_day5": S_day5,
        "spot_exp": S_exp,
        "realized_move_day1_pct": (abs(S_react - K) / S_entry) * 100.0,
        "realized_move_day5_pct": (abs(S_day5 - K) / S_entry) * 100.0,
        "realized_move_exp_pct": (abs_move_from_K_exp / S_entry) * 100.0,
        "max_close_move_pct": (max_close_excursion / S_entry) * 100.0,
        "max_intraday_move_pct": (max_intraday_excursion / S_entry) * 100.0,
        "straddle_win_day1": straddle_win_day1,
        "straddle_win_day5": straddle_win_day5,
        "straddle_win_exp_mid": straddle_win_exp_mid,
        "straddle_win_exp_ask": straddle_win_exp_ask,
        "straddle_pnl_exp_mid": straddle_pnl_exp_mid,
        "straddle_ret_exp_mid": straddle_ret_exp_mid,
        "straddle_pnl_day5_intrinsic": straddle_pnl_day5_intrinsic,
        "call_win_exp": call_win_exp,
        "put_win_exp": put_win_exp,
        "either_single_leg_win_exp": either_single_leg_win_exp,
        "touch_be_close_anytime": touch_be_close_anytime,
        "touch_be_intraday_anytime": touch_be_intraday_anytime,
        "touch_50pct_be_close": touch_50pct_be_close,
        "touch_75pct_be_close": touch_75pct_be_close,
        "touch_50pct_be_intraday": touch_50pct_be_intraday,
        "touch_75pct_be_intraday": touch_75pct_be_intraday,
        "call_touch_close": call_touch_close,
        "put_touch_close": put_touch_close,
        "call_touch_intraday": call_touch_intraday,
        "put_touch_intraday": put_touch_intraday,
        "hit_close_then_lost_exp": hit_close_then_lost_exp,
        "hit_intraday_then_lost_exp": hit_intraday_then_lost_exp,
        "pre_vol_play_ret_eve": pre_vol_play_ret_eve,
        "pre_vol_play_max_ret": pre_vol_play_max_ret,
        "pre_vol_play_win_eve": pre_vol_play_win_eve,
        "pre_vol_play_hit_10pct": pre_vol_play_hit_10pct,
        "pre_vol_play_hit_20pct": pre_vol_play_hit_20pct,
    }


# ============================================================================
# 4. PRE-EARNINGS VOLATILITY RAMP PROFILE (t = -15 TO t = +10)
# ============================================================================
def compute_volatility_ramp_profile(
    df_events: pd.DataFrame,
    file_map: Dict[Tuple[str, str], Path],
    stock_df: pd.DataFrame,
) -> pd.DataFrame:
    """
    Track Implied Volatility and Straddle Breakeven % from t = -15 trading days
    before earnings eve to t = +10 trading days after earnings across all 31 events,
    using THREE distinct definitions so we can compare:
    1. Exact Same Option Contract (Fixed Earnings Expiration T_exp & Fixed Strike K_eve):
       Tracks the exact same option symbol day-by-day into and through earnings.
    2. Same Earnings Expiration (Fixed T_exp, Floating ATM Strike K_t approx S_t):
       Tracks the earnings-spanning expiration without smile-skew distortion from spot drift.
    3. Rolling Front-Expiration ATM IV (Shortest available DTE >= 2 on day t):
       Pre-earnings weeks (-15 to -6) reflect non-earnings weekly options, jumping when
       the rolling front week enters the earnings window.
    """
    records = []
    for idx, ev in df_events.iterrows():
        t = ev["ticker"]
        ed = ev["earnings_date"]
        eve_date = ev["eve_date"]
        react_date = ev["reaction_date"]
        t_dates = sorted(stock_df[stock_df["ticker"] == t]["date"].tolist())
        eve_idx = t_dates.index(eve_date)

        # Identify the earnings-spanning expiration T_exp and strike K_eve on Earnings Eve
        chain_eve = load_clean_chain(file_map[(t, eve_date)])
        exps_eve = sorted([e for e in chain_eve["expiration"].unique() if e >= react_date])
        target_exp = exps_eve[0] if exps_eve else None
        st_eve = get_atm_straddle_for_expiration(chain_eve, target_exp=target_exp) if target_exp else None
        K_eve = st_eve["strike"] if st_eve else None

        # Also identify the expiration & strike chosen 2 weeks prior (t = -9 / -10) for full 2-week same-contract tracking
        pos_m9 = max(0, eve_idx - 9)
        chain_m9 = load_clean_chain(file_map[(t, t_dates[pos_m9])])
        exps_m9 = sorted([e for e in chain_m9["expiration"].unique() if e >= react_date])
        exp_2wk = exps_m9[0] if exps_m9 else target_exp
        st_m9 = get_atm_straddle_for_expiration(chain_m9, target_exp=exp_2wk) if exp_2wk else None
        K_2wk = st_m9["strike"] if st_m9 else K_eve

        for rel_day in range(-15, 11):
            pos = eve_idx + rel_day
            if pos < 0 or pos >= len(t_dates):
                continue
            d_curr = t_dates[pos]
            if (t, d_curr) not in file_map:
                continue
            chain = load_clean_chain(file_map[(t, d_curr)])
            if chain.empty:
                continue
            spot = float(chain["und_close"].iloc[0])

            # Definition 1 & 2: Track the Earnings-Spanning Contract (target_exp if listed, else exp_2wk)
            active_exp = target_exp if (target_exp in chain["expiration"].values) else exp_2wk
            active_K = K_eve if (active_exp == target_exp and K_eve is not None) else K_2wk

            same_exp_atm_iv = np.nan
            same_exp_be_pct = np.nan
            fixed_contract_iv = np.nan
            fixed_contract_be_pct = np.nan

            if active_exp is not None and d_curr <= active_exp:
                sub_exp = chain[chain["expiration"] == active_exp]
                if not sub_exp.empty:
                    dte_exp = int(sub_exp["actual_dte"].iloc[0])
                    tau_exp = dte_exp / 365.0
                    # Floating ATM strike on the earnings expiration
                    st_same_exp = get_atm_straddle_for_expiration(chain, target_exp=active_exp)
                    if st_same_exp:
                        same_exp_atm_iv = st_same_exp["atm_iv"] * 100.0
                        same_exp_be_pct = st_same_exp["straddle_be_pct"]

                    # Fixed strike K on the earnings expiration
                    if active_K is not None:
                        c_r = sub_exp[(sub_exp["strike"] == active_K) & (sub_exp["type"] == "call")]
                        p_r = sub_exp[(sub_exp["strike"] == active_K) & (sub_exp["type"] == "put")]
                        if not c_r.empty and not p_r.empty:
                            cm = float(c_r["mid"].iloc[0])
                            pm = float(p_r["mid"].iloc[0])
                            ivc = implied_vol_from_mid(cm, spot, active_K, tau_exp, opt_type="call")
                            ivp = implied_vol_from_mid(pm, spot, active_K, tau_exp, opt_type="put")
                            fixed_contract_iv = float(np.nanmean([ivc, ivp])) * 100.0
                            fixed_contract_be_pct = ((cm + pm) / spot) * 100.0

            # Definition 3: Rolling Front-Expiration (min_dte=2) and Monthly (14-40 DTE)
            front_st = get_atm_straddle_for_expiration(chain, min_dte=2, max_dte=25)
            monthly_st = get_atm_straddle_for_expiration(chain, min_dte=14, max_dte=40)

            if front_st is not None:
                records.append({
                    "event_id": f"{t}_{ed}",
                    "ticker": t,
                    "earnings_date": ed,
                    "rel_trading_day": rel_day,
                    "date": d_curr,
                    "front_dte": front_st["dte"],
                    "front_atm_iv": front_st["atm_iv"] * 100.0,
                    "front_be_pct": front_st["straddle_be_pct"],
                    "same_exp_atm_iv": same_exp_atm_iv,
                    "same_exp_be_pct": same_exp_be_pct,
                    "fixed_contract_iv": fixed_contract_iv,
                    "fixed_contract_be_pct": fixed_contract_be_pct,
                    "monthly_atm_iv": monthly_st["atm_iv"] * 100.0 if monthly_st else np.nan,
                    "monthly_be_pct": monthly_st["straddle_be_pct"] if monthly_st else np.nan,
                })

    df_ramp = pd.DataFrame(records)
    df_ramp.to_csv(RESULTS_DIR / "earnings_iv_ramp_trajectory.csv", index=False)
    return df_ramp


# ============================================================================
# 5. MAIN BACKTEST EXECUTION & SUMMARY GENERATION
# ============================================================================
def main():
    print("=" * 80)
    print("RUNNING 31-TICKER / 31-EARNINGS BREAKEVEN, HOLDING RISK & TIMING STUDY")
    print("=" * 80)

    file_map, all_tickers, all_dates = build_corpus_index()
    print(f"Indexed {len(all_tickers)} unique tickers across {len(all_dates)} trading dates ({all_dates[0]} to {all_dates[-1]}).")

    print("Extracting daily OHLCV stock prices for all 31 tickers...")
    stock_df = extract_all_stock_prices(file_map, all_tickers, all_dates)
    print(f"Saved {len(stock_df)} daily stock price records to results/all_31_tickers_daily_stock_prices.csv.")

    df_events = identify_31_earnings_events(file_map, all_dates)
    print(f"\nIdentified {len(df_events)} complete earnings event instances:")
    print(df_events[["ticker", "earnings_date", "release_timing", "eve_date", "reaction_date", "n_pre_sessions", "n_post_sessions"]].to_string(index=False))
    df_events.to_csv(RESULTS_DIR / "identified_31_earnings_events.csv", index=False)

    # -------------------------------------------------------------------------
    # Backtest Grid Across Entry Timings and Horizon Modes
    # -------------------------------------------------------------------------
    # Entry offsets relative to eve_idx:
    #   0 = Eve of Earnings (1 day before announcement)
    #  -2 = 3 Trading Days Before Earnings
    #  -4 = 1 Week Before Earnings (5 trading sessions before announcement)
    #  -9 = 2 Weeks Before Earnings (10 trading sessions before announcement)
    # -14 = 3 Weeks Before Earnings (15 trading sessions before announcement)
    entry_specs = [
        ("3 Weeks Before (t=-15d)", -14, "closest_post_earnings"),
        ("2 Weeks Before (t=-10d)", -9, "closest_post_earnings"),
        ("1 Week Before (t=-5d)", -4, "closest_post_earnings"),
        ("3 Days Before (t=-3d)", -2, "closest_post_earnings"),
        ("1 Day Before / Eve (t=-1d)", 0, "closest_post_earnings"),
        # Also test running 5 days after earnings (expiration >= t+5 post-earnings)
        ("2 Weeks Before -> Run +5d Post", -9, "run_5_days_post"),
        ("1 Week Before -> Run +5d Post", -4, "run_5_days_post"),
        ("3 Days Before -> Run +5d Post", -2, "run_5_days_post"),
        ("1 Day Before -> Run +5d Post", 0, "run_5_days_post"),
        # Also test buying closest options the DAY AFTER earnings (t = +1 reaction_date)
        ("Day After Earnings (t=+1d Closest)", 999, "day_after_closest"),
    ]

    all_trades = []
    for _, ev in df_events.iterrows():
        t = ev["ticker"]
        ed = ev["earnings_date"]
        timing = ev["release_timing"]
        eve_date = ev["eve_date"]
        reaction_date = ev["reaction_date"]
        t_stock = stock_df[stock_df["ticker"] == t].sort_values("date").reset_index(drop=True)
        t_dates = t_stock["date"].tolist()
        eve_idx = t_dates.index(eve_date)

        for label, offset, mode in entry_specs:
            if mode == "day_after_closest":
                entry_date = reaction_date
            else:
                target_idx = eve_idx + offset
                if target_idx < 0:
                    continue
                entry_date = t_dates[target_idx]

            res = evaluate_option_trade(
                ticker=t,
                earnings_date=ed,
                release_timing=timing,
                entry_label=label,
                entry_date=entry_date,
                eve_date=eve_date,
                reaction_date=reaction_date,
                target_horizon_mode=mode,
                file_map=file_map,
                ticker_stock_df=t_stock,
            )
            if res is not None:
                all_trades.append(res)

    df_trades = pd.DataFrame(all_trades)
    df_trades.to_csv(RESULTS_DIR / "all_earnings_backtest_trades.csv", index=False)

    # Save specific 31-event Eve-of-Earnings table
    df_eve_31 = df_trades[df_trades["entry_label"] == "1 Day Before / Eve (t=-1d)"].copy()
    df_eve_31.to_csv(RESULTS_DIR / "31_earnings_eve_breakeven_table.csv", index=False)

    print("\n" + "=" * 80)
    print("PART 1: THE 31 EARNINGS INSTANCES (EVE ENTRY -> CLOSEST EXPIRATION)")
    print("=" * 80)
    cols_show = [
        "ticker", "earnings_date", "release_timing", "dte_at_entry",
        "spot_entry", "straddle_be_pct", "realized_move_day1_pct",
        "realized_move_exp_pct", "max_intraday_move_pct",
        "straddle_win_day1", "straddle_win_exp_mid", "touch_be_intraday_anytime"
    ]
    print(df_eve_31[cols_show].to_string(index=False))

    # -------------------------------------------------------------------------
    # Aggregate Summary Table Across All Entry Strategies
    # -------------------------------------------------------------------------
    summary_rows = []
    for label, _, _ in entry_specs:
        sub = df_trades[df_trades["entry_label"] == label]
        if sub.empty:
            continue
        n = len(sub)
        wins_exp_mid = int(sub["straddle_win_exp_mid"].sum())
        wins_exp_ask = int(sub["straddle_win_exp_ask"].sum())
        wins_day1 = int(sub["straddle_win_day1"].sum())
        wins_day5 = int(sub["straddle_win_day5"].sum())
        touch_close = int(sub["touch_be_close_anytime"].sum())
        touch_intra = int(sub["touch_be_intraday_anytime"].sum())
        touch_50_intra = int(sub["touch_50pct_be_intraday"].sum())
        touch_75_intra = int(sub["touch_75pct_be_intraday"].sum())
        giveback_close = int(sub["hit_close_then_lost_exp"].sum())
        giveback_intra = int(sub["hit_intraday_then_lost_exp"].sum())
        call_wins = int(sub["call_win_exp"].sum())
        put_wins = int(sub["put_win_exp"].sum())
        single_leg_oracle = int(sub["either_single_leg_win_exp"].sum())

        # Conditional round-trip risk: P(Lose at Exp | Touched BE Intraday)
        round_trip_risk_intra_pct = (giveback_intra / touch_intra * 100.0) if touch_intra > 0 else 0.0
        round_trip_risk_close_pct = (giveback_close / touch_close * 100.0) if touch_close > 0 else 0.0

        summary_rows.append({
            "Strategy / Entry Timing": label,
            "N_Events": n,
            "Mean_DTE": sub["dte_at_entry"].mean(),
            "Mean_IV_Entry_Pct": sub["atm_iv_entry"].mean() * 100.0,
            "Mean_Breakeven_Pct": sub["straddle_be_pct"].mean(),
            "Mean_Ask_Breakeven_Pct": sub["straddle_ask_be_pct"].mean(),
            "Mean_Realized_Move_Exp_Pct": sub["realized_move_exp_pct"].mean(),
            "Mean_Realized_Move_Day5_Pct": sub["realized_move_day5_pct"].mean(),
            "Wins_At_Exp_Mid": f"{wins_exp_mid}/{n}",
            "Win_Rate_Exp_Mid_Pct": (wins_exp_mid / n) * 100.0,
            "Wins_At_Exp_Ask": f"{wins_exp_ask}/{n}",
            "Win_Rate_Exp_Ask_Pct": (wins_exp_ask / n) * 100.0,
            "Wins_At_Day1": f"{wins_day1}/{n}",
            "Win_Rate_Day1_Pct": (wins_day1 / n) * 100.0,
            "Wins_At_Day5": f"{wins_day5}/{n}",
            "Win_Rate_Day5_Pct": (wins_day5 / n) * 100.0,
            "Touch_BE_Close_Anytime": f"{touch_close}/{n}",
            "Touch_BE_Close_Pct": (touch_close / n) * 100.0,
            "AI_Touch_BE_Intraday": f"{touch_intra}/{n}",
            "AI_Touch_BE_Intraday_Pct": (touch_intra / n) * 100.0,
            "AI_Touch_75pct_BE_Intraday_Pct": (touch_75_intra / n) * 100.0,
            "AI_Touch_50pct_BE_Intraday_Pct": (touch_50_intra / n) * 100.0,
            "GiveBack_Count_Intraday": f"{giveback_intra}/{touch_intra}",
            "Holding_Risk_Lose_Given_Touch_Pct": round_trip_risk_intra_pct,
            "Holding_Risk_Lose_Given_Close_Touch_Pct": round_trip_risk_close_pct,
            "Call_Wins_Exp": f"{call_wins}/{n}",
            "Put_Wins_Exp": f"{put_wins}/{n}",
            "Oracle_Best_Single_Leg_Wins": f"{single_leg_oracle}/{n}",
            "Oracle_Single_Leg_Win_Pct": (single_leg_oracle / n) * 100.0,
            "Mean_Straddle_Ret_Exp_Pct": sub["straddle_ret_exp_mid"].mean(),
            "Pre_Vol_Play_Win_Eve_Pct": sub["pre_vol_play_win_eve"].mean() * 100.0 if sub["pre_vol_play_win_eve"].notna().any() else np.nan,
            "Pre_Vol_Play_Mean_Max_Ret_Pct": sub["pre_vol_play_max_ret"].mean() if sub["pre_vol_play_max_ret"].notna().any() else np.nan,
            "Pre_Vol_Play_Hit_10pct_Rate": sub["pre_vol_play_hit_10pct"].mean() * 100.0 if sub["pre_vol_play_hit_10pct"].notna().any() else np.nan,
        })

    df_summary = pd.DataFrame(summary_rows)
    df_summary.to_csv(RESULTS_DIR / "earnings_timing_and_holding_risk_summary.csv", index=False)

    print("\n" + "=" * 80)
    print("PART 2: SUMMARY ACROSS ENTRY TIMINGS, HORIZONS & AI WATCHER VS HOLD")
    print("=" * 80)
    display_cols = [
        "Strategy / Entry Timing", "N_Events", "Mean_Breakeven_Pct",
        "Mean_Realized_Move_Exp_Pct", "Wins_At_Exp_Mid", "Win_Rate_Exp_Mid_Pct",
        "Wins_At_Exp_Ask", "Touch_BE_Close_Anytime", "AI_Touch_BE_Intraday",
        "GiveBack_Count_Intraday", "Holding_Risk_Lose_Given_Touch_Pct",
        "Mean_Straddle_Ret_Exp_Pct"
    ]
    print(df_summary[display_cols].to_string(index=False))

    # -------------------------------------------------------------------------
    # Compute Pre-Earnings IV Ramp Trajectory
    # -------------------------------------------------------------------------
    print("\nComputing pre-earnings IV ramp trajectory (t=-15 to t=+10)...")
    df_ramp = compute_volatility_ramp_profile(df_events, file_map, stock_df)
    ramp_by_day = df_ramp.groupby("rel_trading_day").agg(
        n_events=("front_atm_iv", "count"),
        mean_same_exp_atm_iv=("same_exp_atm_iv", "mean"),
        median_same_exp_atm_iv=("same_exp_atm_iv", "median"),
        mean_fixed_contract_iv=("fixed_contract_iv", "mean"),
        median_fixed_contract_iv=("fixed_contract_iv", "median"),
        mean_same_exp_be_pct=("same_exp_be_pct", "mean"),
        mean_front_iv=("front_atm_iv", "mean"),
        median_front_iv=("front_atm_iv", "median"),
        mean_monthly_iv=("monthly_atm_iv", "mean"),
        mean_front_be_pct=("front_be_pct", "mean"),
    ).reset_index()
    ramp_by_day.to_csv(RESULTS_DIR / "earnings_iv_ramp_by_rel_day.csv", index=False)
    print("\n--- Pre-Earnings Implied Volatility Ramp by Relative Trading Day (0 = Earnings Eve) ---")
    print(ramp_by_day.to_string(index=False))

    # -------------------------------------------------------------------------
    # Isolated Call vs. Put & Directional Asymmetry Summary
    # -------------------------------------------------------------------------
    cp_rows = []
    for label, _, _ in entry_specs:
        grp = df_trades[df_trades["entry_label"] == label].copy()
        if grp.empty:
            continue
        n = len(grp)
        signed_exp = ((grp["spot_exp"] - grp["spot_entry"]) / grp["spot_entry"]) * 100.0
        n_up = int((signed_exp > 0).sum())
        n_dn = int((signed_exp <= 0).sum())
        c_payoff = np.maximum(0.0, grp["spot_exp"] - grp["strike"])
        p_payoff = np.maximum(0.0, grp["strike"] - grp["spot_exp"])
        c_ret = ((c_payoff - grp["call_mid"]) / grp["call_mid"]) * 100.0
        p_ret = ((p_payoff - grp["put_mid"]) / grp["put_mid"]) * 100.0

        cp_rows.append({
            "Strategy / Entry Timing": label,
            "N_Events": n,
            "Stock_Up_Count": f"{n_up}/{n}",
            "Stock_Down_Count": f"{n_dn}/{n}",
            "Mean_Up_Move_Pct": signed_exp[signed_exp > 0].mean() if n_up > 0 else 0.0,
            "Mean_Down_Move_Pct": signed_exp[signed_exp <= 0].mean() if n_dn > 0 else 0.0,
            "Call_Breakeven_Pct": grp["call_be_pct"].mean(),
            "Put_Breakeven_Pct": grp["put_be_pct"].mean(),
            "Call_Wins_Exp": f"{int(grp['call_win_exp'].sum())}/{n}",
            "Call_Win_Rate_Exp_Pct": grp["call_win_exp"].mean() * 100.0,
            "Call_Touch_Intraday_Pct": grp["call_touch_intraday"].mean() * 100.0,
            "Mean_Call_Ret_Exp_Pct": c_ret.mean(),
            "Put_Wins_Exp": f"{int(grp['put_win_exp'].sum())}/{n}",
            "Put_Win_Rate_Exp_Pct": grp["put_win_exp"].mean() * 100.0,
            "Put_Touch_Intraday_Pct": grp["put_touch_intraday"].mean() * 100.0,
            "Mean_Put_Ret_Exp_Pct": p_ret.mean(),
        })
    pd.DataFrame(cp_rows).to_csv(RESULTS_DIR / "call_vs_put_and_directional_asymmetry.csv", index=False)

    # -------------------------------------------------------------------------
    # Generate 4-Panel Publication-Quality Figure
    # -------------------------------------------------------------------------
    generate_publication_figure(df_eve_31, df_summary, ramp_by_day)
    print("\nCOMPLETED ALL BACKTESTS AND GENERATED FIGURES!")


def generate_publication_figure(df_eve_31: pd.DataFrame, df_summary: pd.DataFrame, ramp_by_day: pd.DataFrame):
    fig, axes = plt.subplots(2, 2, figsize=(16, 11.5))
    plt.subplots_adjust(hspace=0.35, wspace=0.25)

    # -------------------------------------------------------------------------
    # Panel A: 31 Earnings Instances - Implied Breakeven (%) vs Realized Move (%)
    # -------------------------------------------------------------------------
    ax = axes[0, 0]
    df_sorted = df_eve_31.sort_values("straddle_be_pct", ascending=True).reset_index(drop=True)
    labels = [f"{r['ticker']} ({r['earnings_date'][5:]})" for _, r in df_sorted.iterrows()]
    y = np.arange(len(df_sorted))

    be_vals = df_sorted["straddle_be_pct"].values
    exp_vals = df_sorted["realized_move_exp_pct"].values
    intra_vals = df_sorted["max_intraday_move_pct"].values

    colors = ["#1b9e77" if exp >= be else "#d95f02" for exp, be in zip(exp_vals, be_vals)]
    ax.barh(y, exp_vals, color=colors, alpha=0.82, edgecolor="black", height=0.68, label="Realized Move at Expiration (Green=Win, Orange=Loss)")
    ax.scatter(be_vals, y, color="black", marker="|", s=90, linewidths=2.5, zorder=5, label="Implied Straddle Breakeven (%)")
    ax.scatter(intra_vals, y, color="#2b5c8f", marker="o", s=26, alpha=0.85, zorder=4, label="Max Intraday Excursion (AI Watcher)")

    ax.set_yticks(y)
    ax.set_yticklabels(labels, fontsize=7.5, fontweight="bold")
    ax.set_xlabel("Stock Price Move from Strike (%)", fontsize=10.5)
    n_wins = int(df_eve_31["straddle_win_exp_mid"].sum())
    n_tot = len(df_eve_31)
    ax.set_title(f"Panel A: 31 Earnings Events — Breakeven vs. Realized Move (Wins at Exp: {n_wins}/{n_tot} = {n_wins/n_tot*100:.1f}%)", fontsize=11.5, fontweight="bold")
    ax.grid(True, linestyle=":", alpha=0.6)
    ax.legend(loc="lower right", fontsize=8.5)

    # -------------------------------------------------------------------------
    # Panel B: Pre-Earnings Volatility Ramp Trajectory (t = -15 to t = +10)
    # -------------------------------------------------------------------------
    ax = axes[0, 1]
    sub_ramp = ramp_by_day[ramp_by_day["rel_trading_day"].between(-15, 8)]
    days = sub_ramp["rel_trading_day"].values
    if "mean_fixed_contract_iv" in sub_ramp.columns:
        # Plot same-contract curves where sample size is sufficient (t >= -11, when 15-DTE slice locks onto earnings week)
        sub_same = sub_ramp[sub_ramp["rel_trading_day"].between(-11, 5)]
        ax.plot(sub_same["rel_trading_day"].values, sub_same["mean_fixed_contract_iv"].values, "D-", color="#e7298a", linewidth=2.6, label="Same Option Contract IV (Fixed Strike & Exp)")
        ax.plot(sub_same["rel_trading_day"].values, sub_same["mean_same_exp_atm_iv"].values, "o--", color="#2b5c8f", linewidth=2.2, label="Same Earnings Exp ATM IV (Floating Strike)")
    ax.plot(days, sub_ramp["mean_front_iv"].values, "s:", color="#d95f02", linewidth=1.9, label="Rolling Front-Week ATM IV (Any Exp)")
    ax.plot(days, sub_ramp["mean_monthly_iv"].values, "^-", color="#1b9e77", linewidth=1.8, alpha=0.85, label="Monthly (14-40 DTE) ATM IV")

    ax.axvline(0, color="purple", linestyle=":", linewidth=2.0, label="Earnings Eve (t = 0)")
    ax.axvspan(-4, 0, color="#e7298a", alpha=0.10, label="Peak Vol Ramp Zone (t = -5d to Eve)")

    ax.set_xlabel("Trading Days Relative to Earnings Eve (0 = Eve, +1 = Day After)", fontsize=10.5)
    ax.set_ylabel("Implied Volatility (%)", fontsize=10.5)
    ax.set_title("Panel B: Same-Contract IV Evolution vs. Rolling Front-Week IV", fontsize=11.5, fontweight="bold")
    ax.grid(True, linestyle=":", alpha=0.6)
    ax.legend(loc="upper left", fontsize=8.0)

    # -------------------------------------------------------------------------
    # Panel C: Entry Timing & Strategy Comparison (Win Rate at Exp vs AI Touch)
    # -------------------------------------------------------------------------
    ax = axes[1, 0]
    compare_labels = [
        "2 Weeks Before (t=-10d)",
        "1 Week Before (t=-5d)",
        "3 Days Before (t=-3d)",
        "1 Day Before / Eve (t=-1d)",
        "1 Week Before -> Run +5d Post",
        "1 Day Before -> Run +5d Post",
        "Day After Earnings (t=+1d Closest)",
    ]
    sub_comp = df_summary[df_summary["Strategy / Entry Timing"].isin(compare_labels)].copy()
    sub_comp["Strategy / Entry Timing"] = pd.Categorical(sub_comp["Strategy / Entry Timing"], categories=compare_labels, ordered=True)
    sub_comp = sub_comp.sort_values("Strategy / Entry Timing")

    x = np.arange(len(sub_comp))
    w = 0.26

    exp_mid_wr = sub_comp["Win_Rate_Exp_Mid_Pct"].values
    close_touch_wr = sub_comp["Touch_BE_Close_Pct"].values
    intra_touch_wr = sub_comp["AI_Touch_BE_Intraday_Pct"].values

    b1 = ax.bar(x - w, exp_mid_wr, w, label="Hold to Expiration Win Rate (%)", color="#d95f02", edgecolor="black", alpha=0.88)
    b2 = ax.bar(x, close_touch_wr, w, label="Daily Close Touch Anytime (%)", color="#7570b3", edgecolor="black", alpha=0.88)
    b3 = ax.bar(x + w, intra_touch_wr, w, label="AI Watcher Intraday Touch (%)", color="#1b9e77", edgecolor="black", alpha=0.88)

    short_names = [
        "2 Wks Prior\n(t=-10d)",
        "1 Wk Prior\n(t=-5d)",
        "3 Days Prior\n(t=-3d)",
        "Eve Entry\n(t=-1d)",
        "1 Wk Prior\n(Run +5d)",
        "Eve Entry\n(Run +5d)",
        "Day After\n(t=+1d Closest)",
    ]
    ax.set_xticks(x)
    ax.set_xticklabels(short_names, fontsize=8.5, fontweight="bold")
    ax.set_ylabel("Share-Price Breakeven Win Rate (%)", fontsize=10.5)
    ax.set_ylim(0, 102)
    ax.axhline(50.0, color="black", linestyle="--", alpha=0.5, label="50% Coin-Flip Benchmark")
    ax.set_title("Panel C: Optimal Entry Timing & Horizon — Passive Hold vs. AI Watcher", fontsize=11.5, fontweight="bold")
    ax.grid(True, linestyle=":", alpha=0.6)
    ax.legend(loc="upper right", fontsize=8)

    for bar in list(b1) + list(b3):
        h = bar.get_height()
        ax.text(bar.get_x() + bar.get_width() / 2.0, h + 1.2, f"{h:.0f}%", ha="center", va="bottom", fontsize=7.5, fontweight="bold")

    # -------------------------------------------------------------------------
    # Panel D: Holding Risk & Partial Price Target Odds (Eve & 1-Wk Entries)
    # -------------------------------------------------------------------------
    ax = axes[1, 1]
    focus_labels = [
        "2 Weeks Before (t=-10d)",
        "1 Week Before (t=-5d)",
        "1 Day Before / Eve (t=-1d)",
        "Day After Earnings (t=+1d Closest)",
    ]
    sub_f = df_summary[df_summary["Strategy / Entry Timing"].isin(focus_labels)].copy()
    sub_f["Strategy / Entry Timing"] = pd.Categorical(sub_f["Strategy / Entry Timing"], categories=focus_labels, ordered=True)
    sub_f = sub_f.sort_values("Strategy / Entry Timing")

    xf = np.arange(len(sub_f))
    wf = 0.18

    p50 = sub_f["AI_Touch_50pct_BE_Intraday_Pct"].values
    p75 = sub_f["AI_Touch_75pct_BE_Intraday_Pct"].values
    p100 = sub_f["AI_Touch_BE_Intraday_Pct"].values
    p_exp = sub_f["Win_Rate_Exp_Mid_Pct"].values

    ax.bar(xf - 1.5*wf, p50, wf, label="Hit 50% of Breakeven Move (Intraday)", color="#66a61e", edgecolor="black", alpha=0.85)
    ax.bar(xf - 0.5*wf, p75, wf, label="Hit 75% of Breakeven Move (Intraday)", color="#e6ab02", edgecolor="black", alpha=0.85)
    ax.bar(xf + 0.5*wf, p100, wf, label="Hit 100% of Breakeven Move (Intraday)", color="#2b5c8f", edgecolor="black", alpha=0.85)
    ax.bar(xf + 1.5*wf, p_exp, wf, label="Still Winning at Expiration (Passive Hold)", color="#e7298a", edgecolor="black", alpha=0.85)

    f_names = ["2 Wks Before\n(t=-10d)", "1 Wk Before\n(t=-5d)", "Eve of Earnings\n(t=-1d)", "Day After\n(t=+1d Closest)"]
    ax.set_xticks(xf)
    ax.set_xticklabels(f_names, fontsize=9, fontweight="bold")
    ax.set_ylabel("Probability of Occurrence (%)", fontsize=10.5)
    ax.set_ylim(0, 118)
    ax.set_title("Panel D: Odds of Hitting Interim Price Targets vs. Holding to Expiration", fontsize=11.5, fontweight="bold")
    ax.grid(True, linestyle=":", alpha=0.6)
    ax.legend(loc="upper right", fontsize=8, ncol=2)

    plt.tight_layout()
    out_path = FIGURES_DIR / "breakeven_31_earnings_comprehensive.png"
    plt.savefig(out_path, dpi=300)
    plt.close()
    print(f"Saved 4-panel figure to: {out_path}")


if __name__ == "__main__":
    main()
