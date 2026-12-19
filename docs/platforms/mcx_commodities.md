# MCX Commodities Integration

## Overview

Integration plan for Multi Commodity Exchange of India (MCX) for commodity futures trading using liquidation cascade detection.

## Current Status: 📋 PLANNED

**Not yet implemented.** The current system only supports crypto exchanges.

## MCX Overview

| Attribute | Details |
|-----------|---------|
| **Full Name** | Multi Commodity Exchange of India Ltd |
| **Location** | Mumbai, India |
| **Regulator** | SEBI (since 2015) |
| **Trading Hours** | **Morning**: 9:00 AM - 5:00 PM IST<br>**Evening**: 5:00 PM - 11:30/11:55 PM IST (varies by commodity) |
| **Settlement** | T+1 (most), T+0 (some) |
| **Contract Types** | Futures, Options (on select) |
| **Lot Sizes** | Fixed per commodity (e.g., Gold 1kg, Silver 30kg, Crude Oil 100 barrels) |

## MCX Commodity Categories

### Precious Metals (Most Liquid)
| Symbol | Name | Lot Size | Tick Size | Trading Hours |
|--------|------|----------|-----------|---------------|
| **GOLD** | Gold | 1 kg | ₹1 | 9:00 AM - 11:30 PM |
| **GOLDM** | Gold Mini | 100 g | ₹1 | 9:00 AM - 11:30 PM |
| **GOLDPETAL** | Gold Petal | 1 g | ₹1 | 9:00 AM - 11:30 PM |
| **SILVER** | Silver | 30 kg | ₹1 | 9:00 AM - 11:30 PM |
| **SILVERM** | Silver Mini | 5 kg | ₹1 | 9:00 AM - 11:30 PM |
| **SILVERMIC** | Silver Micro | 1 kg | ₹1 | 9:00 AM - 11:30 PM |

### Base Metals
| Symbol | Name | Lot Size | Tick Size | Trading Hours |
|--------|------|----------|-----------|---------------|
| **COPPER** | Copper | 2500 kg | ₹0.05 | 9:00 AM - 11:30 PM |
| **COPPERM** | Copper Mini | 250 kg | ₹0.05 | 9:00 AM - 11:30 PM |
| **ZINC** | Zinc | 5000 kg | ₹0.05 | 9:00 AM - 11:30 PM |
| **ZINCMINI** | Zinc Mini | 1000 kg | ₹0.05 | 9:00 AM - 11:30 PM |
| **LEAD** | Lead | 5000 kg | ₹0.05 | 9:00 AM - 11:30 PM |
| **LEADMINI** | Lead Mini | 1000 kg | ₹0.05 | 9:00 AM - 11:30 PM |
| **NICKEL** | Nickel | 250 kg | ₹0.10 | 9:00 AM - 11:30 PM |
| **NICKELM** | Nickel Mini | 25 kg | ₹0.10 | 9:00 AM - 11:30 PM |
| **ALUMINIUM** | Aluminium | 5000 kg | ₹0.05 | 9:00 AM - 11:30 PM |
| **ALUMINI** | Aluminium Mini | 1000 kg | ₹0.05 | 9:00 AM - 11:30 PM |

### Energy
| Symbol | Name | Lot Size | Tick Size | Trading Hours |
|--------|------|----------|-----------|---------------|
| **CRUDEOIL** | Crude Oil | 100 barrels | ₹1 | 9:00 AM - 11:30 PM |
| **CRUDEOILM** | Crude Oil Mini | 10 barrels | ₹1 | 9:00 AM - 11:30 PM |
| **NATURALGAS** | Natural Gas | 1250 mmBtu | ₹0.10 | 9:00 AM - 11:30 PM |
| **NATGASM** | Natural Gas Mini | 250 mmBtu | ₹0.10 | 9:00 AM - 11:30 PM |

### Agricultural (Less Liquid)
| Symbol | Name | Lot Size | Tick Size | Trading Hours |
|--------|------|----------|-----------|---------------|
| **COTTON** | Cotton | 25 bales | ₹10 | 9:00 AM - 5:00 PM |
| **CARDAMOM** | Cardamom | 100 kg | ₹0.10 | 9:00 AM - 5:00 PM |
| **CPO** | Crude Palm Oil | 10 MT | ₹1 | 9:00 AM - 5:00 PM |
| **KAPAS** | Kapas (Raw Cotton) | 2000 kg | ₹0.50 | 9:00 AM - 5:00 PM |

## Data Feed Options

### MCX Authorized Vendors

| Vendor | WebSocket | REST | Historical | Cost/Month | Latency |
|--------|-----------|------|------------|------------|---------|
| **MCX Official** | ✅ | ✅ | ✅ | ₹10,000+ | ~10-50ms |
| **Global Datafeeds** | ✅ | ❌ | ✅ | ₹5,000+ | ~5-20ms (colo) |
| **TrueData** | ✅ | ❌ | ✅ | ₹2,000-4,000 | ~10-50ms |
| **Kite Connect** | ✅ | ✅ | ✅ | ₹2,000 | ~50-100ms |
| **Angel One** | ✅ | ✅ | ✅ | Free* | ~100-200ms |
| **Upstox** | ✅ | ✅ | ✅ | Free* | ~100-200ms |
| **Fyers** | ✅ | ✅ | ✅ | Free* | ~100-200ms |

*Free with active trading account

### Recommended: Kite Connect / Angel One / Upstox
- Cover both NSE equity + MCX commodities
- Single API for multi-asset
- Good enough latency for 5-min+ hold strategies

## Implementation Plan

### Phase 1: MCX Feed Adapter
```python
# src/feeds/mcx_ws.py
class MCXWSClient:
    """MCX WebSocket client for real-time commodity data."""
    
    # Commodity-specific: multiple expiry contracts
    async def subscribe_contract(self, symbol: str, expiry: str):
        """Subscribe to specific contract (e.g., GOLD24DEC)."""
        
    async def subscribe_continuous(self, symbol: str):
        """Subscribe to continuous/near-month contract."""
        
    def get_active_contracts(self, symbol: str) -> list[str]:
        """Get list of active expiries for a commodity."""
```

### Phase 2: Contract Management
```python
# src/execution/mcx_broker.py
class MCXBroker(BrokerInterface):
    """MCX execution via broker API."""
    
    # Handle rollover
    async def roll_position(self, symbol: str, from_expiry: str, to_expiry: str):
        """Roll position to next expiry."""
        
    # Handle delivery (rare for speculators)
    async def check_delivery_risk(self, symbol: str, expiry: str) -> bool:
        """Check if position risks physical delivery."""
```

### Phase 3: Strategy Adaptation
- **Multiple Expiries**: Track liquidation cascades per contract
- **Rollover Effects**: Volume shifts 3-5 days before expiry
- **Seasonality**: Strong seasonal patterns (gold Diwali, oil driving season)
- **Global Correlation**: MCX prices track COMEX/LME with INR/USD adjustment

## Key Differences: Crypto vs Commodities

| Aspect | Binance Futures | MCX Commodities |
|--------|----------------|-----------------|
| **Trading Hours** | 24/7 | 9AM-11:30PM (14.5 hrs) |
| **Expiry** | Perpetual | Monthly/Quarterly |
| **Rollover** | N/A | Critical (3-5 days pre-expiry) |
| **Delivery** | Cash only | Physical possible |
| **Liquidation Data** | Public (!forceOrder) | Not public |
| **Margin** | Cross/Isolated | SPAN + Exposure |
| **Lot Size** | Flexible | Fixed per contract |
| **Tick Size** | Variable | Fixed per contract |
| **Fees** | 0.02-0.05% | ₹10-25/lot + STT + GST |

## Liquidation Proxy for Commodities

Since MCX doesn't publish forced liquidation data:

### 1. Large Trade Detection
```python
# Trades > 5x average size in 1-minute window
def detect_large_trades(trades, window_sec=60, multiplier=5):
    avg_size = rolling_mean(trades.size, window_sec)
    return trades[trades.size > multiplier * avg_size]
```

### 2. Order Book Sweeps
```python
# Rapid consumption of 3+ levels within 100ms
def detect_book_sweep(depth_updates, levels=3, time_window_ms=100):
    # Track cumulative qty consumed at each level
    pass
```

### 3. Margin Call Proxies
```python
# Sharp adverse move + volume spike + open interest drop
def detect_margin_liquidation(price, volume, oi, threshold=0.03):
    price_move = abs(price.pct_change())
    vol_spike = volume / volume.rolling(20).mean()
    oi_drop = -oi.pct_change()
    return (price_move > threshold) & (vol_spike > 3) & (oi_drop > 0.05)
```

## Hawkes Calibration for Commodities

### Suggested Parameters (Starting Points)

| Commodity | mu | alpha | beta | w_ref (INR) | Notes |
|-----------|-----|-------|------|-------------|-------|
| **GOLD** | 0.02 | 0.01 | 0.3 | 50,00,000 | 24hr global, high liquidity |
| **SILVER** | 0.03 | 0.015 | 0.4 | 1,50,000 | More volatile than gold |
| **CRUDEOIL** | 0.05 | 0.02 | 0.5 | 50,000 | High vol, news-driven |
| **COPPER** | 0.03 | 0.015 | 0.4 | 1,00,000 | Industrial demand cycles |
| **NATURALGAS** | 0.08 | 0.03 | 0.6 | 20,000 | Extreme seasonality |

### Stationarity Check
All satisfy: alpha/beta < 1 ✓

## Paper Trading Config for MCX

```env
# .env for MCX paper trading
EXECUTION_MODE=mcx_paper
MCX_API_KEY=your_kite_api_key
MCX_API_SECRET=your_kite_api_secret
MCX_ACCESS_TOKEN=your_access_token

# Symbols (near-month continuous contracts)
MCX_SYMBOLS=GOLD,SILVER,CRUDEOIL,COPPER,NATURALGAS

# Risk management (INR)
MAX_POSITION_INR=100000
RISK_PER_TRADE_PCT=0.02
MAX_DAILY_DRAWDOWN=0.05

# MCX specific
MCX_LOT_SIZE_MULTIPLIER=1
MCX_STT_RATE=0.0001  # 0.01% on sell side (futures)
MCX_CTT_RATE=0.0001  # Commodity Transaction Tax
MCX_GST_RATE=0.18    # 18% on brokerage
MCX_STAMP_DUTY=0.00005  # 0.005%
MCX_SEBI_FEES=0.000001  # ₹1 per crore
```

## Contract Rollover Handling

### Rollover Calendar (Typical)

| Commodity | Expiry | Rollover Start | New Contract Active |
|-----------|--------|----------------|---------------------|
| Gold/Silver | 5th of month | 3 days before | Expiry day |
| Crude Oil | 19-20th of month | 5 days before | Expiry day |
| Base Metals | Last Wednesday | 3 days before | Expiry day |
| Natural Gas | 25th of month | 5 days before | Expiry day |

### Implementation
```python
# Auto-roll in paper broker
async def handle_rollover(self, symbol: str):
    current = self.get_current_contract(symbol)
    next_contract = self.get_next_contract(symbol)
    
    days_to_expiry = (current.expiry - now).days
    
    if days_to_expiry <= 3 and self.has_position(symbol):
        # Close current, open next
        await self.close_position(symbol, current)
        await self.open_position(symbol, next_contract, same_size=True)
```

## Seasonal Patterns (Research-Backed)

| Commodity | Bullish Months | Bearish Months | Drivers |
|-----------|----------------|----------------|---------|
| **Gold** | Aug-Oct (Diwali, wedding season) | Mar-May | Indian demand, USD/INR |
| **Silver** | Sep-Nov (industrial + investment) | Feb-Apr | Solar, electronics, investment |
| **Crude Oil** | Mar-May (driving season), Sep-Nov | Jan-Feb, Jun-Aug | Global demand, OPEC |
| **Natural Gas** | Nov-Mar (heating), May-Sep (cooling) | Apr, Oct | Weather, storage |
| **Copper** | Jan-Mar (China restock), Sep-Nov | May-Jul | Construction, manufacturing |
| **Agri (Cotton)** | Oct-Jan (harvest arrival) | Feb-Sep | Sowing, harvest, monsoon |

## Testing Checklist

- [ ] MCX WebSocket connection (14.5 hours)
- [ ] Multiple expiry handling
- [ ] Continuous contract stitching
- [ ] Rollover logic (3 days pre-expiry)
- [ ] Delivery risk detection
- [ ] Margin calculation (SPAN + Exposure)
- [ ] Fee calculation (STT, CTT, GST, Stamp, SEBI)
- [ ] Hawkes calibration per commodity
- [ ] OFI with MCX depth levels
- [ ] Paper trading 2 weeks per commodity
- [ ] Seasonal pattern validation

## Resources

- [MCX Official Site](https://www.mcxindia.com/)
- [MCX Market Data](https://www.mcxindia.com/market-data)
- [MCX Contract Specifications](https://www.mcxindia.com/products)
- [MCX Trading Calendar](https://www.mcxindia.com/Trading-Hours)
- [Kite Connect MCX Docs](https://kite.trade/docs/connect/v1/instruments)
- [SEBI Commodity Regulations](https://www.sebi.gov.in/legal/circulars)

## Priority: MEDIUM

**Commodities are excellent for this strategy because:**
1. **Clear fundamental drivers** (weather, inventory, geopolitics)
2. **Strong seasonal patterns** = predictable regime changes
3. **Liquidation cascades visible** in futures expiry dynamics
4. **Global correlation** provides additional signal confirmation
5. **Longer trends** (days-weeks) suit 5-min to 1-hour holds

**Start with**: Gold, Silver, Crude Oil (most liquid, best data)
**Avoid initially**: Agricultural (lower liquidity, different hours)