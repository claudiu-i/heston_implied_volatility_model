# CHEME 4090: Covered Strangle, Cash-Secured Wheel & Active Defensive Rolling Study
**Full-Year 2026 Backtest ($N = 153$ Verified Corporate Earnings Events Across 39 Companies, Through Dec 4, 2026)**  
*Cornell University — Department of Chemical and Biomolecular Engineering*  
*Author:* Claudiu I. | *Advisor:* Prof. Jeffrey D. Varner  
*Updated:* December 4, 2026  

---

## 1. Executive Summary & Core Research Questions

Following Prof. Jeffrey D. Varner's guidance on post-earnings management and portfolio risk architecture, this investigation expands the study through **December 4, 2026** ($N = 153$ verified corporate earnings events across all **39 companies**, including full-year 2026 events for `DIS`, `CSCO`, `HD`, December Q3 FY27 earnings for `CRM`, and full 30-day post-earnings resolution bars for the late-October and November waves):

1. **Active Put-Side Defense vs. Hard Close ($N = 37$ Downside Put Breaches where $S_{\text{reaction}} < K_{\text{put}}$):**
   - **Wheel Assignment & Covered Call Ramp (Policy 5) surged to #1 in total dollar performance (`-$6,002.79` vs. `-$18,708.60` for Hard Close — cutting cumulative defense losses by `67.9%`!)** once the late-Oct/Nov earnings wave (`PLTR`, `NVDA`, `QCOM`, `GOOG`) completed its post-earnings mean reversion through Dec 4.
   - **Recenter Strangle (Policy 4)** holds the **#1 Final Win Rate (`51.4%`)**, tied #1 recovery rate (`18.9%`), and #2 total dollar PnL (**`-$9,054.71`**, cutting Hard Close losses by **`51.6%`**).
   - **Calendar Roll Out +30d (Policy 2)** also decisively beat Hard Close (**`-$13,485.95`** vs. **`-$18,708.60`**, `45.9%` win rate vs. `37.8%`).
   - **Hard Close on Reaction Day (Policy 1)** remains one of the worst choices (`-$18,708.60` total, `-$505.64` mean/trade, `0.0%` recovery rate), locking in panic losses at peak post-earnings dislocation.




## 2. Active Put-Side Defense Comparison ($N = 37$ Challenged Downside Events)

Across the 153 events through Dec 4, 2026, **37 events** suffered a downside reaction below the short put strike ($S_{\text{reaction}} < K_{\text{put}}$):

| Defensive Policy ($N = 37$ Downside Breaches) | Challenged Win Rate (%) | Recovery Rate (%) | Mean Net PnL ($) | Total PnL ($) | Max Single Loss ($) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **1. Hard Close on Reaction Day (Stop Loss)** | 37.8% | 0.0% (Realized) | -$505.64 | -$18,708.60 | -$3,958.34 |
| **2. Calendar Roll Out (+30d, Same Strike $K_{\text{put}}$)** | 45.9% | 16.2% | -$364.49 | -$13,485.95 | -$7,121.53 |
| **3. Roll Down & Out (+30d, Recenter Put to $0.75\sigma$)** | 37.8% | 5.4% | -$545.45 | -$20,181.67 | -$5,414.85 |
| **4. Recenter Strangle (+30d Put Down + Call Down Closer) ★** | **51.4%** | **18.9%** | -$244.72 | **-$9,054.71** | -$4,897.80 |
| **5. Wheel Assignment & CC Ramp (Take Shares $\to$ Sell CC) ★** | 48.6% | **18.9%** | **-$162.24** | **-$6,002.79** | -$6,795.03 |

*(Saved in [`roll_vs_recenter_defensive_policies_summary.csv`](file:///Users/claudiui/Cornell_School/cheme_4090/Models/claudiu_experiments/results/roll_vs_recenter_defensive_policies_summary.csv) and [`roll_vs_recenter_defensive_events_detail.csv`](file:///Users/claudiui/Cornell_School/cheme_4090/Models/claudiu_experiments/results/roll_vs_recenter_defensive_events_detail.csv).)*

### Key Late-Q4 Recovery Case Studies (Updated Through Dec 4, 2026)

| Ticker | Reaction Date | Entry $\to$ Reaction $\to$ +30d/Dec 4 | Short Put ($K_p$) | Policy 1: Hard Close | Policy 2: Calendar Roll | Policy 4: Recenter Strangle | Policy 5: Wheel + CC |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`NVDA`** | 2026-11-20 | `$162.85` $\to$ `$125.53` $\to$ `$139.71` | `$147.50` | `-$1,817.43` | `-$335.94` | `-$1,613.36` | **`-$19.83`** |
| **`PLTR`** | 2026-11-03 | `$198.73` $\to$ `$175.40` $\to$ `$181.77` | `$180.00` | `+$157.80` | `+$1,357.72` | `+$1,005.33` | **`+$1,616.17`** |
| **`QCOM`** | 2026-11-05 | `$185.41` $\to$ `$156.75` $\to$ `$167.73` | `$175.00` | `-$1,518.63` | `-$445.83` | `-$1,344.03` | **`-$159.07`** |
| **`GOOG`** | 2026-10-29 | `$320.76` $\to$ `$282.32` $\to$ `$291.78` | `$310.00` | `-$2,545.32` | `-$1,785.27` | `-$2,221.87` | **`-$1,415.66`** |
| **`CSCO`** | 2026-02-12 | `$82.36` $\to$ `$75.00` $\to$ `$78.90` | `$79.00` | `-$302.47` | **`+$122.02`** | `-$236.29` | `+$114.45` |

---

## 4. Visual Evidence: 4-Panel Analysis Figures

### Figure 1: Covered Strangle & Wheel Strategy Comparison ($N = 153$)
![Covered Strangle & Wheel Strategy Comparison](/Users/claudiui/Cornell_School/cheme_4090/Models/claudiu_experiments/figures/covered_strangle_and_wheel_study.png)

### Figure 2: Active Put-Side Defense ($N = 37$ Challenged Events)
![Active Put-Side Defense Comparison](/Users/claudiui/Cornell_School/cheme_4090/Models/claudiu_experiments/figures/roll_vs_recenter_vs_close_study.png)
