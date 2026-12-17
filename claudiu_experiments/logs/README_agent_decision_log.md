# CHEME 4090 — Alpaca MCP v2 Autonomous Agent Trade Decision & P&L Logs

**Last Updated:** `2026-11-25 13:19:31 UTC`  
**Account:** Alpaca Paper Trading (`PA3Q6XXRA`, Level 3 Options)  
**Strategy Family:** Sector-Optimal 4-Leg Iron Condors & Iron Butterflies (No Market-Making, No Delta-Hedging)  

## Individual Trade Decision & P&L Logs

| Ticker | Sector | Earnings Catalyst | Structure ($k_{\text{strike}}^*, \Delta k_{\text{wing}}^*$) | Short Strikes | Wings | Entry Net Credit | Current Mark (Mid / Ask) | Unrealized / Realized P&L (Mid / Ask) | Agent Decision | Detailed Log File |
| :--- | :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **`DIS`** | Media/Tech (NFLX Peer) | `2026-11-12 (This Wk)` | Iron Condor (k=0.50σ, +1.00σ Wings) | `$113.0P / $123.0C` | `$103.0P / $132.0C` | **`$2.60`** (`$260`) | `$2.60` / `$2.60` | **`$+0`** (Mid) / `$+0` (Ask) | `CLOSED_TAKE_PROFIT` | [DIS_2026-11-20_agent_trade_log.md](./DIS_2026-11-20_agent_trade_log.md) |
| **`CSCO`** | Tech Networking (Peer) | `2026-11-12 (This Wk)` | Iron Condor (k=0.50σ, +1.00σ Wings) | `$92.0P / $104.0C` | `$80.0P / $117.0C` | **`$3.14`** (`$314`) | `$3.14` / `$3.14` | **`$+0`** (Mid) / `$+0` (Ask) | `CLOSED_TAKE_PROFIT` | [CSCO_2026-11-20_agent_trade_log.md](./CSCO_2026-11-20_agent_trade_log.md) |
| **`HD`** | Consumer/Retail (WMT/TGT Peer) | `2026-11-17 (Next Wk)` | Iron Condor (k=0.75σ, +0.75σ Wings) | `$332.5P / $370.0C` | `$312.5P / $390.0C` | **`$5.20`** (`$520`) | `$5.20` / `$5.20` | **`$+0`** (Mid) / `$+0` (Ask) | `CLOSED_TAKE_PROFIT` | [HD_2026-11-20_agent_trade_log.md](./HD_2026-11-20_agent_trade_log.md) |
| **`TGT`** | Consumer/Retail | `2026-11-18 (Next Wk)` | Iron Condor (k=0.75σ, +0.75σ Wings) | `$150.0P / $180.0C` | `$135.0P / $195.0C` | **`$3.60`** (`$360`) | `$3.60` / `$3.60` | **`$+0`** (Mid) / `$+0` (Ask) | `CLOSED_TAKE_PROFIT` | [TGT_2026-11-20_agent_trade_log.md](./TGT_2026-11-20_agent_trade_log.md) |
| **`NVDA`** | Tech / Semiconductors | `2026-11-19 (Next Wk)` | Iron Condor (k=0.75σ, +1.00σ Wings) | `$160.0P / $195.0C` | `$135.0P / $220.0C` | **`$5.67`** (`$567`) | `$5.67` / `$5.67` | **`$+0`** (Mid) / `$+0` (Ask) | `CLOSED_STOP_LOSS_CREDIT_MULTIPLE` | [NVDA_2026-11-20_agent_trade_log.md](./NVDA_2026-11-20_agent_trade_log.md) |
| **`WMT`** | Consumer/Retail | `2026-11-19 (Next Wk)` | Iron Condor (k=0.75σ, +0.75σ Wings) | `$117.0P / $132.0C` | `$109.0P / $140.0C` | **`$1.97`** (`$197`) | `$1.97` / `$1.97` | **`$+0`** (Mid) / `$+0` (Ask) | `CLOSED_TAKE_PROFIT` | [WMT_2026-11-20_agent_trade_log.md](./WMT_2026-11-20_agent_trade_log.md) |
| **`CRM`** | Enterprise SaaS / Tech | `2026-12-02 (~3W Out)` | Iron Condor (k=0.50σ, +0.75σ Wings) | `$200.0P / $230.0C` | `$180.0P / $255.0C` | **`$7.65`** (`$765`) | `$10.39` / `$11.56` | **`$-274`** (Mid) / `$-391` (Ask) | `HOLD_MONITORING` | [CRM_2026-12-04_agent_trade_log.md](./CRM_2026-12-04_agent_trade_log.md) |
| **`AVGO`** | Tech / AI Semi (Broadcom) | `2026-12-09 (Confirmed AMC)` | Iron Condor (k=0.50σ, +0.75σ Wings) | `$305.0P / $355.0C` | `$275.0P / $385.0C` | **`$13.28`** (`$1328`) | `$16.57` / `$24.69` | **`$-329`** (Mid) / `$-1141` (Ask) | `STOP_LOSS_STOCK_CORRIDOR` | [AVGO_2026-12-11_agent_trade_log.md](./AVGO_2026-12-11_agent_trade_log.md) |

**Portfolio Total Initial Net Credit Collected:** **`$4,311.00`** across 8 corporate earnings Iron Condors (`32` option legs)  
**Portfolio Current Unrealized / Realized P&L:** **`$-603.00` (at Mid)** / **`$-1,532.00` (at Natural Ask Liquidation)**  
