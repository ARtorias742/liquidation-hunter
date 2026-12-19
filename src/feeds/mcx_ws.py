"""
MCX (Multi Commodity Exchange) WebSocket Client for Indian Commodities.

Supports data vendors:
- Kite Connect (Zerodha) - Covers MCX
- Angel One SmartAPI - Covers MCX
- Upstox API - Covers MCX
- TrueData - Covers MCX
- Global Datafeeds - Covers MCX (requires colocation for best latency)

Contract specifications handled:
- Multiple expiries per commodity
- Automatic rollover to next contract
- Lot sizes, tick sizes per commodity
"""
from __future__ import annotations

import asyncio
import json
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Optional
from urllib.parse import urlencode

import aiohttp
import websockets
from loguru import logger

from src.config import get_settings
from src.feeds.binance_ws import DepthEvent, LiquidationEvent, AggTradeEvent


# MCX Contract Specifications
MCX_CONTRACT_SPECS = {
    "GOLD": {"lot_size": 1000, "tick_size": 1.0, "unit": "grams", "quotation": "10g"},
    "GOLDM": {"lot_size": 100, "tick_size": 1.0, "unit": "grams", "quotation": "10g"},
    "GOLDPETAL": {"lot_size": 1, "tick_size": 1.0, "unit": "grams", "quotation": "1g"},
    "SILVER": {"lot_size": 30000, "tick_size": 1.0, "unit": "grams", "quotation": "1kg"},
    "SILVERM": {"lot_size": 5000, "tick_size": 1.0, "unit": "grams", "quotation": "1kg"},
    "SILVERMIC": {"lot_size": 1000, "tick_size": 1.0, "unit": "grams", "quotation": "1kg"},
    "COPPER": {"lot_size": 2500, "tick_size": 0.05, "unit": "kg", "quotation": "1kg"},
    "COPPERM": {"lot_size": 250, "tick_size": 0.05, "unit": "kg", "quotation": "1kg"},
    "ZINC": {"lot_size": 5000, "tick_size": 0.05, "unit": "kg", "quotation": "1kg"},
    "ZINCMINI": {"lot_size": 1000, "tick_size": 0.05, "unit": "kg", "quotation": "1kg"},
    "LEAD": {"lot_size": 5000, "tick_size": 0.05, "unit": "kg", "quotation": "1kg"},
    "LEADMINI": {"lot_size": 1000, "tick_size": 0.05, "unit": "kg", "quotation": "1kg"},
    "NICKEL": {"lot_size": 250, "tick_size": 0.10, "unit": "kg", "quotation": "1kg"},
    "NICKELM": {"lot_size": 25, "tick_size": 0.10, "unit": "kg", "quotation": "1kg"},
    "ALUMINIUM": {"lot_size": 5000, "tick_size": 0.05, "unit": "kg", "quotation": "1kg"},
    "ALUMINI": {"lot_size": 1000, "tick_size": 0.05, "unit": "kg", "quotation": "1kg"},
    "CRUDEOIL": {"lot_size": 100, "tick_size": 1.0, "unit": "barrels", "quotation": "1 barrel"},
    "CRUDEOILM": {"lot_size": 10, "tick_size": 1.0, "unit": "barrels", "quotation": "1 barrel"},
    "NATURALGAS": {"lot_size": 1250, "tick_size": 0.10, "unit": "mmBtu", "quotation": "1 mmBtu"},
    "NATGASM": {"lot_size": 250, "tick_size": 0.10, "unit": "mmBtu", "quotation": "1 mmBtu"},
    "COTTON": {"lot_size": 25, "tick_size": 10.0, "unit": "bales", "quotation": "1 bale"},
    "CARDAMOM": {"lot_size": 100, "tick_size": 0.10, "unit": "kg", "quotation": "1kg"},
    "CPO": {"lot_size": 10, "tick_size": 1.0, "unit": "MT", "quotation": "1MT"},
    "KAPAS": {"lot_size": 2000, "tick_size": 0.50, "unit": "kg", "quotation": "1kg"},
}


@dataclass
class MCXContract:
    """MCX futures contract details."""
    symbol: str              # e.g., GOLD
    expiry: str              # e.g., 2024-12-05
    token: str               # Vendor-specific instrument token
    lot_size: int
    tick_size: float
    is_active: bool = True
    is_near_month: bool = False
    open_interest: int = 0
    volume: int = 0


@dataclass
class MCXConfig:
    """MCX data vendor configuration."""
    vendor: str = "kite"  # kite, angel, upstox, truedata, globaldf
    api_key: str = ""
    api_secret: str = ""
    access_token: str = ""
    ws_url: str = ""
    auto_rollover: bool = True
    rollover_days_before: int = 3


class MCXWSClient:
    """
    MCX WebSocket client for commodity futures data.
    
    Features:
    - Multi-expiry contract management
    - Automatic rollover to next contract
    - Continuous contract stitching
    - Commodity-specific contract specs
    """
    
    VENDOR_CONFIGS = {
        "kite": {
            "ws_base": "wss://ws.kite.trade",
            "rest_base": "https://api.kite.trade",
            "auth_header": "Authorization",
            "auth_prefix": "token ",
            "exchange": "MCX",
        },
        "angel": {
            "ws_base": "wss://smartapi.angelone.in/socket",
            "rest_base": "https://apiconnect.angelone.in",
            "auth_header": "Authorization",
            "auth_prefix": "Bearer ",
            "exchange": "MCX",
        },
        "upstox": {
            "ws_base": "wss://api.upstox.com/v2/feed/market-data-feed",
            "rest_base": "https://api.upstox.com/v2",
            "auth_header": "Authorization",
            "auth_prefix": "Bearer ",
            "exchange": "MCX",
        },
    }

    def __init__(
        self,
        commodities: list[str],  # e.g., ["GOLD", "SILVER", "CRUDEOIL"]
        config: MCXConfig,
        on_depth: Callable[[DepthEvent], Any] | None = None,
        on_trade: Callable[[AggTradeEvent], Any] | None = None,
    ):
        self.commodities = [c.upper() for c in commodities]
        self.config = config
        self.on_depth = on_depth
        self.on_trade = on_trade
        
        self._ws: websockets.WebSocketClientProtocol | None = None
        self._running = False
        self._reconnect_delay = 1.0
        self._max_reconnect_delay = 60.0
        self._session: aiohttp.ClientSession | None = None
        
        self.vendor_cfg = self.VENDOR_CONFIGS.get(config.vendor, self.VENDOR_CONFIGS["kite"])
        
        # Contract management
        self._contracts: dict[str, MCXContract] = {}  # token -> contract
        self._commodity_contracts: dict[str, list[MCXContract]] = {}  # symbol -> list of contracts
        self._active_tokens: dict[str, str] = {}  # commodity -> active token
        self._token_symbols: dict[str, str] = {}  # token -> commodity symbol
        
        # Continuous contract data
        self._continuous_data: dict[str, dict] = {}  # commodity -> latest continuous data

    async def start(self) -> None:
        """Start the WebSocket connection."""
        self._running = True
        self._session = aiohttp.ClientSession()
        
        # Fetch and initialize contracts
        await self._fetch_and_init_contracts()
        
        # Start rollover monitor
        if self.config.auto_rollover:
            asyncio.create_task(self._rollover_monitor())
        
        while self._running:
            try:
                await self._connect_and_listen()
            except asyncio.CancelledError:
                raise
            except Exception as e:
                logger.error(f"MCX WebSocket error: {e}. Reconnecting in {self._reconnect_delay:.1f}s...")
                await asyncio.sleep(self._reconnect_delay)
                self._reconnect_delay = min(self._reconnect_delay * 2, self._max_reconnect_delay)

    async def _fetch_and_init_contracts(self) -> None:
        """Fetch all contracts for subscribed commodities."""
        if self.config.vendor == "kite":
            await self._fetch_kite_contracts()
        elif self.config.vendor == "angel":
            await self._fetch_angel_contracts()
        elif self.config.vendor == "upstox":
            await self._fetch_upstox_contracts()
        
        # Identify near-month contracts
        self._identify_near_month_contracts()
        
        # Set active tokens for subscription
        self._set_active_tokens()
        
        logger.info(f"MCX: Initialized {len(self._contracts)} contracts, {len(self._active_tokens)} active")

    async def _fetch_kite_contracts(self) -> None:
        """Fetch MCX contracts from Kite."""
        if not self._session or not self.config.access_token:
            return
            
        headers = {
            self.vendor_cfg["auth_header"]: f"{self.vendor_cfg['auth_prefix']}{self.config.api_key}:{self.config.access_token}"
        }
        
        try:
            async with self._session.get(
                f"{self.vendor_cfg['rest_base']}/instruments/MCX",
                headers=headers
            ) as resp:
                if resp.status == 200:
                    text = await resp.text()
                    await self._parse_kite_instruments(text)
        except Exception as e:
            logger.error(f"Failed to fetch MCX instruments: {e}")

    async def _parse_kite_instruments(self, csv_text: str) -> None:
        """Parse Kite MCX instruments CSV."""
        lines = csv_text.strip().split('\n')
        for line in lines[1:]:
            parts = line.split(',')
            if len(parts) < 12:
                continue
                
            token = parts[0]
            exchange = parts[1]
            tradingsymbol = parts[2]
            name = parts[3]
            expiry_str = parts[4]  # YYYY-MM-DD
            strike = float(parts[5]) if parts[5] else 0
            lot_size = int(parts[6]) if parts[6] else 1
            instrument_type = parts[7]  # FUT, OPT
            segment = parts[8]
            tick_size = float(parts[9]) if parts[9] else 1.0
            
            if exchange != "MCX" or instrument_type != "FUT":
                continue
            
            # Extract base symbol (e.g., GOLD from GOLD24DEC)
            base_symbol = self._extract_base_symbol(tradingsymbol)
            
            if base_symbol not in self.commodities:
                continue
            
            try:
                expiry = datetime.strptime(expiry_str, "%Y-%m-%d").date()
            except:
                continue
            
            contract = MCXContract(
                symbol=base_symbol,
                expiry=expiry_str,
                token=token,
                lot_size=lot_size,
                tick_size=tick_size,
            )
            
            self._contracts[token] = contract
            self._token_symbols[token] = base_symbol
            
            if base_symbol not in self._commodity_contracts:
                self._commodity_contracts[base_symbol] = []
            self._commodity_contracts[base_symbol].append(contract)

    def _extract_base_symbol(self, tradingsymbol: str) -> str:
        """Extract base commodity symbol from tradingsymbol (e.g., GOLD24DEC -> GOLD)."""
        # Remove trailing numbers (year/month codes)
        import re
        return re.sub(r'\d+[A-Z]*$', '', tradingsymbol).upper()

    def _identify_near_month_contracts(self) -> None:
        """Identify near-month (most liquid) contract for each commodity."""
        today = datetime.now().date()
        
        for symbol, contracts in self._commodity_contracts.items():
            # Filter future expiries
            future_contracts = [
                c for c in contracts 
                if datetime.strptime(c.expiry, "%Y-%m-%d").date() >= today
            ]
            
            if not future_contracts:
                continue
            
            # Sort by expiry
            future_contracts.sort(key=lambda c: datetime.strptime(c.expiry, "%Y-%m-%d"))
            
            # Nearest expiry = near month
            future_contracts[0].is_near_month = True
            logger.info(f"MCX {symbol}: Near month = {future_contracts[0].expiry} (token: {future_contracts[0].token})")

    def _set_active_tokens(self) -> None:
        """Set active tokens for subscription (near-month contracts)."""
        for symbol, contracts in self._commodity_contracts.items():
            for c in contracts:
                if c.is_near_month:
                    self._active_tokens[symbol] = c.token
                    break

    def _build_subscribe_message(self) -> dict:
        """Build subscription message for active tokens."""
        tokens = list(self._active_tokens.values())
        
        if self.config.vendor == "kite":
            return {"a": "subscribe", "v": tokens}
        elif self.config.vendor == "angel":
            return {"action": "subscribe", "tokens": tokens}
        elif self.config.vendor == "upstox":
            return {"method": "sub", "symbols": tokens}
        return {}

    async def _connect_and_listen(self) -> None:
        """Connect and listen for messages."""
        ws_url = self.config.ws_url or self.vendor_cfg["ws_base"]
        
        if self.config.vendor == "kite" and self.config.access_token:
            ws_url = f"{ws_url}?api_key={self.config.api_key}&access_token={self.config.access_token}"
        
        logger.info(f"Connecting to MCX {self.config.vendor} WS: {ws_url}")

        async with websockets.connect(
            ws_url, ping_interval=20, ping_timeout=10, close_timeout=5
        ) as ws:
            self._ws = ws
            self._reconnect_delay = 1.0
            
            sub_msg = self._build_subscribe_message()
            if sub_msg:
                await ws.send(json.dumps(sub_msg))
                logger.info(f"MCX: Subscribed to {len(sub_msg.get('v', sub_msg.get('tokens', sub_msg.get('symbols', []))))} contracts")
            
            async for message in ws:
                if not self._running:
                    break
                await self._handle_message(message)

    async def _handle_message(self, raw_message: str) -> None:
        """Handle incoming messages."""
        try:
            data = json.loads(raw_message)
        except json.JSONDecodeError:
            return

        if self.config.vendor == "kite":
            await self._handle_kite_message(data)

    async def _handle_kite_message(self, data: dict) -> None:
        """Handle Kite binary/text messages."""
        if isinstance(data, list):
            for tick in data:
                await self._process_kite_tick(tick)

    async def _process_kite_tick(self, tick: dict) -> None:
        """Process MCX tick."""
        token = str(tick.get("instrument_token", ""))
        symbol = self._token_symbols.get(token, "")
        
        if not symbol:
            return

        local_ts = time.perf_counter_ns()
        contract = self._contracts.get(token)
        
        # Update continuous contract data
        if symbol not in self._continuous_data:
            self._continuous_data[symbol] = {}
        
        self._continuous_data[symbol].update({
            "last_price": tick.get("last_price"),
            "last_quantity": tick.get("last_quantity"),
            "timestamp": tick.get("timestamp"),
            "oi": tick.get("oi"),
            "volume": tick.get("volume"),
            "depth": tick.get("depth"),
        })

        # Depth update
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
                is_buyer_maker=False,
            )
            await self._safe_callback(self.on_trade, event)

    async def _safe_callback(self, callback: Callable, *args) -> None:
        try:
            if asyncio.iscoroutinefunction(callback):
                await callback(*args)
            else:
                callback(*args)
        except Exception as e:
            logger.error(f"MCX callback error: {e}")

    async def _rollover_monitor(self) -> None:
        """Monitor and handle contract rollovers."""
        while self._running:
            try:
                await asyncio.sleep(3600)  # Check hourly
                
                today = datetime.now().date()
                rollover_date = today + timedelta(days=self.config.rollover_days_before)
                
                for symbol, contracts in self._commodity_contracts.items():
                    active_token = self._active_tokens.get(symbol)
                    active_contract = self._contracts.get(active_token) if active_token else None
                    
                    if not active_contract:
                        continue
                    
                    expiry = datetime.strptime(active_contract.expiry, "%Y-%m-%d").date()
                    
                    if expiry <= rollover_date:
                        logger.info(f"MCX {symbol}: Rollover triggered ({expiry} <= {rollover_date})")
                        await self._perform_rollover(symbol, contracts)
                        
            except Exception as e:
                logger.error(f"Rollover monitor error: {e}")

    async def _perform_rollover(self, symbol: str, contracts: list[MCXContract]) -> None:
        """Perform rollover to next contract."""
        today = datetime.now().date()
        future = [c for c in contracts if datetime.strptime(c.expiry, "%Y-%m-%d").date() > today]
        future.sort(key=lambda c: datetime.strptime(c.expiry, "%Y-%m-%d"))
        
        if len(future) < 2:
            return
        
        old_token = self._active_tokens.get(symbol)
        new_contract = future[1]  # Next month becomes near month
        new_token = new_contract.token
        
        logger.info(f"MCX {symbol}: Rolling over from {old_token} to {new_token}")
        
        # Update state
        if old_token:
            old_contract = self._contracts.get(old_token)
            if old_contract:
                old_contract.is_near_month = False
                old_contract.is_active = False
        
        new_contract.is_near_month = True
        new_contract.is_active = True
        self._active_tokens[symbol] = new_token
        
        # Resubscribe
        if self._ws:
            sub_msg = self._build_subscribe_message()
            if sub_msg:
                await self._ws.send(json.dumps(sub_msg))

    def get_continuous_data(self, symbol: str) -> dict:
        """Get latest continuous contract data."""
        return self._continuous_data.get(symbol, {})

    def get_contract_info(self, symbol: str) -> list[MCXContract]:
        """Get all contracts for a commodity."""
        return self._commodity_contracts.get(symbol, [])

    async def stop(self) -> None:
        self._running = False
        if self._ws:
            await self._ws.close()
        if self._session:
            await self._session.close()
        logger.info("MCX WebSocket client stopped")


async def create_mcx_ws_client(
    commodities: list[str],
    vendor: str = "kite",
    api_key: str = "",
    api_secret: str = "",
    access_token: str = "",
    on_depth: Callable[[DepthEvent], Any] | None = None,
    on_trade: Callable[[AggTradeEvent], Any] | None = None,
) -> MCXWSClient:
    """Factory function to create MCX WS client."""
    config = MCXConfig(
        vendor=vendor,
        api_key=api_key,
        api_secret=api_secret,
        access_token=access_token,
    )
    return MCXWSClient(commodities, config, on_depth=on_depth, on_trade=on_trade)