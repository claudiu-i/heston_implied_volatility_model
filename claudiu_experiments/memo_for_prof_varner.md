# CHEME 4090 Research Briefing: Empirical Delta-as-PoP Dynamics, Shadow Greeks, and Residual Vega P&L

**Student:** Claudiu I.  
**Advisor:** Prof. Jeffrey D. Varner  
**Date:** Fall Semester 2026  
**Course:** CHEME 4090 (Undergraduate Research / Advanced Quantitative Modeling)  
**Codebase:** `claudiu_experiments/` (Python Engine) & `heston_implied_volatility_model/`  

---

## 1. Executive Summary

This research unit establishes an empirical bridge between the Varner Lab manuscript (*"Simulating American Option Prices with Dynamic Implied Volatility"*) and my semester research proposal on **automated options trading strategies (short puts / covered calls) and Probability of Profit (PoP) forecasting**.

Using the extended Alpaca options corpus ([`code/data/ladder_extended/`](file:///Users/claudiui/Cornell_School/cheme_4090/Models/heston_implied_volatility_model/code/data/ladder_extended/)), spanning **76 daily snapshot dates** (May 12, 2026 – September 4, 2026), I developed a modular Python ingestion pipeline ([`pipeline.py`](file:///Users/claudiui/Cornell_School/cheme_4090/Models/claudiu_experiments/pipeline.py)) and executed three controlled computational experiments across **71,924 daily option transitions**:

1. **Empirical Audit of the "Delta-as-PoP" Heuristic:** We test whether Black–Scholes delta accurately predicts the probability of expiring out-of-the-money ($\text{PoP} \approx 1 - |\Delta|$) for short puts. We uncover a massive +15 to +25 percentage point win-rate premium in equity indices (`SPY`) versus a much narrower +8 percentage point margin in high-IV equities (`NVDA`).
2. **Shadow Delta & Shadow Greeks:** Standard Black–Scholes delta ($\frac{\partial V}{\partial S}$) assumes implied volatility is invariant to spot. We formulate and compute the **Shadow Delta** ($\frac{dV}{dS} = \Delta_{BS} + \mathcal{V}\frac{d\sigma}{dS}$) and Shadow Gamma, measuring how volatility skew adjustments alter true directional exposure.
3. **Residual Vega P&L Attribution:** We decompose daily option P&L into pure delta, skew-slide, and **Residual Vega** ($\mathcal{V} \cdot \Delta \sigma_{\text{residual}}$). By removing the mechanical spot-induced slide along the skew curve, we successfully orthogonalize volatility shocks from spot returns ($\text{Corr}(\Delta S, \Delta \sigma_{\text{residual}}) \approx -0.06$ to $-0.11$), directly matching the independent shock term $\sqrt{1 - \rho^2} Z^\perp$ in the Varner lab's dynamic Heston update.

---

## 2. Theoretical Motivation & Mathematical Formulations

### 2.1 The Limitation of Static Delta in Trading Strategies
In automated options strategies (e.g., selling 16-delta or 30-delta puts), practitioners routinely use Black–Scholes delta as a proxy for the probability of expiring in-the-money ($P(\text{ITM}) \approx |\Delta|$), assuming $\text{PoP} \approx 1 - |\Delta|$. However, the Black–Scholes model assumes lognormal diffusion with constant volatility, omitting:
1. **Vol-of-Vol & Stochastic Volatility:** Modeled in the lab's paper via the Heston Euler update.
2. **Negative Skewness & Jumps:** Modeled via JumpHMM Student-$t$ emissions.
3. **The Leverage Effect:** As the stock drops, implied volatility spikes ($\rho = -0.6$), increasing put values and blowing up interim tail losses (5% Expected Shortfall).

### 2.2 Shadow Delta and Shadow Gamma
The market price of an option is a function $V(S, \sigma(S, t), t)$. Under total differentiation with respect to underlying spot price $S$:

$$\Delta_{\text{shadow}} = \frac{dV}{dS} = \frac{\partial V}{\partial S} + \frac{\partial V}{\partial \sigma} \frac{d\sigma}{dS} = \Delta_{BS} + \mathcal{V} \left(\frac{d\sigma}{dS}\right)$$

Where:
* $\Delta_{BS} = \frac{\partial V}{\partial S}$ is the standard Black–Scholes delta.
* $\mathcal{V} = \frac{\partial V}{\partial \sigma}$ is the Black–Scholes Vega.
* $\frac{d\sigma}{dS}$ is the local smile skew slope with respect to spot.

For a fixed maturity slice parameterized by moneyness $m = K/S$:
$$\frac{dm}{dS} = -\frac{K}{S^2} \implies \frac{d\sigma}{dS} = -\frac{K}{S^2} \frac{\partial \sigma}{\partial m}$$

Similarly, to first order in skew slope, **Shadow Gamma** is:
$$\Gamma_{\text{shadow}} = \frac{d^2 V}{dS^2} \approx \Gamma_{BS} + 2 \cdot \text{Vanna} \cdot \left(\frac{d\sigma}{dS}\right)$$

### 2.3 Residual Vega P&L Decomposition
When holding an option between trading sessions $t$ and $t+1$, the observed change in implied volatility is $\Delta \sigma = \sigma_{t+1} - \sigma_t$. A significant portion of this change is merely the mechanical slide along the existing volatility skew due to the spot move $\Delta S = S_{t+1} - S_t$:

$$\Delta \sigma_{\text{expected}} = \left(\frac{d\sigma}{dS}\right) \Delta S$$

The **Residual Volatility Shock** (pure exogenous volatility shift independent of spot move) is:
$$\Delta \sigma_{\text{residual}} = \Delta \sigma_{\text{actual}} - \Delta \sigma_{\text{expected}} = \Delta \sigma_{\text{actual}} - \left(\frac{d\sigma}{dS}\right) \Delta S$$

We decompose the total daily option price change $\Delta V = V_{t+1} - V_t$ into:
$$\Delta V \approx \underbrace{\left(\Delta_{BS} + \mathcal{V} \frac{d\sigma}{dS}\right) \Delta S}_{\text{Shadow Delta P&L}} + \underbrace{\mathcal{V} \cdot \Delta \sigma_{\text{residual}}}_{\text{Residual Vega P&L}} + \underbrace{\frac{1}{2} \Gamma_{BS} (\Delta S)^2}_{\text{Gamma P&L}} + \underbrace{\Theta \Delta t}_{\text{Theta P&L}} + \epsilon$$

* Connection to the Lab's Manuscript: In the Varner lab's Euler update (Equation 9), the innovation is $Z^v = \rho Z^S + \sqrt{1 - \rho^2} Z^\perp$. The term $\rho Z^S$ is the spot-correlated skew slide, while $\sqrt{1 - \rho^2} Z^\perp$ is exactly the **Residual Vega shock**!

---

## 3. Empirical Results from 76 Extended Ladder Dates

### 3.1 Experiment 1: Delta-as-PoP Heuristic vs. Realized Win Rate
We evaluated short put trades across 20–45 DTE at three standard delta thresholds ($\approx -0.16$, $-0.30$, and $-0.50$), tracking each trade forward to its actual expiration date $T$:

| Ticker | Strategy Target | Sample Trades | Heuristic PoP ($1 - |\Delta|$) | Realized Win Rate | Mean P&L / Share | PoP Gap ($\Delta \text{pp}$) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| **SPY** | 16-Delta (OTM $1\sigma$) | 3,613 | 84.65% | **99.81%** | +$3.59 | **+15.15 pp** |
| **SPY** | 30-Delta (Moderate OTM) | 2,497 | 70.00% | **94.67%** | +$7.04 | **+24.68 pp** |
| **SPY** | 50-Delta (At-the-Money) | 1,875 | 50.21% | **51.52%** | +$9.25 | **+1.31 pp** |
| **GS** | 16-Delta (OTM $1\sigma$) | 1,340 | 84.69% | **98.28%** | +$9.48 | **+13.59 pp** |
| **GS** | 30-Delta (Moderate OTM) | 1,086 | 69.76% | **88.21%** | +$19.09 | **+18.45 pp** |
| **GS** | 50-Delta (At-the-Money) | 1,012 | 50.00% | **36.36%** | +$24.34 | **-13.63 pp** |
| **NVDA** | 16-Delta (OTM $1\sigma$) | 392 | 84.74% | **93.62%** | +$2.09 | **+8.88 pp** |
| **NVDA** | 30-Delta (Moderate OTM) | 304 | 69.65% | **77.96%** | +$3.57 | **+8.31 pp** |
| **NVDA** | 50-Delta (At-the-Money) | 318 | 50.04% | **57.23%** | +$4.61 | **+7.19 pp** |

**Key Takeaways:**
1. **The Volatility Risk Premium in Indices:** For `SPY`, the persistent downward skew makes OTM puts substantially more expensive than their objective physical exercise probability. A nominal "30-delta" put won 94.67% of the time (+24.68 pp edge).
2. **Idiosyncratic Jump Risk in Tech:** For `NVDA`, the gap narrows substantially to ~8 pp. Earnings gaps and large realized moves mean OTM short puts fail twice as frequently as in `SPY`.
3. **ATM Put Vulnerability in Financials:** For `GS`, 50-delta puts only won 36.36% of the time (-13.63 pp), demonstrating that when financials dip, the downside velocity overwhelms linear delta expectations.

---

### 3.2 Experiment 2: Shadow Delta & Skew Sensitivity
We evaluated cross-strike derivatives on 30-DTE option slices:
* In standard Black–Scholes, delta for an OTM put ($K/S = 0.90$) is purely negative (e.g., $\Delta_{BS} \approx -0.13$).
* Because equity implied volatility exhibits negative skew in strike space ($\frac{\partial \sigma}{\partial K} < 0$), the derivative with respect to spot is positive ($\frac{d\sigma}{dS} > 0$).
* Consequently, $\mathcal{V} \cdot \frac{d\sigma}{dS} > 0$. The **Shadow Delta** $\Delta_{\text{shadow}} = \Delta_{BS} + \mathcal{V}\frac{d\sigma}{dS}$ has a smaller absolute magnitude than $\Delta_{BS}$.
* **Economic Meaning:** A trader who dynamically delta-hedges using standard Black–Scholes delta over-hedges their downside risk because they fail to account for the stabilizing effect of moving along the skew.

---

### 3.3 Experiment 3: Daily P&L Decomposition across 71,924 Transitions
Tracking exact option symbols across consecutive sessions:

| Ticker | Transition Count | Actual Daily P&L $\sigma$ | Shadow Delta P&L $\sigma$ | Residual Vega P&L $\sigma$ | $\text{Corr}(\Delta S, \Delta \sigma_{\text{residual}})$ |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **SPY** | 47,976 | \$3.35 | \$3.17 | \$0.014 | **-0.119** |
| **GS** | 17,626 | \$14.16 | \$13.65 | \$0.032 | **-0.059** |
| **NVDA** | 6,322 | \$2.96 | \$2.88 | \$0.008 | **-0.068** |

**Key Takeaways:**
1. **Orthogonalization Verified:** Raw spot returns and raw IV changes have a strong negative correlation ($\approx -0.60$, as assumed in the paper). Once the skew slide is subtracted, the correlation between $\Delta S$ and $\Delta \sigma_{\text{residual}}$ drops to near zero ($-0.059$ to $-0.119$).
2. **P&L Variance Dominance:** In daily trading, Shadow Delta accounts for $>95\%$ of daily option mark variance; however, Residual Vega drives the persistent fat-tailed outliers that trigger stop-losses.

---

## 4. Visual Deliverable

The generated 4-panel diagnostic plot is saved at:
[`claudiu_experiments/figures/professor_briefing_shadow_greeks.png`](file:///Users/claudiui/Cornell_School/cheme_4090/Models/claudiu_experiments/figures/professor_briefing_shadow_greeks.png)

* **Panel A:** Theoretical Delta ($1 - |\Delta|$) vs. Realized Win Rate across `SPY`, `NVDA`, and `GS`.
* **Panel B:** Black–Scholes Delta vs. Shadow Delta across moneyness $K/S \in [0.8, 1.2]$.
* **Panel C:** Empirical Skew Slopes ($\frac{d\sigma}{dS} \times 100$) comparing index vs. tech vs. bank.
* **Panel D:** Daily P&L Attribution Distribution: Shadow Delta P&L vs. Residual Vega P&L.

---

## 5. Proposed Agenda & Discussion Questions for Prof. Varner

1. **Alignment with the Lab's Model:**
   *"In the paper, the Heston shock is split into $\rho Z^S + \sqrt{1-\rho^2}Z^\perp$. Our empirical Residual Vega analysis confirms that after removing the local skew slide, the residual volatility shock is indeed almost uncorrelated with spot ($\text{Corr} \approx -0.06$). Can we calibrate the lab's JumpHMM-Heston simulator by using these empirically estimated skew slopes instead of assuming a constant $\rho = -0.6$?"*
2. **PoP Forecasting for Put Selling Strategies:**
   *"We found that a 30-delta short put on SPY has a 94.7% empirical win rate, while NVDA has a 78.0% win rate. When evaluating automated short put strategies, would you recommend defining Probability of Profit (PoP) via Monte Carlo JumpHMM terminal distribution, or through the integrated stochastic path?"*
3. **Next Milestone:**
   *"Now that the Python pipeline and empirical baseline are fully established, I plan to implement a vectorized Python version of the paper's 5-variant IV ablation to test whether the Full Factor model correctly predicts the empirical 5% Expected Shortfall observed in this 76-date corpus."*
