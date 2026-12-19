# Liquidation Hunter - Architecture Documentation

## Overview

Liquidation Hunter is a production-grade crypto liquidation cascade detection and paper trading system. It implements dual-sided recursive Hawkes processes combined with multi-level Order Flow Imbalance (OFI) for real-time signal generation.

## System Architecture

```
┌─────────────────┐     ┌──────────────────┐     ┌─────────────────┐
│  Binance WS     │────▶│  Hawkes Tracker  │────▶│  Signal Engine  │
│  (Liqs, Depth,  │     │  (λ_long, λ_short)│     │  (P(Up), Edge)  │
│   AggTrades)    │     └────────┬─────────┘     └────────┬────────┘
└─────────────────┘              │                      │
                                 ▼                      ▼
                        ┌──────────────────┐     ┌─────────────────┐
                        │  OFI Calculator  │     │  Paper Broker   │
                        │  (Multi-level)   │     │  (250ms latency,│
                        └──────────────────┘     │   Book sweep)   │
                                                 └────────┬────────┘
                                                          │
                              ┌───────────────────────────┘
                              ▼
                        ┌──────────────────┐
                        │  SQLite + Dashboard│
                        │  (FastAPI + WS)   │
                        └──────────────────┘
```

## Core Components

### 1. Data Feeds (`src/feeds/`)
- **BinanceWSClient**: WebSocket client for Binance Futures
  - Liquidation streams (`!forceOrder@arr`)
  - Depth streams (`<symbol>@depth20@100ms`)
  - AggTrade streams (`<symbol>@aggTrade`)
- **ReplayFeed**: Deterministic replay from recorded JSONL data

### 2. Signal Processing (`src/signals/`)
- **Hawkes Process** (`hawkes.py`): Dual-sided recursive O(1) trackers
  - `lambda_long`: Long liquidation intensity (sell pressure)
  - `lambda_short`: Short liquidation intensity (buy pressure)
  - `lambda_net`: Directional bias
  - Stationarity constraint: α/β < 1
- **OFI Calculator** (`ofi.py`): Multi-level Order Flow Imbalance
  - Exponential depth weighting: wᵢ = exp(-decay × i)
  - Event-based OFI (Cont-Kukanov-Stoikov) supported

### 3. Strategy Engine (`src/strategy/`)
- **SignalEngine** (`probability.py`): Logistic probability model
  - P(Up) = σ(w₀ + w₁·λ_net + w₂·OFI + w₃·log(cascade_ratio))
  - Configurable thresholds: cascade, OFI, edge
  - Cooldown and position limits

### 4. Execution (`src/execution/`)
- **PaperBroker** (`paper_broker.py`): Realistic simulation
  - Configurable latency (default 250ms)
  - L2 book-sweep slippage
  - Taker fees (0.05% default)
  - Stop-loss / Take-profit
  - Kill-switch integration
- **BinanceTestnetBroker**: Binance Futures Testnet REST adapter
- **DeltaIndiaBroker**: Delta Exchange India adapter

### 5. Dashboard (`src/dashboard/`)
- **FastAPI + WebSocket** backend
- **Chart.js** frontend (single-file HTML)
- Real-time updates: equity, signals, positions, Hawkes/OFI charts

### 6. Data Persistence
- **SQLite** with WAL mode
- Unified schema for multi-strategy tracking
- Tables: strategies, runs, trades, signals, equity_curve, market_snapshots

## Multi-Strategy Framework

### 5 Pre-configured Strategies

| Strategy | Mode | Symbols | Key Characteristics |
|----------|------|---------|---------------------|
| Momentum_Aggressive | Momentum | BTCUSDT, ETHUSDT | Low thresholds, fast exits (3m), high freq |
| Reversion_Conservative | Reversion | SOLUSDT, BNBUSDT | High thresholds, slow exits (10m), strict |
| Hawkes_Only_Pure | Momentum | BTCUSDT, ETHUSDT, SOLUSDT | No OFI filter, pure intensity, 2m hold |
| Equity_Mean_Reversion | Reversion | 7 NSE large-caps | NSE equities, 15m hold, lower risk |
| Commodity_Trend_Follower | Momentum | 6 MCX commodities | Trend following, 30m hold |

### Resource Limits (per strategy)
- **Memory**: High=1GB, Max=1.5GB, Swap=0
- **CPU**: 30% quota per strategy
- **Total**: ~1.5 CPU cores, ~7.5GB RAM for all 5

## Data Flow

```
WebSocket Message
       │
       ▼
┌──────────────────┐
│  Liquidation     │──▶ Hawkes Tracker (O(1) recursive update)
│  Event           │     │
└──────────────────┘     ▼
                         λ_long / λ_short / λ_net
       │                       │
       ▼                       ▼
┌──────────────────┐    ┌──────────────────┐
│  Depth Event     │    │  Signal Engine   │
│  (Order Book)    │    │  (Logistic Model)│
└────────┬─────────┘    └────────┬─────────┘
         │                       │
         ▼                       ▼
┌──────────────────┐    ┌──────────────────┐
│  OFI Calculator  │    │  Trade Signal    │
│  (Multi-level)   │    │  (LONG/SHORT)    │
└────────┬─────────┘    └────────┬─────────┘
         │                       │
         └───────────┬───────────┘
                     ▼
            ┌──────────────────┐
            │  Paper Broker    │
            │  (Latency + Book │
            │   Sweep Fill)    │
            └────────┬─────────┘
                     │
                     ▼
            ┌──────────────────┐
            │  SQLite + WS     │
            │  Broadcast       │
            └──────────────────┘
```

## Configuration

All settings via `.env` files (per strategy):
- Execution mode: `paper` | `binance_testnet` | `delta` | `live`
- Hawkes params: `HAWKES_MU`, `HAWKES_ALPHA`, `HAWKES_BETA`
- OFI params: `OFI_LEVELS`, `OFI_DEPTH_DECAY`
- Strategy thresholds: `CASCADE_THRESHOLD`, `OFI_THRESHOLD`, `MIN_EDGE`
- Risk: `MAX_POSITION_USDT`, `MAX_DAILY_DRAWDOWN`, `MAX_HOLD_SECONDS`
- Paper: `PAPER_LATENCY_MS`, `TAKER_FEE_RATE`, `SLIPPAGE_MODEL`

## Calibration

Offline MLE calibration using L-BFGS-B:
```bash
python -m scripts.calibrate_hawkes --all --hours 2 --save
```
- Enforces stationarity (α/β < 1)
- Saves calibrated params to database
- Auto-loaded on restart

## Deployment

### Systemd User Services (Recommended)
```bash
bash scripts/install_services.sh
bash scripts/manage_strategies.sh start
bash scripts/manage_strategies.sh enable  # Auto-start on boot
```

### Docker
```bash
docker compose up -d --build
```

### Manual
```bash
python -m src.main                    # Single strategy
python -m scripts.multi_strategy_runner  # All 5 strategies
```

## Monitoring

- **Dashboard**: http://localhost:8000 (main) / 8001-8005 (per strategy)
- **Logs**: `journalctl --user -u <service> -f`
- **Analysis**: `python scripts/analyze_performance.py --summary`
- **Reports**: `python scripts/analyze_performance.py --format markdown`

## Safety Features

- **Kill-switch**: Daily drawdown limit (default 3-10%)
- **Position limits**: Max 3 concurrent positions
- **Cooldown**: Signal cooldown (10-120s)
- **Max hold**: Automatic exit after time limit
- **Spread filter**: Reject signals on wide spreads
- **Live gates**: Requires `ALLOW_LIVE_TRADING=true` + `LIVE_CONFIRM=I_UNDERSTAND_REAL_MONEY`

## Performance Tracking

Unified database (`data/unified_trades.db`) tracks:
- Every trade with PnL, fees, hold time, exit reason
- Every signal (executed or not) for quality analysis
- Equity curves per run
- Market snapshots for replay analysis
- Strategy parameter audit trail

Analysis views:
- `v_strategy_performance`: Per-strategy aggregate stats
- `v_symbol_performance`: Per-symbol stats across strategies
- `v_run_details`: Per-run detailed metrics
- `v_time_of_day_performance`: Hourly performance
- `v_hold_time_performance`: Hold time bucket analysis