# Liquidation Cascade Strategy (Core)

## Overview

The core strategy of Liquidation Hunter: detecting forced liquidation cascades using dual-sided Hawkes processes combined with multi-level Order Flow Imbalance (OFI).

## Strategy Logic

### Signal Generation Pipeline

```
Liquidation Events → Dual Hawkes (λ_long, λ_short) → Cascade Ratio → Direction
                        ↓
Order Book Updates → Multi-level OFI → OFI Value → Confirmation
                        ↓
Implied Probability (Book Pressure) → Model P(Up) → Edge Calculation
                        ↓
ALL GATES PASS → TRADE SIGNAL
```

### Gate Conditions (ALL Must Pass)

| Gate | Condition | Default Threshold | Config |
|------|-----------|-------------------|--------|
| **Cascade** | max(λ_long, λ_short) / μ ≥ threshold | 3.0x | `CASCADE_THRESHOLD` |
| **OFI Magnitude** | |OFI| ≥ threshold | 0.15 | `OFI_THRESHOLD` |
| **OFI Direction** | OFI sign agrees with cascade direction | Required | Hard-coded |
| **Edge** | |P(model) - P(implied)| > fee_buffer + min_edge | 0.0055 | `MIN_EDGE` + `FEE_BUFFER` |
| **Cooldown** | Time since last signal > cooldown | 30s | `SIGNAL_COOLDOWN_SECONDS` |
| **Kill Switch** | Daily drawdown < max | 5% | `MAX_DAILY_DRAWDOWN` |
| **Position Limits** | Open positions < max | 3 | `MAX_OPEN_POSITIONS` |

### Directional Logic

| Cascade Direction | λ Dominance | Expected Move | OFI Required | Signal |
|-------------------|-------------|---------------|--------------|--------|
| **DOWN** | λ_long > λ_short | Price DOWN (longs liquidated → sell pressure) | OFI < 0 (sell pressure) | SHORT |
| **UP** | λ_short > λ_long | Price UP (shorts liquidated → buy pressure) | OFI > 0 (buy pressure) | LONG |

## Hawkes Process Details

### Dual-Sided Recursive Tracker

```python
# Per symbol, two independent trackers
lambda_long(t)  = μ + (lambda_long(t-1) - μ) * exp(-β * dt) + α * size_weight_long
lambda_short(t) = μ + (lambda_short(t-1) - μ) * exp(-β * dt) + α * size_weight_short

# Where:
# μ = baseline intensity (events/sec)
# α = excitation per unit size
# β = decay rate (per second)
# dt = time since last event
# size_weight = log1p(notional / W_REF)
```

### Key Metrics

| Metric | Formula | Interpretation |
|--------|---------|----------------|
| **λ_net** | λ_short - λ_long | Net directional pressure |
| **Cascade Ratio** | max(λ_long, λ_short) / μ | How many x baseline |
| **Cascade Direction** | argmax(λ_long, λ_short) | "UP" or "DOWN" |

### Default Parameters (Binance Crypto)

```python
HAWKES_PARAMS = {
    "mu": 0.001,      # 1 event per 1000 sec baseline
    "alpha": 0.0005,  # Excitation per $100k notional
    "beta": 0.1,      # Half-life ~6.9 seconds
    "w_ref": 100000,  # $100k reference notional
}

# Stationarity: α/β = 0.005 < 1 ✓
# Half-life: ln(2)/0.1 = 6.93 seconds
```

### Parameter Sensitivity

| Parameter | Increase Effect | Decrease Effect |
|-----------|-----------------|-----------------|
| **μ** | Fewer cascades detected | More cascades (noise) |
| **α** | Stronger excitation, longer cascades | Weaker cascade detection |
| **β** | Faster decay, shorter memory | Slower decay, longer memory |
| **w_ref** | Larger liquidations needed | Smaller liquidations trigger |

## OFI Details

### Multi-Level Calculation

```python
# Exponential depth weighting
w_i = exp(-depth_decay * i) / sum(exp(-depth_decay * j))

# OFI = (Σ w_i * Q_bid_i - Σ w_i * Q_ask_i) / (Σ w_i * Q_bid_i + Σ w_i * Q_ask_i)

# Range: [-1, 1]
# -1 = pure ask pressure (selling)
# +1 = pure bid pressure (buying)
```

### Default Parameters

```python
OFI_PARAMS = {
    "levels": 10,        # Top 10 levels (Binance depth20)
    "depth_decay": 0.3,  # Weight halves every ~2.3 levels
}

# Level weights (normalized):
# Level 0: 0.259
# Level 1: 0.191
# Level 2: 0.141
# Level 3: 0.104
# Level 4: 0.077
# Level 5: 0.057
# Level 6: 0.042
# Level 7: 0.031
# Level 8: 0.023
# Level 9: 0.017
```

## Probability Model

### Logistic Regression

```
P(Up) = σ(w₀ + w₁*x₁ + w₂*x₂ + w₃*x₃)

Where:
x₁ = λ_net / μ          (normalized net intensity)
x₂ = OFI                (already in [-1, 1])
x₃ = log(cascade_ratio) (log cascade strength)
```

### Default Weights (Pre-calibrated)

```python
MODEL_PARAMS = {
    "w0": 0.0,    # Intercept
    "w1": 1.0,    # λ_net weight
    "w2": 1.5,    # OFI weight (strongest)
    "w3": 0.5,    # Cascade ratio weight
}
```

### Edge Calculation

```python
edge = abs(P_model - P_implied) - fee_buffer - min_edge

# P_implied = bid_volume / (bid_volume + ask_volume) from top 5 levels
# fee_buffer = 0.0005 (0.05% taker fee)
# min_edge = 0.005 (0.5% minimum edge)
```

## Position Sizing

### Kelly-Inspired Sizing

```python
kelly_fraction = edge  # Simplified
position_usdt = min(
    MAX_POSITION_USDT,
    MAX_POSITION_USDT * kelly_fraction * 2  # Scale factor
)

# With MAX_POSITION_USDT=5000, edge=0.01:
# position = min(5000, 5000 * 0.01 * 2) = 100 USDT
```

### Risk-Based Sizing (Alternative)

```python
# Risk = equity * risk_per_trade_pct
# SL distance = entry * 0.02 (2%)
# qty = risk / (entry * 0.02)
```

## Stop Loss / Take Profit

### Default (Configurable)

```python
# Long position
stop_loss = entry_price * 0.98      # -2%
take_profit = entry_price * 1.03    # +3% (1.5:1 R:R)

# Short position
stop_loss = entry_price * 1.02      # +2%
take_profit = entry_price * 0.97    # -3% (1.5:1 R:R)
```

### Max Hold Time

```python
MAX_HOLD_SECONDS = 300  # 5 minutes forced exit
```

## Performance Expectations

### Theoretical (Backtest Assumptions)

| Metric | Target | Notes |
|--------|--------|-------|
| **Win Rate** | 55-65% | Depends on cascade threshold |
| **Avg Win / Avg Loss** | 1.5:1 | Fixed R:R |
| **Expectancy** | >0 | (Win% * AvgWin) - (Loss% * AvgLoss) |
| **Max Drawdown** | <10% | Daily kill switch at 5% |
| **Sharpe (daily)** | >1.5 | Annualized >10 |

### Realistic Paper Trading (First Month)

| Metric | Expected Range |
|--------|----------------|
| **Trades/Day** | 5-20 per symbol |
| **Win Rate** | 45-55% (lower initially) |
| **Net PnL** | Slightly negative to breakeven |
| **Max DD** | 3-8% |

## Calibration Process

### Offline MLE Calibration

```bash
# 1. Run live for 2+ hours to collect data
python -m src.main &

# 2. Calibrate Hawkes parameters
python -m scripts.calibrate_hawkes --all --hours 2 --save

# 3. Calibrate probability model
python -m scripts.calibrate_model --hours 24 --save
```

### Parameter Updates

Calibrated params saved to database, auto-loaded on restart.

## Common Issues & Fixes

| Issue | Cause | Fix |
|-------|-------|-----|
| **Too many false signals** | Cascade threshold too low | Increase `CASCADE_THRESHOLD` to 4-5 |
| **Missing real cascades** | Threshold too high / β too high | Decrease `CASCADE_THRESHOLD` to 2, decrease `HAWKES_BETA` |
| **OFI noise** | Depth decay too low | Increase `OFI_DEPTH_DECAY` to 0.4-0.5 |
| **High fees eating profit** | Too many small trades | Increase `MIN_EDGE`, `SIGNAL_COOLDOWN_SECONDS` |
| **Positions hit SL too often** | SL too tight / volatility high | Widen SL to 3%, reduce position size |

## Variants to Test

### 1. Mean Reversion Variant
```python
# Invert direction: cascade UP → expect reversal DOWN
STRATEGY_MODE = "reversion"  # In config
```

### 2. Higher Threshold (Quality over Quantity)
```python
CASCADE_THRESHOLD = 5.0
OFI_THRESHOLD = 0.25
MIN_EDGE = 0.01
SIGNAL_COOLDOWN_SECONDS = 120
```

### 3. Scalping Variant (Tighter, Faster)
```python
HAWKES_BETA = 0.3          # Faster decay
MAX_HOLD_SECONDS = 60      # 1 minute max
MAX_POSITION_USDT = 1000   # Smaller size
CASCADE_THRESHOLD = 2.0    # More signals
```

## Monitoring Dashboard

Key metrics to watch in real-time:

1. **Cascade Alerts Panel** - Symbols in cascade regime
2. **Hawkes Chart** - λ_long, λ_short, λ_net over time
3. **OFI Chart** - OFI with signal markers
4. **Signals Table** - Recent signals with all gate results
5. **Positions** - Open positions with unrealized PnL
6. **Equity Curve** - Cumulative PnL, drawdown

## Research Ideas

1. **Regime Detection** - Switch params based on volatility regime
2. **Cross-Symbol Cascades** - BTC cascade → ETH cascade (lead-lag)
3. **Funding Rate Filter** - Avoid signals against funding pressure
4. **Volume Profile** - Weight OFI by volume-at-price
5. **Options Flow** - Add put/call skew as feature