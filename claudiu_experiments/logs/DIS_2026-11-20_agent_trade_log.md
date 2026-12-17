# Agent Trade Decision & Monitoring Log: `DIS` (Iron Condor (k=0.50σ, +1.00σ Wings))

**Ticker:** `DIS`  
**Sector:** Media/Tech (NFLX Peer)  
**Upcoming Earnings Catalyst:** `2026-11-12 (This Wk)`  
**Option Expiration:** `2026-11-20` (`11 DTE` at entry)  
**Alpaca Paper Entry Order ID:** `b49a7c74-dc95-4729-9565-22cdac25ba7e`  

---

## 1. Plain-English Reasoning: Why the Agent Entered This Trade

1. **Earnings Catalyst & Universe Selection:**
   - `DIS` reports earnings in the `2026-11-12 (This Wk)` window.
   - **Universe Match:** Sector Peer — selected because its sector (`Media/Tech (NFLX Peer)`) matches our 36-company backtest universe and has an immediate upcoming earnings catalyst.
   - **Pure Options Volatility Play (No Market-Making, No Delta-Hedging):** We are not market-making or delta-hedging with shares. Instead, we are harvesting the pre-earnings implied volatility premium (`ATM IV = 47.1%`, pricing in a $\pm 1\sigma$ move of `±8.18%` over `11 DTE`). Across our 137 verified 2026 corporate earnings announcements, the actual overnight stock move stayed inside the options market's $\pm 1\sigma$ implied move **72.3% of the time** (**82.8%** in Q4 2026).

2. **Why a 4-Leg Iron Condor Instead of a 2-Leg Naked Strangle:**
   - Alpaca Paper & Live accounts cap options approval at **Level 3**, which rejects uncovered 2-leg short straddles/strangles (`HTTP 40310000: account not eligible to trade uncovered option contracts`).
   - In Section 6 of our Full-Year 2026 Backtest (`115,080` simulated trades across 137 earnings events), we jointly optimized the **short strike width ($k_{\text{strike}}$)**, **protective wing distance ($\Delta k_{\text{wing}}$)**, and **stop-loss width ($m_{\text{stop}}$)** specifically for 4-leg Iron Butterflies and Iron Condors.
   - Our backtest proved that when buying protective wings at the Ask, pulling the short strikes in to **$k_{\text{strike}}^* = 0.50\sigma$** and placing the protective wings **$+1.00\sigma$ further out** (at $\pm 1.50\sigma$) collects substantially richer net credit relative to wing cost, achieving **`71.5%–90.0%` win rates** and **`2.52–3.10` Annualized Sharpe** across Tech and Retail sectors.

3. **Exact Strike Selection Math at Entry ($S_0 = \$117.83$, $\text{IV}_0 = 47.1\%$, $1\sigma = \pm 8.18\%$):**
   - **Short Put ($-1$ contract at $-0.50\sigma$):** `DIS261120P00113000` (Strike **$K_{\text{put,short}} = \$113.00$**)
   - **Short Call ($-1$ contract at $+0.50\sigma$):** `DIS261120C00123000` (Strike **$K_{\text{call,short}} = \$123.00$**)
   - **Protective Long Put Wing ($+1$ contract at $-1.50\sigma$):** `DIS261120P00103000` (Strike **$K_{\text{put,wing}} = \$103.00$**)
   - **Protective Long Call Wing ($+1$ contract at $+1.50\sigma$):** `DIS261120C00132000` (Strike **$K_{\text{call,wing}} = \$132.00$**)

---

## 2. Entry Execution & Risk / Reward Profile

| Metric | Per Share (`$/sh`) | Per 4-Leg Spread (`100 sh`) | Notes |
| :--- | :---: | :---: | :--- |
| **Gross Credit from Short Strangle Legs (`-1 Put, -1 Call`)** | `$3.43` | `$343.00` | Sold at Bid |
| **Gross Cost of Protective Long Wings (`+1 Put, +1 Call`)** | `-$0.83` | `-$83.00` | Bought at Ask |
| **Net Credit Collected (`Entry Fill`)** | **`$2.60`** | **`$260.00`** | Maximum possible profit if `DIS` finishes inside `[$113.00, $123.00]` |
| **Maximum Wing Width** | `$10.00` | `$1000.00` | Distance between short strike and protective wing |
| **Maximum Defined Risk (Collateral Required)** | `$7.40` | `$740.00` | Capped hardware catastrophe loss if `DIS` gaps beyond wings |

---

## 3. Autonomous Exit Rules Watched by the Agent Every 60 Seconds

Rather than holding blindly to expiration, the agent (`alpaca_mcp_watcher_agent.py`) continuously polls live Alpaca MCP Server v2 quotes (`get_stock_latest_trade` and `get_option_snapshot`) and will automatically fire a 4-leg closing order (`place_option_order`) the moment any of these 3 backtest-optimized conditions is met:

1. **Post-Earnings Profit Target (`Keep 75% of Credit`):**
   - **Trigger:** Natural 4-leg buyback Ask drops to **`<= $0.65/sh`** (`$65.00`).
   - **Result when hit:** Locks in **`+$195.00`** (`+75%` of max credit) immediately after the post-earnings IV crush without holding residual gamma risk into expiration Friday.
2. **Underlying Stock-Price Corridor Stop-Loss (`Rule 11: ±1.25σ Move`, Backtest Sharpe `3.73`):**
   - **Trigger:** Live `DIS` stock price breaches **`[ $105.78, $129.87 ]`**.
   - **Why:** In Section 5 of our backtest, stopping out when the **underlying stock price itself** moves past $\pm 1.25\sigma$ outperformed every fixed option mark-to-market rule because it avoids false stops caused by noisy option bid-ask spreads while cutting true runaway trends early.
3. **Sector-Optimal Net-Credit Stop-Loss (`m_stop* = 1.00x Net Credit`):**
   - **Trigger:** Natural 4-leg buyback Ask rises to **`>= $5.20/sh`** (`$520.00`, representing a net loss of `$260.00`).
   - **9:30–9:45 AM Opening Spread Filter:** Ignored during the first 15 minutes after the opening bell *unless* the stock price has also breached the short strike window `[$113.00, $123.00]`.

---

## 4. Current Position Status & Profit / Loss Summary

### 🏁 Trade Exited — Final Realized P&L: **$+201.00** (`$+2.01/sh` | `+27.16%` Return on Max Risk)
- **Exit Status:** `CLOSED_TAKE_PROFIT`
- **Exit Timestamp (UTC):** `2026-11-17T17:59:47.230198+00:00`
- **Alpaca MCP Closing Order ID:** `fca83863-424a-4887-a944-1ca18de2eb66`
- **Plain-English Exit Reasoning:** The agent automatically closed all 4 legs of this position via the Alpaca MCP Server v2 tool `place_option_order` because: **Buyback Ask $0.59 <= Profit Target $0.65 (>=75% Credit Captured)**. We originally collected **$2.60/sh ($260.00)** in net credit and bought back the spread at **$0.59/sh ($59.00)**, locking in a net realized profit of **$+201.00** (`+81.5%` of initial credit).
