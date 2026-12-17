#!/usr/bin/env python3
"""
===============================================================================
CHEME 4090 — Autonomous Earnings Volatility Watcher & Execution Agent (MCP v2)
===============================================================================
Connects directly to the official **Alpaca MCP Server v2** (`alpaca-mcp-server`)
over the Model Context Protocol (`stdio` transport) and implements the full-year
2026 backtest optimizations for **Iron Butterflies (k=0)**, **Iron Condors (k>0)**,
and **Short Straddles/Strangles**:

  - Zero market-making and zero delta-hedging.
  - Sector-specific optimal short strike width `k_strike*`, protective wing
    offset `Δk_wing* = k_wing - k_strike`, net-credit stop-loss `m_stop*`, and
    underlying stock-price corridor stop `w_stop*` (`S_0 * (1 +- w_stop * IV * sqrt(T))`).
  - Continuous real-time monitoring via Alpaca MCP v2 tools:
      * `get_clock`
      * `get_account_info`
      * `get_all_positions`
      * `get_orders` / `cancel_all_orders`
      * `get_stock_latest_trade`
      * `get_option_chain` / `get_option_snapshot`
      * `place_option_order` (4-leg `mleg` open & close execution)
===============================================================================
"""

import argparse
import asyncio
import json
import math
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

EXP_DIR = Path(__file__).resolve().parent
RESULTS_DIR = EXP_DIR / "results"
RESULTS_DIR.mkdir(parents=True, exist_ok=True)
LOGS_DIR = EXP_DIR / "logs"
LOGS_DIR.mkdir(parents=True, exist_ok=True)

ACTIVE_BOOK_JSON = RESULTS_DIR / "active_earnings_mcp_book.json"
AUDIT_LOG_CSV = RESULTS_DIR / "alpaca_mcp_watcher_audit_log.csv"
LIVE_ORDERS_CSV = RESULTS_DIR / "alpaca_live_paper_orders_nov9_2026.csv"
MASTER_MD_LOG = LOGS_DIR / "README_agent_decision_log.md"

MCP_SERVER_BIN = "/Users/claudiui/Cornell_School/CBA/venv/bin/alpaca-mcp-server"

# ============================================================================
# 1. SECTOR-OPTIMAL IRON CONDOR & IRON BUTTERFLY CONFIGURATION (FROM 2026 STUDY)
# ============================================================================
# Derived directly from `full_year_2026_sector_optimal_condor_butterfly.csv`
# and `full_year_2026_condor_butterfly_grid.csv` (N = 137 verified 2026 events).
UPCOMING_EARNINGS_PLAYBOOK: List[Dict[str, Any]] = [
    {
        "ticker": "DIS",
        "in_36_company_backtest": False,
        "sector": "Media/Tech (NFLX Peer)",
        "sector_bucket": "Tech",
        "upcoming_earnings": "2026-11-12 (This Wk)",
        "target_dte": 11,
        "structure": "Iron Condor (k=0.50σ, +1.00σ Wings)",
        "k_strike": 0.50,
        "wing_offset": 1.00,
        "m_stop_credit": 1.00,
        "w_stop_sigma": 1.25,
        "profit_target_frac": 0.75,
    },
    {
        "ticker": "CSCO",
        "in_36_company_backtest": False,
        "sector": "Tech Networking (Peer)",
        "sector_bucket": "Tech",
        "upcoming_earnings": "2026-11-12 (This Wk)",
        "target_dte": 11,
        "structure": "Iron Condor (k=0.50σ, +1.00σ Wings)",
        "k_strike": 0.50,
        "wing_offset": 1.00,
        "m_stop_credit": 1.00,
        "w_stop_sigma": 1.25,
        "profit_target_frac": 0.75,
    },
    {
        "ticker": "HD",
        "in_36_company_backtest": False,
        "sector": "Consumer/Retail (WMT/TGT Peer)",
        "sector_bucket": "Retail",
        "upcoming_earnings": "2026-11-17 (Next Wk)",
        "target_dte": 11,
        "structure": "Iron Condor (k=0.75σ, +0.75σ Wings)",
        "k_strike": 0.75,
        "wing_offset": 0.75,
        "m_stop_credit": 1.00,
        "w_stop_sigma": 1.25,
        "profit_target_frac": 0.75,
    },
    {
        "ticker": "TGT",
        "in_36_company_backtest": True,
        "sector": "Consumer/Retail",
        "sector_bucket": "Retail",
        "upcoming_earnings": "2026-11-18 (Next Wk)",
        "target_dte": 11,
        "structure": "Iron Condor (k=0.75σ, +0.75σ Wings)",
        "k_strike": 0.75,
        "wing_offset": 0.75,
        "m_stop_credit": 1.00,
        "w_stop_sigma": 1.25,
        "profit_target_frac": 0.75,
    },
    {
        "ticker": "NVDA",
        "in_36_company_backtest": True,
        "sector": "Tech / Semiconductors",
        "sector_bucket": "Tech",
        "upcoming_earnings": "2026-11-19 (Next Wk)",
        "target_dte": 11,
        "structure": "Iron Condor (k=0.75σ, +1.00σ Wings)",
        "k_strike": 0.75,
        "wing_offset": 1.00,
        "m_stop_credit": 1.25,
        "w_stop_sigma": 1.25,
        "profit_target_frac": 0.75,
    },
    {
        "ticker": "WMT",
        "in_36_company_backtest": True,
        "sector": "Consumer/Retail",
        "sector_bucket": "Retail",
        "upcoming_earnings": "2026-11-19 (Next Wk)",
        "target_dte": 11,
        "structure": "Iron Condor (k=0.75σ, +0.75σ Wings)",
        "k_strike": 0.75,
        "wing_offset": 0.75,
        "m_stop_credit": 1.00,
        "w_stop_sigma": 1.25,
        "profit_target_frac": 0.75,
    },
    {
        "ticker": "CRM",
        "in_36_company_backtest": True,
        "sector": "Enterprise SaaS / Tech",
        "sector_bucket": "Tech",
        "upcoming_earnings": "2026-12-02 (~3W Out)",
        "target_dte": 25,
        "structure": "Iron Condor (k=0.50σ, +0.75σ Wings)",
        "k_strike": 0.50,
        "wing_offset": 0.75,
        "m_stop_credit": 1.25,
        "w_stop_sigma": 1.25,
        "profit_target_frac": 0.75,
    },
    {
        "ticker": "AVGO",
        "in_36_company_backtest": True,
        "sector": "Tech / Semiconductors",
        "sector_bucket": "Tech",
        "upcoming_earnings": "2026-12-03 (~3W Out)",
        "target_dte": 25,
        "structure": "Iron Condor (k=0.50σ, +0.75σ Wings)",
        "k_strike": 0.50,
        "wing_offset": 0.75,
        "m_stop_credit": 1.25,
        "w_stop_sigma": 1.25,
        "profit_target_frac": 0.75,
    },
]


def load_env_credentials() -> Tuple[str, str]:
    """Load ALPACA_API_KEY and ALPACA_SECRET_KEY from claudiu_experiments/.env or environment."""
    env_file = EXP_DIR / ".env"
    if env_file.exists():
        for line in env_file.read_text().splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())
    api_key = os.environ.get("ALPACA_API_KEY", "")
    api_secret = os.environ.get("ALPACA_SECRET_KEY", "")
    if not api_key or not api_secret:
        raise RuntimeError("Missing ALPACA_API_KEY or ALPACA_SECRET_KEY in claudiu_experiments/.env")
    return api_key, api_secret


async def call_mcp_json(session: ClientSession, tool_name: str, arguments: Optional[Dict[str, Any]] = None) -> Any:
    """Invoke an Alpaca MCP Server v2 tool and unwrap its `data` / `result` envelope."""
    res = await session.call_tool(tool_name, arguments or {})
    if not res.content:
        return {}
    text = res.content[0].text
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict) and "_alpaca_mcp_security" in parsed and "data" in parsed:
            data = parsed["data"]
            if isinstance(data, dict) and list(data.keys()) == ["result"]:
                return data["result"]
            return data
        return parsed
    except Exception:
        return {"raw_text": text}


def parse_opra_symbol(sym: str, ticker: str) -> Optional[Dict[str, Any]]:
    """Parse an OPRA contract symbol (e.g. NVDA261120P00160000) into expiration, type, and strike."""
    if not sym.startswith(ticker):
        return None
    tail = sym[len(ticker):]
    if len(tail) < 15:
        return None
    exp_str = f"20{tail[0:2]}-{tail[2:4]}-{tail[4:6]}"
    opt_type = "call" if tail[6] == "C" else "put"
    strike = int(tail[7:15]) / 1000.0
    return {"symbol": sym, "expiration": exp_str, "type": opt_type, "strike": strike}


# ============================================================================
# 2. BUILD & SUBMIT SECTOR-OPTIMAL 4-LEG IRON CONDOR / BUTTERFLY VIA MCP V2
# ============================================================================
async def build_mcp_condor_or_butterfly_order(
    session: ClientSession,
    play: Dict[str, Any],
) -> Optional[Dict[str, Any]]:
    """
    Use Alpaca MCP Server v2 tools (`get_stock_latest_trade` and `get_option_chain`)
    to compute the exact sector-optimal 4-leg Iron Butterfly (k=0) or Iron Condor (k>0):
      - Short Put  : S_0 * (1 - k_strike * IV * sqrt(T))
      - Short Call : S_0 * (1 + k_strike * IV * sqrt(T))
      - Wing Put   : S_0 * (1 - (k_strike + wing_offset) * IV * sqrt(T))
      - Wing Call  : S_0 * (1 + (k_strike + wing_offset) * IV * sqrt(T))
    """
    ticker = play["ticker"]
    target_dte = int(play["target_dte"])
    k_strike = float(play["k_strike"])
    wing_offset = float(play["wing_offset"])
    k_wing = k_strike + wing_offset

    # 1. Fetch live stock trade price via MCP `get_stock_latest_trade`
    trade_resp = await call_mcp_json(session, "get_stock_latest_trade", {"symbols": ticker})
    trades_map = trade_resp.get("trades", trade_resp)
    t_obj = trades_map.get(ticker, trade_resp.get("trade", {}))
    spot = float(t_obj.get("p", 0.0))
    if spot <= 0:
        print(f"  [{ticker}] Could not retrieve live spot price via MCP: {trade_resp}")
        return None

    today = datetime.now(timezone.utc).date()
    min_exp = (today + timedelta(days=max(6, target_dte - 6))).isoformat()
    max_exp = (today + timedelta(days=target_dte + 9)).isoformat()

    # 2. Fetch option chain snapshots via MCP `get_option_chain`
    chain_resp = await call_mcp_json(
        session,
        "get_option_chain",
        {
            "underlying_symbol": ticker,
            "expiration_date_gte": min_exp,
            "expiration_date_lte": max_exp,
            "limit": 1000,
        },
    )
    snapshots = chain_resp.get("snapshots", {})
    if not snapshots:
        print(f"  [{ticker}] No option chain snapshots returned in [{min_exp}, {max_exp}].")
        return None

    rows = []
    for sym, data in snapshots.items():
        parsed = parse_opra_symbol(sym, ticker)
        if not parsed:
            continue
        quote = data.get("latestQuote", {})
        greeks = data.get("greeks", {})
        iv = data.get("impliedVolatility") or greeks.get("implied_volatility")
        bid = float(quote.get("bp", 0.0))
        ask = float(quote.get("ap", 0.0))
        if bid <= 0 or ask < bid:
            continue
        dte = (datetime.strptime(parsed["expiration"], "%Y-%m-%d").date() - today).days
        rows.append({
            **parsed,
            "dte": dte,
            "bid": bid,
            "ask": ask,
            "mid": 0.5 * (bid + ask),
            "iv": float(iv) if iv is not None else None,
        })

    df_chain = pd.DataFrame(rows)
    if df_chain.empty:
        return None

    # Pick expiration closest to target_dte
    exp_dtes = df_chain.groupby("expiration")["dte"].first()
    best_exp = (exp_dtes - target_dte).abs().idxmin()
    sub = df_chain[df_chain["expiration"] == best_exp].copy()
    dte = int(sub["dte"].iloc[0])
    tau = max(dte, 1) / 365.0

    # Estimate ATM IV from contracts nearest spot
    sub["dist_atm"] = (sub["strike"] - spot).abs()
    atm_rows = sub.nsmallest(6, "dist_atm")
    valid_ivs = atm_rows["iv"].dropna()
    atm_iv = float(valid_ivs.mean()) if not valid_ivs.empty else 0.40

    one_sigma_pct = atm_iv * math.sqrt(tau)
    target_put_short = spot * (1.0 - k_strike * one_sigma_pct)
    target_call_short = spot * (1.0 + k_strike * one_sigma_pct)
    target_put_wing = spot * (1.0 - k_wing * one_sigma_pct)
    target_call_wing = spot * (1.0 + k_wing * one_sigma_pct)

    puts = sub[sub["type"] == "put"].sort_values("strike").reset_index(drop=True)
    calls = sub[sub["type"] == "call"].sort_values("strike").reset_index(drop=True)
    if puts.empty or calls.empty:
        return None

    # Select short legs
    if k_strike == 0.0:
        common_strikes = sorted(set(puts["strike"]).intersection(set(calls["strike"])))
        atm_k = min(common_strikes, key=lambda x: abs(x - spot))
        short_put = puts[puts["strike"] == atm_k].iloc[0]
        short_call = calls[calls["strike"] == atm_k].iloc[0]
    else:
        short_put = puts.iloc[(puts["strike"] - target_put_short).abs().argsort()[:1]].iloc[0]
        short_call = calls.iloc[(calls["strike"] - target_call_short).abs().argsort()[:1]].iloc[0]

    # Select protective long wings strictly outside the short strikes
    put_wing_cands = puts[puts["strike"] < float(short_put["strike"])].copy()
    call_wing_cands = calls[calls["strike"] > float(short_call["strike"])].copy()
    if put_wing_cands.empty or call_wing_cands.empty:
        return None

    wing_put = put_wing_cands.iloc[(put_wing_cands["strike"] - target_put_wing).abs().argsort()[:1]].iloc[0]
    wing_call = call_wing_cands.iloc[(call_wing_cands["strike"] - target_call_wing).abs().argsort()[:1]].iloc[0]

    short_credit_bid = float(short_put["bid"] + short_call["bid"])
    wing_debit_ask = float(wing_put["ask"] + wing_call["ask"])
    net_credit_mid = float(short_put["mid"] + short_call["mid"] - wing_put["mid"] - wing_call["mid"])
    net_credit_natural = max(0.08, round(short_credit_bid - wing_debit_ask, 2))
    # Marketable limit buffer ($0.08) so Alpaca's paper matching engine fills immediately
    limit_credit_submit = max(0.05, round(net_credit_natural - 0.08, 2))

    w_stop_sigma = float(play["w_stop_sigma"])
    m_stop_credit = float(play["m_stop_credit"])
    profit_target_frac = float(play["profit_target_frac"])

    stock_stop_low = round(spot * (1.0 - w_stop_sigma * one_sigma_pct), 2)
    stock_stop_high = round(spot * (1.0 + w_stop_sigma * one_sigma_pct), 2)
    credit_stop_buyback = round(net_credit_natural * (1.0 + m_stop_credit), 2)
    profit_target_buyback = round(net_credit_natural * (1.0 - profit_target_frac), 2)

    legs = [
        {"symbol": str(short_put["symbol"]),  "ratio_qty": "1", "side": "sell", "position_intent": "sell_to_open"},
        {"symbol": str(short_call["symbol"]), "ratio_qty": "1", "side": "sell", "position_intent": "sell_to_open"},
        {"symbol": str(wing_put["symbol"]),   "ratio_qty": "1", "side": "buy",  "position_intent": "buy_to_open"},
        {"symbol": str(wing_call["symbol"]),  "ratio_qty": "1", "side": "buy",  "position_intent": "buy_to_open"},
    ]

    return {
        "ticker": ticker,
        "in_36_company_backtest": play["in_36_company_backtest"],
        "sector": play["sector"],
        "upcoming_earnings": play["upcoming_earnings"],
        "structure": play["structure"],
        "expiration": best_exp,
        "dte": dte,
        "entry_spot": round(spot, 2),
        "entry_atm_iv": round(atm_iv, 4),
        "expected_1sigma_pct": round(one_sigma_pct * 100.0, 2),
        "k_strike_sigma": k_strike,
        "wing_offset_sigma": wing_offset,
        "K_put_short": float(short_put["strike"]),
        "K_call_short": float(short_call["strike"]),
        "K_put_wing": float(wing_put["strike"]),
        "K_call_wing": float(wing_call["strike"]),
        "short_put_symbol": str(short_put["symbol"]),
        "short_call_symbol": str(short_call["symbol"]),
        "protective_put_wing": str(wing_put["symbol"]),
        "protective_call_wing": str(wing_call["symbol"]),
        "short_strangle_credit_per_sh": round(short_credit_bid, 2),
        "protective_wings_debit_per_sh": round(wing_debit_ask, 2),
        "net_credit_mid_per_sh": round(net_credit_mid, 2),
        "net_credit_collected_per_sh": net_credit_natural,
        "sector_optimal_m_stop": m_stop_credit,
        "stop_loss_buyback_trigger_per_sh": credit_stop_buyback,
        "profit_target_buyback_trigger_per_sh": profit_target_buyback,
        "w_stop_sigma": w_stop_sigma,
        "stock_corridor_stop_low": stock_stop_low,
        "stock_corridor_stop_high": stock_stop_high,
        "mcp_order_args": {
            "qty": "1",
            "type": "limit",
            "time_in_force": "day",
            "order_class": "mleg",
            "limit_price": str(-limit_credit_submit),
            "legs": legs,
        },
        "status": "STAGED",
    }


async def enter_all_upcoming_earnings_trades_via_mcp(
    session: ClientSession,
    dry_run: bool = False,
) -> List[Dict[str, Any]]:
    """
    Scan all 8 upcoming corporate earnings plays via Alpaca MCP Server v2,
    submit the sector-optimal 4-leg Iron Condor orders via `place_option_order`,
    verify fills via `get_all_positions`, and persist the active book to JSON & CSV.
    """
    print("=" * 110)
    print("ALPACA MCP SERVER v2 — ENTERING SECTOR-OPTIMAL IRON CONDOR EARNINGS PLAYBOOK (8 CORPORATE TICKERS)")
    print("=" * 110)

    # Cancel any lingering open orders first via MCP `cancel_all_orders`
    if not dry_run:
        await call_mcp_json(session, "cancel_all_orders", {})
        await asyncio.sleep(1.5)

    active_book: List[Dict[str, Any]] = []
    for play in UPCOMING_EARNINGS_PLAYBOOK:
        spec = await build_mcp_condor_or_butterfly_order(session, play)
        if spec is None:
            continue
        t = spec["ticker"]
        print(
            f"\n[{t}] {spec['structure']} | Earnings: {spec['upcoming_earnings']} | Exp: {spec['expiration']} ({spec['dte']} DTE)\n"
            f"  Spot S_0 = ${spec['entry_spot']:.2f} | ATM IV = {spec['entry_atm_iv']*100:.1f}% (1σ = ±{spec['expected_1sigma_pct']:.2f}%)\n"
            f"  Short Legs (-1) : {spec['short_put_symbol']} (${spec['K_put_short']}) & {spec['short_call_symbol']} (${spec['K_call_short']})\n"
            f"  Long Wings (+1) : {spec['protective_put_wing']} (${spec['K_put_wing']}) & {spec['protective_call_wing']} (${spec['K_call_wing']})\n"
            f"  Natural Credit  : ${spec['net_credit_collected_per_sh']:.2f}/sh (Mid ${spec['net_credit_mid_per_sh']:.2f}) | "
            f"Take-Profit Ask <= ${spec['profit_target_buyback_trigger_per_sh']:.2f} | "
            f"Stop-Loss Ask >= ${spec['stop_loss_buyback_trigger_per_sh']:.2f} ({spec['sector_optimal_m_stop']}x) | "
            f"Stock Corridor: [${spec['stock_corridor_stop_low']:.2f}, ${spec['stock_corridor_stop_high']:.2f}]"
        )
        if not dry_run:
            order_resp = await call_mcp_json(session, "place_option_order", spec["mcp_order_args"])
            oid = order_resp.get("id", "UNKNOWN")
            ostatus = order_resp.get("status", "submitted")
            spec["order_id"] = oid
            spec["status"] = f"SUBMITTED ({ostatus})"
            print(f"  -> [MCP place_option_order] Order ID: {oid} | Status: {ostatus}")
            await asyncio.sleep(1.5)
        active_book.append(spec)

    if not dry_run:
        await asyncio.sleep(5.0)
        # Reconcile actual filled entry prices from MCP `get_all_positions`
        positions_raw = await call_mcp_json(session, "get_all_positions", {})
        positions = positions_raw.get("positions", positions_raw) if isinstance(positions_raw, dict) else positions_raw
        if isinstance(positions, list):
            pos_map = {p["symbol"]: p for p in positions}
            for item in active_book:
                sp = pos_map.get(item["short_put_symbol"])
                sc = pos_map.get(item["short_call_symbol"])
                wp = pos_map.get(item["protective_put_wing"])
                wc = pos_map.get(item["protective_call_wing"])
                if sp and sc and wp and wc:
                    actual_short = float(sp["avg_entry_price"]) + float(sc["avg_entry_price"])
                    actual_wing = float(wp["avg_entry_price"]) + float(wc["avg_entry_price"])
                    actual_net = round(actual_short - actual_wing, 2)
                    item["short_strangle_credit_per_sh"] = round(actual_short, 2)
                    item["protective_wings_debit_per_sh"] = round(actual_wing, 2)
                    item["net_credit_collected_per_sh"] = actual_net
                    item["stop_loss_buyback_trigger_per_sh"] = round(actual_net * (1.0 + float(item["sector_optimal_m_stop"])), 2)
                    item["profit_target_buyback_trigger_per_sh"] = round(actual_net * 0.25, 2)
                    item["status"] = "FILLED_ACTIVE"

    # Save active book to JSON, CSV, and per-trade Markdown logs in `logs/`
    ACTIVE_BOOK_JSON.write_text(json.dumps(active_book, indent=2))
    df_csv = pd.DataFrame([{k: v for k, v in item.items() if k != "mcp_order_args"} for item in active_book])
    df_csv.to_csv(LIVE_ORDERS_CSV, index=False)
    for item in active_book:
        write_trade_markdown_log(item, latest_tick=None)
    write_master_logs_index(active_book, {})
    print(f"\nSaved active MCP earnings book ({len(active_book)} trades) -> {ACTIVE_BOOK_JSON}")
    print(f"Saved live paper orders summary CSV -> {LIVE_ORDERS_CSV}")
    print(f"Saved plain-English Markdown trade logs -> {LOGS_DIR}")
    return active_book


def write_trade_markdown_log(
    item: Dict[str, Any],
    latest_tick: Optional[Dict[str, Any]] = None,
) -> Path:
    """
    Write or update a detailed plain-English Markdown journal file in `claudiu_experiments/logs/`
    explaining:
      1. Why the agent entered this specific trade (upcoming earnings catalyst, sector classification,
         and how the Full-Year 2026 Backtest optimization selected `k_strike*`, `Δk_wing*`, and `m_stop*`).
      2. The exact 4-leg Iron Condor / Iron Butterfly contract strikes, fill prices, and net credit collected.
      3. What the agent is watching in real time (profit target, net-credit stop-loss, and underlying stock corridor).
      4. Live mark-to-market OR final realized Profit / Loss ($ and % of credit & margin) when exited.
    """
    tk = item["ticker"]
    exp = item["expiration"]
    log_path = LOGS_DIR / f"{tk}_{exp}_agent_trade_log.md"

    in_36_str = (
        "Yes — directly included in our 36-company Full-Year 2026 Earnings Backtest (`N = 137` events)."
        if item.get("in_36_company_backtest")
        else f"Sector Peer — selected because its sector (`{item['sector']}`) matches our 36-company backtest universe and has an immediate upcoming earnings catalyst."
    )

    k_s = float(item["k_strike_sigma"])
    w_off = float(item["wing_offset_sigma"])
    m_stop = float(item["sector_optimal_m_stop"])
    w_sig = float(item["w_stop_sigma"])
    entry_spot = float(item["entry_spot"])
    atm_iv_pct = float(item["entry_atm_iv"]) * 100.0
    one_sig_pct = float(item["expected_1sigma_pct"])

    kp_s = float(item["K_put_short"])
    kc_s = float(item["K_call_short"])
    kp_w = float(item["K_put_wing"])
    kc_w = float(item["K_call_wing"])

    short_cred = float(item["short_strangle_credit_per_sh"])
    wing_deb = float(item["protective_wings_debit_per_sh"])
    net_cred = float(item["net_credit_collected_per_sh"])
    net_cred_dollars = net_cred * 100.0
    max_width = max(abs(kp_s - kp_w), abs(kc_w - kc_s))
    max_risk_per_sh = max(0.01, max_width - net_cred)
    max_risk_dollars = max_risk_per_sh * 100.0

    tp_ask = float(item["profit_target_buyback_trigger_per_sh"])
    sl_ask = float(item["stop_loss_buyback_trigger_per_sh"])
    corr_low = float(item["stock_corridor_stop_low"])
    corr_high = float(item["stock_corridor_stop_high"])

    status = str(item.get("status", "FILLED_ACTIVE"))
    is_closed = status.startswith("CLOSED_")

    if latest_tick is not None:
        spot_now = float(latest_tick["spot_now"])
        mark_mid = float(latest_tick["mark_mid"])
        buyback_ask = float(latest_tick["buyback_ask"])
        pnl_mid_sh = float(latest_tick["pnl_mid_per_sh"])
        pnl_ask_sh = round(net_cred - buyback_ask, 2)
        credit_cap_pct = float(latest_tick["credit_captured_pct"])
        rom_mid_pct = round((pnl_mid_sh / max_risk_per_sh) * 100.0, 2)
        rom_ask_pct = round((pnl_ask_sh / max_risk_per_sh) * 100.0, 2)
        last_check_ts = str(latest_tick["timestamp_utc"])
        agent_decision = str(latest_tick["agent_decision"])
    else:
        spot_now = entry_spot
        mark_mid = net_cred
        buyback_ask = net_cred
        pnl_mid_sh = 0.0
        pnl_ask_sh = 0.0
        credit_cap_pct = 0.0
        rom_mid_pct = 0.0
        rom_ask_pct = 0.0
        last_check_ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        agent_decision = "ENTERED_AND_MONITORING"

    if is_closed:
        exit_ts = item.get("exit_timestamp_utc", last_check_ts)
        exit_reason = item.get("exit_reason", "Triggered automated exit rule.")
        exit_order_id = item.get("exit_order_id", "N/A")
        realized_pnl_sh = pnl_ask_sh
        realized_pnl_dollars = realized_pnl_sh * 100.0
        realized_rom_pct = rom_ask_pct
        outcome_banner = (
            f"### 🏁 Trade Exited — Final Realized P&L: **${realized_pnl_dollars:+.2f}** (`${realized_pnl_sh:+.2f}/sh` | `{realized_rom_pct:+.2f}%` Return on Max Risk)\n"
            f"- **Exit Status:** `{status}`\n"
            f"- **Exit Timestamp (UTC):** `{exit_ts}`\n"
            f"- **Alpaca MCP Closing Order ID:** `{exit_order_id}`\n"
            f"- **Plain-English Exit Reasoning:** The agent automatically closed all 4 legs of this position via the Alpaca MCP Server v2 tool `place_option_order` because: **{exit_reason}**. "
            f"We originally collected **${net_cred:.2f}/sh (${net_cred_dollars:.2f})** in net credit and bought back the spread at **${buyback_ask:.2f}/sh (${buyback_ask*100:.2f})**, locking in a net realized {'profit' if realized_pnl_dollars >= 0 else 'loss'} of **${realized_pnl_dollars:+.2f}** (`{credit_cap_pct:+.1f}%` of initial credit)."
        )
    else:
        unreal_mid_dollars = pnl_mid_sh * 100.0
        unreal_ask_dollars = pnl_ask_sh * 100.0
        outcome_banner = (
            f"### 📡 Trade Active & Monitored by Agent — Current Unrealized P&L (Mid): **${unreal_mid_dollars:+.2f}** (`${pnl_mid_sh:+.2f}/sh` | `{credit_cap_pct:+.1f}%` of Credit)\n"
            f"- **Current Status:** `{status}` (Last Checked: `{last_check_ts} UTC`)\n"
            f"- **Current Agent Decision:** `{agent_decision}`\n"
            f"- **Current Underlying Stock Price ($S_t$):** **${spot_now:.2f}** (Entry Spot $S_0 = \\${entry_spot:.2f}$) — currently **{'INSIDE' if kp_s <= spot_now <= kc_s else 'OUTSIDE'}** the short strike profit window `[${kp_s:.2f}, ${kc_s:.2f}]` and **{'INSIDE' if corr_low <= spot_now <= corr_high else 'OUTSIDE'}** the $\\pm {w_sig:.2f}\\sigma$ stock stop-loss corridor `[${corr_low:.2f}, ${corr_high:.2f}]`.\n"
            f"- **Current 4-Leg Spread Value:** Mid = **${mark_mid:.2f}/sh** | Natural Buyback Ask = **${buyback_ask:.2f}/sh** (vs. Initial Credit Collected = **${net_cred:.2f}/sh**).\n"
            f"- **Liquidation P&L at Current Natural Ask:** **${unreal_ask_dollars:+.2f}** (`${pnl_ask_sh:+.2f}/sh` | `{rom_ask_pct:+.2f}%` on max risk)."
        )

    md_content = f"""# Agent Trade Decision & Monitoring Log: `{tk}` ({item['structure']})

**Ticker:** `{tk}`  
**Sector:** {item['sector']}  
**Upcoming Earnings Catalyst:** `{item['upcoming_earnings']}`  
**Option Expiration:** `{exp}` (`{item['dte']} DTE` at entry)  
**Alpaca Paper Entry Order ID:** `{item.get('order_id', 'FILLED')}`  

---

## 1. Plain-English Reasoning: Why the Agent Entered This Trade

1. **Earnings Catalyst & Universe Selection:**
   - `{tk}` reports earnings in the `{item['upcoming_earnings']}` window.
   - **Universe Match:** {in_36_str}
   - **Pure Options Volatility Play (No Market-Making, No Delta-Hedging):** We are not market-making or delta-hedging with shares. Instead, we are harvesting the pre-earnings implied volatility premium (`ATM IV = {atm_iv_pct:.1f}%`, pricing in a $\\pm 1\\sigma$ move of `±{one_sig_pct:.2f}%` over `{item['dte']} DTE`). Across our 137 verified 2026 corporate earnings announcements, the actual overnight stock move stayed inside the options market's $\\pm 1\\sigma$ implied move **72.3% of the time** (**82.8%** in Q4 2026).

2. **Why a 4-Leg Iron Condor Instead of a 2-Leg Naked Strangle:**
   - Alpaca Paper & Live accounts cap options approval at **Level 3**, which rejects uncovered 2-leg short straddles/strangles (`HTTP 40310000: account not eligible to trade uncovered option contracts`).
   - In Section 6 of our Full-Year 2026 Backtest (`115,080` simulated trades across 137 earnings events), we jointly optimized the **short strike width ($k_{{\\text{{strike}}}}$)**, **protective wing distance ($\\Delta k_{{\\text{{wing}}}}$)**, and **stop-loss width ($m_{{\\text{{stop}}}}$)** specifically for 4-leg Iron Butterflies and Iron Condors.
   - Our backtest proved that when buying protective wings at the Ask, pulling the short strikes in to **$k_{{\\text{{strike}}}}^* = {k_s:.2f}\\sigma$** and placing the protective wings **$+{w_off:.2f}\\sigma$ further out** (at $\\pm {k_s + w_off:.2f}\\sigma$) collects substantially richer net credit relative to wing cost, achieving **`71.5%–90.0%` win rates** and **`2.52–3.10` Annualized Sharpe** across Tech and Retail sectors.

3. **Exact Strike Selection Math at Entry ($S_0 = \\${entry_spot:.2f}$, $\\text{{IV}}_0 = {atm_iv_pct:.1f}\\%$, $1\\sigma = \\pm {one_sig_pct:.2f}\\%$):**
   - **Short Put ($-1$ contract at $-{k_s:.2f}\\sigma$):** `{item['short_put_symbol']}` (Strike **$K_{{\\text{{put,short}}}} = \\${kp_s:.2f}$**)
   - **Short Call ($-1$ contract at $+{k_s:.2f}\\sigma$):** `{item['short_call_symbol']}` (Strike **$K_{{\\text{{call,short}}}} = \\${kc_s:.2f}$**)
   - **Protective Long Put Wing ($+1$ contract at $-{k_s + w_off:.2f}\\sigma$):** `{item['protective_put_wing']}` (Strike **$K_{{\\text{{put,wing}}}} = \\${kp_w:.2f}$**)
   - **Protective Long Call Wing ($+1$ contract at $+{k_s + w_off:.2f}\\sigma$):** `{item['protective_call_wing']}` (Strike **$K_{{\\text{{call,wing}}}} = \\${kc_w:.2f}$**)

---

## 2. Entry Execution & Risk / Reward Profile

| Metric | Per Share (`$/sh`) | Per 4-Leg Spread (`100 sh`) | Notes |
| :--- | :---: | :---: | :--- |
| **Gross Credit from Short Strangle Legs (`-1 Put, -1 Call`)** | `${short_cred:.2f}` | `${short_cred*100:.2f}` | Sold at Bid |
| **Gross Cost of Protective Long Wings (`+1 Put, +1 Call`)** | `-${wing_deb:.2f}` | `-${wing_deb*100:.2f}` | Bought at Ask |
| **Net Credit Collected (`Entry Fill`)** | **`${net_cred:.2f}`** | **`${net_cred_dollars:.2f}`** | Maximum possible profit if `{tk}` finishes inside `[${kp_s:.2f}, ${kc_s:.2f}]` |
| **Maximum Wing Width** | `${max_width:.2f}` | `${max_width*100:.2f}` | Distance between short strike and protective wing |
| **Maximum Defined Risk (Collateral Required)** | `${max_risk_per_sh:.2f}` | `${max_risk_dollars:.2f}` | Capped hardware catastrophe loss if `{tk}` gaps beyond wings |

---

## 3. Autonomous Exit Rules Watched by the Agent Every 60 Seconds

Rather than holding blindly to expiration, the agent (`alpaca_mcp_watcher_agent.py`) continuously polls live Alpaca MCP Server v2 quotes (`get_stock_latest_trade` and `get_option_snapshot`) and will automatically fire a 4-leg closing order (`place_option_order`) the moment any of these 3 backtest-optimized conditions is met:

1. **Post-Earnings Profit Target (`Keep 75% of Credit`):**
   - **Trigger:** Natural 4-leg buyback Ask drops to **`<= ${tp_ask:.2f}/sh`** (`${tp_ask*100:.2f}`).
   - **Result when hit:** Locks in **`+${(net_cred - tp_ask)*100:.2f}`** (`+75%` of max credit) immediately after the post-earnings IV crush without holding residual gamma risk into expiration Friday.
2. **Underlying Stock-Price Corridor Stop-Loss (`Rule 11: ±{w_sig:.2f}σ Move`, Backtest Sharpe `3.73`):**
   - **Trigger:** Live `{tk}` stock price breaches **`[ ${corr_low:.2f}, ${corr_high:.2f} ]`**.
   - **Why:** In Section 5 of our backtest, stopping out when the **underlying stock price itself** moves past $\\pm 1.25\\sigma$ outperformed every fixed option mark-to-market rule because it avoids false stops caused by noisy option bid-ask spreads while cutting true runaway trends early.
3. **Sector-Optimal Net-Credit Stop-Loss (`m_stop* = {m_stop:.2f}x Net Credit`):**
   - **Trigger:** Natural 4-leg buyback Ask rises to **`>= ${sl_ask:.2f}/sh`** (`${sl_ask*100:.2f}`, representing a net loss of `${(sl_ask - net_cred)*100:.2f}`).
   - **9:30–9:45 AM Opening Spread Filter:** Ignored during the first 15 minutes after the opening bell *unless* the stock price has also breached the short strike window `[${kp_s:.2f}, ${kc_s:.2f}]`.

---

## 4. Current Position Status & Profit / Loss Summary

{outcome_banner}
"""
    log_path.write_text(md_content)
    return log_path


def write_master_logs_index(active_book: List[Dict[str, Any]], latest_ticks_by_ticker: Dict[str, Dict[str, Any]]) -> Path:
    """Write a master summary Markdown index in `claudiu_experiments/logs/README_agent_decision_log.md`."""
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    lines = [
        "# CHEME 4090 — Alpaca MCP v2 Autonomous Agent Trade Decision & P&L Logs",
        "",
        f"**Last Updated:** `{now_str}`  ",
        "**Account:** Alpaca Paper Trading (`PA3Q6XXRA`, Level 3 Options)  ",
        "**Strategy Family:** Sector-Optimal 4-Leg Iron Condors & Iron Butterflies (No Market-Making, No Delta-Hedging)  ",
        "",
        "## Individual Trade Decision & P&L Logs",
        "",
        "| Ticker | Sector | Earnings Catalyst | Structure ($k_{\\text{strike}}^*, \\Delta k_{\\text{wing}}^*$) | Short Strikes | Wings | Entry Net Credit | Current Mark (Mid / Ask) | Unrealized / Realized P&L (Mid / Ask) | Agent Decision | Detailed Log File |",
        "| :--- | :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |",
    ]
    total_credit_dollars = 0.0
    total_pnl_mid_dollars = 0.0
    total_pnl_ask_dollars = 0.0

    for item in active_book:
        tk = item["ticker"]
        exp = item["expiration"]
        log_file = f"{tk}_{exp}_agent_trade_log.md"
        tick = latest_ticks_by_ticker.get(tk)
        net_c = float(item["net_credit_collected_per_sh"])
        total_credit_dollars += net_c * 100.0
        if tick:
            m_mid = float(tick["mark_mid"])
            b_ask = float(tick["buyback_ask"])
            pnl_m = float(tick["pnl_mid_per_sh"]) * 100.0
            pnl_a = (net_c - b_ask) * 100.0
            dec = str(tick["agent_decision"])
        else:
            m_mid = net_c
            b_ask = net_c
            pnl_m = 0.0
            pnl_a = 0.0
            dec = str(item.get("status", "ACTIVE"))
        total_pnl_mid_dollars += pnl_m
        total_pnl_ask_dollars += pnl_a
        lines.append(
            f"| **`{tk}`** | {item['sector']} | `{item['upcoming_earnings']}` | {item['structure']} | "
            f"`${item['K_put_short']}P / ${item['K_call_short']}C` | `${item['K_put_wing']}P / ${item['K_call_wing']}C` | "
            f"**`${net_c:.2f}`** (`${net_c*100:.0f}`) | `${m_mid:.2f}` / `${b_ask:.2f}` | "
            f"**`${pnl_m:+.0f}`** (Mid) / `${pnl_a:+.0f}` (Ask) | `{dec}` | [{log_file}](./{log_file}) |"
        )

    lines.extend([
        "",
        f"**Portfolio Total Initial Net Credit Collected:** **`${total_credit_dollars:,.2f}`** across 8 corporate earnings Iron Condors (`32` option legs)  ",
        f"**Portfolio Current Unrealized / Realized P&L:** **`${total_pnl_mid_dollars:+,.2f}` (at Mid)** / **`${total_pnl_ask_dollars:+,.2f}` (at Natural Ask Liquidation)**  ",
        "",
    ])
    MASTER_MD_LOG.write_text("\n".join(lines))
    return MASTER_MD_LOG

async def evaluate_active_book_once_via_mcp(
    session: ClientSession,
    auto_execute_exits: bool = True,
) -> pd.DataFrame:
    """
    Single monitoring pass via Alpaca MCP Server v2:
      1. Queries `get_clock` and `get_all_positions`.
      2. Queries `get_stock_latest_trade` for all underlying tickers.
      3. Queries `get_option_snapshot` for all 32 active option legs.
      4. Computes live 4-leg natural buyback Ask (`Short Put Ask + Short Call Ask - Wing Put Bid - Wing Call Bid`),
         current % of credit captured, distance of spot `S_t` to short strikes `[K_put_short, K_call_short]`,
         and checks the 3 exit triggers:
           - TAKE_PROFIT: Net buyback Ask <= `profit_target_buyback_trigger_per_sh` (>= 75% profit captured)
           - STOCK_CORRIDOR_STOP: `S_t <= stock_corridor_stop_low` or `S_t >= stock_corridor_stop_high`
           - CREDIT_STOP_LOSS: Net buyback Ask >= `stop_loss_buyback_trigger_per_sh` (outside 9:30-9:45 AM noise window,
             or confirmed by strike breach)
      5. If `auto_execute_exits=True` and a trigger fires, calls MCP `place_option_order` with a 4-leg
         closing `mleg` order (`buy_to_close` short legs, `sell_to_close` long wings).
    """
    if not ACTIVE_BOOK_JSON.exists():
        print(f"No active book found at {ACTIVE_BOOK_JSON}. Run with `--mode enter-and-watch` first.")
        return pd.DataFrame()

    active_book: List[Dict[str, Any]] = json.loads(ACTIVE_BOOK_JSON.read_text())
    open_trades = [t for t in active_book if not str(t.get("status", "")).startswith("CLOSED_")]
    if not open_trades:
        print("All trades in active_earnings_mcp_book.json are already closed.")
        return pd.DataFrame()

    clock = await call_mcp_json(session, "get_clock", {})
    positions_raw = await call_mcp_json(session, "get_all_positions", {})
    positions = positions_raw.get("positions", positions_raw) if isinstance(positions_raw, dict) else positions_raw
    pos_symbols = {p["symbol"] for p in positions} if isinstance(positions, list) else set()
    pos_map = {p["symbol"]: p for p in positions} if isinstance(positions, list) else {}

    tickers = sorted({t["ticker"] for t in open_trades})
    all_opt_syms = []
    for t in open_trades:
        all_opt_syms.extend([
            t["short_put_symbol"],
            t["short_call_symbol"],
            t["protective_put_wing"],
            t["protective_call_wing"],
        ])

    # Batch query latest stock trades & option snapshots via Alpaca MCP Server v2
    stock_resp = await call_mcp_json(session, "get_stock_latest_trade", {"symbols": ",".join(tickers)})
    stock_trades = stock_resp.get("trades", stock_resp)

    opt_resp = await call_mcp_json(session, "get_option_snapshot", {"symbols": ",".join(all_opt_syms), "limit": 100})
    opt_snaps = opt_resp.get("snapshots", {})

    now_utc = datetime.now(timezone.utc)
    # Check if we are in the 9:30 - 9:45 AM ET opening spread noise window (14:30 - 14:45 UTC in standard time)
    in_opening_noise_window = (now_utc.hour == 14 and 30 <= now_utc.minute < 45)

    audit_rows = []
    book_modified = False

    print("\n" + "=" * 145)
    print(
        f"ALPACA MCP v2 WATCHER AGENT — LIVE CHECK @ {now_utc.strftime('%Y-%m-%d %H:%M:%S UTC')} | "
        f"Market Open: {clock.get('is_open', True)} | Active Option Legs in Account: {len(pos_symbols)}"
    )
    print("=" * 145)

    for item in open_trades:
        tk = item["ticker"]
        # Reconcile actual filled entry price if all 4 legs are now filled in Alpaca
        if item.get("status") != "FILLED_ACTIVE":
            sp_p = pos_map.get(item["short_put_symbol"])
            sc_p = pos_map.get(item["short_call_symbol"])
            wp_p = pos_map.get(item["protective_put_wing"])
            wc_p = pos_map.get(item["protective_call_wing"])
            if sp_p and sc_p and wp_p and wc_p:
                actual_short = float(sp_p["avg_entry_price"]) + float(sc_p["avg_entry_price"])
                actual_wing = float(wp_p["avg_entry_price"]) + float(wc_p["avg_entry_price"])
                actual_net = round(actual_short - actual_wing, 2)
                item["short_strangle_credit_per_sh"] = round(actual_short, 2)
                item["protective_wings_debit_per_sh"] = round(actual_wing, 2)
                item["net_credit_collected_per_sh"] = actual_net
                item["stop_loss_buyback_trigger_per_sh"] = round(actual_net * (1.0 + float(item["sector_optimal_m_stop"])), 2)
                item["profit_target_buyback_trigger_per_sh"] = round(actual_net * 0.25, 2)
                item["status"] = "FILLED_ACTIVE"
                book_modified = True

        s_obj = stock_trades.get(tk, {})
        spot_now = float(s_obj.get("p", item["entry_spot"]))

        sp_snap = opt_snaps.get(item["short_put_symbol"], {})
        sc_snap = opt_snaps.get(item["short_call_symbol"], {})
        wp_snap = opt_snaps.get(item["protective_put_wing"], {})
        wc_snap = opt_snaps.get(item["protective_call_wing"], {})

        sp_ask = float(sp_snap.get("latestQuote", {}).get("ap", 0.0) or 0.0)
        sc_ask = float(sc_snap.get("latestQuote", {}).get("ap", 0.0) or 0.0)
        wp_bid = float(wp_snap.get("latestQuote", {}).get("bp", 0.0) or 0.0)
        wc_bid = float(wc_snap.get("latestQuote", {}).get("bp", 0.0) or 0.0)

        # Safety check: if snapshot feed returned 0 for short legs (e.g. temporary network/API hiccup), DO NOT trigger fake exit
        if sp_ask <= 0.001 or sc_ask <= 0.001:
            print(f"  [WARNING -> {tk}] Incomplete quote snapshot (sp_ask={sp_ask}, sc_ask={sc_ask}). Skipping tick to prevent false trigger.")
            continue

        sp_mid = 0.5 * (float(sp_snap.get("latestQuote", {}).get("bp", 0.0) or 0.0) + sp_ask)
        sc_mid = 0.5 * (float(sc_snap.get("latestQuote", {}).get("bp", 0.0) or 0.0) + sc_ask)
        wp_mid = 0.5 * (wp_bid + float(wp_snap.get("latestQuote", {}).get("ap", 0.0) or 0.0))
        wc_mid = 0.5 * (wc_bid + float(wc_snap.get("latestQuote", {}).get("ap", 0.0) or 0.0))

        max_spread_width = max(
            abs(float(item["K_put_short"]) - float(item["K_put_wing"])),
            abs(float(item["K_call_wing"]) - float(item["K_call_short"])),
        )
        buyback_natural_ask = min(max_spread_width, max(0.01, round(sp_ask + sc_ask - wp_bid - wc_bid, 2)))
        buyback_mid = min(max_spread_width, max(0.01, round(sp_mid + sc_mid - wp_mid - wc_mid, 2)))

        entry_credit = float(item["net_credit_collected_per_sh"])
        pnl_mid_per_sh = round(entry_credit - buyback_mid, 2)
        pnl_ask_per_sh = round(entry_credit - buyback_natural_ask, 2)
        credit_captured_mid_pct = round((pnl_mid_per_sh / entry_credit) * 100.0, 1) if entry_credit > 0 else 0.0

        # Distance to short strikes and stock corridor stops
        k_put = float(item["K_put_short"])
        k_call = float(item["K_call_short"])
        inside_short_strikes = (k_put <= spot_now <= k_call)
        inside_corridor = (float(item["stock_corridor_stop_low"]) <= spot_now <= float(item["stock_corridor_stop_high"]))

        # Evaluate 3 Exit Triggers
        action = "HOLD_MONITORING"
        reason = "Inside Short Strikes & Stop Corridor"

        if buyback_natural_ask <= float(item["profit_target_buyback_trigger_per_sh"]):
            action = "TAKE_PROFIT"
            reason = f"Buyback Ask ${buyback_natural_ask:.2f} <= Profit Target ${item['profit_target_buyback_trigger_per_sh']:.2f} (>=75% Credit Captured)"
        elif not inside_corridor:
            action = "STOP_LOSS_STOCK_CORRIDOR"
            reason = f"Spot ${spot_now:.2f} breached ±{item['w_stop_sigma']}σ Corridor [${item['stock_corridor_stop_low']:.2f}, ${item['stock_corridor_stop_high']:.2f}]"
        elif buyback_natural_ask >= float(item["stop_loss_buyback_trigger_per_sh"]):
            # Apply 9:30-9:45 AM opening bid-ask noise filter: require either outside 9:30-9:45 AM or stock breaching short strike
            if in_opening_noise_window and inside_short_strikes:
                action = "HOLD_OPENING_SPREAD_FILTER"
                reason = f"9:30-9:45 AM wide quote filter active (Spot ${spot_now:.2f} still inside [{k_put}, {k_call}])"
            else:
                action = "STOP_LOSS_CREDIT_MULTIPLE"
                reason = f"Buyback Ask ${buyback_natural_ask:.2f} >= {item['sector_optimal_m_stop']}x Stop Trigger ${item['stop_loss_buyback_trigger_per_sh']:.2f}"

        # Execute closing 4-leg order via MCP `place_option_order` if triggered
        if action in ("TAKE_PROFIT", "STOP_LOSS_STOCK_CORRIDOR", "STOP_LOSS_CREDIT_MULTIPLE") and auto_execute_exits:
            close_legs = [
                {"symbol": item["short_put_symbol"],    "ratio_qty": "1", "side": "buy",  "position_intent": "buy_to_close"},
                {"symbol": item["short_call_symbol"],   "ratio_qty": "1", "side": "buy",  "position_intent": "buy_to_close"},
                {"symbol": item["protective_put_wing"], "ratio_qty": "1", "side": "sell", "position_intent": "sell_to_close"},
                {"symbol": item["protective_call_wing"],"ratio_qty": "1", "side": "sell", "position_intent": "sell_to_close"},
            ]
            close_limit_debit = round(buyback_natural_ask + 0.08, 2)
            close_resp = await call_mcp_json(
                session,
                "place_option_order",
                {
                    "qty": "1",
                    "type": "limit",
                    "time_in_force": "day",
                    "order_class": "mleg",
                    "limit_price": str(close_limit_debit),  # Positive limit_price = net debit to close
                    "legs": close_legs,
                },
            )
            close_id = close_resp.get("id", "UNKNOWN")
            item["status"] = f"CLOSED_{action}"
            item["exit_order_id"] = close_id
            item["exit_timestamp_utc"] = now_utc.isoformat()
            item["exit_reason"] = reason
            book_modified = True
            print(f"  [EXIT TRIGGERED -> {tk}] {action}: {reason} | MCP Close Order ID: {close_id}")

        row = {
            "timestamp_utc": now_utc.strftime("%Y-%m-%d %H:%M:%S"),
            "ticker": tk,
            "structure": item["structure"],
            "spot_entry": item["entry_spot"],
            "spot_now": round(spot_now, 2),
            "short_window": f"[${k_put:.1f}, ${k_call:.1f}]",
            "corridor_stop": f"[${item['stock_corridor_stop_low']:.1f}, ${item['stock_corridor_stop_high']:.1f}]",
            "entry_credit": entry_credit,
            "mark_mid": buyback_mid,
            "buyback_ask": buyback_natural_ask,
            "pnl_mid_per_sh": pnl_mid_per_sh,
            "credit_captured_pct": credit_captured_mid_pct,
            "tp_trigger_ask": item["profit_target_buyback_trigger_per_sh"],
            "sl_trigger_ask": item["stop_loss_buyback_trigger_per_sh"],
            "agent_decision": action,
        }
        audit_rows.append(row)

        # ONLY write/update the Markdown writeup in `logs/` when an actual trade event happens
        # (e.g., initial entry fill reconciliation or when an exit order is actually executed)
        if action in ("TAKE_PROFIT", "STOP_LOSS_STOCK_CORRIDOR", "STOP_LOSS_CREDIT_MULTIPLE") and auto_execute_exits:
            write_trade_markdown_log(item, latest_tick=row)

    if book_modified:
        ACTIVE_BOOK_JSON.write_text(json.dumps(active_book, indent=2))
        ticks_by_ticker = {r["ticker"]: r for r in audit_rows}
        write_master_logs_index(active_book, ticks_by_ticker)

    df_audit = pd.DataFrame(audit_rows)
    if not df_audit.empty:
        print(df_audit.to_string(index=False))
        write_header = not AUDIT_LOG_CSV.exists()
        df_audit.to_csv(AUDIT_LOG_CSV, mode="a", header=write_header, index=False)
    print("=" * 145)
    return df_audit


async def run_agent(mode: str, interval_sec: int, max_cycles: int, dry_run: bool):
    api_key, api_secret = load_env_credentials()
    server_params = StdioServerParameters(
        command=MCP_SERVER_BIN,
        args=[],
        env={
            **os.environ,
            "ALPACA_API_KEY": api_key,
            "ALPACA_SECRET_KEY": api_secret,
            "ALPACA_PAPER_TRADE": "true",
        },
    )

    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            acct = await call_mcp_json(session, "get_account_info", {})
            print(
                f"Connected to Alpaca MCP Server v2 | Account: {acct.get('account_number')} | "
                f"Equity: ${float(acct.get('equity', 0)):,.2f} | "
                f"Options BP: ${float(acct.get('options_buying_power', 0)):,.2f} | "
                f"Approved Level: {acct.get('options_approved_level')}"
            )

            if mode in ("enter-only", "enter-and-watch"):
                await enter_all_upcoming_earnings_trades_via_mcp(session, dry_run=dry_run)

            if mode == "check-once":
                await evaluate_active_book_once_via_mcp(session, auto_execute_exits=not dry_run)
            elif mode in ("watch", "enter-and-watch"):
                cycle = 0
                while True:
                    cycle += 1
                    await evaluate_active_book_once_via_mcp(session, auto_execute_exits=not dry_run)
                    if 0 < max_cycles <= cycle:
                        break
                    await asyncio.sleep(interval_sec)


def main():
    parser = argparse.ArgumentParser(description="CHEME 4090 Alpaca MCP v2 Earnings Volatility Watcher Agent")
    parser.add_argument(
        "--mode",
        choices=["enter-only", "check-once", "watch", "enter-and-watch"],
        default="check-once",
        help="Execution mode for the Alpaca MCP Watcher Agent.",
    )
    parser.add_argument("--interval", type=int, default=60, help="Polling interval in seconds for watch mode.")
    parser.add_argument("--max-cycles", type=int, default=0, help="Max monitoring cycles (0 = run indefinitely).")
    parser.add_argument("--dry-run", action="store_true", help="Stage and monitor without submitting live orders.")
    args = parser.parse_args()

    asyncio.run(run_agent(args.mode, args.interval, args.max_cycles, args.dry_run))


if __name__ == "__main__":
    main()
