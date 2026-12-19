# Crude Oil Trading - Commodity Strategy

## Overview

Crude oil (WTI, Brent, MCX CRUDEOIL) is the most volatile major commodity, offering excellent opportunities for the Hawkes+OFI liquidation cascade strategy due to:
- **Extreme volatility** (2-3% daily moves common)
- **Clear fundamental drivers** (inventory, OPEC, geopolitics, USD)
- **24-hour global market** (NYMEX + ICE + MCX)
- **High leverage** (10-20x on futures)
- **Inventory-driven cascades** (weekly EIA/API data)

---

## MCX Crude Oil Specifications

| Parameter | Value |
|-----------|-------|
| **Symbol** | CRUDEOIL (100 bbl), CRUDEOILM (10 bbl) |
| **Lot Size** | 100 barrels (CRUDEOIL), 10 barrels (CRUDEOILM) |
| **Tick Size** | ₹1 |
| **Trading Hours** | 9:00 AM - 11:30/11:55 PM IST |
| **Expiry** | Monthly (19-20th of month) |
| **Margin** | ~8-12% (higher vol = higher margin) |
| **Quotation** | ₹ per barrel |

### Contract Months
- **Near month**: Highest volume/OI
- **Next month**: Rolling liquidity 5-7 days before expiry
- **Far months**: Low liquidity, avoid

---

## Key Fundamental Drivers

### 1. Inventory Data (Weekly - Highest Impact)
| Report | Day/Time (IST) | Impact |
|--------|----------------|--------|
| **API** (Private) | Tue 11:00 PM | Preview |
| **EIA** (Official) | Wed 8:00 PM | **PRIMARY** |
| **EIA Gasoline/Distillate** | Wed 8:00 PM | Crack spreads |

```python
# Inventory surprise = Actual - Expected
# Large draw (>2M bbl vs exp) = BULLISH
# Large build (>2M bbl vs exp) = BEARISH

def inventory_signal(actual, expected, previous):
    surprise = actual - expected
    if abs(surprise) > 1.5:  # >1.5M bbl surprise
        return "STRONG" if surprise < 0 else "WEAK"
    return "NEUTRAL"
```

### 2. OPEC+ Decisions
| Event | Frequency | Impact |
|-------|-----------|--------|
| **OPEC+ Meeting** | Monthly | Production quotas |
| **JMMC** | Monthly | Compliance review |
| **Ministerial** | Quarterly | Major policy shifts |

### 3. Geopolitical Risk
| Region | Current Relevance | Price Impact |
|--------|-------------------|--------------|
| **Middle East** | High (Iran, Saudi, Iraq) | +$5-20/bbl risk premium |
| **Russia/Ukraine** | High (sanctions) | Structural supply shift |
| **Venezuela/Iran** | Medium (sanctions relief) | Potential supply return |

### 4. USD & Macro
| Driver | Correlation | Mechanism |
|--------|-------------|-----------|
| **DXY (USD Index)** | -0.7 to -0.9 | Oil priced in USD |
| **US Rates** | Negative | Stronger USD, demand destruction |
| **Global GDP** | Positive | Demand growth |
| **China PMI** | Positive | Largest importer |

---

## Seasonal Patterns

| Period | Tendency | Drivers |
|--------|----------|---------|
| **Jan-Feb** | Weak | Post-winter, refinery maintenance |
| **Mar-Apr** | **Strong** | Spring refinery turnarounds ending, driving season prep |
| **May-Jul** | **Strong** | **US driving season** (Memorial Day to Labor Day) |
| **Aug-Sep** | Mixed | End of driving season, hurricane risk |
| **Oct-Nov** | Weak | Refinery maintenance, shoulder season |
| **Dec** | Mixed | Winter heating, year-end positioning |

### Hurricane Season (Jun-Nov)
- **Gulf of Mexico** production shut-ins
- **Refinery** closures (TX/LA)
- **Price spikes** of $3-10/bbl per major storm

---

## Hawkes Parameters for Crude Oil

```python
CRUDEOIL_HAWKES = {
    "mu": 0.05,        # High baseline (very active)
    "alpha": 0.02,     # Strong excitation (large liquidations)
    "beta": 0.5,       # Fast decay (noise filters quickly)
    "w_ref": 50000,    # ₹50k reference (100 bbl ~₹6-7L)
}
# Stationarity: 0.02/0.5 = 0.04 ✓
# Half-life: ln(2)/0.5 = 1.39 seconds (very fast)
```

### Why Faster Decay?
- Crude has more "noise" trades
- Cascades are shorter but more intense
- Need to distinguish signal from noise quickly

---

## OFI Parameters for Crude Oil

```python
CRUDEOIL_OFI = {
    "levels": 10,
    "depth_decay": 0.35,  # Slightly faster (thinner book)
}
```

### MCX Crude Order Book Characteristics
- **Typical spread**: ₹1-3 (1-3 bps)
- **Depth**: 50-200 lots per level near top
- **Liquidity**: Best in near-month, 9AM-11PM
- **US overlap** (6PM-11:30PM): Highest volume

---

## Trading Strategies

### 1. Inventory Day Strategy (Wednesday)
```python
def wednesday_inventory_strategy():
    """
    Special handling for EIA Wednesdays
    """
    # Pre-report (2PM-8PM IST): Reduce risk, widen stops
    # Report release (8PM): No new entries 30min before/after
    # Post-report (8:30PM+): Trade the reaction with cascade confirmation
    
    schedule = {
        "14:00-20:00": {"risk_mult": 0.5, "no_new": False},
        "20:00-20:30": {"risk_mult": 0, "no_new": True},   # Blackout
        "20:30-22:00": {"risk_mult": 1.5, "cascade_only": True},
        "22:00+": {"risk_mult": 1.0, "normal": True}
    }
    return schedule
```

### 2. OPEC Meeting Strategy
```python
def opec_meeting_strategy():
    """
    Monthly OPEC+ meeting (usually 1st week)
    """
    # Pre-meeting: Position for expected outcome
    # Meeting day: Blackout during headlines
    # Post-meeting: Trade the surprise
    
    return {
        "pre_3days": "reduce_risk_50",
        "meeting_day": "blackout_during_presser",
        "post_2days": "cascade_breakout_focus"
    }
```

### 3. Spread Trading (Crude vs Products)
```python
# Crack spreads: Gasoline/Heating Oil vs Crude
# Refiner margin proxy

CRACK_SPREADS = {
    "gasoline_crack": "RB - CL",      # RBOB Gasoline - WTI
    "heating_oil_crack": "HO - CL",   # Heating Oil - WTI
    "321_crack": "2*RB + HO - 3*CL",  # Refinery margin
}

# Trade crack spread widening/narrowing
# Less directional risk, more fundamental
```

### 4. Calendar Spread (Near vs Far Month)
```python
# Contango/Backwardation trading
# MCX: Near month vs Next month

def calendar_spread_signal(near_price, far_price, days_to_expiry):
    spread = far_price - near_price
    annualized = spread / near_price * 365 / days_to_expiry
    
    if annualized > 0.15:      # Steep contango (>15% annualized)
        return "SELL_NEAR_BUY_FAR"  # Carry trade
    elif annualized < -0.05:   # Backwardation
        return "BUY_NEAR_SELL_FAR"  # Tight supply
    return None
```

---

## Risk Management for Crude Oil

### Volatility-Adjusted Stops
```python
# Crude: 2-4% daily vol normal, 5-10% on event days

CRUDE_STOP_PCT = {
    "normal": 0.04,      # 4% normal days
    "event": 0.06,       # 6% event days (EIA, OPEC)
    "extreme": 0.08,     # 8% extreme (geopolitical)
}

# ATR-based (preferred)
CRUDE_ATR_MULT = {
    "normal": 2.0,
    "event": 2.5,
    "extreme": 3.0,
}
```

### Position Sizing
```python
# MCX CRUDEOIL: 100 bbl lot = ~₹6-7L notional
# CRUDEOILM: 10 bbl lot = ~₹60-70k notional

# For ₹10L account:
MAX_CRUDEOIL_LOTS = 1       # Use CRUDEOILM for granularity
MAX_CRUDEOILM_LOTS = 10     # 10 lots = 100 bbl equivalent

# Risk per trade: 2% = ₹20k
# 4% stop = ₹20k / 0.04 = ₹5L position = ~7 CRUDEOILM lots
```

### Margin Management
```python
# Crude margins higher due to volatility
# Typical: 10-15% of notional

def crude_margin_check(position, equity):
    margin_used = position.lots * margin_per_lot
    if margin_used / equity > 0.4:   # 40% margin usage
        return "REDUCE"
    return "OK"
```

---

## Event Calendar Integration

### Automated Event Detection
```python
CRUDE_EVENTS = {
    "weekly": [
        {"name": "API_INVENTORY", "day": "Tue", "time": "23:00", "impact": "MEDIUM"},
        {"name": "EIA_INVENTORY", "day": "Wed", "time": "20:00", "impact": "HIGH"},
    ],
    "monthly": [
        {"name": "OPEC_MEETING", "window": "1st_week", "impact": "HIGH"},
        {"name": "JMMC", "window": "mid_month", "impact": "MEDIUM"},
    ],
    "quarterly": [
        {"name": "OPEC_MINISTERIAL", "impact": "VERY_HIGH"},
    ],
    "ad_hoc": [
        {"name": "GEOPOLITICAL", "impact": "VERY_HIGH"},
        {"name": "SPR_RELEASE", "impact": "HIGH"},
        {"name": "HURRICANE", "impact": "HIGH", "season": "Jun-Nov"},
    ]
}

def get_todays_risk_multiplier():
    today = datetime.now()
    for event in CRUDE_EVENTS["weekly"]:
        if today.weekday() == event_day and is_near_time(event_time):
            return EVENT_RISK_MULT[event["impact"]]
    return 1.0
```

---

## MCX vs Global Arbitrage

### Price Relationship
```
MCX_CRUDE ≈ (NYMEX_WTI * USDINR) + Premium/Discount
```

### Typical Premium/Discount
| Condition | MCX vs NYMEX*USDINR | Reason |
|-----------|---------------------|--------|
| **Normal** | +₹50-200/bbl | Cost of carry, local demand |
| **Supply Tight** | +₹200-500 | Indian demand > supply |
| **Global Glut** | -₹100 to +₹50 | Cheaper globally |
| **Rupee Weakness** | Higher premium | Import cost passed through |

### Arbitrage Signal
```python
def mcx_nymex_arb_signal(mcx_price, nymex_price, usdinr):
    fair_mcx = nymex_price * usdinr + transport_cost  # ~₹100/bbl
    diff = mcx_price - fair_mcx
    
    if diff > 300:      # MCX expensive
        return {"mcx": "SHORT", "nymex": "LONG", "diff": diff}
    elif diff < -100:   # MCX cheap
        return {"mcx": "LONG", "nymex": "SHORT", "diff": diff}
    return None
```

---

## Performance Expectations

### Paper Trading Targets (Monthly)
| Metric | Target |
|--------|--------|
| **Trades** | 30-60 (more active) |
| **Win Rate** | 45-50% |
| **Avg R:R** | 1.5:1 |
| **Net Return** | 8-15% (higher vol = more opportunity) |
| **Max DD** | 8-12% |

### Key Success Factors
1. **Respect inventory days** - 50% of PnL comes from 4 days/month
2. **Manage overnight risk** - Crude gaps on geopolitical news
3. **Use CRUDEOILM** - Better granularity for risk management
4. **Track crack spreads** - Early signal for crude direction
5. **Monitor USDINR** - Major driver for MCX pricing

---

## Configuration for MCX Crude

```env
# .env for MCX Crude Oil
EXECUTION_MODE=mcx_paper
MCX_SYMBOLS=CRUDEOILM,CRUDEOIL
MAX_POSITION_INR=100000
RISK_PER_TRADE_PCT=0.02
CASCADE_THRESHOLD=2.5        # Lower for more signals
OFI_THRESHOLD=0.10
MIN_EDGE=0.003
MAX_HOLD_SECONDS=300         # 5 min (crude moves fast)
HAWKES_MU=0.05
HAWKES_ALPHA=0.02
HAWKES_BETA=0.5
```

---

## References

1. **EIA** - Weekly Petroleum Status Report
2. **API** - Weekly Statistical Bulletin
3. **OPEC** - Monthly Oil Market Report
4. **IEA** - Oil Market Report
5. **CME Group** - WTI Crude Oil Futures specs
6. **MCX India** - Crude Oil contract specifications
7. **Baker Hughes** - Rig count (weekly, Friday)