#!/usr/bin/env python3
"""
Kite Connect Live Data Feed for NSE/BSE Equities and MCX/NCDEX Commodities

Requires: pip install kiteconnect
Get API credentials from: https://kite.trade/ (Zerodha) or https://developers.kite.trade/
"""

import asyncio
import json
import time
import os
from dataclasses import dataclass
from datetime import datetime
from typing import Callable, Dict, List, Optional, Any
from enum import Enum

try:
    from kiteconnect import KiteTicker
    KITE_AVAILABLE = True
except ImportError:
    KITE_AVAILABLE = False
    KiteTicker = None


class InstrumentType(Enum):
    EQUITY = "equity"
    FUTURE = "future"
    OPTION = "option"
    COMMODITY = "commodity"
    INDEX = "index"


class Exchange(Enum):
    NSE = "NSE"
    BSE = "BSE"
    NFO = "NFO"      # NSE Futures & Options
    BFO = "BFO"      # BSE Futures & Options
    MCX = "MCX"
    NCDEX = "NCDEX"
    ICEX = "ICEX"    # Indian Commodity Exchange


@dataclass
class MarketData:
    """Normalized market data event"""
    symbol: str
    exchange: str
    instrument_type: str
    timestamp_exchange: int          # Exchange timestamp (ms)
    timestamp_received: int          # Local receipt (ns)
    data_type: str                   # "tick", "depth", "trade", "oi", "greeks"
    data: Dict                       # Normalized payload


class KiteConnectFeed:
    """
    Kite Connect WebSocket Feed for NSE/BSE/MCX/NCDEX
    
    Supports:
    - Full mode (depth + trade + oi + greeks)
    - Quote mode (LTP + OHLC + volume)
    - LTP mode (last traded price only)
    """
    
    # Kite WebSocket modes
    MODE_FULL = "full"
    MODE_QUOTE = "quote"
    MODE_LTP = "ltp"
    
    # Exchange segment mapping
    EXCHANGE_MAP = {
        "NSE": "NSE",
        "BSE": "BSE",
        "NFO": "NFO",      # NSE F&O
        "BFO": "BFO",      # BSE F&O
        "MCX": "MCX",
        "NCDEX": "NCDEX",
        "ICEX": "ICEX",
    }
    
    # Mode mapping
    MODE_MAP = {
        "full": "full",
        "quote": "quote",
        "ltp": "ltp",
    }
    
    def __init__(
        self,
        api_key: str,
        access_token: str,
        symbols: List[str],
        exchange: str = "NSE",
        mode: str = "full",
        on_event: Optional[Callable[[MarketData], Any]] = None,
        instrument_tokens: Optional[Dict[str, int]] = None,
        instrument_lookup: Optional[Dict] = None,
        max_reconnect_delay: int = 60,
        heartbeat_interval: int = 30,
    ):
        """
        Initialize Kite Connect feed.
        
        Args:
            api_key: Kite Connect API key
            access_token: Kite Connect access token (from login flow)
            symbols: List of trading symbols (e.g., ["RELIANCE", "TCS", "GOLD"])
            exchange: Exchange segment ("NSE", "BSE", "NFO", "MCX", "NCDEX")
            mode: "full" (depth+trade+oi), "quote" (LTP+OHLC), "ltp" (last price only)
            on_event: Callback for market data events
            instrument_tokens: Optional pre-mapped symbol->token dict
            instrument_lookup: Full instrument dump for symbol->token mapping
            max_reconnect_delay: Max seconds between reconnection attempts
            heartbeat_interval: Seconds between heartbeat checks
        """
        if not KITE_AVAILABLE:
            raise ImportError("kiteconnect not installed. Run: pip install kiteconnect")
        
        self.api_key = api_key
        self.access_token = access_token
        self.symbols = [s.upper() for s in symbols]
        self.exchange = exchange.upper()
        self.mode = mode.lower()
        self.on_event = on_event
        self.instrument_tokens = instrument_tokens or {}
        self.instrument_lookup = instrument_lookup
        self.max_reconnect_delay = max_reconnect_delay
        self.heartbeat_interval = heartbeat_interval
        
        # Validate mode
        if self.mode not in [self.MODE_FULL, self.MODE_QUOTE, self.MODE_LTP]:
            raise ValueError(f"Invalid mode: {mode}. Must be 'full', 'quote', or 'ltp'")
        
        # Validate exchange
        if self.exchange not in self.EXCHANGE_MAP:
            raise ValueError(f"Invalid exchange: {exchange}")
        
        # KiteTicker instance
        self._ticker = None
        self._running = False
        self._reconnect_delay = 1
        self._max_reconnect_delay = max_reconnect_delay
        self._last_heartbeat = 0
        self._subscribed_tokens = set()
        self._token_to_symbol = {}
        self._symbol_to_token = {}
        self._event_counts = {"tick": 0, "depth": 0, "trade": 0, "oi": 0, "greeks": 0}
        
        # Load instrument tokens if not provided
        if not self.instrument_tokens:
            self._load_instrument_tokens()
    
    def _load_instrument_tokens(self):
        """Load instrument tokens from lookup or fetch from Kite"""
        if self.instrument_lookup:
            # Use provided lookup
            self._build_token_map()
        else:
            # Try to fetch from Kite (requires REST API call)
            # For now, use common mappings
            self._use_default_mappings()
    
    def _build_token_map(self):
        """Build token mappings from instrument lookup"""
        for inst in self.instrument_lookup:
            symbol = inst.get("tradingsymbol", "").upper()
            token = inst.get("instrument_token")
            exchange = inst.get("exchange", "").upper()
            
            if symbol and token and exchange == self.exchange:
                self._symbol_to_token[symbol] = token
                self._token_to_symbol[token] = symbol
                
                # Also map common aliases
                if symbol.endswith("-EQ"):
                    base = symbol[:-3]
                    self._symbol_to_token[base] = token
                if "-BE" in symbol:
                    base = symbol.replace("-BE", "")
                    self._symbol_to_token[base] = token
    
    def _use_default_mappings(self):
        """Use known token mappings for common symbols"""
        # Common NSE equity tokens (these are relatively stable)
        nse_tokens = {
            # Large caps
            "RELIANCE": 738561, "TCS": 2953217, "HDFCBANK": 341249,
            "INFY": 408065, "ICICIBANK": 1270529, "SBIN": 779521,
            "BHARTIARTL": 2714625, "ITC": 424961, "KOTAKBANK": 492033,
            "LT": 2939649, "AXISBANK": 1510401, "BAJFINANCE": 4269569,
            "HINDUNILVR": 356865, "BAJAJFINSV": 4269825, "ASIANPAINT": 60417,
            "MARUTI": 2815745, "SUNPHARMA": 857857, "TITAN": 3500033,
            "ULTRACEMCO": 1153281, "NESTLEIND": 115937, "BAJAJ-AUTO": 4269826,
            "HCLTECH": 1365505, "WIPRO": 1004611, "ADANIPORTS": 1508353,
            "TECHM": 3530753, "POWERGRID": 3831297, "NTPC": 1163521,
            "ONGC": 633601, "COALINDIA": 2037505, "JSWSTEEL": 2534401,
            "TATASTEEL": 340481, "HINDALCO": 340482, "JSWSTEEL": 2534401,
            
            # Mid caps
            "TRENT": 3509505, "DMART": 346433, "BAJFINANCE": 4269569,
            "AUBANK": 1169921, "CHOLAFIN": 4315649, "MUTHOOTFIN": 4315905,
            "MANAPPURAM": 4315906, "APOLLOHOSP": 1363841, "JUBLFOOD": 1723649,
            "ZOMATO": 1364865, "NYKAA": 1363873, "PAYTM": 1364899,
            
            # Small caps / others
            "IDEA": 1065985, "YESBANK": 1320961, "PNB": 1320961,
            "BANKBARODA": 1320962, "CANBK": 1320963, "UNIONBANK": 1320964,
            "IDFCFIRSTB": 1320965, "RBLBANK": 1320966, "FEDERALBNK": 1320967,
        }
        
        mcx_tokens = {
            # Bullion
            "GOLD": 286721, "GOLDM": 286722, "GOLDGUINEA": 286723, "GOLDPETAL": 286724,
            "SILVER": 286725, "SILVERM": 286726, "SILVERMIC": 286727,
            
            # Energy
            "CRUDEOIL": 286729, "CRUDEOILM": 286730, "NATURALGAS": 286731,
            
            # Base metals
            "COPPER": 286733, "COPPERM": 286734,
            "ALUMINIUM": 286737, "ALUMINIUMM": 286738,
            "ZINC": 286741, "ZINCM": 286742,
            "LEAD": 286745, "LEADM": 286746,
            "NICKEL": 286749,
            
            # Agri
            "COTTON": 286753, "CPO": 286757, "MENTHAOIL": 286761,
        }
        
        ncdex_tokens = {
            "GUARSEED10": 286801, "GUARGUM5": 286805,
            "JEERA": 286809, "DHANIYA": 286813,
            "SOYBEAN": 286817, "RMSEED": 286821,
            "CASTORSEED": 286825, "TURMERIC": 286829,
            "CHILLI": 286833, "PEPPER": 286837, "CARDAMOM": 286841,
        }
        
        if self.exchange in ["NSE", "BSE"]:
            self.instrument_tokens = nse_tokens
        elif self.exchange == "MCX":
            self.instrument_tokens = mcx_tokens
        elif self.exchange == "NCDEX":
            self.instrument_tokens = ncdex_tokens
        else:
            self.instrument_tokens = {}
        
        # Build reverse mapping
        for symbol, token in self.instrument_tokens.items():
            self._symbol_to_token[symbol.upper()] = token
            self._token_to_symbol[token] = symbol.upper()
    
    def get_token(self, symbol: str) -> Optional[int]:
        """Get instrument token for symbol"""
        symbol = symbol.upper()
        return self.instrument_tokens.get(symbol) or self._symbol_to_token.get(symbol)
    
    def get_symbol(self, token: int) -> Optional[str]:
        """Get symbol for token"""
        return self._token_to_symbol.get(token)
    
    async def start(self):
        """Start the WebSocket connection"""
        self._running = True
        self._reconnect_delay = 1
        
        # Create KiteTicker
        self._ticker = KiteTicker(
            api_key=self.api_key,
            access_token=self.access_token
        )
        
        # Set callbacks
        self._ticker.on_ticks = self._on_ticks
        self._ticker.on_connect = self._on_connect
        self._ticker.on_close = self._on_close
        self._ticker.on_error = self._on_error
        self._ticker.on_reconnect = self._on_reconnect
        self._ticker.on_noreconnect = self._on_noreconnect
        
        # Connect
        self._ticker.connect(threaded=True)
        
        # Wait for connection
        while self._running and not self._ticker.is_connected():
            await asyncio.sleep(0.1)
        
        if self._ticker.is_connected():
            # Subscribe to symbols
            await self._subscribe_symbols()
            
            # Start heartbeat monitor
            asyncio.create_task(self._heartbeat_monitor())
    
    async def _subscribe_symbols(self):
        """Subscribe to configured symbols"""
        tokens = []
        for symbol in self.symbols:
            token = self.get_token(symbol)
            if token:
                tokens.append(token)
                self._subscribed_tokens.add(token)
            else:
                print(f"Warning: No token found for {symbol} on {self.exchange}")
        
        if not tokens:
            print(f"Warning: No valid tokens for {self.symbols}")
            return
        
        # Set mode and subscribe
        mode = self.MODE_MAP.get(self.mode, "full")
        self._ticker.set_mode(mode, tokens)
        self._ticker.subscribe(tokens)
        
        print(f"Subscribed to {len(tokens)} symbols on {self.exchange} ({self.mode} mode)")
    
    def _on_connect(self, ws, response):
        print(f"✅ Kite Connect connected: {self.exchange}")
    
    def _on_close(self, ws, code, reason):
        print(f"⚠️ Kite Connect closed: {code} - {reason}")
    
    def _on_error(self, ws, code, reason):
        print(f"❌ Kite Connect error: {code} - {reason}")
    
    def _on_reconnect(self, ws, attempts):
        print(f"🔄 Kite Connect reconnecting... attempt {attempts}")
    
    def _on_noreconnect(self, ws):
        print("❌ Kite Connect max reconnect attempts reached")
        self._running = False
    
    def _on_ticks(self, ws, ticks):
        """Process incoming tick data"""
        for tick in ticks:
            token = tick.get("instrument_token")
            symbol = self._token_to_symbol.get(token, f"TOKEN_{token}")
            
            # Parse timestamp
            ts_exchange = tick.get("timestamp", int(time.time() * 1000))
            ts_received = time.time_ns()
            
            # Determine event type
            event_type = "tick"
            data = {}
            
            if "depth" in tick:
                event_type = "depth"
                data = {
                    "bids": tick.get("depth", {}).get("buy", []),
                    "asks": tick.get("depth", {}).get("sell", []),
                }
            elif "last_price" in tick:
                event_type = "trade"
                data = {
                    "price": tick.get("last_price"),
                    "quantity": tick.get("last_quantity", 0),
                    "side": "BUY" if tick.get("last_quantity", 0) > 0 else "SELL",
                }
            elif "oi" in tick:
                event_type = "oi"
                data = {"oi": tick.get("oi"), "oi_day_high": tick.get("oi_day_high"), "oi_day_low": tick.get("oi_day_low")}
            elif "greeks" in tick:
                event_type = "greeks"
                data = tick.get("greeks", {})
            else:
                # LTP or quote
                data = {
                    "last_price": tick.get("last_price"),
                    "volume": tick.get("volume"),
                    "avg_price": tick.get("average_price"),
                    "oi": tick.get("oi"),
                    "change": tick.get("change"),
                }
            
            # Create normalized event
            event = MarketData(
                symbol=symbol,
                exchange=self.exchange,
                instrument_type="future" if "FUT" in symbol else "equity",
                timestamp_exchange=ts_exchange,
                timestamp_received=ts_received,
                data_type=event_type,
                data=data
            )
            
            # Update counts
            self._event_counts[event_type] = self._event_counts.get(event_type, 0) + 1
            
            # Emit event
            if self.on_event:
                try:
                    if asyncio.iscoroutinefunction(self.on_event):
                        asyncio.create_task(self.on_event(event))
                    else:
                        self.on_event(event)
                except Exception as e:
                    print(f"Event callback error: {e}")
            
            # Track stats
            self._event_counts[event_type] = self._event_counts.get(event_type, 0) + 1
    
    async def _heartbeat_monitor(self):
        """Monitor connection health"""
        while self._running:
            await asyncio.sleep(self.heartbeat_interval)
            
            if self._ticker and self._ticker.is_connected():
                elapsed = time.time() - self._last_heartbeat
                if elapsed > self.heartbeat_interval * 3:
                    print(f"⚠️ Heartbeat timeout for {self.exchange}, reconnecting...")
                    await self._reconnect()
            else:
                print(f"❌ {self.exchange} disconnected, reconnecting...")
                await self._reconnect()
    
    async def _reconnect(self):
        """Force reconnection"""
        if self._ticker:
            try:
                self._ticker.close()
            except:
                pass
        
        # Wait before reconnect
        await asyncio.sleep(self._reconnect_delay)
        self._reconnect_delay = min(self._reconnect_delay * 2, self._max_reconnect_delay)
        
        if self._running:
            await self.start()
    
    async def stop(self):
        """Stop the feed"""
        self._running = False
        if self._ticker:
            self._ticker.close()
            self._ticker = None
    
    def get_stats(self) -> Dict:
        return {
            "exchange": self.exchange,
            "mode": self.mode,
            "symbols": self.symbols,
            "connected": self._ticker.is_connected() if self._ticker else False,
            "subscribed": len(self._subscribed_tokens),
            "event_counts": self._event_counts,
        }


# =============================================================================
# Instrument Lookup Helper
# =============================================================================

class InstrumentManager:
    """Manage instrument token lookups for Kite Connect"""
    
    def __init__(self, api_key: str, access_token: str):
        self.api_key = api_key
        self.access_token = access_token
        self._instruments = {}
        self._cache_file = Path("data/instruments_cache.json")
    
    async def fetch_all_instruments(self) -> Dict:
        """Fetch all instruments from Kite Connect REST API"""
        import aiohttp
        
        url = "https://api.kite.trade/instruments"
        headers = {
            "Authorization": f"token {self.api_key}:{self.access_token}",
            "X-Kite-Version": "3"
        }
        
        async with aiohttp.ClientSession() as session:
            async with session.get(url, headers=headers) as resp:
                if resp.status != 200:
                    raise Exception(f"Failed to fetch instruments: {resp.status}")
                
                text = await resp.text()
                lines = text.strip().split("\n")
                
                # Parse CSV
                import csv
                from io import StringIO
                reader = csv.DictReader(StringIO("\n".join(lines)))
                instruments = list(reader)
        
        self._instruments = {inst["tradingsymbol"]: inst for inst in instruments}
        return self._instruments
    
    def load_cache(self) -> bool:
        """Load instruments from cache"""
        if self._cache_file.exists():
            with open(self._cache_file) as f:
                self._instruments = json.load(f)
            return True
        return False
    
    def save_cache(self):
        """Save instruments to cache"""
        self._cache_file.parent.mkdir(parents=True, exist_ok=True)
        with open(self._cache_file, 'w') as f:
            json.dump(self._instruments, f)
    
    def get_token(self, symbol: str, exchange: str = "NSE") -> Optional[int]:
        """Get instrument token for symbol"""
        symbol = symbol.upper()
        exchange = exchange.upper()
        
        # Check exact match
        key = f"{exchange}:{symbol}"
        if key in self._instruments:
            return self._instruments[key].get("instrument_token")
        
        # Try just symbol
        if symbol in self._instruments:
            return self._instruments[symbol].get("instrument_token")
        
        return None
    
    def get_all_symbols(self, exchange: str = "NSE", segment: str = None) -> List[str]:
        """Get all symbols for an exchange/segment"""
        symbols = []
        for inst in self._instruments.values():
            if inst.get("exchange", "").upper() == exchange.upper():
                if segment is None or inst.get("segment", "").upper() == segment.upper():
                    symbols.append(inst.get("tradingsymbol", ""))
        return symbols


# =============================================================================
# Multi-Exchange Kite Manager
# =============================================================================

class MultiExchangeKiteManager:
    """Manage multiple Kite Connect feeds for different exchanges"""
    
    def __init__(self, api_key: str, access_token: str):
        self.api_key = api_key
        self.access_token = access_token
        self.feeds: Dict[str, KiteConnectFeed] = {}
        self.instrument_manager = InstrumentManager(api_key, access_token)
    
    async def initialize(self):
        """Initialize instrument manager"""
        await self.instrument_manager.fetch_all_instruments()
        self.instrument_manager.save_cache()
    
    def add_feed(self, 
                 name: str, 
                 exchange: str, 
                 symbols: List[str], 
                 mode: str = "full",
                 on_event: Optional[Callable] = None):
        """Add a feed for an exchange"""
        
        # Get tokens for symbols
        tokens = {}
        for symbol in symbols:
            token = self.instrument_manager.get_token(symbol, exchange)
            if token:
                tokens[symbol] = token
            else:
                print(f"Warning: No token found for {symbol} on {exchange}")
        
        feed = KiteConnectFeed(
            api_key=self.api_key,
            access_token=self.access_token,
            symbols=symbols,
            exchange=exchange,
            mode=mode,
            on_event=on_event,
            instrument_tokens=tokens,
            instrument_lookup=list(self.instrument_manager._instruments.values())
        )
        
        self.feeds[name] = feed
        return feed
    
    async def start_all(self):
        """Start all feeds"""
        tasks = [feed.start() for feed in self.feeds.values()]
        await asyncio.gather(*tasks)
    
    async def stop_all(self):
        """Stop all feeds"""
        for feed in self.feeds.values():
            await feed.stop()
    
    def get_all_stats(self) -> Dict:
        return {name: feed.get_stats() for name, feed in self.feeds.items()}


# =============================================================================
# Usage Example
# =============================================================================

async def example_usage():
    """Example of using Kite Connect feeds"""
    
    # Configuration
    API_KEY = os.getenv("KITE_API_KEY", "")
    ACCESS_TOKEN = os.getenv("KITE_ACCESS_TOKEN", "")
    
    if not API_KEY or not ACCESS_TOKEN:
        print("Set KITE_API_KEY and KITE_ACCESS_TOKEN environment variables")
        return
    
    # Create manager
    manager = MultiExchangeKiteManager(API_KEY, ACCESS_TOKEN)
    await manager.initialize()
    
    # Event handler
    async def on_market_data(event: MarketData):
        if event.data_type == "depth":
            print(f"📊 {event.symbol}: {event.data}")
        elif event.data_type == "trade":
            print(f"💰 {event.symbol} @ {event.data.get('price')}")
        elif event.data_type == "oi":
            print(f"📊 OI {event.symbol}: {event.data}")
    
    # Add feeds for different exchanges
    # NSE Equities
    manager.add_feed(
        "nse_equity",
        "NSE",
        ["RELIANCE", "TCS", "HDFCBANK", "INFY", "ICICIBANK", "SBIN", "BHARTIARTL"],
        mode="full",
        on_event=on_market_data
    )
    
    # NSE F&O
    manager.add_feed(
        "nse_fno",
        "NFO",
        ["NIFTY24DECFUT", "BANKNIFTY24DECFUT"],
        mode="full",
        on_event=on_market_data
    )
    
    # MCX Commodities
    manager.add_feed(
        "mcx_commodity",
        "MCX",
        ["GOLD", "SILVER", "CRUDEOIL", "COPPER", "ZINC", "NATURALGAS"],
        mode="full",
        on_event=on_market_data
    )
    
    # NCDEX Agri
    manager.add_feed(
        "ncdex_agri",
        "NCDEX",
        ["GUARSEED10", "GUARGUM5", "JEERA", "DHANIYA", "SOYBEAN"],
        mode="full",
        on_event=on_market_data
    )
    
    # Start all feeds
    await manager.start_all()
    
    # Run for 1 hour
    try:
        await asyncio.sleep(3600)
    except KeyboardInterrupt:
        pass
    finally:
        await manager.stop_all()
        print("Stopped all feeds")


if __name__ == "__main__":
    # Test with mock data
    print("Kite Connect Live Feed Module")
    print("=" * 50)
    print("Available classes:")
    print("  - KiteConnectFeed: Single exchange feed")
    print("  - MultiExchangeKiteManager: Multi-exchange manager")
    print("  - InstrumentManager: Token lookup")
    print()
    print("Usage:")
    print("  1. Set KITE_API_KEY and KITE_ACCESS_TOKEN env vars")
    print("  2. Create MultiExchangeKiteManager")
    print("  3. Add feeds for NSE/NFO/MCX/NCDEX")
    print("  4. Start all feeds")
    print()
    print("Note: Requires kiteconnect package (pip install kiteconnect)")
    print("And valid Kite Connect API credentials from https://kite.trade/")