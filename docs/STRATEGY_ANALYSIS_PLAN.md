# Multi-Strategy Multi-Asset Analysis Plan

## Overview
This document outlines a comprehensive plan for running 5 distinct strategies across multiple asset classes (Crypto, Equities, Commodities) using the Liquidation Hunter framework, with detailed performance analysis and improvement recommendations.

---

## Strategy Definitions

### 1. Momentum Aggressive (Crypto: BTCUSDT, ETHUSDT)
- **Focus**: Early cascade detection with aggressive sizing
- **Timeframe**: 1-5 minutes
- **Key Parameters**: Low cascade threshold (2.0), low OFI threshold (0.10), fast cooldown (15s)
- **Risk**: 2% per trade, 3-min max hold, 10% daily DD limit
- **Expected**: High frequency, moderate win rate, positive expectancy

### 2. Reversion Conservative (Crypto: SOLUSDT, BNBUSDT)
- **Focus**: Mean reversion after liquidation cascades exhaust
- **Timeframe**: 5-15 minutes
- **Key Parameters**: High cascade threshold (5.0), high OFI threshold (0.30), strategy_mode=reversion
- **Risk**: 1% per trade, 10-min max hold, 5% daily DD limit
- **Expected**: Lower frequency, higher win rate, larger avg win

### 3. Hawkes-Only Pure (Crypto: BTCUSDT, ETHUSDT, SOLUSDT)
- **Focus**: Pure Hawkes intensity signals without OFI confirmation
- **Timeframe**: 30s - 2 minutes
- **Key Parameters**: OFI_THRESHOLD=0 (disabled), cascade_threshold=2.5
- **Risk**: 1.5% per trade, 2-min max hold
- **Expected**: Highest frequency, lower precision, tests Hawkes alpha

### 4. Equity Mean Reversion (NSE: RELIANCE, TCS, HDFCBANK, INFY)
- **Focus**: Indian equity liquidation cascades (requires NSE feed)
- **Timeframe**: 5-30 minutes
- **Key Parameters**: NSE_ENABLED=true, NSE_VENDOR=kite, reversion mode
- **Risk**: 0.5% per trade (equities less leverage), 15-min max hold
- **Expected**: Different regime, tests cross-asset applicability

### 5. Commodity Trend Follower (MCX: GOLD, SILVER, CRUDEOIL)
- **Focus**: Commodity futures trend following on liquidation flows
- **Timeframe**: 15-60 minutes
- **Key Parameters**: MCX_ENABLED=true, MCX_VENDOR=kite, momentum mode
- **Risk**: 1% per trade, 30-min max hold
- **Expected**: Longer trends, tests commodity microstructure

---

## Execution Infrastructure

### Data Sources
1. **Live Replay**: Use recorded Binance JSONL/SQLite for crypto strategies
2. **Synthetic Data**: Generate synthetic NSE/MCX data for equities/commodities
3. **Historical**: Pull historical data for backtesting

### Runner Architecture
```
run_multi_strategy.py
├── StrategyManager (orchestrates 5 bots)
├── DataFeeder (replay/synthetic/live)
├── ResultsCollector (aggregates SQLite DBs)
├── Analyzer (performance metrics)
└── ReportGenerator (markdown outputs)
```

### Output Structure
```
results/
├── strategy_1_momentum_aggressive/
│   ├── trades.db
│   ├── equity_curve.csv
│   ├── signals.csv
│   └── fills.csv
├── strategy_2_reversion_conservative/
├── strategy_3_hawkes_only/
├── strategy_4_equity_mean_reversion/
├── strategy_5_commodity_trend/
└── comparative_analysis/
    ├── performance_comparison.md
    ├── risk_metrics.md
    ├── regime_analysis.md
    └── improvement_recommendations.md
```

---

## Analysis Framework

### Performance Metrics (Per Strategy)
- **Returns**: Total PnL, ROI, CAGR
- **Risk**: Max DD, Volatility, VaR 95%, CVaR
- **Trade Stats**: Win rate, Avg win/loss, Profit factor, Expectancy
- **Execution**: Slippage, Fees, Fill rate, Latency impact
- **Signal Quality**: Precision, Recall, F1 by signal type

### Comparative Analysis
1. **Cross-Strategy Correlation**: Returns correlation matrix
2. **Regime Performance**: Bull/Bear/Sideways performance attribution
3. **Parameter Sensitivity**: Key parameter sweep results
4. **Capacity Analysis**: Max scalable capital per strategy

### Improvement Recommendations
1. **Parameter Optimization**: Bayesian optimization results
2. **Feature Engineering**: Additional signals (funding rate, basis, etc.)
3. **Risk Management**: Dynamic position sizing, regime filters
4. **Execution**: Smart order routing, TWAP/VWAP for larger size
5. **Infrastructure**: Multi-exchange, cross-margin, portfolio margining

---

## Implementation Phases

### Phase 1: Infrastructure (Week 1)
- [ ] Multi-strategy runner with isolated databases
- [ ] Synthetic data generators for NSE/MCX
- [ ] Results aggregation pipeline
- [ ] Basic markdown report templates

### Phase 2: Strategy Deployment (Week 1-2)
- [ ] Deploy 5 strategies with distinct configs
- [ ] Run on historical replay data (30+ days)
- [ ] Validate signal generation and execution

### Phase 3: Analysis (Week 2)
- [ ] Compute all performance metrics
- [ ] Cross-strategy correlation analysis
- [ ] Regime attribution
- [ ] Parameter sensitivity sweeps

### Phase 4: Documentation (Week 2-3)
- [ ] Generate detailed markdown reports
- [ ] Create improvement roadmap
- [ ] Document best practices
- [ ] Prepare production deployment guide

---

## Risk Considerations

### Paper Trading Limitations
- No market impact modeling
- Perfect fill assumption at book sweep prices
- No partial fill complexity
- No exchange outages/latency spikes

### Live Transition Requirements
- [ ] Binance/Delta API integration testing
- [ ] Position reconciliation on startup
- [ ] Real-time risk monitoring dashboard
- [ ] Kill-switch validation
- [ ] Audit trail compliance

---

## Success Criteria

| Metric | Target |
|--------|--------|
| Strategy Sharpe (paper) | > 1.5 |
| Max Daily DD | < 5% |
| Win Rate | > 45% (momentum) / > 55% (reversion) |
| Profit Factor | > 1.3 |
| Signal Latency (p99) | < 500ms |
| Fill Rate | > 95% |
| Cross-Strategy Correlation | < 0.5 |

---

## Next Steps
1. Create all 5 strategy configuration files
2. Build multi-strategy runner script
3. Generate synthetic NSE/MCX data
4. Run 30-day historical replay
5. Generate comprehensive analysis reports