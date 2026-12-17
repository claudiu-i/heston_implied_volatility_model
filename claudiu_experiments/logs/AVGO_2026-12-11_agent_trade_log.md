# Agent Trade Decision & Monitoring Log: `AVGO` (Iron Condor (k=0.50σ, +0.75σ Wings))

**Ticker:** `AVGO`  
**Sector:** Tech / AI Semi (Broadcom)  
**Upcoming Earnings Catalyst:** `2026-12-09 (Confirmed AMC)`  
**Option Expiration:** `2026-12-11` (`30 DTE` at entry)  
**Alpaca Paper Entry Order ID:** `d80f7635-99af-4fb7-8afe-14ca3e0e94f0`  

---

## 1. Plain-English Reasoning: Why the Agent Entered This Trade

1. **Earnings Catalyst & Universe Selection:**
   - `AVGO` reports earnings in the `2026-12-09 (Confirmed AMC)` window.
   - **Universe Match:** Yes — directly included in our 36-company Full-Year 2026 Earnings Backtest (`N = 137` events).
   - **Pure Options Volatility Play (No Market-Making, No Delta-Hedging):** We are not market-making or delta-hedging with shares. Instead, we are harvesting the pre-earnings implied volatility premium (`ATM IV = 48.5%`, pricing in a $\pm 1\sigma$ move of `±14.05%` over `30 DTE`). Across our 137 verified 2026 corporate earnings announcements, the actual overnight stock move stayed inside the options market's $\pm 1\sigma$ implied move **72.3% of the time** (**82.8%** in Q4 2026).

2. **Why a 4-Leg Iron Condor Instead of a 2-Leg Naked Strangle:**
   - Alpaca Paper & Live accounts cap options approval at **Level 3**, which rejects uncovered 2-leg short straddles/strangles (`HTTP 40310000: account not eligible to trade uncovered option contracts`).
   - In Section 6 of our Full-Year 2026 Backtest (`115,080` simulated trades across 137 earnings events), we jointly optimized the **short strike width ($k_{\text{strike}}$)**, **protective wing distance ($\Delta k_{\text{wing}}$)**, and **stop-loss width ($m_{\text{stop}}$)** specifically for 4-leg Iron Butterflies and Iron Condors.
   - Our backtest proved that when buying protective wings at the Ask, pulling the short strikes in to **$k_{\text{strike}}^* = 0.50\sigma$** and placing the protective wings **$+0.75\sigma$ further out** (at $\pm 1.25\sigma$) collects substantially richer net credit relative to wing cost, achieving **`71.5%–90.0%` win rates** and **`2.52–3.10` Annualized Sharpe** across Tech and Retail sectors.

3. **Exact Strike Selection Math at Entry ($S_0 = \$352.25$, $\text{IV}_0 = 48.5\%$, $1\sigma = \pm 14.05\%$):**
   - **Short Put ($-1$ contract at $-0.50\sigma$):** `AVGO261211P00305000` (Strike **$K_{\text{put,short}} = \$305.00$**)
   - **Short Call ($-1$ contract at $+0.50\sigma$):** `AVGO261211C00355000` (Strike **$K_{\text{call,short}} = \$355.00$**)
   - **Protective Long Put Wing ($+1$ contract at $-1.25\sigma$):** `AVGO261211P00275000` (Strike **$K_{\text{put,wing}} = \$275.00$**)
   - **Protective Long Call Wing ($+1$ contract at $+1.25\sigma$):** `AVGO261211C00385000` (Strike **$K_{\text{call,wing}} = \$385.00$**)

---

## 2. Entry Execution & Risk / Reward Profile

| Metric | Per Share (`$/sh`) | Per 4-Leg Spread (`100 sh`) | Notes |
| :--- | :---: | :---: | :--- |
| **Gross Credit from Short Strangle Legs (`-1 Put, -1 Call`)** | `$27.00` | `$2700.00` | Sold at Bid |
| **Gross Cost of Protective Long Wings (`+1 Put, +1 Call`)** | `-$13.72` | `-$1372.00` | Bought at Ask |
| **Net Credit Collected (`Entry Fill`)** | **`$13.28`** | **`$1328.00`** | Maximum possible profit if `AVGO` finishes inside `[$305.00, $355.00]` |
| **Maximum Wing Width** | `$30.00` | `$3000.00` | Distance between short strike and protective wing |
| **Maximum Defined Risk (Collateral Required)** | `$16.72` | `$1672.00` | Capped hardware catastrophe loss if `AVGO` gaps beyond wings |

---

## 3. Autonomous Exit Rules Watched by the Agent Every 60 Seconds

Rather than holding blindly to expiration, the agent (`alpaca_mcp_watcher_agent.py`) continuously polls live Alpaca MCP Server v2 quotes (`get_stock_latest_trade` and `get_option_snapshot`) and will automatically fire a 4-leg closing order (`place_option_order`) the moment any of these 3 backtest-optimized conditions is met:

1. **Post-Earnings Profit Target (`Keep 75% of Credit`):**
   - **Trigger:** Natural 4-leg buyback Ask drops to **`<= $3.32/sh`** (`$332.00`).
   - **Result when hit:** Locks in **`+$996.00`** (`+75%` of max credit) immediately after the post-earnings IV crush without holding residual gamma risk into expiration Friday.
2. **Underlying Stock-Price Corridor Stop-Loss (`Rule 11: ±1.25σ Move`, Backtest Sharpe `3.73`):**
   - **Trigger:** Live `AVGO` stock price breaches **`[ $290.39, $414.11 ]`**.
   - **Why:** In Section 5 of our backtest, stopping out when the **underlying stock price itself** moves past $\pm 1.25\sigma$ outperformed every fixed option mark-to-market rule because it avoids false stops caused by noisy option bid-ask spreads while cutting true runaway trends early.
3. **Sector-Optimal Net-Credit Stop-Loss (`m_stop* = 1.50x Net Credit`):**
   - **Trigger:** Natural 4-leg buyback Ask rises to **`>= $33.20/sh`** (`$3320.00`, representing a net loss of `$1992.00`).
   - **9:30–9:45 AM Opening Spread Filter:** Ignored during the first 15 minutes after the opening bell *unless* the stock price has also breached the short strike window `[$305.00, $355.00]`.

---

## 4. Current Position Status & Profit / Loss Summary

### 🏁 Trade Exited — Final Realized P&L: **$-1141.00** (`$-11.41/sh` | `-68.24%` Return on Max Risk)
- **Exit Status:** `CLOSED_STOP_LOSS_STOCK_CORRIDOR`
- **Exit Timestamp (UTC):** `2026-11-25T13:19:31.542562+00:00`
- **Alpaca MCP Closing Order ID:** `5bac2ba7-cd03-4737-9917-bdd6462952ee`
- **Plain-English Exit Reasoning:** The agent automatically closed all 4 legs of this position via the Alpaca MCP Server v2 tool `place_option_order` because: **Spot $289.02 breached ±1.25σ Corridor [$290.39, $414.11]**. We originally collected **$13.28/sh ($1328.00)** in net credit and bought back the spread at **$24.69/sh ($2469.00)**, locking in a net realized loss of **$-1141.00** (`-24.8%` of initial credit).
