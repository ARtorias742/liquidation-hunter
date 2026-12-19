# Watchlist Management

## Overview

Structured watchlist system for tracking potential trades across crypto, equities, and commodities. Integrates with Liquidation Hunter signals for entry timing.

---

## Watchlist Tiers

### Tier 1: Core Crypto (Always Monitoring)
| Symbol | Exchange | Bias | Key Levels | Catalyst | Size | Status |
|--------|----------|------|------------|----------|------|--------|
| BTCUSDT | Binance | | | | | 🟢 Active |
| ETHUSDT | Binance | | | | | 🟢 Active |
| SOLUSDT | Binance | | | | | 🟢 Active |

### Tier 2: Extended Crypto (Opportunistic)
| Symbol | Exchange | Bias | Key Levels | Catalyst | Size | Status |
|--------|----------|------|------------|----------|------|--------|
| BNBUSDT | Binance | | | | | 🟡 Watch |
| XRPUSDT | Binance | | | | | 🟡 Watch |
| ADAUSDT | Binance | | | | | 🟡 Watch |
| DOGEUSDT | Binance | | | | | 🟡 Watch |
| AVAXUSDT | Binance | | | | | 🟡 Watch |
| LINKUSDT | Binance | | | | | 🟡 Watch |
| MATICUSDT | Binance | | | | | 🟡 Watch |
| ARBUSDT | Binance | | | | | 🟡 Watch |
| OPUSDT | Binance | | | | | 🟡 Watch |

### Tier 3: Indian Equities (NSE)
| Symbol | Sector | Bias | Entry Zone | Stop | Target | Catalyst | Status |
|--------|--------|------|------------|------|--------|----------|--------|
| RELIANCE | Oil & Gas | | | | | | 🟡 Watch |
| TCS | IT | | | | | | 🟡 Watch |
| HDFCBANK | Banking | | | | | | 🟡 Watch |
| INFY | IT | | | | | | 🟡 Watch |
| ICICIBANK | Banking | | | | | | 🟡 Watch |
| BAJFINANCE | NBFC | | | | | | 🟡 Watch |
| LT | Construction | | | | | | 🟡 Watch |
| AXISBANK | Banking | | | | | | 🟡 Watch |
| SBIN | Banking | | | | | | 🟡 Watch |
| BHARTIARTL | Telecom | | | | | | 🟡 Watch |

### Tier 4: Commodities (MCX)
| Symbol | Exchange | Bias | Entry Zone | Stop | Target | Seasonal | Status |
|--------|----------|------|------------|------|--------|----------|--------|
| GOLDM | MCX | | | | | Oct-Dec 🟢 | 🟡 Watch |
| SILVERM | MCX | | | | | Sep-Nov 🟢 | 🟡 Watch |
| CRUDEOILM | MCX | | | | | Mar-Jul 🟢 | 🟡 Watch |
| COPPERM | MCX | | | | | | 🟡 Watch |
| NATGASM | MCX | | | | | Nov-Mar 🟢 | 🟡 Watch |

---

## Watchlist Entry Criteria

### Crypto (Liquidation Hunter)
```python
def crypto_watchlist_criteria(symbol):
    return {
        "liquidity": "24h volume > $100M",
        "exchange": "Binance Futures available",
        "hawkes_calibrated": "Params calibrated on 30d data",
        "ofi_reliable": "Depth 20 levels active",
        "correlation_btc": "< 0.85 for diversification",
    }
```

### Equities (30-Day Explosion)
```python
def equity_watchlist_criteria(symbol):
    return {
        "market_cap": "500-5000 Cr (smallcap) OR >10000 Cr (largecap)",
        "fundamental_score": "> 70/100 (see company_screening.md)",
        "technical_setup": "Compression / Breakout / Pullback",
        "catalyst": "Earnings / Corporate Action / Policy / Sector",
        "institutional_interest": "FII/DII accumulation OR low ownership",
        "liquidity": "Daily volume > ₹10 Cr",
    }
```

### Commodities
```python
def commodity_watchlist_criteria(symbol):
    return {
        "seasonal_tailwind": "Current month in favorable window",
        "inventory_trend": "Drawing / Building per strategy",
        "macro_aligned": "USD / Rates / China data supportive",
        "mcx_liquidity": "Near-month OI > 5000 lots",
        "carry_cost": "Contango/Backwardation understood",
    }
```

---

## Watchlist Scoring

### Composite Score (0-100)
```python
def calculate_watchlist_score(asset):
    weights = {
        "fundamental": 0.30,    # Equities only
        "technical": 0.25,      # Setup quality
        "catalyst": 0.20,       # Near-term trigger
        "flow": 0.15,           # Institutional/Smart money
        "risk_reward": 0.10,    # R:R at current levels
    }
    
    # Asset-class adjustments
    if asset.class == "crypto":
        weights = {"technical": 0.35, "flow": 0.25, "catalyst": 0.20, "risk_reward": 0.20}
    elif asset.class == "commodity":
        weights = {"technical": 0.30, "catalyst": 0.25, "seasonal": 0.20, "flow": 0.15, "risk_reward": 0.10}
    
    return sum(score * weight for score, weight in zip(scores, weights.values()))
```

### Score Interpretation
| Score | Tier | Action |
|-------|------|--------|
| **80-100** | T1 - Core | Full position, aggressive entry |
| **65-79** | T2 - Primary | Standard position, normal entry |
| **50-64** | T3 - Secondary | Half position, patient entry |
| **40-49** | T4 - Speculative | Small position, wait for trigger |
| **< 40** | T5 - Monitor | No position, track only |

---

## Entry Trigger System

### Trigger Types
| Trigger | Description | Timeframe | Reliability |
|---------|-------------|-----------|-------------|
| **Cascade+OFI** | Hawkes cascade + OFI alignment | 5m-1h | High |
| **Breakout+Volume** | Price > Resistance + 2x vol | 15m-4h | Medium-High |
| **VWAP Reclaim** | Price reclaims VWAP after dip | 5m-1h | Medium |
| **Support Bounce** | Price at key support + OFI+ | 15m-4h | Medium |
| **Earnings Gap** | Post-earnings drift | Daily | Low-Medium |
| **Seasonal Entry** | Calendar-based seasonal window | Weekly | Medium |

### Trigger Scoring
```python
def score_trigger(trigger, asset):
    base_scores = {
        "CASCADE_OFI": 90,
        "BREAKOUT_VOLUME": 75,
        "VWAP_RECLAIM": 70,
        "SUPPORT_BOUNCE": 65,
        "EARNINGS_GAP": 50,
        "SEASONAL": 60,
    }
    
    # Adjust for asset class
    if asset.class == "crypto":
        base_scores["CASCADE_OFI"] += 10
    elif asset.class == "equity":
        base_scores["EARNINGS_GAP"] += 15
    elif asset.class == "commodity":
        base_scores["SEASONAL"] += 15
    
    return base_scores.get(trigger, 50)
```

---

## Position Management from Watchlist

### From Watchlist to Position
```python
def watchlist_to_position(watchlist_item, trigger):
    """
    Convert watchlist idea to actual position
    """
    if watchlist_item.score < 50:
        return None  # Below threshold
    
    if trigger.score < 60:
        return None  # Weak trigger
    
    # Position sizing based on tier
    tier_sizing = {
        "T1": 1.0,    # Full size
        "T2": 0.75,   # 75%
        "T3": 0.5,    # 50%
        "T4": 0.25,   # 25%
    }
    
    base_size = get_base_position_size(watchlist_item.asset_class)
    tier = watchlist_item.tier
    
    return {
        "symbol": watchlist_item.symbol,
        "size": base_size * tier_sizing.get(tier, 0.25),
        "entry_type": "LIMIT" if trigger.type in ["SUPPORT_BOUNCE", "VWAP_RECLAIM"] else "MARKET",
        "stop_loss": calculate_stop(watchlist_item, trigger),
        "take_profit": calculate_target(watchlist_item, trigger),
        "max_hold": get_max_hold(watchlist_item.asset_class),
    }
```

---

## Watchlist Maintenance

### Daily (5 min)
- [ ] Update scores for moved assets
- [ ] Check for new catalysts (news, earnings, data)
- [ ] Remove stale ideas (> 30 days no trigger)
- [ ] Add new candidates from screens

### Weekly (30 min)
- [ ] Full re-score all watchlist items
- [ ] Review tier assignments
- [ ] Check correlation across watchlist
- [ ] Update seasonal/commodity calendars
- [ ] Archive completed trades

### Monthly (1 hour)
- [ ] Strategy alignment review
- [ ] Parameter sensitivity check
- [ ] Performance attribution by watchlist source
- [ ] Add/remove based on structural changes
- [ ] Refresh fundamental data (equities)

---

## Watchlist Database Schema

```sql
CREATE TABLE watchlist (
    id INTEGER PRIMARY KEY,
    symbol TEXT NOT NULL,
    asset_class TEXT NOT NULL,  -- crypto/equity/commodity
    exchange TEXT,
    tier TEXT NOT NULL,  -- T1/T2/T3/T4/T5
    score REAL,  -- 0-100
    
    # Fundamentals (equities)
    market_cap REAL,
    pe_ratio REAL,
    revenue_cagr REAL,
    pat_cagr REAL,
    roe REAL,
    promoter_holding REAL,
    
    # Technical
    bias TEXT,  -- BULLISH/BEARISH/NEUTRAL
    support_level REAL,
    resistance_level REAL,
    vwap_level REAL,
    
    # Catalyst
    catalyst_type TEXT,  -- EARNINGS/CORP_ACTION/POLICY/SEASONAL/TECHNICAL
    catalyst_date TEXT,
    catalyst_description TEXT,
    
    # Risk Management
    entry_zone_low REAL,
    entry_zone_high REAL,
    stop_loss REAL,
    target_1 REAL,
    target_2 REAL,
    target_3 REAL,
    position_size_pct REAL,
    max_hold_days INTEGER,
    
    # Tracking
    added_date TEXT,
    last_updated TEXT,
    last_triggered TEXT,
    trigger_count INTEGER DEFAULT 0,
    hit_count INTEGER DEFAULT 0,
    status TEXT DEFAULT 'ACTIVE',  -- ACTIVE/ARCHIVED/REMOVED
    notes TEXT
);

CREATE INDEX idx_watchlist_symbol ON watchlist(symbol);
CREATE INDEX idx_watchlist_tier ON watchlist(tier);
CREATE INDEX idx_watchlist_status ON watchlist(status);
```

---

## Integration with Liquidation Hunter

### Real-Time Watchlist Alerts
```python
class WatchlistAlertManager:
    def __init__(self, watchlist_db, hawkes, ofi):
        self.watchlist = watchlist_db
        self.hawkes = hawkes
        self.ofi = ofi
    
    async def on_cascade_alert(self, symbol, cascade_data):
        """Check if cascading symbol is on watchlist"""
        item = self.watchlist.get(symbol)
        if not item or item.status != 'ACTIVE':
            return
        
        # Check alignment
        if item.bias == "BULLISH" and cascade_data.direction == "UP":
            await self.send_alert({
                "type": "CASCADE_ALIGNMENT",
                "symbol": symbol,
                "watchlist_tier": item.tier,
                "cascade_ratio": cascade_data.cascade_ratio,
                "suggested_action": "ENTER_LONG",
                "entry_zone": f"{item.entry_zone_low}-{item.entry_zone_high}",
                "stop": item.stop_loss,
                "targets": [item.target_1, item.target_2, item.target_3],
            })
    
    async def on_ofi_extreme(self, symbol, ofi_value):
        """OFI extreme on watchlist symbol"""
        item = self.watchlist.get(symbol)
        if not item:
            return
        
        if abs(ofi_value) > 0.3:  # Strong OFI
            direction = "LONG" if ofi_value > 0 else "SHORT"
            if item.bias == direction or item.bias == "NEUTRAL":
                await self.send_alert({
                    "type": "OFI_EXTREME",
                    "symbol": symbol,
                    "ofi": ofi_value,
                    "suggested_action": f"ENTER_{direction}",
                })
```

### Dashboard Integration
```python
# Watchlist panel on main dashboard
WATCHLIST_PANEL = {
    "columns": [
        "Symbol", "Tier", "Score", "Bias", "Catalyst",
        "Entry Zone", "Stop", "Target", "Status", "Last Signal"
    ],
    "filters": ["asset_class", "tier", "status", "bias"],
    "sort": ["tier", "-score"],
    "highlight": {
        "CASCADE_ACTIVE": "🔴 Pulse animation",
        "OFI_EXTREME": "🟡 Border flash",
        "NEAR_ENTRY": "🟢 Green background",
    }
}
```

---

## Watchlist Templates

### Crypto Swing Trade
```
SYMBOL: BTCUSDT
TIER: T1
SCORE: 85
ASSET_CLASS: crypto
BIAS: BULLISH
CATALYST: TECHNICAL - Hawkes cascade regime
ENTRY_ZONE: 44000-45000
STOP: 43000
TARGETS: 47000, 50000, 52000
SIZE: 3% portfolio
MAX_HOLD: 7 days
NOTES: Waiting for cascade + OFI alignment. Strong support at 44k.
```

### Equity 30-Day Explosion
```
SYMBOL: TATAELXSI
TIER: T2
SCORE: 72
ASSET_CLASS: equity
EXCHANGE: NSE
BIAS: BULLISH
CATALYST: FUNDAMENTAL - ER&D deal wins + earnings momentum
SECTOR: IT Services
ENTRY_ZONE: 7200-7350
STOP: 6800
TARGETS: 8200, 8800, 9500
SIZE: 4% portfolio
MAX_HOLD: 30 days
FUNDAMENTALS: Rev CAGR 25%, PAT CAGR 30%, ROE 28%, Promoter 45%
NOTES: Cup & handle forming. FII accumulation last 3 months.
```

### Commodity Seasonal
```
SYMBOL: GOLDM
TIER: T2
SCORE: 68
ASSET_CLASS: commodity
EXCHANGE: MCX
BIAS: BULLISH
CATALYST: SEASONAL - Diwali/wedding demand (Oct-Dec)
SEASONAL_WINDOW: Oct 1 - Dec 31
ENTRY_ZONE: 60500-61000 (per 10g)
STOP: 59000
TARGETS: 63000, 65000, 68000
SIZE: 2% portfolio
MAX_HOLD: 60 days
MACRO: USD weakening, Central bank buying, India demand strong
NOTES: Using GOLDM (100g) for granularity. Monitor USDINR.
```

---

## Automation Rules

```python
AUTO_RULES = {
    "archive_if": [
        "status == 'ACTIVE' AND days_since_update > 60",
        "trigger_count > 5 AND hit_count == 0",
        "catalyst_date passed AND no position taken",
    ],
    "promote_if": [
        "tier in ['T3','T4'] AND score > 75 AND trigger_hit",
        "tier == 'T2' AND score > 85 AND 2+ successful trades",
    ],
    "demote_if": [
        "tier in ['T1','T2'] AND score < 50",
        "tier == 'T1' AND max_drawdown_on_idea > 10%",
    ],
    "remove_if": [
        "fundamental_deteriorated (equity)",
        "delisted / contract expired (commodity)",
        "liquidity dried up (crypto)",
    ],
}
```

---

## Review Checklist

### Pre-Market (Daily)
- [ ] Any watchlist items with catalyst today?
- [ ] Any near entry zones?
- [ ] Hawkes/OFI alignment on watchlist symbols?
- [ ] Correlation check - not all same direction?

### Post-Market (Daily)
- [ ] Update scores for moved items
- [ ] Record any triggers hit/missed
- [ ] Note emotional bias on any item

### Weekly Deep Dive
- [ ] Re-score all T1/T2 items
- [ ] Check T3/T4 for promotion
- [ ] Archive stale items
- [ ] Add new from screens
- [ ] Correlation matrix review

### Monthly Strategy Alignment
- [ ] Watchlist composition matches strategy allocation
- [ ] Asset class balance appropriate
- [ ] Risk budget aligned
- [ ] Performance attribution by watchlist source