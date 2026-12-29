#!/usr/bin/env python3
"""
NSE/BSE/MCX/NCDEX Live Data Feed via Kite Connect

Requires: pip install kiteconnect
Get API credentials from: https://kite.trade/ (Zerodha) or https://developers.kite.trade/

Supports:
- NSE/BSE Equities (Cash & F&O)
- MCX Commodities (Gold, Silver, Crude, Base Metals, Agri)
- NCDEX Commodities (Agri commodities)
- Real-time depth, trades, quotes, OI, Greeks
"""

import asyncio
import json
import time
from dataclasses import dataclass
from datetime import datetime
from typing import Callable, Dict, List, Optional, Any
from enum import Enum
import asyncio

try:
    from kiteconnect import KiteTicker
    KITE_AVAILABLE = True
except ImportError:
    KITE_AVAILABLE = False
    KiteTicker = None


class Exchange(Enum):
    NSE = "NSE"
    BSE = "BSE"
    NFO = "NFO"      # NSE Futures & Options
    BFO = "BFO"      # BSE Futures & Options
    MCX = "MCX"
    NCDEX = "NCDEX"
    ICEX = "ICEX"    # Indian Commodity Exchange


class InstrumentType(Enum):
    EQUITY = "equity"
    FUTURE = "future"
    OPTION = "option"
    COMMODITY = "commodity"
    INDEX = "index"


class KiteMode(Enum):
    FULL = "full"      # Depth + Trade + OI + Greeks
    QUOTE = "quote"    # LTP + OHLC + Volume + OI
    LTP = "ltp"        # Last Traded Price only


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
    
    def to_dict(self) -> Dict:
        return {
            "symbol": self.symbol,
            "exchange": self.exchange,
            "instrument_type": self.instrument_type,
            "data_type": self.data_type,
            "timestamp_exchange": self.timestamp_exchange,
            "timestamp_received": self.timestamp_received,
            "data": self.data
        }


class KiteConnectFeed:
    """
    Kite Connect WebSocket Feed for NSE/BSE/MCX/NCDEX
    
    Supports:
    - NSE/BSE Equities (Cash)
    - NFO/BFO (Futures & Options)
    - MCX Commodities (Gold, Silver, Crude, Base Metals, Agri)
    - NCDEX Commodities (Agri commodities)
    """
    
    # Exchange segment mapping
    EXCHANGE_MAP = {
        "NSE": "NSE",
        "BSE": "BSE",
        "NFO": "NFO",
        "BFO": "BFO",
        "MCX": "MCX",
        "NCDEX": "NCDEX",
        "ICEX": "ICEX",
    }
    
    # Mode mapping
    MODE_MAP = {
        "full": KiteTicker.MODE_FULL if KITE_AVAILABLE else "full",
        "quote": KiteTicker.MODE_QUOTE if KITE_AVAILABLE else "quote",
        "ltp": KiteTicker.MODE_LTP if KITE_AVAILABLE else "ltp",
    }
    
    def __init__(
        self,
        api_key: str,
        access_token: str,
        symbols: List[str],
        exchange: str = "NSE",
        mode: str = "full",
        on_event: Optional[Callable[[Dict], Any]] = None,
        instrument_tokens: Optional[Dict[str, int]] = None,
        instrument_lookup: Optional[List[Dict]] = None,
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
        if self.mode not in ["full", "quote", "ltp"]:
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
        """Load instrument tokens from lookup or use defaults"""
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
        # Common NSE equity tokens (relatively stable)
        nse_tokens = {
            # Large caps
            "RELIANCE": 738561, "TCS": 2953217, "HDFCBANK": 341249,
            "INFY": 408065, "ICICIBANK": 1270529, "SBIN": 779521,
            "BHARTIARTL": 2714625, "ITC": 424961, "KOTAKBANK": 492033,
            "LT": 2939649, "AXISBANK": 1510401, "BAJFINANCE": 4269569,
            "HINDUNILVR": 356865, "BAJFINANCE": 4269569, "ASIANPAINT": 60417,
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
        mode = self.MODE_MAP.get(self.mode, KiteTicker.MODE_FULL)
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
            
            event = {
                "event_type": "tick",
                "symbol": symbol,
                "exchange": self.exchange,
                "timestamp_exchange": tick.get("timestamp", int(time.time() * 1000)),
                "timestamp_received": time.time_ns(),
                "data": tick
            }
            
            # Update counts
            self._event_counts["tick"] = self._event_counts.get("tick", 0) + 1
            
            # Emit event
            if self.on_event:
                try:
                    if asyncio.iscoroutinefunction(self.on_event):
                        asyncio.create_task(self.on_event(event))
                    else:
                        self.on_event(event)
                except Exception as e:
                    print(f"Event callback error: {e}")
            
            self._event_counts["tick"] = self._event_counts.get("tick", 0) + 1
    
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
# Multi-Exchange Kite Manager
# =============================================================================

class MultiExchangeKiteManager:
    """Manage multiple Kite Connect feeds for different exchanges"""
    
    def __init__(self, api_key: str, access_token: str):
        self.api_key = api_key
        self.access_token = access_token
        self.feeds: Dict[str, KiteConnectFeed] = {}
        self.instrument_manager = None
    
    def set_instrument_manager(self, manager):
        """Set instrument manager for token lookups"""
        self.instrument_manager = manager
    
    def add_feed(self, 
                 name: str, 
                 exchange: str, 
                 symbols: List[str], 
                 mode: str = "full",
                 on_event: Optional[Callable] = None):
        """Add a feed for an exchange"""
        
        # Get tokens for symbols
        tokens = {}
        if self.instrument_manager:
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
        )
        
        self.feeds[name] = feed
        return feed
    
    async def start_all(self):
        """Start all feeds"""
        tasks = [feed.start() for feed in self.feeds.values()]
        await asyncio.gather(*tasks)
    
    async def stop_all(self):
        """Stop all feeds"""
        for name, feed in self.feeds.items():
            print(f"🛑 Stopping feed: {name}")
            await feed.stop()
    
    def get_all_stats(self) -> Dict:
        return {name: feed.get_stats() for name, feed in self.feeds.items()}


# =============================================================================
# Instrument Manager for Token Lookups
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
# Unified Multi-Exchange Manager
# =============================================================================

class UnifiedKiteManager:
    """Unified manager for all Kite Connect feeds"""
    
    def __init__(self, api_key: str, access_token: str):
        self.api_key = api_key
        self.access_token = access_token
        self.instrument_manager = InstrumentManager(api_key, access_token)
        self.feeds: Dict[str, KiteConnectFeed] = {}
    
    async def initialize(self):
        """Initialize instrument manager"""
        if self.instrument_manager.load_cache():
            print("✅ Loaded instrument cache")
        else:
            print("📥 Fetching instruments from Kite...")
            await self.instrument_manager.fetch_all_instruments()
            self.instrument_manager.save_cache()
            print(f"✅ Fetched {len(self.instrument_manager._instruments)} instruments")
    
    def add_feed(self, 
                 name: str, 
                 exchange: str, 
                 symbols: List[str], 
                 mode: str = "full",
                 on_event: Optional[Callable] = None):
        """Add a feed for an exchange"""
        
        tokens = {}
        if self.instrument_manager:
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
        )
        
        self.feeds[name] = feed
        return feed
    
    async def start_all(self):
        """Start all feeds"""
        tasks = [feed.start() for feed in self.feeds.values()]
        await asyncio.gather(*tasks)
    
    async def stop_all(self):
        """Stop all feeds"""
        for name, feed in self.feeds.items():
            print(f"🛑 Stopping feed: {name}")
            await feed.stop()
    
    def get_all_stats(self) -> Dict:
        return {name: feed.get_stats() for name, feed in self.feeds.items()}


# =============================================================================
# Live Analysis Engine
# =============================================================================

class LiveAnalysisEngine:
    """Real-time analysis of live market data"""
    
    def __init__(self, feed_manager: UnifiedKiteManager):
        self.feed_manager = feed_manager
        self.symbol_stats: Dict[str, Dict] = defaultdict(lambda: {
            "exchange": "",
            "event_counts": defaultdict(int),
            "first_seen": time.time(),
            "last_seen": time.time(),
            "liquidations": [],
            "trades": [],
            "depth_updates": 0,
            "price_history": []
        })
        self.liquidation_clusters: List[Dict] = []
        self.orderbook_snapshots: Dict[str, List] = defaultdict(list)
        self._start_time = time.time()
        self._event_count = 0
    
    def _on_event(self, event: Dict):
        """Process incoming live event"""
        self._event_count += 1
        
        symbol = event.get("symbol", "")
        event_type = event.get("data_type", "")
        data = event.get("data", {})
        
        # Initialize symbol stats
        if symbol not in self.symbol_stats:
            self.symbol_stats[symbol] = {
                "exchange": event.get("exchange", ""),
                "event_counts": defaultdict(int),
                "first_seen": time.time(),
                "last_seen": time.time(),
                "liquidations": [],
                "trades": [],
                "depth_updates": 0,
                "price_history": []
            }
        
        stats = self.symbol_stats[symbol]
        stats["last_seen"] = time.time()
        stats["event_counts"][event.get("data_type", "unknown")] += 1
        
        # Process by event type
        if event.get("data_type") == "depth":
            stats["depth_updates"] += 1
            stats["depth_data"] = event.get("data", {})
            
            # Store orderbook snapshot
            self.orderbook_snapshots[event.get("symbol", "")].append({
                "time": event.get("timestamp_exchange", 0),
                "bids": event.get("data", {}).get("bids", [])[:5],
                "asks": event.get("data", {}).get("asks", [])[:5],
            })
            if len(self.orderbook_snapshots[event.get("symbol", "")]) > 500:
                self.orderbook_snapshots[event.get("symbol", "")] = \
                    self.orderbook_snapshots[event.get("symbol", "")][-500:]
        
        elif event.get("data_type") == "trade":
            stats["trades"].append({
                "time": event.get("timestamp_exchange", 0),
                "price": event["data"].get("price"),
                "quantity": event["data"].get("quantity"),
                "side": event["data"].get("side"),
            })
            if len(stats["trades"]) > 1000:
                stats["trades"] = stats["trades"][-1000:]
        
        elif event.get("data_type") == "liquidation":
            stats["liquidations"].append({
                "time": event.get("timestamp_exchange", 0),
                "side": event["data"].get("side"),
                "price": event["data"].get("price"),
                "quantity": event["data"].get("quantity"),
            })
            if len(stats["liquidations"]) > 500:
                stats["liquidations"] = stats["liquidations"][-500:]
            
            # Check for liquidation cluster
            self._check_liquidation_cluster(event)
        
        elif event.get("data_type") == "oi":
            pass  # Open interest updates
        
        # Update price history from depth
        if "bids" in event.get("data", {}) and "asks" in event.get("data", {}):
            bids = event["data"]["bids"]
            asks = event["data"]["asks"]
            if bids and asks:
                mid = (bids[0][0] + asks[0][0]) / 2
                stats["price_history"].append({
                    "time": event.get("timestamp_exchange", 0),
                    "mid": mid,
                    "spread_bps": (asks[0][0] - bids[0][0]) / ((bids[0][0] + asks[0][0]) / 2) * 10000
                })
                if len(stats["price_history"]) > 1000:
                    stats["price_history"] = stats["price_history"][-1000:]
    
    def _check_liquidation_cluster(self, event: Dict):
        """Detect liquidation clusters (cascades)"""
        symbol = event.get("symbol", "")
        data = event.get("data", {})
        
        stats = self.symbol_stats.get(symbol, {})
        recent_liqs = [l for l in stats.get("liquidations", []) 
                       if event.get("timestamp_exchange", 0) - l["time"] < 300000]  # 5 min
        
        if len(recent_liqs) >= 5:
            cluster = {
                "symbol": symbol,
                "start_time": recent_liqs[0]["time"],
                "end_time": recent_liqs[-1]["time"],
                "count": len(recent_liqs),
                "total_quantity": sum(l["quantity"] for l in recent_liqs),
                "dominant_side": max(set(l["side"] for l in recent_liqs), 
                                   key=lambda s: sum(1 for l in recent_liqs if l["side"] == s))
            }
            self.liquidation_clusters.append(cluster)
            print(f"🔥 LIQUIDATION CLUSTER: {symbol} - {len(recent_liqs)} events, side={cluster['dominant_side']}")
    
    def get_symbol_analysis(self, symbol: str) -> Dict:
        """Get comprehensive analysis for a symbol"""
        if symbol not in self.symbol_stats:
            return {}
        
        stats = self.symbol_stats[symbol]
        
        # Calculate price stats
        prices = stats["price_history"]
        price_stats = {}
        if prices:
            mids = [p["mid"] for p in prices]
            spreads = [p["spread_bps"] for p in prices]
            price_stats = {
                "current": mids[-1],
                "min": min(mids),
                "max": max(mids),
                "avg": sum(mids) / len(mids),
                "volatility": self._calc_volatility(mids),
                "avg_spread_bps": sum(spreads) / len(spreads),
            }
        
        # Calculate trade stats
        trades = stats["trades"]
        trade_stats = {}
        if trades:
            buy_vol = sum(t["quantity"] for t in trades if t["side"] == "BUY")
            sell_vol = sum(t["quantity"] for t in trades if t["side"] == "SELL")
            trade_stats = {
                "total_trades": len(trades),
                "buy_volume": buy_vol,
                "sell_volume": sell_vol,
                "buy_sell_ratio": buy_vol / sell_vol if sell_vol > 0 else float('inf'),
                "avg_trade_size": (buy_vol + sell_vol) / len(trades),
            }
        
        # Liquidation stats
        liqs = stats["liquidations"]
        liq_stats = {}
        if liqs:
            long_liqs = sum(l["quantity"] for l in liqs if l["side"] == "SELL")
            short_liqs = sum(l["quantity"] for l in liqs if l["side"] == "BUY")
            liq_stats = {
                "total_liquidations": len(liqs),
                "long_liquidated_qty": long_liqs,
                "short_liquidated_qty": short_liqs,
                "net_liq_pressure": short_liqs - long_liqs,
            }
        
        return {
            "symbol": symbol,
            "exchange": stats.get("exchange", ""),
            "duration_seconds": time.time() - stats["first_seen"],
            "event_counts": dict(stats["event_counts"]),
            "depth_updates": stats["depth_updates"],
            "price_stats": price_stats,
            "trade_stats": trade_stats,
            "liquidation_stats": liq_stats,
            "liquidation_clusters": len([c for c in self.liquidation_clusters if c["symbol"] == symbol]),
        }
    
    def _calc_volatility(self, prices: List[float]) -> float:
        if len(prices) < 2:
            return 0.0
        returns = [(prices[i] - prices[i-1]) / prices[i-1] for i in range(1, len(prices))]
        mean = sum(returns) / len(returns)
        variance = sum((r - mean) ** 2 for r in returns) / len(returns)
        return variance ** 0.5
    
    def generate_report(self) -> str:
        """Generate comprehensive analysis report"""
        report = f"""# Live Market Analysis Report

**Generated**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}  
**Duration**: {(time.time() - self._start_time) / 60:.1f} minutes  
**Total Events**: {self._event_count}  
**Symbols Tracked**: {len(self.symbol_stats)}

## Symbol Analysis

"""
        
        for symbol in sorted(self.symbol_stats.keys()):
            analysis = self.get_symbol_analysis(symbol)
            if not analysis:
                continue
            
            report += f"### {symbol} ({analysis.get('exchange', '')})\n\n"
            report += f"- **Duration**: {analysis['duration_seconds']:.0f}s\n"
            report += f"- **Events**: {analysis['event_counts']}\n"
            report += f"- **Depth Updates**: {analysis['depth_updates']}\n"
            
            if analysis["price_stats"]:
                ps = analysis["price_stats"]
                report += f"- **Price**: ₹{ps['current']:.2f} (Range: {ps['min']:.2f}-{ps['max']:.2f}, Vol: {ps['volatility']*100:.2f}%)\n"
                report += f"- **Avg Spread**: {ps['avg_spread_bps']:.2f} bps\n"
            
            if analysis["trade_stats"]:
                ts = analysis["trade_stats"]
                report += f"- **Trades**: {ts['total_trades']} | Buy/Sell: {ts['buy_volume']:.2f}/{ts['sell_volume']:.2f} | Ratio: {ts['buy_sell_ratio']:.2f}\n"
            
            if analysis["liquidation_stats"]:
                ls = analysis["liquidation_stats"]
                report += f"- **Liquidations**: {ls['total_liquidations']} | Long: {ls['long_liquidated_qty']:.2f} | Short: {ls['short_liquidated_qty']:.2f} | Net: {ls['net_liq_pressure']:.2f}\n"
            
            if analysis["liquidation_clusters"]:
                report += f"- **🔥 Clusters**: {analysis['liquidation_clusters']}\n"
            
            report += "\n"
        
        # Liquidation clusters
        if self.liquidation_clusters:
            report += "## 🔥 Liquidation Clusters Detected\n\n"
            for cluster in self.liquidation_clusters[-10:]:
                report += f"- **{cluster['symbol']}**: {cluster['count']} liqs, {cluster['dominant_side']} side, {cluster['total_quantity']:.2f} qty\n"
        
        # Cross-symbol correlations
        report += self._calc_correlations()
        
        return report
    
    def _calc_correlations(self) -> str:
        """Calculate price correlations between symbols"""
        report = "## Cross-Symbol Correlations\n\n"
        symbols = list(self.symbol_stats.keys())
        
        for i, s1 in enumerate(symbols):
            for s2 in symbols[i+1:]:
                p1 = self.symbol_stats[s1]["price_history"]
                p2 = self.symbol_stats[s2]["price_history"]
                
                if len(p1) > 10 and len(p2) > 10:
                    mids1 = [p["mid"] for p in p1]
                    mids2 = [p["mid"] for p in p2]
                    min_len = min(len(mids1), len(mids2))
                    
                    mids1 = mids1[-min_len:]
                    mids2 = mids2[-min_len:]
                    
                    mean1 = sum(mids1) / min_len
                    mean2 = sum(mids2) / min_len
                    
                    cov = sum((mids1[i] - mean1) * (mids2[i] - mean2) for i in range(min_len)) / min_len
                    std1 = (sum((x - mean1) ** 2 for x in mids1) / min_len) ** 0.5
                    std2 = (sum((x - mean2) ** 2 for x in mids2) / min_len) ** 0.5
                    
                    if std1 > 0 and std2 > 0:
                        corr = cov / (std1 * std2)
                        if abs(corr) > 0.3:
                            report += f"- **{s1} ↔ {s2}**: {corr:.3f}\n"
        
        return report
    
    def get_summary_stats(self) -> Dict:
        return {
            "total_events": self._event_count,
            "symbols_tracked": len(self.symbol_stats),
            "duration_minutes": (time.time() - self._start_time) / 60,
            "liquidation_clusters": len(self.liquidation_clusters),
            "symbols": {s: self.get_symbol_analysis(s) for s in self.symbol_stats},
        }


# =============================================================================
# CLI Interface
# =============================================================================

async def main():
    parser = argparse.ArgumentParser(description="NSE/MCX Live Data Feed via Kite Connect")
    parser.add_argument("--api-key", required=True, help="Kite Connect API Key")
    parser.add_argument("--access-token", required=True, help="Kite Connect Access Token")
    parser.add_argument("--exchange", choices=["NSE", "BSE", "NFO", "BFO", "MCX", "NCDEX", "all"], default="all")
    parser.add_argument("--symbols", nargs="+", help="Symbols to track")
    parser.add_argument("--mode", choices=["full", "quote", "ltp"], default="full")
    parser.add_argument("--duration", type=int, default=60, help="Duration in minutes")
    parser.add_argument("--output", default="data/live_kite", help="Output directory")
    args = parser.parse_args()
    
    print("=" * 60)
    print("KITE CONNECT LIVE DATA FEED")
    print("=" * 60)
    print(f"Exchange: {args.exchange}")
    print(f"Mode: {args.mode}")
    print(f"Duration: {args.duration} minutes")
    print(f"Output: {args.output}")
    print()
    
    # Create unified manager
    manager = UnifiedKiteManager(args.api_key, args.access_token)
    await manager.initialize()
    
    # Default symbols per exchange
    default_symbols = {
        "NSE": ["RELIANCE", "TCS", "HDFCBANK", "INFY", "ICICIBANK", "SBIN", "BHARTIARTL"],
        "NFO": ["NIFTY24DECFUT", "BANKNIFTY24DECFUT", "FINNIFTY24DECFUT"],
        "BSE": ["RELIANCE", "TCS", "HDFCBANK"],
        "BFO": ["SENSEX24DECFUT"],
        "MCX": ["GOLD", "SILVER", "CRUDEOIL", "COPPER", "ZINC", "NATURALGAS"],
        "NCDEX": ["GUARSEED10", "GUARGUM5", "JEERA", "DHANIYA", "SOYBEAN"],
    }
    
    symbols = args.symbols or default_symbols.get(args.exchange, [])
    
    if args.exchange == "all":
        exchanges = ["NSE", "NFO", "MCX", "NCDEX"]
    else:
        exchanges = [args.exchange]
    
    # Add feeds
    for exchange in exchanges:
        syms = symbols if args.symbols else default_symbols.get(exchange, [])
        if syms:
            manager.add_feed(
                f"{exchange.lower()}_{args.mode}",
                exchange,
                syms,
                mode=args.mode,
                on_event=lambda e: print(f"[{e.get('exchange')}] {e.get('symbol')}: {e.get('data_type')}")
            )
    
    # Run live analysis
    print("\n🚀 Starting feeds...")
    await manager.start_all()
    
    print(f"📊 Running for {args.duration} minutes...")
    try:
        await asyncio.sleep(args.duration * 60)
    except KeyboardInterrupt:
        pass
    finally:
        await manager.stop_all()
        
        # Print summary
        print("\n" + "=" * 60)
        print("SESSION SUMMARY")
        print("=" * 60)
        stats = manager.get_all_stats()
        for name, stat in stats.items():
            print(f"\n{name}:")
            print(f"  Connected: {stat['connected']}")
            print(f"  Symbols: {stat['symbols']}")
            print(f"  Events: {stat['event_counts']}")

if __name__ == "__main__":
    asyncio.run(main())