# Liquidation Hunter - Complete Project Documentation

## Project Overview

**Liquidation Hunter** is a production-grade crypto liquidation cascade detection and paper trading system that uses:

- **Dual-sided Hawkes Process** - O(1) recursive tracking of long/short liquidation intensities
- **Multi-level Order Flow Imbalance (OFI)** - Exponentially weighted order book pressure across 10 levels
- **Calibrated Probability Model** - Logistic regression combining Hawkes + OFI features
- **Realistic Paper Trading** - 250ms latency, L2 book-sweep slippage, taker fees, SL/TP
- **Live Dashboard** - FastAPI + WebSocket + Chart.js real-time visualization

## Current System Status (As of 2024-12-17)

| Component | Status | Details |
|-----------|--------|---------|
| **Core Engine** | ✅ Running | Hawkes + OFI + Signal Engine |
| **Data Feed** | ✅ Connected | Binance Futures WS (BTCUSDT, ETHUSDT, SOLUSDT) |
| **Paper Broker** | ✅ Active | 250ms latency, book-sweep slippage |
| **Dashboard** | ✅ Live | http://localhost:8000 |
| **Database** | ✅ Logging | SQLite (signals, fills, positions, equity) |
| **Tests** | ✅ Passing | 99/99 tests pass |

## Documentation Structure

```
docs/
├── README.md                              # Documentation index
├── architecture/
│   ├── system_overview.md
│   ├── data_flow.md
│   └── component_design.md
├── platforms/
│   ├── binance_futures.md                 # ✅ Implemented
│   ├── delta_exchange_india.md            # ✅ Testnet ready
│   ├── nse_nifty50.md                     # 📋 Planned
│   ├── bse_sensex.md                      # 📋 Planned
│   └── mcx_commodities.md                 # 📋 Planned
├── strategies/
│   ├── liquidation_cascade.md             # ✅ Core strategy
│   ├── mean_reversion.md                  # ✅ Variant
│   ├── momentum_breakout.md               # ✅ Related
│   ├── options_hedging.md
│   ├── multi_timeframe.md
│   └── strategy_comparison.md
├── indicators/
│   ├── hawkes_process.md                  # ✅ Technical docs
│   ├── order_flow_imbalance.md            # ✅ Technical docs
│   ├── vwap_bands.md                      # ✅ Technical docs
│   ├── rsi_macd.md                        # ✅ Reference
│   └── custom_indicators.md
├── research/
│   ├── company_screening.md               # ✅ 30-day explosion framework
│   ├── fundamental_analysis.md
│   ├── technical_screening.md
│   ├── sector_rotation.md
│   ├── earnings_momentum.md
│   └── insider_activity.md
├── trading/
│   ├── risk_management.md                 # ✅ Comprehensive
│   ├── position_sizing.md
│   ├── execution_algorithms.md
│   ├── paper_trading.md
│   ├── backtesting.md
│   └── performance_metrics.md
├── commodities/
│   ├── gold_silver.md                     # ✅ MCX strategy
│   ├── crude_oil.md                       # ✅ MCX strategy
│   ├── base_metals.md
│   ├── agricultural.md
│   ├── commodity_spreads.md
│   └── seasonal_patterns.md
├── investment/
│   ├── portfolio_construction.md
│   ├── asset_allocation.md
│   ├── long_term_holds.md
│   ├── dividend_growth.md
│   ├── smallcap_discovery.md              # ✅ Small-cap framework
│   └── rebalancing.md
└── tracking/
    ├── daily_journal.md                   # ✅ Template
    ├── weekly_review.md
    ├── monthly_analysis.md
    ├── strategy_performance.md            # ✅ Tracking system
    └── watchlist.md                       # ✅ Management
```

## Key Configuration (Paper Trading - ₹2000 ≈ $24)

```env
# Risk Management for Small Capital
MAX_POSITION_USDT=20              # $20 per position
RISK_PER_TRADE_PCT=0.02           # 2% risk per trade
MAX_OPEN_POSITIONS=2              # Max 2 concurrent
MAX_DAILY_DRAWDOWN=0.10           # 10% daily kill switch
SIGNAL_COOLDOWN_SECONDS=30        # 30s between signals
MAX_HOLD_SECONDS=300              # 5 min max hold

# Strategy Thresholds
CASCADE_THRESHOLD=3.0             # 3x baseline intensity
OFI_THRESHOLD=0.15                # |OFI| > 0.15
MIN_EDGE=0.005                    # 0.5% minimum edge
```

## Live System Metrics (Current)

```
Symbols Tracked: BTCUSDT, ETHUSDT, SOLUSDT
Hawkes Baseline (μ): 0.001 events/sec
Current λ_long: 0.001 (baseline)
Current λ_short: 0.001 (baseline)
Cascade Ratio: 1.0x (threshold: 3.0x)
OFI BTCUSDT: 0.92 (strong bid pressure)
OFI ETHUSDT: 0.37 (moderate bid pressure)
OFI SOLUSDT: -0.01 (neutral)
Equity: $100,000 (paper)
Daily PnL: $0.00
Open Positions: 0
```

## Running the System

### Quick Start
```bash
cd /home/ubuntu/repos/liquidation-hunter
source .venv/bin/activate
python -m src.main
```

### Dashboard
Open http://localhost:8000 for real-time monitoring

### Replay Mode (Backtesting)
```bash
python -m src.main --replay fixtures/sample.jsonl --replay-speed 100.0
```

### Calibration
```bash
# After 2+ hours of live data
python -m scripts.calibrate_hawkes --all --hours 2 --save
```

## Architecture Highlights

### Hawkes Process (O(1) Recursive)
```python
# Per event update - constant time
λ(t_k) = μ + (λ(t_{k-1}) - μ) * exp(-β * Δt) + α * size_weight

# Dual-sided: λ_long (long liqs) & λ_short (short liqs)
# Stationarity: α/β = 0.005 < 1 ✓
```

### OFI (Multi-level, Exponential Weights)
```python
# w_i = exp(-depth_decay * i) normalized
# OFI = (Σ w_i * Q_bid_i - Σ w_i * Q_ask_i) / (Σ w_i * Q_bid_i + Σ w_i * Q_ask_i)
# Range: [-1, 1]
```

### Signal Gates (ALL Must Pass)
1. **Cascade**: max(λ_long, λ_short) / μ ≥ 3.0
2. **OFI Magnitude**: |OFI| ≥ 0.15
3. **OFI Direction**: OFI sign agrees with cascade direction
4. **Edge**: |P(model) - P(implied)| > fees + 0.5%
5. **Cooldown**: 30s since last signal
6. **Kill Switch**: Daily DD < 10%
7. **Position Limits**: < 2 open positions

## Expansion Roadmap

### Phase 1: Indian Equities (NSE/BSE)
- [ ] NSE WebSocket feed (Kite Connect / TrueData)
- [ ] Symbol mapping (Nifty 50, Bank Nifty, constituents)
- [ ] Hawkes calibration for equity microstructure
- [ ] Paper trading 2 weeks

### Phase 2: Commodities (MCX)
- [ ] MCX WebSocket feed
- [ ] Gold, Silver, Crude Oil contracts
- [ ] Expiry/rollover handling
- [ ] Seasonal pattern integration

### Phase 3: Advanced Strategies
- [ ] Mean reversion variant (STRATEGY_MODE=reversion)
- [ ] VWAP bands integration
- [ ] Multi-timeframe confirmation
- [ ] Options flow integration

### Phase 4: Live Trading Preparation
- [ ] Delta Exchange India testnet (2+ weeks)
- [ ] Binance testnet validation
- [ ] Risk management hardening
- [ ] Gradual live deployment

## Performance Tracking

### Daily Journal Template
- Pre-market routine & bias
- Signal/trade log with rationale
- Post-market review & lessons
- Emotional state tracking
- Tomorrow's plan

### Strategy Performance Tracking
- Per-strategy attribution
- Parameter sensitivity analysis
- Regime-specific metrics (trend/range/vol)
- A/B testing framework
- Walk-forward optimization

### Watchlist Management
- Tiered system (T1-T5)
- Composite scoring (fundamental/technical/catalyst/flow)
- Trigger-based entry (cascade, breakout, VWAP, seasonal)
- Automated promotion/demotion rules

## Research Frameworks

### 30-Day Explosion Screening (Equities)
```
Funnel: 5000 → 100 (Quant) → 30 (Forensic) → 10 (Business) → 3-5 (Valuation)
```

### Small-Cap Discovery
- Moat identification (switching costs, network effects, etc.)
- Management quality (capital allocation, skin in game)
- Runway estimation (TAM, market share, growth drivers)
- Valuation with margin of safety (DCF, relative, SOTP, M&A)

### Commodity Seasonal Patterns
- Gold: Aug-Oct (Diwali/weddings)
- Silver: Sep-Nov (solar + investment)
- Crude: Mar-Jul (driving season)
- Natural Gas: Nov-Mar (heating) + May-Sep (cooling)

## Risk Management

### Position Sizing
- Kelly-inspired (edge-based)
- Volatility-adjusted (ATR)
- Correlation-aware (reduce if >0.7)

### Drawdown Controls
- Daily: 5% kill switch (10% for small capital)
- Weekly: 10% reduce risk 50%
- Monthly: 15% stop trading

### Emergency Procedures
- `emergency_flatten_all()` - Close all positions
- `emergency_halt()` - Stop new signals
- `reduce_risk_50()` - Cut position sizes

## Key Files Reference

| File | Purpose |
|------|---------|
| `src/main.py` | Main orchestrator |
| `src/config.py` | All configuration |
| `src/signals/hawkes.py` | Hawkes process implementation |
| `src/signals/ofi.py` | OFI calculator |
| `src/strategy/probability.py` | Signal engine |
| `src/execution/paper_broker.py` | Paper trading engine |
| `src/execution/delta_india.py` | Delta Exchange adapter |
| `src/feeds/binance_ws.py` | Binance WebSocket client |
| `src/dashboard/server.py` | FastAPI dashboard |
| `scripts/calibrate_hawkes.py` | Offline MLE calibration |

## Monitoring Commands

```bash
# Check database
sqlite3 data/trades.db "SELECT * FROM equity_curve ORDER BY timestamp_ns DESC LIMIT 10;"

# Check logs
tail -f logs/liquidation_hunter.log

# Check API
curl http://localhost:8000/api/state | jq .

# Check process
ps aux | grep src.main
```

## Next Steps

1. **Let bot run 24-48 hours** to collect cascade data
2. **Calibrate Hawkes** on live data
3. **Test mean reversion variant** (STRATEGY_MODE=reversion)
4. **Add VWAP bands** as regime filter
5. **Begin NSE integration** for Indian equities
6. **Build MCX commodity adapters**

---

*Generated: 2024-12-17 | System: Liquidation Hunter v1.0 | Mode: Paper Trading*