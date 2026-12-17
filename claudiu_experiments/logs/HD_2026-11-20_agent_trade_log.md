# Agent Trade Decision & Monitoring Log: `HD` (Iron Condor (k=0.75σ, +0.75σ Wings))

**Ticker:** `HD`  
**Sector:** Consumer/Retail (WMT/TGT Peer)  
**Upcoming Earnings Catalyst:** `2026-11-17 (Next Wk)`  
**Option Expiration:** `2026-11-20` (`11 DTE` at entry)  
**Alpaca Paper Entry Order ID:** `7500ec3a-697f-4223-9d0a-fa3a26934bb4`  

---

## 1. Plain-English Reasoning: Why the Agent Entered This Trade

1. **Earnings Catalyst & Universe Selection:**
   - `HD` reports earnings in the `2026-11-17 (Next Wk)` window.
   - **Universe Match:** Sector Peer — selected because its sector (`Consumer/Retail (WMT/TGT Peer)`) matches our 36-company backtest universe and has an immediate upcoming earnings catalyst.
   - **Pure Options Volatility Play (No Market-Making, No Delta-Hedging):** We are not market-making or delta-hedging with shares. Instead, we are harvesting the pre-earnings implied volatility premium (`ATM IV = 43.0%`, pricing in a $\pm 1\sigma$ move of `±7.46%` over `11 DTE`). Across our 137 verified 2026 corporate earnings announcements, the actual overnight stock move stayed inside the options market's $\pm 1\sigma$ implied move **72.3% of the time** (**82.8%** in Q4 2026).

2. **Why a 4-Leg Iron Condor Instead of a 2-Leg Naked Strangle:**
   - Alpaca Paper & Live accounts cap options approval at **Level 3**, which rejects uncovered 2-leg short straddles/strangles (`HTTP 40310000: account not eligible to trade uncovered option contracts`).
   - In Section 6 of our Full-Year 2026 Backtest (`115,080` simulated trades across 137 earnings events), we jointly optimized the **short strike width ($k_{\text{strike}}$)**, **protective wing distance ($\Delta k_{\text{wing}}$)**, and **stop-loss width ($m_{\text{stop}}$)** specifically for 4-leg Iron Butterflies and Iron Condors.
   - Our backtest proved that when buying protective wings at the Ask, pulling the short strikes in to **$k_{\text{strike}}^* = 0.75\sigma$** and placing the protective wings **$+0.75\sigma$ further out** (at $\pm 1.50\sigma$) collects substantially richer net credit relative to wing cost, achieving **`71.5%–90.0%` win rates** and **`2.52–3.10` Annualized Sharpe** across Tech and Retail sectors.

3. **Exact Strike Selection Math at Entry ($S_0 = \$351.49$, $\text{IV}_0 = 43.0\%$, $1\sigma = \pm 7.46\%$):**
   - **Short Put ($-1$ contract at $-0.75\sigma$):** `HD261120P00332500` (Strike **$K_{\text{put,short}} = \$332.50$**)
   - **Short Call ($-1$ contract at $+0.75\sigma$):** `HD261120C00370000` (Strike **$K_{\text{call,short}} = \$370.00$**)
   - **Protective Long Put Wing ($+1$ contract at $-1.50\sigma$):** `HD261120P00312500` (Strike **$K_{\text{put,wing}} = \$312.50$**)
   - **Protective Long Call Wing ($+1$ contract at $+1.50\sigma$):** `HD261120C00390000` (Strike **$K_{\text{call,wing}} = \$390.00$**)

---

## 2. Entry Execution & Risk / Reward Profile

| Metric | Per Share (`$/sh`) | Per 4-Leg Spread (`100 sh`) | Notes |
| :--- | :---: | :---: | :--- |
| **Gross Credit from Short Strangle Legs (`-1 Put, -1 Call`)** | `$6.95` | `$695.00` | Sold at Bid |
| **Gross Cost of Protective Long Wings (`+1 Put, +1 Call`)** | `-$1.75` | `-$175.00` | Bought at Ask |
| **Net Credit Collected (`Entry Fill`)** | **`$5.20`** | **`$520.00`** | Maximum possible profit if `HD` finishes inside `[$332.50, $370.00]` |
| **Maximum Wing Width** | `$20.00` | `$2000.00` | Distance between short strike and protective wing |
| **Maximum Defined Risk (Collateral Required)** | `$14.80` | `$1480.00` | Capped hardware catastrophe loss if `HD` gaps beyond wings |

---

## 3. Autonomous Exit Rules Watched by the Agent Every 60 Seconds

Rather than holding blindly to expiration, the agent (`alpaca_mcp_watcher_agent.py`) continuously polls live Alpaca MCP Server v2 quotes (`get_stock_latest_trade` and `get_option_snapshot`) and will automatically fire a 4-leg closing order (`place_option_order`) the moment any of these 3 backtest-optimized conditions is met:

1. **Post-Earnings Profit Target (`Keep 75% of Credit`):**
   - **Trigger:** Natural 4-leg buyback Ask drops to **`<= $1.30/sh`** (`$130.00`).
   - **Result when hit:** Locks in **`+$390.00`** (`+75%` of max credit) immediately after the post-earnings IV crush without holding residual gamma risk into expiration Friday.
2. **Underlying Stock-Price Corridor Stop-Loss (`Rule 11: ±1.25σ Move`, Backtest Sharpe `3.73`):**
   - **Trigger:** Live `HD` stock price breaches **`[ $318.71, $384.27 ]`**.
   - **Why:** In Section 5 of our backtest, stopping out when the **underlying stock price itself** moves past $\pm 1.25\sigma$ outperformed every fixed option mark-to-market rule because it avoids false stops caused by noisy option bid-ask spreads while cutting true runaway trends early.
3. **Sector-Optimal Net-Credit Stop-Loss (`m_stop* = 1.00x Net Credit`):**
   - **Trigger:** Natural 4-leg buyback Ask rises to **`>= $10.40/sh`** (`$1040.00`, representing a net loss of `$520.00`).
   - **9:30–9:45 AM Opening Spread Filter:** Ignored during the first 15 minutes after the opening bell *unless* the stock price has also breached the short strike window `[$332.50, $370.00]`.

---

## 4. Current Position Status & Profit / Loss Summary

### 🏁 Trade Exited — Final Realized P&L: **$+406.00** (`$+4.06/sh` | `+27.43%` Return on Max Risk)
- **Exit Status:** `CLOSED_TAKE_PROFIT`
- **Exit Timestamp (UTC):** `2026-11-19T18:26:33.923606+00:00`
- **Alpaca MCP Closing Order ID:** `e8ef875c-e6ca-4633-b5e0-bd10acf1e6b7`
- **Plain-English Exit Reasoning:** The agent automatically closed all 4 legs of this position via the Alpaca MCP Server v2 tool `place_option_order` because: **Buyback Ask $1.14 <= Profit Target $1.30 (>=75% Credit Captured)**. We originally collected **$5.20/sh ($520.00)** in net credit and bought back the spread at **$1.14/sh ($114.00)**, locking in a net realized profit of **$+406.00** (`+80.6%` of initial credit).
