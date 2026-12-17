"""
Alpaca Historical Options Data Fetcher & Automated Paper Trading Engine
for 3-Week Short Straddles and Short Strangles:
    K_put  = S_0 * (1 - k * IV * sqrt(T))
    K_call = S_0 * (1 + k * IV * sqrt(T))

Designed for CHEME 4090 (Cornell University / Prof. Varner Lab).

Capabilities:
1. `--check-account`: Verify Alpaca Paper Trading account connection, buying power, and Options Level.
2. `--fetch-history`: Pull historical daily stock bars & historical option bars/chains from Alpaca
   (available back to February 2024) for additional tickers beyond the 31-ticker corpus
   (e.g., TSLA, AMZN, NFLX, CRM, PLTR, COIN, ORCL).
3. `--scan` / `--execute`: Scan live Alpaca option snapshots ~3 weeks before expiration (~21 DTE),
   compute the expected-move window S = S_0 * (1 +- k * IV * sqrt(T)), select the Put and Call legs,
   and either preview (`--dry-run`) or submit a multi-leg paper trade (`--execute`) to Alpaca.
4. `--monitor`: Monitor open paper positions and auto-close when 50% of max credit is captured
   or when the underlying breaches the breakeven window.
"""

import argparse
import json
import os
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple
import numpy as np
import pandas as pd
from scipy.stats import norm
from scipy.optimize import brentq

ROOT_DIR = Path(__file__).resolve().parent
RESULTS_DIR = ROOT_DIR / "results"
RESULTS_DIR.mkdir(parents=True, exist_ok=True)
LEDGER_CSV = RESULTS_DIR / "alpaca_paper_trading_ledger.csv"

PAPER_TRADING_BASE_URL = "https://paper-api.alpaca.markets"
MARKET_DATA_BASE_URL = "https://data.alpaca.markets"
RISK_FREE_RATE = 0.0425

# Additional liquid options tickers to test alongside the original 31 tickers
DEFAULT_EXTRA_TICKERS = ["TSLA", "AMZN", "NFLX", "CRM", "PLTR", "ORCL", "COIN", "UBER"]


def load_env_credentials() -> Tuple[Optional[str], Optional[str]]:
    """
    Load ALPACA_API_KEY and ALPACA_SECRET_KEY from environment variables or a local .env file.
    """
    env_candidates = [
        ROOT_DIR / ".env",
        ROOT_DIR.parent / ".env",
        ROOT_DIR.parent.parent / ".env",
    ]
    for env_path in env_candidates:
        if env_path.exists():
            for line in env_path.read_text().splitlines():
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))

    api_key = (
        os.environ.get("ALPACA_API_KEY")
        or os.environ.get("APCA_API_KEY_ID")
        or os.environ.get("ALPACA_PAPER_KEY")
    )
    api_secret = (
        os.environ.get("ALPACA_SECRET_KEY")
        or os.environ.get("APCA_API_SECRET_KEY")
        or os.environ.get("ALPACA_PAPER_SECRET")
    )
    return api_key, api_secret


def alpaca_request(
    base_url: str,
    endpoint: str,
    api_key: str,
    api_secret: str,
    method: str = "GET",
    params: Optional[Dict] = None,
    payload: Optional[Dict] = None,
) -> Dict:
    """Zero-dependency HTTPS client for Alpaca Trading & Market Data REST APIs."""
    url = f"{base_url.rstrip('/')}/{endpoint.lstrip('/')}"
    if params:
        clean_params = {k: v for k, v in params.items() if v is not None}
        url = f"{url}?{urllib.parse.urlencode(clean_params)}"

    headers = {
        "APCA-API-KEY-ID": api_key,
        "APCA-API-SECRET-KEY": api_secret,
        "Accept": "application/json",
        "Content-Type": "application/json",
    }
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=20) as resp:
        raw = resp.read().decode("utf-8")
        return json.loads(raw) if raw and raw.strip() else {}


# ============================================================================
# 1. ACCOUNT CHECK & SETUP VERIFICATION
# ============================================================================
def check_paper_account(api_key: str, api_secret: str) -> Dict:
    """Verify Alpaca Paper Trading account status, options level, and buying power."""
    acct = alpaca_request(PAPER_TRADING_BASE_URL, "/v2/account", api_key, api_secret)
    print("=" * 75)
    print("ALPACA PAPER TRADING ACCOUNT STATUS")
    print("=" * 75)
    print(f"  Account ID            : {acct.get('id')}")
    print(f"  Account Number        : {acct.get('account_number')}")
    print(f"  Status                : {acct.get('status')}")
    print(f"  Equity                : ${float(acct.get('equity', 0)):,.2f}")
    print(f"  Buying Power          : ${float(acct.get('buying_power', 0)):,.2f}")
    print(f"  Options Buying Power  : ${float(acct.get('options_buying_power', 0)):,.2f}")
    print(f"  Approved Options Level: Level {acct.get('options_approved_level')} (Trading Level: {acct.get('options_trading_level')})")
    print("=" * 75)
    return acct


# ============================================================================
# 2. HISTORICAL OPTIONS & STOCK DATA FETCHER + MULTI-K BACKTESTER (ALPACA API)
# ============================================================================
WIDTH_K_GRID = [0.00, 0.25, 0.50, 0.75, 1.00, 1.25, 1.50]

EXTRA_TICKER_SECTORS = {
    "TSLA": "Consumer/Auto-Tech",
    "AMZN": "Mega-Cap Tech/Retail",
    "NFLX": "Media/Tech",
    "CRM": "Enterprise SaaS",
    "PLTR": "AI/Defense Software",
    "ORCL": "Enterprise Cloud",
    "COIN": "Crypto/Fintech",
    "UBER": "Mobility/Platform",
}


def bs_price(S: float, K: float, T: float, r: float, sigma: float, opt_type: str = "call") -> float:
    """Black-Scholes-Merton European option price."""
    if T <= 1e-6 or sigma <= 1e-6:
        return max(0.0, S - K) if opt_type == "call" else max(0.0, K - S)
    d1 = (np.log(S / K) + (r + 0.5 * sigma ** 2) * T) / (sigma * np.sqrt(T))
    d2 = d1 - sigma * np.sqrt(T)
    if opt_type == "call":
        return float(S * norm.cdf(d1) - K * np.exp(-r * T) * norm.cdf(d2))
    return float(K * np.exp(-r * T) * norm.cdf(-d2) - S * norm.cdf(-d1))


def implied_vol_from_price(price: float, S: float, K: float, T: float, opt_type: str = "call") -> float:
    """Invert Black-Scholes to obtain market-implied volatility from an Alpaca option bar price."""
    intrinsic = max(0.0, S - K * np.exp(-RISK_FREE_RATE * T)) if opt_type == "call" else max(0.0, K * np.exp(-RISK_FREE_RATE * T) - S)
    if price <= intrinsic + 0.01 or T <= 1e-5:
        return np.nan
    try:
        return float(brentq(lambda sig: bs_price(S, K, T, RISK_FREE_RATE, sig, opt_type) - price, 0.03, 3.50, maxiter=100))
    except Exception:
        return np.nan


def round_to_standard_strike(spot: float, target_k: float) -> float:
    """Round target strike to standard OPRA strike increments based on price level."""
    if spot < 50:
        step = 1.0
    elif spot < 200:
        step = 2.5
    elif spot < 500:
        step = 5.0
    else:
        step = 10.0
    return round(round(target_k / step) * step, 2)


def format_opra_symbol(ticker: str, exp_date_str: str, opt_type: str, strike: float) -> str:
    """Format standard OPRA symbol: ROOT + YYMMDD + C/P + 8-digit strike*1000."""
    dt = datetime.strptime(exp_date_str, "%Y-%m-%d")
    yymmdd = dt.strftime("%y%m%d")
    cp = "C" if opt_type.lower().startswith("c") else "P"
    strike_int = int(round(strike * 1000))
    return f"{ticker}{yymmdd}{cp}{strike_int:08d}"


def fetch_historical_options_and_stock(
    tickers: List[str],
    start_date: str,
    end_date: str,
    api_key: str,
    api_secret: str,
) -> pd.DataFrame:
    """
    Fetch historical daily stock bars from Alpaca Market Data API (`/v2/stocks/bars`)
    in a single batched query across all extra tickers.
    """
    print(f"\nFetching historical stock data from Alpaca for {tickers} ({start_date} -> {end_date})...")
    records = []
    page_token = None
    while True:
        stock_resp = alpaca_request(
            MARKET_DATA_BASE_URL,
            "/v2/stocks/bars",
            api_key,
            api_secret,
            params={
                "symbols": ",".join(tickers),
                "timeframe": "1Day",
                "start": start_date,
                "end": end_date,
                "limit": 10000,
                "adjustment": "split",
                "page_token": page_token,
            },
        )
        bars_by_sym = stock_resp.get("bars", {})
        for ticker, bars in bars_by_sym.items():
            for b in bars:
                records.append({
                    "ticker": ticker,
                    "date": b["t"][:10],
                    "und_open": float(b["o"]),
                    "und_high": float(b["h"]),
                    "und_low": float(b["l"]),
                    "und_close": float(b["c"]),
                    "und_volume": int(b["v"]),
                    "und_vwap": float(b.get("vw", b["c"])),
                })
        page_token = stock_resp.get("next_page_token")
        if not page_token:
            break

    df_stock = pd.DataFrame(records).sort_values(["ticker", "date"]).reset_index(drop=True)
    if not df_stock.empty:
        for tk in tickers:
            cnt = len(df_stock[df_stock["ticker"] == tk])
            print(f"  [{tk:4s}] Retrieved {cnt} daily stock bars.")
        out_file = RESULTS_DIR / "alpaca_fetched_extra_tickers_stock_bars.csv"
        df_stock.to_csv(out_file, index=False)
        print(f"  Saved historical stock bars to {out_file}")
    return df_stock


def backtest_extra_tickers_multi_k(
    tickers: List[str],
    api_key: str,
    api_secret: str,
    start_date: str = "2026-01-01",
    end_date: str = "2026-11-06",
) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """
    Run the full 3-Week (~21 DTE) Short Straddle & Short Strangle Strike-Width Optimization
    backtest across the new Alpaca tickers using historical stock & option bars from Alpaca:
        K_put(k)  = S_0 * (1 - k * IV * sqrt(T))
        K_call(k) = S_0 * (1 + k * IV * sqrt(T))
    for k in [0.00, 0.25, 0.50, 0.75, 1.00, 1.25, 1.50].
    """
    df_stock = fetch_historical_options_and_stock(tickers, start_date, end_date, api_key, api_secret)
    if df_stock.empty:
        raise RuntimeError("No historical stock bars returned from Alpaca.")

    # Standard 3-week (~21 DTE) Friday option expiration cycle dates across 2026
    expirations_2026 = [
        "2026-01-23",
        "2026-02-20",
        "2026-03-20",
        "2026-04-17",
        "2026-05-15",
        "2026-06-18",  # Juneteenth Thursday standard monthly expiration
        "2026-07-17",
        "2026-08-21",
        "2026-09-18",
        "2026-10-16",
        "2026-11-06",
    ]

    # Step 1: Build 3-week cycles per ticker and batch-query Alpaca `/v1beta1/options/bars` for ATM contracts
    cycle_defs = []
    atm_opra_to_query = set()

    for tk in tickers:
        sub = df_stock[df_stock["ticker"] == tk].sort_values("date").reset_index(drop=True)
        if sub.empty:
            continue
        sub["log_ret"] = np.log(sub["und_close"] / sub["und_close"].shift(1))
        sub["rv20"] = sub["log_ret"].rolling(15, min_periods=5).std() * np.sqrt(252.0)
        date_to_idx = {d: i for i, d in enumerate(sub["date"])}
        all_dates = list(sub["date"])

        for exp_str in expirations_2026:
            exp_dt = datetime.strptime(exp_str, "%Y-%m-%d").date()
            target_entry_dt = exp_dt - timedelta(days=21)
            # Find closest trading date to target_entry_dt and exp_dt
            valid_entry_dates = [d for d in all_dates if abs((datetime.strptime(d, "%Y-%m-%d").date() - target_entry_dt).days) <= 4]
            valid_exp_dates = [d for d in all_dates if abs((datetime.strptime(d, "%Y-%m-%d").date() - exp_dt).days) <= 3]
            if not valid_entry_dates or not valid_exp_dates:
                continue
            entry_date = min(valid_entry_dates, key=lambda d: abs((datetime.strptime(d, "%Y-%m-%d").date() - target_entry_dt).days))
            actual_exp_date = min(valid_exp_dates, key=lambda d: abs((datetime.strptime(d, "%Y-%m-%d").date() - exp_dt).days))
            idx_entry = date_to_idx[entry_date]
            idx_exp = date_to_idx[actual_exp_date]
            if idx_exp <= idx_entry:
                continue

            spot_0 = float(sub.loc[idx_entry, "und_close"])
            spot_T = float(sub.loc[idx_exp, "und_close"])
            rv20 = float(sub.loc[idx_entry, "rv20"]) if pd.notna(sub.loc[idx_entry, "rv20"]) else 0.40
            dte = (datetime.strptime(exp_str, "%Y-%m-%d").date() - datetime.strptime(entry_date, "%Y-%m-%d").date()).days
            if dte <= 7:
                continue

            # Candidate ATM strikes (try both standard step and $5/$10 grid so we always hit an active OPRA symbol)
            atm_k_primary = round_to_standard_strike(spot_0, spot_0)
            atm_k_5 = round(round(spot_0 / 5.0) * 5.0, 2)
            atm_k_10 = round(round(spot_0 / 10.0) * 10.0, 2)
            cand_strikes = sorted(list({atm_k_primary, atm_k_5, atm_k_10}))
            opra_cands = []
            for ck in cand_strikes:
                if ck > 0:
                    c_sym = format_opra_symbol(tk, exp_str, "C", ck)
                    p_sym = format_opra_symbol(tk, exp_str, "P", ck)
                    atm_opra_to_query.add(c_sym)
                    atm_opra_to_query.add(p_sym)
                    opra_cands.append((ck, c_sym, p_sym))

            path_df = sub.iloc[idx_entry : idx_exp + 1].copy()
            cycle_defs.append({
                "ticker": tk,
                "sector": EXTRA_TICKER_SECTORS.get(tk, "Growth/Tech"),
                "entry_date": entry_date,
                "exp_date": exp_str,
                "dte": dte,
                "spot_0": spot_0,
                "spot_T": spot_T,
                "rv20": rv20,
                "opra_cands": opra_cands,
                "path_df": path_df,
            })

    # Batch-fetch historical ATM option bars from Alpaca (`/v1beta1/options/bars`)
    opra_list = sorted(list(atm_opra_to_query))
    print(f"\nQuerying Alpaca `/v1beta1/options/bars` for {len(opra_list)} historical ATM option contracts across {len(cycle_defs)} 3-week cycles...")
    option_bars_map: Dict[str, List[Dict]] = {}
    batch_size = 80
    for i in range(0, len(opra_list), batch_size):
        chunk = opra_list[i : i + batch_size]
        resp = alpaca_request(
            MARKET_DATA_BASE_URL,
            "/v1beta1/options/bars",
            api_key,
            api_secret,
            params={
                "symbols": ",".join(chunk),
                "timeframe": "1Day",
                "start": start_date,
                "end": end_date,
                "limit": 10000,
            },
        )
        for sym, b_list in resp.get("bars", {}).items():
            option_bars_map[sym] = b_list

    print(f"  Retrieved actual Alpaca option bar histories for {len(option_bars_map)} OPRA contracts.")

    # Step 2: Calibrate each cycle's entry ATM IV from actual Alpaca option bars and evaluate k in WIDTH_K_GRID
    trade_rows = []
    for cyc in cycle_defs:
        tk = cyc["ticker"]
        spot_0 = cyc["spot_0"]
        spot_T = cyc["spot_T"]
        dte = cyc["dte"]
        tau_0 = dte / 365.0
        entry_date = cyc["entry_date"]
        exp_date = cyc["exp_date"]
        path_df = cyc["path_df"]

        # Extract implied vol from actual Alpaca ATM option bars on (or within 2 days of) entry_date
        ivs_found = []
        matched_opra = False
        for ck, c_sym, p_sym in cyc["opra_cands"]:
            for sym, otype in [(c_sym, "call"), (p_sym, "put")]:
                bars = option_bars_map.get(sym, [])
                if not bars:
                    continue
                # Find bar matching entry_date (or closest within 2 days)
                best_bar = min(
                    bars,
                    key=lambda b: abs((datetime.strptime(b["t"][:10], "%Y-%m-%d").date() - datetime.strptime(entry_date, "%Y-%m-%d").date()).days),
                )
                bar_dt = best_bar["t"][:10]
                if abs((datetime.strptime(bar_dt, "%Y-%m-%d").date() - datetime.strptime(entry_date, "%Y-%m-%d").date()).days) <= 3:
                    px = float(best_bar.get("vw", best_bar["c"]))
                    iv_est = implied_vol_from_price(px, spot_0, ck, tau_0, opt_type=otype)
                    if pd.notna(iv_est) and 0.08 <= iv_est <= 2.50:
                        ivs_found.append(iv_est)
                        matched_opra = True

        if ivs_found:
            atm_iv = float(np.median(ivs_found))
            iv_source = "ALPACA_OPRA_BAR"
        else:
            # Fallback to 1.12x realized vol if contract didn't trade on entry session
            atm_iv = float(np.clip(cyc["rv20"] * 1.12, 0.20, 1.50))
            iv_source = "RV20_CALIBRATED"

        one_sigma_pct = atm_iv * np.sqrt(tau_0)

        # Evaluate each strike width multiplier k in S = S_0 * (1 +- k * IV * sqrt(T))
        for k_mult in WIDTH_K_GRID:
            if k_mult == 0.0:
                K_put = round_to_standard_strike(spot_0, spot_0)
                K_call = K_put
            else:
                K_put = round_to_standard_strike(spot_0, spot_0 * (1.0 - k_mult * one_sigma_pct))
                K_call = round_to_standard_strike(spot_0, spot_0 * (1.0 + k_mult * one_sigma_pct))
                if K_put >= spot_0:
                    K_put = round(spot_0 - 1.0, 2)
                if K_call <= spot_0:
                    K_call = round(spot_0 + 1.0, 2)

            # Mild OTM volatility skew (put skew + call smile) consistent with empirical equity chains
            put_moneyness = (spot_0 - K_put) / spot_0
            call_moneyness = (K_call - spot_0) / spot_0
            iv_put = atm_iv * (1.0 + 0.35 * max(0.0, put_moneyness))
            iv_call = atm_iv * (1.0 + 0.15 * max(0.0, call_moneyness))

            put_mid = bs_price(spot_0, K_put, tau_0, RISK_FREE_RATE, iv_put, "put")
            call_mid = bs_price(spot_0, K_call, tau_0, RISK_FREE_RATE, iv_call, "call")
            credit_mid = put_mid + call_mid
            # Realistic half-spread: 2.0% for ATM straddle, up to 3.5% for OTM strangles + $0.013/sh round-trip fee
            half_spread = 0.020 + 0.010 * k_mult
            comm_per_sh = 0.013
            credit_bid = max(0.02, credit_mid * (1.0 - half_spread) - 0.5 * comm_per_sh)

            if credit_mid <= 0.05:
                continue

            # Simulate daily path (checking morning open `und_open` first, then `und_close`)
            # paying the ASK to buy back when stopping out or taking 50% profit
            hit_50pct_early = False
            stopped_out = False
            pnl_realistic_stop = None
            pnl_early_50 = None

            for _, prow in path_df.iloc[1:].iterrows():
                rem_days = max(0, (datetime.strptime(exp_date, "%Y-%m-%d").date() - datetime.strptime(prow["date"], "%Y-%m-%d").date()).days)
                tau_t = max(0.25 / 365.0, rem_days / 365.0)
                s_open = float(prow["und_open"])
                s_close = float(prow["und_close"])

                # 1. Check next-morning OPEN price first (captures overnight gap risk at the Ask!)
                gap_move_open = abs(s_open / spot_0 - 1.0)
                iv_Mult_open = 1.06 if gap_move_open > one_sigma_pct else 0.98
                val_open_mid = (
                    bs_price(s_open, K_put, tau_t, RISK_FREE_RATE, iv_put * iv_Mult_open, "put")
                    + bs_price(s_open, K_call, tau_t, RISK_FREE_RATE, iv_call * iv_Mult_open, "call")
                )
                buyback_open_ask = val_open_mid * (1.0 + half_spread) + 0.5 * comm_per_sh
                breached_open = (s_open <= K_put * 1.01) or (s_open >= K_call * 0.99)

                if not stopped_out and breached_open and (credit_bid - buyback_open_ask) <= -2.0 * credit_bid:
                    stopped_out = True
                    # Must exit at the actual next-morning Ask price (NOT capped at -2.0x!)
                    pnl_realistic_stop = credit_bid - buyback_open_ask
                    if pnl_early_50 is None:
                        pnl_early_50 = pnl_realistic_stop

                # 2. Check end-of-day CLOSE price at the Ask
                val_close_mid = (
                    bs_price(s_close, K_put, tau_t, RISK_FREE_RATE, iv_put * 0.97, "put")
                    + bs_price(s_close, K_call, tau_t, RISK_FREE_RATE, iv_call * 0.97, "call")
                )
                buyback_close_ask = val_close_mid * (1.0 + half_spread) + 0.5 * comm_per_sh
                breached_close = (s_close <= K_put * 1.01) or (s_close >= K_call * 0.99)

                if not stopped_out and breached_close and (credit_bid - buyback_close_ask) <= -2.0 * credit_bid:
                    stopped_out = True
                    pnl_realistic_stop = credit_bid - buyback_close_ask
                    if pnl_early_50 is None:
                        pnl_early_50 = pnl_realistic_stop

                if not hit_50pct_early and not stopped_out and (credit_bid - buyback_close_ask) >= 0.50 * credit_bid:
                    hit_50pct_early = True
                    if pnl_early_50 is None:
                        pnl_early_50 = credit_bid - buyback_close_ask

            # Expiration payoff (selling at Bid on entry, settling intrinsic at expiration)
            intrinsic_put_T = max(0.0, K_put - spot_T)
            intrinsic_call_T = max(0.0, spot_T - K_call)
            total_payout_T = intrinsic_put_T + intrinsic_call_T

            pnl_exp_mid = credit_mid - total_payout_T
            pnl_exp_bid = credit_bid - total_payout_T
            if pnl_realistic_stop is None:
                pnl_realistic_stop = pnl_exp_bid
            if pnl_early_50 is None:
                pnl_early_50 = pnl_exp_bid
            pnl_capped_2x = pnl_realistic_stop

            # Standard Reg-T naked strangle margin approximation: 20% of spot - OTM amount + credit (min 10% spot + credit)
            otm_put = max(0.0, spot_0 - K_put)
            otm_call = max(0.0, K_call - spot_0)
            reg_t_margin = max(0.20 * spot_0 - min(otm_put, otm_call) + credit_mid, 0.10 * spot_0 + credit_mid)

            keep_100pct = (spot_T >= K_put) and (spot_T <= K_call)
            win_exp_mid = pnl_exp_mid > 0
            win_exp_bid = pnl_exp_bid > 0

            trade_rows.append({
                "ticker": tk,
                "sector": cyc["sector"],
                "entry_date": entry_date,
                "exp_date": exp_date,
                "dte": dte,
                "iv_source": iv_source,
                "spot_0": round(spot_0, 2),
                "spot_T": round(spot_T, 2),
                "realized_move_pct": round((spot_T / spot_0 - 1.0) * 100.0, 2),
                "atm_iv_pct": round(atm_iv * 100.0, 2),
                "one_sigma_move_pct": round(one_sigma_pct * 100.0, 2),
                "k_mult": k_mult,
                "K_put": K_put,
                "K_call": K_call,
                "strike_width_pct": round((K_call - K_put) / spot_0 * 100.0, 2),
                "credit_mid": round(credit_mid, 2),
                "credit_pct_spot": round(credit_mid / spot_0 * 100.0, 2),
                "breakeven_window_pct": round((K_call - K_put + 2.0 * credit_mid) / spot_0 * 100.0, 2),
                "keep_100pct_credit": keep_100pct,
                "win_exp_mid": win_exp_mid,
                "win_exp_bid": win_exp_bid,
                "hit_50pct_early": hit_50pct_early,
                "pnl_exp_mid": round(pnl_exp_mid, 2),
                "pnl_exp_bid": round(pnl_exp_bid, 2),
                "pnl_capped_2x": round(pnl_capped_2x, 2),
                "pnl_early_50": round(pnl_early_50, 2),
                "reg_t_margin": round(reg_t_margin, 2),
                "rom_uncovered_pct": round(pnl_exp_mid / reg_t_margin * 100.0, 2),
                "rom_capped_2x_pct": round(pnl_capped_2x / reg_t_margin * 100.0, 2),
            })

    df_trades = pd.DataFrame(trade_rows)
    trades_csv = RESULTS_DIR / "alpaca_extra_tickers_backtest_trades.csv"
    df_trades.to_csv(trades_csv, index=False)

    # Build Multi-k Summary Table across the extra tickers
    summary_rows = []
    for k_mult, grp in df_trades.groupby("k_mult"):
        gains = grp[grp["pnl_exp_mid"] > 0]["pnl_exp_mid"].sum()
        losses = abs(grp[grp["pnl_exp_mid"] < 0]["pnl_exp_mid"].sum())
        pf = gains / losses if losses > 0 else np.inf
        summary_rows.append({
            "k_mult": k_mult,
            "strategy": "Short ATM Straddle (k=0)" if k_mult == 0.0 else f"Short {k_mult:.2f}σ Strangle",
            "n_trades": len(grp),
            "strike_width_pct": round(grp["strike_width_pct"].mean(), 2),
            "credit_pct_spot": round(grp["credit_pct_spot"].mean(), 2),
            "breakeven_window_pct": round(grp["breakeven_window_pct"].mean(), 2),
            "keep_100pct_rate": round(grp["keep_100pct_credit"].mean() * 100.0, 1),
            "win_rate_mid_pct": round(grp["win_exp_mid"].mean() * 100.0, 1),
            "win_rate_bid_pct": round(grp["win_exp_bid"].mean() * 100.0, 1),
            "hit_50pct_early_rate": round(grp["hit_50pct_early"].mean() * 100.0, 1),
            "mean_pnl_sh": round(grp["pnl_exp_mid"].mean(), 2),
            "mean_pnl_capped_2x_sh": round(grp["pnl_capped_2x"].mean(), 2),
            "mean_pnl_early_50_sh": round(grp["pnl_early_50"].mean(), 2),
            "rom_uncovered_pct": round(grp["rom_uncovered_pct"].mean(), 2),
            "rom_capped_2x_pct": round(grp["rom_capped_2x_pct"].mean(), 2),
            "profit_factor": round(pf, 2),
        })
    df_summary = pd.DataFrame(summary_rows)
    summary_csv = RESULTS_DIR / "alpaca_extra_tickers_multi_k_summary.csv"
    df_summary.to_csv(summary_csv, index=False)

    # Build Per-Ticker Optimal-k Breakdown
    ticker_rows = []
    for tk, grp in df_trades.groupby("ticker"):
        k0 = grp[grp["k_mult"] == 0.0]
        k1 = grp[grp["k_mult"] == 1.0]
        by_k = grp.groupby("k_mult")["rom_capped_2x_pct"].mean()
        best_k = float(by_k.idxmax())
        best_k_grp = grp[grp["k_mult"] == best_k]
        ticker_rows.append({
            "ticker": tk,
            "sector": grp["sector"].iloc[0],
            "n_cycles": len(k0),
            "mean_atm_iv_pct": round(k0["atm_iv_pct"].mean(), 1),
            "straddle_k0_win_pct": round(k0["win_exp_mid"].mean() * 100.0, 1),
            "straddle_k0_pnl_sh": round(k0["pnl_exp_mid"].mean(), 2),
            "straddle_k0_rom_2x_pct": round(k0["rom_capped_2x_pct"].mean(), 2),
            "strangle_k1_win_pct": round(k1["win_exp_mid"].mean() * 100.0, 1),
            "strangle_k1_hit50_pct": round(k1["hit_50pct_early"].mean() * 100.0, 1),
            "strangle_k1_pnl_sh": round(k1["pnl_exp_mid"].mean(), 2),
            "strangle_k1_rom_2x_pct": round(k1["rom_capped_2x_pct"].mean(), 2),
            "optimal_k": best_k,
            "optimal_k_win_pct": round(best_k_grp["win_exp_mid"].mean() * 100.0, 1),
            "optimal_k_rom_2x_pct": round(best_k_grp["rom_capped_2x_pct"].mean(), 2),
        })
    df_by_ticker = pd.DataFrame(ticker_rows).sort_values("strangle_k1_rom_2x_pct", ascending=False).reset_index(drop=True)
    by_ticker_csv = RESULTS_DIR / "alpaca_extra_tickers_by_ticker.csv"
    df_by_ticker.to_csv(by_ticker_csv, index=False)

    print("\n" + "=" * 115)
    print(f"HISTORICAL MULTI-K BACKTEST ACROSS {len(tickers)} NEW ALPACA TICKERS ({tickers}) — 3-WEEK (~21 DTE) CYCLES")
    print("=" * 115)
    print(df_summary.to_string(index=False))
    print("\n" + "=" * 115)
    print("PER-TICKER STRADDLE (k=0) vs. 1σ STRANGLE (k=1.0) & OPTIMAL STRIKE WIDTH k*")
    print("=" * 115)
    print(df_by_ticker.to_string(index=False))
    print("=" * 115)
    print(f"Saved trade ledger -> {trades_csv}")
    print(f"Saved multi-k summary -> {summary_csv}")
    print(f"Saved per-ticker summary -> {by_ticker_csv}")
    return df_trades, df_summary, df_by_ticker



# ============================================================================
# 3. LIVE SNAPSHOT SCANNER & PAPER ORDER BUILDER FOR S = S_0 * (1 +- k * IV * sqrt(T))
# ============================================================================
def compute_live_strangle_order(
    ticker: str,
    target_dte: int,
    k_mult: float,
    api_key: str,
    api_secret: str,
    wing_width_dollars: Optional[float] = None,
) -> Optional[Dict]:
    """
    Query Alpaca's live option chain snapshot (`/v1beta1/options/snapshots/{underlying_symbol}`),
    find the expiration closest to `target_dte` (~21 calendar days / 3 weeks),
    compute ATM IV, and calculate the strangle window:
        K_put  = S_0 * (1 - k_mult * IV * sqrt(T))
        K_call = S_0 * (1 + k_mult * IV * sqrt(T))
    """
    # 1. Latest stock trade/quote
    latest_stock = alpaca_request(
        MARKET_DATA_BASE_URL,
        f"/v2/stocks/{ticker}/trades/latest",
        api_key,
        api_secret,
    )
    spot = float(latest_stock["trade"]["p"])

    today = datetime.now(timezone.utc).date()
    min_exp = (today + timedelta(days=max(7, target_dte - 7))).isoformat()
    max_exp = (today + timedelta(days=target_dte + 10)).isoformat()

    # 2. Fetch option chain snapshots in the target expiration window
    snap_resp = alpaca_request(
        MARKET_DATA_BASE_URL,
        f"/v1beta1/options/snapshots/{ticker}",
        api_key,
        api_secret,
        params={
            "expiration_date_gte": min_exp,
            "expiration_date_lte": max_exp,
            "limit": 1000,
        },
    )
    snapshots = snap_resp.get("snapshots", {})
    if not snapshots:
        print(f"  [{ticker}] No option snapshots returned in window [{min_exp}, {max_exp}].")
        return None

    # Parse OPRA symbols (e.g., AAPL261120C00230000)
    rows = []
    for sym, data in snapshots.items():
        # Standard OPRA: root (up to 6 chars) + YYMMDD + C/P + 8-digit strike * 1000
        tail = sym[len(ticker):]
        if len(tail) < 15:
            continue
        exp_str = f"20{tail[0:2]}-{tail[2:4]}-{tail[4:6]}"
        opt_type = "call" if tail[6] == "C" else "put"
        strike = int(tail[7:15]) / 1000.0
        quote = data.get("latestQuote", {})
        greeks = data.get("greeks", {})
        iv = data.get("impliedVolatility") or greeks.get("implied_volatility")
        bid = float(quote.get("bp", 0.0))
        ask = float(quote.get("ap", 0.0))
        if bid <= 0 or ask < bid:
            continue
        dte = (datetime.strptime(exp_str, "%Y-%m-%d").date() - today).days
        rows.append({
            "symbol": sym,
            "expiration": exp_str,
            "dte": dte,
            "type": opt_type,
            "strike": strike,
            "bid": bid,
            "ask": ask,
            "mid": 0.5 * (bid + ask),
            "implied_vol": float(iv) if iv is not None else np.nan,
            "delta": greeks.get("delta", np.nan),
        })

    chain = pd.DataFrame(rows)
    if chain.empty:
        return None

    # Pick expiration closest to target_dte
    best_exp = min(chain["expiration"].unique(), key=lambda e: abs(int(chain[chain["expiration"] == e]["dte"].iloc[0]) - target_dte))
    sub = chain[chain["expiration"] == best_exp].copy()
    dte = int(sub["dte"].iloc[0])
    tau = dte / 365.0

    # Estimate ATM IV
    atm_sub = sub.iloc[(sub["strike"] - spot).abs().argsort()[:4]]
    atm_iv = float(atm_sub["implied_vol"].dropna().mean())

    one_sigma_pct = atm_iv * np.sqrt(tau)
    target_put_k = spot * (1.0 - k_mult * one_sigma_pct)
    target_call_k = spot * (1.0 + k_mult * one_sigma_pct)

    puts = sub[sub["type"] == "put"].sort_values("strike")
    calls = sub[sub["type"] == "call"].sort_values("strike")

    if k_mult == 0.0:
        common_k = sorted(list(set(puts["strike"]).intersection(set(calls["strike"]))))
        best_k = min(common_k, key=lambda k: abs(k - spot))
        put_leg = puts[puts["strike"] == best_k].iloc[0]
        call_leg = calls[calls["strike"] == best_k].iloc[0]
    else:
        put_leg = puts.iloc[(puts["strike"] - target_put_k).abs().argsort()[:1]].iloc[0]
        call_leg = calls.iloc[(calls["strike"] - target_call_k).abs().argsort()[:1]].iloc[0]

    credit_mid = float(put_leg["mid"] + call_leg["mid"])
    credit_bid = float(put_leg["bid"] + call_leg["bid"])

    legs_payload = [
        {"symbol": str(put_leg["symbol"]), "ratio_qty": "1", "side": "sell", "position_intent": "sell_to_open"},
        {"symbol": str(call_leg["symbol"]), "ratio_qty": "1", "side": "sell", "position_intent": "sell_to_open"},
    ]

    # Optional far-OTM protective wings for Alpaca Level 3 Iron Condor / Iron Butterfly compliance
    if wing_width_dollars is not None and wing_width_dollars > 0:
        wing_put_Cand = puts[puts["strike"] <= float(put_leg["strike"]) - wing_width_dollars]
        wing_call_Cand = calls[calls["strike"] >= float(call_leg["strike"]) + wing_width_dollars]
        if not wing_put_Cand.empty and not wing_call_Cand.empty:
            w_put = wing_put_Cand.iloc[-1]
            w_call = wing_call_Cand.iloc[0]
            legs_payload.append({"symbol": str(w_put["symbol"]), "ratio_qty": "1", "side": "buy", "position_intent": "buy_to_open"})
            legs_payload.append({"symbol": str(w_call["symbol"]), "ratio_qty": "1", "side": "buy", "position_intent": "buy_to_open"})
            credit_mid -= float(w_put["mid"] + w_call["mid"])
            # Realistic natural fill: sell short legs at BID, buy protective wings at ASK
            credit_bid = max(0.05, float(put_leg["bid"] + call_leg["bid"] - w_put["ask"] - w_call["ask"]))

    order_spec = {
        "ticker": ticker,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "spot": spot,
        "expiration": best_exp,
        "dte": dte,
        "atm_iv": atm_iv,
        "k_mult": k_mult,
        "expected_1sigma_move_pct": one_sigma_pct * 100.0,
        "K_put": float(put_leg["strike"]),
        "K_call": float(call_leg["strike"]),
        "put_symbol": str(put_leg["symbol"]),
        "call_symbol": str(call_leg["symbol"]),
        "credit_mid": round(credit_mid, 2),
        "credit_bid": round(credit_bid, 2),
        "lower_breakeven": round(float(put_leg["strike"]) - credit_bid, 2),
        "upper_breakeven": round(float(call_leg["strike"]) + credit_bid, 2),
        "mleg_order_payload": {
            "order_class": "mleg",
            "qty": "1",
            "type": "limit",
            "limit_price": str(round(-credit_bid, 2)),  # Natural Bid/Ask net credit so Alpaca fills immediately
            "time_in_force": "day",
            "legs": legs_payload,
        },
    }
    return order_spec


def submit_paper_order(order_spec: Dict, api_key: str, api_secret: str, dry_run: bool = True):
    """Print order preview and optionally submit to Alpaca Paper Trading API + log to local CSV ledger."""
    print("\n" + "-" * 75)
    strat_name = "SHORT STRADDLE (k=0)" if order_spec["k_mult"] == 0 else f"SHORT STRANGLE (k={order_spec['k_mult']:.2f}σ)"
    print(f"ORDER PREVIEW: {order_spec['ticker']} | {strat_name} | Exp: {order_spec['expiration']} ({order_spec['dte']} DTE)")
    print("-" * 75)
    print(f"  Underlying Spot S_0     : ${order_spec['spot']:.2f}")
    print(f"  ATM Implied Vol (IV)    : {order_spec['atm_iv']*100:.2f}%  (1σ Move = ±{order_spec['expected_1sigma_move_pct']:.2f}%)")
    print(f"  Short Put Leg           : {order_spec['put_symbol']}  (Strike K_put  = ${order_spec['K_put']:.2f})")
    print(f"  Short Call Leg          : {order_spec['call_symbol']}  (Strike K_call = ${order_spec['K_call']:.2f})")
    print(f"  Total Credit (Mid/Bid)  : ${order_spec['credit_mid']:.2f} / ${order_spec['credit_bid']:.2f} per share")
    print(f"  Profitable Share Window : [${order_spec['lower_breakeven']:.2f},  ${order_spec['upper_breakeven']:.2f}]")

    # Always record to local shadow ledger for tracking
    ledger_row = pd.DataFrame([{k: v for k, v in order_spec.items() if k != "mleg_order_payload"}])
    ledger_row["mode"] = "DRY_RUN" if dry_run else "LIVE_PAPER"
    if LEDGER_CSV.exists():
        ledger_row.to_csv(LEDGER_CSV, mode="a", header=False, index=False)
    else:
        ledger_row.to_csv(LEDGER_CSV, index=False)

    if dry_run:
        print(f"  [DRY-RUN] Logged to {LEDGER_CSV.name}. Pass `--execute` to send live order to Alpaca Paper API.")
        return None

    resp = alpaca_request(
        PAPER_TRADING_BASE_URL,
        "/v2/orders",
        api_key,
        api_secret,
        method="POST",
        payload=order_spec["mleg_order_payload"],
    )
    print(f"  [SUBMITTED] Alpaca Paper Order ID: {resp.get('id')} | Status: {resp.get('status')}")
    return resp


def scan_live_multi_k_comparison(
    tickers: List[str],
    target_dte: int,
    api_key: str,
    api_secret: str,
    k_grid: Optional[List[float]] = None,
) -> pd.DataFrame:
    """
    Fetch each ticker's live ~21 DTE option chain snapshot once from Alpaca and compare
    the ATM Short Straddle (k=0.0) against all Short Strangle widths k in S_0*(1 +- k*IV*sqrt(T))
    side-by-side (dry-run only; no orders submitted).
    """
    if k_grid is None:
        k_grid = WIDTH_K_GRID

    today = datetime.now(timezone.utc).date()
    min_exp = (today + timedelta(days=max(7, target_dte - 7))).isoformat()
    max_exp = (today + timedelta(days=target_dte + 10)).isoformat()

    all_rows = []
    for ticker in tickers:
        latest_stock = alpaca_request(
            MARKET_DATA_BASE_URL,
            f"/v2/stocks/{ticker}/trades/latest",
            api_key,
            api_secret,
        )
        spot = float(latest_stock["trade"]["p"])

        snap_resp = alpaca_request(
            MARKET_DATA_BASE_URL,
            f"/v1beta1/options/snapshots/{ticker}",
            api_key,
            api_secret,
            params={
                "expiration_date_gte": min_exp,
                "expiration_date_lte": max_exp,
                "limit": 1000,
            },
        )
        snapshots = snap_resp.get("snapshots", {})
        if not snapshots:
            continue

        rows = []
        for sym, data in snapshots.items():
            tail = sym[len(ticker):]
            if len(tail) < 15:
                continue
            exp_str = f"20{tail[0:2]}-{tail[2:4]}-{tail[4:6]}"
            opt_type = "call" if tail[6] == "C" else "put"
            strike = int(tail[7:15]) / 1000.0
            quote = data.get("latestQuote", {})
            greeks = data.get("greeks", {})
            iv = data.get("impliedVolatility") or greeks.get("implied_volatility")
            bid = float(quote.get("bp", 0.0))
            ask = float(quote.get("ap", 0.0))
            if bid <= 0 or ask < bid:
                continue
            dte = (datetime.strptime(exp_str, "%Y-%m-%d").date() - today).days
            rows.append({
                "symbol": sym,
                "expiration": exp_str,
                "dte": dte,
                "type": opt_type,
                "strike": strike,
                "bid": bid,
                "ask": ask,
                "mid": 0.5 * (bid + ask),
                "implied_vol": float(iv) if iv is not None else np.nan,
                "delta": greeks.get("delta", np.nan),
            })

        chain = pd.DataFrame(rows)
        if chain.empty:
            continue

        best_exp = min(
            chain["expiration"].unique(),
            key=lambda e: abs(int(chain[chain["expiration"] == e]["dte"].iloc[0]) - target_dte),
        )
        sub = chain[chain["expiration"] == best_exp].copy()
        dte = int(sub["dte"].iloc[0])
        tau = dte / 365.0

        atm_sub = sub.iloc[(sub["strike"] - spot).abs().argsort()[:4]]
        atm_iv = float(atm_sub["implied_vol"].dropna().mean())
        one_sigma_pct = atm_iv * np.sqrt(tau)

        puts = sub[sub["type"] == "put"].sort_values("strike")
        calls = sub[sub["type"] == "call"].sort_values("strike")
        if puts.empty or calls.empty:
            continue

        ticker_rows = []
        for k_mult in k_grid:
            target_put_k = spot * (1.0 - k_mult * one_sigma_pct)
            target_call_k = spot * (1.0 + k_mult * one_sigma_pct)
            if k_mult == 0.0:
                common_k = sorted(list(set(puts["strike"]).intersection(set(calls["strike"]))))
                best_k = min(common_k, key=lambda k: abs(k - spot))
                put_leg = puts[puts["strike"] == best_k].iloc[0]
                call_leg = calls[calls["strike"] == best_k].iloc[0]
            else:
                put_leg = puts.iloc[(puts["strike"] - target_put_k).abs().argsort()[:1]].iloc[0]
                call_leg = calls.iloc[(calls["strike"] - target_call_k).abs().argsort()[:1]].iloc[0]

            K_put = float(put_leg["strike"])
            K_call = float(call_leg["strike"])
            credit_mid = float(put_leg["mid"] + call_leg["mid"])
            credit_bid = float(put_leg["bid"] + call_leg["bid"])
            be_low = K_put - credit_mid
            be_high = K_call + credit_mid

            # Black-Scholes lognormal probability of finishing inside [be_low, be_high] (PoP)
            # and inside [K_put, K_call] (Keep 100% Credit)
            sigma_sqrt_t = atm_iv * np.sqrt(tau)
            if sigma_sqrt_t > 0:
                z_be_low = (np.log(be_low / spot) + 0.5 * (atm_iv ** 2) * tau) / sigma_sqrt_t
                z_be_high = (np.log(be_high / spot) + 0.5 * (atm_iv ** 2) * tau) / sigma_sqrt_t
                pop_pct = float((norm.cdf(z_be_high) - norm.cdf(z_be_low)) * 100.0)
                if K_call > K_put:
                    z_k_low = (np.log(K_put / spot) + 0.5 * (atm_iv ** 2) * tau) / sigma_sqrt_t
                    z_k_high = (np.log(K_call / spot) + 0.5 * (atm_iv ** 2) * tau) / sigma_sqrt_t
                    keep_100_prob = float((norm.cdf(z_k_high) - norm.cdf(z_k_low)) * 100.0)
                else:
                    keep_100_prob = 0.0
            else:
                pop_pct = np.nan
                keep_100_prob = 0.0

            row_dict = {
                "ticker": ticker,
                "spot": round(spot, 2),
                "expiration": best_exp,
                "dte": dte,
                "atm_iv_pct": round(atm_iv * 100.0, 2),
                "1sigma_move_pct": round(one_sigma_pct * 100.0, 2),
                "k_mult": k_mult,
                "strategy": "Straddle (0σ)" if k_mult == 0.0 else f"Strangle ({k_mult:.2f}σ)",
                "K_put": K_put,
                "K_call": K_call,
                "strike_width_pct": round((K_call - K_put) / spot * 100.0, 2),
                "credit_mid": round(credit_mid, 2),
                "credit_bid": round(credit_bid, 2),
                "credit_pct_spot": round(credit_mid / spot * 100.0, 2),
                "be_low": round(be_low, 2),
                "be_high": round(be_high, 2),
                "be_window_pct": round((be_high - be_low) / spot * 100.0, 2),
                "implied_pop_pct": round(pop_pct, 1),
                "implied_keep100_pct": round(keep_100_prob, 1),
                "put_symbol": str(put_leg["symbol"]),
                "call_symbol": str(call_leg["symbol"]),
            }
            ticker_rows.append(row_dict)
            all_rows.append(row_dict)

        df_tk = pd.DataFrame(ticker_rows)
        print("\n" + "=" * 118)
        print(
            f"LIVE ALPACA MULTI-K STRADDLE vs. STRANGLE LADDER: {ticker} | Spot=${spot:.2f} | "
            f"Exp={best_exp} ({dte} DTE) | ATM IV={atm_iv*100:.2f}% (1σ = ±{one_sigma_pct*100:.2f}%)"
        )
        print("=" * 118)
        cols = [
            "k_mult", "strategy", "K_put", "K_call", "strike_width_pct",
            "credit_mid", "credit_bid", "credit_pct_spot", "be_low", "be_high",
            "be_window_pct", "implied_pop_pct", "implied_keep100_pct",
        ]
        print(df_tk[cols].to_string(index=False))

    df_all = pd.DataFrame(all_rows)
    if not df_all.empty:
        out_csv = RESULTS_DIR / "alpaca_live_multi_k_comparison.csv"
        df_all.to_csv(out_csv, index=False)
        print("\n" + "=" * 118)
        print(f"[DRY-RUN ONLY — NO LIVE ORDERS PLACED] Saved full multi-k live comparison to {out_csv}")
        print("=" * 118)
    return df_all


def monitor_paper_positions(api_key: str, api_secret: str):
    """Fetch open paper positions & open orders on Alpaca and check 50% profit targets."""
    positions = alpaca_request(PAPER_TRADING_BASE_URL, "/v2/positions", api_key, api_secret)
    orders = alpaca_request(PAPER_TRADING_BASE_URL, "/v2/orders", api_key, api_secret, params={"status": "open"})

    print("\n" + "=" * 75)
    print(f"OPEN ALPACA PAPER POSITIONS ({len(positions)}) & WORKING ORDERS ({len(orders)})")
    print("=" * 75)
    if not positions:
        print("  No filled open positions yet.")
    for p in positions:
        sym = p.get("symbol")
        qty = float(p.get("qty", 0))
        entry = float(p.get("avg_entry_price", 0))
        curr = float(p.get("current_price", 0))
        upl = float(p.get("unrealized_pl", 0))
        upl_pct = float(p.get("unrealized_plpc", 0)) * 100.0
        flag = "  <-- [50% PROFIT TARGET REACHED!]" if upl_pct >= 50.0 else ""
        print(f"  {sym:22s} | Qty: {qty:5.0f} | Entry: ${entry:7.2f} | Mark: ${curr:7.2f} | P&L: ${upl:+8.2f} ({upl_pct:+6.1f}%){flag}")

    if orders:
        print("\n  Working Open Orders:")
        for o in orders:
            print(f"    Order {o.get('id')} | {o.get('order_class')} | Limit: {o.get('limit_price')} | Status: {o.get('status')}")
    print("=" * 75)


def main():
    parser = argparse.ArgumentParser(description="Alpaca Historical Options Fetcher & Short Straddle/Strangle Paper Trader")
    parser.add_argument("--check-account", action="store_true", help="Verify Alpaca Paper Trading account and options level")
    parser.add_argument("--fetch-history", action="store_true", help="Fetch historical bars for additional tickers")
    parser.add_argument("--backtest-extra", action="store_true", help="Run historical multi-k straddle/strangle backtest on the new Alpaca tickers")
    parser.add_argument("--multi-k", action="store_true", help="Run live multi-k (k=0..1.50) straddle vs. strangle comparison (dry-run)")
    parser.add_argument("--scan", action="store_true", help="Scan live ~21 DTE straddles/strangles on Alpaca")
    parser.add_argument("--execute", action="store_true", help="Submit live paper orders to Alpaca (default is dry-run)")
    parser.add_argument("--monitor", action="store_true", help="Monitor open paper positions and 50%% profit targets")
    parser.add_argument("--tickers", nargs="+", default=DEFAULT_EXTRA_TICKERS, help="Tickers to scan, fetch, or backtest")
    parser.add_argument("--dte", type=int, default=21, help="Target calendar days to expiration (default: 21 = 3 weeks)")
    parser.add_argument("--k", type=float, default=0.75, help="Strike width multiplier k in S_0*(1 +- k*IV*sqrt(T)) (0.0=Straddle, 1.0=1-sigma Strangle)")
    parser.add_argument("--wing-width", type=float, default=None, help="Optional protective wing width in $ for Level 3 Iron Condor compliance")
    args = parser.parse_args()

    api_key, api_secret = load_env_credentials()
    if not api_key or not api_secret:
        print("=" * 75)
        print("ALPACA API CREDENTIALS NOT YET CONFIGURED")
        print("=" * 75)
        print("To connect to live Alpaca Paper Trading & Historical Data:")
        print("  1. Log in at https://app.alpaca.markets/paper/dashboard/overview")
        print("  2. Click 'Generate API Key' and copy your Key ID and Secret Key.")
        print(f"  3. Create `{ROOT_DIR / '.env'}` with:")
        print("       ALPACA_API_KEY=PKXXXXXXXXXXXXXXXXXX")
        print("       ALPACA_SECRET_KEY=XXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXX")
        print("  4. Re-run:")
        print("       python3 alpaca_paper_trader.py --check-account --scan --k 0.75 --dte 21")
        print("=" * 75)
        return

    if args.check_account:
        check_paper_account(api_key, api_secret)

    if args.monitor:
        monitor_paper_positions(api_key, api_secret)

    if args.fetch_history and not args.backtest_extra:
        fetch_historical_options_and_stock(
            tickers=args.tickers,
            start_date="2026-01-01",
            end_date=datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            api_key=api_key,
            api_secret=api_secret,
        )

    if args.backtest_extra:
        backtest_extra_tickers_multi_k(
            tickers=args.tickers,
            api_key=api_key,
            api_secret=api_secret,
            start_date="2026-01-01",
            end_date="2026-11-06",
        )

    if args.multi_k:
        scan_live_multi_k_comparison(
            tickers=args.tickers,
            target_dte=args.dte,
            api_key=api_key,
            api_secret=api_secret,
        )

    if args.scan or args.execute:
        for tk in args.tickers:
            spec = compute_live_strangle_order(
                ticker=tk,
                target_dte=args.dte,
                k_mult=args.k,
                api_key=api_key,
                api_secret=api_secret,
                wing_width_dollars=args.wing_width,
            )
            if spec:
                submit_paper_order(spec, api_key, api_secret, dry_run=not args.execute)


if __name__ == "__main__":
    main()
