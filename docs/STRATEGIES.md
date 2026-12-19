# Strategy Documentation

## Overview

Liquidation Hunter runs 5 distinct strategies simultaneously, each with unique parameters targeting different market behaviors. All strategies share the same core infrastructure (Hawkes + OFI + Signal Engine) but differ in configuration.

## Strategy 1: Momentum Aggressive

**File**: `strategies/strategy_1_momentum_aggressive.env`
**Dashboard**: http://localhost:8001
**Symbols**: BTCUSDT, ETHUSDT
**Mode**: Momentum (cascade direction = trade direction)

### Configuration
```env
# Hawkes: High sensitivity
HAWKES_MU=0.001
HAWKES_ALPHA=0.0010    # 2x default excitation
HAWKES_BETA=0.2        # Fast decay (5s half-life)

# OFI: More levels, slower decay
OFI_LEVELS=15
OFI_DEPTH_DECAY=0.2

# Thresholds: Low = more signals
CASCADE_THRESHOLD=2.0      # Default 3.0
OFI_THRESHOLD=0.10         # Default 0.15
MIN_EDGE=0.003             # Default 0.005

# Risk: Aggressive
RISK_PER_TRADE_PCT=0.02    # 2% per trade
MAX_HOLD_SECONDS=180       # 3 minutes
MAX_DAILY_DRAWDOWN=0.10    # 10% kill-switch
SIGNAL_COOLDOWN_SECONDS=15 # Fast re-entry
MAX_OPEN_POSITIONS=3

# Paper: Low latency
PAPER_LATENCY_MS=100
PAPER_LATENCY_JITTER_MS=20
```

### Expected Behavior
- High trade frequency (50-100+/day)
- Quick scalps on cascade initiation
- Higher win rate target (>55%)
- Smaller avg profit per trade
- Best for: High volatility, trending markets

### Risk Profile
- **Max Drawdown**: 10% daily (kill-switch)
- **Position Size**: Up to $5,000 notional
- **Concurrent**: 3 positions max

---

## Strategy 2: Reversion Conservative

**File**: `strategies/strategy_2_reversion_conservative.env`
**Dashboard**: http://localhost:8002
**Symbols**: SOLUSDT, BNBUSDT
**Mode**: Reversion (fade the cascade)

### Configuration
```env
# Hawkes: Standard
HAWKES_MU=0.001
HAWKES_ALPHA=0.0005
HAWKES_BETA=0.15

# OFI: Standard
OFI_LEVELS=10
OFI_DEPTH_DECAY=0.3

# Thresholds: High = strict confirmation
CASCADE_THRESHOLD=5.0      # Wait for strong cascade
OFI_THRESHOLD=0.30         # Strong OFI confirmation
MIN_EDGE=0.008             # High edge requirement
STRATEGY_MODE=reversion    # INVERTED LOGIC

# Risk: Conservative
RISK_PER_TRADE_PCT=0.01    # 1% per trade
MAX_HOLD_SECONDS=600       # 10 minutes
MAX_DAILY_DRAWDOWN=0.05    # 5% kill-switch
SIGNAL_COOLDOWN_SECONDS=60 # Slow re-entry
MAX_OPEN_POSITIONS=2

# Paper: Standard latency
PAPER_LATENCY_MS=250
PAPER_LATENCY_JITTER_MS=50
```

### Expected Behavior
- Low trade frequency (5-15/day)
- Enters AFTER cascade exhaustion
- Targets mean reversion bounce
- Higher avg profit per trade
- Best for: Range-bound, mean-reverting alts

### Risk Profile
- **Max Drawdown**: 5% daily
- **Position Size**: Up to $5,000 notional
- **Concurrent**: 2 positions max

---

## Strategy 3: Hawkes Only Pure

**File**: `strategies/strategy_3_hawkes_only.env`
**Dashboard**: http://localhost:8003
**Symbols**: BTCUSDT, ETHUSDT, SOLUSDT
**Mode**: Momentum (pure intensity)

### Configuration
```env
# Hawkes: Higher sensitivity
HAWKES_MU=0.001
HAWKES_ALPHA=0.0008
HAWKES_BETA=0.12

# OFI: DISABLED
OFI_THRESHOLD=0.0          # No OFI filter
STRATEGY_MODE=momentum

# Thresholds: Pure cascade
CASCADE_THRESHOLD=2.5
MIN_EDGE=0.002             # Just cover fees
FEE_BUFFER=0.0005

# Risk: Moderate
MAX_POSITION_USDT=3000
RISK_PER_TRADE_PCT=0.015
MAX_HOLD_SECONDS=120       # 2 minutes (very fast)
SIGNAL_COOLDOWN_SECONDS=10 # Very fast re-entry
MAX_OPEN_POSITIONS=3

# Paper: Low latency
PAPER_LATENCY_MS=150
PAPER_LATENCY_JITTER_MS=30
```

### Expected Behavior
- Tests pure Hawkes predictive power
- No OFI confirmation bias
- Very high frequency possible
- Fastest exits (2 min max)
- Best for: Research/validation of Hawkes alpha

### Risk Profile
- **Max Drawdown**: 8% daily
- **Position Size**: Up to $3,000 notional
- **Concurrent**: 3 positions max

---

## Strategy 4: Equity Mean Reversion (NSE)

**File**: `strategies/strategy_4_equity_mean_reversion.env`
**Dashboard**: http://localhost:8004
**Symbols**: RELIANCE, TCS, HDFCBANK, INFY, ICICIBANK, SBIN, BHARTIARTL
**Mode**: Reversion
**Exchange**: NSE (Indian Equities)
**Status**: Requires NSE feed (runs in simulated paper mode)

### Configuration
```env
# Hawkes: Equity calibrated
HAWKES_MU=0.0005       # Lower baseline
HAWKES_ALPHA=0.0003
HAWKES_BETA=0.08       # Slower decay

# OFI: Standard equity depth
OFI_LEVELS=10
OFI_DEPTH_DECAY=0.25

# Thresholds: Reversion
STRATEGY_MODE=reversion
CASCADE_THRESHOLD=4.0
OFI_THRESHOLD=0.25
MIN_EDGE=0.005
FEE_BUFFER=0.001       # Higher: STT + brokerage

# Risk: Conservative equities
MAX_POSITION_USDT=10000   # ~₹8.3L per stock
RISK_PER_TRADE_PCT=0.005  # 0.5% risk
MAX_HOLD_SECONDS=900      # 15 minutes
MAX_DAILY_DRAWDOWN=0.03   # 3% kill-switch
SIGNAL_COOLDOWN_SECONDS=120
MAX_OPEN_POSITIONS=4

# Paper: NSE latency
PAPER_LATENCY_MS=500
PAPER_LATENCY_JITTER_MS=100
TAKER_FEE_RATE=0.001      # ~0.1% all-in

# NSE Config
NSE_ENABLED=true
NSE_VENDOR=kite
```

### Expected Behavior
- Trades NSE large-cap liquid stocks
- Mean reversion after liquidation cascades
- Longer hold times (equities trend slower)
- Lower leverage, higher capital per position
- Best for: Indian equity intraday mean reversion

### Requirements
- NSE data feed (Kite/Angel/Upstox/TrueData/GlobalDF)
- Currently runs in simulated mode without live feed

---

## Strategy 5: Commodity Trend Follower (MCX)

**File**: `strategies/strategy_5_commodity_trend.env`
**Dashboard**: http://localhost:8005
**Symbols**: GOLD, SILVER, CRUDEOIL, COPPER, ZINC, NATURALGAS
**Mode**: Momentum
**Exchange**: MCX (Indian Commodities)
**Status**: Requires MCX feed (runs in simulated paper mode)

### Configuration
```env
# Hawkes: Commodity calibrated
HAWKES_MU=0.0008
HAWKES_ALPHA=0.0006
HAWKES_BETA=0.1

# OFI: Deeper commodity books
OFI_LEVELS=15
OFI_DEPTH_DECAY=0.2

# Thresholds: Trend following
STRATEGY_MODE=momentum
CASCADE_THRESHOLD=3.5
OFI_THRESHOLD=0.20
MIN_EDGE=0.004
FEE_BUFFER=0.0008

# Risk: Moderate commodities
MAX_POSITION_USDT=20000   # ~₹16.6L per contract
RISK_PER_TRADE_PCT=0.01
MAX_HOLD_SECONDS=1800     # 30 minutes (commodities trend longer)
MAX_DAILY_DRAWDOWN=0.05
SIGNAL_COOLDOWN_SECONDS=60
MAX_OPEN_POSITIONS=3

# Paper: MCX latency
PAPER_LATENCY_MS=400
PAPER_LATENCY_JITTER_MS=80
TAKER_FEE_RATE=0.0008

# MCX Config
MCX_ENABLED=true
MCX_VENDOR=kite
```

### Expected Behavior
- Trend following on commodity futures
- Longer hold times (commodities trend well)
- Higher notional per contract
- Benefits from commodity cascade liquidations
- Best for: MCX commodity trend capture

### Requirements
- MCX data feed (same vendors as NSE)
- Currently runs in simulated mode without live feed

---

## Strategy Comparison Matrix

| Parameter | Momentum_Aggr | Reversion_Cons | Hawkes_Only | Equity_MR | Commodity_TF |
|-----------|---------------|----------------|-------------|-----------|--------------|
| **Mode** | Momentum | Reversion | Momentum | Reversion | Momentum |
| **Symbols** | 2 crypto | 2 crypto | 3 crypto | 7 equity | 6 commodity |
| **Cascade Thresh** | 2.0 | 5.0 | 2.5 | 4.0 | 3.5 |
| **OFI Thresh** | 0.10 | 0.30 | 0.0 (off) | 0.25 | 0.20 |
| **Min Edge** | 0.003 | 0.008 | 0.002 | 0.005 | 0.004 |
| **Risk/Trade** | 2% | 1% | 1.5% | 0.5% | 1% |
| **Max Hold** | 3 min | 10 min | 2 min | 15 min | 30 min |
| **Daily DD** | 10% | 5% | 8% | 3% | 5% |
| **Cooldown** | 15s | 60s | 10s | 120s | 60s |
| **Max Positions** | 3 | 2 | 3 | 4 | 3 |
| **Latency** | 100ms | 250ms | 150ms | 500ms | 400ms |
| **Target Freq** | High | Low | Very High | Low | Medium |

---

## Capital Allocation (₹2,000 initial each)

Each strategy starts with **₹2,000** paper capital and targets **₹500 minimum profit** per run.

### Risk per Strategy
```
Strategy 1: ₹2,000 × 2% = ₹40 risk/trade
Strategy 2: ₹2,000 × 1% = ₹20 risk/trade
Strategy 3: ₹2,000 × 1.5% = ₹30 risk/trade
Strategy 4: ₹2,000 × 0.5% = ₹10 risk/trade
Strategy 5: ₹2,000 × 1% = ₹20 risk/trade
```

### Position Sizing (converted from USDT)
Assuming 1 USDT ≈ ₹83:
- Strategy 1: $5,000 ≈ ₹415,000 notional (207x leverage on ₹2,000)
- Strategy 2: $5,000 ≈ ₹415,000 notional
- Strategy 3: $3,000 ≈ ₹249,000 notional
- Strategy 4: ₹1,000,000 notional (500x on ₹2,000)
- Strategy 5: ₹1,660,000 notional (830x on ₹2,000)

> **Note**: Paper trading uses notional sizing. Actual leverage depends on margin requirements. For live trading, adjust `MAX_POSITION_USDT` to match your actual capital and risk tolerance.

---

## Running Strategies

### Individual (Systemd)
```bash
systemctl --user start strategy_1_momentum_aggressive.service
systemctl --user start strategy_2_reversion_conservative.service
# ... etc
```

### All Together (Multi-Strategy Runner)
```bash
python -m scripts.multi_strategy_runner
# Or with duration for testing:
python -m scripts.multi_strategy_runner --duration 3600  # 1 hour
```

### Analysis
```bash
# Quick summary
python scripts/analyze_performance.py --summary

# Full markdown report
python scripts/analyze_performance.py --format markdown

# JSON for programmatic use
python scripts/analyze_performance.py --format json

# Export trades CSV
python scripts/analyze_performance.py --export-csv
```