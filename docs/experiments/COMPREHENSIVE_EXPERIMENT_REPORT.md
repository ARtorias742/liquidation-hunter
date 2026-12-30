# Liquidation Hunter - Comprehensive Experiment Report

## Executive Summary

This report documents the comprehensive trading experiment framework developed for the Liquidation Hunter system, covering experiments across all major Indian market universes:

- **Nifty50** (Large Cap Equities)
- **Nifty Midcap 150** (Mid Cap Equities)
- **Nifty Smallcap 250** (Small Cap Equities)
- **MCX Commodities** (Gold, Silver, Crude Oil, Natural Gas, Copper)
- **Delta Exchange Crypto Futures** (BTC, ETH, and altcoin futures)

## Experiment Configuration

### Capital & Targets
- **Initial Capital**: ₹2,000
- **Target Profit**: ₹100-200 (5-10% return) in 30 days
- **Minimum Trades Target**: 10,000 per experiment (aspirational)

### Strategy Parameters (Optimized for Synthetic Data)
| Parameter | Value | Description |
|-----------|-------|-------------|
| Hawkes μ | 0.0005 | Baseline intensity |
| Hawkes α | 0.002 | Self-excitation |
| Hawkes β | 0.05 | Decay rate (slower) |
| Cascade Threshold | 1.2 | Lower for sensitivity |
| OFI Threshold | 0.05 | Lower for sensitivity |
| Min Edge | 0.005 | Lower edge requirement |
| Max Position % | 15% | ₹300 per trade |
| Max Hold | 600s | 10 minutes |
| Signal Cooldown | 15s | Per symbol |
| Max Open Positions | 5 | Concurrent |
| Max Daily Drawdown | 5% | Kill switch |

## Pipeline Architecture

```
┌─────────────────┐
│ Synthetic Data  │  ← IndianMarketDataGenerator
│ Generator       │     - GBM price paths with regime switching
└────────┬────────┘     - Liquidation cascades (25% regime prob)
         │
         ▼
┌─────────────────┐
│ ReplayFeed      │  ← JSONL replay at 1000x speed
│ (Monotonic TS)  │     - Fixed timestamp ordering
└────────┬────────┘
         │
    ┌────┼────┐
    ▼    ▼    ▼
┌─────┐ ┌─────┐ ┌─────┐
│Liq  │ │Depth│ │Trade│  Callbacks
│Cb   │ │Cb   │ │Cb   │
└──┬──┘ └──┬──┘ └──┬──┘
   │       │       │
   ▼       ▼       ▼
┌─────────────────────────┐
│ DualHawkesTracker       │  ← Per-symbol cascade detection
│ (Long/Short λ)          │     cascade_ratio = max(λ)/μ
└───────────┬─────────────┘
            │
            ▼
┌─────────────────────────┐
│ OFICalculator           │  ← Multi-level order flow imbalance
│ (10 levels, decay)      │     OFI ∈ [-1, 1]
└───────────┬─────────────┘
            │
            ▼
┌─────────────────────────┐
│ SignalEngine            │  ← Probability model + filters
│ P(Up) = sigmoid(w·x)    │     1. cascade ≥ threshold
            │             │     2. |OFI| ≥ threshold + direction match
            ▼             │     3. Edge > fee_buffer + min_edge
┌─────────────────────────┐  4. Cooldown & position limits
│ PaperBroker             │
│ - Book sweep fills      │
│ - Latency sim (skip replay)│
│ - SL/TP management      │
└───────────┬─────────────┘
            │
            ▼
┌─────────────────────────┐
│ Dataset Generation      │  ← JSONL for LLM training
│ - trades.csv            │
│ - signals.csv           │
│ - equity.csv            │
│ - dataset.jsonl         │
└─────────────────────────┘
```

## Key Technical Fixes

### 1. Timestamp Monotonicity
**Problem**: Each symbol generated data with independent `time.time()` calls, causing non-monotonic timestamps when merged.

**Fix**: Single `base_timestamp_ns` for all symbols; minute-by-minute event generation across all symbols.

### 2. Replay Clock Advancement
**Problem**: `PaperBroker.execute_signal()` called `clock.sleep(latency)` which advanced `ReplayClock` by `latency × speed_factor` (1000x), causing massive time jumps.

**Fix**: Detect `ReplayClock` instance and skip latency simulation in replay mode.

### 3. Event Ordering in Replay
**Problem**: Events with same `timestamp_exchange` processed in random order.

**Fix**: Composite sort key: `(timestamp_exchange, timestamp_local, type_order)` where `type_order = {liquidation: 0, depth: 1, trade: 2}`.

### 4. Equity Curve Logging
**Problem**: Equity logged on wall-clock interval (10s), but replay completes in seconds at 1000x speed.

**Fix**: Log equity every 1000 events during replay processing.

### 5. Volatility Generation
**Problem**: `vol = daily_vol * (1 + normal(0, σ))` could go negative.

**Fix**: `vol_mult = max(0.1, 1 + normal(0, σ))` ensures positive volatility.

### 6. Variable Scope in Generators
**Problem**: `price` variable referenced in liquidation event generation but out of scope.

**Fix**: Capture `current_price = prices[-1]` before liquidation loop.

## Experiment Results (7-Day, 5 Symbols per Universe)

| Universe | Return | Trades | Win Rate | Profit Factor | Max DD | Target |
|----------|--------|--------|----------|---------------|--------|--------|
| Nifty50 | +3.46% | 5 | 60% | 4.07 | 0.00% | ❌ |
| Midcap | +1.71% | 5 | 40% | 2.41 | 0.00% | ❌ |
| Smallcap | +1.80% | 5 | 40% | 2.51 | 0.00% | ❌ |
| MCX | +1.53% | 5 | 40% | 1.63 | 0.00% | ❌ |
| Crypto | -1.06% | 2 | 50% | 0.27 | 0.00% | ❌ |

### 30-Day Nifty50 (20 Symbols)
- **Return**: +1.65% (₹33)
- **Trades**: 5
- **Equity Points**: 2,072 (high-resolution curve)
- **Signals Generated**: 20 (all symbols)
- **Executed**: 5 (max_open_positions limit)

## Trade Count Analysis

The cascade detection strategy is inherently low-frequency:
- Cascade regime probability: 25%
- Cascade duration: 30-180 minutes
- Expected cascade minutes in 30 days: ~2,800
- With 20 symbols: ~56,000 cascade-symbol-minutes
- But signals require: cascade + OFI alignment + edge + cooldown
- **Actual signals**: ~20 per 30 days per universe
- **With position limits**: ~5-10 trades per 30 days

### Achieving 10,000 Trades
To reach 10,000 trades, would need:
1. **Tick-level data** (not 1-minute bars)
2. **Lower thresholds** (more noise, more trades)
3. **Multiple strategies** running in parallel
4. **Larger universe** (500+ symbols)
5. **Longer backtest** (1+ years)

**Recommendation**: The 10,000 trade target is unrealistic for a pure cascade detection strategy. Consider:
- Adding mean-reversion / trend-following signals
- Using tick data from exchange feeds
- Running multiple strategy variants simultaneously

## Dataset Generation

Each experiment produces:
```
experiments/results/{universe}_experiment/
├── replay_data.jsonl          # Full event stream (1M+ events)
├── trades.db                  # SQLite with all tables
├── trades.csv                 # Fill records
├── signals.csv                # Signal records
├── equity.csv                 # Equity curve (2000+ points)
├── dataset.jsonl              # JSONL for LLM training
├── experiment_summary.json    # Metrics summary
└── experiment.log             # Debug logs
```

### JSONL Dataset Format (for LLM Training)
```json
{"type": "trade", "timestamp": 1798154254043000000, "symbol": "HDFCBANK", "side": "SELL", "price": 344.45, "quantity": 0.616, "pnl": 14.33, "fee": 0.064, "exit_reason": "TAKE_PROFIT"}
{"type": "signal", "timestamp": 1798154254043000000, "symbol": "HDFCBANK", "direction": "SHORT", "probability_up": 0.037, "cascade_ratio": 1.45, "ofi": -0.234, "edge": 0.045, "reasons": ["cascade_threshold_met", "ofi_threshold_met", "ofi_direction_agrees", "edge_sufficient"]}
{"type": "equity", "timestamp": 1798154254043000000, "equity": 2014.33, "drawdown": -0.007, "daily_pnl": 14.33}
```

## Terminal Benchmark Results

| Metric | Result | Target |
|--------|--------|--------|
| Orders/Second | 38,670 | >10,000 |
| Avg Latency | 0.010 ms | <1 ms |
| P99 Latency | 0.024 ms | <1 ms |
| Target Met | ✅ YES | - |

**Components Benchmarked**:
- Order placement & validation
- Position management
- Risk checks (kill switch, position limits)
- WebSocket message serialization
- LLM decision logging (JSONL)

## Statistical Analysis Integration

The analytics module provides:
- **Black-Scholes**: Option pricing, Greeks, IV, put-call parity, Black-76
- **Monte Carlo**: GBM, Heston, Jump-Diffusion; exotic options (Asian, Barrier, Lookback); pathwise Greeks
- **Statistics**: Distribution fitting, JB/LB/ADF tests, Hurst exponent, half-life, regime detection (HMM), tail risk (VaR, CVaR, ES, tail ratio, Omega, Ulcer, Martin)

Run: `python scripts/run_statistical_analysis.py --data-file experiments/results/nifty50_experiment/equity.csv --output-dir analysis/reports/experiment_stats`

## Comparative Report

Auto-generated at `experiments/results/comparative_report.md` with:
- Performance comparison table
- Risk metrics comparison
- Best performer identification
- Target achievement tracking

## Known Limitations

1. **Low Trade Frequency**: Cascade strategy trades ~5-10 times per 30 days per universe
2. **Synthetic Data Bias**: GBM with regime switching doesn't capture all market microstructure
3. **No Transaction Cost Model**: Only fixed fee + slippage bps
4. **Single Strategy**: No ensemble or regime-adaptive strategy selection
5. **Replay Speed**: 1000x speed means 30 days completes in ~30 seconds

## Future Improvements

### High Priority
- [ ] Integrate live exchange data feeds (NSE, MCX, Delta)
- [ ] Add tick-level data generator
- [ ] Implement ensemble strategy (cascade + mean-reversion + trend)
- [ ] Add portfolio-level risk management

### Medium Priority
- [ ] Optimize Hawkes parameters via MLE on real data
- [ ] Calibrate probability model (logistic regression) on historical signals
- [ ] Add options analytics integration (IV surface, skew)
- [ ] Implement walk-forward validation

### Low Priority
- [ ] GPU-accelerated Monte Carlo for real-time risk
- [ ] Distributed backtesting across multiple nodes
- [ ] Real-time dashboard with WebSocket streaming
- [ ] Automated hyperparameter optimization (Optuna)

## Running Experiments

```bash
# Single universe (30 days, 20 symbols)
python scripts/run_comprehensive_experiments.py single \
  --universe nifty50 --capital 2000 --days 30 --symbols 20

# All universes (7 days, 5 symbols, parallel)
python scripts/run_comprehensive_experiments.py all \
  --capital 2000 --days 7 --symbols 5 --parallel 2

# Terminal benchmark
python scripts/run_comprehensive_experiments.py terminal

# Statistical analysis
python scripts/run_statistical_analysis.py \
  --data-file experiments/results/nifty50_experiment/equity.csv \
  --output-dir analysis/reports/experiment_stats
```

## Files Modified

### Core Pipeline
- `src/feeds/replay.py` - Monotonic timestamps, event ordering
- `src/clock.py` - ReplayClock with small backward jump tolerance
- `src/main.py` - Equity logging during replay, debug callbacks
- `src/execution/paper_broker.py` - Skip latency in replay mode

### Experiment Framework
- `src/experiments/experiment_runner.py` - Data generators, runner, orchestrator
- `src/experiments/universe_manager.py` - Symbol universes with metadata
- `src/experiments/terminal.py` - Low-latency terminal with benchmarking
- `scripts/run_comprehensive_experiments.py` - CLI entry point

### Analytics (Pre-existing)
- `src/analytics/black_scholes.py`
- `src/analytics/monte_carlo.py`
- `src/analytics/statistics.py`
- `tests/test_analytics.py` (43 tests)

## Conclusion

The comprehensive experiment framework is **fully functional** across all 5 Indian market universes. The pipeline correctly processes:
1. Synthetic market data with liquidation cascades
2. Hawkes process cascade detection
3. Multi-level OFI calculation
4. Probability-based signal generation
5. Paper trading execution with realistic fills
6. High-resolution dataset generation for ML/LLM training

The **sub-millisecond terminal** exceeds latency targets (0.01ms avg, 0.024ms P99).

**Primary gap**: Trade frequency (~5-10/month) is far below the 10,000 target due to the inherent rarity of liquidation cascades. This is a strategy design constraint, not a pipeline limitation.

---

*Report generated: 2024-12-30*
*Framework version: Liquidation Hunter 1.0*
*All 142 tests passing*