# Agent Trade Decision & Monitoring Log: `WMT` (Iron Condor (k=0.75σ, +0.75σ Wings))

**Ticker:** `WMT`  
**Sector:** Consumer/Retail  
**Upcoming Earnings Catalyst:** `2026-11-19 (Next Wk)`  
**Option Expiration:** `2026-11-20` (`11 DTE` at entry)  
**Alpaca Paper Entry Order ID:** `db73d1e9-7df7-4f2a-a83d-3ff44411601d`  

---

## 1. Plain-English Reasoning: Why the Agent Entered This Trade

1. **Earnings Catalyst & Universe Selection:**
   - `WMT` reports earnings in the `2026-11-19 (Next Wk)` window.
   - **Universe Match:** Yes — directly included in our 36-company Full-Year 2026 Earnings Backtest (`N = 137` events).
   - **Pure Options Volatility Play (No Market-Making, No Delta-Hedging):** We are not market-making or delta-hedging with shares. Instead, we are harvesting the pre-earnings implied volatility premium (`ATM IV = 47.8%`, pricing in a $\pm 1\sigma$ move of `±8.29%` over `11 DTE`). Across our 137 verified 2026 corporate earnings announcements, the actual overnight stock move stayed inside the options market's $\pm 1\sigma$ implied move **72.3% of the time** (**82.8%** in Q4 2026).

2. **Why a 4-Leg Iron Condor Instead of a 2-Leg Naked Strangle:**
   - Alpaca Paper & Live accounts cap options approval at **Level 3**, which rejects uncovered 2-leg short straddles/strangles (`HTTP 40310000: account not eligible to trade uncovered option contracts`).
   - In Section 6 of our Full-Year 2026 Backtest (`115,080` simulated trades across 137 earnings events), we jointly optimized the **short strike width ($k_{\text{strike}}$)**, **protective wing distance ($\Delta k_{\text{wing}}$)**, and **stop-loss width ($m_{\text{stop}}$)** specifically for 4-leg Iron Butterflies and Iron Condors.
   - Our backtest proved that when buying protective wings at the Ask, pulling the short strikes in to **$k_{\text{strike}}^* = 0.75\sigma$** and placing the protective wings **$+0.75\sigma$ further out** (at $\pm 1.50\sigma$) collects substantially richer net credit relative to wing cost, achieving **`71.5%–90.0%` win rates** and **`2.52–3.10` Annualized Sharpe** across Tech and Retail sectors.

3. **Exact Strike Selection Math at Entry ($S_0 = \$124.32$, $\text{IV}_0 = 47.8\%$, $1\sigma = \pm 8.29\%$):**
   - **Short Put ($-1$ contract at $-0.75\sigma$):** `WMT261120P00117000` (Strike **$K_{\text{put,short}} = \$117.00$**)
   - **Short Call ($-1$ contract at $+0.75\sigma$):** `WMT261120C00132000` (Strike **$K_{\text{call,short}} = \$132.00$**)
   - **Protective Long Put Wing ($+1$ contract at $-1.50\sigma$):** `WMT261120P00109000` (Strike **$K_{\text{put,wing}} = \$109.00$**)
   - **Protective Long Call Wing ($+1$ contract at $+1.50\sigma$):** `WMT261120C00140000` (Strike **$K_{\text{call,wing}} = \$140.00$**)

---

## 2. Entry Execution & Risk / Reward Profile

| Metric | Per Share (`$/sh`) | Per 4-Leg Spread (`100 sh`) | Notes |
| :--- | :---: | :---: | :--- |
| **Gross Credit from Short Strangle Legs (`-1 Put, -1 Call`)** | `$2.72` | `$272.00` | Sold at Bid |
| **Gross Cost of Protective Long Wings (`+1 Put, +1 Call`)** | `-$0.75` | `-$75.00` | Bought at Ask |
| **Net Credit Collected (`Entry Fill`)** | **`$1.97`** | **`$197.00`** | Maximum possible profit if `WMT` finishes inside `[$117.00, $132.00]` |
| **Maximum Wing Width** | `$8.00` | `$800.00` | Distance between short strike and protective wing |
| **Maximum Defined Risk (Collateral Required)** | `$6.03` | `$603.00` | Capped hardware catastrophe loss if `WMT` gaps beyond wings |

---

## 3. Autonomous Exit Rules Watched by the Agent Every 60 Seconds

Rather than holding blindly to expiration, the agent (`alpaca_mcp_watcher_agent.py`) continuously polls live Alpaca MCP Server v2 quotes (`get_stock_latest_trade` and `get_option_snapshot`) and will automatically fire a 4-leg closing order (`place_option_order`) the moment any of these 3 backtest-optimized conditions is met:

1. **Post-Earnings Profit Target (`Keep 75% of Credit`):**
   - **Trigger:** Natural 4-leg buyback Ask drops to **`<= $0.49/sh`** (`$49.00`).
   - **Result when hit:** Locks in **`+$148.00`** (`+75%` of max credit) immediately after the post-earnings IV crush without holding residual gamma risk into expiration Friday.
2. **Underlying Stock-Price Corridor Stop-Loss (`Rule 11: ±1.25σ Move`, Backtest Sharpe `3.73`):**
   - **Trigger:** Live `WMT` stock price breaches **`[ $111.43, $137.21 ]`**.
   - **Why:** In Section 5 of our backtest, stopping out when the **underlying stock price itself** moves past $\pm 1.25\sigma$ outperformed every fixed option mark-to-market rule because it avoids false stops caused by noisy option bid-ask spreads while cutting true runaway trends early.
3. **Sector-Optimal Net-Credit Stop-Loss (`m_stop* = 1.00x Net Credit`):**
   - **Trigger:** Natural 4-leg buyback Ask rises to **`>= $3.94/sh`** (`$394.00`, representing a net loss of `$197.00`).
   - **9:30–9:45 AM Opening Spread Filter:** Ignored during the first 15 minutes after the opening bell *unless* the stock price has also breached the short strike window `[$117.00, $132.00]`.

---

## 4. Current Position Status & Profit / Loss Summary

### 🏁 Trade Exited — Final Realized P&L: **$+189.00** (`$+1.89/sh` | `+31.34%` Return on Max Risk)
- **Exit Status:** `CLOSED_TAKE_PROFIT`
- **Exit Timestamp (UTC):** `2026-11-19T15:33:54.319110+00:00`
- **Alpaca MCP Closing Order ID:** `52bbcb2a-67ee-41c5-9a6f-81e706e57585`
- **Plain-English Exit Reasoning:** The agent automatically closed all 4 legs of this position via the Alpaca MCP Server v2 tool `place_option_order` because: **Buyback Ask $0.08 <= Profit Target $0.49 (>=75% Credit Captured)**. We originally collected **$1.97/sh ($197.00)** in net credit and bought back the spread at **$0.08/sh ($8.00)**, locking in a net realized profit of **$+189.00** (`+99.5%` of initial credit).
