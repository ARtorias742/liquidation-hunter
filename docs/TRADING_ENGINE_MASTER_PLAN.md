# Liquidation Hunter - Complete Trading Engine Master Plan

**Version:** 1.0  
**Date:** 2026-12-23  
**Author:** artorais742  
**Status:** DRAFT - Implementation Phase

---

## 🎯 Executive Vision

Build a **production-grade, multi-asset, multi-timeframe trading engine** that operates as:
- **Scalping Bot** (1-15 min): High-frequency liquidation cascade + order flow scalping
- **Swing Bot** (15min-4h): Trend following + mean reversion on liquidation clusters
- **Position Bot** (1-30 days): Fundamental + technical growth investing
- **Multi-Asset**: Crypto, Equities (NSE/BSE), Commodities (MCX/NCDEX), Forex
- **Multi-Exchange**: Binance, Bybit, OKX, Deribit, Delta, Kite/NSE, MCX

---

## 🏗️ System Architecture

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                         LIQUIDATION HUNTER ENGINE                           │
├─────────────────────────────────────────────────────────────────────────────┤
│  DATA LAYER                                                                 │
│  ├── Live Feeds: Binance WS, Kite Connect, Delta WS, Bybit WS              │
│  ├── Historical: Parquet/ClickHouse for backtesting                        │
│  └── Normalization: Unified MarketData schema across all sources           │
├─────────────────────────────────────────────────────────────────────────────┤
│  SIGNAL LAYER                                                               │
│  ├── Microstructure: Hawkes Process (Liquidation Cascades)                 │
│  ├── Order Flow: Multi-level OFI + VPIN + Book Pressure                    │
│  ├── Technical: 50+ indicators (RSI, MACD, Bollinger, Supertrend, etc.)    │
│  ├── Fundamental: Earnings, Ratios, Sector Rotation, Macro                 │
│  └── ML Pipeline: XGBoost/LightGBM for probability calibration             │
├─────────────────────────────────────────────────────────────────────────────┤
│  STRATEGY LAYER                                                             │
│  ├── SCALP (1-15m): Liquidation Cascade + OFI Momentum                     │
│  ├── SWING (15m-4h): Trend Follow + Mean Reversion + Volume Profile        │
│  ├── POSITION (1-30d): Growth + Value + Momentum + Quality                 │
│  └── ARBITRAGE: Cross-exchange, Funding Rate, Basis                        │
├─────────────────────────────────────────────────────────────────────────────┤
│  EXECUTION LAYER                                                            │
│  ├── Smart Router: TWAP, VWAP, POV, Iceberg, Sniper                        │
│  ├── Risk Engine: Pre-trade checks, Position limits, Kill switches         │
│  ├── Portfolio Manager: Multi-strategy allocation, Correlation mgmt        │
│  └── Fill Simulator: Latency + Slippage + Fees + Queue position            │
├─────────────────────────────────────────────────────────────────────────────┤
│  INTELLIGENCE LAYER                                                         │
│  ├── Regime Detection: HMM for Bull/Bear/Sideways/Volatile                 │
│  ├── Attribution: PnL decomposition by factor/strategy/symbol              │
│  ├── Auto-Optimization: Walk-forward parameter optimization                │
│  └── Explainability: SHAP values for ML decisions                          │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## 📊 Data Pipeline Specification

### 1. Live Data Sources

| Source | Asset Class | Connection | Channels | Latency |
|--------|-------------|------------|----------|---------|
| **Binance Futures** | Crypto Perps | WebSocket | liq, depth20, aggTrade, ticker, markPrice | ~50ms |
| **Binance Spot** | Crypto Spot | WebSocket | depth20, trade, ticker | ~50ms |
| **Bybit** | Crypto Perps/Spot | WebSocket | liq, depth, trade, ticker | ~80ms |
| **OKX** | Crypto Perps/Spot | WebSocket | liq, depth, trade, ticker | ~80ms |
| **Deribit** | Crypto Options/Perps | WebSocket | liq, depth, trade, ticker, vol | ~100ms |
| **Delta India** | Crypto Perps | WebSocket | liq, depth, trade, ticker | ~100ms |
| **Kite Connect (NSE/BSE)** | Equities, F&O | WebSocket | depth, trade, oi, greeks | ~200ms |
| **Kite Connect (MCX/NCDEX)** | Commodities | WebSocket | depth, trade, oi | ~200ms |
| **CME/Globex** | Futures/Options | FIX/WS | depth, trade, oi | ~10ms |
| **ICE** | Energy/Softs | FIX/WS | depth, trade | ~15ms |

### 2. Unified MarketData Schema

```python
@dataclass
class MarketData:
    symbol: str                    # "BTCUSDT", "RELIANCE", "GOLD"
    exchange: str                  # "binance", "nse", "mcx"
    asset_class: AssetClass        # CRYPTO, EQUITY, COMMODITY, FOREX
    timestamp_exchange: int        # Exchange timestamp (ms)
    timestamp_received: int        # Local receipt (ns)
    data_type: DataType            # DEPTH, TRADE, LIQUIDATION, TICKER, OI, FUNDING
    payload: Dict                  # Normalized payload
```

### 3. Historical Data Storage

```
data/
├── live/                          # Real-time JSONL streams
│   ├── binance_futures_20261223.jsonl
│   ├── nse_equity_20261223.jsonl
│   └── mcx_commodity_20261223.jsonl
├── historical/                    # Parquet for backtesting
│   ├── crypto/
│   │   ├── binance_futures_1m.parquet
│   │   ├── binance_futures_5m.parquet
│   │   └── binance_futures_1h.parquet
│   ├── equity/
│   │   ├── nse_1m.parquet
│   │   ├── nse_5m.parquet
│   │   └── nse_1d.parquet
│   └── commodity/
│       ├── mcx_1m.parquet
│       └── mcx_5m.parquet
└── processed/                     # Feature-engineered datasets
    ├── features_v1.parquet
    └── labels_v1.parquet
```

---

## 🧠 Signal Engineering Framework

### 1. Microstructure Signals (High-Frequency)

| Signal | Description | Horizon | Assets |
|--------|-------------|---------|--------|
| **Hawkes Cascade λ** | Dual-sided Hawkes intensity for liquidation cascades | 1-5min | Crypto Perps |
| **OFI (Multi-level)** | Order Flow Imbalance across 20 levels | 10s-5min | All |
| **VPIN** | Volume-Synchronized PIN | 1-5min | All |
| **Book Pressure** | (BidVol - AskVol) / (BidVol + AskVol) weighted by depth | 10s-1min | All |
| **Spread Dynamics** | Bid-Ask spread + volatility | 1-5min | All |
| **Liquidity Score** | Depth within 1% of mid / spread | 1-5min | All |

### 2. Technical Indicators (50+)

| Category | Indicators |
|----------|------------|
| **Trend** | EMA(9,21,50,200), SMA, MACD, ADX, Supertrend, Parabolic SAR, Ichimoku |
| **Momentum** | RSI(14), Stoch RSI, CCI, MFI, Williams %R, Rate of Change |
| **Volatility** | Bollinger Bands, Keltner Channels, Donchian, ATR, Historical Vol |
| **Volume** | OBV, VWAP, Anchored VWAP, VPVR, Volume Profile, CVD |
| **Pattern** | Support/Resistance, Pivot Points, Fibonacci, Elliott Wave detection |

### 3. Fundamental Signals (Equity/Commodity)

| Signal | Source | Frequency |
|--------|--------|-----------|
| **Earnings Surprise** | Earnings calls, Analyst estimates | Quarterly |
| **Revenue/EPS Growth** | Financial statements | Quarterly |
| **ROE/ROCE Trends** | Annual reports | Annual |
| **Sector Rotation** | Relative strength vs sector ETF | Weekly |
| **Insider/Promoter Activity** | Regulatory filings | Daily |
| **FII/DII Flows** | Exchange data | Daily |
| **Commodity Fundamentals** | USDA/WASDE, OPEC, LME inventory | Weekly |

### 4. ML Probability Calibration

```python
# Target: P(Price_Up | Features) over horizon H
# Features: [Hawkes_λ, OFI, VPIN, RSI, MACD, Volume_Ratio, ...]
# Labels: sign(Close[t+H] - Close[t]) for H in {1m, 5m, 15m, 1h, 4h, 1d}
# Model: LightGBM (fast inference) + Platt scaling for calibration
# Validation: Walk-forward (expanding window), Purged K-fold
```

---

## ⚡ Strategy Specifications

### 1. SCALP STRATEGY (1-15 minutes)

| Parameter | Value |
|-----------|-------|
| **Universe** | Top 50 Binance Perps by volume |
| **Entry** | Hawkes λ_long/λ_short > 3σ + OFI > 0.3 + VPIN > 0.35 |
| **Direction** | λ_long > λ_short → SHORT (long liq = sell pressure) |
| **Position Size** | 2% capital per trade, max 5 concurrent |
| **Stop Loss** | 1.5x ATR(14) or 0.8% (whichever smaller) |
| **Take Profit** | 2:1 R:R (0.6% target) |
| **Max Hold** | 15 minutes |
| **Cooldown** | 5 minutes per symbol |
| **Filters** | Spread < 2bps, Depth > $500k, Funding rate neutral |

### 2. SWING STRATEGY (15min - 4 hours)

| Parameter | Value |
|-----------|-------|
| **Universe** | Top 100 by volume (Crypto + NSE F&O + MCX) |
| **Trend Follow** | Supertrend(10,3) + MACD cross + Volume confirmation |
| **Mean Reversion** | RSI(2) < 10 + BB lower + Volume spike (reversion) |
| **Breakout** | Donchian(20) break + Volume > 2x avg + OFI alignment |
| **Position Size** | 3% capital, max 8 concurrent |
| **Stop Loss** | 2x ATR(14) or 1.5% |
| **Take Profit** | 3:1 R:R, trailing after 2:1 |
| **Max Hold** | 4 hours |
| **Filters** | ADX > 25 for trend, Volume > 1.5x 20-period avg |

### 3. POSITION STRATEGY (1-30 days)

| Component | Specification |
|-----------|---------------|
| **Universe** | NSE 500 + MCX 50 + Crypto Top 50 |
| **Growth Score** | Revenue CAGR 3Y > 15%, EPS CAGR > 20%, ROE > 15% |
| **Value Score** | P/E < Sector median, P/B < 3, FCF Yield > 5% |
| **Quality Score** | ROE > 15%, D/E < 0.5, Piotroski F-Score > 6 |
| **Momentum Score** | 6M relative strength > 0, 3M > 0 |
| **Technical Entry** | Price > 200 SMA, Supertrend bullish, Volume breakout |
| **Position Size** | 5% capital per position, max 10 positions |
| **Stop Loss** | 8% below entry or 200 SMA break |
| **Rebalance** | Weekly (Monday open) |
| **Max Sector** | 30% per sector |
| **Exit** | Stop hit, Fundamentals deteriorate, Better opportunity |

### 4. Commodity-Specific Strategies

| Commodity | Strategy | Key Drivers |
|-----------|----------|-------------|
| **Gold/Silver** | Trend + Mean Reversion | USD Index, Real Yields, Central Bank buying |
| **Crude Oil** | Trend + Crack Spread | OPEC, Inventory, Geopolitical |
| **Base Metals (Cu/Al/Zn)** | Trend + Inventory | LME Stocks, China PMI, Green Energy |
| **Agri (Cotton/Jeera/Dhaniya)** | Seasonal + Weather | Monsoon, Sowing area, Export demand |

---

## 🛡️ Risk Management Framework

### Pre-Trade Checks (Every Order)

```python
def pre_trade_checks(order, portfolio, market_state):
    checks = {
        "capital_available": portfolio.cash >= order.notional,
        "position_limit": portfolio.positions[symbol].notional < MAX_POSITION,
        "sector_limit": portfolio.sector_exposure[sector] < MAX_SECTOR,
        "correlation_limit": portfolio.correlation_with(symbol) < 0.7,
        "drawdown_limit": portfolio.current_drawdown < MAX_DD,
        "kill_switch": not portfolio.kill_switch_active,
        "market_hours": is_market_open(exchange),
        "spread_ok": market_state.spread < MAX_SPREAD,
        "depth_ok": market_state.depth > MIN_DEPTH,
        "volatility_ok": market_state.realized_vol < MAX_VOL,
    }
    return all(checks.values())
```

### Portfolio-Level Risk

| Metric | Limit | Action |
|--------|-------|--------|
| **Max Drawdown** | 5% daily, 15% monthly | Halt all trading |
| **Max Positions** | 15 concurrent | Block new entries |
| **Sector Concentration** | 30% per sector | Block sector entries |
| **Correlation** | Avg pairwise < 0.6 | Reduce correlated positions |
| **VaR (95%, 1d)** | < 3% portfolio | Reduce leverage |
| **Max Leverage** | 3x gross | Block leverage increase |

### Kill Switches

| Trigger | Action |
|---------|--------|
| Daily DD > 5% | Flatten all, halt 24h |
| Monthly DD > 15% | Flatten all, halt 1 week |
| 3 consecutive losing days | Reduce size 50% |
| 5 consecutive losing trades | Halt strategy 1h |
| Exchange disconnect > 30s | Flatten exchange positions |
| Spread > 10bps (crypto) / 50bps (equity) | Halt new entries |

---

## 💰 Capital Allocation (₹2,000 Base)

| Strategy | Allocation | Max Positions | Expected Monthly |
|----------|------------|---------------|------------------|
| **Scalp (Crypto)** | ₹600 (30%) | 5 | ₹150-300 |
| **Swing (Multi-Asset)** | ₹800 (40%) | 8 | ₹200-400 |
| **Position (Equity/Commodity)** | ₹400 (20%) | 5 | ₹100-200 |
| **Reserve/Buffer** | ₹200 (10%) | - | - |
| **TOTAL** | **₹2,000** | **Max 23** | **₹450-900** |

**Target:** ₹50-100/day average (2.5-5% monthly on ₹2,000)

---

## 📈 Implementation Roadmap

### Phase 1: Foundation (Week 1-2) ✅ **DONE**
- [x] Binance WebSocket feed (liq, depth, trade, ticker)
- [x] Unified MarketData schema
- [x] Dual-sided Hawkes Process (O(1) recursive)
- [x] Multi-level OFI calculator
- [x] Signal Engine with logistic calibration
- [x] Paper Broker with realistic simulation
- [x] SQLite persistence + Dash dashboard

### Phase 2: Live Data Expansion (Week 3-4) 🔄 **IN PROGRESS**
- [x] Binance Futures live feed (tested: 6 symbols, 11k events/2min)
- [x] LiveAnalysisEngine with spread/liquidation/cluster detection
- [ ] **Kite Connect NSE/BSE** (equity + F&O) - needs API tokens
- [ ] **Kite Connect MCX/NCDEX** - needs tokens
- [ ] **Delta Exchange** - needs API keys
- [ ] **Bybit/OKX** - additional crypto liquidity

### Phase 3: Signal & Strategy Engine (Week 5-6)
- [ ] **50+ Technical Indicators** (TA-Lib wrapper)
- [ ] **Regime Detection HMM** (Bull/Bear/Sideways/Volatile)
- [ ] **Scalp Strategy** implementation with backtest
- [ ] **Swing Strategy** implementation with backtest
- [ ] **Position Strategy** with fundamental scoring
- [ ] **ML Pipeline** (LightGBM + walk-forward validation)

### Phase 4: Execution & Risk (Week 7-8)
- [ ] **Smart Order Router** (TWAP, VWAP, Iceberg, Sniper)
- [ ] **Risk Engine** (pre-trade, portfolio, kill switches)
- [ ] **Portfolio Manager** (multi-strategy allocation)
- [ ] **Paper Trading** full integration test (2 weeks)

### Phase 5: Production & Scale (Week 9-12)
- [ ] **Systemd Services** for all 6 strategies
- [ ] **Monitoring/Alerting** (Prometheus + Grafana)
- [ ] **Delta Exchange Live** (testnet → live)
- [ ] **Multi-Strategy Orchestrator** (capital allocation)
- [ ] **Performance Attribution** (daily PnL decomposition)

---

## 🔧 Technical Stack

| Layer | Technology | Reason |
|-------|------------|--------|
| **Language** | Python 3.12 | Ecosystem, async support |
| **Async** | asyncio, aiohttp, websockets | High-throughput feeds |
| **Data** | pandas, polars, pyarrow/parquet | Fast analytics |
| **ML** | LightGBM, scikit-learn, optuna | Fast training + optimization |
| **Storage** | SQLite (dev), ClickHouse (prod) | ACID + columnar |
| **Visualization** | Dash/Plotly | Real-time dashboards |
| **Deployment** | systemd, Docker | Process management |
| **Monitoring** | Prometheus + Grafana | Observability |

---

## 📋 Definition of Done (Per Component)

| Component | Criteria |
|-----------|----------|
| **Feed** | 99.9% uptime, <100ms latency, auto-reconnect |
| **Signal** | Backtest Sharpe > 1.5, max DD < 10% |
| **Strategy** | Paper trading 2 weeks, live 1 week testnet |
| **Execution** | Slippage < 2bps crypto, < 5bps equity |
| **Risk** | Kill switches tested, DD limits enforced |
| **Monitoring** | 100% coverage, <30s alert latency |

---

## 🚀 Immediate Next Steps (This Week)

### Priority 1: NSE/MCX Live Feed (Blocker: Kite Tokens)
```bash
# Need from user:
KITE_API_KEY=xxx
KITE_ACCESS_TOKEN=xxx
# Then implement KiteConnectFeed in live_data_feeds.py
```

### Priority 2: Technical Indicators Pipeline
```python
# Create scripts/technical_indicators.py
# Wrap TA-Lib with polars for vectorized computation
# Output: parquet features for backtesting
```

### Priority 3: Backtesting Framework
```python
# Vectorized backtest engine in scripts/backtest_engine.py
# Walk-forward validation
# Output: PnL curves, trade logs, metrics
```

### Priority 4: Delta Exchange Integration
```bash
# Need: DELTA_API_KEY, DELTA_API_SECRET
# Implement DeltaExchangeFeed in live_data_feeds.py
```

---

## 📁 Documentation Structure (docs/)

```
docs/
├── ARCHITECTURE.md              # System design
├── STRATEGIES.md                # Strategy specifications
├── DEPLOYMENT.md                # Systemd, Docker, monitoring
├── OPERATIONS.md                # Runbooks, incident response
├── ANALYSIS.md                  # Performance analysis guide
├── TRADING_ENGINE_MASTER_PLAN.md  # THIS FILE
├── API_REFERENCE.md             # Internal APIs
├── RISK_MANAGEMENT.md           # Risk framework details
└── GLOSSARY.md                  # Terminology
```

---

## 💡 Key Design Decisions

| Decision | Rationale |
|----------|-----------|
| **Python asyncio** | Single-threaded concurrency, low latency, ecosystem |
| **Polars over Pandas** | 5-10x faster for time-series, lazy evaluation |
| **SQLite → ClickHouse** | Dev simplicity → Production columnar |
| **LightGBM over XGBoost** | Faster inference, native categorical |
| **Walk-forward validation** | Prevents look-ahead bias in finance |
| **Platt scaling** | Calibrated probabilities for risk sizing |
| **Dual Hawkes (O(1))** | Real-time cascade detection at scale |
| **Multi-exchange abstraction** | Single codebase, exchange-specific adapters |
| **Kill switches at every layer** | Defense in depth for capital protection |

---

## 📞 Escalation & Support

| Severity | Response Time | Contacts |
|----------|---------------|----------|
| **P0 - Capital Risk** | Immediate | Auto kill-switch + Telegram alert |
| **P1 - Feed Down** | 5 min | Auto-reconnect + Slack alert |
| **P2 - Strategy Issue** | 30 min | Email + Log analysis |
| **P3 - Enhancement** | Next sprint | GitHub Issues |

---

*End of Master Plan - Ready for Implementation Phase*