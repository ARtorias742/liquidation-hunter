# BSE Sensex Integration

## Overview

Integration plan for Bombay Stock Exchange (BSE) Sensex (S&P BSE SENSEX) and constituent stocks.

## Current Status: 📋 PLANNED

**Not yet implemented.** The current system only supports crypto exchanges (Binance, Delta Exchange India).

## BSE Sensex Overview

| Attribute | Details |
|-----------|---------|
| **Full Name** | S&P BSE SENSEX |
| **Constituents** | 30 largest, most actively traded stocks |
| **Base Year** | 1978-79 = 100 |
| **Review** | Semi-annual (June & December) |
| **Trading Hours** | 9:15 AM - 3:30 PM IST (same as NSE) |
| **Settlement** | T+1 rolling |
| **Index Futures** | Available on BSE & NSE |

## Sensex 30 Constituents (As of 2024)

| Symbol | Company | Sector | Weight (~%) |
|--------|---------|--------|-------------|
| RELIANCE | Reliance Industries | Oil & Gas | 12-14% |
| HDFCBANK | HDFC Bank | Banking | 10-12% |
| ICICIBANK | ICICI Bank | Banking | 8-10% |
| INFOSYS | Infosys | IT | 7-9% |
| TCS | Tata Consultancy Services | IT | 5-7% |
| HINDUNILVR | Hindustan Unilever | FMCG | 4-5% |
| ITC | ITC Ltd | FMCG | 4-5% |
| SBIN | State Bank of India | Banking | 3-4% |
| BHARTIARTL | Bharti Airtel | Telecom | 3-4% |
| KOTAKBANK | Kotak Mahindra Bank | Banking | 3-4% |
| LT | Larsen & Toubro | Construction | 2-3% |
| AXISBANK | Axis Bank | Banking | 2-3% |
| BAJFINANCE | Bajaj Finance | NBFC | 2-3% |
| ASIANPAINT | Asian Paints | Consumer Durables | 2-3% |
| MARUTI | Maruti Suzuki | Auto | 2-3% |
| SUNPHARMA | Sun Pharma | Pharma | 1-2% |
| TITAN | Titan Company | Consumer Durables | 1-2% |
| ULTRACEMCO | UltraTech Cement | Cement | 1-2% |
| NESTLEIND | Nestle India | FMCG | 1-2% |
| POWERGRID | Power Grid Corp | Power | 1-2% |
| TATAMOTORS | Tata Motors | Auto | 1-2% |
| BAJAJFINSV | Bajaj Finserv | Financial Services | 1-2% |
| INDUSINDBK | IndusInd Bank | Banking | 1-2% |
| TECHM | Tech Mahindra | IT | 1-2% |
| NTPC | NTPC Ltd | Power | 1-2% |
| HCLTECH | HCL Technologies | IT | 1-2% |
| TATASTEEL | Tata Steel | Metals | 1-2% |
| WIPRO | Wipro | IT | 1-2% |
| JSWSTEEL | JSW Steel | Metals | <1% |
| ADANIENT | Adani Enterprises | Conglomerate | <1% |
| ADANIPORTS | Adani Ports | Infrastructure | <1% |

*Note: Weights change quarterly. Check BSE website for latest.*

## Data Feed Options

### BSE Specific Vendors

| Vendor | WebSocket | REST | Cost | Notes |
|--------|-----------|------|------|-------|
| **BSE India API** | ✅ | ✅ | Paid | Official BSE data |
| **Kite Connect** | ✅ | ✅ | ₹2000/mo | Covers NSE + BSE |
| **Angel One** | ✅ | ✅ | Free* | Covers NSE + BSE |
| **Upstox** | ✅ | ✅ | Free* | Covers NSE + BSE |
| **Fyers** | ✅ | ✅ | Free* | Covers NSE + BSE |
| **Tradehull** | ✅ | ✅ | Paid | Algo-focused |

*Free with active trading account

### Symbol Format Differences

| Exchange | Symbol Format | Example |
|----------|---------------|---------|
| NSE | `RELIANCE` | RELIANCE |
| BSE | `500325` or `RELIANCE.BO` | 500325 |

**Recommendation**: Use NSE symbols (standard across brokers) and trade on NSE for better liquidity. BSE integration only needed for:
- BSE-exclusive stocks (rare)
- Arbitrage between NSE/BSE
- BSE-specific indices (Sensex, BSE 100, BSE 200, BSE 500)

## Implementation Approach

### Option 1: Unified Indian Equity Feed (Recommended)

Create a single `IndiaEquityFeed` that:
- Subscribes to NSE for all 50 Nifty + 30 Sensex (union = ~60 unique)
- Handles both NSE and BSE symbols via broker API
- Provides unified interface to strategy engine

```python
# src/feeds/india_equity.py
class IndiaEquityFeed:
    """Unified NSE + BSE feed for Indian equities."""
    
    def __init__(self, vendor: str = "kite"):
        self.vendor = vendor
        self.nse_symbols = []  # Nifty 50 + Bank Nifty
        self.bse_symbols = []  # Sensex exclusives only
        
    async def subscribe(self, symbols: list[str]):
        """Subscribe using NSE symbols (primary venue)."""
        
    def get_best_venue(self, symbol: str) -> str:
        """Return 'NSE' or 'BSE' based on liquidity."""
```

### Option 2: Separate BSE Feed

```python
# src/feeds/bse_ws.py
class BSEWSClient:
    """BSE WebSocket client."""
    # Similar to NSEWSClient but for BSE
```

## Key Differences: NSE vs BSE

| Aspect | NSE | BSE |
|--------|-----|-----|
| **Market Share** | ~90% equity volume | ~10% equity volume |
| **Liquidity** | Higher | Lower |
| **Spreads** | Tighter | Wider |
| **Index Futures** | Nifty 50, Bank Nifty | Sensex, Bankex |
| **Options** | Highly liquid (Nifty/Bank Nifty) | Less liquid (Sensex) |
| **Colocation** | More established | Available |
| **Data Cost** | Similar | Similar |

## Trading Considerations

### For Liquidation Cascade Detection

1. **Primary Venue**: Use NSE data for all common stocks (better liquidity = better signals)
2. **Sensex Index**: Can trade Sensex futures on BSE or NSE (both listed)
3. **Arbitrage**: Monitor NSE vs BSE price differences for same stock

### Execution

```python
# Route orders to best venue
def route_order(symbol: str, side: str, qty: int):
    nse_liquidity = get_nse_depth(symbol)
    bse_liquidity = get_bse_depth(symbol)
    
    if nse_liquidity > bse_liquidity * 1.5:
        return "NSE"
    elif bse_liquidity > nse_liquidity * 1.5:
        return "BSE"
    else:
        return "NSE"  # Default to primary
```

## BSE-Specific Indices for Trading

| Index | Symbol | Futures | Options | Liquidity |
|-------|--------|---------|---------|-----------|
| SENSEX | SENSEX | ✅ | ✅ | Medium |
| BANKEX | BANKEX | ✅ | ✅ | Low |
| BSE 100 | BSE100 | ❌ | ❌ | N/A |
| BSE 200 | BSE200 | ❌ | ❌ | N/A |
| BSE 500 | BSE500 | ❌ | ❌ | N/A |
| BSE MIDCAP | BSEMIDCAP | ❌ | ❌ | N/A |
| BSE SMALLCAP | BSESMALLCAP | ❌ | ❌ | N/A |

**Recommendation**: Trade Nifty 50 / Bank Nifty futures/options on NSE (highest liquidity). Only use BSE for Sensex-specific strategies.

## Configuration

```env
# .env for BSE integration
BSE_ENABLED=false
BSE_API_KEY=
BSE_API_SECRET=
BSE_ACCESS_TOKEN=

# Only for BSE-exclusive symbols
BSE_SYMBOLS=SENSEX,BANKEX

# Use NSE as primary for common stocks
PRIMARY_VENUE=NSE
```

## Testing Checklist

- [ ] BSE WebSocket connection
- [ ] Sensex index feed
- [ ] BSE-exclusive stock data (if any)
- [ ] NSE vs BSE price comparison
- [ ] Arbitrage signal detection
- [ ] Order routing logic
- [ ] Settlement handling (both T+1)

## Resources

- [BSE India Official Site](https://www.bseindia.com/)
- [BSE API Documentation](https://api.bseindia.com/)
- [Sensex Constituents](https://www.bseindia.com/indices/IndexArchiveData.html)
- [BSE Derivatives](https://www.bseindia.com/markets/equity/eqreports/Derivatives.html)

## Priority: LOW

**Focus on NSE Nifty 50 first.** BSE integration only adds value for:
1. Sensex index futures/options trading
2. NSE-BSE arbitrage (requires colocation for meaningful edge)
3. BSE-exclusive smallcaps (rarely liquid enough for this strategy)

The Hawkes+OFI strategy works best on highly liquid instruments. NSE Nifty 50 constituents + Nifty/Bank Nifty futures provide the best signal quality.