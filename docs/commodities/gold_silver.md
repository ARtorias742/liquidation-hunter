# Gold & Silver Trading - Commodity Strategy

## Overview

Precious metals (Gold, Silver) are ideal for the Hawkes+OFI liquidation cascade strategy due to:
- **24-hour global market** (like crypto)
- **Clear fundamental drivers** (USD, rates, inflation, geopolitics)
- **Strong seasonal patterns** (Indian wedding season, Chinese New Year)
- **High liquidity** on MCX and global exchanges
- **Physical delivery dynamics** creating expiry effects

---

## Gold (GC / MCX GOLD)

### Contract Specifications (MCX)
| Parameter | Value |
|-----------|-------|
| **Symbol** | GOLD (1kg), GOLDM (100g), GOLDPETAL (1g) |
| **Lot Size** | 1 kg (GOLD), 100g (GOLDM), 1g (GOLDPETAL) |
| **Tick Size** | ₹1 |
| **Trading Hours** | 9:00 AM - 11:30/11:55 PM IST |
| **Expiry** | Monthly (5th of month) |
| **Margin** | ~5-8% (SPAN + Exposure) |

### Key Drivers
| Driver | Impact on Gold | Monitoring |
|--------|----------------|------------|
| **USD/INR** | Inverse (stronger INR = lower MCX gold) | DXY, USDINR |
| **US Real Yields** | Inverse (higher yields = lower gold) | TIPS yields |
| **Inflation Expectations** | Positive | CPI, breakevens |
| **Central Bank Buying** | Positive | WGC reports |
| **Geopolitical Risk** | Positive (safe haven) | News sentiment |
| **Indian Demand** | Seasonal (Oct-Dec strong) | Import data |
| **ETF Flows** | Positive (GLD, IAU) | Daily flow data |

### Seasonal Patterns (Gold)
| Period | Tendency | Reason |
|--------|----------|--------|
| **Jan-Feb** | Weak | Post-holiday, Chinese NY prep |
| **Mar-Apr** | Mixed | Tax season, Akshaya Tritiya (Apr) |
| **May-Jul** | Weak | Monsoon, low jewelry demand |
| **Aug-Oct** | **STRONG** | Festival season, Diwali, weddings |
| **Nov-Dec** | Strong | Wedding season, year-end buying |

### Hawkes Parameters for Gold
```python
GOLD_HAWKES = {
    "mu": 0.02,       # Higher baseline (global 24h market)
    "alpha": 0.01,    # Stronger excitation
    "beta": 0.3,      # Medium decay (6.9s half-life)
    "w_ref": 5000000, # ₹50L reference (1kg ~₹60L)
}
# Stationarity: 0.01/0.3 = 0.033 ✓
```

### OFI Parameters for Gold
```python
GOLD_OFI = {
    "levels": 10,
    "depth_decay": 0.25,  # Slightly slower decay (deeper book)
}
```

### MCX Gold Strategy Config
```env
# .env for MCX Gold
EXECUTION_MODE=mcx_paper
MCX_SYMBOLS=GOLD,GOLDM
MAX_POSITION_INR=100000
RISK_PER_TRADE_PCT=0.02
CASCADE_THRESHOLD=3.0
OFI_THRESHOLD=0.15
MIN_EDGE=0.005
MAX_HOLD_SECONDS=600  # 10 min (gold trends longer)
```

---

## Silver (SI / MCX SILVER)

### Contract Specifications (MCX)
| Parameter | Value |
|-----------|-------|
| **Symbol** | SILVER (30kg), SILVERM (5kg), SILVERMIC (1kg) |
| **Lot Size** | 30 kg (SILVER), 5 kg (SILVERM), 1 kg (SILVERMIC) |
| **Tick Size** | ₹1 |
| **Trading Hours** | 9:00 AM - 11:30/11:55 PM IST |
| **Expiry** | Monthly (5th of month) |
| **Margin** | ~5-8% |

### Silver vs Gold Characteristics
| Aspect | Gold | Silver |
|--------|------|--------|
| **Volatility** | Lower | **2-3x Higher** |
| **Industrial Demand** | ~10% | **~50%** |
| **Gold/Silver Ratio** | - | 70-90 (mean revert) |
| **Liquidity (MCX)** | High | Medium-High |
| **Seasonality** | Oct-Dec | Sep-Nov (solar, industrial) |

### Key Additional Drivers for Silver
| Driver | Impact |
|--------|--------|
| **Industrial Production** | Positive (solar, electronics, EVs) |
| **Solar Installation** | Major driver (20% of demand) |
| **Gold/Silver Ratio** | Mean reversion trade |
| **Copper Correlation** | High (both industrial) |

### Hawkes Parameters for Silver
```python
SILVER_HAWKES = {
    "mu": 0.03,       # Higher baseline (more volatile)
    "alpha": 0.015,   # Stronger excitation
    "beta": 0.4,      # Faster decay (more noise)
    "w_ref": 150000,  # ₹1.5L reference (30kg ~₹2.5L)
}
# Stationarity: 0.015/0.4 = 0.0375 ✓
```

### Gold/Silver Ratio Strategy
```python
def gold_silver_ratio_signal(gold_price, silver_price):
    """
    Ratio = Gold (per 10g) / Silver (per kg) * 1000
    Or: Gold_kg_price / Silver_kg_price
    """
    ratio = gold_price / silver_price * 1000  # Adjust for units
    
    # Historical range: 65-95
    # Mean: ~78
    
    if ratio > 85:      # Silver cheap vs gold
        return {"gold": "SHORT", "silver": "LONG", "ratio": ratio}
    elif ratio < 70:    # Silver expensive vs gold
        return {"gold": "LONG", "silver": "SHORT", "ratio": ratio}
    return None
```

---

## Trading Strategies

### 1. Intraday Cascade (Primary)
- **Timeframe**: 5-min to 1-hour holds
- **Signal**: Hawkes cascade + OFI alignment
- **Best Hours**: 9:15-11:00 AM (open), 6:00-11:30 PM (US overlap)

### 2. Seasonal Trend (Swing)
- **Timeframe**: Days to weeks
- **Signal**: Seasonal tailwind + Hawkes regime
- **Aug-Dec**: Long bias with cascade confirmation

### 3. Gold/Silver Spread (Pairs)
- **Timeframe**: Weeks
- **Signal**: Ratio extremes + divergence in cascades
- **Hedge**: Long one, short other (market neutral)

### 4. Expiry Week Dynamics
```python
def expiry_week_adjustment(days_to_expiry):
    """
    Adjust strategy near expiry
    """
    if days_to_expiry <= 3:
        # Rollover week: volume shifts to next contract
        return {
            "reduce_position": 0.5,
            "wider_stops": True,
            "avoid_new_entries": True,
            "focus_rollover": True
        }
    elif days_to_expiry <= 7:
        return {
            "reduce_position": 0.75,
            "monitor_oi_shift": True
        }
    return {"normal": True}
```

---

## Risk Management for Precious Metals

### Volatility-Adjusted Stops
```python
# Gold: ~1.5% daily vol → 2-3% stop
# Silver: ~3% daily vol → 4-6% stop

GOLD_STOP_PCT = 0.025   # 2.5%
SILVER_STOP_PCT = 0.05  # 5%

# ATR-based (better)
GOLD_ATR_MULT = 2.0
SILVER_ATR_MULT = 2.5
```

### Position Sizing
```python
# Gold: 1kg lot = ~₹60L notional
# Silver: 30kg lot = ~₹2.5L notional

# For ₹10L account:
GOLD_MAX_LOTS = 1       # 1 lot = ₹60L (use GOLDM 100g)
SILVER_MAX_LOTS = 2     # 2 lots = ₹5L (use SILVERM 5kg)
```

### Margin Management
```python
# MCX margins change daily
# Monitor: SPAN + Exposure + ELM

def check_margin_safety(position, account_equity):
    margin_used = position.lots * margin_per_lot
    margin_pct = margin_used / account_equity
    
    if margin_pct > 0.5:      # > 50% margin used
        return "REDUCE"
    elif margin_pct > 0.3:    # > 30% margin used
        return "CAUTION"
    return "OK"
```

---

## Data & Execution

### MCX Data Feeds
| Vendor | Gold/Silver | Latency | Cost |
|--------|-------------|---------|------|
| **Kite Connect** | ✅ | ~100ms | ₹2k/mo |
| **TrueData** | ✅ | ~50ms | ₹3k/mo |
| **Global Datafeeds** | ✅ | ~10ms (colo) | ₹10k+/mo |

### Execution Considerations
```python
# MCX specific
MCX_CONFIG = {
    "lot_size_multiplier": 1,
    "stt_rate": 0.0001,      # 0.01% on sell (futures)
    "ctt_rate": 0.0001,      # Commodity Transaction Tax
    "gst_rate": 0.18,        # 18% on brokerage
    "stamp_duty": 0.00005,   # 0.005%
    "sebi_fees": 1e-8,       # ₹1 per crore
    "slippage_bps": 2-5,     # Higher than crypto
}
```

---

## Calendar Events to Watch

### Monthly
- **US CPI/PCE** (inflation) - Gold reactive
- **FOMC Minutes** - Rate expectations
- **Indian Import Data** - Physical demand
- **WGC/CPM Group Reports** - Supply/demand

### Quarterly
- **Central Bank Gold Reserves** (IMF data)
- **ETF Holdings** (GLD, SLV, Indian ETFs)
- **Mine Production Reports**

### Annual
- **Union Budget (Feb)** - Import duty changes
- **Diwali/Dhanteras (Oct-Nov)** - Peak demand
- **Akshaya Tritiya (Apr-May)** - Auspicious buying
- **Chinese New Year (Jan-Feb)** - Asian demand

---

## Performance Expectations

### Paper Trading Targets (Monthly)
| Metric | Gold | Silver |
|--------|------|--------|
| **Trades** | 20-40 | 15-30 |
| **Win Rate** | 50-55% | 45-50% |
| **Avg R:R** | 1.5:1 | 1.5:1 |
| **Net Return** | 3-5% | 5-8% |
| **Max DD** | 4-6% | 6-10% |

### Live Trading Adjustments
- Reduce position size by 50% initially
- Wider stops (add 0.5-1% for real slippage)
- Monitor margin daily
- Respect expiry week dynamics

---

## Integration with Liquidation Hunter

### Unified Config for Crypto + Commodities
```python
# Multi-asset symbol config
SYMBOL_CONFIGS = {
    "BTCUSDT": {"asset_class": "crypto", "exchange": "binance"},
    "ETHUSDT": {"asset_class": "crypto", "exchange": "binance"},
    "GOLD": {"asset_class": "commodity", "exchange": "mcx", "lot": "GOLDM"},
    "SILVER": {"asset_class": "commodity", "exchange": "mcx", "lot": "SILVERM"},
    "CRUDEOIL": {"asset_class": "commodity", "exchange": "mcx"},
}

# Asset-class specific params
ASSET_CLASS_PARAMS = {
    "crypto": {
        "hawkes_mu": 0.001, "hawkes_beta": 0.1,
        "max_hold_sec": 300, "stop_pct": 0.02
    },
    "commodity": {
        "hawkes_mu": 0.02, "hawkes_beta": 0.3,
        "max_hold_sec": 600, "stop_pct": 0.025
    },
    "commodity_volatile": {  # Silver, Crude
        "hawkes_mu": 0.03, "hawkes_beta": 0.4,
        "max_hold_sec": 600, "stop_pct": 0.05
    },
}
```

---

## References

1. **World Gold Council** - Gold demand trends
2. **Silver Institute** - Silver market reports
3. **MCX India** - Contract specifications, margins
4. **COMEX/ICE** - Global benchmarks
5. **LBMA** - London gold/silver fix