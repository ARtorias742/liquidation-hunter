# Operations & Maintenance Guide

## Daily Operations

### Morning Checklist (Pre-Market)
```bash
# 1. Check all services running
bash scripts/manage_strategies.sh status

# 2. Verify no overnight errors
journalctl --user -u strategy_1_momentum_aggressive --since "8 hours ago" -p err
journalctl --user -u strategy_2_reversion_conservative --since "8 hours ago" -p err
# ... repeat for all 5

# 3. Check dashboard accessibility
curl -s http://localhost:8001/api/health | jq .status
curl -s http://localhost:8002/api/health | jq .status
# ... ports 8001-8005

# 4. Review yesterday's performance
python scripts/analyze_performance.py --summary

# 5. Check database integrity
sqlite3 data/unified_trades.db "PRAGMA integrity_check;"

# 6. Verify disk space
df -h /home/ubuntu/repos/liquidation-hunter
```

### During Market Hours
- Monitor dashboards for anomalies
- Watch for kill-switch triggers
- Check WebSocket connection stability
- Monitor memory/CPU usage

### Evening Checklist (Post-Market)
```bash
# 1. Generate daily report
python scripts/analyze_performance.py --format markdown \
  --output analysis/reports/daily_$(date +%Y%m%d).md

# 2. Backup database
cp data/unified_trades.db backups/unified_trades_$(date +%Y%m%d).db

# 3. Check for parameter drift
sqlite3 data/unified_trades.db "
SELECT * FROM strategy_parameters 
WHERE changed_at_ns > (strftime('%s', 'now', '-1 day') * 1e9);
"

# 4. Review kill-switch hits
sqlite3 data/unified_trades.db "
SELECT s.name, r.run_id, r.kill_switch_hit, r.max_drawdown_pct
FROM strategy_runs r
JOIN strategies s ON r.strategy_id = s.id
WHERE r.kill_switch_hit = 1 
  AND r.end_time_ns > (strftime('%s', 'now', '-1 day') * 1e9);
"
```

## Weekly Operations

### Monday: Deep Analysis
```bash
# Full weekly report
python scripts/analyze_performance.py --format markdown \
  --output analysis/reports/weekly_$(date +%Y%m%d).md

# Export trades for external analysis
python scripts/analyze_performance.py --export-csv

# Parameter sensitivity check
python scripts/analyze_performance.py --format json | \
  jq '.by_strategy[] | {strategy: .strategy_name, wr: .win_rate_pct, pf: .profit_factor}'
```

### Wednesday: Hawkes Calibration Check
```bash
# Check if recalibration needed (run monthly, but verify weekly)
python -m scripts.calibrate_hawkes --check-only --hours 168

# If alpha/beta changed significantly, schedule recalibration
```

### Friday: System Maintenance
```bash
# 1. Database maintenance
sqlite3 data/unified_trades.db "PRAGMA optimize; VACUUM; ANALYZE;"

# 2. Clean old market snapshots (keep 7 days)
sqlite3 data/unified_trades.db "
DELETE FROM market_snapshots 
WHERE timestamp_ns < (strftime('%s', 'now', '-7 days') * 1e9);
"

# 3. Rotate logs (systemd handles this, but verify)
journalctl --user --vacuum-time=7d

# 4. Update system packages (if needed)
sudo apt update && sudo apt upgrade -y

# 5. Restart services for fresh connections
bash scripts/manage_strategies.sh restart
```

## Monthly Operations

### 1st of Month: Full Recalibration
```bash
# Recalibrate Hawkes on 4 weeks of data
python -m scripts.calibrate_hawkes --all --hours 672 --save

# Verify new parameters loaded
sqlite3 data/unified_trades.db "
SELECT name, config_json FROM strategies;
"
```

### Performance Review Meeting
- Review each strategy's monthly PnL
- Compare vs benchmarks
- Identify top 3 improvement areas
- Plan parameter changes for next month

### Parameter Change Process
```bash
# 1. Document proposed change
echo "Strategy: Momentum_Aggressive
Parameter: CASCADE_THRESHOLD
Old: 2.0
New: 2.5
Reason: Reduce noise signals in low volatility
Date: $(date)
" >> docs/parameter_changes.log

# 2. Test in replay mode first
python -m src.main --replay data/recent_ticks.jsonl --replay-speed 100 \
  --config-overrides CASCADE_THRESHOLD=2.5

# 3. If replay looks good, update strategy config
sed -i 's/CASCADE_THRESHOLD=2.0/CASCADE_THRESHOLD=2.5/' strategies/strategy_1_momentum_aggressive.env

# 4. Restart affected strategy
systemctl --user restart strategy_1_momentum_aggressive

# 5. Record in database (auto-tracked via strategy_parameters table)
```

## Incident Response

### Kill-Switch Triggered
```bash
# 1. Identify affected strategy
journalctl --user -u strategy_1_momentum_aggressive | grep -i "kill.switch" | tail -5

# 2. Check current equity and drawdown
sqlite3 data/unified_trades.db "
SELECT s.name, r.end_equity, r.max_drawdown_pct, r.kill_switch_hit
FROM strategy_runs r
JOIN strategies s ON r.strategy_id = s.id
WHERE r.status = 'running' AND r.kill_switch_hit = 1;
"

# 3. Strategy auto-recovers at daily reset (midnight UTC)
#    OR manually restart for immediate recovery:
systemctl --user restart strategy_1_momentum_aggressive

# 4. Analyze cause: volatility spike? bad signal? connectivity?
```

### WebSocket Disconnection Storm
```bash
# 1. Check reconnection logs
journalctl --user -u strategy_1_momentum_aggressive | grep -i "reconnect\|disconnect" | tail -20

# 2. Check network connectivity
ping -c 5 fstream.binance.com
curl -v https://fstream.binance.com

# 3. If persistent, restart service
systemctl --user restart strategy_1_momentum_aggressive

# 4. Check Binance status page
# https://status.binance.com/
```

### High Memory Usage
```bash
# 1. Check current usage
systemctl --user show strategy_1_momentum_aggressive --property=MemoryCurrent,MemoryMax

# 2. If > 80% of MemoryMax, restart
systemctl --user restart strategy_1_momentum_aggressive

# 3. Investigate cause: market snapshot logging? memory leak?
#    Adjust: reduce market_snapshot frequency or disable
```

### Database Locked/Corrupted
```bash
# 1. Stop all services
bash scripts/manage_strategies.sh stop

# 2. Check for locks
lsof data/unified_trades.db

# 3. Run integrity check
sqlite3 data/unified_trades.db "PRAGMA integrity_check;"

# 4. If corrupted, recover
sqlite3 data/unified_trades.db ".recover" > recovered.sql
sqlite3 data/unified_trades_new.db < recovered.sql
mv data/unified_trades_new.db data/unified_trades.db

# 5. Restart services
bash scripts/manage_strategies.sh start
```

## Monitoring Dashboard

### Key Dashboards
| Dashboard | URL | Purpose |
|-----------|-----|---------|
| Strategy 1 | http://localhost:8001 | Momentum Aggressive |
| Strategy 2 | http://localhost:8002 | Reversion Conservative |
| Strategy 3 | http://localhost:8003 | Hawkes Only |
| Strategy 4 | http://localhost:8004 | Equity MR |
| Strategy 5 | http://localhost:8005 | Commodity Trend |

### Key Panels to Watch
1. **Equity Curve** - Should trend upward with controlled drawdowns
2. **Cascade Ratio** - Spikes indicate liquidation events
3. **OFI** - Extreme values confirm direction
4. **Open Positions** - Should not exceed MAX_OPEN_POSITIONS
5. **Signal Frequency** - Sudden changes indicate regime shift
6. **Latency** - WS message to signal time

### Alert Rules (Configure in Prometheus/Grafana if available)
```yaml
# Example alert rules
- alert: HighDrawdown
  expr: strategy_drawdown_pct > 0.08
  for: 1m
  labels:
    severity: critical
  annotations:
    summary: "Strategy {{ $labels.strategy }} drawdown > 8%"

- alert: KillSwitchHit
  expr: strategy_kill_switch_hit == 1
  for: 0m
  labels:
    severity: critical
  annotations:
    summary: "Kill switch triggered for {{ $labels.strategy }}"

- alert: NoTrades
  expr: rate(strategy_trades_total[1h]) < 0.1
  for: 2h
  labels:
    severity: warning
  annotations:
    summary: "Strategy {{ $labels.strategy }} low trade frequency"

- alert: HighMemory
  expr: process_resident_memory_bytes / process_memory_max_bytes > 0.85
  for: 5m
  labels:
    severity: warning
  annotations:
    summary: "Strategy {{ $labels.strategy }} memory > 85%"
```

## Backup Strategy

### Automated Daily Backup
Create `/home/ubuntu/repos/liquidation-hunter/scripts/backup_daily.sh`:
```bash
#!/bin/bash
set -e

BACKUP_DIR="/home/ubuntu/backups/liquidation-hunter"
DATE=$(date +%Y%m%d_%H%M%S)
mkdir -p "$BACKUP_DIR"

# Database backup
cp /home/ubuntu/repos/liquidation-hunter/data/unified_trades.db \
   "$BACKUP_DIR/unified_trades_$DATE.db"

# Config backup
tar -czf "$BACKUP_DIR/config_$DATE.tar.gz" \
   -C /home/ubuntu/repos/liquidation-hunter \
   .env strategies/*.env

# Keep last 30 days
find "$BACKUP_DIR" -name "*.db" -mtime +30 -delete
find "$BACKUP_DIR" -name "*.tar.gz" -mtime +30 -delete

# Upload to cloud (optional)
# aws s3 cp "$BACKUP_DIR/unified_trades_$DATE.db" s3://my-bucket/backups/
```

### Cron Entry
```bash
# Daily at 2 AM
0 2 * * * /home/ubuntu/repos/liquidation-hunter/scripts/backup_daily.sh >> /home/ubuntu/logs/backup.log 2>&1
```

### Disaster Recovery Test (Quarterly)
```bash
# 1. Provision fresh VPS
# 2. Install dependencies
# 3. Restore latest backup
# 4. Start services
# 5. Verify data integrity
# 6. Document RTO/RPO
```

## Capacity Planning

### Current Usage (5 Strategies)
| Resource | Current | Limit | Headroom |
|----------|---------|-------|----------|
| RAM | ~2.5 GB | 7.5 GB | 67% |
| CPU | ~0.8 cores | 1.5 cores | 47% |
| Disk (DB) | ~500 MB | 10 GB | 95% |
| Disk (Logs) | ~200 MB | 5 GB | 96% |
| Network | ~5 Mbps | 100 Mbps | 95% |

### Scaling Triggers
- **Add 6th strategy**: Need ~1.5 GB RAM, ~0.3 cores
- **Double symbols**: ~2x memory for Hawkes trackers
- **Add market snapshots**: +1-2 GB RAM, +5 GB disk/day
- **Live trading**: Same resources, lower latency tolerance

### Upgrade Path
1. **Vertical**: Larger VPS (4→8 cores, 8→16 GB RAM)
2. **Horizontal**: Separate VPS per strategy group
3. **Database**: Migrate to PostgreSQL for concurrent access
4. **Feed**: Dedicated market data VPS with cross-connect

## Security Operations

### Key Rotation (Monthly)
```bash
# 1. Generate new API keys on exchange
# 2. Update .env files
# 3. Restart affected services
systemctl --user restart strategy_1_momentum_aggressive
# ... etc

# 4. Verify connectivity
curl -s http://localhost:8001/api/health | jq .exchange_connected
```

### Access Audit (Weekly)
```bash
# Check who accessed the system
last | head -20
journalctl --user | grep -i "ssh\|login" | tail -20

# Check sudo usage
grep sudo /var/log/auth.log | tail -20
```

### Vulnerability Scan (Monthly)
```bash
# Python dependencies
pip audit

# System packages
apt list --upgradable 2>/dev/null | grep -i security

# Docker images (if using)
docker scan liquidation-hunter:latest
```

## Runbook: Strategy Underperformance

### Diagnosis Steps
1. **Check recent win rate** (last 100 trades)
   ```bash
   python scripts/analyze_performance.py --summary
   ```

2. **Compare by symbol** - is one symbol dragging it down?
   ```bash
   python scripts/analyze_performance.py --format json | jq '.by_symbol'
   ```

3. **Check exit reasons** - too many stop losses?
   ```bash
   python scripts/analyze_performance.py --format json | jq '.by_exit_reason'
   ```

4. **Check time of day** - trading during bad hours?
   ```bash
   python scripts/analyze_performance.py --format json | jq '.by_hour'
   ```

5. **Review signal quality** - low execution rate or edge?
   ```bash
   python scripts/analyze_performance.py --format json | jq '.signal_quality'
   ```

### Common Fixes
| Symptom | Likely Cause | Fix |
|---------|--------------|-----|
| Low WR, high freq | Noise signals | Increase CASCADE_THRESHOLD, OFI_THRESHOLD |
| Low WR, low freq | Missing moves | Decrease thresholds, check Hawkes params |
| High fees | Overtrading | Increase SIGNAL_COOLDOWN_SECONDS |
| Large losses | Stop loss too tight | Increase SL % or use ATR-based |
| Missed winners | Take profit too tight | Increase TP % or trailing stop |
| Kill-switch hits | Drawdown too high | Reduce RISK_PER_TRADE_PCT, MAX_POSITION |

### Escalation
If strategy underperforms for > 2 weeks:
1. Pause strategy: `systemctl --user stop strategy_X`
2. Deep replay analysis on last 30 days data
3. Parameter optimization via walk-forward
4. Redeploy with new config
5. Monitor closely for 1 week

---

*Operations Guide v1.0 - Part of Liquidation Hunter System*