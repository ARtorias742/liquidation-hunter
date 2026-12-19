# Risk Management Framework

## Overview

Comprehensive risk management for the Liquidation Hunter system and general trading. Covers position sizing, drawdown controls, kill switches, and portfolio-level risk.

---

## Core Risk Principles

### 1. Capital Preservation First
> "Rule #1: Never lose money. Rule #2: Never forget Rule #1." - Warren Buffett

### 2. Risk Per Trade
- **Standard**: 1-2% of equity per trade
- **Aggressive**: 2-3% (high conviction only)
- **Conservative**: 0.5-1% (new strategies, uncertain regimes)

### 3. Portfolio Heat
- **Max concurrent risk**: 5-6% of equity (sum of all position risks)
- **Max sector exposure**: 25% (crypto: BTC/ETH correlation)
- **Max correlated positions**: 2-3

---

## Position Sizing Models

### 1. Fixed Fractional (Kelly-Inspired)
```python
def kelly_position_size(equity, edge, win_rate, avg_win, avg_loss):
    """
    Kelly Criterion: f* = (p * b - q) / b
    Where: p = win_rate, b = avg_win/avg_loss, q = 1-p
    """
    if avg_loss == 0:
        return 0
    b = avg_win / avg_loss
    p = win_rate
    q = 1 - p
    kelly_f = (p * b - q) / b
    
    # Half-Kelly for safety
    return equity * max(kelly_f * 0.5, 0)
```

### 2. Volatility-Adjusted (ATR-Based)
```python
def atr_position_size(equity, risk_pct, entry, atr, atr_mult=2.0):
    """
    Size based on ATR stop distance
    """
    stop_distance = atr * atr_mult
    risk_amount = equity * risk_pct
    position_size = risk_amount / stop_distance
    return position_size
```

### 3. Fixed Risk (Used in Paper Broker)
```python
# Current implementation in paper_broker.py
risk_amount = equity * RISK_PER_TRADE_PCT  # 1-2%
sl_distance = entry_price * 0.02  # 2% stop loss
quantity = risk_amount / sl_distance
```

### 4. Hawkes+OFI Edge-Adjusted (Current)
```python
# From signal_engine.py
kelly_fraction = edge  # Simplified
position_usdt = min(
    MAX_POSITION_USDT,
    MAX_POSITION_USDT * kelly_fraction * 2  # Scale factor
)
```

---

## Stop Loss Framework

### Stop Loss Types

| Type | Formula | Best For |
|------|---------|----------|
| **Fixed %** | `entry * (1 - sl_pct)` | Simple, consistent |
| **ATR-Based** | `entry - atr * mult` | Volatility-adjusted |
| **Structure-Based** | `recent_swing_low - buffer` | Technical levels |
| **VWAP-Based** | `vwap - 2*std` | Intraday mean reversion |
| **Time-Based** | Exit after N minutes | Scalping, news events |

### Current Implementation (Paper Broker)
```python
# Long position
stop_loss = entry_price * 0.98      # -2%
take_profit = entry_price * 1.03    # +3% (1.5:1 R:R)

# Short position
stop_loss = entry_price * 1.02      # +2%
take_profit = entry_price * 0.97    # -3% (1.5:1 R:R)

# Max hold time
MAX_HOLD_SECONDS = 300  # 5 minutes forced exit
```

### Trailing Stop Logic
```python
def update_trailing_stop(position, current_price, atr):
    if position.side == "LONG":
        # Move stop up only
        new_stop = max(position.stop_loss, current_price - 2 * atr)
    else:
        # Move stop down only
        new_stop = min(position.stop_loss, current_price + 2 * atr)
    
    # Lock in profits at 1R
    if position.unrealized_pnl > position.risk_amount:
        new_stop = max(new_stop, position.entry_price)  # Breakeven
    
    return new_stop
```

---

## Drawdown Controls

### Daily Kill Switch (Implemented)
```python
# From signal_engine.py
def check_kill_switch(self) -> bool:
    if self._daily_start_equity > 0:
        drawdown = -self._daily_pnl / self._daily_start_equity
        if drawdown >= self.settings.max_daily_drawdown:
            self._kill_switch_active = True
            return True
    return False

# Default: 5% daily drawdown kill switch
MAX_DAILY_DRAWDOWN = 0.05
```

### Weekly/Monthly Limits
```python
WEEKLY_MAX_DRAWDOWN = 0.10   # 10% weekly
MONTHLY_MAX_DRAWDOWN = 0.15  # 15% monthly

def check_period_limits(equity, weekly_start, monthly_start):
    weekly_dd = (weekly_start - equity) / weekly_start
    monthly_dd = (monthly_start - equity) / monthly_start
    
    if weekly_dd > WEEKLY_MAX_DRAWDOWN:
        return "REDUCE_RISK_50%"
    if monthly_dd > MONTHLY_MAX_DRAWDOWN:
        return "STOP_TRADING"
    return "NORMAL"
```

### Recovery Rules
```python
def recovery_position_sizing(current_dd, base_risk_pct):
    """
    Reduce risk as drawdown increases
    """
    if current_dd < 0.02:      # < 2% DD
        return base_risk_pct
    elif current_dd < 0.05:    # 2-5% DD
        return base_risk_pct * 0.75
    elif current_dd < 0.10:    # 5-10% DD
        return base_risk_pct * 0.5
    else:                       # > 10% DD
        return base_risk_pct * 0.25
```

---

## Position Limits

### Current Limits (Configurable)
```env
# .env settings
MAX_POSITION_USDT=5000        # Per symbol
MAX_OPEN_POSITIONS=3          # Concurrent
MAX_DAILY_DRAWDOWN=0.05       # 5% kill switch
SIGNAL_COOLDOWN_SECONDS=30    # Min time between signals
MAX_HOLD_SECONDS=300          # 5 min max hold
```

### Dynamic Limits by Conviction
```python
def get_position_limit(signal, base_limit):
    """
    Adjust position limit based on signal quality
    """
    if signal.cascade_ratio > 5.0 and abs(signal.ofi) > 0.3:
        return base_limit * 1.5   # High conviction
    elif signal.cascade_ratio > 3.0 and abs(signal.ofi) > 0.15:
        return base_limit * 1.0   # Normal
    else:
        return base_limit * 0.5   # Low conviction
```

---

## Correlation Risk

### Crypto Correlation Matrix (Typical)
| Pair | Correlation | Risk Implication |
|------|-------------|------------------|
| BTC-ETH | 0.85-0.95 | Nearly identical risk |
| BTC-SOL | 0.70-0.85 | High correlation |
| ETH-SOL | 0.75-0.90 | High correlation |
| BTC-ALTS | 0.60-0.80 | Moderate-high |

### Correlation-Adjusted Limits
```python
def correlation_adjusted_limit(symbol, existing_positions, base_limit):
    """
    Reduce limit if highly correlated positions exist
    """
    total_corr_exposure = 0
    for pos_symbol, pos_size in existing_positions.items():
        corr = get_correlation(symbol, pos_symbol)  # 0-1
        total_corr_exposure += pos_size * corr
    
    available = base_limit - total_corr_exposure * 0.5
    return max(available, base_limit * 0.25)  # Floor at 25%
```

---

## Leverage & Margin

### Paper Trading (No Leverage)
- **Mode**: Cash-settled, 1x
- **Margin**: Not applicable
- **Liquidation**: Simulated via stop loss

### Live Trading Considerations
```python
# If using leverage (Delta/Binance)
LEVERAGE_RULES = {
    "max_leverage": 5,           # Conservative
    "maintenance_margin": 0.05,  # 5%
    "liquidation_buffer": 0.10,  # 10% above liquidation price
    "auto_deleverage": True,     # Reduce size if margin < 20%
}
```

---

## Risk Monitoring Dashboard

### Key Metrics to Display
| Metric | Warning | Critical |
|--------|---------|----------|
| **Daily PnL** | -2% | -5% (kill switch) |
| **Weekly PnL** | -5% | -10% |
| **Open Risk** | 4% | 6% |
| **Max Position** | 80% limit | 100% limit |
| **Correlation** | > 0.7 | > 0.85 |
| **Win Rate (20tr)** | < 40% | < 35% |
| **Avg R:R (20tr)** | < 1.2 | < 1.0 |

### Real-Time Alerts
```python
def check_risk_alerts(state):
    alerts = []
    
    if state.daily_pnl_pct < -0.03:
        alerts.append("WARNING: Daily PnL -3%")
    if state.daily_pnl_pct < -0.045:
        alerts.append("CRITICAL: Approaching kill switch")
    if state.open_positions > 2:
        alerts.append("WARNING: Near max positions")
    if state.max_correlation > 0.85:
        alerts.append("CRITICAL: High correlation risk")
    if state.win_rate_20 < 0.35:
        alerts.append("WARNING: Win rate degrading")
    
    return alerts
```

---

## Stress Testing

### Scenario Analysis
```python
def stress_test_portfolio(positions, scenarios):
    """
    Test portfolio under various scenarios
    """
    results = {}
    for name, shock in scenarios.items():
        pnl = 0
        for pos in positions:
            if pos.side == "LONG":
                pnl += pos.size * pos.entry * shock
            else:
                pnl -= pos.size * pos.entry * shock
        results[name] = pnl
    
    return results

SCENARIOS = {
    "BTC_-20%": -0.20,
    "BTC_-30%": -0.30,
    "BTC_-50%": -0.50,
    "CRYPTO_CRASH": -0.40,  # All correlated
    "FLASH_CRASH": -0.15,   # 5-min move
    "BEAR_MARKET": -0.60,   # Prolonged
}
```

### Monte Carlo Simulation
```python
def monte_carlo_risk(trades, n_simulations=10000):
    """
    Simulate equity curves from trade distribution
    """
    results = []
    for _ in range(n_simulations):
        equity = 100000
        for trade in np.random.choice(trades, size=100, replace=True):
            equity *= (1 + trade.return_pct)
        results.append(equity)
    
    return {
        "median": np.median(results),
        "var_95": np.percentile(results, 5),
        "var_99": np.percentile(results, 1),
        "max_dd": max_drawdown(results),
        "ruin_prob": sum(r < 50000 for r in results) / n_simulations
    }
```

---

## Configuration Reference

```env
# Risk Management Settings
RISK_PER_TRADE_PCT=0.01           # 1% per trade
MAX_POSITION_USDT=5000            # Max per symbol
MAX_OPEN_POSITIONS=3              # Max concurrent
MAX_DAILY_DRAWDOWN=0.05           # 5% daily kill
MAX_WEEKLY_DRAWDOWN=0.10          # 10% weekly
MAX_MONTHLY_DRAWDOWN=0.15         # 15% monthly
SIGNAL_COOLDOWN_SECONDS=30        # Min signal interval
MAX_HOLD_SECONDS=300              # 5 min max hold
MAX_SPREAD_BPS=0.0005             # 5 bps max spread
RISK_REDUCTION_DD_2PCT=0.75       # Risk mult at 2% DD
RISK_REDUCTION_DD_5PCT=0.50       # Risk mult at 5% DD
RISK_REDUCTION_DD_10PCT=0.25      # Risk mult at 10% DD
CORRELATION_LIMIT=0.70            # Max position correlation
```

---

## Emergency Procedures

### Manual Override Commands
```python
# In dashboard or CLI
async def emergency_flatten_all():
    """Close all positions immediately"""
    for symbol, position in broker.positions.items():
        await broker.close_position(symbol, "EMERGENCY_FLATTEN")

async def emergency_halt():
    """Stop all trading, keep positions"""
    signal_engine.kill_switch = True
    # No new signals, manage existing only

async def reduce_risk_50():
    """Cut all position sizes by 50%"""
    for symbol, position in broker.positions.items():
        await broker.reduce_position(symbol, 0.5)
```

---

## References

1. **Vince (1990)** - "Portfolio Management Formulas" (Kelly)
2. **Tharp (2008)** - "Definitive Guide to Position Sizing"
3. **Pardo (2008)** - "The Evaluation and Optimization of Trading Strategies"
4. **Crypto-specific**: Various exchange risk engines