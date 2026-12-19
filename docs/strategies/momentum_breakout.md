# Momentum Breakout Strategies

## Overview

Momentum breakout strategies capture sustained directional moves after price breaks key levels. These work well in trending markets and during high-volatility events.

## Strategy Variants

### 1. Donchian Channel Breakout
```python
# Classic turtle trading style
# Buy when price > highest high of last N periods
# Sell when price < lowest low of last N periods

params = {
    "entry_period": 20,    # 20-period high/low
    "exit_period": 10,     # 10-period opposite break
    "atr_stop_mult": 2.0,  # 2x ATR stop loss
}
```

### 2. Volume-Confirmed Breakout
```python
# Breakout + volume surge = higher probability
# Volume > 2x 20-period average on breakout

params = {
    "lookback": 20,
    "volume_mult": 2.0,
    "price_buffer": 0.001,  # 0.1% above/below level
}
```

### 3. Opening Range Breakout (ORB)
```python
# First 15-30 minutes define the range
# Break above high = long, break below low = short

params = {
    "range_minutes": 30,
    "entry_buffer": 0.0005,
    "stop_at_range_mid": True,
    "target_r": 2.0,  # 2:1 reward:risk
}
```

### 4. Liquidation Cascade Breakout (Native)
```python
# Our core strategy IS a momentum breakout strategy
# Liquidation cascade = forced buying/selling = momentum fuel
# Hawkes intensity spike = momentum ignition
# OFI confirmation = volume/flow validation

# This is the default STRATEGY_MODE=momentum
```

## Configuration for Momentum Breakout

```env
# .env for aggressive momentum
STRATEGY_MODE=momentum
CASCADE_THRESHOLD=2.5      # Lower = more signals
OFI_THRESHOLD=0.10         # Lower = more signals
MIN_EDGE=0.003             # Lower = more signals
SIGNAL_COOLDOWN_SECONDS=15 # Faster re-entry

MAX_HOLD_SECONDS=600       # 10 minutes max (let winners run)
MAX_POSITION_USDT=10000    # Larger positions
RISK_PER_TRADE_PCT=0.02    # 2% risk
```

## Breakout Levels to Monitor

### Crypto-Specific Levels
| Level Type | Examples |
|------------|----------|
| **Psychological** | $50k, $100k BTC; $3k, $5k ETH |
| **Previous ATH** | All-time highs |
| **Weekly/Monthly Open** | Institutional reference |
| **Funding Rate Extremes** | > 0.01% or < -0.01% |
| **Large Liquidation Clusters** | From Hawkes cascade alerts |

### Technical Levels
| Level | Calculation | Significance |
|-------|-------------|--------------|
| **20-day High/Low** | Donchian 20 | Classic breakout |
| **50-day MA** | SMA(50) | Medium-term trend |
| **200-day MA** | SMA(200) | Long-term trend |
| **VWAP Bands** | VWAP ± 2σ | Intraday mean reversion/breakout |
| **Volume Profile POC** | Highest volume price | Fair value |

## Risk Management for Breakouts

### False Breakout Protection
```python
# Require candle close beyond level (not just wick)
# Require volume confirmation
# Require OFI alignment
# Small buffer (0.05-0.1%) above/below level

def validate_breakout(price, level, volume, avg_volume, ofi, direction):
    if direction == "LONG":
        return (price > level * 1.0005 and 
                volume > avg_volume * 1.5 and 
                ofi > 0.1)
    else:
        return (price < level * 0.9995 and 
                volume > avg_volume * 1.5 and 
                ofi < -0.1)
```

### Trailing Stops for Winners
```python
# Move stop to breakeven after 1R profit
# Trail by ATR or fixed % after 2R

def update_trailing_stop(entry, current_price, atr, r_multiple):
    if current_price >= entry * (1 + 0.01 * r_multiple):  # 1R = 1%
        return max(stop_loss, current_price - atr * 2)
    return stop_loss
```

## Performance Expectations

| Market Regime | Win Rate | Avg R:R | Best Config |
|---------------|----------|---------|-------------|
| **Strong Trend** | 35-45% | 3:1 to 5:1 | Low threshold, wide stops |
| **Choppy/Range** | 25-35% | 1:1 to 2:1 | Avoid or mean reversion |
| **High Vol Breakout** | 40-50% | 2:1 to 4:1 | Volume confirmed |
| **Low Vol Breakout** | 30-40% | 1.5:1 to 3:1 | Avoid (false breakouts) |

## Combining with Liquidation Cascade

The Hawkes+OFI system naturally detects breakout momentum:

```
Liquidation Cascade → Hawkes λ spikes → Cascade Ratio > threshold
         ↓
    OFI confirms directional flow (buy pressure for long cascade)
         ↓
    Model P(Up) diverges from implied probability → EDGE
         ↓
    MOMENTUM BREAKOUT SIGNAL
```

### Enhanced Breakout Filters

```python
# Add to signal engine for higher quality breakouts
def enhanced_breakout_filter(signal, market_data):
    # 1. Price near key level
    near_level = abs(signal.entry_price - key_level) / key_level < 0.002
    
    # 2. Volume surge
    volume_surge = market_data.volume > market_data.avg_volume * 2
    
    # 3. Funding rate alignment
    funding_aligned = (signal.direction == "LONG" and funding < 0.0001) or \
                      (signal.direction == "SHORT" and funding > -0.0001)
    
    # 4. Open interest increasing (new money entering)
    oi_increasing = market_data.oi_change > 0
    
    return near_level and volume_surge and funding_aligned and oi_increasing
```

## Multi-Timeframe Confirmation

| Timeframe | Role | Confirmation |
|-----------|------|--------------|
| **1h/4h** | Trend Direction | MA alignment, higher highs/lows |
| **15m/30m** | Setup | Consolidation, volume dry-up |
| **5m/1m** | Entry | Cascade + OFI + breakout |

```python
# Only take 5m breakout if 1h trend aligns
if signal.timeframe == "5m" and trend_1h != signal.direction:
    return False  # Reject counter-trend breakout
```

## Backtesting Checklist

- [ ] Test on 1+ years of data
- [ ] Include commission + slippage (book sweep)
- [ ] Test different cascade thresholds (2.0, 3.0, 4.0, 5.0)
- [ ] Test with/without volume filter
- [ ] Test with/without funding rate filter
- [ ] Test different hold times (5min, 15min, 30min, 60min)
- [ ] Analyze false breakout rate
- [ ] Check performance by market regime (trend vs range)

## Live Trading Considerations

1. **Partial Fills** - Use IOC limit orders for better fills
2. **Slippage** - Expect 1-3 bps on breakouts (higher volatility)
3. **Latency** - 250ms simulation is conservative; real can be 50-100ms
4. **News Events** - Avoid 30 min before/after major news (CPI, FOMC, earnings)
5. **Funding Times** - 00:00, 08:00, 16:00 UTC - increased volatility