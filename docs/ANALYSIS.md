# Performance Analysis Guide

## Overview

The unified database (`data/unified_trades.db`) tracks all trades, signals, equity curves, and market data across all 5 strategies. The analysis script (`scripts/analyze_performance.py`) generates comprehensive reports.

## Database Schema

### Core Tables
| Table | Purpose |
|-------|---------|
| `strategies` | Strategy definitions (5 pre-configured) |
| `strategy_runs` | Each execution session |
| `trades` | Every executed trade (entry/exit, PnL, fees) |
| `signals` | Every signal generated (executed or not) |
| `equity_curve` | Equity snapshots per run |
| `market_snapshots` | Market data at signal time (optional) |
| `strategy_parameters` | Parameter change audit trail |

### Analytics Views
| View | Description |
|------|-------------|
| `v_strategy_performance` | Aggregate stats per strategy |
| `v_symbol_performance` | Stats per symbol across strategies |
| `v_run_details` | Detailed per-run metrics |
| `v_time_of_day_performance` | Hourly (UTC) performance |
| `v_hold_time_performance` | Hold time bucket analysis |

## Running Analysis

### Quick Summary (Console)
```bash
python scripts/analyze_performance.py --summary
```

Output:
```
============================================================
PERFORMANCE SUMMARY
============================================================
Total Trades:     1,247
Win Rate:         54.3%
Total PnL:        12,450.75 INR
Net PnL (fees):   10,234.50 INR
Profit Factor:    1.85
Avg Hold:         4.2 min
Target Hit Rate:  62.5%

By Strategy:
------------------------------------------------------------
  Momentum_Aggressive       | Trades:  542 | WR:  56.1% | PnL:    5,234.50 | Avg:    9.66
  Reversion_Conservative    | Trades:  187 | WR:  62.0% | PnL:    3,124.80 | Avg:   16.71
  Hawkes_Only_Pure          | Trades:  398 | WR:  48.2% | PnL:   -1,234.20 | Avg:   -3.10
  Equity_Mean_Reversion     | Trades:   56 | WR:  58.9% | PnL:    2,876.40 | Avg:   51.36
  Commodity_Trend_Follower  | Trades:   64 | WR:  53.1% | PnL:    2,449.25 | Avg:   38.27
============================================================
```

### Full Markdown Report
```bash
python scripts/analyze_performance.py --format markdown
```
Saves to `analysis/reports/performance_report_YYYYMMDD_HHMMSS.md`

### JSON Report (Programmatic)
```bash
python scripts/analyze_performance.py --format json
```
Saves to `analysis/reports/performance_report_YYYYMMDD_HHMMSS.json`

### Export Trades to CSV
```bash
python scripts/analyze_performance.py --export-csv
```
Saves to `analysis/reports/trades_export_YYYYMMDD_HHMMSS.csv`

## Report Sections

### 1. Overall Performance
- Total trades, wins, losses
- Win rate, profit factor
- Net PnL after fees
- Average hold time
- Target hit rate (≥₹500 profit per run)

### 2. By Strategy
| Metric | Description |
|--------|-------------|
| Trades | Total closed trades |
| Wins/Losses | Count of profitable/losing trades |
| Win Rate | Percentage of winning trades |
| Total PnL | Gross profit/loss |
| Total Fees | Exchange fees paid |
| Avg PnL | Mean PnL per trade |
| Avg Hold | Mean hold time (minutes) |
| Best/Worst Trade | Extremes |

### 3. By Symbol
Performance aggregated across all strategies for each symbol.
- Identifies which symbols are most profitable
- Reveals strategy-symbol fit

### 4. By Exit Reason
| Exit Reason | Description |
|-------------|-------------|
| `STOP_LOSS` | Hit stop-loss (2% default) |
| `TAKE_PROFIT` | Hit take-profit (3% default) |
| `MAX_HOLD` | Time-based exit |
| `KILL_SWITCH` | Daily drawdown limit hit |
| `SIGNAL_REVERSAL` | Opposite signal received |

Shows which exit mechanisms contribute most to PnL.

### 5. By Hour (UTC)
- 24-hour performance breakdown
- Identifies best/worst trading hours
- Accounts for market session overlaps

### 6. By Hold Time
Buckets: `< 1m`, `1-5m`, `5-10m`, `10-30m`, `30-60m`, `> 1h`
- Reveals optimal hold duration
- Validates `MAX_HOLD_SECONDS` setting

### 7. Signal Quality
- Total signals vs executed
- Execution rate
- Average edge (executed vs not)
- Average cascade ratio / OFI for executed signals
- Helps tune thresholds

### 8. Run Details
Per-session breakdown with:
- Duration, start/end equity
- Return %, trade count, win rate
- Max drawdown, kill-switch hits
- Target hit (₹500 profit)

## Key Metrics Explained

### Win Rate
```
Win Rate = Winning Trades / Total Trades × 100
```
Target: > 50% for momentum, > 55% for reversion

### Profit Factor
```
Profit Factor = Gross Wins / |Gross Losses|
```
Target: > 1.5 (profitable), > 2.0 (robust)

### Net PnL
```
Net PnL = Total PnL - Total Fees
```
The true profit after exchange costs.

### Max Drawdown
```
Max Drawdown = Max(Peak Equity - Current Equity) / Peak Equity
```
Monitored per run; kill-switch triggers at threshold.

### Target Hit Rate
```
Target Hit Rate = Runs with PnL ≥ ₹500 / Total Runs × 100
```
Primary success metric for ₹2,000 capital / ₹500 target.

## Strategy-Specific Analysis

### Momentum Aggressive (Strategy 1)
**Expected**: High frequency, lower avg PnL, higher win rate
**Watch for**:
- Overtrading (cooldown too short)
- Slippage eating profits (latency too low)
- Kill-switch hits (drawdown too high)

### Reversion Conservative (Strategy 2)
**Expected**: Low frequency, higher avg PnL, high win rate
**Watch for**:
- Missing moves (thresholds too high)
- Late entries (cascade already exhausted)
- Opportunity cost (capital idle)

### Hawkes Only Pure (Strategy 3)
**Expected**: Very high frequency, tests pure Hawkes alpha
**Watch for**:
- Noise signals (no OFI filter)
- Fee drag (high frequency × fees)
- Model overfitting

### Equity Mean Reversion (Strategy 4)
**Expected**: Low frequency, longer holds, equity-specific
**Watch for**:
- NSE feed latency (simulated vs real)
- Corporate actions (splits, dividends)
- Lower liquidity vs crypto

### Commodity Trend Follower (Strategy 5)
**Expected**: Medium frequency, trend capture, longer holds
**Watch for**:
- Overnight gaps (MCX closes)
- Seasonal patterns (gold, crude)
- Margin changes

## Advanced Analysis

### Custom SQL Queries
```bash
# Connect to database
sqlite3 data/unified_trades.db

# Example: Best hour per strategy
SELECT s.name, strftime('%H', datetime(t.entry_time_ns/1e9, 'unixepoch')) as hour,
       COUNT(*) as trades, AVG(t.realized_pnl) as avg_pnl
FROM trades t
JOIN strategies s ON t.strategy_id = s.id
WHERE t.is_open = 0
GROUP BY s.name, hour
ORDER BY s.name, avg_pnl DESC;

# Example: Cascade ratio vs PnL
SELECT 
    CASE 
        WHEN sig.cascade_ratio < 2 THEN '< 2x'
        WHEN sig.cascade_ratio < 3 THEN '2-3x'
        WHEN sig.cascade_ratio < 5 THEN '3-5x'
        ELSE '> 5x'
    END as cascade_bucket,
    COUNT(*) as signals,
    AVG(t.realized_pnl) as avg_pnl
FROM signals sig
JOIN trades t ON sig.trade_id = t.trade_id
WHERE sig.executed = 1 AND t.is_open = 0
GROUP BY cascade_bucket;
```

### Python Analysis
```python
import sqlite3
import pandas as pd

conn = sqlite3.connect("data/unified_trades.db")

# Load trades
trades = pd.read_sql("""
    SELECT t.*, s.name as strategy
    FROM trades t
    JOIN strategies s ON t.strategy_id = s.id
    WHERE t.is_open = 0
""", conn)

# PnL distribution by strategy
import matplotlib.pyplot as plt
for strategy in trades['strategy'].unique():
    subset = trades[trades['strategy'] == strategy]
    plt.hist(subset['realized_pnl'], bins=50, alpha=0.5, label=strategy)
plt.legend()
plt.show()

# Rolling win rate
trades['win'] = trades['realized_pnl'] > 0
trades = trades.sort_values('entry_time_ns')
trades['rolling_wr'] = trades['win'].rolling(50).mean()
```

### Jupyter Notebook
Create `analysis/notebooks/deep_dive.ipynb`:
```python
# Full exploratory analysis
# Factor analysis: cascade_ratio, OFI, lambda_net vs PnL
# Regime detection: volatility, trend vs performance
# Parameter sensitivity: sweep thresholds
```

## Automated Reporting

### Daily Report (Cron)
```bash
# Add to crontab
0 6 * * * cd /home/ubuntu/repos/liquidation-hunter && \
  python scripts/analyze_performance.py --format markdown \
  --output analysis/reports/daily_$(date +\%Y\%m\%d).md
```

### Weekly Summary
```bash
# Weekly aggregated report
python scripts/analyze_performance.py --format json | \
  jq '.by_strategy[] | {strategy: .strategy_name, week_pnl: .total_pnl, week_wr: .win_rate_pct}'
```

### Alert on Degradation
```python
# scripts/alert_on_drawdown.py
import sqlite3

conn = sqlite3.connect("data/unified_trades.db")
# Check last 24h performance per strategy
# Alert if drawdown > 5% or win rate < 40%
```

## Performance Benchmarks

### Target Metrics (₹2,000 capital, ₹500 target)

| Strategy | Target Trades/Day | Target Win Rate | Target Net PnL/Day | Max DD |
|----------|-------------------|-----------------|-------------------|--------|
| Momentum Aggressive | 30-80 | 55-60% | ₹200-500 | < 8% |
| Reversion Conservative | 5-15 | 60-65% | ₹100-300 | < 4% |
| Hawkes Only Pure | 50-150 | 50-55% | ₹100-400 | < 6% |
| Equity Mean Reversion | 3-10 | 55-60% | ₹150-400 | < 3% |
| Commodity Trend | 5-20 | 50-55% | ₹150-350 | < 4% |

### Red Flags
- Win rate < 45% for > 1 week
- Profit factor < 1.2
- Kill-switch hit > 2x/week
- Avg hold time >> MAX_HOLD_SECONDS
- Slippage > 2× expected

## Continuous Improvement Loop

1. **Collect** (24/7 paper trading)
2. **Analyze** (daily/weekly reports)
3. **Identify** (worst performing strategy/symbol/hour)
4. **Hypothesize** (parameter change, new filter)
5. **Test** (replay mode with historical data)
6. **Deploy** (update strategy config, restart)
7. **Monitor** (verify improvement)

### Parameter Tuning Priority
1. `CASCADE_THRESHOLD` - Primary signal filter
2. `OFI_THRESHOLD` - Confirmation quality
3. `MIN_EDGE` - Fee/profit buffer
4. `MAX_HOLD_SECONDS` - Exit timing
5. `SIGNAL_COOLDOWN_SECONDS` - Frequency control
6. `HAWKES_ALPHA/BETA` - Sensitivity (recalibrate monthly)

### Calibration Schedule
```bash
# Monthly Hawkes recalibration
python -m scripts.calibrate_hawkes --all --hours 168 --save  # 1 week data
```

## Data Retention

| Data Type | Retention | Cleanup |
|-----------|-----------|---------|
| Trades | Permanent | Manual archive |
| Signals | 90 days | Auto (cron) |
| Equity Curve | 90 days | Auto |
| Market Snapshots | 7 days | Auto (high volume) |
| Logs | 7 days | systemd journal |

```bash
# Cleanup old signals (keep 90 days)
sqlite3 data/unified_trades.db "
DELETE FROM signals 
WHERE timestamp_ns < (strftime('%s', 'now', '-90 days') * 1e9);
"
```

## Sharing Results

### Export for External Analysis
```bash
# Full trades CSV
python scripts/analyze_performance.py --export-csv

# Strategy summary JSON
python scripts/analyze_performance.py --format json | \
  jq '.by_strategy' > strategy_summary.json
```

### Generate Presentation Charts
```python
# analysis/notebooks/charts.py
import pandas as pd
import plotly.express as px

# Equity curves
# Win rate heatmaps
# PnL distributions
# Parameter sensitivity
```

---

*Analysis framework version 1.0 - Part of Liquidation Hunter multi-strategy system*