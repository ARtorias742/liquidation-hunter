#!/usr/bin/env python3
"""
Delta Exchange India Live Data Feed

WebSocket feed for Delta Exchange India (testnet and live).
Supports: Perpetual futures, Options, Spot
"""

import asyncio
import json
import time
import os
import hmac
import hashlib
import base64
from dataclasses import dataclass
from datetime import datetime
from typing import Callable, Dict, List, Optional, Any
from enum import Enum
import asyncio


class DeltaChannel(Enum):
    ORDERBOOK = "v2/orderbook"
    TRADES = "v2/trades"
    TICKER = "v2/ticker"
    CANDLES = "v2/candles"
    LIQUIDATIONS = "v2/liquidations"
    MARK_PRICE = "v2/mark_price"
    FUNDING_RATE = "v2/funding_rate"


class DeltaOrderSide(Enum):
    BUY = "buy"
    SELL = "sell"


class DeltaOrderType(Enum):
    MARKET = "market_order"
    LIMIT = "limit_order"
    STOP = "stop_order"
    STOP_LIMIT = "stop_limit_order"
    TAKE_PROFIT = "take_profit_order"
    STOP_LOSS = "stop_loss_order"


@dataclass
class DeltaOrder:
    symbol: str
    side: DeltaOrderSide
    order_type: DeltaOrderType
    quantity: float
    price: Optional[float] = None
    stop_price: Optional[float] = None
    client_order_id: Optional[str] = None
    time_in_force: str = "gtc"  # gtc, ioc, fok
    reduce_only: bool = False
    post_only: bool = False


@dataclass
class DeltaPosition:
    symbol: str
    size: float              # Positive = long, Negative = short
    entry_price: float
    mark_price: float
    unrealized_pnl: float
    realized_pnl: float
    margin: float
    leverage: float
    liquidation_price: Optional[float] = None


class DeltaAuth:
    """Delta Exchange authentication"""
    
    def __init__(self, api_key: str, api_secret: str):
        self.api_key = api_key
        self.api_secret = api_secret
    
    def generate_signature(self, method: str, timestamp: str, path: str, body: str = "") -> str:
        """Generate HMAC signature for Delta API"""
        message = f"{method}{timestamp}{path}{body}"
        signature = hmac.new(
            self.api_secret.encode(),
            message.encode(),
            hashlib.sha256
        ).hexdigest()
        return signature
    
    def get_headers(self, method: str, path: str, body: str = "") -> Dict:
        timestamp = str(int(time.time()))
        signature = self.generate_signature(method, str(int(time.time())), path, body)
        return {
            "api-key": self.api_key,
            "timestamp": str(int(time.time())),
            "signature": signature,
            "Content-Type": "application/json"
        }


class DeltaWebSocketFeed:
    """
    Delta Exchange India WebSocket Feed
    
    Supports:
    - Orderbook (v2/orderbook)
    - Trades (v2/trades)
    - Ticker (v2/ticker)
    - Candles (v2/candles)
    - Liquidations (v2/liquidations)
    - Mark Price (v2/mark_price)
    - Funding Rate (v2/funding_rate)
    """
    
    def __init__(
        self,
        api_key: str,
        api_secret: str,
        symbols: List[str],
        channels: List[DeltaChannel] = None,
        testnet: bool = True,
        on_event: Optional[Callable] = None,
    ):
        """
        Initialize Delta Exchange WebSocket feed.
        
        Args:
            api_key: Delta Exchange API key
            api_secret: Delta Exchange API secret
            symbols: List of symbols (e.g., ["BTCUSDT", "ETHUSDT"])
            channels: List of DeltaChannel to subscribe to
            testnet: Use testnet (default True)
            on_event: Callback for market data events
        """
        self.auth = DeltaAuth(api_key, api_secret)
        self.symbols = [s.upper() for s in symbols]
        self.channels = channels or [
            DeltaChannel.ORDERBOOK,
            DeltaChannel.TRADES,
            DeltaChannel.TICKER,
            DeltaChannel.LIQUIDATIONS,
        ]
        self.testnet = testnet
        self.on_event = on_event
        
        self.base_url = "wss://cdn-ind.testnet.deltaex.org" if testnet else "wss://api.india.delta.exchange"
        self.rest_base = "https://cdn-ind.testnet.deltaex.org" if testnet else "https://api.india.delta.exchange"
        
        self._ws = None
        self._running = False
        self._reconnect_delay = 1
        self._max_reconnect_delay = 60
        self._subscribed = set()
        self._event_counts = {ch.value: 0 for ch in DeltaChannel}
        self._last_ping = 0
        
    async def start(self):
        """Start the WebSocket connection"""
        self._running = True
        self._reconnect_delay = 1
        
        while self._running:
            try:
                # Build subscription message
                channels = [ch.value for ch in self.channels]
                subscribe_msg = {
                    "type": "subscribe",
                    "payload": {
                        "channels": channels,
                        "symbols": self.symbols,
                    }
                }
                
                async with websockets.connect(self.base_url) as ws:
                    self._ws = ws
                    self._reconnect_delay = 1
                    
                    # Send subscription
                    await ws.send(json.dumps(subscribe_msg))
                    print(f"✅ Delta Exchange {'Testnet' if self.testnet else 'Live'} connected")
                    
                    # Start ping task
                    ping_task = asyncio.create_task(self._ping_loop(ws))
                    
                    # Process messages
                    async for message in ws:
                        if not self._running:
                            break
                        await self._handle_message(message)
                        
            except Exception as e:
                if not self._running:
                    break
                print(f"⚠️ Delta connection error: {e}. Reconnecting in {self._reconnect_delay}s...")
                await asyncio.sleep(self._reconnect_delay)
                self._reconnect_delay = min(self._reconnect_delay * 2, self._max_reconnect_delay)
    
    async def _ping_loop(self, ws):
        """Send periodic pings"""
        while self._running and ws.open:
            await asyncio.sleep(30)
            if ws.open:
                await ws.send(json.dumps({"type": "ping"}))
                self._last_ping = time.time()
    
    async def _handle_message(self, message: str):
        """Process incoming WebSocket message"""
        try:
            data = json.loads(message)
            
            # Handle different message types
            msg_type = data.get("type", "")
            
            if msg_type == "subscriptions":
                print(f"✅ Subscribed: {data.get('payload', {}).get('channels', [])}")
                return
            
            channel = data.get("channel", "")
            payload = data.get("payload", {})
            
            if channel == "v2/orderbook":
                await self._parse_orderbook(payload)
            elif channel == "v2/trades":
                await self._parse_trades(payload)
            elif channel == "v2/ticker":
                await self._parse_ticker(payload)
            elif channel == "v2/candles":
                await self._parse_candles(payload)
            elif channel == "v2/liquidations":
                await self._parse_liquidations(payload)
            elif channel == "v2/mark_price":
                await self._parse_mark_price(payload)
            elif channel == "v2/funding_rate":
                await self._parse_funding_rate(payload)
            elif channel == "v2/liquidations":
                await self._parse_liquidations(payload)
            
        except Exception as e:
            print(f"Delta message error: {e}")
    
    async def _parse_orderbook(self, data: Dict):
        """Parse orderbook update"""
        # Delta sends full orderbook snapshots
        symbol = data.get("symbol", "")
        bids = data.get("buy", [])
        asks = data.get("sell", [])
        timestamp = data.get("timestamp", int(time.time() * 1000))
        
        event = {
            "event_type": "depth",
            "symbol": symbol,
            "exchange": "delta",
            "timestamp_exchange": timestamp,
            "timestamp_received": time.time_ns(),
            "data_type": "depth",
            "data": {
                "bids": [[float(b[0]), float(b[1])] for b in bids],
                "asks": [[float(a[0]), float(a[1])] for a in asks],
            }
        }
        self._emit_event(event)
        self._event_counts["v2/orderbook"] += 1
    
    async def _parse_trades(self, data: List[Dict]):
        """Parse trade updates"""
        for trade in data:
            symbol = trade.get("symbol", "")
            timestamp = trade.get("timestamp", int(time.time() * 1000))
            
            event = {
                "event_type": "trade",
                "symbol": symbol,
                "exchange": "delta",
                "timestamp_exchange": timestamp,
                "timestamp_received": time.time_ns(),
                "data_type": "trade",
                "data": {
                    "price": float(trade.get("price", 0)),
                    "quantity": float(trade.get("size", 0)),
                    "side": trade.get("side", "").lower(),
                    "trade_id": trade.get("id", ""),
                }
            }
            self._emit_event(event)
            self._event_counts["v2/trades"] += 1
    
    async def _parse_ticker(self, data: Dict):
        """Parse ticker update"""
        symbol = data.get("symbol", "")
        timestamp = data.get("timestamp", int(time.time() * 1000))
        
        event = {
            "event_type": "ticker",
            "symbol": symbol,
            "exchange": "delta",
            "timestamp_exchange": timestamp,
            "timestamp_received": time.time_ns(),
            "data_type": "ticker",
            "data": {
                "mark_price": float(data.get("mark_price", 0)),
                "index_price": float(data.get("index_price", 0)),
                "funding_rate": float(data.get("funding_rate", 0)),
                "volume_24h": float(data.get("volume_24h", 0)),
                "change_24h": float(data.get("change_24h", 0)),
            }
        }
        self._emit_event(event)
        self._event_counts["v2/ticker"] += 1
    
    async def _parse_candles(self, data: List[Dict]):
        """Parse candle data"""
        for candle in data:
            symbol = candle.get("symbol", "")
            timestamp = candle.get("timestamp", int(time.time() * 1000))
            
            event = {
                "event_type": "candle",
                "symbol": symbol,
                "exchange": "delta",
                "timestamp_exchange": timestamp,
                "timestamp_received": time.time_ns(),
                "data_type": "candle",
                "data": {
                    "open": float(candle.get("open", 0)),
                    "high": float(candle.get("high", 0)),
                    "low": float(candle.get("low", 0)),
                    "close": float(candle.get("close", 0)),
                    "volume": float(candle.get("volume", 0)),
                    "resolution": candle.get("resolution", "1m"),
                }
            }
            self._emit_event(event)
            self._event_counts["v2/candles"] += 1
    
    async def _parse_liquidations(self, data: List[Dict]):
        """Parse liquidation events"""
        for liq in data:
            symbol = liq.get("symbol", "")
            timestamp = liq.get("timestamp", int(time.time() * 1000))
            side = liq.get("side", "")  # "buy" or "sell"
            price = float(liq.get("price", 0))
            quantity = float(liq.get("size", 0))
            
            event = {
                "event_type": "liquidation",
                "symbol": symbol,
                "exchange": "delta",
                "timestamp_exchange": timestamp,
                "timestamp_received": time.time_ns(),
                "data_type": "liquidation",
                "data": {
                    "side": side,
                    "price": price,
                    "quantity": quantity,
                }
            }
            self._emit_event(event)
            self._event_counts["v2/liquidations"] += 1
    
    async def _parse_mark_price(self, data: Dict):
        """Parse mark price update"""
        symbol = data.get("symbol", "")
        timestamp = data.get("timestamp", int(time.time() * 1000))
        
        event = {
            "event_type": "mark_price",
            "symbol": symbol,
            "exchange": "delta",
            "timestamp_exchange": timestamp,
            "timestamp_received": time.time_ns(),
            "data_type": "mark_price",
            "data": {
                "mark_price": float(data.get("mark_price", 0)),
                "index_price": float(data.get("index_price", 0)),
                "funding_rate": float(data.get("funding_rate", 0)),
            }
        }
        self._emit_event(event)
        self._event_counts["v2/mark_price"] += 1
    
    async def _parse_funding_rate(self, data: Dict):
        """Parse funding rate update"""
        symbol = data.get("symbol", "")
        timestamp = data.get("timestamp", int(time.time() * 1000))
        
        event = {
            "event_type": "funding_rate",
            "symbol": symbol,
            "exchange": "delta",
            "timestamp_exchange": timestamp,
            "timestamp_received": time.time_ns(),
            "data_type": "funding_rate",
            "data": {
                "funding_rate": float(data.get("funding_rate", 0)),
                "next_funding_time": data.get("next_funding_time", 0),
                "predicted_rate": float(data.get("predicted_rate", 0)),
            }
        }
        self._emit_event(event)
        self._event_counts["v2/funding_rate"] += 1
    
    def _emit_event(self, event: Dict):
        """Emit event to callback"""
        if self.on_event:
            try:
                if asyncio.iscoroutinefunction(self.on_event):
                    asyncio.create_task(self.on_event(event))
                else:
                    self.on_event(event)
            except Exception as e:
                print(f"Event callback error: {e}")
    
    async def stop(self):
        """Stop the feed"""
        self._running = False
        if self._ws:
            await self._ws.close()
    
    def get_stats(self) -> Dict:
        return {
            "event_counts": self._event_counts,
            "subscribed": self._subscribed,
        }


class DeltaRESTClient:
    """Delta Exchange REST API Client"""
    
    def __init__(self, api_key: str, api_secret: str, testnet: bool = True):
        self.auth = DeltaAuth(api_key, api_secret)
        self.testnet = testnet
        self.base_url = "https://cdn-ind.testnet.deltaex.org" if testnet else "https://api.india.delta.exchange"
        self._session = None
    
    async def _get_session(self):
        if self._session is None:
            self._session = aiohttp.ClientSession()
        return self._session
    
    async def close(self):
        if self._session:
            await self._session.close()
    
    async def _request(self, method: str, path: str, params: Dict = None, data: Dict = None) -> Dict:
        """Make authenticated REST request"""
        session = await self._get_session()
        
        url = f"{self.base_url}{path}"
        body = json.dumps(data) if data else ""
        headers = self.auth.get_headers(method, path, body)
        
        if method == "GET":
            async with session.get(url, headers=headers, params=params) as resp:
                return await resp.json()
        else:
            async with session.request(method, url, headers=headers, json=data) as resp:
                return await resp.json()
    
    # ==================== MARKET DATA ====================
    
    async def get_products(self) -> List[Dict]:
        """Get all available products"""
        return await self._request("GET", "/v2/products")
    
    async def get_ticker(self, symbol: str) -> Dict:
        """Get 24hr ticker for symbol"""
        return await self._request("GET", f"/v2/tickers/{symbol}")
    
    async def get_orderbook(self, symbol: str, depth: int = 100) -> Dict:
        """Get orderbook for symbol"""
        return await self._request("GET", f"/v2/l2orderbook/{symbol}", params={"depth": depth})
    
    async def get_trades(self, symbol: str, limit: int = 100) -> List[Dict]:
        """Get recent trades"""
        return await self._request("GET", f"/v2/trades/{symbol}", params={"limit": limit})
    
    async def get_candles(self, symbol: str, resolution: str = "1m", 
                          start: int = None, end: int = None) -> List[Dict]:
        """Get historical candles"""
        params = {"resolution": resolution}
        if start: params["start"] = start
        if end: params["end"] = end
        return await self._request("GET", f"/v2/history/candles/{symbol}", params=params)
    
    async def get_liquidations(self, symbol: str = None, limit: int = 100) -> List[Dict]:
        """Get recent liquidations"""
        params = {"limit": limit}
        if symbol:
            params["symbol"] = symbol
        return await self._request("GET", "/v2/liquidations", params=params)
    
    async def get_funding_rates(self, symbol: str = None) -> List[Dict]:
        """Get funding rates"""
        params = {}
        if symbol:
            params["symbol"] = symbol
        return await self._request("GET", "/v2/funding_rates", params=params)
    
    # ==================== ACCOUNT / POSITIONS ====================
    
    async def get_balances(self) -> List[Dict]:
        """Get wallet balances"""
        return await self._request("GET", "/v2/wallet/balances")
    
    async def get_positions(self) -> List[DeltaPosition]:
        """Get open positions"""
        data = await self._request("GET", "/v2/positions")
        return [DeltaPosition(**p) for p in data]
    
    async def get_orders(self, symbol: str = None, status: str = "open") -> List[Dict]:
        """Get orders"""
        params = {"status": status}
        if symbol:
            params["symbol"] = symbol
        return await self._request("GET", "/v2/orders", params=params)
    
    async def get_order(self, order_id: str) -> Dict:
        """Get order details"""
        return await self._request("GET", f"/v2/orders/{order_id}")
    
    # ==================== ORDER MANAGEMENT ====================
    
    async def place_order(self, order: DeltaOrder) -> Dict:
        """Place a new order"""
        data = {
            "symbol": order.symbol,
            "side": order.side.value,
            "order_type": order.order_type.value,
            "size": order.quantity,
            "time_in_force": order.time_in_force,
            "reduce_only": order.reduce_only,
            "post_only": order.post_only,
        }
        if order.price:
            data["limit_price"] = str(order.price)
        if order.stop_price:
            data["stop_price"] = str(order.stop_price)
        if order.client_order_id:
            data["client_order_id"] = order.client_order_id
        
        return await self._request("POST", "/v2/orders", data=data)
    
    async def cancel_order(self, order_id: str) -> Dict:
        """Cancel an order"""
        return await self._request("DELETE", f"/v2/orders/{order_id}")
    
    async def cancel_all_orders(self, symbol: str = None) -> Dict:
        """Cancel all orders"""
        params = {}
        if symbol:
            params["symbol"] = symbol
        return await self._request("DELETE", "/v2/orders", params=params)
    
    async def amend_order(self, order_id: str, size: float = None, price: float = None) -> Dict:
        """Amend an existing order"""
        data = {}
        if size is not None:
            data["size"] = size
        if price is not None:
            data["limit_price"] = str(price)
        return await self._request("PUT", f"/v2/orders/{order_id}", data=data)
    
    # ==================== POSITION MANAGEMENT ====================
    
    async def set_leverage(self, symbol: str, leverage: int) -> Dict:
        """Set leverage for symbol"""
        return await self._request("POST", f"/v2/products/{symbol}/leverage", 
                                   data={"leverage": leverage})
    
    async def set_risk_limit(self, symbol: str, risk_limit: float) -> Dict:
        """Set risk limit for symbol"""
        return await self._request("POST", f"/v2/products/{symbol}/risk_limit",
                                   data={"risk_limit": risk_limit})
    
    # ==================== TRADING HISTORY ====================
    
    async def get_fills(self, symbol: str = None, limit: int = 100) -> List[Dict]:
        """Get recent fills"""
        params = {"limit": limit}
        if symbol:
            params["symbol"] = symbol
        return await self._request("GET", "/v2/fills", params=params)
    
    async def get_order_history(self, symbol: str = None, limit: int = 100) -> List[Dict]:
        """Get order history"""
        params = {"limit": limit}
        if symbol:
            params["symbol"] = symbol
        return await self._request("GET", "/v2/orders/history", params=params)


# =============================================================================
# Unified Delta Manager
# =============================================================================

class DeltaManager:
    """Unified Delta Exchange manager combining WebSocket and REST"""
    
    def __init__(self, api_key: str, api_secret: str, testnet: bool = True):
        self.api_key = api_key
        self.api_secret = api_secret
        self.testnet = testnet
        
        self.ws_feed: Optional[DeltaWebSocketFeed] = None
        self.rest_client: Optional[DeltaRESTClient] = None
        self._running = False
    
    async def initialize(self):
        """Initialize both WebSocket and REST clients"""
        self.rest_client = DeltaRESTClient(self.api_key, self.api_secret, self.testnet)
        await self.rest_client._get_session()  # Initialize session
        
        # Verify connection
        products = await self.rest_client.get_products()
        print(f"✅ Delta Exchange {'Testnet' if self.testnet else 'Live'} connected")
        print(f"   Available products: {len(products)}")
    
    def create_ws_feed(self, 
                       symbols: List[str],
                       channels: List[DeltaChannel] = None,
                       on_event: Optional[Callable] = None) -> DeltaWebSocketFeed:
        """Create WebSocket feed"""
        self.ws_feed = DeltaWebSocketFeed(
            api_key=self.api_key,
            api_secret=self.api_secret,
            symbols=symbols,
            channels=channels,
            testnet=self.testnet,
            on_event=on_event
        )
        return self.ws_feed
    
    async def start_ws(self, symbols: List[str], channels: List[DeltaChannel] = None,
                       on_event: Optional[Callable] = None):
        """Start WebSocket feed"""
        if not self.ws_feed:
            self.ws_feed = self.create_ws_feed(symbols, channels, on_event)
        await self.ws_feed.start()
    
    async def stop(self):
        """Stop all connections"""
        self._running = False
        if self.ws_feed:
            await self.ws_feed.stop()
        if self.rest_client:
            await self.rest_client.close()
    
    async def get_positions(self) -> List[DeltaPosition]:
        """Get all open positions"""
        return await self.rest_client.get_positions()
    
    async def get_balances(self) -> List[Dict]:
        """Get wallet balances"""
        return await self.rest_client.get_balances()
    
    async def place_order(self, order: DeltaOrder) -> Dict:
        """Place order via REST"""
        return await self.rest_client.place_order(order)
    
    async def cancel_order(self, order_id: str) -> Dict:
        """Cancel order"""
        return await self.rest_client.cancel_order(order_id)
    
    async def get_ticker(self, symbol: str) -> Dict:
        """Get ticker via REST"""
        return await self.rest_client.get_ticker(symbol)
    
    async def get_orderbook(self, symbol: str, depth: int = 20) -> Dict:
        """Get orderbook via REST"""
        return await self.rest_client.get_orderbook(symbol, depth)


# =============================================================================
# Delta Trading Bot Example
# =============================================================================

class DeltaTradingBot:
    """Example trading bot for Delta Exchange"""
    
    def __init__(self, manager: DeltaManager):
        self.manager = manager
        self.positions: Dict[str, DeltaPosition] = {}
        self.risk_params = {
            "max_position_usd": 5000,
            "max_leverage": 10,
            "stop_loss_pct": 0.02,
            "take_profit_pct": 0.04,
        }
    
    async def on_market_data(self, event: Dict):
        """Process market data events"""
        event_type = event.get("event_type", "")
        symbol = event.get("symbol", "")
        
        if event_type == "liquidation":
            await self._handle_liquidation(event)
        elif event_type == "depth":
            await self._update_orderbook(symbol, event["data"])
        elif event_type == "trade":
            await self._process_trade(symbol, event["data"])
    
    async def _handle_liquidation(self, event: Dict):
        """Handle liquidation cascade detection"""
        symbol = event["symbol"]
        data = event["data"]
        
        # Track liquidation clusters
        # Implementation would track cascade intensity
        pass
    
    async def _update_orderbook(self, symbol: str, data: Dict):
        """Update internal orderbook"""
        pass
    
    async def _process_trade(self, symbol: str, data: Dict):
        """Process trade for signal generation"""
        pass
    
    async def run_strategy(self):
        """Main strategy loop"""
        # Example: Mean reversion on funding rate
        positions = await self.manager.get_positions()
        for pos in positions:
            if pos.size != 0:
                # Check stop loss / take profit
                pass


# =============================================================================
# Example Usage
# =============================================================================

async def main():
    """Example Delta Exchange integration"""
    
    # Configuration
    API_KEY = os.getenv("DELTA_API_KEY", "")
    API_SECRET = os.getenv("DELTA_API_SECRET", "")
    
    if not API_KEY or not API_SECRET:
        print("Set DELTA_API_KEY and DELTA_API_SECRET environment variables")
        return
    
    # Create manager
    manager = DeltaManager(API_KEY, API_SECRET, testnet=True)
    await manager.initialize()
    
    # Define event handler
    async def on_market_data(event: Dict):
        event_type = event.get("event_type", "")
        symbol = event.get("symbol", "")
        
        if event_type == "liquidation":
            data = event["data"]
            print(f"🔥 LIQUIDATION: {symbol} {data['side']} {data['quantity']} @ {data['price']}")
        elif event_type == "depth":
            # Process orderbook
            pass
        elif event_type == "trade":
            pass
    
    # Create WebSocket feed
    symbols = ["BTCUSDT", "ETHUSDT", "SOLUSDT"]
    channels = [
        DeltaChannel.ORDERBOOK,
        DeltaChannel.TRADES,
        DeltaChannel.TICKER,
        DeltaChannel.LIQUIDATIONS,
        DeltaChannel.FUNDING_RATE,
    ]
    
    ws_feed = manager.create_ws_feed(symbols, channels, on_market_data)
    
    # Start feed
    await ws_feed.start()
    
    # Run for 10 minutes
    try:
        await asyncio.sleep(600)
    except KeyboardInterrupt:
        pass
    finally:
        await ws_feed.stop()
        await manager.stop()


if __name__ == "__main__":
    asyncio.run(main())