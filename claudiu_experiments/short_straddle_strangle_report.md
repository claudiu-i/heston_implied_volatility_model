# CHEME 4090 Research Briefing: 3-Week Short Straddles, Strangle Strike-Width Optimization ($S = S_0(1 \pm k \cdot \text{IV}\sqrt{T})$), and Alpaca Paper Trading

**Student:** Claudiu I.  
**Advisor:** Prof. Jeffrey D. Varner  
**Course:** CHEME 4090 (Cornell University)  
**Corpus:** 31 Tickers across 76 Daily Snapshots (`2026-05-12` to `2026-09-04`), 1,085 3-Week Rolling Short Straddle/Strangle Trades + 1,043 Earnings-Window Short Straddle/Strangle Trades  
**Code & Visual Deliverables:**  
* **Backtest & Optimizer:** [`short_straddle_strangle_backtest.py`](file:///Users/claudiui/Cornell_School/cheme_4090/Models/claudiu_experiments/short_straddle_strangle_backtest.py)  
* **Alpaca Fetcher & Paper Trader:** [`alpaca_paper_trader.py`](file:///Users/claudiui/Cornell_School/cheme_4090/Models/claudiu_experiments/alpaca_paper_trader.py) | [`.env.example`](file:///Users/claudiui/Cornell_School/cheme_4090/Models/claudiu_experiments/.env.example)  
* **4-Panel Optimization Figure:** [`short_straddle_strangle_optimization.png`](file:///Users/claudiui/Cornell_School/cheme_4090/Models/claudiu_experiments/figures/short_straddle_strangle_optimization.png)  
* **CSV Outputs:** [`short_straddle_strangle_3wk_summary.csv`](file:///Users/claudiui/Cornell_School/cheme_4090/Models/claudiu_experiments/results/short_straddle_strangle_3wk_summary.csv) | [`short_straddle_strangle_earnings_summary.csv`](file:///Users/claudiui/Cornell_School/cheme_4090/Models/claudiu_experiments/results/short_straddle_strangle_earnings_summary.csv) | [`short_straddle_strangle_sector_summary.csv`](file:///Users/claudiui/Cornell_School/cheme_4090/Models/claudiu_experiments/results/short_straddle_strangle_sector_summary.csv) | [`short_straddle_strangle_by_ticker.csv`](file:///Users/claudiui/Cornell_School/cheme_4090/Models/claudiu_experiments/results/short_straddle_strangle_by_ticker.csv)

---

## Executive Summary: Key Findings from the Historical Backtest

1. **Selling a 3-Week Short Straddle ($k = 0$) vs. Short Strangles ($k > 0$):**
   * Across **regular 3-week (~21 DTE) cycles** on all 31 tickers, selling an At-The-Money (ATM) **Short Straddle ($k = 0$)** collects **6.36% of spot** in premium and wins **64.1% of the time** at expiration, earning **`+$0.88/share`** (`+$1.47/share` excluding a single +177% biotech jump in `MRNA`, or **`+2.91%` Return on Reg-T Margin** with a 2x-credit wing/stop).
   * However, because a straddle has **zero distance between its Put and Call strikes** ($K_{\text{put}} = K_{\text{call}} = S_0$), it **never (`0.0%`) keeps 100% of its credit** at expiration—one leg always finishes in-the-money.
2. **Proving the Strangle Width Tradeoff via $S = S_0(1 \pm k \cdot \text{IV}\sqrt{T})$:**
   * Setting the short Put and short Call strikes using the expected-move window:
     $$K_{\text{put}}(k) = S_0 \left(1 - k \cdot \text{IV}\sqrt{T}\right), \qquad K_{\text{call}}(k) = S_0 \left(1 + k \cdot \text{IV}\sqrt{T}\right)$$
     reveals a textbook **concave optimization curve**:
     * **As $k$ widens from $0.00$ to $1.50$:** Win rate rises monotonically from **`64.1%`** ($k=0$) $\to$ **`76.6%`** ($k=0.75$) $\to$ **`83.6%`** ($k=1.00$) $\to$ **`89.8%`** ($k=1.25$) $\to$ **`93.8%`** ($k=1.50$), while the **Keep 100% Credit Rate** ($S_T \in [K_{\text{put}}, K_{\text{call}}]$) jumps from **`0.0%`** to **`90.6%`**. Meanwhile, total credit collected drops from **`6.36%`** of $S_0$ down to **`0.79%`** of $S_0$.
     * **Where is the Global Optimum $k^*$?** Expected P&L and Return on Margin **peak right at $k^* = 1.00\sigma$ to $1.25\sigma$**—confirming that your exact formula **$S = S_0(1 \pm \text{IV}\sqrt{T})$ ($k = 1.00$)** sits at the sweet spot (**`83.6%` win rate**, **`89.1%` early 50%-profit touch rate**, **`+$1.64/sh` uncovered / `+$2.66/sh` capped**, and **`+5.42%` Return on Margin**). Beyond $k = 1.25\sigma$, returns fall off because the options are too far OTM to collect meaningful premium.
3. **Sector-Specific Optimal Widths (Why ETFs $\neq$ High-IV Tech):**
   * **Index ETFs (`SPY`, `QQQ`, `IWM`):** Optimal width is **narrow ($k^* = 0.0\text{ to }0.50\sigma$)**, earning **`+$6.57/sh` (`80.0%` win rate)** on a Short Straddle and **`+$5.34/sh` (`93.3%` win rate)** at $k=0.50\sigma$. At $k=1.00\sigma$, ETFs won **15/15 (`100%`)** of trades.
   * **Tech (`NVDA`, `AAPL`, `MSFT`, `AMD`, `AVGO`, `GOOG`, `META`, `MU`, `INTC`, `QCOM`):** Selling a 3-week ATM Straddle ($k=0$) **loses money (`-$0.26/sh`)** because Tech trends strongly over 3 weeks. Widening to **$k^* = 1.00\sigma$ ($S_0(1 \pm \text{IV}\sqrt{T})$)** flips Tech into the **#1 profit generator in the dataset (`82.9%` win rate, `+$3.79/sh`, `+9.12%` Return on Margin)**.
4. **Selling 3 Weeks Before an Earnings Expiration ($t = -15\text{d}$) vs. Closer to Earnings:**
   * Selling a **Short Straddle ($k=0$) 2 weeks before earnings ($t=-10\text{d}$)** only wins **`42.9%`** of the time because of the pre-earnings stock drift we identified earlier.
   * By contrast, selling **3 weeks before ($t=-15\text{d}$)** with a **$0.5\sigma$ or $1.0\sigma$ Short Strangle** wins **`67.9%` to `78.6%`** of the time (`85.7%` hit the 50% early profit target), and selling **1 week before ($t=-5\text{d}$)** wins **`67.7%` (Straddle) to `80.6%` ($1\sigma$ Strangle)** because 1-week-prior options have elevated IV while stocks pin sideways before the announcement.

---

## Section 1: Strike-Width Optimization Across 3-Week (~21 DTE) Cycles (Panels A & B)

On every 3-week cycle ($T = \text{DTE}/365 \approx 21/365$), we compute each ticker's ATM Implied Volatility ($\text{IV}$) and set the short Put and short Call strikes using:
$$K_{\text{put}}(k) = S_0 \left(1 - k \cdot \text{IV}\sqrt{T}\right), \qquad K_{\text{call}}(k) = S_0 \left(1 + k \cdot \text{IV}\sqrt{T}\right)$$

### 1.1 Non-Earnings 3-Week Cycles (128 Trades Per Width Across 31 Tickers)

| Width Multiplier $k$ | Strategy Name | Strike Width ($\frac{K_c - K_p}{S_0}$) | Credit Collected (% of $S_0$) | Total Breakeven Window (%) | **Keep 100% Credit** ($S_T \in [K_p, K_c]$) | **Net Win Rate at Exp** (Mid) | **Hit 50% Profit Early** | Mean P&L / Share (All 31) | Mean P&L / Share (Ex-`MRNA`) | **Return on Margin (Ex-`MRNA`)** | **Return on Margin (2x-Credit Stop)** | Profit Factor |
| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **$k = 0.00$** | **Short ATM Straddle** | `0.00%` | **6.36%** | `12.72%` | `0.0%` | **64.1%** | 53.1% | +$0.88 | +$1.47 | +3.18% | +2.91% | 1.15 |
| **$k = 0.25$** | **Short $0.25\sigma$ Strangle** | `3.94%` | **4.60%** | `13.15%` | `24.2%` | **65.6%** | 65.6% | +$0.90 | +$1.47 | +3.51% | +3.54% | 1.16 |
| **$k = 0.50$** | **Short $0.50\sigma$ Strangle** | `8.01%` | **3.18%** | `14.36%` | `47.7%` | **68.8%** | 79.7% | +$1.17 | +$1.72 | +3.94% | +4.49% | 1.24 |
| **$k = 0.75$** | **Short $0.75\sigma$ Strangle** | `11.97%` | **2.15%** | `16.27%` | `60.2%` | **76.6%** | 83.6% | +$1.56 | +$2.14 | +4.12% | +5.38% | 1.43 |
| **$k = 1.00^*$** | **$S_0(1 \pm \text{IV}\sqrt{T})$ Strangle** | **`15.87%`** | **`1.46%`** | **`18.79%`** | **`72.7%`** | **`83.6%`** | **`89.1%`** | **`+$1.64`** | **`+$2.24`** | **`+4.25%`** | **`+5.42%` (Peak)** | **1.68** |
| **$k = 1.25^*$** | **Short $1.25\sigma$ Strangle** | **`19.70%`** | **`1.02%`** | **`21.75%`** | **`86.7%`** | **`89.8%`** | **`91.4%`** | **`+$1.68` (Peak)** | **`+$2.27` (Peak)** | **`+4.42%` (Peak)** | **`+5.32%`** | **2.16** |
| **$k = 1.50$** | **Short $1.50\sigma$ Strangle** | `22.62%` | **0.79%** | `24.21%` | `90.6%` | **93.8%** | 92.2% | +$1.57 | +$2.15 | +3.98% | +4.80% | 2.59 |

### 1.2 Why $k^* = 1.00\sigma\text{–}1.25\sigma$ Is the Mathematical Sweet Spot
* **Too Narrow ($k = 0.00$ to $0.25$):** While the ATM Straddle collects the largest upfront check (`6.36%` of spot), the stock has zero room to breathe before pushing one leg deep into the money. Any 3-week trend in Tech or Financials erases the credit.
* **Optimal Window ($k = 1.00\sigma$, i.e., $S = S_0(1 \pm \text{IV}\sqrt{T})$, to $k = 1.25\sigma$):**
  * At $k = 1.00\sigma$, the strikes sit $\pm 7.94\%$ apart (`15.87%` total strike window), and the `1.46%` credit extends the total breakeven zone to **`18.79%`**.
  * In **72.7% of all 3-week cycles** (and **86.7% at $k=1.25\sigma$**), the stock finishes strictly between $K_{\text{put}}$ and $K_{\text{call}}$ so **both options expire completely worthless (100% credit kept)**.
  * Even better, **89.1% of $k=1.00\sigma$ strangles hit 50% of max profit early** before expiration!
* **Too Wide ($k = 1.50\sigma$):** Although the win rate reaches `93.8%`, the credit collected drops to just `0.79%` of spot, causing both dollar profit per share (`+$1.68` $\to$ `+$1.57`) and return on margin (`+5.42%` $\to$ `+4.80%`) to decline.

---

## Section 2: Earnings-Spanning Windows & Entry Timing (3 Weeks Prior vs. 2W, 1W, 3D, Eve) (Panel C)

What happens when we sell a Straddle ($k=0.0$), a $0.5\sigma$ Strangle ($k=0.5$), or a $1.0\sigma$ Strangle ($k=1.0$, $S_0(1 \pm \text{IV}\sqrt{T})$) ahead of an earnings-week expiration?

| Entry Timing Before Earnings | Width $k$ | Mean DTE | Credit Collected (% of $S_0$) | **Win Rate at Exp** (Mid) | **Keep 100% Credit** Rate | **Hit 50% Profit Early** | Mean P&L / Share ($) | Mean Return (% of $S_0$) | Sharpe / Trade |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **3 Weeks Before ($t=-15\text{d}$)** | **$k = 0.0$ (Straddle)** | 29.9d | 10.46% | **57.1%** (16/28) | 0.0% | 42.9% | +$11.29 | +1.40% | 0.21 |
| **3 Weeks Before ($t=-15\text{d}$)** | **$k = 0.5\sigma$ Strangle** | 29.9d | 5.17% | **67.9%** (19/28) | 35.7% | 67.9% | +$10.72 | **+1.74%** | **0.29** |
| **3 Weeks Before ($t=-15\text{d}$)** | **$k = 1.0\sigma$ Strangle** | 29.9d | 2.43% | **78.6%** (22/28) | 67.9% | **85.7%** | +$5.04 | +1.14% | 0.28 |
| **2 Weeks Before ($t=-10\text{d}$)** | **$k = 0.0$ (Straddle)** | 18.3d | 8.64% | **42.9%** (12/28) | 0.0% | 32.1% | +$4.80 | +0.47% | 0.10 |
| **2 Weeks Before ($t=-10\text{d}$)** | **$k = 0.5\sigma$ Strangle** | 18.3d | 4.35% | **57.1%** (16/28) | 25.0% | 50.0% | +$2.81 | +0.54% | 0.15 |
| **2 Weeks Before ($t=-10\text{d}$)** | **$k = 1.0\sigma$ Strangle** | 18.3d | 2.04% | **78.6%** (22/28) | 64.3% | **85.7%** | +$4.75 | **+1.12%** | **0.51** |
| **1 Week Before ($t=-5\text{d}$)** | **$k = 0.0$ (Straddle)** | 8.5d | 7.20% | **67.7%** (21/31) | 0.0% | 51.6% | +$8.34 | **+1.88%** | **0.36** |
| **1 Week Before ($t=-5\text{d}$)** | **$k = 0.5\sigma$ Strangle** | 8.5d | 3.62% | **71.0%** (22/31) | 41.9% | 67.7% | +$6.90 | +1.23% | 0.30 |
| **1 Week Before ($t=-5\text{d}$)** | **$k = 1.0\sigma$ Strangle** | 8.5d | 1.61% | **80.6%** (25/31) | 71.0% | **80.6%** | +$3.25 | +0.71% | 0.28 |
| **3 Days Before ($t=-3\text{d}$)** | **$k = 0.0$ (Straddle)** | 5.2d | 6.50% | **64.5%** (20/31) | 0.0% | 38.7% | +$6.40 | +0.83% | 0.19 |
| **3 Days Before ($t=-3\text{d}$)** | **$k = 1.0\sigma$ Strangle** | 5.2d | 1.41% | **80.6%** (25/31) | 74.2% | **80.6%** | +$2.60 | +0.56% | 0.25 |
| **Eve of Earnings ($t=-1\text{d}$)** | **$k = 0.0$ (Straddle)** | 2.4d | 5.82% | **61.3%** (19/31) | 0.0% | 22.6% | +$2.21 | +0.43% | 0.12 |
| **Eve of Earnings ($t=-1\text{d}$)** | **$k = 0.5\sigma$ Strangle** | 2.4d | 2.83% | **67.7%** (21/31) | 41.9% | 58.1% | +$3.51 | +0.69% | 0.20 |
| **Eve of Earnings ($t=-1\text{d}$)** | **$k = 1.0\sigma$ Strangle** | 2.4d | 1.24% | **83.9%** (26/31) | 71.0% | **80.6%** | +$2.12 | +0.49% | **0.24** |

### Key Takeaways on Timing the Short Straddle / Strangle:
1. **Why Selling a Straddle 2 Weeks Before Earnings ($t=-10\text{d}$) Struggles (`42.9%` Win Rate), While a $1\sigma$ Strangle Thrives (`78.6%` Win Rate):**
   * As we saw in our long-straddle study, stocks experience a strong bullish drift during the 2 weeks leading into earnings, which pushes ATM straddles deep ITM.
   * However, widening the strikes to **$S = S_0(1 \pm \text{IV}\sqrt{T})$ ($k = 1.0\sigma$)** gives the stock a $\pm 10\%$ buffer, absorbing the pre-earnings drift and winning **22 out of 28 times (`78.6%`)** at expiration (**`85.7%`** hit the 50% early profit target!).
2. **Why Selling 1 Week Before ($t=-5\text{d}$) Is the Best Short-Straddle Entry (`67.7%` Win Rate, `+1.88%` Return on Spot):**
   * At $t=-5\text{d}$, implied volatility is already elevated (`7.20%` straddle credit vs. `5.82%` on Earnings Eve), while stocks mostly pin sideways during the final 5 sessions before the announcement. Thus, the short seller harvests 5 days of pre-earnings theta *plus* the overnight post-earnings IV crush.
3. **Why Selling 3 Weeks Before ($t=-15\text{d}$) Works Best with a $0.5\sigma$ or $1.0\sigma$ Strangle:**
   * At $t=-15\text{d}$, a $0.5\sigma$ strangle collects `5.17%` of spot and wins **`67.9%`** of the time (`+$10.72/sh`, `+1.74%` of spot), while a $1.0\sigma$ strangle wins **`78.6%`** at expiration and hits a 50% early profit target **`85.7%`** of the time!

---

## Section 3: Sector-by-Sector Optimal Strike Width $k^*$ (Panel D)

Not all sectors behave the same way under a 3-week short volatility strategy ([`short_straddle_strangle_sector_summary.csv`](file:///Users/claudiui/Cornell_School/cheme_4090/Models/claudiu_experiments/results/short_straddle_strangle_sector_summary.csv)):

| Sector | Tickers | Short Straddle ($k=0$) Win Rate | Short Straddle ($k=0$) Mean P&L | **$1\sigma$ Strangle ($k=1.0$)** Win Rate | **$1\sigma$ Strangle ($k=1.0$)** Mean P&L | **Optimal Width $k^*$** | Why? |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **Index ETFs** | `SPY`, `QQQ`, `IWM` | **80.0%** | **+$6.57/sh** | **100.0% (15/15)** | +$3.91/sh | **$k^* = 0.0\text{–}0.50\sigma$** | Index dispersion keeps realized vol far below implied vol; even narrow straddles/strangles win 80–93% of the time. |
| **Tech** | `NVDA`, `AAPL`, `MSFT`, `AMD`, `AVGO`, `GOOG`, `META`, `MU`, `INTC`, `QCOM` | 61.0% | -$0.26/sh *(Loses)* | **82.9%** | **+$3.79/sh** (`+9.12%` Margin) | **$k^* = 1.00\text{–}1.25\sigma$** | Tech trends too hard for ATM straddles, but its high IV makes $1\sigma$ OTM strangles rich in premium and 83–88% winners. |
| **Financials** | `GS`, `JPM`, `BAC`, `WFC` | 68.8% | -$1.19/sh *(Loses)* | **75.0%** (`93.8%` @ $1.25\sigma$) | **+$0.12/sh** (`+$1.22` @ $1.25\sigma$) | **$k^* = 1.25\sigma$** | Occasional sharp bank pullbacks punish narrow strikes; $1.25\sigma$ avoids the tail while keeping 93.8% win rate. |
| **Retail** | `WMT`, `TGT`, `UPS` | 40.0% | -$0.38/sh *(Loses)* | **80.0%** (`90.0%` @ $1.25\sigma$) | **+$0.51/sh** (`+$0.79` @ $1.25\sigma$) | **$k^* = 1.00\text{–}1.25\sigma$** | Narrow straddles get run over (`40%` win rate); widening to $1.0\text{–}1.25\sigma$ lifts win rate to 80–90%. |
| **Energy** | `CVX`, `OXY`, `XOM` | **76.9%** | **+$1.41/sh** | **76.9%** (`84.6%` @ $1.25\sigma$) | +$0.07/sh | **$k^* = 0.0\text{–}0.50\sigma$** | Low-beta range-bound behavior similar to ETFs; narrow $0.0\text{–}0.5\sigma$ captures the most theta. |
| **Healthcare** | `ABBV`, `AMGN`, `BMY`, `JNJ`, `LLY`, `MRNA`, `PFE`, `UNH` | 60.6% | +$0.89/sh | **84.8%** | +$0.76/sh *(ex-`MRNA`)* | **$k^* = 0.50\text{–}0.75\sigma$** *(with 2x stop/wings)* | Mandatory to use defined-risk wings or skip biotech (`MRNA` jumped +177% in 1 day on `2026-08-19`). |

---

## Section 4: How to Use the Alpaca Paper Trader & Historical Data Fetcher (`alpaca_paper_trader.py`)

We built [`alpaca_paper_trader.py`](file:///Users/claudiui/Cornell_School/cheme_4090/Models/claudiu_experiments/alpaca_paper_trader.py) so you can immediately connect your Alpaca Paper Trading account, pull additional tickers (e.g., `TSLA`, `AMZN`, `NFLX`, `CRM`, `PLTR`, `COIN`, `ORCL`), and paper-trade 3-week straddles and $S_0(1 \pm k \cdot \text{IV}\sqrt{T})$ strangles:

1. **Add Your Paper API Keys:**
   Copy [`.env.example`](file:///Users/claudiui/Cornell_School/cheme_4090/Models/claudiu_experiments/.env.example) to `.env` inside `Models/claudiu_experiments/` and paste your Paper Key & Secret from [https://app.alpaca.markets/paper/dashboard/overview](https://app.alpaca.markets/paper/dashboard/overview):
   ```ini
   ALPACA_API_KEY=PKXXXXXXXXXXXXXXXXXX
   ALPACA_SECRET_KEY=XXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXX
   ```
2. **Verify Your Paper Account & Options Approval Level:**
   ```bash
   python3 Models/claudiu_experiments/alpaca_paper_trader.py --check-account
   ```
3. **Fetch Historical Data from Alpaca for Additional Tickers:**
   ```bash
   python3 Models/claudiu_experiments/alpaca_paper_trader.py --fetch-history --tickers TSLA AMZN NFLX PLTR COIN CRM ORCL
   ```
4. **Scan Live 3-Week (~21 DTE) Strangles at $k = 1.00$ ($S = S_0(1 \pm \text{IV}\sqrt{T})$) & Submit Paper Orders:**
   * **Preview (`--dry-run` default):**
     ```bash
     python3 Models/claudiu_experiments/alpaca_paper_trader.py --scan --dte 21 --k 1.0 --tickers SPY QQQ NVDA AAPL TSLA GS
     ```
   * **Submit Live Multi-Leg Paper Orders to Alpaca (`--execute`, with optional `$10` protective wings for Level 3 margin compliance):**
     ```bash
     python3 Models/claudiu_experiments/alpaca_paper_trader.py --execute --dte 21 --k 1.0 --wing-width 10 --tickers SPY QQQ NVDA AAPL
     ```
