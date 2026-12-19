# Strategy Performance Tracking

## Overview

Systematic tracking of all strategy variants, parameter sets, and market regimes to identify what works and continuously improve.

---

## Strategy Registry

### Current Active Strategies
| Strategy ID | Name | Mode | Description | Status | Capital Alloc |
|-------------|------|------|-------------|--------|---------------|
| STRAT-001 | Hawkes+OFI Momentum | momentum | Core cascade detection | ✅ Live | 60% |
| STRAT-002 | Hawkes+OFI Mean Rev | reversion | Cascade fade | 🧪 Testing | 20% |
| STRAT-003 | VWAP Mean Rev | mean_rev | VWAP ±2σ reversion | 📋 Planned | 10% |
| STRAT-004 | Breakout Volume | breakout | Volume-confirmed breakouts | 📋 Planned | 10% |

### Parameter Sets per Strategy
```python
STRATEGY_PARAMS = {
    "STRAT-001": {  # Core Momentum
        "CASCADE_THRESHOLD": 3.0,
        "OFI_THRESHOLD": 0.15,
        "MIN_EDGE": 0.005,
        "MAX_HOLD_SECONDS": 300,
        "STOP_PCT": 0.02,
        "TP_PCT": 0.03,
    },
    "STRAT-001-AGG": {  # Aggressive variant
        "CASCADE_THRESHOLD": 2.0,
        "OFI_THRESHOLD": 0.10,
        "MIN_EDGE": 0.003,
        "MAX_HOLD_SECONDS": 180,
        "STOP_PCT": 0.015,
        "TP_PCT": 0.025,
    },
    "STRAT-001-CONS": {  # Conservative variant
        "CASCADE_THRESHOLD": 4.0,
        "OFI_THRESHOLD": 0.20,
        "MIN_EDGE": 0.008,
        "MAX_HOLD_SECONDS": 600,
        "STOP_PCT": 0.025,
        "TP_PCT": 0.04,
    },
    "STRAT-002": {  # Mean Reversion
        "CASCADE_THRESHOLD": 3.0,
        "OFI_THRESHOLD": 0.15,
        "MIN_EDGE": 0.005,
        "MAX_HOLD_SECONDS": 180,
        "STOP_PCT": 0.015,
        "TP_PCT": 0.02,
        "STRATEGY_MODE": "reversion",
    },
}
```

---

## Performance Database Schema

### Trades Table
```sql
CREATE TABLE strategy_trades (
    id INTEGER PRIMARY KEY,
    strategy_id TEXT NOT NULL,
    param_set_id TEXT NOT NULL,
    symbol TEXT NOT NULL,
    entry_time INTEGER NOT NULL,
    exit_time INTEGER,
    direction TEXT NOT NULL,  -- LONG/SHORT
    entry_price REAL NOT NULL,
    exit_price REAL,
    quantity REAL NOT NULL,
    stop_loss REAL,
    take_profit REAL,
    pnl_realized REAL,
    pnl_unrealized REAL,
    fees REAL,
    hold_seconds INTEGER,
    exit_reason TEXT,  -- TP/SL/TIME/MANUAL/CASCADE_REVERSAL
    cascade_ratio_entry REAL,
    ofi_entry REAL,
    edge_entry REAL,
    market_regime TEXT,  -- TREND_UP/TREND_DOWN/RANGE/HIGH_VOL/LOW_VOL
    session TEXT,  -- ASIA/EUROPE/US/OVERLAP
    notes TEXT
);
```

### Daily Performance Table
```sql
CREATE TABLE daily_performance (
    date TEXT PRIMARY KEY,  -- YYYY-MM-DD
    strategy_id TEXT NOT NULL,
    param_set_id TEXT NOT NULL,
    trades_count INTEGER,
    wins INTEGER,
    losses INTEGER,
    gross_pnl REAL,
    fees REAL,
    net_pnl REAL,
    max_drawdown REAL,
    avg_hold_seconds REAL,
    avg_r_multiple REAL,
    win_rate REAL,
    expectancy REAL,
    sharpe_estimate REAL,
    notes TEXT
);
```

---

## Key Metrics & Formulas

### Per-Trade Metrics
| Metric | Formula | Target |
|--------|---------|--------|
| **R-Multiple** | `PnL / Risk` | > 1.0 avg |
| **Risk** | `Entry - SL` (long) or `SL - Entry` (short) | Defined per trade |
| **R:R Achieved** | `|Exit - Entry| / Risk` | > 1.5 target |
| **MFE** | Max Favorable Excursion / Risk | Track for optimization |
| **MAE** | Max Adverse Excursion / Risk | Optimize SL placement |

### Aggregate Metrics
| Metric | Formula | Target |
|--------|---------|--------|
| **Win Rate** | `Wins / Total` | > 50% |
| **Avg Winner** | `Σ Win PnL / Wins` | > 1.5R |
| **Avg Loser** | `Σ Loss PnL / Losses` | < 1.0R |
| **Expectancy** | `(Win% × AvgWin) - (Loss% × AvgLoss)` | > 0.2R |
| **Profit Factor** | `Gross Wins / |Gross Losses|` | > 1.5 |
| **Sharpe (daily)** | `Mean(Daily PnL%) / Std(Daily PnL%)` | > 1.5 |
| **Max Drawdown** | `Max(Peak - Trough) / Peak` | < 10% |
| **Calmar** | `Annual Return / Max DD` | > 2.0 |

### Regime-Specific Metrics
```python
def calculate_regime_metrics(trades, regime):
    regime_trades = [t for t in trades if t.market_regime == regime]
    return {
        "regime": regime,
        "count": len(regime_trades),
        "win_rate": win_rate(regime_trades),
        "avg_r": avg_r_multiple(regime_trades),
        "expectancy": expectancy(regime_trades),
        "best_param_set": best_params(regime_trades),
    }
```

---

## Attribution Analysis

### By Strategy
```python
def strategy_attribution(all_trades):
    by_strategy = group_by(all_trades, "strategy_id")
    results = {}
    for strat_id, trades in by_strategy.items():
        results[strat_id] = {
            "capital_allocated": get_allocation(strat_id),
            "net_pnl": sum(t.pnl_realized for t in trades),
            "roi": sum(t.pnl_realized) / get_allocation(strat_id),
            "win_rate": win_rate(trades),
            "expectancy": expectancy(trades),
            "trades_per_day": len(trades) / trading_days,
            "max_dd": max_drawdown(trades),
            "sharpe": sharpe_ratio(trades),
        }
    return results
```

### By Parameter Set
```python
def param_set_attribution(trades):
    by_params = group_by(trades, "param_set_id")
    return {params: performance(trades) for params, trades in by_params.items()}
```

### By Symbol
```python
def symbol_attribution(trades):
    by_symbol = group_by(trades, "symbol")
    return {sym: performance(trades) for sym, trades in by_symbol.items()}
```

### By Market Regime
```python
def regime_attribution(trades):
    regimes = ["TREND_UP", "TREND_DOWN", "RANGE", "HIGH_VOL", "LOW_VOL"]
    return {r: performance([t for t in trades if t.market_regime == r]) 
            for r in regimes}
```

### By Session (Crypto 24h)
```python
def session_attribution(trades):
    sessions = ["ASIA", "EUROPE", "US", "OVERLAP"]
    return {s: performance([t for t in trades if t.session == s]) 
            for s in sessions}
```

---

## Parameter Optimization

### Walk-Forward Optimization
```python
def walk_forward_optimize(trades, param_space, window_days=60, step_days=7):
    """
    Rolling window optimization to avoid overfitting
    """
    results = []
    for start in range(0, len(trades) - window_days, step_days):
        train = trades[start:start + window_days]
        test = trades[start + window_days:start + window_days + step_days]
        
        best_params = grid_search(train, param_space)
        test_perf = test_params(test, best_params)
        
        results.append({
            "train_start": train[0].date,
            "train_end": train[-1].date,
            "best_params": best_params,
            "test_performance": test_perf,
        })
    return results
```

### Sensitivity Analysis
```python
def parameter_sensitivity(trades, base_params, param_ranges):
    """
    Test each parameter independently
    """
    sensitivity = {}
    for param, values in param_ranges.items():
        results = []
        for val in values:
            test_params = base_params.copy()
            test_params[param] = val
            perf = simulate(trades, test_params)
            results.append({"value": val, "performance": perf})
        sensitivity[param] = results
    return sensitivity
```

### Stability Check
```python
def parameter_stability(optimization_results):
    """
    Check if optimal params are stable across windows
    """
    param_values = defaultdict(list)
    for r in optimization_results:
        for param, val in r["best_params"].items():
            param_values[param].append(val)
    
    stability = {}
    for param, values in param_values.items():
        stability[param] = {
            "mean": np.mean(values),
            "std": np.std(values),
            "cv": np.std(values) / np.mean(values),  # Coefficient of variation
            "stable": np.std(values) / np.mean(values) < 0.2,  # < 20% variation
        }
    return stability
```

---

## A/B Testing Framework

### Live A/B Test
```python
class ABTestManager:
    def __init__(self):
        self.variants = {
            "A": {"params": STRATEGY_PARAMS["STRAT-001"], "allocation": 0.5},
            "B": {"params": STRATEGY_PARAMS["STRAT-001-AGG"], "allocation": 0.5},
        }
        self.results = defaultdict(list)
    
    def assign_variant(self, signal):
        """Randomly assign signal to variant based on allocation"""
        rand = random.random()
        cumsum = 0
        for variant_id, config in self.variants.items():
            cumsum += config["allocation"]
            if rand < cumsum:
                return variant_id, config["params"]
        return "A", self.variants["A"]["params"]
    
    def record_result(self, variant_id, trade_result):
        self.results[variant_id].append(trade_result)
    
    def evaluate(self, min_trades=100):
        """Statistical significance test"""
        from scipy import stats
        
        a_pnl = [t.pnl for t in self.results["A"]]
        b_pnl = [t.pnl for t in self.results["B"]]
        
        if len(a_pnl) < min_trades or len(b_pnl) < min_trades:
            return "INSUFFICIENT_DATA"
        
        t_stat, p_value = stats.ttest_ind(a_pnl, b_pnl)
        
        return {
            "variant_A": {"mean": np.mean(a_pnl), "n": len(a_pnl)},
            "variant_B": {"mean": np.mean(b_pnl), "n": len(b_pnl)},
            "t_statistic": t_stat,
            "p_value": p_value,
            "significant": p_value < 0.05,
            "winner": "B" if np.mean(b_pnl) > np.mean(a_pnl) else "A",
        }
```

---

## Reporting Dashboard

### Daily Report (Auto-generated)
```
╔══════════════════════════════════════════════════════════════╗
║  LIQUIDATION HUNTER - DAILY PERFORMANCE REPORT               ║
║  Date: 2024-01-15                                             ║
╠══════════════════════════════════════════════════════════════╣
║  PORTFOLIO                                                   ║
║  Starting Equity:     $100,000.00                            ║
║  Ending Equity:       $100,234.56                            ║
║  Net PnL:             +$234.56  (+0.23%)                     ║
║  Max Drawdown:        -$1,200.00 (-1.20%)                    ║
╠══════════════════════════════════════════════════════════════╣
║  STRATEGY BREAKDOWN                                          ║
║  STRAT-001 (Core):    +$180.00  (12 trades, 58% WR, 1.8R)   ║
║  STRAT-002 (Rev):     -$45.00   (8 trades, 50% WR, 0.8R)    ║
║  STRAT-003 (VWAP):    +$99.56   (5 trades, 60% WR, 2.1R)    ║
╠══════════════════════════════════════════════════════════════╣
║  REGIME ATTRIBUTION                                          ║
║  TREND_UP:            +$150.00  (60% WR)                     ║
║  RANGE:               +$84.56   (55% WR)                     ║
║  HIGH_VOL:            -$20.00   (45% WR)  ⚠️                 ║
╠══════════════════════════════════════════════════════════════╣
║  TOP SYMBOLS                                               ║
║  BTCUSDT:             +$120.00  (15 trades)                  ║
║  ETHUSDT:             +$85.00   (10 trades)                  ║
║  SOLUSDT:             +$29.56   (5 trades)                   ║
╠══════════════════════════════════════════════════════════════╣
║  RISK METRICS                                                ║
║  Daily DD:            1.2%  (Limit: 5%)  ✅                  ║
║  Open Risk:           2.1%  (Limit: 6%)  ✅                  ║
║  Correlation:         0.72  (Limit: 0.70) ⚠️                ║
║  Win Rate (20d):      54%   (Target: 50%) ✅                 ║
║  Avg R:R (20d):       1.65  (Target: 1.5) ✅                 ║
╚══════════════════════════════════════════════════════════════╝
```

### Weekly Report
- Strategy stability analysis
- Parameter sensitivity review
- Regime performance shifts
- A/B test results
- Capital reallocation recommendations

### Monthly Report
- Walk-forward optimization results
- Parameter stability check
- New strategy ideas tested
- Risk budget review
- Quarterly goal progress

---

## Alerting Rules

```python
PERFORMANCE_ALERTS = {
    "daily_dd_breach": {
        "condition": "daily_pnl_pct < -0.04",
        "action": "ALERT + REDUCE_RISK_50",
    },
    "win_rate_degrading": {
        "condition": "win_rate_20d < 0.40",
        "action": "ALERT + REVIEW_PARAMS",
    },
    "strategy_underperforming": {
        "condition": "strategy_sharpe_20d < 0.5",
        "action": "ALERT + REDUCE_ALLOCATION",
    },
    "regime_shift": {
        "condition": "regime_pnl_5d < -0.02 AND regime != previous",
        "action": "ALERT + ADAPT_PARAMS",
    },
    "correlation_spike": {
        "condition": "max_correlation > 0.85",
        "action": "ALERT + DIVERSIFY",
    },
}
```

---

## Continuous Improvement Loop

```
┌─────────────┐    ┌─────────────┐    ┌─────────────┐    ┌─────────────┐
│   COLLECT   │───▶│   ANALYZE   │───▶│  HYPOTHESIZE│───▶│   TEST      │
│  (Trade DB) │    │ (Attribution)│    │ (Ideas)     │    │ (Paper/AB)  │
└─────────────┘    └─────────────┘    └─────────────┘    └─────────────┘
       ▲                                        │               │
       │                                        ▼               ▼
       │                                 ┌─────────────┐  ┌─────────────┐
       └─────────────────────────────────│  DEPLOY     │◀─│  VALIDATE   │
                                         │ (Gradual)   │  │ (Stats)     │
                                         └─────────────┘  └─────────────┘
```

### Monthly Improvement Cycle
1. **Week 1**: Data collection & cleaning
2. **Week 2**: Attribution & regime analysis
3. **Week 3**: Hypothesis generation & backtesting
4. **Week 4**: Paper trading validation & gradual deploy

---

## Documentation Standards

### Strategy Change Log
```markdown
## STRAT-001 Change Log

### 2024-01-15: CASCADE_THRESHOLD 3.0 → 2.5
- **Reason**: Low signal frequency in ranging markets
- **Test**: 60-day walk-forward, 120 trades
- **Result**: +15% trades, -2% win rate, +8% net PnL
- **Deploy**: Gradual (25% → 50% → 100% over 1 week)
- **Rollback Plan**: If 5-day DD > 3%, revert immediately
```

### Parameter Change Template
```
CHANGE: [Parameter] [Old] → [New]
STRATEGY: [ID]
DATE: [YYYY-MM-DD]
REASON: [Why]
EVIDENCE: [Backtest stats, walk-forward results]
RISK: [What could go wrong]
MONITORING: [What to watch]
ROLLOUT: [Gradual % over days]
ROLLBACK: [Trigger condition]
APPROVED BY: [Name]
```