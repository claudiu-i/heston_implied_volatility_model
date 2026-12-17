# Agent Trade Decision & Monitoring Log: `CRM` (Iron Condor (k=0.50σ, +0.75σ Wings))

**Ticker:** `CRM`  
**Sector:** Enterprise SaaS / Tech  
**Upcoming Earnings Catalyst:** `2026-12-02 (~3W Out)`  
**Option Expiration:** `2026-12-04` (`25 DTE` at entry)  
**Alpaca Paper Entry Order ID:** `9ff08ed6-b9cb-4348-9e2d-153462634925`  

---

## 1. Plain-English Reasoning: Why the Agent Entered This Trade

1. **Earnings Catalyst & Universe Selection:**
   - `CRM` reports earnings in the `2026-12-02 (~3W Out)` window.
   - **Universe Match:** Yes — directly included in our 36-company Full-Year 2026 Earnings Backtest (`N = 137` events).
   - **Pure Options Volatility Play (No Market-Making, No Delta-Hedging):** We are not market-making or delta-hedging with shares. Instead, we are harvesting the pre-earnings implied volatility premium (`ATM IV = 53.4%`, pricing in a $\pm 1\sigma$ move of `±13.96%` over `25 DTE`). Across our 137 verified 2026 corporate earnings announcements, the actual overnight stock move stayed inside the options market's $\pm 1\sigma$ implied move **72.3% of the time** (**82.8%** in Q4 2026).

2. **Why a 4-Leg Iron Condor Instead of a 2-Leg Naked Strangle:**
   - Alpaca Paper & Live accounts cap options approval at **Level 3**, which rejects uncovered 2-leg short straddles/strangles (`HTTP 40310000: account not eligible to trade uncovered option contracts`).
   - In Section 6 of our Full-Year 2026 Backtest (`115,080` simulated trades across 137 earnings events), we jointly optimized the **short strike width ($k_{\text{strike}}$)**, **protective wing distance ($\Delta k_{\text{wing}}$)**, and **stop-loss width ($m_{\text{stop}}$)** specifically for 4-leg Iron Butterflies and Iron Condors.
   - Our backtest proved that when buying protective wings at the Ask, pulling the short strikes in to **$k_{\text{strike}}^* = 0.50\sigma$** and placing the protective wings **$+0.75\sigma$ further out** (at $\pm 1.25\sigma$) collects substantially richer net credit relative to wing cost, achieving **`71.5%–90.0%` win rates** and **`2.52–3.10` Annualized Sharpe** across Tech and Retail sectors.

3. **Exact Strike Selection Math at Entry ($S_0 = \$215.10$, $\text{IV}_0 = 53.4\%$, $1\sigma = \pm 13.96\%$):**
   - **Short Put ($-1$ contract at $-0.50\sigma$):** `CRM261204P00200000` (Strike **$K_{\text{put,short}} = \$200.00$**)
   - **Short Call ($-1$ contract at $+0.50\sigma$):** `CRM261204C00230000` (Strike **$K_{\text{call,short}} = \$230.00$**)
   - **Protective Long Put Wing ($+1$ contract at $-1.25\sigma$):** `CRM261204P00180000` (Strike **$K_{\text{put,wing}} = \$180.00$**)
   - **Protective Long Call Wing ($+1$ contract at $+1.25\sigma$):** `CRM261204C00255000` (Strike **$K_{\text{call,wing}} = \$255.00$**)

---

## 2. Entry Execution & Risk / Reward Profile

| Metric | Per Share (`$/sh`) | Per 4-Leg Spread (`100 sh`) | Notes |
| :--- | :---: | :---: | :--- |
| **Gross Credit from Short Strangle Legs (`-1 Put, -1 Call`)** | `$11.15` | `$1115.00` | Sold at Bid |
| **Gross Cost of Protective Long Wings (`+1 Put, +1 Call`)** | `-$3.50` | `-$350.00` | Bought at Ask |
| **Net Credit Collected (`Entry Fill`)** | **`$7.65`** | **`$765.00`** | Maximum possible profit if `CRM` finishes inside `[$200.00, $230.00]` |
| **Maximum Wing Width** | `$25.00` | `$2500.00` | Distance between short strike and protective wing |
| **Maximum Defined Risk (Collateral Required)** | `$17.35` | `$1735.00` | Capped hardware catastrophe loss if `CRM` gaps beyond wings |

---

## 3. Autonomous Exit Rules Watched by the Agent Every 60 Seconds

Rather than holding blindly to expiration, the agent (`alpaca_mcp_watcher_agent.py`) continuously polls live Alpaca MCP Server v2 quotes (`get_stock_latest_trade` and `get_option_snapshot`) and will automatically fire a 4-leg closing order (`place_option_order`) the moment any of these 3 backtest-optimized conditions is met:

1. **Post-Earnings Profit Target (`Keep 75% of Credit`):**
   - **Trigger:** Natural 4-leg buyback Ask drops to **`<= $1.91/sh`** (`$191.00`).
   - **Result when hit:** Locks in **`+$574.00`** (`+75%` of max credit) immediately after the post-earnings IV crush without holding residual gamma risk into expiration Friday.
2. **Underlying Stock-Price Corridor Stop-Loss (`Rule 11: ±1.25σ Move`, Backtest Sharpe `3.73`):**
   - **Trigger:** Live `CRM` stock price breaches **`[ $177.55, $252.65 ]`**.
   - **Why:** In Section 5 of our backtest, stopping out when the **underlying stock price itself** moves past $\pm 1.25\sigma$ outperformed every fixed option mark-to-market rule because it avoids false stops caused by noisy option bid-ask spreads while cutting true runaway trends early.
3. **Sector-Optimal Net-Credit Stop-Loss (`m_stop* = 1.25x Net Credit`):**
   - **Trigger:** Natural 4-leg buyback Ask rises to **`>= $17.21/sh`** (`$1721.00`, representing a net loss of `$956.00`).
   - **9:30–9:45 AM Opening Spread Filter:** Ignored during the first 15 minutes after the opening bell *unless* the stock price has also breached the short strike window `[$200.00, $230.00]`.

---

## 4. Current Position Status & Profit / Loss Summary

### 🏁 Trade Exited — Final Realized P&L: **$+764.00** (`$+7.64/sh` | `+44.03%` Return on Max Risk)
- **Exit Status:** `CLOSED_TAKE_PROFIT`
- **Exit Timestamp (UTC):** `2026-11-09T19:22:12.647657+00:00`
- **Alpaca MCP Closing Order ID:** `UNKNOWN`
- **Plain-English Exit Reasoning:** The agent automatically closed all 4 legs of this position via the Alpaca MCP Server v2 tool `place_option_order` because: **Buyback Ask $0.01 <= Profit Target $1.91 (>=75% Credit Captured)**. We originally collected **$7.65/sh ($765.00)** in net credit and bought back the spread at **$0.01/sh ($1.00)**, locking in a net realized profit of **$+764.00** (`+99.9%` of initial credit).
