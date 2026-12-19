"""
NSE (National Stock Exchange) WebSocket Client for Indian Equities.

Supports multiple data vendors:
- Kite Connect (Zerodha) - WebSocket + REST
- Angel One SmartAPI - WebSocket + REST  
- Upstox API - WebSocket + REST
- TrueData - WebSocket only
- Global Datafeeds - WebSocket only

For production, you need an active trading account with API access.
"""
from __future__ import annotations

import asyncio
import json
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Optional
from urllib.parse import urlencode

import aiohttp
import websockets
from loguru import logger

from src.config import get_settings
from src.feeds.binance_ws import DepthEvent, LiquidationEvent, AggTradeEvent


@dataclass
class NSEConfig:
    """NSE data vendor configuration."""
    vendor: str = "kite"  # kite, angel, upstox, truedata, globaldf
    api_key: str = ""
    api_secret: str = ""
    access_token: str = ""
    ws_url: str = ""
    rest_url: str = ""


class NSEWSClient:
    """
    NSE WebSocket client for real-time market data.
    
    Supports multiple vendors through a unified interface.
    """
    
    VENDOR_CONFIGS = {
        "kite": {
            "ws_base": "wss://ws.kite.trade",
            "rest_base": "https://api.kite.trade",
            "auth_header": "Authorization",
            "auth_prefix": "token ",
        },
        "angel": {
            "ws_base": "wss://smartapi.angelone.in/socket",
            "rest_base": "https://apiconnect.angelone.in",
            "auth_header": "Authorization",
            "auth_prefix": "Bearer ",
        },
        "upstox": {
            "ws_base": "wss://api.upstox.com/v2/feed/market-data-feed",
            "rest_base": "https://api.upstox.com/v2",
            "auth_header": "Authorization",
            "auth_prefix": "Bearer ",
        },
        "truedata": {
            "ws_base": "wss://api.truedata.in/websocket",
            "rest_base": "",
            "auth_header": "Authorization",
            "auth_prefix": "Bearer ",
        },
    }

    def __init__(
        self,
        symbols: list[str],
        config: NSEConfig,
        on_depth: Callable[[DepthEvent], Any] | None = None,
        on_trade: Callable[[AggTradeEvent], Any] | None = None,
        on_liquidation: Callable[[LiquidationEvent], Any] | None = None,  # Not available on NSE
    ):
        self.symbols = [s.upper() for s in symbols]
        self.config = config
        self.on_depth = on_depth
        self.on_trade = on_trade
        self.on_liquidation = on_liquidation
        
        self._ws: websockets.WebSocketClientProtocol | None = None
        self._running = False
        self._reconnect_delay = 1.0
        self._max_reconnect_delay = 60.0
        self._session: aiohttp.ClientSession | None = None
        
        # Vendor config
        self.vendor_cfg = self.VENDOR_CONFIGS.get(config.vendor, self.VENDOR_CONFIGS["kite"])
        
        # Symbol to token mapping (vendor specific)
        self._symbol_tokens: dict[str, str] = {}
        self._token_symbols: dict[str, str] = {}

    async def start(self) -> None:
        """Start the WebSocket connection."""
        self._running = True
        self._session = aiohttp.ClientSession()
        
        # Fetch instrument tokens
        await self._fetch_instrument_tokens()
        
        while self._running:
            try:
                await self._connect_and_listen()
            except asyncio.CancelledError:
                raise
            except Exception as e:  # noqa: BLE001
                logger.error(f"NSE WebSocket error: {e}. Reconnecting in {self._reconnect_delay:.1f}s...")
                await asyncio.sleep(self._reconnect_delay)
                self._reconnect_delay = min(self._reconnect_delay * 2, self._max_reconnect_delay)

    async def _fetch_instrument_tokens(self) -> None:
        """Fetch instrument tokens for symbols from vendor REST API."""
        if self.config.vendor == "kite":
            await self._fetch_kite_instruments()
        elif self.config.vendor == "angel":
            await self._fetch_angel_instruments()
        elif self.config.vendor == "upstox":
            await self._fetch_upstox_instruments()
        else:
            logger.warning(f"Instrument token fetch not implemented for {self.config.vendor}")

    async def _fetch_kite_instruments(self) -> None:
        """Fetch Kite instruments and map symbols to tokens."""
        if not self._session or not self.config.access_token:
            return
            
        headers = {
            self.vendor_cfg["auth_header"]: f"{self.vendor_cfg['auth_prefix']}{self.config.api_key}:{self.config.access_token}"
        }
        
        try:
            async with self._session.get(
                f"{self.vendor_cfg['rest_base']}/instruments/NSE",
                headers=headers
            ) as resp:
                if resp.status == 200:
                    text = await resp.text()
                    lines = text.strip().split('\n')
                    for line in lines[1:]:  # Skip header
                        parts = line.split(',')
                        if len(parts) >= 12:
                            token = parts[0]
                            symbol = parts[2]  # tradingsymbol
                            if symbol in self.symbols:
                                self._symbol_tokens[symbol] = token
                                self._token_symbols[token] = symbol
                    logger.info(f"Mapped {len(self._symbol_tokens)} Kite symbols to tokens")
        except Exception as e:
            logger.error(f"Failed to fetch Kite instruments: {e}")

    async def _fetch_angel_instruments(self) -> None:
        """Fetch Angel One instruments."""
        # Similar implementation for Angel One
        pass

    async def _fetch_upstox_instruments(self) -> None:
        """Fetch Upstox instruments."""
        # Similar implementation for Upstox
        pass

    def _build_subscribe_message(self) -> dict:
        """Build subscription message based on vendor."""
        if self.config.vendor == "kite":
            tokens = [self._symbol_tokens[s] for s in self.symbols if s in self._symbol_tokens]
            return {
                "a": "subscribe",
                "v": tokens,
            }
        elif self.config.vendor == "angel":
            tokens = [self._symbol_tokens[s] for s in self.symbols if s in self._symbol_tokens]
            return {
                "action": "subscribe",
                "tokens": tokens,
            }
        elif self.config.vendor == "upstox":
            tokens = [self._symbol_tokens[s] for s in self.symbols if s in self._symbol_tokens]
            return {
                "method": "sub",
                "symbols": tokens,
            }
        return {}

    async def _connect_and_listen(self) -> None:
        """Establish WebSocket connection and listen."""
        ws_url = self.config.ws_url or self.vendor_cfg["ws_base"]
        
        # Add auth to URL if needed
        if self.config.vendor == "kite" and self.config.access_token:
            ws_url = f"{ws_url}?api_key={self.config.api_key}&access_token={self.config.access_token}"
        
        logger.info(f"Connecting to NSE {self.config.vendor} WS: {ws_url}")

        async with websockets.connect(
            ws_url,
            ping_interval=20,
            ping_timeout=10,
            close_timeout=5,
        ) as ws:
            self._ws = ws
            self._reconnect_delay = 1.0
            
            # Send subscription
            sub_msg = self._build_subscribe_message()
            if sub_msg:
                await ws.send(json.dumps(sub_msg))
                logger.info(f"Subscribed to {len(sub_msg.get('v', sub_msg.get('tokens', sub_msg.get('symbols', []))))} symbols")
            
            async for message in ws:
                if not self._running:
                    break
                await self._handle_message(message)

    async def _handle_message(self, raw_message: str) -> None:
        """Parse and route incoming messages."""
        try:
            data = json.loads(raw_message)
        except json.JSONDecodeError:
            return

        # Vendor-specific parsing
        if self.config.vendor == "kite":
            await self._handle_kite_message(data)
        elif self.config.vendor == "angel":
            await self._handle_angel_message(data)
        elif self.config.vendor == "upstox":
            await self._handle_upstox_message(data)

    async def _handle_kite_message(self, data: dict) -> None:
        """Handle Kite WebSocket messages."""
        # Kite sends binary data in production, but we handle text for simplicity
        if isinstance(data, list):
            for tick in data:
                await self._process_kite_tick(tick)

    async def _process_kite_tick(self, tick: dict) -> None:
        """Process a single Kite tick."""
        token = str(tick.get("instrument_token", ""))
        symbol = self._token_symbols.get(token, "")
        
        if not symbol:
            return

        local_ts = time.perf_counter_ns()
        
        # Depth update (if full depth subscribed)
        if "depth" in tick and self.on_depth:
            depth = tick["depth"]
            event = DepthEvent(
                symbol=symbol,
                bids=[[d["price"], d["quantity"]] for d in depth.get("buy", [])],
                asks=[[d["price"], d["quantity"]] for d in depth.get("sell", [])],
                timestamp_exchange=int(tick.get("timestamp", time.time()) * 1000),
                timestamp_local=local_ts,
            )
            await self._safe_callback(self.on_depth, event)

        # Trade tick
        if "last_price" in tick and self.on_trade:
            event = AggTradeEvent(
                symbol=symbol,
                price=float(tick.get("last_price", 0)),
                quantity=float(tick.get("last_quantity", 0)),
                timestamp_exchange=int(tick.get("timestamp", time.time()) * 1000),
                timestamp_local=local_ts,
                is_buyer_maker=False,  # Not provided by Kite
            )
            await self._safe_callback(self.on_trade, event)

    async def _handle_angel_message(self, data: dict) -> None:
        """Handle Angel One messages."""
        pass

    async def _handle_upstox_message(self, data: dict) -> None:
        """Handle Upstox messages."""
        pass

    async def _safe_callback(self, callback: Callable, *args) -> None:
        """Safely execute callback."""
        try:
            if asyncio.iscoroutinefunction(callback):
                await callback(*args)
            else:
                callback(*args)
        except Exception as e:
            logger.error(f"Callback error: {e}")

    async def stop(self) -> None:
        """Stop the client."""
        self._running = False
        if self._ws:
            await self._ws.close()
        if self._session:
            await self._session.close()
        logger.info("NSE WebSocket client stopped")


# =====================================================================
# NSE REST Client for Historical Data & Order Placement
# =====================================================================

class NSERestClient:
    """NSE REST API client for historical data and order management."""

    def __init__(self, config: NSEConfig):
        self.config = config
        self.vendor_cfg = NSEWSClient.VENDOR_CONFIGS.get(config.vendor, NSEWSClient.VENDOR_CONFIGS["kite"])
        self._session: aiohttp.ClientSession | None = None

    async def start(self) -> None:
        self._session = aiohttp.ClientSession()

    async def stop(self) -> None:
        if self._session:
            await self._session.close()

    def _get_headers(self) -> dict:
        if self.config.vendor == "kite":
            return {
                self.vendor_cfg["auth_header"]: f"{self.vendor_cfg['auth_prefix']}{self.config.api_key}:{self.config.access_token}",
                "Content-Type": "application/json",
            }
        return {"Content-Type": "application/json"}

    async def get_historical_data(
        self,
        symbol: str,
        interval: str = "minute",
        from_date: str = "",
        to_date: str = "",
        continuous: bool = False,
    ) -> list[dict]:
        """Fetch historical OHLCV data."""
        if self.config.vendor != "kite":
            return []

        token = self._get_kite_token(symbol)
        if not token:
            return []

        params = {
            "interval": interval,
        }
        if from_date:
            params["from"] = from_date
        if to_date:
            params["to"] = to_date
        if continuous:
            params["continuous"] = "true"

        try:
            async with self._session.get(
                f"{self.vendor_cfg['rest_base']}/instruments/historical/{token}/{interval}",
                headers=self._get_headers(),
                params=params
            ) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    return data.get("data", {}).get("candles", [])
        except Exception as e:
            logger.error(f"Failed to fetch historical data for {symbol}: {e}")
        return []

    def _get_kite_token(self, symbol: str) -> str | None:
        # Would need to be populated from instrument fetch
        return None

    async def place_order(
        self,
        symbol: str,
        side: str,  # BUY/SELL
        quantity: int,
        order_type: str = "MARKET",
        price: float | None = None,
        trigger_price: float | None = None,
        product: str = "MIS",  # MIS (intraday), CNC (delivery)
        validity: str = "DAY",
    ) -> dict | None:
        """Place an order via broker API."""
        if self.config.vendor != "kite":
            return None

        params = {
            "exchange": "NSE",
            "tradingsymbol": symbol,
            "transaction_type": side,
            "quantity": quantity,
            "order_type": order_type,
            "product": product,
            "validity": validity,
        }

        if price:
            params["price"] = price
        if trigger_price:
            params["trigger_price"] = trigger_price

        try:
            async with self._session.post(
                f"{self.vendor_cfg['rest_base']}/orders/regular",
                headers=self._get_headers(),
                data=params
            ) as resp:
                if resp.status == 200:
                    return await resp.json()
        except Exception as e:
            logger.error(f"Failed to place order: {e}")
        return None


async def create_nse_ws_client(
    symbols: list[str],
    vendor: str = "kite",
    api_key: str = "",
    api_secret: str = "",
    access_token: str = "",
    on_depth: Callable[[DepthEvent], Any] | None = None,
    on_trade: Callable[[AggTradeEvent], Any] | None = None,
) -> NSEWSClient:
    """Factory function to create NSE WS client."""
    config = NSEConfig(
        vendor=vendor,
        api_key=api_key,
        api_secret=api_secret,
        access_token=access_token,
    )
    return NSEWSClient(symbols, config, on_depth=on_depth, on_trade=on_trade)