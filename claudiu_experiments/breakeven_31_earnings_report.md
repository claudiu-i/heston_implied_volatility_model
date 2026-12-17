# CHEME 4090 Research Briefing: 31-Ticker / 31-Earnings Breakeven Dynamics, Holding Risk, Same-Contract IV Evolution, and Entry Timing

**Student:** Claudiu I.  
**Advisor:** Prof. Jeffrey D. Varner  
**Course:** CHEME 4090 (Cornell University)  
**Corpus:** 31 Tickers across 76 Daily Snapshots (`2026-05-12` to `2026-09-04`), 31 Complete Earnings Event Instances  
**Code & Visual Deliverables:**  
* **Backtest Script:** [`breakeven_earnings_study.py`](file:///Users/claudiui/Cornell_School/cheme_4090/Models/claudiu_experiments/breakeven_earnings_study.py)  
* **4-Panel Diagnostic Figure:** [`breakeven_31_earnings_comprehensive.png`](file:///Users/claudiui/Cornell_School/cheme_4090/Models/claudiu_experiments/figures/breakeven_31_earnings_comprehensive.png)  
* **CSV Outputs:** [`31_earnings_eve_breakeven_table.csv`](file:///Users/claudiui/Cornell_School/cheme_4090/Models/claudiu_experiments/results/31_earnings_eve_breakeven_table.csv) | [`earnings_timing_and_holding_risk_summary.csv`](file:///Users/claudiui/Cornell_School/cheme_4090/Models/claudiu_experiments/results/earnings_timing_and_holding_risk_summary.csv) | [`call_vs_put_and_directional_asymmetry.csv`](file:///Users/claudiui/Cornell_School/cheme_4090/Models/claudiu_experiments/results/call_vs_put_and_directional_asymmetry.csv) | [`earnings_iv_ramp_by_rel_day.csv`](file:///Users/claudiui/Cornell_School/cheme_4090/Models/claudiu_experiments/results/earnings_iv_ramp_by_rel_day.csv) | [`all_31_tickers_daily_stock_prices.csv`](file:///Users/claudiui/Cornell_School/cheme_4090/Models/claudiu_experiments/results/all_31_tickers_daily_stock_prices.csv)

---

## Executive Summary: Validating the "Gut Feeling"

1. **Passive Holding to Expiration Loses Money (Confirming the Gut Feeling):** Across the **31 earnings instances**, buying an At-The-Money (ATM) straddle on the eve of earnings and holding passively to the closest post-earnings expiration only clears its breakeven hurdle **12 out of 31 times (`38.7%` win rate)** at mid-prices—and only **10 out of 31 times (`32.3%` win rate)** when crossing the bid–ask spread. Guessing direction with a single leg also loses on average (**13/31 = `41.9%`** for Calls, **14/31 = `45.2%`** for Puts).
2. **Why Traders Lose at Expiration — "Holding Risk," Not Lack of Movement:** Stocks actually cross their full 100% straddle breakeven price **intraday in 25 out of 31 events (`80.6%`)** (and reach at least 75% of the breakeven move in **27 out of 31 = `87.1%`** of events). However, in **13 of those 25 winners (`52.0%` give-back rate)**, the stock spikes past breakeven and then **mean-reverts back inside the breakeven cone by expiration**. A human trader who cannot watch the screen gives back over half of their winning trades; an **AI Watcher** monitoring intraday excursions captures them.
3. **Same-Contract IV Evolution vs. Straddle Dollar Price:** Tracking the **exact same option contract** into earnings shows its implied volatility **doubles from `49.3%` ($t=-10\text{d}$) to `100.3%` ($t=0\text{d}$)**, yet its **dollar breakeven % shrinks from `8.47%` down to `5.82%`** because baseline theta decay ($\sigma_{\text{base}}^2 \tau$) offsets the $1/\sqrt{\tau}$ annualization of the fixed event variance packet ($\sigma_{\text{event}}^2 / \tau$).
4. **Best Entry Timing & Directional Split ("Buy the Rumor, Sell the News"):**
   * **2 Weeks Before ($t = -10\text{d}$)** is the **only** entry window with a **>50% expiration win rate (`16/28 = 57.1%`**, `85.7%` intraday touch), driven by pre-earnings bullish stock drift where **ATM Calls return `+9.3%` to `+39.5%` on average**.
   * **1 Week Before ($t = -5\text{d}$)** is the **worst entry (`10/31 = 32.3%` win rate, `-21.4%` return)** because IV is already elevated while stocks pin sideways before the announcement.
   * **1–3 Days Before ($t = -3\text{d}$ to $-1\text{d}$):** The edge shifts from Calls to **Puts**, as downside earnings gaps are larger in median magnitude (`-6.72%` median down move vs. `+4.16%` median up move) and account for **7 of the 12** straddle expiration winners.

---

## Section 1: Dataset & Experimental Methodology

### 1.1 Universe & BMO/AMC Event Alignment
* **31 Tickers & Daily OHLCV Stock Prices:** Every option ladder file in [`ladder_extended/`](file:///Users/claudiui/Cornell_School/cheme_4090/Models/heston_implied_volatility_model/code/data/ladder_extended/) contains daily underlying stock bars (`und_open`, `und_high`, `und_low`, `und_close`, `und_volume`, `und_vwap`) across all 76 trading dates (`2026-05-12` to `2026-09-04`), consolidated in [`all_31_tickers_daily_stock_prices.csv`](file:///Users/claudiui/Cornell_School/cheme_4090/Models/claudiu_experiments/results/all_31_tickers_daily_stock_prices.csv).
* **31 Complete Earnings Instances:** Matching [`earnings_calendar.csv`](file:///Users/claudiui/Cornell_School/cheme_4090/Models/heston_implied_volatility_model/code/data/earnings/earnings_calendar.csv) against the 76-date window yields **31 complete earnings events** with full pre- and post-earnings option chains (`AVGO`'s second event on `2026-09-03` falls 1 day before the end of the dataset and is excluded from multi-day post-earnings horizons).
* **Exact Announcement Alignment (`BMO` vs. `AMC`):** Because option snapshots are captured at the 4:00 PM ET close:
  * For **BMO (Before Market Open)** reporters (e.g., `GS`, `JPM`, `LLY`, `UNH`, `WMT`, `TGT`), the announcement occurs on the morning of `earnings_date`, so **Earnings Eve ($t = 0$)** is the trading day *before* `earnings_date`, and **Reaction Day ($t = +1$)** is `earnings_date` close.
  * For **AMC (After Market Close)** reporters (e.g., `AAPL`, `MSFT`, `NVDA`, `META`, `AMD`, `AVGO`, `GOOG`, `MU`), the announcement occurs after the close on `earnings_date`, so **Earnings Eve ($t = 0$)** is `earnings_date` close, and **Reaction Day ($t = +1$)** is the next trading day.

### 1.2 Which Strike and Tenor (Expiration) Are We Buying?
To focus purely on whether the **underlying share price** moves past the option's breakeven point:
1. **Strike Selection (At-The-Money on Entry Day):** On the entry date, we take that day's stock closing price $S_{\text{entry}}$ (`und_close`) and pick the **closest liquid strike $K$** (`bid > 0`, `ask >= bid`).
   * **ATM Straddle Breakeven:** Buy 1 Call ($C_0$) + 1 Put ($P_0$) at strike $K$. Upper breakeven is $B_{\text{up}} = K + (C_0 + P_0)$; lower breakeven is $B_{\text{down}} = K - (C_0 + P_0)$. Required percentage move from strike is $\frac{C_0 + P_0}{S_{\text{entry}}}$.
   * **Single-Leg ATM Call / Put Breakeven:** $B_{\text{call}} = K + C_0$ for a Call; $B_{\text{put}} = K - P_0$ for a Put.
2. **Tenor (Expiration Date) Selection:**
   * **Standard Rule (`closest_post_earnings`):** We select the **shortest available expiration date that lands on or after the post-earnings reaction day**.
     * When entering **2 Weeks Before ($t = -10\text{d}$)**, this is a **~14–17 DTE option** (median **16 DTE**, mean **18.3 DTE**) that expires on the Friday immediately following earnings—i.e., **the exact same expiration contract** that becomes a 1–3 DTE option on Earnings Eve.
   * **Extended Rule (`run_5_days_post`):** Selects the shortest expiration at least **5 trading days (~1 calendar week) after the earnings reaction day** (~9 DTE when entered on Earnings Eve; ~23–30 DTE when entered 2 weeks prior).

| Ticker | Entry Date ($t=-10\text{d}$) | Earnings Date | Chosen Expiration | DTE at Entry | Spot at Entry ($S_0$) | Chosen ATM Strike ($K$) | Straddle Breakeven (%) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **AAPL** | `2026-07-17` | `2026-07-30` (AMC) | `2026-07-31` | **14 DTE** | $333.75 | **$332.50** | $\pm 5.61\%$ |
| **ABBV** | `2026-07-17` | `2026-07-31` (BMO) | `2026-07-31` | **14 DTE** | $254.52 | **$255.00** | $\pm 5.55\%$ |
| **GOOG** | `2026-07-09` | `2026-07-22` (AMC) | `2026-07-24` | **15 DTE** | $356.22 | **$355.00** | $\pm 7.22\%$ |
| **AVGO** | `2026-05-20` | `2026-06-03` (AMC) | `2026-06-05` | **16 DTE** | $417.51 | **$417.50** | $\pm 10.65\%$ |
| **JNJ** | `2026-07-01` | `2026-07-15` (AMC) | `2026-07-17` | **16 DTE** | $254.03 | **$255.00** | $\pm 5.26\%$ |
| **AMGN** | `2026-07-21` | `2026-08-04` (AMC) | `2026-08-07` | **17 DTE** | $366.15 | **$365.00** | $\pm 6.71\%$ |

### 1.3 Three Ways We Measure Target Hits (Intraday vs. Daily Close vs. Expiration)
Across every trade's lifecycle from entry to expiration, we check three distinct price series:
1. **Intraday (also referred to as "AI Watcher Touch" — uses `und_high` and `und_low`):** Checks whether the stock's daily high or daily low crossed the target at *any moment during market hours* (9:30 AM – 4:00 PM) between entry and expiration. Because post-earnings spikes often last only minutes after the 9:30 AM open, a human who isn't watching the screen cannot catch them—only an automated limit order or AI watcher monitoring live ticks can exit on an intraday high/low.
2. **Daily Close (`und_close` on any day $t \le T$):** Checks whether the stock closed past the breakeven price at the 4:00 PM bell on at least one session during the trade.
3. **Passive Hold to Expiration (final day `und_close` at $t = T$):** Checks whether the stock is *still* past the breakeven price at the 4:00 PM close on the day the option expires.

---

## Section 2: Terminal Breakeven Analysis Across the 31 Earnings Events (Panel A)

**Question:** *"If we look at 31 instances of earnings events, how many times are we going to make money at expiration? Gut feeling is that we will never make money."*

When buying the closest post-earnings ATM straddle on the **Eve of Earnings ($t = -1\text{d}$)** and holding to expiration ([`31_earnings_eve_breakeven_table.csv`](file:///Users/claudiui/Cornell_School/cheme_4090/Models/claudiu_experiments/results/31_earnings_eve_breakeven_table.csv)):
* **Mean Implied Straddle Breakeven Hurdle:** **$\pm 5.82\%$** (Mid) / **$\pm 6.13\%$** (Ask)
* **Mean Realized Stock Move at Expiration:** **$\pm 5.40\%$**
* **Straddle Win Rate at Expiration (Mid):** **12 / 31 (`38.7%`)** — **losing money 19 / 31 times (`61.3%`)**, with a mean return of **`-4.4%`**.
* **Straddle Win Rate at Expiration (Ask Fill):** **10 / 31 (`32.3%`)** — **losing money 21 / 31 times (`67.7%`)**.
* **Single-Leg Win Rate at Expiration:** **13 / 31 (`41.9%`)** for ATM Calls; **14 / 31 (`45.2%`)** for ATM Puts.

---

## Section 3: Holding Risk, Partial Targets (50% / 75% / 100%), and the AI Watcher Edge (Panels C & D)

**Question:** *"If we hit some price target beforehand, there is a risk of holding it and thinking about the odds of all these things happening. If he enters in trades, he won’t be able to watch them unless AI is sitting and watching."*

### 3.1 What "Hit 50% / 75% / 100% of Breakeven (Intraday)" Means
Suppose a stock is at **$100.00** ($K = \$100$) and you buy an ATM Straddle (1 Call + 1 Put) for **$8.00** total premium:
* **100% Breakeven Move = $8.00 move ($\pm 8\%$ to $108 or $92):** What you need at the final second of expiration when all time value is $0.
* **75% of Breakeven Move = $6.00 move ($\pm 6\%$ to $106 or $94):** Three-quarters of the way to the expiration breakeven.
* **50% of Breakeven Move = $4.00 move ($\pm 4\%$ to $104 or $96):** Halfway to the straddle breakeven—which is **100% of a single Call or single Put's breakeven** (since 1 leg costs half of the straddle!).
* **Why 75% of Breakeven is often already profitable before expiration:** Before expiration, the option still retains **extrinsic time/volatility value** on top of intrinsic value. Hitting 75% of the expiration breakeven distance early (while days of time value remain) is often enough for an AI watcher to close the trade for a net profit, whereas holding to expiration lets theta decay erase the remaining value.

### 3.2 Empirical Odds Across the 31 Events

| Entry Timing | Hit **50%** of Breakeven (Intraday) | Hit **75%** of Breakeven (Intraday) | Hit **100%** of Breakeven (Intraday) | Hit **100%** on a Daily Close | **Win at Expiration** (Passive Hold) | **Holding Risk:** $P(\text{Lose at Exp} \mid \text{Hit 100\% Intraday})$ |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **2 Weeks Before ($t=-10\text{d}$)** | **28/28 (100%)** | **27/28 (96.4%)** | **24/28 (85.7%)** | 20/28 (71.4%) | **16/28 (57.1%)** | **8 / 24 (`33.3%` lost)** |
| **1 Week Before ($t=-5\text{d}$)** | **31/31 (100%)** | **28/31 (90.3%)** | **19/31 (61.3%)** | 17/31 (54.8%) | **10/31 (32.3%)** | **9 / 19 (`47.4%` lost)** |
| **3 Days Before ($t=-3\text{d}$)** | **31/31 (100%)** | **27/31 (87.1%)** | **22/31 (71.0%)** | 18/31 (58.1%) | **11/31 (35.5%)** | **11 / 22 (`50.0%` lost)** |
| **Eve of Earnings ($t=-1\text{d}$)** | **31/31 (100%)** | **27/31 (87.1%)** | **25/31 (80.6%)** | 16/31 (51.6%) | **12/31 (38.7%)** | **13 / 25 (`52.0%` lost)** |
| **Day After ($t=+1\text{d}$ Closest)** | **31/31 (100%)** | **28/31 (90.3%)** | **24/31 (77.4%)** | 12/31 (38.7%) | **12/31 (38.7%)** | **12 / 24 (`50.0%` lost)** |

### 3.3 Concrete Examples of "Holding Risk" (Winners That Turned Into Losers at Expiration)
On Eve-of-Earnings entries, **25 out of 31 (`80.6%`)** cross 100% of their breakeven intraday, yet **13 of those 25 (`52.0%`) lose money if held to expiration**:
* **`GS` (2026-07-14):** Required a **4.58%** breakeven move. On Day +1, `GS` jumped **+9.26% at the close** (**+10.37% intraday**)—more than double its breakeven! By Friday expiration 3 days later, `GS` faded back to **+1.98%**, expiring as a **losing trade** for a passive holder.
* **`MU` (2026-06-24):** Required an **11.23%** move. Jumped **+15.79% on Day +1** (**+19.53% intraday**), then mean-reverted to **+7.05%** by Friday expiration.
* **`NVDA` (2026-08-26):** Required a **5.98%** move. Jumped **+8.66% on Day +1** (**+9.76% intraday**), then faded back to **+3.60%** by Friday expiration.
* **`LLY` (2026-08-05):** Required a **7.44%** move. Spiked **+10.24% intraday** after earnings, then settled at **+6.35%** at expiration (passing 75% of breakeven, and passing 100% intraday, but losing at expiration).

---

## Section 4: Pre-Earnings Volatility Evolution — Same-Contract IV vs. Rolling Front-Week IV (Panel B)

**Question:** *"How far before an earnings play is volatility amped up the most? Best time to put on the trade: 1 week or 2 weeks before? And how does the IV move over time for the specific strike/contract we are tracking?"*

### 4.1 How Panel B Is Computed Across All 31 Companies ("Event Time")
Because the 31 earnings events occur on different calendar dates between May and August 2026, we align all 31 events in **Relative Trading Days ("Event Time")**, where **`t = 0` is each event's own Earnings Eve**, `t = -5` is 1 week (5 trading days) before, `t = -10` is 2 weeks (10 trading days) before, and `t = +1` is the first post-earnings reaction day. At each relative day $t$, we average across all 31 events ([`earnings_iv_ramp_by_rel_day.csv`](file:///Users/claudiui/Cornell_School/cheme_4090/Models/claudiu_experiments/results/earnings_iv_ramp_by_rel_day.csv)).

### 4.2 Comparing the Three IV Definitions in Panel B (Pink vs. Blue vs. Orange)
1. **Orange Dotted Line — `Rolling Front-Week ATM IV (Any Expiration, DTE >= 2)`:**
   * At $t = -15\text{d}$ to $t = -6\text{d}$, the shortest-dated weekly option on the board expires **before** the earnings date. Because there is no earnings event inside its window, it sits flat at **`41.2%–41.8%`**, and only jumps at $t = -5\text{d}$ when the rolling front week lands on the earnings expiration.
2. **Pink Solid Line — `Same Option Contract IV (Fixed Strike K & Fixed Earnings Expiration T_exp)`:**
   * Locks in **one exact option symbol** (both the earnings-week expiration date $T_{\text{exp}}$ *and* the exact dollar strike $K$, e.g., the `MSFT July 31 $390` straddle) and tracks **that exact strike's IV** day-by-day as DTE shrinks toward earnings.
3. **Blue Dashed Line — `Same Earnings Exp ATM IV (Fixed Earnings Expiration T_exp, Floating ATM Strike K_t)`:**
   * Locks in that **exact same earnings expiration date $T_{\text{exp}}$**, **but** each day reads the IV of whichever strike is **currently At-The-Money ($K_t \approx S_t$)** on that day.

### 4.3 Why Pink and Blue Match *Before* Earnings, Then Split Apart *After* Earnings (`t = +1`)
* **Before Earnings (`t = -11d` to `t = 0d`):** The earnings gap hasn't happened yet, so the stock price is still near the fixed strike $K$. Thus, the Fixed Strike IV (Pink) and the Floating ATM Strike IV (Blue) lie right on top of each other (`49.3%` vs. `50.9%` at $t=-10\text{d}$, and both reach **`100.3%`** on Earnings Eve).
* **On Day +1 After Earnings (`t = +1d`):** Overnight, the stock gaps by $\pm 6\%$ to $\pm 19\%$!
  * Take `MSFT` as an example: on Earnings Eve ($t=0$), `MSFT` was at **$391** (fixed strike **$390**). On Day +1, `MSFT` gapped up **+15.5%** to **$451.55**!
  * The **Pink line (Fixed Strike)** is still reading the old **$390 strike**, which is now **$61.55 deep ITM/OTM out on the steep wings of the volatility smile**, where IV is much higher (`62.3%` mean) due to smile curvature.
  * The **Blue line (Floating Strike)** updates to the **new `$452.50` ATM strike** where the stock is now trading, capturing the true ATM volatility crush down to **`47.6%`** on Day +1 and **`25%–31%`** over the next few days.

| Relative Trading Day | **Same Option Contract IV** (Pink: Fixed Strike & Exp) | **Same Earnings Exp ATM IV** (Blue: Floating Strike) | **Same Contract Straddle Breakeven (%)** | **Rolling Front-Week IV** (Orange: Any Exp) | What Is Happening |
| :--- | :---: | :---: | :---: | :---: | :--- |
| **$t = -10\text{d}$ (2 Wks Prior)** | **49.33%** | **50.90%** | **8.47%** | 41.79% | Earnings-week option already prices the event (~+9 pp over calm front-week) |
| **$t = -8\text{d}$** | **52.21%** | **52.63%** | **8.21%** | 41.41% | Smooth daily IV climb as DTE shrinks from 16d $\to$ 14d |
| **$t = -6\text{d}$** | **55.59%** | **55.64%** | **7.63%** | 41.39% | Continues climbing while non-earnings front-week stays flat at 41.4% |
| **$t = -5\text{d}$ (1 Wk Prior)** | **59.19%** | **58.42%** | **7.46%** | 44.63% | Up **+9.9 vol points** on the exact same contract since $t=-10\text{d}$ |
| **$t = -3\text{d}$ (3 Days Prior)** | **63.27%** | **63.13%** | **6.80%** | 51.49% | Non-linear $1/\sqrt{\tau}$ acceleration begins |
| **$t = -2\text{d}$ (2 Days Prior)** | **73.06%** | **72.45%** | **6.50%** | 71.37% | **+9.8 pp single-day jump** on the exact same contract |
| **$t = -1\text{d}$ (1 Day Prior)** | **81.87%** | **81.93%** | **6.27%** | 80.60% | **+8.8 pp single-day jump** |
| **$t = 0\text{d}$ (Eve of Earnings)** | **100.27%** | **100.27%** | **5.82%** | 87.84% | **Peak IV (+18.4 pp final-day surge; Median: 90.6%)** |
| **$t = +1\text{d}$ (Day After)** | **62.30%** *(OTM/ITM wing)* | **47.62%** *(New ATM)* | **2.41%** | 41.87% | **Overnight IV Crush (-52.7 pp drop on ATM)** |
| **$t = +3\text{d}$ (3 Days After)** | **38.75%** | **31.36%** | **1.38%** | 41.14% | Post-earnings relaxation completes (`~31%` calm IV) |

### 4.4 The Key Theoretical Insight: Why Does the Same Contract's IV Double (`49.3%` $\to$ `100.3%`) While Its Dollar Breakeven Shrinks (`8.47%` $\to$ `5.82%`)?
Under the **Event-Variance Decomposition** model ($\sigma_{\text{total}}^2(\tau) = \sigma_{\text{base}}^2 + \frac{\sigma_{\text{event}}^2}{\tau}$):
* An ATM straddle's dollar price (and % breakeven) is proportional to **total integrated volatility**:
  $$\text{Straddle Price %} \approx 0.8 \cdot \sigma_{\text{total}}(\tau)\sqrt{\tau} = 0.8 \sqrt{\sigma_{\text{base}}^2 \tau + \sigma_{\text{event}}^2}$$
* As time to expiration $\tau$ shrinks from 16 days ($t=-10\text{d}$) down to 2.4 days ($t=0\text{d}$):
  1. Dividing the fixed earnings jump variance $\sigma_{\text{event}}^2$ by a smaller and smaller $\tau$ forces **annualized IV ($\sigma_{\text{total}}(\tau)$) to double** from `49.3%` to `100.3%`.
  2. At the same time, the baseline daily variance ($\sigma_{\text{base}}^2 \tau$) decays away via **theta**, so the option's **dollar price / breakeven hurdle actually shrinks from `8.47%` down to `5.82%`** unless the stock price itself moves!
* **Why `2 Weeks Before (t=-10d)` Wins `57.1%` vs. `1 Week Before (t=-5d)` Winning Only `32.3%`:**
  * Entering **2 weeks before ($t=-10\text{d}$)** captures a strong **2-week pre-earnings stock trend** on top of the earnings jump, clearing the `8.64%` breakeven **16 / 28 times (`57.1%`)** at expiration (**24 / 28 = `85.7%` intraday**).
  * Entering **1 week before ($t=-5\text{d}$)** is the worst of both worlds (**10 / 31 = `32.3%` win rate**, **`-21.4%` mean return**): you pay for 5 days of pre-earnings theta (`7.20%` breakeven vs. `5.82%` on Eve), while stocks mostly pin sideways during the final 5 days before the announcement.

---

## Section 5: Directional Asymmetry (Up vs. Down Moves) & Isolated Call vs. Put Performance

**Question:** *"For the moves that did happen, how many of those were up or down? If most of the movement in magnitude was to one side, how do Call vs. Put options perform separately?"*

### 5.1 Up vs. Down Split on the Earnings Event (Eve Entry $\to$ Expiration)
* **Direction Count Is Nearly 50/50:** **15 Up Moves (`48.4%`)** vs. **16 Down Moves (`51.6%`)** on both Day +1 and Expiration.
* **Magnitude Skews to the DOWNSIDE on the Earnings Reaction:**
  * **15 Up Moves:** Mean = **`+5.34%`** on Day +1 (`+5.15%` at Exp) | **Median = `+4.16%`** on Day +1 (`+3.71%` at Exp) | Max = `+18.85%` (`MSFT`).
  * **16 Down Moves:** Mean = **`-5.88%`** on Day +1 (`-5.76%` at Exp) | **Median = `-6.72%`** on Day +1 (`-5.98%` at Exp) | Min = `-12.47%` (`AVGO`).
* **Among the 12 Straddle Winners at Expiration (Eve Entry), 7 Won on the DOWNSIDE vs. 5 on the UPSIDE:**
  * **7 Downside Straddle Winners (`58.3%`):** `AVGO` (-12.47%), `WMT 08-20` (-9.35%), `AMD` (-8.39%), `WMT 05-21` (-8.15%), `UPS` (-7.69%), `AAPL` (-7.31%), `GOOG` (-6.67%).
  * **5 Upside Straddle Winners (`41.7%`):** `MSFT` (+18.85%), `TGT 08-19` (+8.51%), `PFE` (+6.85%), `AMGN` (+5.27%), `JNJ` (+2.44%).

### 5.2 Isolated Call vs. Put Backtest Across Entry Windows ("Buy the Rumor, Sell the News")

| Entry Timing | Stock Move Direction (Entry $\to$ Exp) | **ATM Call** Win Rate (Exp) | **ATM Call** Intraday Touch | **Mean Call Return** (Exp) | **ATM Put** Win Rate (Exp) | **ATM Put** Intraday Touch | **Mean Put Return** (Exp) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **3 Weeks Before ($t=-15\text{d}$)** | **17 Up / 11 Down** | **12/28 (42.9%)** | **78.6%** | **+39.5%** | 7/28 (25.0%) | 42.9% | -50.1% |
| **2 Weeks Before ($t=-10\text{d}$)** | **17 Up / 11 Down** | **10/28 (35.7%)** | **75.0%** | **+9.3%** | 9/28 (32.1%) | 53.6% | -17.0% |
| **2 Wks Prior $\to$ Run +5d Post** | **18 Up / 10 Down** | **11/28 (39.3%)** | **71.4%** | **+17.1%** | 5/28 (17.9%) | 60.7% | -58.3% |
| **1 Week Before ($t=-5\text{d}$)** | 15 Up / 16 Down | 7/31 (22.6%) | 61.3% | -34.2% | **10/31 (32.3%)** | **74.2%** | -7.5% |
| **3 Days Before ($t=-3\text{d}$)** | 14 Up / 17 Down | 8/31 (25.8%) | 58.1% | -22.2% | **12/31 (38.7%)** | **64.5%** | **+8.2%** |
| **Eve of Earnings ($t=-1\text{d}$)** | 15 Up / 16 Down | 13/31 (41.9%) | 48.4% | -4.4% | **14/31 (45.2%)** | **61.3%** | -2.3% |
| **Day After ($t=+1\text{d}$ Closest)** | 18 Up / 13 Down | 8/31 (25.8%) | 58.1% | -15.6% | **9/31 (29.0%)** | **64.5%** | -2.4% |

1. **2–3 Weeks Before Earnings ($t = -15\text{d}$ to $-10\text{d}$): CALLS Massively Outperform PUTS.** Because stocks rally in anticipation of earnings (`17 Up vs. 11 Down`), buying standalone ATM Calls 2–3 weeks early produces a **positive average return even when held to expiration (`+9.3%` at 2 weeks out, `+39.5%` at 3 weeks out)** and touches breakeven intraday **75.0%–78.6% of the time**, whereas Puts lose `-17.0%` to `-58.3%`.
2. **1–3 Days Before Earnings ($t = -3\text{d}$ to $-1\text{d}$): PUTS Outperform CALLS.** Once the pre-earnings rally has already occurred, the announcement reaction itself has larger downside sell-offs (`-6.72%` median down move vs. `+4.16%` median up move). Buying ATM Puts 3 days before earnings yields **`+8.2%`** mean return (vs. `-22.2%` on Calls), and on Earnings Eve Puts win **14/31 (`45.2%`)** at expiration (`61.3%` intraday touch) vs. Calls at **13/31 (`41.9%`)**.

---

## Section 6: Running 5 Days After Earnings (`+5d`) vs. Buying Closest Options the Day After (`t = +1d`)

**Question:** *"When’s the optimum time to put on the trade, and have them run 5 days after the earnings, or should you buy the closest options the day after?"*

| Strategy / Horizon Playbook | Mean Breakeven Hurdle (%) | Mean Realized Stock Move (%) | Wins at Expiration (Mid) | Intraday Touch Rate (100% BE) | Mean Straddle Return at Exp |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **1 Week Before $\to$ Run +5d Post-Earnings** | 8.50% | 6.34% | **8 / 31 (25.8%)** | 20 / 31 (64.5%) | -17.9% |
| **2 Weeks Before $\to$ Run +5d Post-Earnings** | 10.39% | 7.22% | **9 / 28 (32.1%)** | 22 / 28 (78.6%) | -19.7% |
| **Eve ($t=-1\text{d}$) $\to$ Run +5d Post-Earnings** | 7.30% | 6.43% | **12 / 31 (38.7%)** | 23 / 31 (74.2%) | -3.1% |
| **Eve ($t=-1\text{d}$) $\to$ Closest Expiration** | 5.82% | 5.40% | **12 / 31 (38.7%)** | **25 / 31 (80.6%)** | -4.4% |
| **Day After ($t=+1\text{d}$) $\to$ Closest Options** | **2.99%** | **2.67%** | **12 / 31 (38.7%)** | **24 / 31 (77.4%)** | -11.9% |

1. **Buying Extra Post-Earnings Time (`Run +5d Post`) Before Earnings Hurts Win Rates:** Requiring the option to run at least 5 trading days after earnings adds extra time value to the premium, inflating the breakeven hurdle from `5.82%` up to `7.30%–10.39%`. Because most of the move happens overnight on Day +1 (and often mean-reverts over the next 5 days), the 1-week-prior `+5d` win rate drops to **`25.8%` (8/31)**.
2. **What Actually Happens on the "Day After Earnings (`t = +1d Closest`)" Trade:**
   * **Does post-earnings drift after Day +1 beat the *pre-earnings* (`5.82%`) breakeven?** **No**—only **4 / 31 times (`12.9%`)** at expiration and **9 / 31 (`29.0%`)** intraday. Almost the entire move occurs in the overnight earnings gap itself.
   * **Why does the Day +1 straddle touch its *own* breakeven `24 / 31 (77.4%)` intraday and win `12 / 31 (38.7%)` at expiration?** Because for 13 of the 31 events (Wednesday AMC / Thursday BMO reporters), Day +1 is a **Thursday**, so the "closest option" expires **the very next day (Friday = `1 DTE`)**, and IV has already crushed from `100.3%` down to `47.6%`. That shrinks the new straddle's breakeven hurdle down to just **`1.3% to 2.99%`**—small enough that normal Friday intraday noise brushes past the strike + premium (`77.4%` intraday), even though holding to Friday's close still **loses 19 / 31 times (`-11.9%` average return)**.

---

## Section 7: 5-Point Walkthrough Flow for Meeting with Prof. Varner

1. **Start with Panel A (Confirming His Gut Feeling):** Show that buying straddles on the eve of earnings and holding to expiration loses **61.3% of the time at mid (`12/31` wins)** and **67.7% at the ask (`10/31` wins)** because the market prices an average **5.82%** breakeven hurdle while stocks average **5.40%** at expiration.
2. **Move to Panel D & C (Why We Lose: "Holding Risk" vs. AI Watcher):** Point out that the stock *does* cross 100% of its breakeven intraday in **25 / 31 events (`80.6%`)** (and hits 75% of breakeven in **27 / 31 = `87.1%`**), but **52% of those winners (`13/25`) mean-revert into losers by expiration** (cite `GS` jumping +9.3% on Day +1 vs. +4.6% breakeven, then fading to +2.0% by Friday). Without an AI watcher sitting on the screen to close intraday spikes, a human holding to expiration gives back over half of the winning trades.
3. **Show Panel B (Same-Contract IV Evolution & Event-Variance Physics):** Explain why tracking the **exact same earnings-week contract** (Pink & Blue curves) is superior to rolling front-week IV (Orange curve). Highlight the paradox: as DTE shrinks from 16 days to 2 days, the exact same option's **IV doubles from `49.3%` to `100.3%`**, yet its **dollar breakeven % shrinks from `8.47%` to `5.82%`** because baseline theta decay ($\sigma_{\text{base}}^2 \tau$) outweighs the $1/\sqrt{\tau}$ annualization of the event variance.
4. **Present the Entry Timing & Call vs. Put Asymmetry ("Buy the Rumor, Sell the News"):** Show that **2 Weeks Before ($t=-10\text{d}$)** is the only >50% winner (**`57.1%` win rate**), driven by pre-earnings bullish stock drift where **isolated ATM Calls average `+9.3%` to `+39.5%`**, whereas **1–3 Days Before** flips in favor of **ATM Puts** because downside earnings reactions are steeper (`-6.72%` median down move vs. `+4.16%` median up move).
5. **Conclude with Post-Earnings Horizon (`+5d` vs. Day +1):** Explain that buying extra post-earnings time (`+5d`) inflates the breakeven hurdle and lowers win rates (`25.8%–38.7%`), while waiting until **Day +1 after earnings** only touches breakeven intraday because 1-DTE post-crush options have a tiny `~1.5%–2.99%` hurdle, not because stocks continue trending 6% after the gap (only `4/31` clear the pre-earnings hurdle after Day +1).
