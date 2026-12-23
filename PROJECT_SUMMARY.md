# Liquidation Hunter - Complete Project Summary

> **Production-grade multi-asset liquidation cascade detection & trading system**  
> **Target**: ₹2,000 capital per strategy → ₹50-100/month profit  
> **Author**: artorais742 (gauravftj@gmail.com)  
> **Repository**: Private

---

## 🏗️ System Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                    LIQUIDATION HUNTER                           │
├─────────────────────────────────────────────────────────────────┤
│  CRYPTO (Binance)          │  EQUITIES (NSE)    │  COMMODITIES  │
│  ─────────────────         │  ─────────────     │  (MCX)        │
│  • 3 Strategies            │  • Research DB     │  • Trend      │
│  • Hawkes + OFI            │  • 14 Stocks       │  • 6 Symbols  │
│  • 24/7 WebSocket          │  • Backtest Engine │  • Future     │
└─────────────────────────────────────────────────────────────────┘
                              │
                    ┌─────────┴─────────┐
                    │  UNIFIED DATABASE │
                    │  (SQLite + WAL)   │
                    └────────┬──────────┘
                             │
                    ┌────────┴────────┐
                    │  ANALYSIS & UI  │
                    │  • FastAPI Dash │
                    │  • Reports      │
                    │  • systemd      │
                    └─────────────────┘
```

---

## 📦 Deliverables Summary

### 1. Core Trading Engine (`src/`)
| Component | File | Description |
|-----------|------|-------------|
| **Config** | `src/config.py` | Pydantic Settings with validation, live trading gates |
| **Feeds** | `src/feeds/binance_ws.py` | Binance WebSocket (liquidations, depth, aggTrades) |
| **Signals** | `src/signals/hawkes.py` | Dual-sided O(1) recursive Hawkes process |
| **Signals** | `src/signals/ofi.py` | Multi-level OFI with exponential decay |
| **Strategy** | `src/strategy/probability.py` | Logistic signal engine with gates |
| **Execution** | `src/execution/paper_broker.py` | Realistic paper trading (latency, book-sweep, fees) |
| **Dashboard** | `src/dashboard/server.py` | FastAPI + WebSocket real-time dashboard |
| **Main** | `src/main.py` | Orchestrator with replay mode support |

### 2. Multi-Strategy Framework (`scripts/`)
| Script | Purpose |
|--------|---------|
| `multi_strategy_runner.py` | Run all 5 crypto strategies simultaneously with unified DB |
| `run_comprehensive_backtest.py` | Backtest on recorded/realistic data with cascade injection |
| `analyze_performance.py` | Generate markdown/JSON/CSV reports with 8 analysis views |
| `equity_research.py` | **NEW** Complete equity research pipeline (screen → setup → backtest) |
| `generate_realistic_backtest_data.py` | Generate synthetic market data with Hawkes-like cascades |
| `record_ticks.py` | Record live Binance data for replay |
| `calibrate_hawkes.py` | Monthly MLE calibration of Hawkes parameters |

### 3. 5 Crypto Strategies (`strategies/`)
| Strategy | Mode | Symbols | Key Params | Target |
|----------|------|---------|------------|--------|
| **Momentum_Aggressive** | Momentum | BTC, ETH | Cascade: 2.0x, Hold: 3m | High freq, quick scalps |
| **Reversion_Conservative** | Reversion | SOL, BNB | Cascade: 5.0x, Hold: 10m | Fade cascades |
| **Hawkes_Only_Pure** | Momentum | BTC, ETH, SOL | OFI: OFF, Hold: 2m | Pure Hawkes alpha test |
| **Equity_Mean_Reversion** | Reversion | 7 NSE stocks | Hold: 15m, INR | Requires NSE feed |
| **Commodity_Trend** | Momentum | 6 MCX | Hold: 30m, INR | Requires MCX feed |

### 4. Equity Research System (`scripts/equity_research.py`)
**NEW** - Complete pipeline for ₹2,000 capital growth investing:
- **14 Stock Universe**: Large/Mid/Small cap across sectors
- **Fundamental Scoring**: Growth (35%), Value (25%), Quality (25%), Momentum (15%)
- **Technical Engine**: 30-day snapshots with RSI, MACD, Bollinger, Supertrend
- **Setup Generator**: Breakout/Pullback/Momentum/Turnaround classification
- **Backtest Engine**: Realistic simulation with fees, slippage, force-close
- **Risk Management**: 2% risk/trade, 20% max position, 20-day max hold

### 5. Systemd Deployment (`deploy/`)
| Service | Memory | CPU | Purpose |
|---------|--------|-----|---------|
| `liquidation-hunter-user.service` | 2GB | 50% | Legacy combined |
| `strategy_1_momentum_aggressive.service` | 1.5GB | 30% | Crypto Strategy 1 |
| `strategy_2_reversion_conservative.service` | 1.5GB | 30% | Crypto Strategy 2 |
| `strategy_3_hawkes_only.service` | 1.5GB | 30% | Crypto Strategy 3 |
| `strategy_4_equity_mean_reversion.service` | 1.5GB | 30% | Equity Strategy 4 |
| `strategy_5_commodity_trend.service` | 1.5GB | 30% | Commodity Strategy 5 |

**Management**: `bash scripts/manage_strategies.sh [start|stop|restart|status|logs|enable]`

### 6. Database Schema
**Unified Crypto Schema** (`scripts/unified_schema.sql`):
- `strategies`, `strategy_runs`, `trades`, `signals`, `equity_curve`, `market_snapshots`
- 5 Analytics Views: `v_strategy_performance`, `v_symbol_performance`, `v_run_details`, `v_time_of_day_performance`, `v_hold_time_performance`

**Equity Research Schema** (embedded in `equity_research.py`):
- `companies`, `technicals`, `trade_setups`, `backtest_trades`, `portfolio_snapshots`, `watchlist`, `research_notes`

### 7. Documentation (`docs/`)
| File | Content |
|------|---------|
| `ARCHITECTURE.md` | System design, data flow, components |
| `STRATEGIES.md` | Detailed strategy configs, comparison matrix |
| `DEPLOYMENT.md` | Systemd, Docker, monitoring, backup, troubleshooting |
| `ANALYSIS.md` | Performance metrics, SQL queries, benchmarks |
| `OPERATIONS.md` | Daily/weekly/monthly runbooks, incident response |
| `THINKING_PATTERNS.md` | 10 design patterns, anti-patterns, future ideas |
| `EQUITY_BACKTEST_REPORT.md` | **NEW** Evidential equity backtest report |
| `BACKTEST_EVIDENTIAL_REPORT.md` | Evidential crypto backtest report |

---

## 🎯 Performance Targets & Results

### Crypto Backtest (4h realistic data)
| Strategy | Trades | Win Rate | Net PnL | Monthly Est. |
|----------|--------|----------|---------|--------------|
| Momentum_Aggressive | 1 | 100% | +₹60 | ₹450 |
| Hawkes_Only_Pure | 3 | 66.7% | -₹62 | -₹465 |
| **Combined** | **4** | **75%** | **+₹14** | **₹105** |

### Equity Backtest (4 days, 14 stocks)
| Metric | Value |
|--------|-------|
| **Total Trades** | 4 |
| **Win Rate** | 75% |
| **Net PnL** | ₹165 |
| **Return** | 8.25% (4 days) |
| **Monthly Extrapolation** | **₹165** ✅ |

### Top Equity Candidates
| Rank | Symbol | Score | Setup | Conviction |
|------|--------|-------|-------|------------|
| 1 | COALINDIA | 72.8 | MOMENTUM | MEDIUM |
| 2 | TCS | 72.1 | MOMENTUM | MEDIUM |
| 3 | TRENT | 66.2 | MOMENTUM | MEDIUM |
| 4 | DMART | 65.7 | MOMENTUM | MEDIUM |
| 5 | HDFCBANK | 65.3 | TURNAROUND | MEDIUM |

---

## 💰 Capital Allocation Plan (₹2,000 per Strategy)

### Recommended Portfolio per Strategy
| Strategy | Core (60%) | Satellite (30%) | Speculative (10%) |
|----------|------------|-----------------|-------------------|
| **Crypto** | BTC/ETH momentum | SOL/BNB reversion | Hawkes-only test |
| **Equity** | TCS, HDFC, COALINDIA | TRENT, HINDALCO | JSWSTEEL |
| **Commodity** | GOLD, SILVER trend | CRUDEOIL momentum | COPPER/ZINC MR |

### Risk Parameters (Per Strategy)
| Parameter | Value |
|-----------|-------|
| Risk per trade | 2% (crypto) / 1-2% (equity) |
| Max position | 20% of capital |
| Max concurrent | 3-5 positions |
| Daily loss limit | 2-5% (kill switch) |
| Max hold | 2-30 minutes (crypto) / 20 days (equity) |
| Re-entry cooldown | 10s-3min |

---

## 🚀 Quick Start Commands

```bash
# 1. Install systemd services (run once)
bash scripts/install_services.sh

# 2. Start all strategies
bash scripts/manage_strategies.sh start

# 3. Enable auto-start on boot
bash scripts/manage_strategies.sh enable

# 4. Run crypto backtest
python -m scripts.run_comprehensive_backtest --replay-file data/backtest_4h_realistic.jsonl --replay-speed 2000

# 5. Run equity research pipeline
python -m scripts.equity_research

# 6. Generate performance report
python -m scripts.analyze_performance --summary --format markdown

# 7. Run unified launcher
python -m scripts.run_all_strategies --mode all
```

---

## 📊 Dashboard Access

| Strategy | Port | URL |
|----------|------|-----|
| Main (legacy) | 8000 | http://localhost:8000 |
| Momentum_Aggressive | 8001 | http://localhost:8001 |
| Reversion_Conservative | 8002 | http://localhost:8002 |
| Hawkes_Only_Pure | 8003 | http://localhost:8003 |
| Equity_Mean_Reversion | 8004 | http://localhost:8004 |
| Commodity_Trend | 8005 | http://localhost:8005 |

---

## 🔧 Live Trading Checklist

- [ ] 2+ weeks paper trading with consistent profits
- [ ] Testnet validation on Binance/Delta
- [ ] `ALLOW_LIVE_TRADING=true` in `.env`
- [ ] `LIVE_CONFIRM=I_UNDERSTAND_REAL_MONEY`
- [ ] `MAX_LIVE_NOTIONAL_USD=1000` (start small)
- [ ] Live API keys configured
- [ ] Kill-switch tested
- [ ] Manual halt procedure verified
- [ ] Monitoring alerts configured

---

## 📈 Next Development Priorities

| Priority | Task | Effort |
|----------|------|--------|
| **HIGH** | Add NSE/MCX live data feeds (Kite/Alpha Vantage) | 1 week |
| **HIGH** | Implement ML-based setup scoring (XGBoost) | 2 weeks |
| **MEDIUM** | Options hedging for downside protection | 2 weeks |
| **MEDIUM** | PostgreSQL migration for concurrent access | 1 week |
| **LOW** | Mobile push notifications for setups | 1 week |
| **LOW** | Portfolio optimization (Kelly/Markowitz) | 2 weeks |

---

## 🔐 Security & Privacy

- ✅ All API keys in `.env` (gitignored)
- ✅ Strategy configs use `test` placeholders
- ✅ Systemd: `NoNewPrivileges=yes`, `PrivateTmp=yes`
- ✅ Resource limits prevent resource exhaustion
- ✅ Database: WAL mode, foreign keys, indexes
- ✅ Live trading requires explicit confirmation

---

*Generated: 2026-12-19*  
*Liquidation Hunter v1.0 - Multi-Asset Trading Framework*