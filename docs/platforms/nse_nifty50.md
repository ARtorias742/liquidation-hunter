# NSE Nifty 50 Integration

## Overview

Integration plan for National Stock Exchange (NSE) Nifty 50 index and constituent stocks for liquidation cascade detection and paper trading.

## Current Status: 📋 PLANNED

This integration is **not yet implemented**. The current system only supports Binance Futures (crypto) and Delta Exchange India (crypto).

## Required Infrastructure

### Data Feeds Needed

| Feed Type | Source | Frequency | Notes |
|-----------|--------|-----------|-------|
| Level 2 Order Book | NSE Colocation / Authorized Vendor | 100ms-1s | Required for OFI |
| Trade Ticks (TBT) | NSE Colocation / Authorized Vendor | Per trade | Required for Hawkes |
| Index Values | NSE WebSocket / API | 1s | For reference pricing |
| Corporate Actions | NSE API | Daily | For adjustments |

### Approved Data Vendors (NSE)

1. **Global Datafeeds** - NSE authorized vendor
2. **TrueData** - Popular for algo trading
3. **Kite Connect (Zerodha)** - WebSocket API for retail
4. **Angel One SmartAPI** - WebSocket + REST
5. **Upstox API** - WebSocket + REST
6. **Fyers API** - WebSocket + REST
7. **Alice Blue** - API access

### API Options Comparison

| Vendor | WebSocket | REST | Historical | Cost (approx/month) | Latency |
|--------|-----------|------|------------|---------------------|---------|
| Kite Connect | ✅ | ✅ | ✅ | ₹2000 + GST | ~50-100ms |
| Angel One | ✅ | ✅ | ✅ | Free* | ~100-200ms |
| Upstox | ✅ | ✅ | ✅ | Free* | ~100-200ms |
| Fyers | ✅ | ✅ | ✅ | Free* | ~100-200ms |
| TrueData | ✅ | ❌ | ✅ | ₹1500-3000 | ~10-50ms |
| Global Datafeeds | ✅ | ❌ | ✅ | ₹5000+ | ~5-20ms (colo) |

*Free with active trading account

## Implementation Plan

### Phase 1: Data Feed Adapter (Week 1-2)
```python
# src/feeds/nse_ws.py (new file)
class NSEWSClient:
    """NSE WebSocket client for real-time data."""
    
    async def subscribe_depth(self, symbols: list[str]) -> None:
        """Subscribe to Level 2 order book."""
        
    async def subscribe_trades(self, symbols: list[str]) -> None:
        """Subscribe to trade ticks."""
        
    async def subscribe_index(self, indices: list[str]) -> None:
        """Subscribe to index values (NIFTY 50, NIFTY BANK, etc.)."""
```

### Phase 2: Symbol Mapping (Week 1)
```python
# src/config.py additions
NSE_SYMBOL_MAP = {
    "NIFTY50": "^NSEI",      # Index
    "NIFTYBANK": "^NSEBANK", # Bank Nifty
    "RELIANCE": "RELIANCE",
    "TCS": "TCS",
    "HDFCBANK": "HDFCBANK",
    # ... all 50 constituents
}
```

### Phase 3: Execution Adapter (Week 2-3)
```python
# src/execution/nse_broker.py (new file)
class NSEBroker(BrokerInterface):
    """NSE execution via broker API (Kite/Angel/Upstox)."""
    
    async def place_order(self, symbol, side, qty, order_type, price=None):
        """Place order via broker API."""
        
    async def get_positions(self):
        """Get current positions."""
        
    async def get_holdings(self):
        """Get holdings."""
```

### Phase 4: Strategy Adaptation (Week 3-4)
- Modify Hawkes parameters for equity market microstructure
- Adjust OFI levels (NSE provides 5-20 levels vs Binance 20)
- Handle auction sessions (pre-open, post-close)
- Account for circuit breakers (10%, 15%, 20%)

## Nifty 50 Constituents (As of 2024)

| Sector | Symbols |
|--------|---------|
| **Financial Services** | HDFCBANK, ICICIBANK, KOTAKBANK, AXISBANK, SBIN, BAJFINANCE, BAJAJFINSV, HDFCLIFE, SBILIFE |
| **Information Technology** | TCS, INFY, HCLTECH, WIPRO, TECHM, LTIM |
| **Oil & Gas** | RELIANCE, ONGC, BPCL, IOC |
| **Consumer Goods** | HINDUNILVR, ITC, NESTLEIND, BRITANNIA, TATACONSUM |
| **Automobile** | MARUTI, M&M, TATAMOTORS, BAJAJ-AUTO, HEROMOTOCO, EICHERMOT |
| **Pharma** | SUNPHARMA, DRREDDY, CIPLA, DIVISLAB |
| **Metals & Mining** | TATASTEEL, JSWSTEEL, HINDALCO, COALINDIA, NTPC |
| **Construction** | LT, ULTRACEMCO, GRASIM, SHREECEM |
| **Telecom** | BHARTIARTL |
| **Power** | POWERGRID, NTPC |
| **Cement** | ULTRACEMCO, GRASIM, SHREECEM |

## Key Differences: Crypto vs Equity

| Aspect | Binance Futures | NSE Equity |
|--------|----------------|------------|
| **Trading Hours** | 24/7 | 9:15 AM - 3:30 PM IST |
| **Settlement** | Perpetual (no expiry) | T+1 rolling |
| **Short Selling** | Native (futures) | Intraday only / F&O |
| **Leverage** | Up to 125x | Up to 20x (intraday), 5x (overnight) |
| **Liquidations** | Automatic, visible | Margin calls, not public |
| **Order Book Depth** | 20 levels | 5-20 levels (vendor dependent) |
| **Fees** | 0.02-0.05% maker/taker | 0.01-0.03% + STT + GST |
| **Lot Size** | Variable (0.001 BTC) | Fixed per symbol (1-75 shares) |

## Hawkes Process Adaptation for Equities

### Parameter Adjustments Needed

```python
# Equity markets have different microstructure
NSE_HAWKES_PARAMS = {
    "mu": 0.01,        # Higher baseline (more trades/sec)
    "alpha": 0.005,    # Different excitation
    "beta": 0.5,       # Faster decay (shorter memory)
    "w_ref": 100000,   # 1 Lakh INR reference
}

# Stationarity: alpha/beta = 0.01 < 1 ✓
```

### Liquidation Proxy for Equities

Since NSE doesn't publish forced liquidation data like Binance:

1. **Large Trade Detection** - Trades > 5x average size
2. **Order Book Sweeps** - Rapid consumption of multiple levels
3. **Margin Call Proxies** - Sharp price moves + volume spikes
4. **F&O Liquidation Data** - Available from NSE for index futures

## Paper Trading Configuration for NSE

```env
# .env additions for NSE paper trading
EXECUTION_MODE=nse_paper
NSE_API_KEY=your_kite_api_key
NSE_API_SECRET=your_kite_api_secret
NSE_ACCESS_TOKEN=your_access_token

# Symbols (Nifty 50 + Bank Nifty)
NSE_SYMBOLS=NIFTY50,NIFTYBANK,RELIANCE,TCS,HDFCBANK,INFY,ICICIBANK

# Risk management (INR)
MAX_POSITION_INR=50000
RISK_PER_TRADE_PCT=0.02
MAX_DAILY_DRAWDOWN=0.05

# NSE specific
NSE_LOT_SIZE_MULTIPLIER=1
STT_RATE=0.001  # 0.1% on sell side
GST_RATE=0.18   # 18% on brokerage
```

## Testing Checklist

- [ ] WebSocket connection stability (6.5 hours)
- [ ] Order book snapshot + updates sync
- [ ] Trade tick processing accuracy
- [ ] Hawkes calibration on NSE data
- [ ] OFI calculation with 5-20 levels
- [ ] Paper broker fill simulation (STT, GST, stamp duty)
- [ ] Circuit breaker handling
- [ ] Auction session handling (pre-open 9:00-9:15)
- [ ] Corporate action adjustments
- [ ] Index vs constituent arbitrage signals

## Resources

- [NSE API Documentation](https://www.nseindia.com/products-services/technology-solutions)
- [Kite Connect API Docs](https://kite.trade/docs/connect/v1/)
- [Angel One SmartAPI Docs](https://smartapi.angelone.in/docs)
- [Upstox API Docs](https://upstox.com/developer/api-documentation/)
- [Fyers API Docs](https://api.fyers.in/api-v2-docs/)

## Next Steps

1. **Choose data vendor** - Recommend Kite Connect for retail, TrueData for serious algo
2. **Implement NSEWSClient** in `src/feeds/nse_ws.py`
3. **Add NSEBroker** in `src/execution/nse_broker.py`
4. **Update config.py** with NSE-specific settings
5. **Calibrate Hawkes** on 1-month NSE historical data
6. **Paper trade for 2 weeks** before any live consideration