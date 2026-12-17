# Agent Trade Decision & Monitoring Log: `NVDA` (Iron Condor (k=0.75σ, +1.00σ Wings))

**Ticker:** `NVDA`  
**Sector:** Tech / Semiconductors  
**Upcoming Earnings Catalyst:** `2026-11-19 (Next Wk)`  
**Option Expiration:** `2026-11-20` (`11 DTE` at entry)  
**Alpaca Paper Entry Order ID:** `b7505433-edfd-40d3-a622-26990c635a0a`  

---

## 1. Plain-English Reasoning: Why the Agent Entered This Trade

1. **Earnings Catalyst & Universe Selection:**
   - `NVDA` reports earnings in the `2026-11-19 (Next Wk)` window.
   - **Universe Match:** Yes — directly included in our 36-company Full-Year 2026 Earnings Backtest (`N = 137` events).
   - **Pure Options Volatility Play (No Market-Making, No Delta-Hedging):** We are not market-making or delta-hedging with shares. Instead, we are harvesting the pre-earnings implied volatility premium (`ATM IV = 81.0%`, pricing in a $\pm 1\sigma$ move of `±14.05%` over `11 DTE`). Across our 137 verified 2026 corporate earnings announcements, the actual overnight stock move stayed inside the options market's $\pm 1\sigma$ implied move **72.3% of the time** (**82.8%** in Q4 2026).

2. **Why a 4-Leg Iron Condor Instead of a 2-Leg Naked Strangle:**
   - Alpaca Paper & Live accounts cap options approval at **Level 3**, which rejects uncovered 2-leg short straddles/strangles (`HTTP 40310000: account not eligible to trade uncovered option contracts`).
   - In Section 6 of our Full-Year 2026 Backtest (`115,080` simulated trades across 137 earnings events), we jointly optimized the **short strike width ($k_{\text{strike}}$)**, **protective wing distance ($\Delta k_{\text{wing}}$)**, and **stop-loss width ($m_{\text{stop}}$)** specifically for 4-leg Iron Butterflies and Iron Condors.
   - Our backtest proved that when buying protective wings at the Ask, pulling the short strikes in to **$k_{\text{strike}}^* = 0.75\sigma$** and placing the protective wings **$+1.00\sigma$ further out** (at $\pm 1.75\sigma$) collects substantially richer net credit relative to wing cost, achieving **`71.5%–90.0%` win rates** and **`2.52–3.10` Annualized Sharpe** across Tech and Retail sectors.

3. **Exact Strike Selection Math at Entry ($S_0 = \$177.04$, $\text{IV}_0 = 81.0\%$, $1\sigma = \pm 14.05\%$):**
   - **Short Put ($-1$ contract at $-0.75\sigma$):** `NVDA261120P00160000` (Strike **$K_{\text{put,short}} = \$160.00$**)
   - **Short Call ($-1$ contract at $+0.75\sigma$):** `NVDA261120C00195000` (Strike **$K_{\text{call,short}} = \$195.00$**)
   - **Protective Long Put Wing ($+1$ contract at $-1.75\sigma$):** `NVDA261120P00135000` (Strike **$K_{\text{put,wing}} = \$135.00$**)
   - **Protective Long Call Wing ($+1$ contract at $+1.75\sigma$):** `NVDA261120C00220000` (Strike **$K_{\text{call,wing}} = \$220.00$**)

---

## 2. Entry Execution & Risk / Reward Profile

| Metric | Per Share (`$/sh`) | Per 4-Leg Spread (`100 sh`) | Notes |
| :--- | :---: | :---: | :--- |
| **Gross Credit from Short Strangle Legs (`-1 Put, -1 Call`)** | `$6.95` | `$695.00` | Sold at Bid |
| **Gross Cost of Protective Long Wings (`+1 Put, +1 Call`)** | `-$1.28` | `-$128.00` | Bought at Ask |
| **Net Credit Collected (`Entry Fill`)** | **`$5.67`** | **`$567.00`** | Maximum possible profit if `NVDA` finishes inside `[$160.00, $195.00]` |
| **Maximum Wing Width** | `$25.00` | `$2500.00` | Distance between short strike and protective wing |
| **Maximum Defined Risk (Collateral Required)** | `$19.33` | `$1933.00` | Capped hardware catastrophe loss if `NVDA` gaps beyond wings |

---

## 3. Autonomous Exit Rules Watched by the Agent Every 60 Seconds

Rather than holding blindly to expiration, the agent (`alpaca_mcp_watcher_agent.py`) continuously polls live Alpaca MCP Server v2 quotes (`get_stock_latest_trade` and `get_option_snapshot`) and will automatically fire a 4-leg closing order (`place_option_order`) the moment any of these 3 backtest-optimized conditions is met:

1. **Post-Earnings Profit Target (`Keep 75% of Credit`):**
   - **Trigger:** Natural 4-leg buyback Ask drops to **`<= $1.42/sh`** (`$142.00`).
   - **Result when hit:** Locks in **`+$425.00`** (`+75%` of max credit) immediately after the post-earnings IV crush without holding residual gamma risk into expiration Friday.
2. **Underlying Stock-Price Corridor Stop-Loss (`Rule 11: ±1.25σ Move`, Backtest Sharpe `3.73`):**
   - **Trigger:** Live `NVDA` stock price breaches **`[ $145.94, $208.15 ]`**.
   - **Why:** In Section 5 of our backtest, stopping out when the **underlying stock price itself** moves past $\pm 1.25\sigma$ outperformed every fixed option mark-to-market rule because it avoids false stops caused by noisy option bid-ask spreads while cutting true runaway trends early.
3. **Sector-Optimal Net-Credit Stop-Loss (`m_stop* = 1.25x Net Credit`):**
   - **Trigger:** Natural 4-leg buyback Ask rises to **`>= $12.76/sh`** (`$1276.00`, representing a net loss of `$709.00`).
   - **9:30–9:45 AM Opening Spread Filter:** Ignored during the first 15 minutes after the opening bell *unless* the stock price has also breached the short strike window `[$160.00, $195.00]`.

---

## 4. Current Position Status & Profit / Loss Summary

### 🏁 Trade Exited — Final Realized P&L: **$-765.00** (`$-7.65/sh` | `-39.58%` Return on Max Risk)
- **Exit Status:** `CLOSED_STOP_LOSS_CREDIT_MULTIPLE`
- **Exit Timestamp (UTC):** `2026-11-19T20:00:58.942022+00:00`
- **Alpaca MCP Closing Order ID:** `8c1d93cc-a63e-40e4-a65e-9350cb4acc21`
- **Plain-English Exit Reasoning:** The agent automatically closed all 4 legs of this position via the Alpaca MCP Server v2 tool `place_option_order` because: **Buyback Ask $13.32 >= 1.25x Stop Trigger $12.76**. We originally collected **$5.67/sh ($567.00)** in net credit and bought back the spread at **$13.32/sh ($1332.00)**, locking in a net realized loss of **$-765.00** (`-132.3%` of initial credit).
