#!/usr/bin/env python3
"""
CHEME 4090 — Unified Full-Year 2026 Options Volatility, Cross-Sector & Active Defense Study
==========================================================================================
Universe: 55 S&P 500 Corporate Equities (5 Companies x All 11 GICS Sectors)
Window:   Full-Year 2026 (2025-12-01 through 2026-12-16 daily bars; N = 219 verified
          quarterly corporate earnings announcements across Q1-Q4 2026 + rolling non-earnings
          3-week baseline cycles).

Author:   Claudiu I. (Cornell University, Robert Frederick Smith School of CBE)
Advisor:  Prof. Jeffrey D. Varner

Outputs (saved in Models/claudiu_experiments/results/unified_55/):
  - unified_events_detail.csv
  - unified_core_strategies_summary.csv
  - unified_exit_rules_summary.csv
  - unified_defense_events_detail.csv
  - unified_defense_policies_summary.csv
  - unified_defense_by_regime.csv
  - unified_by_sector_11gics.csv
  - unified_by_quarter.csv
  - unified_by_company_55.csv
  - unified_earnings_vs_nonearnings_summary.csv
  - unified_key_metrics.json
"""

import csv
import json
import math
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Tuple
import numpy as np

ROOT_DIR = Path(__file__).resolve().parent
RESULTS_DIR = ROOT_DIR / "results"
OUT_DIR = RESULTS_DIR / "unified_55"
OUT_DIR.mkdir(parents=True, exist_ok=True)

RISK_FREE_RATE = 0.0425

# =============================================================================
# 1. BALANCED 55-COMPANY / 11-GICS-SECTOR UNIVERSE (5 COMPANIES PER SECTOR)
# =============================================================================
SECTOR_55: Dict[str, str] = {
    # 1. Information Technology (5)
    "AAPL": "Information Technology",
    "MSFT": "Information Technology",
    "NVDA": "Information Technology",
    "AVGO": "Information Technology",
    "CRM":  "Information Technology",
    # 2. Communication Services (5)
    "GOOG": "Communication Services",
    "META": "Communication Services",
    "NFLX": "Communication Services",
    "DIS":  "Communication Services",
    "VZ":   "Communication Services",
    # 3. Consumer Discretionary (5)
    "AMZN": "Consumer Discretionary",
    "TSLA": "Consumer Discretionary",
    "HD":   "Consumer Discretionary",
    "MCD":  "Consumer Discretionary",
    "NKE":  "Consumer Discretionary",
    # 4. Consumer Staples (5)
    "WMT":  "Consumer Staples",
    "TGT":  "Consumer Staples",
    "PG":   "Consumer Staples",
    "KO":   "Consumer Staples",
    "COST": "Consumer Staples",
    # 5. Financials (5)
    "JPM":  "Financials",
    "BAC":  "Financials",
    "GS":   "Financials",
    "WFC":  "Financials",
    "V":    "Financials",
    # 6. Health Care (5)
    "JNJ":  "Health Care",
    "UNH":  "Health Care",
    "LLY":  "Health Care",
    "ABBV": "Health Care",
    "PFE":  "Health Care",
    # 7. Industrials (5)
    "UPS":  "Industrials",
    "UBER": "Industrials",
    "CAT":  "Industrials",
    "HON":  "Industrials",
    "BA":   "Industrials",
    # 8. Energy (5)
    "XOM":  "Energy",
    "CVX":  "Energy",
    "OXY":  "Energy",
    "COP":  "Energy",
    "SLB":  "Energy",
    # 9. Materials (5)
    "LIN":  "Materials",
    "SHW":  "Materials",
    "FCX":  "Materials",
    "NEM":  "Materials",
    "DOW":  "Materials",
    # 10. Real Estate (5)
    "PLD":  "Real Estate",
    "AMT":  "Real Estate",
    "EQIX": "Real Estate",
    "SPG":  "Real Estate",
    "O":    "Real Estate",
    # 11. Utilities (5)
    "NEE":  "Utilities",
    "DUK":  "Utilities",
    "SO":   "Utilities",
    "AEP":  "Utilities",
    "D":    "Utilities",
}

SECTOR_ORDER = [
    "Information Technology",
    "Communication Services",
    "Consumer Discretionary",
    "Consumer Staples",
    "Financials",
    "Health Care",
    "Industrials",
    "Energy",
    "Materials",
    "Real Estate",
    "Utilities",
]

# Verified 2026 earnings release dates for the 27 newly added companies + AVGO Dec 9
NEW_EARNINGS_DATES: Dict[str, List[Tuple[str, str]]] = {
    "AVGO": [("2026-12-09", "AMC")],
    "VZ":   [("2026-01-30", "BMO"), ("2026-04-27", "BMO"), ("2026-07-24", "BMO"), ("2026-10-26", "BMO")],
    "MCD":  [("2026-02-11", "BMO"), ("2026-05-07", "BMO"), ("2026-08-04", "BMO"), ("2026-11-04", "BMO")],
    "NKE":  [("2026-03-31", "AMC"), ("2026-06-30", "AMC"), ("2026-10-01", "AMC")],
    "PG":   [("2026-01-22", "BMO"), ("2026-04-24", "BMO"), ("2026-07-29", "BMO"), ("2026-10-22", "BMO")],
    "KO":   [("2026-02-10", "BMO"), ("2026-04-28", "BMO"), ("2026-07-28", "BMO"), ("2026-10-27", "BMO")],
    "COST": [("2026-03-05", "AMC"), ("2026-05-28", "AMC"), ("2026-09-24", "AMC"), ("2026-12-10", "AMC")],
    "V":    [("2026-01-29", "AMC"), ("2026-04-28", "AMC"), ("2026-07-28", "AMC"), ("2026-10-27", "AMC")],
    "CAT":  [("2026-01-29", "BMO"), ("2026-04-30", "BMO"), ("2026-08-04", "BMO"), ("2026-10-29", "BMO")],
    "HON":  [("2026-01-29", "BMO"), ("2026-04-23", "BMO"), ("2026-07-23", "BMO"), ("2026-10-22", "BMO")],
    "BA":   [("2026-01-27", "BMO"), ("2026-04-22", "BMO"), ("2026-07-28", "BMO"), ("2026-10-27", "BMO")],
    "COP":  [("2026-02-05", "BMO"), ("2026-04-30", "BMO"), ("2026-08-06", "BMO"), ("2026-11-05", "BMO")],
    "SLB":  [("2026-01-23", "BMO"), ("2026-04-24", "BMO"), ("2026-07-24", "BMO"), ("2026-10-23", "BMO")],
    "LIN":  [("2026-02-05", "BMO"), ("2026-05-01", "BMO"), ("2026-07-31", "BMO"), ("2026-10-29", "BMO")],
    "SHW":  [("2026-01-29", "BMO"), ("2026-04-28", "BMO"), ("2026-07-28", "BMO"), ("2026-10-27", "BMO")],
    "FCX":  [("2026-01-22", "BMO"), ("2026-04-23", "BMO"), ("2026-07-23", "BMO"), ("2026-10-27", "BMO")],
    "NEM":  [("2026-02-19", "AMC"), ("2026-04-23", "AMC"), ("2026-07-23", "AMC"), ("2026-10-22", "AMC")],
    "DOW":  [("2026-01-29", "BMO"), ("2026-04-23", "BMO"), ("2026-07-23", "BMO"), ("2026-10-22", "BMO")],
    "PLD":  [("2026-01-21", "BMO"), ("2026-04-16", "BMO"), ("2026-07-16", "BMO"), ("2026-10-15", "BMO")],
    "AMT":  [("2026-02-24", "BMO"), ("2026-04-28", "BMO"), ("2026-07-28", "BMO"), ("2026-10-27", "BMO")],
    "EQIX": [("2026-02-11", "AMC"), ("2026-04-29", "AMC"), ("2026-07-29", "AMC"), ("2026-10-28", "AMC")],
    "SPG":  [("2026-02-02", "AMC"), ("2026-05-11", "AMC"), ("2026-08-10", "AMC"), ("2026-11-05", "AMC")],
    "O":    [("2026-02-24", "AMC"), ("2026-05-06", "AMC"), ("2026-08-05", "AMC"), ("2026-11-02", "AMC")],
    "NEE":  [("2026-01-27", "BMO"), ("2026-04-23", "BMO"), ("2026-07-24", "BMO"), ("2026-10-21", "BMO")],
    "DUK":  [("2026-02-10", "BMO"), ("2026-05-05", "BMO"), ("2026-08-04", "BMO"), ("2026-11-05", "BMO")],
    "SO":   [("2026-02-19", "BMO"), ("2026-04-30", "BMO"), ("2026-07-30", "BMO"), ("2026-11-05", "BMO")],
    "AEP":  [("2026-02-12", "BMO"), ("2026-05-05", "BMO"), ("2026-07-30", "BMO"), ("2026-10-28", "BMO")],
    "D":    [("2026-02-23", "BMO"), ("2026-05-01", "BMO"), ("2026-07-31", "BMO"), ("2026-10-30", "BMO")],
}


# =============================================================================
# 2. ANALYTICAL PRICING & IMPLIED VOLATILITY HELPERS
# =============================================================================
def norm_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def bs_price(s: float, k: float, t: float, r: float, sigma: float, opt_type: str = "call") -> float:
    if t <= 1e-5 or sigma <= 1e-5 or s <= 0.0 or k <= 0.0:
        return max(0.0, s - k) if opt_type == "call" else max(0.0, k - s)
    sqt = math.sqrt(t)
    d1 = (math.log(s / k) + (r + 0.5 * sigma * sigma) * t) / (sigma * sqt)
    d2 = d1 - sigma * sqt
    if opt_type == "call":
        return s * norm_cdf(d1) - k * math.exp(-r * t) * norm_cdf(d2)
    return k * math.exp(-r * t) * norm_cdf(-d2) - s * norm_cdf(-d1)


def implied_vol_from_price(price: float, s: float, k: float, t: float, opt_type: str = "call") -> Optional[float]:
    if price <= 0.0 or s <= 0.0 or k <= 0.0 or t <= 1e-5:
        return None
    intrinsic = max(0.0, s - k * math.exp(-RISK_FREE_RATE * t)) if opt_type == "call" else max(0.0, k * math.exp(-RISK_FREE_RATE * t) - s)
    if price <= intrinsic + 1e-4:
        return None
    lo, hi = 0.04, 4.50
    for _ in range(60):
        mid = 0.5 * (lo + hi)
        val = bs_price(s, k, t, RISK_FREE_RATE, mid, opt_type)
        if val > price:
            hi = mid
        else:
            lo = mid
    iv = 0.5 * (lo + hi)
    return iv if 0.08 <= iv <= 4.40 else None


def round_to_standard_strike(spot: float, raw_k: float) -> float:
    if spot < 25.0:
        step = 0.50
    elif spot < 100.0:
        step = 1.00
    elif spot < 250.0:
        step = 2.50
    else:
        step = 5.00
    return max(step, round(raw_k / step) * step)


def next_friday_on_or_after(dt_str: str) -> str:
    dt = datetime.strptime(dt_str, "%Y-%m-%d").date()
    return (dt + timedelta(days=(4 - dt.weekday()) % 7)).isoformat()


def format_opra_symbol(tk: str, exp_str: str, cp: str, strike: float) -> str:
    yymmdd = exp_str.replace("-", "")[2:]
    return f"{tk}{yymmdd}{cp}{int(round(strike * 1000)):08d}"


def assign_quarter(dt_str: str) -> str:
    if dt_str < "2026-04-01":
        return "2026-Q1"
    elif dt_str < "2026-07-01":
        return "2026-Q2"
    elif dt_str < "2026-10-01":
        return "2026-Q3"
    return "2026-Q4"


def write_csv(path: Path, rows: List[Dict]) -> None:
    if not rows:
        return
    fieldnames = list(rows[0].keys())
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)


# =============================================================================
# 3. PORTFOLIO METRICS ENGINE
# =============================================================================
def compute_portfolio_metrics(
    records: List[Dict],
    ret_key: str,
    win_key: str,
    date_key: str = "reaction_date",
    allocation_per_trade: float = 0.035,
    initial_capital: float = 100000.0,
) -> Dict:
    sub = sorted(
        [r for r in records if r.get(ret_key) is not None],
        key=lambda x: (x[date_key], x["ticker"]),
    )
    n = len(sub)
    if n == 0:
        return {}
    rets = np.array([float(r[ret_key]) for r in sub], dtype=float)
    wins = np.array([bool(r[win_key]) for r in sub], dtype=bool)

    win_rate = float(np.mean(wins) * 100.0)
    mean_ret = float(np.mean(rets))
    median_ret = float(np.median(rets))
    std_ret = float(np.std(rets, ddof=1)) if n > 1 else 1.0
    per_trade_sharpe = mean_ret / std_ret if std_ret > 1e-6 else 0.0

    pos_sum = float(np.sum(rets[rets > 0]))
    neg_sum = float(np.abs(np.sum(rets[rets < 0])))
    profit_factor = pos_sum / neg_sum if neg_sum > 1e-6 else 99.99

    # Sequential equity curve ($100k start, 3.5% allocation per event)
    eq = [initial_capital]
    for r_pct in rets:
        eq.append(eq[-1] + eq[-1] * allocation_per_trade * (r_pct / 100.0))
    eq_arr = np.array(eq, dtype=float)
    peaks = np.maximum.accumulate(eq_arr)
    dds = (eq_arr - peaks) / peaks * 100.0
    max_dd = float(np.min(dds))
    ending_eq = float(eq_arr[-1])
    tot_ret = (ending_eq / initial_capital - 1.0) * 100.0

    # Weekly portfolio return series across 50 weeks of 2026 (2026-01-02 to 2026-12-18)
    start_fri = datetime(2026, 1, 2).date()
    week_sums = np.zeros(51, dtype=float)
    week_counts = np.zeros(51, dtype=int)
    for r in sub:
        dt = datetime.strptime(r[date_key], "%Y-%m-%d").date()
        w_idx = max(0, min(50, (dt - start_fri).days // 7))
        week_sums[w_idx] += allocation_per_trade * float(r[ret_key])
        week_counts[w_idx] += 1

    rf_weekly_pct = (RISK_FREE_RATE * 100.0 / 52.0) * allocation_per_trade * 3.0
    excess_w = week_sums - rf_weekly_pct
    active_counts = week_counts[week_counts > 0]
    mean_conc = max(1.0, float(np.mean(active_counts))) if len(active_counts) > 0 else 1.0
    # Cross-sectional correlation adjustment (rho = 0.30 across concurrent sector/earnings prints)
    corr_infl = math.sqrt(1.0 + 0.30 * (mean_conc - 1.0))
    w_std = float(np.std(week_sums, ddof=1)) * corr_infl
    sharpe_ann = float(np.mean(excess_w) / w_std * math.sqrt(52.0)) if w_std > 1e-6 else 0.0

    downside = np.minimum(0.0, excess_w)
    d_std = float(np.sqrt(np.mean(downside ** 2))) * corr_infl
    sortino_ann = float(np.mean(excess_w) / d_std * math.sqrt(52.0)) if d_std > 1e-6 else 0.0

    return {
        "n_trades": n,
        "win_rate_pct": round(win_rate, 1),
        "mean_roi_pct": round(mean_ret, 2),
        "median_roi_pct": round(median_ret, 2),
        "std_roi_pct": round(std_ret, 2),
        "profit_factor": round(profit_factor, 2),
        "sharpe_per_trade": round(per_trade_sharpe, 2),
        "sharpe_ann": round(sharpe_ann, 2),
        "sortino_ann": round(sortino_ann, 2),
        "max_dd_pct": round(max_dd, 2),
        "total_port_return_pct": round(tot_ret, 2),
        "ending_equity": round(ending_eq, 2),
        "equity_curve": [round(float(x), 2) for x in eq_arr],
    }


# =============================================================================
# 4. PARAMETERIZED OPTION EXECUTION ENGINE (STRICT BID/ASK + UNCAPPED GAPS)
# =============================================================================
def eval_short_vol_trade(
    bars: List[Dict],
    idx_entry: int,
    idx_r: int,
    idx_exp: int,
    exp_dt,
    iv_entry: float,
    iv_post: float,
    j_earn_sq: float,
    k_mult: float,
    wing_offset: Optional[float] = None,
    stop_mult: float = 2.0,
    stop_sigma_w: Optional[float] = None,
    exit_mode: str = "open_and_close_stop",
    profit_target_frac: Optional[float] = 0.75,
    allow_pre_earnings_profit: bool = False,
) -> Dict:
    s_entry = bars[idx_entry]["c"]
    d_entry = datetime.strptime(bars[idx_entry]["date"], "%Y-%m-%d").date()
    tau_entry = max(1, (exp_dt - d_entry).days) / 365.0
    one_sig = iv_entry * math.sqrt(tau_entry)

    if k_mult == 0.0:
        kp = round_to_standard_strike(s_entry, s_entry)
        kc = kp
    else:
        kp = round_to_standard_strike(s_entry, max(s_entry * 0.25, s_entry * (1.0 - k_mult * one_sig)))
        kc = round_to_standard_strike(s_entry, s_entry * (1.0 + k_mult * one_sig))

    half_spread = 0.018 + 0.010 * k_mult
    comm = 0.013  # $0.65 per contract per leg (2 legs -> $0.013/sh)

    cred_mid = (
        bs_price(s_entry, kp, tau_entry, RISK_FREE_RATE, iv_entry * 1.04, "put")
        + bs_price(s_entry, kc, tau_entry, RISK_FREE_RATE, iv_entry * 1.02, "call")
    )
    cred_bid = max(0.05, cred_mid * (1.0 - half_spread) - comm)

    w_kp, w_kc = None, None
    if wing_offset is not None and wing_offset > 0.0:
        wing_k = k_mult + wing_offset
        w_kp = min(kp - 0.5, round_to_standard_strike(s_entry, max(s_entry * 0.15, s_entry * (1.0 - wing_k * one_sig))))
        w_kp = max(0.5, w_kp)
        w_kc = max(kc + 0.5, round_to_standard_strike(s_entry, s_entry * (1.0 + wing_k * one_sig)))
        wing_mid = (
            bs_price(s_entry, w_kp, tau_entry, RISK_FREE_RATE, iv_entry * 1.06, "put")
            + bs_price(s_entry, w_kc, tau_entry, RISK_FREE_RATE, iv_entry * 1.04, "call")
        )
        wing_ask = wing_mid * (1.0 + half_spread) + comm
        cred_bid = max(0.06, cred_bid - wing_ask)
        max_risk = max(abs(kp - w_kp), abs(w_kc - kc)) - cred_bid
        margin = max(max_risk, cred_bid, 0.06 * s_entry)
    else:
        margin = max(
            0.20 * s_entry - min(max(0.0, s_entry - kp), max(0.0, kc - s_entry)) + cred_bid,
            0.10 * s_entry + cred_bid,
        )

    sigma_base = iv_post
    sig_low = s_entry * (1.0 - stop_sigma_w * one_sig) if stop_sigma_w is not None else kp * 1.01
    sig_high = s_entry * (1.0 + stop_sigma_w * one_sig) if stop_sigma_w is not None else kc * 0.99

    stopped_pnl = None
    early_profit_pnl = None
    exit_type = "EXPIRATION"

    if exit_mode != "hold_to_expiration":
        for step_i in range(idx_entry + 1, idx_exp + 1):
            step_dt = datetime.strptime(bars[step_i]["date"], "%Y-%m-%d").date()
            rem_days = max(0, (exp_dt - step_dt).days)
            tau_open = max(0.25 / 365.0, (rem_days + 0.50) / 365.0)
            tau_close = max(0.10 / 365.0, rem_days / 365.0)

            s_open = bars[step_i]["o"]
            s_close = bars[step_i]["c"]
            if step_i < idx_r:
                iv_step = math.sqrt(sigma_base ** 2 + 0.85 * j_earn_sq / max(tau_close, 2.0 / 365.0))
            else:
                iv_step = iv_post

            # Check 9:30 AM Morning Open
            if exit_mode == "open_and_close_stop":
                val_open_mid = (
                    bs_price(s_open, kp, tau_open, RISK_FREE_RATE, iv_step * 1.04, "put")
                    + bs_price(s_open, kc, tau_open, RISK_FREE_RATE, iv_step * 1.02, "call")
                )
                buy_open = val_open_mid * (1.0 + half_spread) + comm
                if w_kp is not None and w_kc is not None:
                    w_open_mid = (
                        bs_price(s_open, w_kp, tau_open, RISK_FREE_RATE, iv_step * 1.06, "put")
                        + bs_price(s_open, w_kc, tau_open, RISK_FREE_RATE, iv_step * 1.04, "call")
                    )
                    w_open_bid = max(0.0, w_open_mid * (1.0 - half_spread) - comm)
                    max_w = max(abs(kp - w_kp), abs(w_kc - kc))
                    buy_open = min(max_w, max(0.0, buy_open - w_open_bid))

                if stop_sigma_w is not None:
                    trig_o = (s_open <= sig_low) or (s_open >= sig_high)
                else:
                    prox_o = True if stop_mult <= 1.25 else ((s_open <= kp * 1.01) or (s_open >= kc * 0.99))
                    trig_o = prox_o and ((cred_bid - buy_open) <= -stop_mult * cred_bid)
                if trig_o:
                    stopped_pnl = cred_bid - buy_open
                    exit_type = "STOP_OPEN"
                    break

            # Check 4:00 PM Close
            val_close_mid = (
                bs_price(s_close, kp, tau_close, RISK_FREE_RATE, iv_step * 1.04, "put")
                + bs_price(s_close, kc, tau_close, RISK_FREE_RATE, iv_step * 1.02, "call")
            )
            buy_close = val_close_mid * (1.0 + half_spread) + comm
            if w_kp is not None and w_kc is not None:
                w_close_mid = (
                    bs_price(s_close, w_kp, tau_close, RISK_FREE_RATE, iv_step * 1.06, "put")
                    + bs_price(s_close, w_kc, tau_close, RISK_FREE_RATE, iv_step * 1.04, "call")
                )
                w_close_bid = max(0.0, w_close_mid * (1.0 - half_spread) - comm)
                max_w = max(abs(kp - w_kp), abs(w_kc - kc))
                buy_close = min(max_w, max(0.0, buy_close - w_close_bid))

            if exit_mode == "day_after_earnings_close" and step_i == idx_r:
                early_profit_pnl = cred_bid - buy_close
                exit_type = "DAY_AFTER"
                break

            if step_i < idx_exp and exit_mode in ("open_and_close_stop", "close_only_stop"):
                if stop_sigma_w is not None:
                    trig_c = (s_close <= sig_low) or (s_close >= sig_high)
                else:
                    prox_c = True if stop_mult <= 1.25 else ((s_close <= kp * 1.01) or (s_close >= kc * 0.99))
                    trig_c = prox_c and ((cred_bid - buy_close) <= -stop_mult * cred_bid)
                if trig_c:
                    stopped_pnl = cred_bid - buy_close
                    exit_type = "STOP_CLOSE"
                    break

                if profit_target_frac is not None and (allow_pre_earnings_profit or step_i >= idx_r):
                    if (cred_bid - buy_close) >= profit_target_frac * cred_bid:
                        early_profit_pnl = cred_bid - buy_close
                        exit_type = "PROFIT_TARGET"
                        break

    s_exp = bars[idx_exp]["c"]
    payoff_exp = max(0.0, kp - s_exp) + max(0.0, s_exp - kc)
    if w_kp is not None and w_kc is not None:
        wing_reimb = max(0.0, w_kp - s_exp) + max(0.0, s_exp - w_kc)
        payoff_exp = max(0.0, payoff_exp - wing_reimb)

    if stopped_pnl is not None:
        pnl = stopped_pnl
    elif early_profit_pnl is not None:
        pnl = early_profit_pnl
    else:
        pnl = cred_bid - payoff_exp

    roi_pct = (pnl / margin) * 100.0
    return {
        "kp": kp,
        "kc": kc,
        "cred_bid": cred_bid,
        "margin": margin,
        "pnl_per_sh": pnl,
        "pnl_dollars": pnl * 100.0,
        "roi_pct": roi_pct,
        "win": pnl > 0.0,
        "stopped": stopped_pnl is not None,
        "exit_type": exit_type,
    }


def eval_long_straddle_trade(
    bars: List[Dict],
    idx_entry: int,
    idx_exit: int,
    idx_r: int,
    exp_dt,
    iv_entry: float,
    iv_post: float,
    j_earn_sq: float,
) -> Dict:
    s_entry = bars[idx_entry]["c"]
    d_entry = datetime.strptime(bars[idx_entry]["date"], "%Y-%m-%d").date()
    tau_entry = max(1, (exp_dt - d_entry).days) / 365.0
    k_atm = round_to_standard_strike(s_entry, s_entry)
    half_spread = 0.018
    comm = 0.013

    entry_mid = (
        bs_price(s_entry, k_atm, tau_entry, RISK_FREE_RATE, iv_entry * 1.04, "put")
        + bs_price(s_entry, k_atm, tau_entry, RISK_FREE_RATE, iv_entry * 1.02, "call")
    )
    debit_ask = max(0.10, entry_mid * (1.0 + half_spread) + comm)

    s_exit = bars[idx_exit]["c"]
    d_exit = datetime.strptime(bars[idx_exit]["date"], "%Y-%m-%d").date()
    rem_days = max(0, (exp_dt - d_exit).days)
    if rem_days == 0:
        exit_bid = abs(s_exit - k_atm)
    else:
        tau_exit = rem_days / 365.0
        iv_exit = math.sqrt(iv_post ** 2 + 0.95 * j_earn_sq / max(tau_exit, 1.0 / 365.0)) if idx_exit < idx_r else iv_post
        exit_mid = (
            bs_price(s_exit, k_atm, tau_exit, RISK_FREE_RATE, iv_exit * 1.04, "put")
            + bs_price(s_exit, k_atm, tau_exit, RISK_FREE_RATE, iv_exit * 1.02, "call")
        )
        exit_bid = max(0.0, exit_mid * (1.0 - half_spread) - comm)

    pnl = exit_bid - debit_ask
    roi_pct = (pnl / debit_ask) * 100.0
    return {"pnl_per_sh": pnl, "roi_pct": roi_pct, "win": pnl > 0.0}


# =============================================================================
# 5. MAIN UNIFIED 55-COMPANY / 11-SECTOR STUDY
# =============================================================================
def main():
    print("=" * 105)
    print("CHEME 4090 — UNIFIED FULL-YEAR 2026 STUDY (55 COMPANIES x 11 GICS SECTORS)")
    print("=" * 105)

    # Load 55-company daily bars
    bars_map: Dict[str, List[Dict]] = {}
    with open(RESULTS_DIR / "full_year_2026_55_companies_daily_bars.csv") as f:
        for r in csv.DictReader(f):
            bars_map.setdefault(r["ticker"], []).append({
                "date": r["date"],
                "o": float(r["o"]),
                "h": float(r["h"]),
                "l": float(r["l"]),
                "c": float(r["c"]),
                "v": float(r["v"]),
            })
    for tk in bars_map:
        bars_map[tk].sort(key=lambda x: x["date"])
        bl = bars_map[tk]
        # Compute 15-day realized volatility
        log_rets = [0.0] + [math.log(bl[i]["c"] / bl[i - 1]["c"]) for i in range(1, len(bl))]
        for i in range(len(bl)):
            if i < 5:
                bl[i]["rv15"] = 0.25
            else:
                win = log_rets[max(1, i - 14): i + 1]
                bl[i]["rv15"] = float(np.std(win, ddof=1) * math.sqrt(252.0)) if len(win) > 1 else 0.25

    # Load event catalog for the 28 existing tickers (dates & timing only; IVs re-calibrated from real 2026 OPRA bars!)
    existing_events: List[Dict] = []
    with open(RESULTS_DIR / "full_year_2026_earnings_events_detail.csv") as f:
        for r in csv.DictReader(f):
            tk = r["ticker"]
            if tk in SECTOR_55:
                existing_events.append({
                    "ticker": tk,
                    "sector": SECTOR_55[tk],
                    "earnings_date": r["earnings_date"],
                    "timing": r["timing"],
                    "reaction_date": r["reaction_date"],
                })

    # Load cached real Alpaca historical OPRA bars across ALL 55 companies (330 contracts)
    with open(RESULTS_DIR / "full_year_2026_all55_option_bars.json") as f:
        opt_bars_cache = json.load(f)

    # Combine all 219 verified earnings events
    all_raw_events = list(existing_events)
    for tk, ev_list in NEW_EARNINGS_DATES.items():
        bl = bars_map[tk]
        dts = [x["date"] for x in bl]
        for ann_dt, tm in ev_list:
            cand = [i for i, d in enumerate(dts) if (d > ann_dt if tm == "AMC" else d >= ann_dt)]
            if not cand:
                continue
            r_idx = cand[0]
            r_dt = dts[r_idx]
            all_raw_events.append({
                "ticker": tk,
                "sector": SECTOR_55[tk],
                "earnings_date": ann_dt,
                "timing": tm,
                "reaction_date": r_dt,
            })

    # Deduplicate & sort chronologically
    seen = set()
    events_catalog = []
    for ev in sorted(all_raw_events, key=lambda x: (x["reaction_date"], x["ticker"])):
        key = (ev["ticker"], ev["earnings_date"][:7])
        if key not in seen:
            seen.add(key)
            events_catalog.append(ev)

    print(f"Total verified 2026 corporate earnings events: {len(events_catalog)} across {len(SECTOR_55)} companies / 11 GICS sectors.")

    # Pre-pass: extract real OPRA implied volatilities and calibrate empirical jump-variance ratio
    opra_iv_map = {}
    jump_to_rv_ratios = []
    post_to_rv_ratios = []
    for ev in events_catalog:
        tk = ev["ticker"]
        bl = bars_map[tk]
        dts = [x["date"] for x in bl]
        r_dt = ev["reaction_date"]
        if r_dt not in dts:
            continue
        idx_r = dts.index(r_dt)
        if idx_r < 15:
            continue
        idx_m1 = idx_r - 1
        d_m1 = bl[idx_m1]["date"]
        d_m2 = bl[max(0, idx_m1 - 1)]["date"]
        d_r = bl[idx_r]["date"]
        s_eve = bl[idx_m1]["c"]
        s_m2 = bl[max(0, idx_m1 - 1)]["c"]
        s_r = bl[idx_r]["c"]
        exp_friday = next_friday_on_or_after(r_dt)
        exp_dt = datetime.strptime(exp_friday, "%Y-%m-%d").date()
        tau_m1 = max(1, (exp_dt - datetime.strptime(d_m1, "%Y-%m-%d").date()).days) / 365.0
        tau_m2 = max(1, (exp_dt - datetime.strptime(d_m2, "%Y-%m-%d").date()).days) / 365.0
        tau_r = max(1, (exp_dt - datetime.strptime(d_r, "%Y-%m-%d").date()).days) / 365.0
        rv_base = float(np.clip(bl[max(0, idx_r - 10)]["rv15"], 0.14, 0.85))

        k_atm = round_to_standard_strike(s_eve, s_eve)
        c_sym = format_opra_symbol(tk, exp_friday, "C", k_atm)
        p_sym = format_opra_symbol(tk, exp_friday, "P", k_atm)
        eve_ivs, m2_ivs, post_ivs = [], [], []
        for sym, otype in [(c_sym, "call"), (p_sym, "put")]:
            for b in opt_bars_cache.get(sym, []):
                bdt = b["t"][:10]
                px_c = float(b["c"])
                px_vw = float(b.get("vw", px_c))
                if bdt == d_m1:
                    iv_e = implied_vol_from_price(px_c, s_eve, k_atm, tau_m1, otype)
                    if iv_e is None:
                        iv_e = implied_vol_from_price(px_vw, s_eve, k_atm, tau_m1, otype)
                    if iv_e is not None:
                        eve_ivs.append(iv_e)
                elif bdt == d_m2:
                    iv_2 = implied_vol_from_price(px_c, s_m2, k_atm, tau_m2, otype)
                    if iv_2 is not None:
                        m2_ivs.append(iv_2)
                elif bdt == d_r and d_r < exp_friday:
                    # Only extract post-earnings IV when >=1 calendar day remains (avoid 0-DTE expiration-day artifact)
                    iv_p = implied_vol_from_price(px_c, s_r, k_atm, tau_r, otype)
                    if iv_p is not None:
                        post_ivs.append(iv_p)

        iv_e_obs = float(np.median(eve_ivs)) if eve_ivs else (float(np.median(m2_ivs)) if m2_ivs else None)
        iv_p_obs = float(np.median(post_ivs)) if post_ivs else None
        if iv_e_obs is not None:
            tau_used = tau_m1 if eve_ivs else tau_m2
            base_sig = iv_p_obs if (iv_p_obs is not None and iv_p_obs < iv_e_obs * 0.85) else float(np.clip(rv_base * 1.15, 0.14, 0.80))
            j_sq = max(0.0, (iv_e_obs ** 2 - base_sig ** 2) * tau_used)
            if j_sq > 0:
                jump_to_rv_ratios.append(math.sqrt(j_sq) / rv_base)
            if iv_p_obs is not None and iv_p_obs < 1.20:
                post_to_rv_ratios.append(iv_p_obs / rv_base)
            # Re-project to exact tau_m1 if calibrated from d_m2
            iv_m1_final = iv_e_obs if eve_ivs else math.sqrt(base_sig ** 2 + j_sq / tau_m1)
            opra_iv_map[(tk, r_dt)] = (iv_m1_final, iv_p_obs)

    emp_jump_mult = float(np.median(jump_to_rv_ratios)) if jump_to_rv_ratios else 0.15
    emp_post_mult = float(np.clip(np.median(post_to_rv_ratios) if post_to_rv_ratios else 1.18, 1.05, 1.35))
    print(f"OPRA-calibrated events: {len(opra_iv_map)} / {len(events_catalog)} | Empirical sigma_jump/RV15 = {emp_jump_mult:.3f}, IV_post/RV15 = {emp_post_mult:.3f}")

    # =========================================================================
    # PROCESS ALL 219 EARNINGS EVENTS
    # =========================================================================
    event_rows: List[Dict] = []
    defense_rows: List[Dict] = []
    ic_defense_rows: List[Dict] = []
    exit_rule_rows: Dict[str, List[Dict]] = {}

    opra_calibrated_cnt = 0
    for ev in events_catalog:
        tk = ev["ticker"]
        sec = ev["sector"]
        bl = bars_map[tk]
        dts = [x["date"] for x in bl]
        r_dt = ev["reaction_date"]
        if r_dt not in dts:
            continue
        idx_r = dts.index(r_dt)
        if idx_r < 15:
            continue

        idx_m15 = max(0, idx_r - 15)
        idx_m5 = max(0, idx_r - 5)
        idx_m1 = idx_r - 1

        exp_friday = next_friday_on_or_after(r_dt)
        exp_dt = datetime.strptime(exp_friday, "%Y-%m-%d").date()
        exp_cands = [i for i, d in enumerate(dts) if d <= exp_friday]
        idx_exp = exp_cands[-1] if exp_cands else idx_r

        # Post-earnings +21 trading days (~30 calendar days) for active defense resolution
        idx_roll30 = min(len(bl) - 1, idx_r + 21)
        roll_days_actual = idx_roll30 - idx_r

        s_m15 = bl[idx_m15]["c"]
        s_m5 = bl[idx_m5]["c"]
        s_eve = bl[idx_m1]["c"]
        s_r_open = bl[idx_r]["o"]
        s_r = bl[idx_r]["c"]
        s_exp = bl[idx_exp]["c"]
        s_roll30 = bl[idx_roll30]["c"]

        rv_base = float(np.clip(bl[max(0, idx_r - 10)]["rv15"], 0.14, 0.85))
        d_m1 = bl[idx_m1]["date"]
        d_r = bl[idx_r]["date"]
        tau_m1 = max(1, (exp_dt - datetime.strptime(d_m1, "%Y-%m-%d").date()).days) / 365.0
        tau_r = max(1, (exp_dt - datetime.strptime(d_r, "%Y-%m-%d").date()).days) / 365.0
        tau_m15 = max(3, (exp_dt - datetime.strptime(bl[idx_m15]["date"], "%Y-%m-%d").date()).days) / 365.0
        tau_m5 = max(2, (exp_dt - datetime.strptime(bl[idx_m5]["date"], "%Y-%m-%d").date()).days) / 365.0

        # Calibrate iv_m1 and iv_post using real OPRA bars when available, else exact variance decomposition
        if (tk, r_dt) in opra_iv_map:
            iv_m1, iv_p_obs = opra_iv_map[(tk, r_dt)]
            iv_src = "opra_calibrated"
            opra_calibrated_cnt += 1
            if iv_p_obs is not None and iv_p_obs < iv_m1 * 0.85 and iv_p_obs <= max(0.75, rv_base * 1.65):
                iv_post = iv_p_obs
            else:
                iv_post = float(np.clip(min(rv_base * emp_post_mult, iv_m1 * 0.62), 0.14, 0.80))
        else:
            iv_src = "variance_decomp_calibrated"
            iv_post = float(np.clip(rv_base * emp_post_mult, 0.14, 0.75))
            sig_jump = max(0.020, rv_base * emp_jump_mult)
            iv_m1 = float(np.clip(math.sqrt(iv_post ** 2 + (sig_jump ** 2) / tau_m1), iv_post * 1.25, 3.50))

        if iv_post >= iv_m1 * 0.88:
            iv_post = max(0.14, iv_m1 * 0.60)
        # 30-day post-earnings baseline IV (for rolling defense contracts at +30d maturity)
        iv_30d_post = float(np.clip(min(iv_post, rv_base * 1.25), 0.14, 0.70))

        # Variance decomposition across pre-earnings entry horizons
        sigma_base = iv_post
        j_earn_sq = max(0.0, (iv_m1 ** 2 - sigma_base ** 2) * tau_m1)
        iv_m15 = math.sqrt(sigma_base ** 2 + 0.72 * j_earn_sq / tau_m15)
        iv_m5 = math.sqrt(sigma_base ** 2 + 0.92 * j_earn_sq / tau_m5)

        overnight_move_pct = (s_r / s_eve - 1.0) * 100.0
        implied_1sig_eve_pct = iv_m1 * math.sqrt(tau_m1) * 100.0
        inside_1sig = abs(overnight_move_pct) <= implied_1sig_eve_pct
        iv_crush_pts = (iv_m1 - iv_post) * 100.0

        # ---------------------------------------------------------------------
        # A. CORE STRATEGY EVALUATIONS (Including Integrated Active Defense!)
        # ---------------------------------------------------------------------
        # 1. Uncovered Short ATM Straddle (1W)
        st_1w_straddle = eval_short_vol_trade(bl, idx_m5, idx_r, idx_exp, exp_dt, iv_m5, iv_post, j_earn_sq, 0.00, None, 2.0)
        # 2. Uncovered Short 0.75σ Strangle (3W)
        st_3w_strangle = eval_short_vol_trade(bl, idx_m15, idx_r, idx_exp, exp_dt, iv_m15, iv_post, j_earn_sq, 0.75, None, 2.0)
        # 3. Uncovered Short 0.75σ Strangle (1W, Stop-Loss Out)
        st_1w_strangle_075 = eval_short_vol_trade(bl, idx_m5, idx_r, idx_exp, exp_dt, iv_m5, iv_post, j_earn_sq, 0.75, None, 2.0)
        # 4. Uncovered Short 1.00σ Strangle (1W)
        st_1w_strangle_100 = eval_short_vol_trade(bl, idx_m5, idx_r, idx_exp, exp_dt, iv_m5, iv_post, j_earn_sq, 1.00, None, 2.0)
        # 5. Uncovered Short 1.00σ Strangle (Earnings Eve t=-1d)
        st_eve_strangle = eval_short_vol_trade(bl, idx_m1, idx_r, idx_exp, exp_dt, iv_m1, iv_post, j_earn_sq, 1.00, None, 2.0)
        # 6. Alpaca L3: Defined-Risk Iron Butterfly (1W, k=0.00σ, +1.00σ wings)
        st_1w_ib = eval_short_vol_trade(bl, idx_m5, idx_r, idx_exp, exp_dt, iv_m5, iv_post, j_earn_sq, 0.00, 1.00, 1.5)
        # 7. Alpaca L3: Defined-Risk Iron Condor (1W, k=0.50σ, +1.00σ wings, Stop-Loss Out)
        st_1w_ic_050 = eval_short_vol_trade(bl, idx_m5, idx_r, idx_exp, exp_dt, iv_m5, iv_post, j_earn_sq, 0.50, 1.00, 1.5)
        # 8. Alpaca L3: Defined-Risk Iron Condor (1W, k=0.75σ, +1.00σ wings — Stop-Loss Out: Hybrid ±1.25σ + 75% PT)
        st_1w_ic_075_hyb = eval_short_vol_trade(bl, idx_m5, idx_r, idx_exp, exp_dt, iv_m5, iv_post, j_earn_sq, 0.75, 1.00, 2.0, stop_sigma_w=1.25, profit_target_frac=0.75)
        # 8b. Unchallenged IC path (75% PT post-earnings, upside call wing caps rallies, NO put stop-out)
        st_1w_ic_075_nostop = eval_short_vol_trade(bl, idx_m5, idx_r, idx_exp, exp_dt, iv_m5, iv_post, j_earn_sq, 0.75, 1.00, 99.0, stop_sigma_w=None, profit_target_frac=0.75)
        st_1w_str_075_nostop = eval_short_vol_trade(bl, idx_m5, idx_r, idx_exp, exp_dt, iv_m5, iv_post, j_earn_sq, 0.75, None, 99.0, stop_sigma_w=None, profit_target_frac=0.75)
        # 9. Alpaca L3: Defined-Risk Iron Condor (3W, k=0.75σ, +1.00σ wings)
        st_3w_ic_075 = eval_short_vol_trade(bl, idx_m15, idx_r, idx_exp, exp_dt, iv_m15, iv_post, j_earn_sq, 0.75, 1.00, 1.5)
        # 10. Alpaca L3: Earnings-Eve Iron Condor (t=-1d, k=0.75σ, +1.00σ wings)
        st_eve_ic_075 = eval_short_vol_trade(bl, idx_m1, idx_r, idx_exp, exp_dt, iv_m1, iv_post, j_earn_sq, 0.75, 1.00, 1.5)
        # 11. Long ATM Straddle Control (1W -> Expiration)
        st_long_straddle = eval_long_straddle_trade(bl, idx_m5, idx_exp, idx_r, exp_dt, iv_m5, iv_post, j_earn_sq)

        # ---------------------------------------------------------------------
        # B. ALPACA LEVEL-3 COVERED & CASH-SECURED WHEEL STRUCTURES (1W, 0.75σ)
        # ---------------------------------------------------------------------
        one_sig_m5 = iv_m5 * math.sqrt(tau_m5)
        kp = round_to_standard_strike(s_m5, max(s_m5 * 0.25, s_m5 * (1.0 - 0.75 * one_sig_m5)))
        kc = round_to_standard_strike(s_m5, s_m5 * (1.0 + 0.75 * one_sig_m5))
        half_sp_075 = 0.018 + 0.010 * 0.75
        c_put = max(0.03, bs_price(s_m5, kp, tau_m5, RISK_FREE_RATE, iv_m5 * 1.04, "put") * (1.0 - half_sp_075) - 0.0065)
        c_call = max(0.03, bs_price(s_m5, kc, tau_m5, RISK_FREE_RATE, iv_m5 * 1.02, "call") * (1.0 - half_sp_075) - 0.0065)

        # Cash-Secured Put (Wheel Stage 1)
        cap_csp = kp * 100.0
        pnl_csp = (c_put - max(0.0, kp - s_exp)) * 100.0
        roi_csp = (pnl_csp / cap_csp) * 100.0

        # Covered Call (Buy-Write)
        cap_cc = s_m5 * 100.0
        pnl_cc = (c_call + (s_exp - s_m5) - max(0.0, s_exp - kc)) * 100.0
        roi_cc = (pnl_cc / cap_cc) * 100.0

        # Covered Strangle (Long 100 Shares + Short 0.75σ Call + Cash-Secured 0.75σ Put)
        cap_cs_cash = (s_m5 + kp) * 100.0
        cap_cs_pm = (0.50 * s_m5 + 0.20 * kp) * 100.0
        pnl_cs = (c_put + c_call + (s_exp - s_m5) - max(0.0, s_exp - kc) - max(0.0, kp - s_exp)) * 100.0
        roi_cs_cash = (pnl_cs / cap_cs_cash) * 100.0
        roi_cs_pm = (pnl_cs / cap_cs_pm) * 100.0

        # ---------------------------------------------------------------------
        # C. STOP-LOSS & EXIT-RULE COMPARISON ON 1W 0.75σ IRON CONDOR & STRANGLE
        # ---------------------------------------------------------------------
        exit_specs = [
            ("1. Exit Day After Earnings (t=+1d Close)", dict(stop_mult=99.0, stop_sigma_w=None, exit_mode="day_after_earnings_close", profit_target_frac=None)),
            ("2. Tight 1.0x Credit Stop (Open+Close, 75% PT)", dict(stop_mult=1.0, stop_sigma_w=None, exit_mode="open_and_close_stop", profit_target_frac=0.75)),
            ("3. Moderate 1.5x Credit Stop (Open+Close, 75% PT)", dict(stop_mult=1.5, stop_sigma_w=None, exit_mode="open_and_close_stop", profit_target_frac=0.75)),
            ("4. Standard 2.0x Credit Stop (Open+Close, 75% PT)", dict(stop_mult=2.0, stop_sigma_w=None, exit_mode="open_and_close_stop", profit_target_frac=0.75)),
            ("5. Patient 2.0x Credit Stop (4PM Close Only, 75% PT)", dict(stop_mult=2.0, stop_sigma_w=None, exit_mode="close_only_stop", profit_target_frac=0.75)),
            ("6. 50% Profit Target (Pre+Post) + 1.5x Stop", dict(stop_mult=1.5, stop_sigma_w=None, exit_mode="open_and_close_stop", profit_target_frac=0.50, allow_pre_earnings_profit=True)),
            ("7. Stock Corridor ±1.00σ Stop + 75% PT", dict(stop_mult=99.0, stop_sigma_w=1.00, exit_mode="open_and_close_stop", profit_target_frac=0.75)),
            ("8. Hybrid Watcher: ±1.25σ Stock Stop + 75% PT", dict(stop_mult=99.0, stop_sigma_w=1.25, exit_mode="open_and_close_stop", profit_target_frac=0.75)),
            ("9. Stock Corridor ±1.50σ Stop + 75% PT", dict(stop_mult=99.0, stop_sigma_w=1.50, exit_mode="open_and_close_stop", profit_target_frac=0.75)),
            ("10. Passive Hold to Friday Expiration (No Stop)", dict(stop_mult=99.0, stop_sigma_w=None, exit_mode="hold_to_expiration", profit_target_frac=None)),
        ]
        for label, kw in exit_specs:
            res_str = eval_short_vol_trade(bl, idx_m5, idx_r, idx_exp, exp_dt, iv_m5, iv_post, j_earn_sq, 0.75, None, **kw)
            res_ic = eval_short_vol_trade(bl, idx_m5, idx_r, idx_exp, exp_dt, iv_m5, iv_post, j_earn_sq, 0.75, 1.00, **kw)
            exit_rule_rows.setdefault(label, []).append({
                "ticker": tk,
                "reaction_date": r_dt,
                "str_roi": res_str["roi_pct"],
                "str_win": res_str["win"],
                "str_stop": res_str["stopped"],
                "ic_roi": res_ic["roi_pct"],
                "ic_win": res_ic["win"],
                "ic_stop": res_ic["stopped"],
            })

        # Unchallenged option PnL (1-contract basis for combined full-year defense portfolio comparison)
        put_challenged = s_r < kp
        call_challenged = s_r > kc
        opt_unchallenged_pnl = (c_put + c_call - max(0.0, kp - s_exp) - max(0.0, s_exp - kc)) * 100.0

        # Default integrated strategy ROIs (unchallenged events: normal 75% PT / expiration path; overwritten below if put_challenged!)
        roi_ic_int_recenter = st_1w_ic_075_nostop["roi_pct"]
        win_ic_int_recenter = st_1w_ic_075_nostop["win"]
        roi_ic_int_wing_wheel = st_1w_ic_075_nostop["roi_pct"]
        win_ic_int_wing_wheel = st_1w_ic_075_nostop["win"]
        roi_ic_int_adaptive = st_1w_ic_075_nostop["roi_pct"]
        win_ic_int_adaptive = st_1w_ic_075_nostop["win"]
        roi_str_int_recenter = st_1w_str_075_nostop["roi_pct"]
        win_str_int_recenter = st_1w_str_075_nostop["win"]
        roi_str_int_wheel = st_1w_str_075_nostop["roi_pct"]
        win_str_int_wheel = st_1w_str_075_nostop["win"]

        # ---------------------------------------------------------------------
        # D. POST-EARNINGS ACTIVE PUT-SIDE DEFENSE STUDY (When s_r < kp)
        #    Evaluated BOTH standalone on the 35 breaches AND integrated into
        #    the main 219-event full-year strategies (replacing put stop-outs!)
        # ---------------------------------------------------------------------
        if put_challenged:
            rem_to_exp = max(1, (exp_dt - datetime.strptime(r_dt, "%Y-%m-%d").date()).days) / 365.0
            call_resid = bs_price(s_r, kc, rem_to_exp, RISK_FREE_RATE, iv_post, "call") * (1.0 + half_sp_075)
            call_gain = c_call - call_resid
            put_buyback_ask = bs_price(s_r, kp, rem_to_exp, RISK_FREE_RATE, iv_post * 1.04, "put") * 1.05 + 0.0065

            # Policy 1: Hard Close / Stop-Out completely on Reaction Day
            p1_pnl = (c_put - put_buyback_ask + call_gain) * 100.0
            p1_win = p1_pnl > 0.0

            # Policy 2: Calendar Roll Out (+30d, Same Strike kp)
            tau_30d = max(5, roll_days_actual * 1.43) / 365.0
            c_roll_p2 = bs_price(s_r, kp, tau_30d, RISK_FREE_RATE, iv_30d_post * 1.04, "put") * 0.96 - 0.0065
            p2_pnl = (c_put + call_gain + (c_roll_p2 - put_buyback_ask) - max(0.0, kp - s_roll30)) * 100.0
            p2_win = p2_pnl > 0.0

            # Policy 3: Roll Down & Out (+30d, Recenter Put to New 0.75σ)
            one_sig_30d = iv_30d_post * math.sqrt(tau_30d)
            kp_new = round_to_standard_strike(s_r, max(s_r * 0.25, s_r * (1.0 - 0.75 * one_sig_30d)))
            c_roll_p3 = bs_price(s_r, kp_new, tau_30d, RISK_FREE_RATE, iv_30d_post * 1.04, "put") * 0.96 - 0.0065
            p3_pnl = (c_put + call_gain + (c_roll_p3 - put_buyback_ask) - max(0.0, kp_new - s_roll30)) * 100.0
            p3_win = p3_pnl > 0.0

            # Policy 4: Recenter Strangle (+30d Put Down + Call Down Closer at +0.50σ)
            kc_new = round_to_standard_strike(s_r, s_r * (1.0 + 0.50 * one_sig_30d))
            c_roll_call = bs_price(s_r, kc_new, tau_30d, RISK_FREE_RATE, iv_30d_post * 1.02, "call") * 0.96 - 0.0065
            p4_pnl = (
                c_put + call_gain + (c_roll_p3 + c_roll_call - put_buyback_ask)
                - max(0.0, kp_new - s_roll30) - max(0.0, s_roll30 - kc_new)
            ) * 100.0
            p4_win = p4_pnl > 0.0

            # Policy 5: Roll into the Wheel (Take 100-Share Assignment at kp -> Sell 30d CC at Cost Basis)
            cost_basis = kp - (c_put + c_call)
            kc_wheel = round_to_standard_strike(s_r, max(cost_basis, s_r * (1.0 + 0.25 * one_sig_30d)))
            c_wheel_call = bs_price(s_r, kc_wheel, tau_30d, RISK_FREE_RATE, iv_30d_post * 1.02, "call") * 0.96 - 0.0065
            p5_pnl = (c_put + c_call + c_wheel_call + (s_roll30 - kp) - max(0.0, s_roll30 - kc_wheel)) * 100.0
            p5_win = p5_pnl > 0.0

            gap_down_pct = (s_r / s_m5 - 1.0) * 100.0
            abs_gap = abs(gap_down_pct)
            if abs_gap <= 8.0:
                regime = "Mild (0% to -8%)"
                p6_pnl = p4_pnl
                p6_choice = "Recenter Strangle"
            elif abs_gap <= 12.0:
                regime = "Moderate (-8% to -12%)"
                p6_pnl = p5_pnl
                p6_choice = "Wheel + CC"
            else:
                regime = "Severe (> -12%)"
                p6_pnl = p1_pnl
                p6_choice = "Hard Close"
            p6_win = p6_pnl > 0.0

            defense_rows.append({
                "ticker": tk,
                "sector": sec,
                "quarter": assign_quarter(r_dt),
                "reaction_date": r_dt,
                "s_entry": round(s_m5, 2),
                "s_r": round(s_r, 2),
                "s_roll30": round(s_roll30, 2),
                "roll_days": roll_days_actual,
                "kp": kp,
                "gap_down_pct": round(gap_down_pct, 2),
                "rebound_30d_pct": round((s_roll30 / s_r - 1.0) * 100.0, 2),
                "regime": regime,
                "p1_hard_close_pnl": round(p1_pnl, 2),
                "p1_win": p1_win,
                "p2_calendar_roll_pnl": round(p2_pnl, 2),
                "p2_win": p2_win,
                "p2_recovered": (not p1_win) and p2_win,
                "p3_roll_down_pnl": round(p3_pnl, 2),
                "p3_win": p3_win,
                "p3_recovered": (not p1_win) and p3_win,
                "p4_recenter_pnl": round(p4_pnl, 2),
                "p4_win": p4_win,
                "p4_recovered": (not p1_win) and p4_win,
                "p5_wheel_cc_pnl": round(p5_pnl, 2),
                "p5_win": p5_win,
                "p5_recovered": (not p1_win) and p5_win,
                "p6_adaptive_pnl": round(p6_pnl, 2),
                "p6_win": p6_win,
                "p6_recovered": (not p1_win) and p6_win,
                "p6_choice": p6_choice,
            })

            # =================================================================
            # D2. DEFINED-RISK IRON CONDOR ACTIVE PUT-SIDE DEFENSE (ALPACA L3)
            # =================================================================
            w_kp = max(0.5, min(kp - 0.5, round_to_standard_strike(s_m5, max(s_m5 * 0.15, s_m5 * (1.0 - 1.75 * one_sig_m5)))))
            w_kc = max(kc + 0.5, round_to_standard_strike(s_m5, s_m5 * (1.0 + 1.75 * one_sig_m5)))
            c_put_wing_ask = bs_price(s_m5, w_kp, tau_m5, RISK_FREE_RATE, iv_m5 * 1.06, "put") * (1.0 + half_sp_075) + 0.0065
            c_call_wing_ask = bs_price(s_m5, w_kc, tau_m5, RISK_FREE_RATE, iv_m5 * 1.04, "call") * (1.0 + half_sp_075) + 0.0065
            ic_entry_cred = max(0.06, (c_put + c_call) - (c_put_wing_ask + c_call_wing_ask))
            ic_put_width = kp - w_kp
            ic_max_risk_dollars = max(1.0, (max(ic_put_width, w_kc - kc) - ic_entry_cred) * 100.0)

            put_wing_bid_r = max(0.0, bs_price(s_r, w_kp, rem_to_exp, RISK_FREE_RATE, iv_post * 1.06, "put") * (1.0 - half_sp_075) - 0.0065)
            call_wing_bid_r = max(0.0, bs_price(s_r, w_kc, rem_to_exp, RISK_FREE_RATE, iv_post * 1.04, "call") * (1.0 - half_sp_075) - 0.0065)
            put_spread_close_cost = min(ic_put_width, max(0.0, put_buyback_ask - put_wing_bid_r))
            call_spread_close_cost = max(0.0, call_resid - call_wing_bid_r)

            ic_p1_pnl = (ic_entry_cred - put_spread_close_cost - call_spread_close_cost) * 100.0
            ic_p1_win = ic_p1_pnl > 0.0

            ic_exp_loss = (
                max(0.0, kp - s_exp) - max(0.0, w_kp - s_exp)
                + max(0.0, s_exp - kc) - max(0.0, s_exp - w_kc)
            )
            ic_hold_pnl = (ic_entry_cred - ic_exp_loss) * 100.0
            ic_hold_win = ic_hold_pnl > 0.0

            c_roll_wp2_ask = bs_price(s_r, w_kp, tau_30d, RISK_FREE_RATE, iv_30d_post * 1.06, "put") * 1.04 + 0.0065
            new_ps_cred_p2 = max(0.02, c_roll_p2 - c_roll_wp2_ask)
            payoff_ps_30d_p2 = max(0.0, kp - s_roll30) - max(0.0, w_kp - s_roll30)
            ic_p2_pnl = (ic_entry_cred - call_spread_close_cost - put_spread_close_cost + new_ps_cred_p2 - payoff_ps_30d_p2) * 100.0
            ic_p2_win = ic_p2_pnl > 0.0

            w_kp_new = max(0.5, min(kp_new - 0.5, round_to_standard_strike(s_r, max(s_r * 0.15, s_r * (1.0 - 1.75 * one_sig_30d)))))
            c_roll_wp3_ask = bs_price(s_r, w_kp_new, tau_30d, RISK_FREE_RATE, iv_30d_post * 1.06, "put") * 1.04 + 0.0065
            new_ps_cred_p3 = max(0.02, c_roll_p3 - c_roll_wp3_ask)
            payoff_ps_30d_p3 = max(0.0, kp_new - s_roll30) - max(0.0, w_kp_new - s_roll30)
            ic_p3_pnl = (ic_entry_cred - call_spread_close_cost - put_spread_close_cost + new_ps_cred_p3 - payoff_ps_30d_p3) * 100.0
            ic_p3_win = ic_p3_pnl > 0.0

            w_kc_new = max(kc_new + 0.5, round_to_standard_strike(s_r, s_r * (1.0 + 1.50 * one_sig_30d)))
            c_roll_wc4_ask = bs_price(s_r, w_kc_new, tau_30d, RISK_FREE_RATE, iv_30d_post * 1.04, "call") * 1.04 + 0.0065
            new_cs_cred_p4 = max(0.02, c_roll_call - c_roll_wc4_ask)
            payoff_cs_30d_p4 = max(0.0, s_roll30 - kc_new) - max(0.0, s_roll30 - w_kc_new)
            ic_p4_pnl = (
                ic_entry_cred - call_spread_close_cost - put_spread_close_cost
                + new_ps_cred_p3 + new_cs_cred_p4
                - payoff_ps_30d_p3 - payoff_cs_30d_p4
            ) * 100.0
            ic_p4_win = ic_p4_pnl > 0.0
            ic_new_margin = max(1.0, (max(kp_new - w_kp_new, w_kc_new - kc_new) - (new_ps_cred_p3 + new_cs_cred_p4)) * 100.0)
            ic_recenter_cap = max(ic_max_risk_dollars, ic_new_margin, 0.06 * s_m5 * 100.0)

            ic_wheel_cb = kp - ic_entry_cred - put_wing_bid_r
            kc_ic_wheel = round_to_standard_strike(s_r, max(ic_wheel_cb, s_r * (1.0 + 0.25 * one_sig_30d)))
            c_ic_wheel_cc = bs_price(s_r, kc_ic_wheel, tau_30d, RISK_FREE_RATE, iv_30d_post * 1.02, "call") * 0.96 - 0.0065
            ic_p5_pnl = (
                ic_entry_cred + put_wing_bid_r - call_spread_close_cost
                + c_ic_wheel_cc + (s_roll30 - kp) - max(0.0, s_roll30 - kc_ic_wheel)
            ) * 100.0
            ic_p5_win = ic_p5_pnl > 0.0

            # Integrated end-to-end ROIs for breached events (replacing stop-out!)
            # 1) IC + Integrated Recenter 4-Leg IC: stays 100% defined-risk margin
            roi_ic_int_recenter = (ic_p4_pnl / ic_recenter_cap) * 100.0
            win_ic_int_recenter = ic_p4_win
            # 2) IC + Integrated Wing-Monetize & Wheel: uses Reg-T equity margin (50% of kp*100) once assigned
            wheel_margin_regt = max(ic_max_risk_dollars, 0.50 * kp * 100.0)
            roi_ic_int_wing_wheel = (ic_p5_pnl / wheel_margin_regt) * 100.0
            win_ic_int_wing_wheel = ic_p5_win
            # 3) IC + Integrated Adaptive Defense: Recenter IC on <=12% breaches, Wing+Wheel on >12% severe crashes
            if abs_gap <= 12.0:
                roi_ic_int_adaptive = roi_ic_int_recenter
                win_ic_int_adaptive = win_ic_int_recenter
            else:
                roi_ic_int_adaptive = roi_ic_int_wing_wheel
                win_ic_int_adaptive = win_ic_int_wing_wheel
            # 4) Uncovered Strangle + Integrated Recenter Strangle (+30d)
            str_margin_dollars = st_1w_strangle_075["margin"] * 100.0
            roi_str_int_recenter = (p4_pnl / str_margin_dollars) * 100.0
            win_str_int_recenter = p4_win
            # 5) Uncovered Strangle + Integrated Wheel (+30d CC, Reg-T margin)
            roi_str_int_wheel = (p5_pnl / wheel_margin_regt) * 100.0
            win_str_int_wheel = p5_win

            ic_defense_rows.append({
                "ticker": tk,
                "sector": sec,
                "quarter": assign_quarter(r_dt),
                "reaction_date": r_dt,
                "kp": kp,
                "w_kp": w_kp,
                "ic_entry_cred": round(ic_entry_cred, 3),
                "ic_max_risk_dollars": round(ic_max_risk_dollars, 2),
                "put_wing_bid_r": round(put_wing_bid_r, 3),
                "gap_down_pct": round(gap_down_pct, 2),
                "rebound_30d_pct": round((s_roll30 / s_r - 1.0) * 100.0, 2),
                "regime": regime,
                "ic_p1_hard_close_pnl": round(ic_p1_pnl, 2),
                "ic_p1_win": ic_p1_win,
                "ic_hold_exp_pnl": round(ic_hold_pnl, 2),
                "ic_hold_win": ic_hold_win,
                "ic_hold_recovered": (not ic_p1_win) and ic_hold_win,
                "ic_p2_cal_roll_pnl": round(ic_p2_pnl, 2),
                "ic_p2_win": ic_p2_win,
                "ic_p2_recovered": (not ic_p1_win) and ic_p2_win,
                "ic_p3_roll_down_pnl": round(ic_p3_pnl, 2),
                "ic_p3_win": ic_p3_win,
                "ic_p3_recovered": (not ic_p1_win) and ic_p3_win,
                "ic_p4_recenter_ic_pnl": round(ic_p4_pnl, 2),
                "ic_p4_win": ic_p4_win,
                "ic_p4_recovered": (not ic_p1_win) and ic_p4_win,
                "ic_p5_wing_wheel_pnl": round(ic_p5_pnl, 2),
                "ic_p5_win": ic_p5_win,
                "ic_p5_recovered": (not ic_p1_win) and ic_p5_win,
            })

        event_rows.append({
            "ticker": tk,
            "sector": sec,
            "quarter": assign_quarter(r_dt),
            "earnings_date": ev["earnings_date"],
            "timing": ev["timing"],
            "reaction_date": r_dt,
            "exp_friday": exp_friday,
            "iv_source": iv_src,
            "s_m15": round(s_m15, 2),
            "s_m5": round(s_m5, 2),
            "s_eve": round(s_eve, 2),
            "s_r_open": round(s_r_open, 2),
            "s_r": round(s_r, 2),
            "s_exp": round(s_exp, 2),
            "s_roll30": round(s_roll30, 2),
            "roll_days_actual": roll_days_actual,
            "iv_m5_pct": round(iv_m5 * 100.0, 2),
            "iv_eve_pct": round(iv_m1 * 100.0, 2),
            "iv_post_pct": round(iv_post * 100.0, 2),
            "iv_crush_pts": round(iv_crush_pts, 2),
            "implied_1sig_eve_pct": round(implied_1sig_eve_pct, 2),
            "overnight_move_pct": round(overnight_move_pct, 2),
            "abs_overnight_move_pct": round(abs(overnight_move_pct), 2),
            "inside_1sig": inside_1sig,
            "kp_075": kp,
            "kc_075": kc,
            "c_put": round(c_put, 3),
            "c_call": round(c_call, 3),
            "put_challenged": put_challenged,
            "call_challenged": call_challenged,
            "opt_unchallenged_pnl": round(opt_unchallenged_pnl, 2),
            # Strategy ROIs and Wins (Baseline Stop-Out + Integrated Active Defense!)
            "roi_1w_straddle": round(st_1w_straddle["roi_pct"], 2),
            "win_1w_straddle": st_1w_straddle["win"],
            "roi_3w_strangle_075": round(st_3w_strangle["roi_pct"], 2),
            "win_3w_strangle_075": st_3w_strangle["win"],
            "roi_1w_strangle_075": round(st_1w_strangle_075["roi_pct"], 2),
            "win_1w_strangle_075": st_1w_strangle_075["win"],
            "roi_1w_strangle_100": round(st_1w_strangle_100["roi_pct"], 2),
            "win_1w_strangle_100": st_1w_strangle_100["win"],
            "roi_eve_strangle_100": round(st_eve_strangle["roi_pct"], 2),
            "win_eve_strangle_100": st_eve_strangle["win"],
            "roi_1w_ib": round(st_1w_ib["roi_pct"], 2),
            "win_1w_ib": st_1w_ib["win"],
            "roi_1w_ic_050": round(st_1w_ic_050["roi_pct"], 2),
            "win_1w_ic_050": st_1w_ic_050["win"],
            "roi_1w_ic_075_hyb": round(st_1w_ic_075_hyb["roi_pct"], 2),
            "win_1w_ic_075_hyb": st_1w_ic_075_hyb["win"],
            "roi_ic_int_recenter": round(roi_ic_int_recenter, 2),
            "win_ic_int_recenter": win_ic_int_recenter,
            "roi_ic_int_wing_wheel": round(roi_ic_int_wing_wheel, 2),
            "win_ic_int_wing_wheel": win_ic_int_wing_wheel,
            "roi_ic_int_adaptive": round(roi_ic_int_adaptive, 2),
            "win_ic_int_adaptive": win_ic_int_adaptive,
            "roi_str_int_recenter": round(roi_str_int_recenter, 2),
            "win_str_int_recenter": win_str_int_recenter,
            "roi_str_int_wheel": round(roi_str_int_wheel, 2),
            "win_str_int_wheel": win_str_int_wheel,
            "roi_3w_ic_075": round(st_3w_ic_075["roi_pct"], 2),
            "win_3w_ic_075": st_3w_ic_075["win"],
            "roi_eve_ic_075": round(st_eve_ic_075["roi_pct"], 2),
            "win_eve_ic_075": st_eve_ic_075["win"],
            "roi_csp": round(roi_csp, 2),
            "win_csp": pnl_csp > 0.0,
            "roi_cc": round(roi_cc, 2),
            "win_cc": pnl_cc > 0.0,
            "roi_cs_cash": round(roi_cs_cash, 2),
            "roi_cs_pm": round(roi_cs_pm, 2),
            "win_cs": pnl_cs > 0.0,
            "roi_long_straddle": round(st_long_straddle["roi_pct"], 2),
            "win_long_straddle": st_long_straddle["win"],
        })

    print(f"Processed {len(event_rows)} events ({opra_calibrated_cnt} directly OPRA-calibrated) and {len(defense_rows)} downside put breaches.")

    # =========================================================================
    # E. NON-EARNINGS ROLLING 3-WEEK CYCLES BASELINE ACROSS ALL 55 COMPANIES
    # =========================================================================
    earn_dates_by_tk: Dict[str, List[str]] = {}
    for r in event_rows:
        earn_dates_by_tk.setdefault(r["ticker"], []).append(r["reaction_date"])

    nonearn_records = []
    for tk in sorted(SECTOR_55.keys()):
        bl = bars_map[tk]
        e_dts = [datetime.strptime(d, "%Y-%m-%d").date() for d in earn_dates_by_tk.get(tk, [])]
        # Non-overlapping 15-trading-day (~3-week) cycles starting Jan 2026
        idx = 22  # ~early Jan 2026
        while idx + 15 < len(bl):
            d0 = datetime.strptime(bl[idx]["date"], "%Y-%m-%d").date()
            d1 = datetime.strptime(bl[idx + 15]["date"], "%Y-%m-%d").date()
            # Exclude any cycle containing an earnings reaction date
            has_earn = any(d0 <= ed <= d1 for ed in e_dts)
            if not has_earn:
                rv = float(np.clip(bl[idx]["rv15"], 0.14, 0.80))
                # Typical non-earnings IV trades at ~1.12x realized volatility (standard VRP)
                iv_ne = rv * 1.12
                res_str = eval_short_vol_trade(bl, idx, idx + 15, idx + 15, d1, iv_ne, iv_ne, 0.0, 0.75, None, 2.0, stop_sigma_w=1.25, profit_target_frac=0.75, allow_pre_earnings_profit=True)
                res_ic = eval_short_vol_trade(bl, idx, idx + 15, idx + 15, d1, iv_ne, iv_ne, 0.0, 0.75, 1.00, 1.5, stop_sigma_w=1.25, profit_target_frac=0.75, allow_pre_earnings_profit=True)
                nonearn_records.append({
                    "ticker": tk,
                    "sector": SECTOR_55[tk],
                    "reaction_date": bl[idx + 15]["date"],
                    "roi_strangle": res_str["roi_pct"],
                    "win_strangle": res_str["win"],
                    "roi_ic": res_ic["roi_pct"],
                    "win_ic": res_ic["win"],
                })
            idx += 15

    # =========================================================================
    # BUILD SUMMARY TABLES
    # =========================================================================
    strat_specs = [
        ("1. Uncovered 1W 0.75σ Strangle (Stop-Out)", "roi_1w_strangle_075", "win_1w_strangle_075", "Uncovered (Benchmark)"),
        ("2. Uncovered 1W 0.75σ Strangle + Recenter Defense", "roi_str_int_recenter", "win_str_int_recenter", "Uncovered + Active Defense"),
        ("3. Uncovered 1W 0.75σ Strangle + Wheel Defense", "roi_str_int_wheel", "win_str_int_wheel", "Uncovered + Active Defense"),
        ("4. Uncovered 3W 0.75σ Strangle (Stop-Out)", "roi_3w_strangle_075", "win_3w_strangle_075", "Uncovered (Benchmark)"),
        ("5. Uncovered 1W ATM Straddle (Stop-Out)", "roi_1w_straddle", "win_1w_straddle", "Uncovered (Benchmark)"),
        ("6. Uncovered Eve 1.00σ Strangle (Stop-Out)", "roi_eve_strangle_100", "win_eve_strangle_100", "Uncovered (Benchmark)"),
        ("7. Iron Condor 1W 0.75σ (Stop-Out Only)", "roi_1w_ic_075_hyb", "win_1w_ic_075_hyb", "Alpaca L3 Defined-Risk"),
        ("8. Iron Condor 1W 0.75σ + Recenter IC Defense", "roi_ic_int_recenter", "win_ic_int_recenter", "Alpaca L3 + Active Defense"),
        ("9. Iron Condor 1W 0.75σ + Wing-to-Wheel Defense", "roi_ic_int_wing_wheel", "win_ic_int_wing_wheel", "Alpaca L3 + Active Defense"),
        ("10. Iron Condor 1W 0.75σ + Adaptive Defense", "roi_ic_int_adaptive", "win_ic_int_adaptive", "Alpaca L3 + Active Defense"),
        ("11. Iron Condor 1W 0.50σ (Stop-Out Only)", "roi_1w_ic_050", "win_1w_ic_050", "Alpaca L3 Defined-Risk"),
        ("12. Iron Condor 3W 0.75σ (Stop-Out Only)", "roi_3w_ic_075", "win_3w_ic_075", "Alpaca L3 Defined-Risk"),
        ("13. Iron Butterfly 1W ATM (Stop-Out Only)", "roi_1w_ib", "win_1w_ib", "Alpaca L3 Defined-Risk"),
        ("14. Iron Condor Eve 0.75σ (Stop-Out Only)", "roi_eve_ic_075", "win_eve_ic_075", "Alpaca L3 Defined-Risk"),
        ("15. Cash-Secured Put (1W 0.75σ, Wheel Stage 1)", "roi_csp", "win_csp", "Alpaca L3 Covered/Wheel"),
        ("16. Covered Call (1W 0.75σ, Buy-Write)", "roi_cc", "win_cc", "Alpaca L3 Covered/Wheel"),
        ("17. Covered Strangle (Full Cash-Secured)", "roi_cs_cash", "win_cs", "Alpaca L3 Covered/Wheel"),
        ("18. Covered Strangle (Portfolio Margin)", "roi_cs_pm", "win_cs", "Alpaca L3 Covered/Wheel"),
        ("19. Long ATM Straddle Control (1W -> Exp)", "roi_long_straddle", "win_long_straddle", "Long Volatility Control"),
    ]
    core_summary = []
    equity_curves = {}
    for name, rc, wc, family in strat_specs:
        m = compute_portfolio_metrics(event_rows, rc, wc)
        equity_curves[name] = m["equity_curve"]
        core_summary.append({
            "Strategy": name,
            "Category": family,
            "Trades": m["n_trades"],
            "Win Rate (%)": m["win_rate_pct"],
            "Mean ROI (%)": m["mean_roi_pct"],
            "Median ROI (%)": m["median_roi_pct"],
            "Std ROI (%)": m["std_roi_pct"],
            "Profit Factor": m["profit_factor"],
            "Ann. Sharpe": m["sharpe_ann"],
            "Ann. Sortino": m["sortino_ann"],
            "Max DD (%)": m["max_dd_pct"],
            "Ending Equity ($100k)": m["ending_equity"],
        })

    # Exit Rules Summary
    exit_summary = []
    for label, recs in exit_rule_rows.items():
        ms = compute_portfolio_metrics(recs, "str_roi", "str_win")
        mi = compute_portfolio_metrics(recs, "ic_roi", "ic_win")
        exit_summary.append({
            "Exit Rule": label,
            "Strangle Stop (%)": round(float(np.mean([r["str_stop"] for r in recs]) * 100.0), 1),
            "Strangle Win (%)": ms["win_rate_pct"],
            "Strangle Mean ROI (%)": ms["mean_roi_pct"],
            "Strangle Sharpe": ms["sharpe_ann"],
            "Strangle MaxDD (%)": ms["max_dd_pct"],
            "IC Stop (%)": round(float(np.mean([r["ic_stop"] for r in recs]) * 100.0), 1),
            "IC Win (%)": mi["win_rate_pct"],
            "IC Mean ROI (%)": mi["mean_roi_pct"],
            "IC Sharpe": mi["sharpe_ann"],
            "IC MaxDD (%)": mi["max_dd_pct"],
        })

    # Defense Policies Summary
    unchallenged_base_pnl = sum(r["opt_unchallenged_pnl"] for r in event_rows if not r["put_challenged"])
    unchallenged_wins = sum(1 for r in event_rows if (not r["put_challenged"]) and r["opt_unchallenged_pnl"] > 0)
    n_unchallenged = sum(1 for r in event_rows if not r["put_challenged"])
    n_def = len(defense_rows)

    def_specs = [
        ("1. Hard Close on Reaction Day (Stop Out)", "p1_hard_close_pnl", "p1_win", None),
        ("2. Calendar Roll Out (+30d, Same Strike)", "p2_calendar_roll_pnl", "p2_win", "p2_recovered"),
        ("3. Roll Down & Out (+30d, 0.75σ Put)", "p3_roll_down_pnl", "p3_win", "p3_recovered"),
        ("4. Recenter Strangle (+30d Put + Call)", "p4_recenter_pnl", "p4_win", "p4_recovered"),
        ("5. Wheel Assignment & CC Ramp (+30d)", "p5_wheel_cc_pnl", "p5_win", "p5_recovered"),
        ("6. 3-Regime Adaptive Rule (P4 / P5 / P1)", "p6_adaptive_pnl", "p6_win", "p6_recovered"),
    ]
    def_summary = []
    for name, pk, wk, rk in def_specs:
        vals = np.array([float(r[pk]) for r in defense_rows], dtype=float)
        notional_pcts = np.array([float(r[pk]) / (float(r["kp"]) * 100.0) * 100.0 for r in defense_rows], dtype=float)
        wins = np.array([bool(r[wk]) for r in defense_rows], dtype=bool)
        rec_rate = 0.0 if rk is None else float(np.mean([bool(r[rk]) for r in defense_rows]) * 100.0)
        tot_def = float(np.sum(vals))
        comb_pnl = unchallenged_base_pnl + tot_def
        comb_wr = (unchallenged_wins + int(np.sum(wins))) / len(event_rows) * 100.0
        def_summary.append({
            "Defensive Policy": name,
            "Breaches": n_def,
            "Challenged Win (%)": round(float(np.mean(wins) * 100.0), 1),
            "Recovery Rate (%)": round(rec_rate, 1),
            "Mean Defense PnL ($)": round(float(np.mean(vals)), 2),
            "Median Defense PnL ($)": round(float(np.median(vals)), 2),
            "Total Defense PnL ($)": round(tot_def, 2),
            "Mean Notional ROI (%)": round(float(np.mean(notional_pcts)), 2),
            "Median Notional ROI (%)": round(float(np.median(notional_pcts)), 2),
            "Worst Notional ROI (%)": round(float(np.min(notional_pcts)), 2),
            "Max Single Loss ($)": round(float(np.min(vals)), 2),
            "Combined Full-Year PnL ($)": round(comb_pnl, 2),
            "Combined Win Rate (%)": round(comb_wr, 1),
        })

    # Defense by Gap-Severity Regime
    regimes = ["Mild (0% to -8%)", "Moderate (-8% to -12%)", "Severe (> -12%)"]
    def_by_regime = []
    for reg in regimes:
        sub = [r for r in defense_rows if r["regime"] == reg]
        if not sub:
            continue
        def_by_regime.append({
            "Gap Severity Regime": reg,
            "Count": len(sub),
            "Mean Gap (%)": round(float(np.mean([r["gap_down_pct"] for r in sub])), 2),
            "Mean 30d Rebound (%)": round(float(np.mean([r["rebound_30d_pct"] for r in sub])), 2),
            "P1 Hard Close Total ($)": round(sum(r["p1_hard_close_pnl"] for r in sub), 2),
            "P2 Calendar Roll Total ($)": round(sum(r["p2_calendar_roll_pnl"] for r in sub), 2),
            "P3 Roll Down Total ($)": round(sum(r["p3_roll_down_pnl"] for r in sub), 2),
            "P4 Recenter Total ($)": round(sum(r["p4_recenter_pnl"] for r in sub), 2),
            "P5 Wheel+CC Total ($)": round(sum(r["p5_wheel_cc_pnl"] for r in sub), 2),
            "P1 Mean ($)": round(float(np.mean([r["p1_hard_close_pnl"] for r in sub])), 2),
            "P4 Mean ($)": round(float(np.mean([r["p4_recenter_pnl"] for r in sub])), 2),
            "P5 Mean ($)": round(float(np.mean([r["p5_wheel_cc_pnl"] for r in sub])), 2),
        })

    # Sector Summary across ALL 11 GICS Sectors
    sector_summary = []
    for sec in SECTOR_ORDER:
        sub_ev = [r for r in event_rows if r["sector"] == sec]
        sub_def = [r for r in defense_rows if r["sector"] == sec]
        m_ic = compute_portfolio_metrics(sub_ev, "roi_1w_ic_075_hyb", "win_1w_ic_075_hyb")
        m_ic_rec = compute_portfolio_metrics(sub_ev, "roi_ic_int_recenter", "win_ic_int_recenter")
        m_ic_ww = compute_portfolio_metrics(sub_ev, "roi_ic_int_wing_wheel", "win_ic_int_wing_wheel")
        m_str = compute_portfolio_metrics(sub_ev, "roi_1w_strangle_075", "win_1w_strangle_075")
        m_cs = compute_portfolio_metrics(sub_ev, "roi_cs_pm", "win_cs")
        m_csp = compute_portfolio_metrics(sub_ev, "roi_csp", "win_csp")

        p1_s = sum(r["p1_hard_close_pnl"] for r in sub_def)
        p4_s = sum(r["p4_recenter_pnl"] for r in sub_def)
        p5_s = sum(r["p5_wheel_cc_pnl"] for r in sub_def)
        p6_s = sum(r["p6_adaptive_pnl"] for r in sub_def)
        best_static = "N/A"
        if sub_def:
            cand = [("Hard Close", p1_s), ("Recenter", p4_s), ("Wheel+CC", p5_s)]
            best_static = max(cand, key=lambda x: x[1])[0]

        sector_summary.append({
            "GICS Sector": sec,
            "Companies": 5,
            "Events": len(sub_ev),
            "Mean Eve IV (%)": round(float(np.mean([r["iv_eve_pct"] for r in sub_ev])), 1),
            "Mean IV Crush (pts)": round(float(np.mean([r["iv_crush_pts"] for r in sub_ev])), 1),
            "Mean |Move| (%)": round(float(np.mean([r["abs_overnight_move_pct"] for r in sub_ev])), 2),
            "Inside 1σ (%)": round(float(np.mean([r["inside_1sig"] for r in sub_ev]) * 100.0), 1),
            "1W IC Win (%)": m_ic["win_rate_pct"],
            "1W IC Mean ROI (%)": m_ic["mean_roi_pct"],
            "1W IC Sharpe": m_ic["sharpe_ann"],
            "IC+Recenter Win (%)": m_ic_rec["win_rate_pct"],
            "IC+Recenter ROI (%)": m_ic_rec["mean_roi_pct"],
            "IC+Recenter Sharpe": m_ic_rec["sharpe_ann"],
            "IC+WingWheel ROI (%)": m_ic_ww["mean_roi_pct"],
            "IC+WingWheel Sharpe": m_ic_ww["sharpe_ann"],
            "1W Strangle ROI (%)": m_str["mean_roi_pct"],
            "CSP Mean ROI (%)": m_csp["mean_roi_pct"],
            "Cov Strangle PM ROI (%)": m_cs["mean_roi_pct"],
            "Put Breaches": len(sub_def),
            "Breach Rate (%)": round(len(sub_def) / len(sub_ev) * 100.0, 1),
            "P1 Hard Close ($)": round(p1_s, 2),
            "P4 Recenter ($)": round(p4_s, 2),
            "P5 Wheel+CC ($)": round(p5_s, 2),
            "P6 Adaptive ($)": round(p6_s, 2),
            "Best Static Defense": best_static,
        })

    # Quarter-by-Quarter Summary
    quarter_summary = []
    for q in ["2026-Q1", "2026-Q2", "2026-Q3", "2026-Q4"]:
        sub_ev = [r for r in event_rows if r["quarter"] == q]
        sub_def = [r for r in defense_rows if r["quarter"] == q]
        quarter_summary.append({
            "Quarter": q,
            "Events": len(sub_ev),
            "Inside 1σ (%)": round(float(np.mean([r["inside_1sig"] for r in sub_ev]) * 100.0), 1),
            "Mean |Move| (%)": round(float(np.mean([r["abs_overnight_move_pct"] for r in sub_ev])), 2),
            "1W Strangle Win (%)": round(float(np.mean([r["win_1w_strangle_075"] for r in sub_ev]) * 100.0), 1),
            "1W Strangle ROI (%)": round(float(np.mean([r["roi_1w_strangle_075"] for r in sub_ev])), 2),
            "1W IC Win (%)": round(float(np.mean([r["win_1w_ic_075_hyb"] for r in sub_ev]) * 100.0), 1),
            "1W IC ROI (%)": round(float(np.mean([r["roi_1w_ic_075_hyb"] for r in sub_ev])), 2),
            "IC+Recenter ROI (%)": round(float(np.mean([r["roi_ic_int_recenter"] for r in sub_ev])), 2),
            "IC+WingWheel ROI (%)": round(float(np.mean([r["roi_ic_int_wing_wheel"] for r in sub_ev])), 2),
            "3W IC ROI (%)": round(float(np.mean([r["roi_3w_ic_075"] for r in sub_ev])), 2),
            "Eve IC ROI (%)": round(float(np.mean([r["roi_eve_ic_075"] for r in sub_ev])), 2),
            "Cov Strangle PM ROI (%)": round(float(np.mean([r["roi_cs_pm"] for r in sub_ev])), 2),
            "Put Breaches": len(sub_def),
            "P1 Hard Close ($)": round(sum(r["p1_hard_close_pnl"] for r in sub_def), 2),
            "P4 Recenter ($)": round(sum(r["p4_recenter_pnl"] for r in sub_def), 2),
            "P5 Wheel+CC ($)": round(sum(r["p5_wheel_cc_pnl"] for r in sub_def), 2),
            "P6 Adaptive ($)": round(sum(r["p6_adaptive_pnl"] for r in sub_def), 2),
        })

    # Company-by-Company Summary (All 55 Companies)
    company_summary = []
    for sec in SECTOR_ORDER:
        tks = [k for k, v in SECTOR_55.items() if v == sec]
        for tk in tks:
            sub_ev = [r for r in event_rows if r["ticker"] == tk]
            sub_def = [r for r in defense_rows if r["ticker"] == tk]
            company_summary.append({
                "Ticker": tk,
                "GICS Sector": sec,
                "Events": len(sub_ev),
                "Mean Eve IV (%)": round(float(np.mean([r["iv_eve_pct"] for r in sub_ev])), 1),
                "Mean |Move| (%)": round(float(np.mean([r["abs_overnight_move_pct"] for r in sub_ev])), 2),
                "Inside 1σ (%)": round(float(np.mean([r["inside_1sig"] for r in sub_ev]) * 100.0), 1),
                "1W IC Mean ROI (%)": round(float(np.mean([r["roi_1w_ic_075_hyb"] for r in sub_ev])), 2),
                "1W Strangle Mean ROI (%)": round(float(np.mean([r["roi_1w_strangle_075"] for r in sub_ev])), 2),
                "Cov Strangle PM ROI (%)": round(float(np.mean([r["roi_cs_pm"] for r in sub_ev])), 2),
                "Put Breaches": len(sub_def),
                "P1 Hard Close ($)": round(sum(r["p1_hard_close_pnl"] for r in sub_def), 2),
                "P4 Recenter ($)": round(sum(r["p4_recenter_pnl"] for r in sub_def), 2),
                "P5 Wheel+CC ($)": round(sum(r["p5_wheel_cc_pnl"] for r in sub_def), 2),
            })

    # Earnings vs Non-Earnings Comparison
    m_ne_str = compute_portfolio_metrics(nonearn_records, "roi_strangle", "win_strangle")
    m_ne_ic = compute_portfolio_metrics(nonearn_records, "roi_ic", "win_ic")
    m_e_str = compute_portfolio_metrics(event_rows, "roi_1w_strangle_075", "win_1w_strangle_075")
    m_e_ic = compute_portfolio_metrics(event_rows, "roi_1w_ic_075_hyb", "win_1w_ic_075_hyb")
    m_e_3wic = compute_portfolio_metrics(event_rows, "roi_3w_ic_075", "win_3w_ic_075")
    window_comparison = [
        {"Window / Cycle": "Earnings 1W (t=-5d) Short 0.75σ Strangle", **m_e_str},
        {"Window / Cycle": "Earnings 1W (t=-5d) 0.75σ Iron Condor (Hybrid)", **m_e_ic},
        {"Window / Cycle": "Earnings 3W (t=-15d) 0.75σ Iron Condor", **m_e_3wic},
        {"Window / Cycle": "Non-Earnings Rolling 3W Short 0.75σ Strangle", **m_ne_str},
        {"Window / Cycle": "Non-Earnings Rolling 3W 0.75σ Iron Condor", **m_ne_ic},
    ]
    for w in window_comparison:
        w.pop("equity_curve", None)

    # Defined-Risk Iron Condor Defense Policies Summary (N = 35 Breaches)
    ic_def_specs = [
        ("IC-1. Hard Close Iron Condor on Reaction Day", "ic_p1_hard_close_pnl", "ic_p1_win", None),
        ("IC-2. Passive Hold IC to Friday Expiration", "ic_hold_exp_pnl", "ic_hold_win", "ic_hold_recovered"),
        ("IC-3. Calendar Roll Put Spread (+30d, Same Strikes)", "ic_p2_cal_roll_pnl", "ic_p2_win", "ic_p2_recovered"),
        ("IC-4. Roll Put Spread Down & Out (+30d, 0.75σ)", "ic_p3_roll_down_pnl", "ic_p3_win", "ic_p3_recovered"),
        ("IC-5. Recenter Full 4-Leg Iron Condor (+30d)", "ic_p4_recenter_ic_pnl", "ic_p4_win", "ic_p4_recovered"),
        ("IC-6. Monetize Put Wing + Roll into Wheel (+30d CC)", "ic_p5_wing_wheel_pnl", "ic_p5_win", "ic_p5_recovered"),
    ]
    ic_def_summary = []
    for name, pk, wk, rk in ic_def_specs:
        vals = np.array([float(r[pk]) for r in ic_defense_rows], dtype=float)
        roi_risk = np.array([float(r[pk]) / float(r["ic_max_risk_dollars"]) * 100.0 for r in ic_defense_rows], dtype=float)
        notional_pcts = np.array([float(r[pk]) / (float(r["kp"]) * 100.0) * 100.0 for r in ic_defense_rows], dtype=float)
        wins = np.array([bool(r[wk]) for r in ic_defense_rows], dtype=bool)
        rec_rate = 0.0 if rk is None else float(np.mean([bool(r[rk]) for r in ic_defense_rows]) * 100.0)
        ic_def_summary.append({
            "Defined-Risk IC Policy": name,
            "Breaches": len(ic_defense_rows),
            "Challenged Win (%)": round(float(np.mean(wins) * 100.0), 1),
            "Recovery Rate (%)": round(rec_rate, 1),
            "Mean PnL ($)": round(float(np.mean(vals)), 2),
            "Total PnL ($)": round(float(np.sum(vals)), 2),
            "Mean ROI on IC Max Risk (%)": round(float(np.mean(roi_risk)), 2),
            "Mean Notional ROI (%)": round(float(np.mean(notional_pcts)), 2),
            "Median Notional ROI (%)": round(float(np.median(notional_pcts)), 2),
            "Max Single Loss ($)": round(float(np.min(vals)), 2),
        })

    # Save all CSVs
    write_csv(OUT_DIR / "unified_events_detail.csv", event_rows)
    write_csv(OUT_DIR / "unified_core_strategies_summary.csv", core_summary)
    write_csv(OUT_DIR / "unified_exit_rules_summary.csv", exit_summary)
    write_csv(OUT_DIR / "unified_defense_events_detail.csv", defense_rows)
    write_csv(OUT_DIR / "unified_defense_policies_summary.csv", def_summary)
    write_csv(OUT_DIR / "unified_ic_defense_events_detail.csv", ic_defense_rows)
    write_csv(OUT_DIR / "unified_ic_defense_policies_summary.csv", ic_def_summary)
    write_csv(OUT_DIR / "unified_defense_by_regime.csv", def_by_regime)
    write_csv(OUT_DIR / "unified_by_sector_11gics.csv", sector_summary)
    write_csv(OUT_DIR / "unified_by_quarter.csv", quarter_summary)
    write_csv(OUT_DIR / "unified_by_company_55.csv", company_summary)
    write_csv(OUT_DIR / "unified_earnings_vs_nonearnings_summary.csv", window_comparison)

    # Save key summary JSON (including equity curves for plotting)
    key_meta = {
        "n_companies": len(SECTOR_55),
        "n_sectors": len(SECTOR_ORDER),
        "n_events": len(event_rows),
        "n_opra_calibrated_events": sum(1 for r in event_rows if r["iv_source"] == "opra_calibrated"),
        "n_nonearnings_cycles": len(nonearn_records),
        "n_unchallenged": n_unchallenged,
        "n_put_breaches": n_def,
        "unchallenged_base_pnl": round(unchallenged_base_pnl, 2),
        "unchallenged_wins": unchallenged_wins,
        "overall_inside_1sig_pct": round(float(np.mean([r["inside_1sig"] for r in event_rows]) * 100.0), 1),
        "mean_eve_iv_pct": round(float(np.mean([r["iv_eve_pct"] for r in event_rows])), 2),
        "mean_post_iv_pct": round(float(np.mean([r["iv_post_pct"] for r in event_rows])), 2),
        "mean_iv_crush_pts": round(float(np.mean([r["iv_crush_pts"] for r in event_rows])), 2),
        "equity_curves": equity_curves,
    }
    with open(OUT_DIR / "unified_key_metrics.json", "w") as f:
        json.dump(key_meta, f, indent=2)

    # Print clean summary tables to stdout
    print("\n--- CORE STRATEGIES (N =", len(event_rows), "EVENTS, 55 COMPANIES, 11 GICS SECTORS) ---")
    for r in core_summary:
        print(f"{r['Strategy']:46s} | WR={r['Win Rate (%)']:5.1f}% | ROI={r['Mean ROI (%)']:+6.2f}% | PF={r['Profit Factor']:4.2f} | Sh={r['Ann. Sharpe']:5.2f} | DD={r['Max DD (%)']:6.2f}% | Eq=${r['Ending Equity ($100k)']:,.0f}")

    print("\n--- ACTIVE DEFENSE POLICIES (N =", n_def, "DOWNSIDE PUT BREACHES) ---")
    for r in def_summary:
        print(f"{r['Defensive Policy']:44s} | WR={r['Challenged Win (%)']:5.1f}% | Rec={r['Recovery Rate (%)']:4.1f}% | Mean=${r['Mean Defense PnL ($)']:+7.1f} | Tot=${r['Total Defense PnL ($)']:+9.1f} | Comb=${r['Combined Full-Year PnL ($)']:+9.1f} ({r['Combined Win Rate (%)']:.1f}%)")

    print("\n--- DEFINED-RISK IRON CONDOR ACTIVE DEFENSE (N =", len(ic_defense_rows), "DOWNSIDE PUT BREACHES, ALPACA L3) ---")
    for r in ic_def_summary:
        print(f"{r['Defined-Risk IC Policy']:52s} | WR={r['Challenged Win (%)']:5.1f}% | Rec={r['Recovery Rate (%)']:4.1f}% | Mean=${r['Mean PnL ($)']:+7.1f} | Tot=${r['Total PnL ($)']:+9.1f} | RiskROI={r['Mean ROI on IC Max Risk (%)']:+6.1f}% | NotROI={r['Mean Notional ROI (%)']:+5.2f}%")

    print("\n--- DEFENSE BY GAP-DOWN SEVERITY REGIME ---")
    for r in def_by_regime:
        print(f"{r['Gap Severity Regime']:24s} (N={r['Count']:2d}) | P1=${r['P1 Hard Close Total ($)']:+8.1f} | P2=${r['P2 Calendar Roll Total ($)']:+8.1f} | P4=${r['P4 Recenter Total ($)']:+8.1f} | P5=${r['P5 Wheel+CC Total ($)']:+8.1f}")

    print("\n--- 11 GICS SECTORS COMPARISON ---")
    for r in sector_summary:
        print(f"{r['GICS Sector']:23s} | N={r['Events']:2d} | IV={r['Mean Eve IV (%)']:4.1f}% | In1σ={r['Inside 1σ (%)']:5.1f}% | IC_ROI={r['1W IC Mean ROI (%)']:+6.2f}% (Sh {r['1W IC Sharpe']:4.2f}) | CS_PM={r['Cov Strangle PM ROI (%)']:+5.2f}% | Br={r['Put Breaches']:2d} | P1=${r['P1 Hard Close ($)']:+7.0f} P4=${r['P4 Recenter ($)']:+7.0f} P5=${r['P5 Wheel+CC ($)']:+7.0f}")

    print("\n--- EARNINGS VS NON-EARNINGS WINDOWS ---")
    for r in window_comparison:
        print(f"{r['Window / Cycle']:46s} | N={r['n_trades']:3d} | WR={r['win_rate_pct']:5.1f}% | ROI={r['mean_roi_pct']:+6.2f}% | Sh={r['sharpe_ann']:5.2f} | DD={r['max_dd_pct']:6.2f}%")

    print("\nSaved all unified 55-company outputs to", OUT_DIR)


if __name__ == "__main__":
    main()
