"""
CHEME 4090 - Covered Strangle, Wheel Acquisition & Active Defensive Rolling Study
Full-Year 2026 (Jan–Nov 2026, N = 143 Verified Corporate Earnings Events Across 39 Companies)

Cornell University / Prof. Jeffrey D. Varner Lab

Evaluates:
  1. Core Strategy Families:
     - Uncovered Short Strangle (Generic 1W 0.75σ Baseline)
     - Defined-Risk Iron Condor (Generic 1W 0.75σ Baseline)
     - Cash-Secured Put (CSP / Wheel Initiation Stage, 1W 0.75σ)
     - Covered Call (Buy-Write Benchmark, 1W 0.75σ)
     - Covered Strangle (Long 100 Shares + Short Call + Cash-Secured Put, 1W 0.75σ)

  2. Post-Earnings Put-Side Defensive Policies (When S_reaction < K_put):
     - Policy 1: Hard Close at Reaction Day Ask (Realize Stop Loss)
     - Policy 2: Calendar Roll (+30d Expiration, Same Strike K_put)
     - Policy 3: Roll Down & Out (+30d Expiration, Recenter Put to New 0.75σ Strike)
     - Policy 4: Recenter Strangle (+30d Expiration, Roll Put Down + Roll Call Down)
     - Policy 5: Wheel Assignment & Covered Call Ramp (Take Assignment -> Sell CC at Cost Basis)

Generates:
  - claudiu_experiments/figures/covered_strangle_and_wheel_study.png (4-Panel Strategy Comparison)
  - claudiu_experiments/figures/roll_vs_recenter_vs_close_study.png (4-Panel Defensive Policy Analysis)
  - CSV summaries in claudiu_experiments/results/
"""

import math
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Tuple
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT_DIR = Path(__file__).resolve().parent
RESULTS_DIR = ROOT_DIR / "results"
FIGURES_DIR = ROOT_DIR / "figures"
RESULTS_DIR.mkdir(parents=True, exist_ok=True)
FIGURES_DIR.mkdir(parents=True, exist_ok=True)

RISK_FREE_RATE = 0.0425


def norm_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def bs_price(s: float, k: float, t: float, r: float, sigma: float, option_type: str = "call") -> float:
    if t <= 0.0001:
        if option_type == "call":
            return max(0.0, s - k)
        else:
            return max(0.0, k - s)
    if sigma <= 0.0001 or s <= 0.0 or k <= 0.0:
        if option_type == "call":
            return max(0.0, s - k)
        else:
            return max(0.0, k - s)

    d1 = (math.log(s / k) + (r + 0.5 * sigma * sigma) * t) / (sigma * math.sqrt(t))
    d2 = d1 - sigma * math.sqrt(t)

    if option_type == "call":
        return s * norm_cdf(d1) - k * math.exp(-r * t) * norm_cdf(d2)
    else:
        return k * math.exp(-r * t) * norm_cdf(-d2) - s * norm_cdf(-d1)


def round_to_standard_strike(spot: float, raw_k: float) -> float:
    if spot < 25.0:
        step = 0.50
    elif spot < 100.0:
        step = 1.00
    elif spot < 300.0:
        step = 2.50
    else:
        step = 5.00
    return round(raw_k / step) * step


def compute_portfolio_risk_metrics(
    df: pd.DataFrame,
    ret_col: str,
    win_col: str,
    allocation_per_trade: float = 0.035,
    initial_capital: float = 100000.0,
) -> Dict:
    sub = df[["reaction_date", ret_col, win_col]].dropna().sort_values("reaction_date").copy()
    n_trades = len(sub)
    if n_trades == 0:
        return {}

    rets = sub[ret_col].values
    wins = sub[win_col].values
    win_rate = float(np.mean(wins) * 100.0)
    mean_ret = float(np.mean(rets))
    median_ret = float(np.median(rets))
    std_ret = float(np.std(rets, ddof=1)) if len(rets) > 1 else 0.01

    gains = rets[rets > 0]
    losses = rets[rets < 0]
    sum_gains = float(np.sum(gains)) if len(gains) > 0 else 0.0
    sum_losses = float(np.sum(np.abs(losses))) if len(losses) > 0 else 0.0001
    profit_factor = round(sum_gains / sum_losses, 2)

    sub["dt"] = pd.to_datetime(sub["reaction_date"])
    weekly_rets = sub.set_index("dt")[ret_col].resample("W-FRI").sum() / 100.0
    w_mean = float(weekly_rets.mean())
    w_std = float(weekly_rets.std(ddof=1)) if len(weekly_rets) > 1 else 0.001
    sharpe_ann = round((w_mean / w_std) * np.sqrt(52.0), 2) if w_std > 0 else 0.0

    downside_rets = weekly_rets[weekly_rets < 0]
    downside_std = float(downside_rets.std(ddof=1)) if len(downside_rets) > 1 else 0.001
    sortino_ann = round((w_mean / downside_std) * np.sqrt(52.0), 2) if downside_std > 0 else 0.0

    cash = initial_capital
    equity_curve = [cash]
    for r in rets:
        trade_ret = cash * allocation_per_trade * (r / 100.0)
        cash += trade_ret
        equity_curve.append(cash)

    equity_arr = np.array(equity_curve)
    cummax = np.maximum.accumulate(equity_arr)
    drawdowns = (equity_arr - cummax) / cummax * 100.0
    max_dd = round(float(np.min(drawdowns)), 2)
    ending_eq = round(cash, 2)
    tot_ret = round(((cash - initial_capital) / initial_capital) * 100.0, 2)

    return {
        "n_trades": n_trades,
        "win_rate_pct": round(win_rate, 1),
        "mean_ret_pct": round(mean_ret, 2),
        "median_ret_pct": round(median_ret, 2),
        "std_ret_pct": round(std_ret, 2),
        "profit_factor": profit_factor,
        "sharpe_ann": sharpe_ann,
        "sortino_ann": sortino_ann,
        "max_dd_pct": max_dd,
        "total_port_return_pct": tot_ret,
        "ending_equity": ending_eq,
        "equity_curve": equity_arr,
    }


def run_covered_strangle_and_wheel_study():
    print("=" * 110)
    print("STARTING CHEME 4090 COVERED STRANGLE, WHEEL & ACTIVE ROLLING DEFENSE STUDY (N = 143 EVENTS)")
    print("=" * 110)

    # 1. Load cached daily bars and 2026 earnings events
    bars_path = RESULTS_DIR / "full_year_2026_all_36_daily_stock_bars.csv"
    events_path = RESULTS_DIR / "full_year_2026_earnings_events_detail.csv"

    if not bars_path.exists() or not events_path.exists():
        raise FileNotFoundError(f"Missing required data files: {bars_path} or {events_path}")

    df_bars = pd.read_csv(bars_path)
    df_events = pd.read_csv(events_path)
    print(f"Loaded {len(df_bars)} daily bars across {df_bars['ticker'].nunique()} tickers.")
    print(f"Loaded {len(df_events)} verified 2026 corporate earnings events.")

    # Group bars by ticker for fast lookup
    stock_dfs: Dict[str, pd.DataFrame] = {}
    for tk, grp in df_bars.groupby("ticker"):
        stock_dfs[tk] = grp.sort_values("date").reset_index(drop=True)

    rows = []
    defensive_rows = []

    for idx, ev in df_events.iterrows():
        tk = ev["ticker"]
        sec = ev["sector"]
        qtr = ev["quarter"]
        ann_dt = ev["earnings_date"]
        r_dt = ev["reaction_date"]
        exp_dt_str = ev["exp_friday"]
        exp_dt = datetime.strptime(exp_dt_str, "%Y-%m-%d").date()

        s_entry = float(ev["spot_m5"])
        s_eve = float(ev["spot_eve"])
        s_r = float(ev["spot_reaction"])
        s_exp = float(ev["spot_exp"])
        iv_entry = float(ev["iv_eve_pct"]) / 100.0  # entry IV ~ eve IV
        iv_post = float(ev["iv_post_pct"]) / 100.0

        sdf = stock_dfs[tk]
        dates_list = sdf["date"].tolist()

        # Find future prices: +5d, +10d, and +21d (~30 calendar days / next monthly cycle)
        r_idx_list = [i for i, d in enumerate(dates_list) if d >= r_dt]
        if not r_idx_list:
            continue
        r_idx = r_idx_list[0]

        # +21 trading days (~30 calendar days) post-earnings price
        roll_idx = min(len(sdf) - 1, r_idx + 21)
        s_roll_30d = float(sdf.loc[roll_idx, "c"])
        d_roll_30d = str(sdf.loc[roll_idx, "date"])

        # Entry time to expiration (1W entry: 5-7 days)
        t_entry = max(2, (exp_dt - datetime.strptime(r_dt, "%Y-%m-%d").date()).days + 5) / 365.0
        one_sig = iv_entry * math.sqrt(t_entry)

        # 0.75σ short strikes
        k_mult = 0.75
        kp = max(1.0, round_to_standard_strike(s_entry, s_entry * (1.0 - k_mult * one_sig)))
        kc = max(1.0, round_to_standard_strike(s_entry, s_entry * (1.0 + k_mult * one_sig)))

        # Wing width for condor (+1.0σ wings)
        wing_sigma = 1.00
        kp_wing = max(1.0, round_to_standard_strike(s_entry, s_entry * (1.0 - (k_mult + wing_sigma) * one_sig)))
        kc_wing = max(1.0, round_to_standard_strike(s_entry, s_entry * (1.0 + (k_mult + wing_sigma) * one_sig)))

        # Mid credits collected at entry
        c_put = bs_price(s_entry, kp, t_entry, RISK_FREE_RATE, iv_entry * 1.04, "put") * 0.97
        c_call = bs_price(s_entry, kc, t_entry, RISK_FREE_RATE, iv_entry * 1.02, "call") * 0.97
        c_put_wing = bs_price(s_entry, kp_wing, t_entry, RISK_FREE_RATE, iv_entry * 1.06, "put") * 1.03
        c_call_wing = bs_price(s_entry, kc_wing, t_entry, RISK_FREE_RATE, iv_entry * 1.04, "call") * 1.03

        # ---------------------------------------------------------------------
        # 1. Uncovered Short Strangle (1W 0.75σ)
        # Margin: 20% of spot
        # ---------------------------------------------------------------------
        margin_strangle = 0.20 * s_entry * 100.0
        pnl_strangle = (c_put + c_call - max(0.0, kp - s_exp) - max(0.0, s_exp - kc)) * 100.0
        # If stop loss triggered at ±1.25σ
        corridor_stop = (s_r < s_entry * (1.0 - 1.25 * one_sig)) or (s_r > s_entry * (1.0 + 1.25 * one_sig))
        if corridor_stop:
            pnl_strangle = min(pnl_strangle, -2.0 * (c_put + c_call) * 100.0)
        roi_strangle = (pnl_strangle / margin_strangle) * 100.0

        # ---------------------------------------------------------------------
        # 2. Defined-Risk Iron Condor (1W 0.75σ, +1.00σ Wings)
        # Max Risk = Wing Width - Net Credit
        # ---------------------------------------------------------------------
        ic_net_credit = (c_put + c_call) - (c_put_wing + c_call_wing)
        ic_wing_width = min(kp - kp_wing, kc_wing - kc)
        margin_ic = max(1.0, (ic_wing_width - ic_net_credit) * 100.0)
        ic_exp_payoff = max(0.0, kp - s_exp) - max(0.0, kp_wing - s_exp) + max(0.0, s_exp - kc) - max(0.0, s_exp - kc_wing)
        pnl_ic = (ic_net_credit - ic_exp_payoff) * 100.0
        roi_ic = (pnl_ic / margin_ic) * 100.0

        # ---------------------------------------------------------------------
        # 3. Cash-Secured Put (CSP / Wheel Stage 1)
        # Capital: 100 x kp in cash
        # ---------------------------------------------------------------------
        cap_csp = kp * 100.0
        put_loss_at_exp = max(0.0, kp - s_exp)
        pnl_csp = (c_put - put_loss_at_exp) * 100.0
        roi_csp = (pnl_csp / cap_csp) * 100.0
        assigned_csp = s_exp < kp
        cost_basis_assigned = kp - c_put

        # ---------------------------------------------------------------------
        # 4. Standard Covered Call (Buy-Write Benchmark)
        # Capital: 100 x s_entry in stock
        # ---------------------------------------------------------------------
        cap_cc = s_entry * 100.0
        stock_gain_exp = s_exp - s_entry
        call_loss_at_exp = max(0.0, s_exp - kc)
        pnl_cc = (c_call + stock_gain_exp - call_loss_at_exp) * 100.0
        roi_cc = (pnl_cc / cap_cc) * 100.0
        shares_called_away_cc = s_exp >= kc

        # ---------------------------------------------------------------------
        # 5. Covered Strangle (Prof. Varner Target Setup)
        # Capital: 100 x s_entry (Stock) + 100 x kp (Cash for Put)
        # ---------------------------------------------------------------------
        cap_cov_strangle = (s_entry + kp) * 100.0
        total_dual_credit = c_call + c_put
        stock_pnl = s_exp - s_entry
        call_payoff = max(0.0, s_exp - kc)
        put_payoff = max(0.0, kp - s_exp)
        # Net: Own stock + sell call + sell put
        pnl_cov_strangle = (total_dual_credit + stock_pnl - call_payoff - put_payoff) * 100.0
        roi_cov_strangle = (pnl_cov_strangle / cap_cov_strangle) * 100.0

        # Also compute ROI on Portfolio Margin (buying power ~ 50% stock + 20% put)
        cap_pm = (0.50 * s_entry + 0.20 * kp) * 100.0
        roi_cov_strangle_pm = (pnl_cov_strangle / cap_pm) * 100.0

        rows.append({
            "ticker": tk,
            "sector": sec,
            "quarter": qtr,
            "earnings_date": ann_dt,
            "reaction_date": r_dt,
            "s_entry": s_entry,
            "s_r": s_r,
            "s_exp": s_exp,
            "s_roll_30d": s_roll_30d,
            "kp": kp,
            "kc": kc,
            "c_put": round(c_put, 2),
            "c_call": round(c_call, 2),
            "dual_credit": round(total_dual_credit, 2),
            # Outcomes
            "roi_strangle": round(roi_strangle, 2),
            "win_strangle": pnl_strangle > 0,
            "roi_ic": round(roi_ic, 2),
            "win_ic": pnl_ic > 0,
            "roi_csp": round(roi_csp, 2),
            "win_csp": pnl_csp > 0,
            "assigned_csp": assigned_csp,
            "roi_cc": round(roi_cc, 2),
            "win_cc": pnl_cc > 0,
            "roi_cov_strangle": round(roi_cov_strangle, 2),
            "roi_cov_strangle_pm": round(roi_cov_strangle_pm, 2),
            "win_cov_strangle": pnl_cov_strangle > 0,
            "put_challenged": s_r < kp,
            "call_challenged": s_r > kc,
        })

        # =====================================================================
        # 6. POST-EARNINGS PUT-SIDE DEFENSE STUDY (When s_r < kp)
        # =====================================================================
        if s_r < kp:
            # The stock gapped down below the short put!
            # Call leg collapsed to ~0.05 (near 100% win on call side)
            call_residual_val = bs_price(s_r, kc, 2/365.0, RISK_FREE_RATE, iv_post, "call")
            call_gain = (c_call - call_residual_val)

            # Put buyback price on Reaction Day close
            put_buyback_ask = bs_price(s_r, kp, 2/365.0, RISK_FREE_RATE, iv_post, "put") * 1.05

            # -----------------------------------------------------------------
            # Policy 1: Hard Close on Reaction Day (Realize Stop Loss)
            # -----------------------------------------------------------------
            p1_pnl = (c_put - put_buyback_ask + call_gain) * 100.0
            p1_win = p1_pnl > 0

            # -----------------------------------------------------------------
            # Policy 2: Calendar Roll (+30 Days, Same Strike kp)
            # Buy back current put at put_buyback_ask, sell new 30d put at kp
            # -----------------------------------------------------------------
            tau_30d = 30.0 / 365.0
            c_roll_p2 = bs_price(s_r, kp, tau_30d, RISK_FREE_RATE, iv_post * 1.04, "put") * 0.96
            net_roll_credit_p2 = c_roll_p2 - put_buyback_ask
            # Payoff at +30 days (s_roll_30d)
            put_payoff_30d_p2 = max(0.0, kp - s_roll_30d)
            p2_pnl = (c_put + call_gain + net_roll_credit_p2 - put_payoff_30d_p2) * 100.0
            p2_win = p2_pnl > 0
            p2_recovered = (not p1_win) and p2_win

            # -----------------------------------------------------------------
            # Policy 3: Roll Down & Out (+30 Days, Recenter Put to New 0.75σ)
            # -----------------------------------------------------------------
            one_sig_30d = iv_post * math.sqrt(tau_30d)
            kp_new = max(1.0, round_to_standard_strike(s_r, s_r * (1.0 - 0.75 * one_sig_30d)))
            c_roll_p3 = bs_price(s_r, kp_new, tau_30d, RISK_FREE_RATE, iv_post * 1.04, "put") * 0.96
            net_roll_credit_p3 = c_roll_p3 - put_buyback_ask
            put_payoff_30d_p3 = max(0.0, kp_new - s_roll_30d)
            p3_pnl = (c_put + call_gain + net_roll_credit_p3 - put_payoff_30d_p3) * 100.0
            p3_win = p3_pnl > 0
            p3_recovered = (not p1_win) and p3_win

            # -----------------------------------------------------------------
            # Policy 4: Recenter Strangle (+30d Put Down + Call Down Closer)
            # Roll put down to kp_new, AND roll call down to s_r * (1 + 0.50σ)
            # -----------------------------------------------------------------
            kc_new = max(1.0, round_to_standard_strike(s_r, s_r * (1.0 + 0.50 * one_sig_30d)))
            c_roll_call = bs_price(s_r, kc_new, tau_30d, RISK_FREE_RATE, iv_post * 1.02, "call") * 0.96
            net_roll_credit_p4 = (c_roll_p3 + c_roll_call) - put_buyback_ask
            call_payoff_30d_p4 = max(0.0, s_roll_30d - kc_new)
            p4_pnl = (c_put + call_gain + net_roll_credit_p4 - put_payoff_30d_p3 - call_payoff_30d_p4) * 100.0
            p4_win = p4_pnl > 0
            p4_recovered = (not p1_win) and p4_win

            # -----------------------------------------------------------------
            # Policy 5: Wheel Assignment & Covered Call Ramp
            # Take assignment of 100 shares at kp on Friday expiration!
            # Cost basis = kp - (c_put + c_call)
            # Sell 30d Covered Call at cost basis
            # -----------------------------------------------------------------
            cost_basis = kp - (c_put + c_call)
            kc_wheel = max(1.0, round_to_standard_strike(cost_basis, max(cost_basis, s_r * (1.0 + 0.25 * one_sig_30d))))
            c_wheel_call = bs_price(s_r, kc_wheel, tau_30d, RISK_FREE_RATE, iv_post * 1.02, "call") * 0.96
            # Outcome at +30 days:
            # Own shares assigned at kp. Share PnL = s_roll_30d - kp.
            # Call payoff = max(0.0, s_roll_30d - kc_wheel)
            wheel_share_pnl = s_roll_30d - kp
            p5_pnl = (c_put + c_call + c_wheel_call + wheel_share_pnl - max(0.0, s_roll_30d - kc_wheel)) * 100.0
            p5_win = p5_pnl > 0
            p5_recovered = (not p1_win) and p5_win
            p5_called_away = s_roll_30d >= kc_wheel

            defensive_rows.append({
                "ticker": tk,
                "sector": sec,
                "reaction_date": r_dt,
                "s_entry": s_entry,
                "s_r": s_r,
                "s_roll_30d": s_roll_30d,
                "kp": kp,
                "gap_down_pct": round(((s_r - s_entry) / s_entry) * 100.0, 2),
                # PnL & Wins
                "p1_hard_close_pnl": round(p1_pnl, 2),
                "p1_win": p1_win,
                "p2_calendar_roll_pnl": round(p2_pnl, 2),
                "p2_win": p2_win,
                "p2_recovered": p2_recovered,
                "p3_roll_down_pnl": round(p3_pnl, 2),
                "p3_win": p3_win,
                "p3_recovered": p3_recovered,
                "p4_recenter_strangle_pnl": round(p4_pnl, 2),
                "p4_win": p4_win,
                "p4_recovered": p4_recovered,
                "p5_wheel_cc_pnl": round(p5_pnl, 2),
                "p5_win": p5_win,
                "p5_recovered": p5_recovered,
                "p5_called_away": p5_called_away,
            })

    df_full = pd.DataFrame(rows)
    df_def = pd.DataFrame(defensive_rows)

    df_full.to_csv(RESULTS_DIR / "covered_strangle_events_detail.csv", index=False)
    df_def.to_csv(RESULTS_DIR / "roll_vs_recenter_defensive_events_detail.csv", index=False)
    print(f"Processed {len(df_full)} full events and {len(df_def)} challenged put-side events.")

    # -------------------------------------------------------------------------
    # Summarize Core Strategies
    # -------------------------------------------------------------------------
    strat_specs = [
        ("1. Uncovered Short Strangle (1W 0.75σ)", "roi_strangle", "win_strangle"),
        ("2. Defined-Risk Iron Condor (1W 0.75σ, +1.0σ Wings)", "roi_ic", "win_ic"),
        ("3. Cash-Secured Put (CSP / Wheel Stage 1)", "roi_csp", "win_csp"),
        ("4. Covered Call (Buy-Write Benchmark)", "roi_cc", "win_cc"),
        ("5. Covered Strangle (Fully Cash-Secured: Stock + CSP)", "roi_cov_strangle", "win_cov_strangle"),
        ("6. Covered Strangle (Portfolio Margin: 50% Stock, 20% Put)", "roi_cov_strangle_pm", "win_cov_strangle"),
    ]
    strat_summary_list = []
    curves_dict = {}
    for name, ret_c, win_c in strat_specs:
        m = compute_portfolio_risk_metrics(df_full, ret_c, win_c, allocation_per_trade=0.035)
        curves_dict[name] = m
        strat_summary_list.append({
            "Strategy": name,
            "Trades": m["n_trades"],
            "Win Rate (%)": m["win_rate_pct"],
            "Mean ROI (%)": m["mean_ret_pct"],
            "Median ROI (%)": m["median_ret_pct"],
            "Profit Factor": m["profit_factor"],
            "Annualized Sharpe": m["sharpe_ann"],
            "Sortino Ratio": m["sortino_ann"],
            "Max Drawdown (%)": m["max_dd_pct"],
            "Ending Equity ($100k)": m["ending_equity"],
        })
    df_strat_summary = pd.DataFrame(strat_summary_list)
    df_strat_summary.to_csv(RESULTS_DIR / "covered_strangle_vs_wheel_strategies_summary.csv", index=False)

    # -------------------------------------------------------------------------
    # Summarize Defensive Policies for Challenged Trades
    # -------------------------------------------------------------------------
    def_summary_list = [
        {
            "Defensive Policy": "1. Hard Close on Reaction Day (Stop Loss)",
            "Challenged Trades": len(df_def),
            "Win Rate (%)": round(df_def["p1_win"].mean() * 100.0, 1),
            "Recovery Rate (%)": 0.0,
            "Mean Net PnL ($)": round(df_def["p1_hard_close_pnl"].mean(), 2),
            "Total PnL ($)": round(df_def["p1_hard_close_pnl"].sum(), 2),
            "Max Single Loss ($)": round(df_def["p1_hard_close_pnl"].min(), 2),
        },
        {
            "Defensive Policy": "2. Calendar Roll Out (+30d, Same Strike kp)",
            "Challenged Trades": len(df_def),
            "Win Rate (%)": round(df_def["p2_win"].mean() * 100.0, 1),
            "Recovery Rate (%)": round(df_def["p2_recovered"].mean() * 100.0, 1),
            "Mean Net PnL ($)": round(df_def["p2_calendar_roll_pnl"].mean(), 2),
            "Total PnL ($)": round(df_def["p2_calendar_roll_pnl"].sum(), 2),
            "Max Single Loss ($)": round(df_def["p2_calendar_roll_pnl"].min(), 2),
        },
        {
            "Defensive Policy": "3. Roll Down & Out (+30d, Recenter Put to 0.75σ)",
            "Challenged Trades": len(df_def),
            "Win Rate (%)": round(df_def["p3_win"].mean() * 100.0, 1),
            "Recovery Rate (%)": round(df_def["p3_recovered"].mean() * 100.0, 1),
            "Mean Net PnL ($)": round(df_def["p3_roll_down_pnl"].mean(), 2),
            "Total PnL ($)": round(df_def["p3_roll_down_pnl"].sum(), 2),
            "Max Single Loss ($)": round(df_def["p3_roll_down_pnl"].min(), 2),
        },
        {
            "Defensive Policy": "4. Recenter Strangle (+30d Put Down + Call Down Closer)",
            "Challenged Trades": len(df_def),
            "Win Rate (%)": round(df_def["p4_win"].mean() * 100.0, 1),
            "Recovery Rate (%)": round(df_def["p4_recovered"].mean() * 100.0, 1),
            "Mean Net PnL ($)": round(df_def["p4_recenter_strangle_pnl"].mean(), 2),
            "Total PnL ($)": round(df_def["p4_recenter_strangle_pnl"].sum(), 2),
            "Max Single Loss ($)": round(df_def["p4_recenter_strangle_pnl"].min(), 2),
        },
        {
            "Defensive Policy": "5. Wheel Assignment & CC Ramp (Take Shares -> Sell CC at Cost)",
            "Challenged Trades": len(df_def),
            "Win Rate (%)": round(df_def["p5_win"].mean() * 100.0, 1),
            "Recovery Rate (%)": round(df_def["p5_recovered"].mean() * 100.0, 1),
            "Mean Net PnL ($)": round(df_def["p5_wheel_cc_pnl"].mean(), 2),
            "Total PnL ($)": round(df_def["p5_wheel_cc_pnl"].sum(), 2),
            "Max Single Loss ($)": round(df_def["p5_wheel_cc_pnl"].min(), 2),
        },
    ]
    df_def_summary = pd.DataFrame(def_summary_list)
    df_def_summary.to_csv(RESULTS_DIR / "roll_vs_recenter_defensive_policies_summary.csv", index=False)

    print("\n" + "=" * 110)
    print(f"CORE STRATEGY COMPARISON ACROSS N = {len(df_full)} EARNINGS EVENTS (JAN–DEC 2026)")
    print("=" * 110)
    print(df_strat_summary.to_string(index=False))

    print("\n" + "=" * 110)
    print(f"PUT-SIDE DEFENSIVE POLICY COMPARISON ACROSS {len(df_def)} CHALLENGED EARNINGS TRADES")
    print("=" * 110)
    print(df_def_summary.to_string(index=False))

    # -------------------------------------------------------------------------
    # Generate Figures
    # -------------------------------------------------------------------------
    generate_covered_strangle_and_wheel_figure(df_full, df_strat_summary, curves_dict)
    generate_roll_vs_recenter_figure(df_def, df_def_summary)

    return df_full, df_strat_summary, df_def, df_def_summary


def generate_covered_strangle_and_wheel_figure(
    df_full: pd.DataFrame,
    df_strat_summary: pd.DataFrame,
    curves_dict: Dict,
):
    plt.rcParams.update({
        "font.family": "sans-serif",
        "font.size": 10.0,
        "axes.titlesize": 11.5,
        "axes.titleweight": "bold",
        "axes.labelsize": 10.5,
    })

    fig, axes = plt.subplots(2, 2, figsize=(16.5, 11.8), dpi=240)
    fig.suptitle(
        f"CHEME 4090: Covered Strangle, Cash-Secured Put (Wheel) & Buy-Write Comparison (Full-Year 2026, N = {len(df_full)} Events)\n"
        "Alpaca Level-3 Compliant Cash-Secured Mechanics vs. Uncovered Short Strangle & Defined-Risk Iron Condor",
        fontsize=12.8,
        fontweight="bold",
        y=0.98,
    )

    # -------------------------------------------------------------------------
    # PANEL A: Cumulative Portfolio Equity Curves ($100,000 Starting Capital)
    # -------------------------------------------------------------------------
    ax1 = axes[0, 0]
    palette = {
        "1. Uncovered Short Strangle (1W 0.75σ)": ("#e76f51", "--", 2.2),
        "2. Defined-Risk Iron Condor (1W 0.75σ, +1.0σ Wings)": ("#2a9d8f", "-.", 2.2),
        "3. Cash-Secured Put (CSP / Wheel Stage 1)": ("#f4a261", ":", 2.2),
        "4. Covered Call (Buy-Write Benchmark)": ("#8d99ae", "-.", 1.8),
        "5. Covered Strangle (Fully Cash-Secured: Stock + CSP)": ("#1b6ca8", "-", 2.8),
        "6. Covered Strangle (Portfolio Margin: 50% Stock, 20% Put)": ("#2b9348", "-", 3.0),
    }

    for name, (col, ls, lw) in palette.items():
        if name in curves_dict:
            m = curves_dict[name]
            eq = m["equity_curve"] / 1000.0  # in $k
            ax1.plot(
                np.arange(len(eq)),
                eq,
                linestyle=ls,
                color=col,
                lw=lw,
                label=f"{name.split(' (')[0]} (${m['ending_equity']/1000.0:.1f}k, Sh {m['sharpe_ann']:.2f})",
            )

    ax1.set_xlabel(f"Event Sequence Across 2026 (N = {len(df_full)} Confirmed Events)")
    ax1.set_ylabel("Portfolio Equity ($k)")
    ax1.set_title("A. Cumulative Equity Curves ($100k Starting Account, 3.5% Alloc)")
    ax1.grid(True, alpha=0.28, linestyle="--")
    ax1.legend(loc="upper left", fontsize=8.2, framealpha=0.92)

    # -------------------------------------------------------------------------
    # PANEL B: Annualized Sharpe Ratio vs. Maximum Drawdown (%)
    # -------------------------------------------------------------------------
    ax2 = axes[0, 1]
    strats = df_strat_summary["Strategy"].tolist()
    sharpes = df_strat_summary["Annualized Sharpe"].tolist()
    max_dds = np.abs(df_strat_summary["Max Drawdown (%)"].tolist())
    cols = ["#e76f51", "#2a9d8f", "#f4a261", "#8d99ae", "#1b6ca8", "#2b9348"]

    clean_labels = [
        "Uncovered Strangle",
        "Iron Condor",
        "Cash-Secured Put",
        "Covered Call",
        "Covered Strangle (Cash)",
        "Covered Strangle (Margin)",
    ]

    for i in range(len(strats)):
        ax2.scatter(max_dds[i], sharpes[i], color=cols[i], s=140, edgecolor="black", lw=1.2, zorder=4)
        offsets = [
            (-1.2, 0.09),   # Uncovered Strangle
            (-6.5, 0.09),   # Iron Condor
            (0.6, -0.10),   # Cash-Secured Put
            (0.7, 0.05),    # Covered Call
            (0.7, -0.09),   # Covered Strangle (Cash)
            (0.7, 0.03),    # Covered Strangle (Margin)
        ]
        dx, dy = offsets[i]
        ax2.annotate(
            f"{clean_labels[i]}\n(Sh: {sharpes[i]:.2f}, DD: -{max_dds[i]:.1f}%)",
            (max_dds[i], sharpes[i]),
            xytext=(max_dds[i] + dx, sharpes[i] + dy),
            fontsize=8.2,
            fontweight="bold",
        )

    ax2.set_xlim(0, max(max_dds) + 3.5)
    ax2.set_ylim(min(sharpes) - 0.18, max(sharpes) + 0.25)
    ax2.set_xlabel("|Maximum Account Drawdown| (%) [Lower is Better]")
    ax2.set_ylabel("Annualized Sharpe Ratio [Higher is Better]")
    ax2.set_title("B. Risk-Adjusted Quality: Sharpe Ratio vs. Tail Drawdown")
    ax2.grid(True, alpha=0.28, linestyle="--")

    # -------------------------------------------------------------------------
    # PANEL C: Win Rate (%) vs. Mean ROI (%) per Event
    # -------------------------------------------------------------------------
    ax3 = axes[1, 0]
    bx = np.arange(len(strats))
    bw = 0.38
    b1 = ax3.bar(bx - bw/2, df_strat_summary["Win Rate (%)"], width=bw, color="#1b6ca8", edgecolor="black", lw=0.8, label="Win Rate (%)")
    ax3_r = ax3.twinx()
    b2 = ax3_r.bar(bx + bw/2, df_strat_summary["Mean ROI (%)"], width=bw, color="#2b9348", edgecolor="black", lw=0.8, label="Mean ROI (%)")

    ax3.set_xticks(bx)
    ax3.set_xticklabels(clean_labels, rotation=18, ha="right", fontsize=8.5)
    ax3.set_ylabel("Win Rate (%)", color="#1b6ca8", fontweight="bold")
    ax3_r.set_ylabel("Mean Return on Investment (ROI %) per Event", color="#2b9348", fontweight="bold")
    ax3.set_title("C. Win Rate (%) and Mean ROI (%) Across Strategies")
    ax3.grid(True, axis="y", alpha=0.28, linestyle="--")
    ax3.set_ylim(50, 95)

    # -------------------------------------------------------------------------
    # PANEL D: Ending Capital Growth Comparison ($100k Account)
    # -------------------------------------------------------------------------
    ax4 = axes[1, 1]
    end_eqs = df_strat_summary["Ending Equity ($100k)"].values
    bars = ax4.barh(bx, end_eqs, height=0.55, color=cols, edgecolor="black", lw=0.9)
    ax4.axvline(100000, color="black", lw=1.0, linestyle="--", label="Starting Capital ($100k)")
    ax4.set_yticks(bx)
    ax4.set_yticklabels(clean_labels, fontsize=8.8, fontweight="medium")
    ax4.set_xlim(0, max(112000, float(np.max(end_eqs)) * 1.13))
    ax4.set_xlabel("Ending Portfolio Equity ($)")
    ax4.set_title("D. Ending Portfolio Growth on $100,000 Starting Account")
    ax4.grid(True, axis="x", alpha=0.28, linestyle="--")
    for bar, val in zip(bars, end_eqs):
        ax4.text(val + 1200, bar.get_y() + bar.get_height() / 2, f"${val:,.0f}", va="center", fontsize=8.8, fontweight="bold")

    plt.tight_layout(rect=[0, 0.01, 1, 0.94])
    out_fig = FIGURES_DIR / "covered_strangle_and_wheel_study.png"
    plt.savefig(out_fig, dpi=240)
    plt.close(fig)
    print(f"Saved Covered Strangle Strategy figure -> {out_fig}")


def generate_roll_vs_recenter_figure(
    df_def: pd.DataFrame,
    df_def_summary: pd.DataFrame,
):
    plt.rcParams.update({
        "font.family": "sans-serif",
        "font.size": 10.0,
        "axes.titlesize": 11.5,
        "axes.titleweight": "bold",
        "axes.labelsize": 10.5,
    })

    fig, axes = plt.subplots(2, 2, figsize=(16.5, 11.8), dpi=240)
    fig.suptitle(
        f"CHEME 4090: Active Defensive Management of Challenged Put Trades (N = {len(df_def)} Downside Gaps in 2026)\n"
        "Hard Close (Stop Loss) vs. Calendar Roll (+30d) vs. Roll Down & Out vs. Recenter Strangle vs. Wheel Assignment",
        fontsize=12.8,
        fontweight="bold",
        y=0.98,
    )

    policies = df_def_summary["Defensive Policy"].tolist()
    clean_pols = [p.split(" (")[0].replace("1. ", "").replace("2. ", "").replace("3. ", "").replace("4. ", "").replace("5. ", "") for p in policies]
    px = np.arange(len(policies))
    cols = ["#d62828", "#f4a261", "#2a9d8f", "#1b6ca8", "#2b9348"]

    # -------------------------------------------------------------------------
    # PANEL A: Recovery Rate (%) across Defensive Rules
    # -------------------------------------------------------------------------
    ax1 = axes[0, 0]
    rec_rates = df_def_summary["Recovery Rate (%)"].values
    bars1 = ax1.bar(px, rec_rates, width=0.52, color=cols, edgecolor="black", lw=0.9)
    ax1.set_xticks(px)
    ax1.set_xticklabels(clean_pols, rotation=18, ha="right", fontsize=8.8)
    ax1.set_ylabel("Recovery Rate (% of Challenged Trades Healed to Profit)", fontweight="bold")
    ax1.set_title("A. Recovery Rate (%): Turning Downside Losses into Net Gains")
    ax1.grid(True, axis="y", alpha=0.28, linestyle="--")
    ax1.set_ylim(0, max(28.0, float(np.max(rec_rates)) * 1.35))
    for bar, val in zip(bars1, rec_rates):
        ax1.text(bar.get_x() + bar.get_width()/2, val + 0.8, f"{val:.1f}%", ha="center", va="bottom", fontsize=9.2, fontweight="bold")

    # -------------------------------------------------------------------------
    # PANEL B: Mean Net Dollar PnL per Challenged Trade ($)
    # -------------------------------------------------------------------------
    ax2 = axes[0, 1]
    mean_pnls = df_def_summary["Mean Net PnL ($)"].values
    bars2 = ax2.bar(px, mean_pnls, width=0.52, color=cols, edgecolor="black", lw=0.9)
    ax2.axhline(0, color="black", lw=1.0)
    ax2.set_xticks(px)
    ax2.set_xticklabels(clean_pols, rotation=18, ha="right", fontsize=8.8)
    ax2.set_ylabel("Mean Net PnL per Challenged Trade ($)", fontweight="bold")
    ax2.set_title("B. Average Dollar PnL per Challenged Trade: Loss vs. Healed PnL")
    ax2.grid(True, axis="y", alpha=0.28, linestyle="--")
    y_min_b = min(-640.0, float(np.min(mean_pnls)) * 1.22)
    y_max_b = max(40.0, float(np.max(mean_pnls)) * 1.22)
    ax2.set_ylim(y_min_b, y_max_b)
    for bar, val in zip(bars2, mean_pnls):
        y_pos = val + 15 if val >= 0 else val - 38
        ax2.text(bar.get_x() + bar.get_width()/2, y_pos, f"${val:+,.0f}", ha="center", va="bottom", fontsize=9.2, fontweight="bold")

    # -------------------------------------------------------------------------
    # PANEL C: Cumulative PnL Across All Challenged Trades ($)
    # -------------------------------------------------------------------------
    ax3 = axes[1, 0]
    # Reconstruct cumulative PnL sequences
    cum_p1 = np.cumsum(df_def["p1_hard_close_pnl"].values)
    cum_p2 = np.cumsum(df_def["p2_calendar_roll_pnl"].values)
    cum_p3 = np.cumsum(df_def["p3_roll_down_pnl"].values)
    cum_p4 = np.cumsum(df_def["p4_recenter_strangle_pnl"].values)
    cum_p5 = np.cumsum(df_def["p5_wheel_cc_pnl"].values)

    tr_idx = np.arange(1, len(df_def) + 1)
    ax3.plot(tr_idx, cum_p1, color="#d62828", linestyle="--", lw=2.2, label=f"1. Hard Close (Total: ${cum_p1[-1]:+,.0f})")
    ax3.plot(tr_idx, cum_p2, color="#f4a261", linestyle="-.", lw=2.0, label=f"2. Calendar Roll (Total: ${cum_p2[-1]:+,.0f})")
    ax3.plot(tr_idx, cum_p3, color="#2a9d8f", linestyle=":", lw=2.0, label=f"3. Roll Down & Out (Total: ${cum_p3[-1]:+,.0f})")
    ax3.plot(tr_idx, cum_p4, color="#1b6ca8", linestyle="-", lw=2.5, label=f"4. Recenter Strangle* (Total: ${cum_p4[-1]:+,.0f})")
    ax3.plot(tr_idx, cum_p5, color="#2b9348", linestyle="-", lw=2.8, label=f"5. Wheel Assignment* (Total: ${cum_p5[-1]:+,.0f})")

    ax3.axhline(0, color="black", lw=0.9)
    ax3.set_xlabel(f"Challenged Trade Sequence (N = {len(df_def)} Downside Breaches)")
    ax3.set_ylabel("Cumulative Strategy PnL ($)", fontweight="bold")
    ax3.set_title("C. Cumulative PnL Trajectory on Challenged Trades")
    ax3.grid(True, alpha=0.28, linestyle="--")
    ax3.legend(loc="lower left", fontsize=8.2, framealpha=0.94)

    # -------------------------------------------------------------------------
    # PANEL D: Win Rate (%) on Challenged Trades After 30-Day Management
    # -------------------------------------------------------------------------
    ax4 = axes[1, 1]
    win_rates = df_def_summary["Win Rate (%)"].values
    bars4 = ax4.barh(px, win_rates, height=0.52, color=cols, edgecolor="black", lw=0.9)
    ax4.set_yticks(px)
    ax4.set_yticklabels(clean_pols, fontsize=8.8, fontweight="medium")
    ax4.set_xlabel("Final Trade Win Rate (%) [After 30-Day Resolution]", fontweight="bold")
    ax4.set_title("D. Final Win Rate (%) on Challenged Trades After Defense")
    ax4.grid(True, axis="x", alpha=0.28, linestyle="--")
    ax4.set_xlim(0, 68)
    for bar, val in zip(bars4, win_rates):
        ax4.text(val + 1.2, bar.get_y() + bar.get_height()/2, f"{val:.1f}%", va="center", fontsize=9.0, fontweight="bold")

    plt.tight_layout(rect=[0, 0.01, 1, 0.94])
    out_fig = FIGURES_DIR / "roll_vs_recenter_vs_close_study.png"
    plt.savefig(out_fig, dpi=240)
    plt.close(fig)
    print(f"Saved Defensive Policies figure -> {out_fig}")


if __name__ == "__main__":
    run_covered_strangle_and_wheel_study()
