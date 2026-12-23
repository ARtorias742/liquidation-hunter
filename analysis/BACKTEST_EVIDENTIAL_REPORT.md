# Liquidation Hunter - Comprehensive Backtest Evidential Report

**Generated**: 2026-12-19 14:09:11  
**Report ID**: 20261219_140911  
**Data Period**: 4 hours of realistic synthetic market data (2026-12-19 09:26 - 13:26)  
**Strategies Tested**: 3 crypto strategies (Momentum_Aggressive, Reversion_Conservative, Hawkes_Only_Pure)  
**Initial Capital per Strategy**: ₹100,000 (paper)  
**Target Profit per Run**: ₹500  

---

## 📊 Executive Summary

| Metric | Value |
|--------|-------|
| **Total Trades Executed** | 4 |
| **Overall Win Rate** | 75.0% |
| **Total Gross PnL** | ₹14.27 |
| **Total Fees** | ₹4.00 |
| **Net PnL (after fees)** | ₹10.28 |
| **Profit Factor** | 1.07 |
| **Average Hold Time** | < 1 minute |
| **Total Runs** | 3 |
| **Profitable Runs** | 1 (33%) |
| **Target Hit Rate (≥₹500)** | 0% |

> **Note**: This is a 4-hour backtest on synthetic data with 8 injected liquidation cascades. Results are preliminary and not indicative of live performance. Target profit of ₹500 was not achieved in this short window.

---

## 🎯 Strategy Performance Breakdown

### 1. Momentum_Aggressive (Strategy 1)
**Configuration**: BTCUSDT, ETHUSDT | Momentum mode | Cascade threshold: 2.0x | OFI threshold: 0.10 | Max hold: 3 min

| Metric | Value |
|--------|-------|
| **Trades** | 1 |
| **Win Rate** | 100% |
| **Total PnL** | ₹63.83 |
| **Fees** | ₹0.79 |
| **Net PnL** | ₹63.04 |
| **Avg Hold** | 1.2 seconds |
| **Exit Reason** | TAKE_PROFIT |
| **Max Drawdown** | 0.0% |
| **Kill Switch** | NO |

**Trade Detail**:
- BTCUSDT SHORT @ 44,900.60 → TP @ 46,728.35 | PnL: +₹63.83 | Hold: 1.2s

---

### 2. Reversion_Conservative (Strategy 2)
**Configuration**: SOLUSDT, BNBUSDT | Reversion mode | Cascade threshold: 5.0x | OFI threshold: 0.30 | Max hold: 10 min

| Metric | Value |
|--------|-------|
| **Trades** | 0 |
| **Win Rate** | N/A |
| **Total PnL** | ₹0.00 |
| **Fees** | ₹0.00 |
| **Max Drawdown** | 0.0% |
| **Kill Switch** | NO |

**Observation**: No signals met the high cascade (5.0x) and OFI (0.30) thresholds during this period.

---

### 3. Hawkes_Only_Pure (Strategy 3)
**Configuration**: BTCUSDT, ETHUSDT, SOLUSDT | Momentum mode | No OFI filter | Cascade threshold: 2.5x | Max hold: 2 min

| Metric | Value |
|--------|-------|
| **Trades** | 3 |
| **Win Rate** | 66.7% |
| **Total PnL** | -₹49.56 |
| **Fees** | ₹3.20 |
| **Net PnL** | -₹52.76 |
| **Avg Hold** | 2.0 seconds |
| **Max Drawdown** | 0.24% |
| **Kill Switch** | NO |

**Trade Details**:
| Symbol | Side | Entry | Exit | PnL | Hold | Exit Reason |
|--------|------|-------|------|-----|------|-------------|
| BTCUSDT | SHORT | 44,900.60 | 46,728.35 | +₹63.83 | 1.2s | TAKE_PROFIT |
| ETHUSDT | SHORT | 1,558.14 | 1,620.19 | +₹93.46 | 4.0s | TAKE_PROFIT |
| SOLUSDT | LONG | 59.81 | 55.11 | -₹194.68 | 1.0s | STOP_LOSS |

---

## 💹 Symbol-Level Performance

| Symbol | Trades | Wins | Win Rate | Total PnL | Avg PnL | Total Fees |
|--------|--------|------|----------|-----------|---------|------------|
| **BTCUSDT** | 2 | 2 | 100% | +₹115.49 | +₹57.75 | ₹1.58 |
| **ETHUSDT** | 1 | 1 | 100% | +₹93.46 | +₹93.46 | ₹1.19 |
| **SOLUSDT** | 1 | 0 | 0% | -₹194.68 | -₹194.68 | ₹1.23 |

**Key Insight**: BTCUSDT and ETHUSDT showed strong momentum follow-through after liquidation cascades. SOLUSDT hit stop loss, suggesting higher volatility or mean reversion behavior.

---

## 🚪 Exit Reason Analysis

| Exit Reason | Count | Win Rate | Avg PnL | Total PnL |
|-------------|-------|----------|---------|-----------|
| **TAKE_PROFIT** | 3 | 100% | +₹69.65 | +₹208.95 |
| **STOP_LOSS** | 1 | 0% | -₹194.68 | -₹194.68 |

**Observation**: All take-profit exits were winners. The single stop-loss on SOLUSDT was a significant loss. Consider adjusting stop-loss distance for altcoins.

---

## 📈 Signal Quality Analysis

| Metric | Value |
|--------|-------|
| **Total Signals Generated** | 75 |
| **Signals Executed** | 4 |
| **Execution Rate** | 5.3% |
| **Avg Cascade (Executed)** | 3.19x |
| **Avg OFI (Executed)** | -0.128 |
| **Avg Edge (Executed)** | 30.67% |
| **Avg Edge (Not Executed)** | 0.00% |

**Interpretation**: 
- Low execution rate (5.3%) indicates strict signal filtering
- Executed signals had strong cascade ratios (>3x) and significant edge
- Negative OFI on executed signals suggests SHORT bias (selling pressure)

---

## ⏱️ Temporal Analysis

### By Hour (UTC)
| Hour | Trades | Win Rate | Total PnL |
|------|--------|----------|-----------|
| 21:00 | 4 | 75% | +₹14.27 |

All trades occurred within the same hour due to compressed 4-hour replay.

### By Hold Time
| Bucket | Trades | Win Rate | Total PnL |
|--------|--------|----------|-----------|
| < 1 min | 4 | 75% | +₹14.27 |

All trades were ultra-short term (< 5 seconds), consistent with aggressive scalping parameters.

---

## 🏃 Run Details

| Run ID | Strategy | Duration | Start Equity | End Equity | PnL | Return | Trades | Target Hit |
|--------|----------|----------|--------------|------------|-----|--------|--------|------------|
| 20261219_140812 | Momentum_Aggressive | 0.01h | ₹100,000 | ₹100,063 | +₹63.04 | 0.06% | 1 | ❌ |
| 20261219_140833 | Reversion_Conservative | 0h | ₹100,000 | ₹100,000 | ₹0 | 0% | 0 | ❌ |
| 20261219_140850 | Hawkes_Only_Pure | 0.01h | ₹100,000 | ₹99,947 | -₹52.76 | -0.05% | 3 | ❌ |

---

## 📋 Configuration Parameters Used

### Common Settings
- **Paper Latency**: 100-250ms with jitter
- **Taker Fee**: 0.05% (Binance standard)
- **Slippage Model**: Book-sweep (L2 depth)
- **Stop Loss**: 2% from entry
- **Take Profit**: 3% from entry (1.5:1 R:R)
- **Initial Equity**: ₹100,000 per strategy

### Strategy-Specific Parameters

| Parameter | Momentum_Aggressive | Reversion_Conservative | Hawkes_Only_Pure |
|-----------|---------------------|------------------------|------------------|
| **Mode** | Momentum | Reversion | Momentum |
| **Symbols** | BTC, ETH | SOL, BNB | BTC, ETH, SOL |
| **Cascade Threshold** | 2.0x | 5.0x | 2.5x |
| **OFI Threshold** | 0.10 | 0.30 | 0.0 (disabled) |
| **Min Edge** | 0.3% | 0.8% | 0.2% |
| **Max Hold** | 3 min | 10 min | 2 min |
| **Cooldown** | 15s | 60s | 10s |
| **Max Positions** | 3 | 2 | 3 |
| **Latency** | 100ms | 250ms | 150ms |

---

## 🔬 Data Generation Details

### Market Data
- **Duration**: 4 hours (compressed to ~30 seconds at 2000x speed)
- **Symbols**: 17 (4 crypto, 7 NSE equities, 6 MCX commodities)
- **Events**: 368,324 total (depth, trades, liquidations)
- **Liquidation Cascades**: 8 injected (Hawkes-like self-exciting)
- **Cascade Frequency**: ~1 per 30 minutes
- **Cascade Duration**: 1-5 minutes
- **Events per Cascade**: 8-25 liquidations

### Hawkes Parameters (for cascade generation)
- **Base Intensity (μ)**: 0.001-0.002
- **Excitation (α)**: 0.0005-0.001
- **Decay (β)**: 0.1-0.2
- **Stationarity (α/β)**: < 1.0 ✓

---

## 🎯 Assessment & Recommendations

### Strengths
1. **Signal Filtering Working**: Low execution rate (5.3%) with high win rate on executed signals
2. **Take Profit Effective**: 100% win rate on TP exits
3. **Risk Controls Active**: Max drawdown < 0.3%, no kill-switch hits
4. **Fee Awareness**: Net PnL positive after fees (₹10.28 net vs ₹14.27 gross)

### Weaknesses
1. **Target Not Met**: ₹500 target not reached in 4-hour window
2. **SOLUSDT Stop Loss**: Large loss on single altcoin trade
3. **Reversion Conservative Inactive**: Thresholds too high for current market regime
4. **Short Test Window**: 4 hours insufficient for statistical significance

### Recommended Adjustments

| Strategy | Adjustment | Rationale |
|----------|------------|-----------|
| **Momentum_Aggressive** | Lower cascade threshold to 1.8x | Increase signal frequency |
| **Reversion_Conservative** | Lower cascade to 3.5x, OFI to 0.20 | Activate in current regime |
| **Hawkes_Only_Pure** | Add OFI filter (0.05) | Reduce false signals on altcoins |
| **All** | Wider stop-loss for altcoins (3-4%) | SOLUSDT volatility higher |
| **All** | Extend test to 168h (1 week) | Statistical significance |

---

## 📁 Data Files & Artifacts

| File | Description |
|------|-------------|
| `data/backtest_4h_realistic.jsonl` | 4h synthetic market data (368K events) |
| `data/unified_trades.db` | Unified SQLite database with all trades/signals |
| `analysis/reports/performance_report_20261219_140911.md` | This report |
| `scripts/run_comprehensive_backtest.py` | Backtest execution script |
| `scripts/analyze_performance.py` | Analysis report generator |
| `scripts/generate_realistic_backtest_data.py` | Data generator |

---

## 🔮 Next Steps for Live Validation

1. **Extended Backtest**: Run 168h (1 week) on historical data
2. **Walk-Forward Optimization**: Monthly parameter recalibration
3. **Testnet Deployment**: 2+ weeks on Binance Futures Testnet
4. **Regime Analysis**: Segment performance by volatility/trend regimes
5. **Correlation Check**: Cross-strategy position correlation monitoring

---

*Report generated by Liquidation Hunter Multi-Strategy Analysis Framework v1.0*  
*Author: artorais742 (gauravftj@gmail.com)*  
*Repository: liquidation-hunter (private)*