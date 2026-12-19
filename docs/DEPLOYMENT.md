# Deployment Guide

## Quick Start

### 1. Prerequisites
- Ubuntu 22.04+ / Debian 12+
- Python 3.12+
- 8GB+ RAM (for all 5 strategies)
- 2+ CPU cores
- Internet connection for Binance WebSocket

### 2. Installation
```bash
# Clone repository
git clone https://github.com/your-org/liquidation-hunter.git
cd liquidation-hunter

# Create virtual environment
python3.12 -m venv .venv
source .venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Configure environment
cp .env.example .env
# Edit .env with your settings (paper mode works without API keys)

# Initialize database
python -c "from src.config import get_settings; print('Config OK')"
```

### 3. Run Single Strategy (Development)
```bash
# Main strategy (default config)
python -m src.main

# With specific strategy config
ENV_FILE=strategies/strategy_1_momentum_aggressive.env python -m src.main

# Replay mode for backtesting
python -m src.main --replay fixtures/sample.jsonl --replay-speed 100.0

# Config validation only
python -m src.main --config-check
```

### 4. Run All 5 Strategies (Production)

#### Option A: Multi-Strategy Runner (Single Process)
```bash
# Run all strategies in one process
python -m scripts.multi_strategy_runner

# Run for specific duration (testing)
python -m scripts.multi_strategy_runner --duration 3600
```

#### Option B: Systemd User Services (Recommended for 24/7)
```bash
# Install service files
bash scripts/install_services.sh

# Start all strategies
bash scripts/manage_strategies.sh start

# Enable auto-start on boot
bash scripts/manage_strategies.sh enable

# Check status
bash scripts/manage_strategies.sh status

# View logs
bash scripts/manage_strategies.sh logs strategy_1_momentum_aggressive.service
```

#### Option C: Docker
```bash
# Build and start
docker compose up -d --build

# View logs
docker compose logs -f

# Stop
docker compose down
```

## Systemd Service Details

### Resource Limits (Per Strategy)
| Resource | Limit |
|----------|-------|
| MemoryHigh | 1 GB |
| MemoryMax | 1.5 GB |
| MemorySwapMax | 0 (no swap) |
| CPUQuota | 30% (per strategy) |

### Total System Resources (5 Strategies)
| Resource | Total |
|----------|-------|
| Memory | ~7.5 GB max |
| CPU | ~1.5 cores |
| Disk | ~1 GB (databases + logs) |

### Service Files
- `liquidation-hunter-user.service` - Main combined service (legacy)
- `strategy_1_momentum_aggressive.service` - Strategy 1
- `strategy_2_reversion_conservative.service` - Strategy 2
- `strategy_3_hawkes_only.service` - Strategy 3
- `strategy_4_equity_mean_reversion.service` - Strategy 4
- `strategy_5_commodity_trend.service` - Strategy 5

### Management Commands
```bash
# Start all
systemctl --user start liquidation-hunter-user.service strategy_1_momentum_aggressive.service strategy_2_reversion_conservative.service strategy_3_hawkes_only.service strategy_4_equity_mean_reversion.service strategy_5_commodity_trend.service

# Stop all
systemctl --user stop liquidation-hunter-user.service strategy_1_momentum_aggressive.service strategy_2_reversion_conservative.service strategy_3_hawkes_only.service strategy_4_equity_mean_reversion.service strategy_5_commodity_trend.service

# Restart all
systemctl --user restart liquidation-hunter-user.service strategy_1_momentum_aggressive.service strategy_2_reversion_conservative.service strategy_3_hawkes_only.service strategy_4_equity_mean_reversion.service strategy_5_commodity_trend.service

# Enable on boot
systemctl --user enable liquidation-hunter-user.service strategy_1_momentum_aggressive.service strategy_2_reversion_conservative.service strategy_3_hawkes_only.service strategy_4_equity_mean_reversion.service strategy_5_commodity_trend.service
loginctl enable-linger ubuntu  # Required for user services on boot

# View logs
journalctl --user -u strategy_1_momentum_aggressive -f
journalctl --user -u strategy_2_reversion_conservative -f
# ... etc

# Check resource usage
systemctl --user show strategy_1_momentum_aggressive --property=MemoryCurrent,MemoryMax,CPUQuotaPerSecUSec
```

## Dashboard Access

Each strategy runs its own dashboard on a different port:

| Strategy | Port | URL |
|----------|------|-----|
| Main (legacy) | 8000 | http://localhost:8000 |
| Momentum Aggressive | 8001 | http://localhost:8001 |
| Reversion Conservative | 8002 | http://localhost:8002 |
| Hawkes Only | 8003 | http://localhost:8003 |
| Equity Mean Reversion | 8004 | http://localhost:8004 |
| Commodity Trend | 8005 | http://localhost:8005 |

### Dashboard Features
- **Overview**: Equity curve, cascade alerts, symbol summary
- **Hawkes**: λ_long, λ_short, λ_net, cascade ratio charts
- **OFI**: Order flow imbalance with order book depth
- **Signals**: Recent trade signals with all decision factors
- **Positions**: Open positions with unrealized PnL, SL/TP
- **Performance**: Win rate, PnL distribution, cumulative returns

## Configuration

### Main Config (`.env`)
```env
EXECUTION_MODE=paper
SYMBOLS=BTCUSDT,ETHUSDT,SOLUSDT
HAWKES_MU=0.001
HAWKES_ALPHA=0.0005
HAWKES_BETA=0.1
CASCADE_THRESHOLD=3.0
OFI_THRESHOLD=0.15
MIN_EDGE=0.005
MAX_POSITION_USDT=5000
MAX_DAILY_DRAWDOWN=0.05
PAPER_LATENCY_MS=250
DATABASE_PATH=data/trades.db
```

### Per-Strategy Configs
Each strategy has its own `.env` file in `strategies/`:
- `strategy_1_momentum_aggressive.env`
- `strategy_2_reversion_conservative.env`
- `strategy_3_hawkes_only.env`
- `strategy_4_equity_mean_reversion.env`
- `strategy_5_commodity_trend.env`

## Live Trading Setup

### Prerequisites
- Testnet validation: **Minimum 2 weeks** consistent results
- API keys for exchange (Binance Testnet / Delta Exchange India)
- Understanding of risks

### Binance Testnet
```bash
# Get testnet keys: https://testnet.binancefuture.com
# Edit .env or strategy config:
BINANCE_API_KEY=your_testnet_key
BINANCE_API_SECRET=your_testnet_secret
EXECUTION_MODE=binance_testnet
```

### Delta Exchange India Testnet
```bash
# Get testnet keys: https://testnet.delta.exchange
DELTA_ENV=testnet
DELTA_API_KEY=your_testnet_key
DELTA_API_SECRET=your_testnet_secret
DELTA_PASSPHRASE=your_passphrase
EXECUTION_MODE=delta
```

### Live Trading (DANGEROUS)
```bash
# REQUIRED - all must be set:
ALLOW_LIVE_TRADING=true
LIVE_CONFIRM=I_UNDERSTAND_REAL_MONEY
MAX_LIVE_NOTIONAL_USD=1000  # Start small!
DELTA_ENV=live  # or binance live
EXECUTION_MODE=live  # or delta

# Live API keys
DELTA_API_KEY=your_live_key
DELTA_API_SECRET=your_live_secret
# ... or Binance live keys
```

> ⚠️ **NEVER SKIP TESTNET VALIDATION**. Paper and testnet fills are optimistic.

## Monitoring & Alerting

### Health Checks
```bash
# Service health
systemctl --user is-active strategy_1_momentum_aggressive

# Dashboard health
curl -s http://localhost:8001/api/health | jq .

# Database integrity
sqlite3 data/unified_trades.db "PRAGMA integrity_check;"
```

### Key Metrics to Monitor
- **Equity curve**: Daily PnL, drawdown
- **Win rate**: Per strategy, per symbol
- **Kill-switch hits**: Should be rare
- **Latency**: WebSocket message delay
- **Fill quality**: Slippage vs expected
- **Signal quality**: Execution rate, edge distribution

### Log Analysis
```bash
# Errors only
journalctl --user -u strategy_1_momentum_aggressive -p err

# Last hour
journalctl --user -u strategy_1_momentum_aggressive --since "1 hour ago"

# Follow live
journalctl --user -u strategy_1_momentum_aggressive -f
```

## Backup & Recovery

### Database Backup
```bash
# Backup unified database
cp data/unified_trades.db backups/unified_trades_$(date +%Y%m%d_%H%M%S).db

# Backup individual strategy DBs
cp data/strategy_*.db backups/

# Automated daily backup (cron)
0 2 * * * /home/ubuntu/repos/liquidation-hunter/scripts/backup_db.sh
```

### Configuration Backup
```bash
# Backup all configs
tar -czf backups/config_$(date +%Y%m%d).tar.gz .env strategies/*.env
```

### Restore
```bash
# Stop services first
bash scripts/manage_strategies.sh stop

# Restore database
cp backups/unified_trades_20240115_020000.db data/unified_trades.db

# Restart
bash scripts/manage_strategies.sh start
```

## Troubleshooting

### Common Issues

#### Port Already in Use
```bash
# Find process on port 8001
ss -ltnp | grep 8001
kill <PID>
```

#### WebSocket Connection Failed
```bash
# Check network connectivity
curl -v https://fstream.binance.com

# Check logs for reconnection attempts
journalctl --user -u strategy_1_momentum_aggressive | grep -i "reconnect\|connect"
```

#### High Memory Usage
```bash
# Check current usage
systemctl --user show strategy_1_momentum_aggressive --property=MemoryCurrent

# Restart if near limit
systemctl --user restart strategy_1_momentum_aggressive
```

#### Kill-Switch Triggered
```bash
# Check logs for kill-switch
journalctl --user -u strategy_1_momentum_aggressive | grep -i "kill.switch"

# Strategy auto-recovers next day (daily reset)
# Or manually reset by restarting
systemctl --user restart strategy_1_momentum_aggressive
```

#### Database Locked
```bash
# Check for stale processes
lsof data/unified_trades.db

# Kill and recover
sqlite3 data/unified_trades.db ".recover" > recovered.sql
sqlite3 data/unified_trades_new.db < recovered.sql
mv data/unified_trades_new.db data/unified_trades.db
```

## Performance Tuning

### For Higher Frequency
- Reduce `PAPER_LATENCY_MS` (50-100ms)
- Reduce `SIGNAL_COOLDOWN_SECONDS`
- Increase `MAX_OPEN_POSITIONS`
- Use faster VPS (closer to Binance)

### For Lower Resource Usage
- Increase `PAPER_LATENCY_MS` (500ms+)
- Reduce `OFI_LEVELS` (5-10)
- Reduce symbols per strategy
- Increase `SIGNAL_COOLDOWN_SECONDS`

### Database Optimization
```sql
-- Run periodically
PRAGMA optimize;
VACUUM;
ANALYZE;
```

## Security Checklist

- [ ] `.env` files not committed to git
- [ ] API keys only in environment files
- [ ] `ALLOW_LIVE_TRADING=false` by default
- [ ] Systemd services run as non-root user
- [ ] `NoNewPrivileges=yes` in service files
- [ ] `PrivateTmp=yes` for isolation
- [ ] Firewall: Only allow dashboard ports locally
- [ ] Regular key rotation for live APIs
- [ ] Monitor for unexpected equity changes

## Scaling Considerations

### Horizontal Scaling
- Run strategies on separate VPS instances
- Use shared database (PostgreSQL) for unified tracking
- Load balance dashboard behind nginx

### Vertical Scaling
- Increase CPU/RAM for more symbols
- Use SSD for database I/O
- Optimize Hawkes calculation (already O(1))

### Multi-Exchange
- Add new feed adapters in `src/feeds/`
- Add new broker adapters in `src/execution/`
- Configure per-exchange symbol mapping