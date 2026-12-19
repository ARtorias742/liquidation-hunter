# RSI & MACD - Classic Indicators Reference

## Overview

Classic momentum and trend indicators for confirmation and filtering. Not core to the liquidation cascade strategy but useful for regime detection and signal validation.

---

## RSI (Relative Strength Index)

### Formula
```
RS = Average Gain / Average Loss (over N periods)
RSI = 100 - (100 / (1 + RS))
```

### Standard Parameters
| Parameter | Value | Description |
|-----------|-------|-------------|
| **Period** | 14 | Standard Wilder's period |
| **Overbought** | 70 | Potential reversal down |
| **Oversold** | 30 | Potential reversal up |
| **Neutral** | 50 | No momentum bias |

### Crypto-Adjusted Parameters
| Market | Period | Overbought | Oversold | Reason |
|--------|--------|------------|----------|--------|
| **BTC/ETH (Spot)** | 14 | 75 | 25 | Stronger trends |
| **BTC/ETH (Futures)** | 14 | 80 | 20 | Leverage amplifies |
| **Altcoins** | 14 | 70 | 30 | More mean reversion |
| **Scalping (5m)** | 7 | 80 | 20 | Faster signals |

### RSI Signals

| Signal | Condition | Reliability |
|--------|-----------|-------------|
| **Oversold Bounce** | RSI < 30 → crosses up 30 | Medium (needs trend filter) |
| **Overbought Rejection** | RSI > 70 → crosses down 70 | Medium (needs trend filter) |
| **Bullish Divergence** | Price lower low, RSI higher low | High (reversal warning) |
| **Bearish Divergence** | Price higher high, RSI lower high | High (reversal warning) |
| **Trend Strength** | RSI > 50 in uptrend, < 50 in downtrend | High (confirmation) |

### RSI + Hawkes Integration

```python
def rsi_hawkes_filter(hawkes_signal, rsi, rsi_period=14):
    """
    Filter Hawkes signals with RSI regime detection
    """
    # In strong uptrend: only take LONG signals
    if rsi > 60 and hawkes_signal.direction == "SHORT":
        return None  # Reject counter-trend
    
    # In strong downtrend: only take SHORT signals
    if rsi < 40 and hawkes_signal.direction == "LONG":
        return None  # Reject counter-trend
    
    # RSI divergence + Hawkes cascade = high probability
    if hawkes_signal.cascade_ratio > 4.0:
        if hawkes_signal.direction == "LONG" and rsi < 35:
            return "HIGH_CONVICTION_LONG"  # Oversold + cascade
        if hawkes_signal.direction == "SHORT" and rsi > 65:
            return "HIGH_CONVICTION_SHORT"  # Overbought + cascade
    
    return hawkes_signal
```

---

## MACD (Moving Average Convergence Divergence)

### Formula
```
MACD Line = EMA(12) - EMA(26)
Signal Line = EMA(MACD, 9)
Histogram = MACD Line - Signal Line
```

### Standard Parameters
| Parameter | Value |
|-----------|-------|
| **Fast EMA** | 12 |
| **Slow EMA** | 26 |
| **Signal EMA** | 9 |

### MACD Signals

| Signal | Condition | Type |
|--------|-----------|------|
| **Bullish Crossover** | MACD crosses above Signal | Trend reversal/continuation |
| **Bearish Crossover** | MACD crosses below Signal | Trend reversal/continuation |
| **Zero Line Cross** | MACD crosses 0 | Trend change |
| **Histogram Expansion** | Bars growing | Momentum acceleration |
| **Histogram Contraction** | Bars shrinking | Momentum deceleration |
| **Bullish Divergence** | Price lower low, MACD higher low | Reversal warning |
| **Bearish Divergence** | Price higher high, MACD lower high | Reversal warning |

### MACD + Hawkes Integration

```python
def macd_hawkes_filter(hawkes_signal, macd_line, signal_line, histogram):
    """
    Use MACD for trend context on Hawkes signals
    """
    macd_bullish = macd_line > signal_line
    macd_bearish = macd_line < signal_line
    histogram_growing = histogram > prev_histogram
    
    # MACD trend alignment
    if hawkes_signal.direction == "LONG":
        if not macd_bullish:
            return None  # MACD bearish, reject long
        if histogram_growing:
            hawkes_signal.edge += 0.003  # Boost edge
    
    elif hawkes_signal.direction == "SHORT":
        if not macd_bearish:
            return None  # MACD bullish, reject short
        if histogram_growing:
            hawkes_signal.edge += 0.003
    
    return hawkes_signal
```

---

## Combined RSI + MACD Regime Detector

```python
class RegimeDetector:
    def __init__(self):
        self.rsi_period = 14
        self.macd_fast = 12
        self.macd_slow = 26
        self.macd_signal = 9
    
    def detect_regime(self, rsi, macd_line, signal_line, histogram, adx=None):
        """
        Returns: 'STRONG_UPTREND', 'WEAK_UPTREND', 'RANGING', 
                 'WEAK_DOWNTREND', 'STRONG_DOWNTREND'
        """
        macd_bullish = macd_line > signal_line
        macd_bearish = macd_line < signal_line
        
        # Strong trends
        if rsi > 60 and macd_bullish and histogram > 0:
            if adx and adx > 25:
                return "STRONG_UPTREND"
            return "WEAK_UPTREND"
        
        if rsi < 40 and macd_bearish and histogram < 0:
            if adx and adx > 25:
                return "STRONG_DOWNTREND"
            return "WEAK_DOWNTREND"
        
        # Ranging
        if 40 <= rsi <= 60:
            return "RANGING"
        
        # Transitional
        if rsi > 60 and macd_bearish:
            return "UPTREND_WEAKENING"
        if rsi < 40 and macd_bullish:
            return "DOWNTREND_WEAKENING"
        
        return "UNCLEAR"

# Usage in signal engine
def apply_regime_filter(signal, regime):
    if regime == "RANGING":
        # Prefer mean reversion in ranging
        if signal.strategy_mode == "momentum":
            return None
        signal.edge += 0.002
    
    elif regime in ["STRONG_UPTREND", "STRONG_DOWNTREND"]:
        # Only take trend-following signals
        if regime == "STRONG_UPTREND" and signal.direction != "LONG":
            return None
        if regime == "STRONG_DOWNTREND" and signal.direction != "SHORT":
            return None
        signal.edge += 0.003
    
    elif regime in ["UPTREND_WEAKENING", "DOWNTREND_WEAKENING"]:
        # Reduce position size
        signal.position_size_usdt *= 0.5
    
    return signal
```

---

## Implementation Notes

### Calculation Efficiency
```python
# Use exponential moving averages (recursive O(1))
# Not simple moving averages (O(n))

def ema(current, prev_ema, period):
    alpha = 2 / (period + 1)
    return alpha * current + (1 - alpha) * prev_ema

# Wilder's smoothing (RSI uses this)
def wilder_smoothing(current, prev, period):
    return prev + (current - prev) / period
```

### Multi-Timeframe
```python
# Calculate on multiple timeframes simultaneously
timeframes = {
    "1m": {"rsi": None, "macd": None},
    "5m": {"rsi": None, "macd": None},
    "15m": {"rsi": None, "macd": None},
    "1h": {"rsi": None, "macd": None},
}

# Higher timeframe = regime, Lower timeframe = entry
regime = detect_regime(timeframes["1h"])
entry_signal = detect_entry(timeframes["5m"])
```

---

## Configuration for Paper Trading

```env
# RSI/MACD Settings (for regime detection, not primary signals)
RSI_ENABLED=true
RSI_PERIOD=14
RSI_OVERBOUGHT=70
RSI_OVERSOLD=30

MACD_ENABLED=true
MACD_FAST=12
MACD_SLOW=26
MACD_SIGNAL=9

REGIME_FILTER_ENABLED=true
ADX_ENABLED=true
ADX_PERIOD=14
ADX_TREND_THRESHOLD=25
```

---

## References

1. **Wilder (1978)** - "New Concepts in Technical Trading Systems" (RSI)
2. **Appel (1979)** - "The Moving Average Convergence Divergence Method" (MACD)
3. **Murphy (1999)** - "Technical Analysis of the Financial Markets"
4. **Crypto adaptations**: Various trading platforms