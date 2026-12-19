# Liquidation Hunter - Documentation Hub

## Overview

This directory contains all documentation for the Liquidation Hunter system, organized by domain:

```
docs/
├── README.md                    # This file - documentation index
├── architecture/
│   ├── system_overview.md       # High-level architecture
│   ├── data_flow.md             # Data flow diagrams
│   └── component_design.md      # Component design docs
├── platforms/
│   ├── binance_futures.md       # Binance Futures integration
│   ├── delta_exchange_india.md  # Delta Exchange India (crypto)
│   ├── nse_nifty50.md           # NSE Nifty 50 integration (planned)
│   ├── bse_sensex.md            # BSE Sensex integration (planned)
│   ├── mcx_commodities.md       # MCX Commodities integration (planned)
│   └── ncert_nifty_bank.md      # Nifty Bank index (planned)
├── strategies/
│   ├── liquidation_cascade.md   # Core Hawkes + OFI strategy
│   ├── mean_reversion.md        # Mean reversion strategies
│   ├── momentum_breakout.md     # Momentum breakout strategies
│   ├── options_hedging.md       # Options hedging strategies
│   ├── multi_timeframe.md       # Multi-timeframe strategies
│   └── strategy_comparison.md   # Strategy performance comparison
├── indicators/
│   ├── hawkes_process.md        # Dual-sided Hawkes process
│   ├── order_flow_imbalance.md  # Multi-level OFI
│   ├── volume_profile.md        # Volume profile analysis
│   ├── vwap_bands.md            # VWAP bands
│   ├── rsi_macd.md              # Classic indicators
│   └── custom_indicators.md     # Custom indicator development
├── research/
│   ├── company_screening.md     # 30-day explosion screening
│   ├── fundamental_analysis.md  # Fundamental research framework
│   ├── technical_screening.md   # Technical screening criteria
│   ├── sector_rotation.md       # Sector rotation analysis
│   ├── earnings_momentum.md     # Earnings-driven momentum
│   └── insider_activity.md      # Insider trading signals
├── trading/
│   ├── risk_management.md       # Risk management framework
│   ├── position_sizing.md       # Position sizing models
│   ├── execution_algorithms.md  # Execution algorithms
│   ├── paper_trading.md         # Paper trading guide
│   ├── backtesting.md           # Backtesting methodology
│   └── performance_metrics.md   # Performance measurement
├── commodities/
│   ├── gold_silver.md           # Precious metals trading
│   ├── crude_oil.md             # Energy commodities
│   ├── base_metals.md           # Base metals (copper, aluminum)
│   ├── agricultural.md          # Agricultural commodities
│   ├── commodity_spreads.md     # Spread trading strategies
│   └── seasonal_patterns.md     # Commodity seasonality
├── investment/
│   ├── portfolio_construction.md # Portfolio building
│   ├── asset_allocation.md      # Asset allocation models
│   ├── long_term_holds.md       # Long-term investment thesis
│   ├── dividend_growth.md       # Dividend growth investing
│   ├── smallcap_discovery.md    # Small-cap discovery process
│   └── rebalancing.md           # Rebalancing strategies
└── tracking/
    ├── daily_journal.md         # Daily trading journal template
    ├── weekly_review.md         # Weekly review framework
    ├── monthly_analysis.md      # Monthly performance analysis
    ├── strategy_performance.md  # Strategy tracking sheet
    └── watchlist.md             # Watchlist management
```

## Quick Navigation

### For Paper Trading Setup
- [Paper Trading Guide](trading/paper_trading.md)
- [Binance Futures Integration](platforms/binance_futures.md)
- [Risk Management](trading/risk_management.md)

### For Strategy Development
- [Core Strategy: Liquidation Cascade](strategies/liquidation_cascade.md)
- [Hawkes Process](indicators/hawkes_process.md)
- [Order Flow Imbalance](indicators/order_flow_imbalance.md)

### For Indian Market Expansion (Planned)
- [NSE Nifty 50](platforms/nse_nifty50.md)
- [BSE Sensex](platforms/bse_sensex.md)
- [MCX Commodities](platforms/mcx_commodities.md)

### For Research & Screening
- [30-Day Explosion Screening](research/company_screening.md)
- [Small-Cap Discovery](investment/smallcap_discovery.md)
- [Sector Rotation](research/sector_rotation.md)

### For Commodities Trading
- [Gold & Silver](commodities/gold_silver.md)
- [Crude Oil](commodities/crude_oil.md)
- [Commodity Spreads](commodities/commodity_spreads.md)

---

## System Status

| Component | Status | Notes |
|-----------|--------|-------|
| Binance Futures WS | ✅ Live | Production ready |
| Paper Trading Engine | ✅ Live | 250ms latency, book-sweep slippage |
| Delta Exchange India | ✅ Testnet | Ready for testnet validation |
| Hawkes Process | ✅ Validated | O(1) recursive, MLE calibration |
| OFI Calculator | ✅ Validated | Multi-level, exponential weights |
| Dashboard | ✅ Live | FastAPI + WebSocket + Chart.js |
| NSE Nifty 50 | 📋 Planned | Requires NSE data vendor API |
| BSE Sensex | 📋 Planned | Requires BSE data vendor API |
| MCX Commodities | 📋 Planned | Requires MCX data vendor API |

---

## Getting Started

1. **Read the main [README](../README.md)** for quick start
2. **Review [Paper Trading Guide](trading/paper_trading.md)** for simulation setup
3. **Understand [Core Strategy](strategies/liquidation_cascade.md)** for signal logic
4. **Check [Risk Management](trading/risk_management.md)** for safety parameters

---

## Contributing to Documentation

- Each `.md` file should have a clear purpose and audience
- Include code examples where relevant
- Keep performance data updated with actual results
- Document any strategy changes with rationale