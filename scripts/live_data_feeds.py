#!/usr/bin/env python3
"""
Live Data Feeds for Real Exchange Data

Supports:
- Binance Futures (WebSocket) - Crypto
- NSE via Kite Connect (WebSocket) - Equity  
- MCX via Kite Connect (WebSocket) - Commodity
- Delta Exchange India (WebSocket) - Crypto/Commodity

All feeds output normalized events for unified processing.
"""

import asyncio
import json
import os
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable, Optional, List, Dict, Any
from enum import Enum

# Optional imports for vendor APIs
try:
    from kiteconnect import KiteTicker
    KITE_AVAILABLE = True
except ImportError:
    KITE_AVAILABLE = False
    KiteTicker = None

try:
    import websockets
    WS_AVAILABLE = True
except ImportError:
    WS_AVAILABLE = False


class EventType(Enum):
    LIQUIDATION = "liquidation"
    DEPTH = "depth"
    TRADE = "trade"
    TICKER = "ticker"
    ORDERBOOK_SNAPSHOT = "orderbook_snapshot"


@dataclass
class LiveEvent:
    """Normalized live market event"""
    event_type: EventType
    symbol: str
    exchange: str
    timestamp_exchange: int      # Exchange timestamp (ms)
    timestamp_received: int      # Local receipt (ns)
    data: Dict[str, Any]         # Event-specific data
    
    def to_dict(self) -> Dict:
        return {
            "event_type": self.event_type.value,
            "symbol": self.symbol,
            "exchange": self.exchange,
            "timestamp_exchange": self.timestamp_exchange,
            "timestamp_received": self.timestamp_received,
            "data": self.data
        }


class BaseLiveFeed(ABC):
    """Abstract base for live data feeds"""
    
    def __init__(self, 
                 symbols: List[str],
                 on_event: Callable[[LiveEvent], Any],
                 config: Dict[str, Any] = None):
        self.symbols = [s.upper() for s in symbols]
        self.on_event = on_event
        self.config = config or {}
        self.running = False
        self._event_counts = {e.value: 0 for e in EventType}
    
    @abstractmethod
    async def start(self) -> None:
        """Start the feed"""
        pass
    
    @abstractmethod
    async def stop(self) -> None:
        """Stop the feed"""
        pass
    
    def _emit(self, event: LiveEvent):
        """Emit event to callback"""
        self._event_counts[event.event_type.value] += 1
        try:
            if asyncio.iscoroutinefunction(self.on_event):
                asyncio.create_task(self.on_event(event))
            else:
                self.on_event(event)
        except Exception as e:
            print(f"Event callback error: {e}")
    
    def get_stats(self) -> Dict:
        return {
            "running": self.running,
            "symbols": self.symbols,
            "event_counts": self._event_counts.copy()
        }


# =====================================================================
# Binance Futures Live Feed (WebSocket)
# =====================================================================

class BinanceFuturesFeed(BaseLiveFeed):
    """Binance USDT-M Futures live data via WebSocket"""
    
    STREAMS = {
        "liquidation": "!forceOrder@arr",
        "depth": "@depth20@100ms",
        "trade": "@aggTrade",
        "ticker": "@ticker"
    }
    
    def __init__(self, 
                 symbols: List[str],
                 on_event: Callable[[LiveEvent], Any],
                 testnet: bool = False,
                 config: Dict = None):
        super().__init__(symbols, on_event, config)
        self.testnet = testnet
        self.base_url = "wss://stream.binancefuture.com" if testnet else "wss://fstream.binance.com"
        self._ws = None
        self._listen_key = None
        self._reconnect_delay = 1
        self._max_reconnect_delay = 60
    
    def _build_stream_url(self) -> str:
        """Build combined stream URL"""
        streams = []
        for symbol in self.symbols:
            sym = symbol.lower()
            streams.append(f"{sym}{self.STREAMS['liquidation']}")
            streams.append(f"{sym}{self.STREAMS['depth']}")
            streams.append(f"{sym}{self.STREAMS['trade']}")
            streams.append(f"{sym}{self.STREAMS['ticker']}")
        return f"{self.base_url}/stream?streams={'/'.join(streams)}"
    
    async def start(self):
        self.running = True
        url = self._build_stream_url()
        print(f"🔌 Connecting to Binance {'Testnet' if self.testnet else 'Live'}: {len(self.symbols)} symbols")
        
        while self.running:
            try:
                self._ws = await websockets.connect(url, ping_interval=20, ping_timeout=10)
                self._reconnect_delay = 1
                print(f"✅ Binance connected: {url[:80]}...")
                
                try:
                    async for message in self._ws:
                        if not self.running:
                            break
                        await self._handle_message(message)
                finally:
                    await self._ws.close()
                        
            except Exception as e:
                if not self.running:
                    break
                print(f"⚠️ Binance connection error: {e}. Reconnecting in {self._reconnect_delay}s...")
                await asyncio.sleep(self._reconnect_delay)
                self._reconnect_delay = min(self._reconnect_delay * 2, self._max_reconnect_delay)

    async def stop(self):
        self.running = False
        if self._ws:
            await self._ws.close()
            self._ws = None

    async def _handle_message(self, message: str):
        try:
            data = json.loads(message)
            
            # Combined stream format: {"stream": "...", "data": {...}}
            if "stream" in data and "data" in data:
                stream = data["stream"]
                payload = data["data"]
                await self._parse_stream(stream, payload)
            else:
                # Single stream (fallback)
                await self._parse_single_stream(data)
                
        except Exception as e:
            print(f"Message parse error: {e}")
    
    async def _parse_stream(self, stream: str, payload: Dict):
        """Parse combined stream message"""
        # Identify stream type
        if "@forceOrder" in stream or "!forceOrder" in stream:
            await self._parse_liquidation(payload)
        elif "@depth" in stream:
            await self._parse_depth(stream, payload)
        elif "@aggTrade" in stream:
            await self._parse_trade(payload)
        elif "@ticker" in stream:
            await self._parse_ticker(payload)
    
    async def _parse_liquidation(self, data: Dict):
        """Parse liquidation event"""
        order = data.get("o", {})
        event = LiveEvent(
            event_type=EventType.LIQUIDATION,
            symbol=order.get("s", "").upper(),
            exchange="binance",
            timestamp_exchange=data.get("E", int(time.time() * 1000)),
            timestamp_received=time.time_ns(),
            data={
                "side": order.get("S"),  # BUY=short liq, SELL=long liq
                "price": float(order.get("p", 0)),
                "quantity": float(order.get("q", 0)),
                "status": order.get("X"),
                "order_type": order.get("o"),
                "time_in_force": order.get("f")
            }
        )
        self._emit(event)
    
    async def _parse_depth(self, stream: str, data: Dict):
        """Parse depth update"""
        symbol = stream.split("@")[0].upper()
        event = LiveEvent(
            event_type=EventType.DEPTH,
            symbol=symbol,
            exchange="binance",
            timestamp_exchange=data.get("E", int(time.time() * 1000)),
            timestamp_received=time.time_ns(),
            data={
                "bids": [[float(p), float(q)] for p, q in data.get("b", [])[:20]],
                "asks": [[float(p), float(q)] for p, q in data.get("a", [])[:20]],
                "last_update_id": data.get("u", 0)
            }
        )
        self._emit(event)
    
    async def _parse_trade(self, data: Dict):
        """Parse aggregated trade"""
        event = LiveEvent(
            event_type=EventType.TRADE,
            symbol=data.get("s", "").upper(),
            exchange="binance",
            timestamp_exchange=data.get("E", int(time.time() * 1000)),
            timestamp_received=time.time_ns(),
            data={
                "price": float(data.get("p", 0)),
                "quantity": float(data.get("q", 0)),
                "side": "BUY" if data.get("m") else "SELL",  # m=True = buyer is maker
                "trade_id": data.get("a", 0),
                "is_buyer_maker": data.get("m", False)
            }
        )
        self._emit(event)
    
    async def _parse_ticker(self, data: Dict):
        """Parse 24hr ticker"""
        event = LiveEvent(
            event_type=EventType.TICKER,
            symbol=data.get("s", "").upper(),
            exchange="binance",
            timestamp_exchange=data.get("E", int(time.time() * 1000)),
            timestamp_received=time.time_ns(),
            data={
                "price": float(data.get("c", 0)),
                "price_change": float(data.get("p", 0)),
                "price_change_pct": float(data.get("P", 0)),
                "high": float(data.get("h", 0)),
                "low": float(data.get("l", 0)),
                "volume": float(data.get("v", 0)),
                "quote_volume": float(data.get("q", 0)),
                "open": float(data.get("o", 0)),
                "count": data.get("n", 0)
            }
        )
        self._emit(event)
    
    async def _parse_single_stream(self, data: Dict):
        """Fallback for single stream format"""
        if "e" in data:
            if data["e"] == "forceOrder":
                await self._parse_liquidation({"E": data.get("E"), "o": data.get("o")})
            elif data["e"] == "depthUpdate":
                await self._parse_depth("", data)
            elif data["e"] == "aggTrade":
                await self._parse_trade(data)
            elif data["e"] == "24hrTicker":
                await self._parse_ticker(data)
    
    async def stop(self):
        self.running = False
        if self._ws:
            await self._ws.close()


# =====================================================================
# Kite Connect Feed (NSE/MCX) - Requires kiteconnect package
# =====================================================================

class KiteConnectFeed(BaseLiveFeed):
    """NSE/MCX live data via Kite Connect WebSocket (Zerodha)"""
    
    MODE_FULL = "full"
    MODE_QUOTE = "quote"
    MODE_LTP = "ltp"
    
    EXCHANGE_MAP = {
        "NSE": "NSE",
        "BSE": "BSE", 
        "MCX": "MCX",
        "NFO": "NFO",
        "CDS": "CDS"
    }
    
    def __init__(self,
                 symbols: List[str],
                 on_event: Callable[[LiveEvent], Any],
                 api_key: str,
                 access_token: str,
                 exchange: str = "NSE",
                 mode: str = MODE_FULL,
                 config: Dict = None):
        super().__init__(symbols, on_event, config)
        
        if not KITE_AVAILABLE:
            raise ImportError("kiteconnect package required: pip install kiteconnect")
        
        self.api_key = api_key
        self.access_token = access_token
        self.exchange = exchange.upper()
        self.mode = mode
        self._ticker = None
        self._instrument_tokens = {}
        self._token_to_symbol = {}
    
    async def start(self):
        self.running = True
        
        # Initialize KiteTicker
        self._ticker = KiteTicker(self.api_key, self.access_token)
        
        # Set callbacks
        self._ticker.on_ticks = self._on_ticks
        self._ticker.on_connect = self._on_connect
        self._ticker.on_close = self._on_close
        self._ticker.on_error = self._on_error
        self._ticker.on_reconnect = self._on_reconnect
        self._ticker.on_noreconnect = self._on_noreconnect
        
        # Connect
        self._ticker.connect(threaded=True)
        
        # Wait for connection and subscribe
        while self.running and not self._ticker.is_connected():
            await asyncio.sleep(0.1)
        
        if self._ticker.is_connected():
            await self._subscribe_symbols()
        
        # Keep alive
        while self.running:
            await asyncio.sleep(1)
    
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
        self.running = False
    
    def _on_ticks(self, ws, ticks):
        """Handle incoming tick data"""
        for tick in ticks:
            token = tick.get("instrument_token")
            symbol = self._token_to_symbol.get(token, str(token))
            
            event = LiveEvent(
                event_type=EventType.DEPTH,
                symbol=symbol,
                exchange=self.exchange,
                timestamp_exchange=int(tick.get("timestamp", time.time()) * 1000),
                timestamp_received=time.time_ns(),
                data={
                    "last_price": tick.get("last_price"),
                    "last_quantity": tick.get("last_quantity"),
                    "average_price": tick.get("average_price"),
                    "volume": tick.get("volume"),
                    "buy_quantity": tick.get("buy_quantity"),
                    "sell_quantity": tick.get("sell_quantity"),
                    "ohlc": tick.get("ohlc"),
                    "change": tick.get("change"),
                    "last_trade_time": tick.get("last_trade_time"),
                    "oi": tick.get("oi"),
                    "oi_day_high": tick.get("oi_day_high"),
                    "oi_day_low": tick.get("oi_day_low"),
                    "depth": tick.get("depth") if self.mode == self.MODE_FULL else None
                }
            )
            self._emit(event)
    
    def _on_connect(self, ws, response):
        print(f"✅ Kite Connect connected: {self.exchange}")
    
    async def _subscribe_symbols(self):
        """Convert symbols to instrument tokens and subscribe"""
        # Note: In production, you'd fetch instrument tokens from Kite API
        # For now, we'll use a placeholder mapping
        # You need to call kite.instruments("NSE") or "MCX" to get tokens
        
        print(f"📡 Subscribing to {len(self.symbols)} symbols on {self.exchange}")
        print("   Note: Configure instrument token mapping in _instrument_tokens dict")
        
        # Example mapping (you must populate this):
        # self._instrument_tokens = {
        #     "RELIANCE": 738561,
        #     "TCS": 2953217,
        #     "GOLD": 286721,
        #     ...
        # }
        
        if hasattr(self, '_instrument_tokens') and self._instrument_tokens:
            tokens = [self._instrument_tokens.get(s) for s in self.symbols if s in self._instrument_tokens]
            self._token_to_symbol = {v: k for k, v in self._instrument_tokens.items() if k in self.symbols}
            
            if tokens:
                self._ticker.subscribe(tokens)
                self._ticker.set_mode(self.mode, tokens)
                print(f"   Subscribed to {len(tokens)} instruments")
        else:
            print("   ⚠️ No instrument tokens configured - set self._instrument_tokens")
    
    async def stop(self):
        self.running = False
        if self._ticker:
            self._ticker.close()


# =====================================================================
# Delta Exchange India Feed
# =====================================================================

class DeltaExchangeFeed(BaseLiveFeed):
    """Delta Exchange India live data via WebSocket"""
    
    def __init__(self,
                 symbols: List[str],
                 on_event: Callable[[LiveEvent], Any],
                 api_key: str = "",
                 api_secret: str = "",
                 testnet: bool = True,
                 config: Dict = None):
        super().__init__(symbols, on_event, config)
        self.testnet = testnet
        self.base_url = "wss://cdn-ind.testnet.deltaex.org" if testnet else "wss://api.india.delta.exchange"
        self._ws = None
        self.api_key = api_key
        self.api_secret = api_secret
    
    async def start(self):
        self.running = True
        
        # Build subscription channels
        channels = []
        for symbol in self.symbols:
            channels.append(f"v2/orderbook/{symbol}")
            channels.append(f"v2/trades/{symbol}")
            channels.append(f"v2/ticker/{symbol}")
        
        subscribe_msg = {
            "type": "subscribe",
            "payload": {
                "channels": channels
            }
        }
        
        while self.running:
            try:
                async with websockets.connect(self.base_url) as ws:
                    self._ws = ws
                    print(f"✅ Delta Exchange {'Testnet' if self.testnet else 'Live'} connected")
                    
                    await ws.send(json.dumps(subscribe_msg))
                    
                    async for message in ws:
                        if not self.running:
                            break
                        await self._handle_message(message)
                        
            except Exception as e:
                print(f"⚠️ Delta connection error: {e}. Reconnecting in 5s...")
                await asyncio.sleep(5)
    
    async def _handle_message(self, message: str):
        try:
            data = json.loads(message)
            
            if data.get("type") == "subscriptions":
                print(f"   Subscribed: {data.get('payload', {}).get('channels', [])}")
                return
            
            channel = data.get("channel", "")
            payload = data.get("payload", {})
            
            if "orderbook" in channel:
                await self._parse_orderbook(channel, payload)
            elif "trades" in channel:
                await self._parse_trades(payload)
            elif "ticker" in channel:
                await self._parse_ticker(payload)
                
        except Exception as e:
            print(f"Delta message error: {e}")
    
    async def _parse_orderbook(self, channel: str, data: Dict):
        symbol = channel.split("/")[-1]
        event = LiveEvent(
            event_type=EventType.DEPTH,
            symbol=symbol,
            exchange="delta",
            timestamp_exchange=int(data.get("timestamp", time.time()) * 1000),
            timestamp_received=time.time_ns(),
            data={
                "bids": data.get("buy", []),
                "asks": data.get("sell", []),
                "sequence": data.get("seq")
            }
        )
        self._emit(event)
    
    async def _parse_trades(self, data: Dict):
        for trade in data:
            event = LiveEvent(
                event_type=EventType.TRADE,
                symbol=trade.get("symbol"),
                exchange="delta",
                timestamp_exchange=int(trade.get("timestamp", time.time()) * 1000),
                timestamp_received=time.time_ns(),
                data={
                    "price": float(trade.get("price", 0)),
                    "quantity": float(trade.get("size", 0)),
                    "side": trade.get("side"),
                    "trade_id": trade.get("id")
                }
            )
            self._emit(event)
    
    async def _parse_ticker(self, data: Dict):
        event = LiveEvent(
            event_type=EventType.TICKER,
            symbol=data.get("symbol"),
            exchange="delta",
            timestamp_exchange=int(data.get("timestamp", time.time()) * 1000),
            timestamp_received=time.time_ns(),
            data={
                "price": float(data.get("mark_price", 0)),
                "index_price": float(data.get("index_price", 0)),
                "funding_rate": float(data.get("funding_rate", 0)),
                "volume_24h": float(data.get("volume_24h", 0)),
                "change_24h": float(data.get("change_24h", 0))
            }
        )
        self._emit(event)
    
    async def stop(self):
        self.running = False
        if self._ws:
            await self._ws.close()


# =====================================================================
# Feed Factory
# =====================================================================

class LiveFeedFactory:
    """Factory for creating live data feeds"""
    
    @staticmethod
    def create_feed(exchange: str, 
                    symbols: List[str],
                    on_event: Callable[[LiveEvent], Any],
                    **kwargs) -> BaseLiveFeed:
        """Create appropriate feed for exchange"""
        
        exchange = exchange.lower()
        
        if exchange in ["binance", "binance_futures", "binance_testnet"]:
            return BinanceFuturesFeed(
                symbols=symbols,
                on_event=on_event,
                testnet=kwargs.get("testnet", False),
                config=kwargs.get("config", {})
            )
        
        elif exchange in ["kite", "nse", "mcx", "bse", "zerodha"]:
            return KiteConnectFeed(
                symbols=symbols,
                on_event=on_event,
                api_key=kwargs.get("api_key", ""),
                access_token=kwargs.get("access_token", ""),
                exchange=kwargs.get("exchange", "NSE"),
                mode=kwargs.get("mode", "full"),
                config=kwargs.get("config", {})
            )
        
        elif exchange in ["delta", "delta_exchange", "delta_india"]:
            return DeltaExchangeFeed(
                symbols=symbols,
                on_event=on_event,
                api_key=kwargs.get("api_key", ""),
                api_secret=kwargs.get("api_secret", ""),
                testnet=kwargs.get("testnet", True),
                config=kwargs.get("config", {})
            )
        
        else:
            raise ValueError(f"Unsupported exchange: {exchange}")


# =====================================================================
# Multi-Exchange Manager
# =====================================================================

class MultiExchangeManager:
    """Manages multiple live feeds simultaneously"""
    
    def __init__(self, on_event: Callable[[LiveEvent], Any]):
        self.on_event = on_event
        self.feeds: Dict[str, BaseLiveFeed] = {}
        self._event_log: List[LiveEvent] = []
        self._max_log_size = 100000
    
    def add_feed(self, name: str, feed: BaseLiveFeed):
        """Add a feed"""
        self.feeds[name] = feed
    
    def create_and_add(self, name: str, exchange: str, symbols: List[str], **kwargs):
        """Create and add feed"""
        feed = LiveFeedFactory.create_feed(exchange, symbols, self._handle_event, **kwargs)
        self.feeds[name] = feed
        return feed
    
    def _handle_event(self, event: LiveEvent):
        """Central event handler with logging"""
        # Log event
        self._event_log.append(event)
        if len(self._event_log) > self._max_log_size:
            self._event_log = self._event_log[-self._max_log_size:]
        
        # Forward to user callback
        try:
            if asyncio.iscoroutinefunction(self.on_event):
                asyncio.create_task(self.on_event(event))
            else:
                self.on_event(event)
        except Exception as e:
            print(f"Event callback error: {e}")
    
    async def start_all(self):
        """Start all feeds"""
        tasks = []
        for name, feed in self.feeds.items():
            print(f"🚀 Starting feed: {name}")
            tasks.append(asyncio.create_task(feed.start()))
        
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
    
    async def stop_all(self):
        """Stop all feeds"""
        for name, feed in self.feeds.items():
            print(f"🛑 Stopping feed: {name}")
            await feed.stop()
    
    def get_all_stats(self) -> Dict:
        return {name: feed.get_stats() for name, feed in self.feeds.items()}
    
    def get_recent_events(self, limit: int = 100) -> List[LiveEvent]:
        return self._event_log[-limit:]


# =====================================================================
# Usage Example
# =====================================================================

async def example_usage():
    """Example of how to use live feeds"""
    
    async def event_handler(event: LiveEvent):
        print(f"[{event.exchange}] {event.symbol} | {event.event_type.value} | {event.data}")
    
    # Create manager
    manager = MultiExchangeManager(event_handler)
    
    # Add Binance feed (works immediately)
    manager.create_and_add(
        "binance_crypto",
        "binance",
        ["BTCUSDT", "ETHUSDT", "SOLUSDT"],
        testnet=False
    )
    
    # Add Delta Exchange (requires API keys)
    # manager.create_and_add(
    #     "delta_crypto",
    #     "delta",
    #     ["BTCUSDT", "ETHUSDT"],
    #     api_key="your_key",
    #     api_secret="your_secret",
    #     testnet=True
    # )
    
    # Add Kite Connect (requires kiteconnect package + tokens)
    # manager.create_and_add(
    #     "nse_equity",
    #     "kite",
    #     ["RELIANCE", "TCS", "HDFCBANK"],
    #     api_key="your_kite_key",
    #     access_token="your_access_token",
    #     exchange="NSE"
    # )
    
    # Start all feeds
    await manager.start_all()


if __name__ == "__main__":
    asyncio.run(example_usage())