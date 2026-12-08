"""
Binance Futures WebSocket client for liquidation and order book data.
Subscribes to:
- !forceOrder@arr: All forced liquidation orders (aggregate stream)
- <symbol>@depth20@100ms: Top 20 order book levels @ 100ms updates
- <symbol>@aggTrade: Aggregated trades for price reference
"""
from __future__ import annotations

import asyncio
import json
import math
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import Enum
from typing import Any
from urllib.parse import urlencode

import aiohttp
import websockets
from loguru import logger

from src.config import get_settings


class StreamType(Enum):
    LIQUIDATION = "forceOrder"
    DEPTH = "depth"
    AGG_TRADE = "aggTrade"


@dataclass
class LiquidationEvent:
    """Normalized liquidation event from Binance !forceOrder@arr stream."""
    symbol: str
    side: str  # "BUY" = long liquidated (sell pressure), "SELL" = short liquidated (buy pressure)
    price: float
    quantity: float
    timestamp_exchange: int  # Exchange timestamp in milliseconds
    timestamp_local: int = field(default_factory=lambda: time.perf_counter_ns())
    order_type: str = "LIMIT"
    time_in_force: str = "GTC"

    @property
    def is_long_liquidation(self) -> bool:
        """True if a long position was liquidated (sell side = downward pressure)."""
        return self.side == "BUY"

    @property
    def is_short_liquidation(self) -> bool:
        """True if a short position was liquidated (buy side = upward pressure)."""
        return self.side == "SELL"

    @property
    def notional_usdt(self) -> float:
        return self.price * self.quantity

    @property
    def size_weight(self) -> float:
        """Size weight for Hawkes excitation (log1p normalized notional)."""
        # Use log1p normalization: w = log1p(notional_usd / W_REF)
        # This keeps the running mean around 1 for typical liquidation sizes
        from src.config import get_settings
        w_ref = get_settings().hawkes_w_ref
        return math.log1p(self.notional_usdt / w_ref)


@dataclass
class DepthEvent:
    """Normalized order book depth update."""
    symbol: str
    bids: list[list[float]]  # [[price, qty], ...] top 20
    asks: list[list[float]]  # [[price, qty], ...] top 20
    timestamp_exchange: int
    timestamp_local: int = field(default_factory=lambda: time.perf_counter_ns())
    last_update_id: int = 0


@dataclass
class AggTradeEvent:
    """Normalized aggregated trade."""
    symbol: str
    price: float
    quantity: float
    timestamp_exchange: int
    timestamp_local: int = field(default_factory=lambda: time.perf_counter_ns())
    is_buyer_maker: bool = False


class BinanceWSClient:
    """
    Async WebSocket client for Binance Futures combined streams.
    Handles reconnection, heartbeat, and message normalization.
    """

    def __init__(
        self,
        symbols: list[str],
        ws_base_url: str,
        on_liquidation: Callable[[LiquidationEvent], Any] | None = None,
        on_depth: Callable[[DepthEvent], Any] | None = None,
        on_agg_trade: Callable[[AggTradeEvent], Any] | None = None,
    ):
        self.symbols = [s.lower() for s in symbols]
        self.ws_base_url = ws_base_url
        self.on_liquidation = on_liquidation
        self.on_depth = on_depth
        self.on_agg_trade = on_agg_trade

        self._ws: websockets.WebSocketClientProtocol | None = None
        self._running = False
        self._reconnect_delay = 1.0
        self._max_reconnect_delay = 60.0
        self._last_pong = time.monotonic()
        self._heartbeat_interval = get_settings().ws_heartbeat_interval
        self._listen_key: str | None = None
        self._session: aiohttp.ClientSession | None = None

        # Stream names for combined stream
        self._streams = self._build_stream_names()

    def _build_stream_names(self) -> list[str]:
        """Build list of stream names for combined subscription."""
        streams = ["!forceOrder@arr"]  # Global liquidation stream
        for symbol in self.symbols:
            streams.append(f"{symbol}@depth20@100ms")
            streams.append(f"{symbol}@aggTrade")
        return streams

    async def start(self) -> None:
        """Start the WebSocket connection and message loop."""
        self._running = True
        self._session = aiohttp.ClientSession()

        while self._running:
            try:
                await self._connect_and_listen()
            except asyncio.CancelledError:
                raise
            except Exception as e:  # noqa: BLE001
                logger.error(f"WebSocket error: {e}. Reconnecting in {self._reconnect_delay:.1f}s...")
                await asyncio.sleep(self._reconnect_delay)
                self._reconnect_delay = min(self._reconnect_delay * 2, self._max_reconnect_delay)

    async def _connect_and_listen(self) -> None:
        """Establish WebSocket connection and listen for messages."""
        stream_param = "/".join(self._streams)
        url = f"{self.ws_base_url}/stream?{urlencode({'streams': stream_param})}"

        logger.info(f"Connecting to Binance WS: {url}")

        async with websockets.connect(
            url,
            ping_interval=20,
            ping_timeout=10,
            close_timeout=5,
            max_size=2**20,  # 1MB max message
        ) as ws:
            self._ws = ws
            self._reconnect_delay = 1.0  # Reset on successful connection
            self._last_pong = time.monotonic()

            logger.info("WebSocket connected, subscribed to streams")

            async for message in ws:
                if not self._running:
                    break
                await self._handle_message(message)

    async def _handle_message(self, raw_message: str) -> None:
        """Parse and route incoming WebSocket messages."""
        try:
            data = json.loads(raw_message)
        except json.JSONDecodeError as e:
            logger.warning(f"Failed to parse WS message: {e}")
            return

        # Combined stream format: {"stream": "xxx", "data": {...}}
        stream = data.get("stream", "")
        payload = data.get("data", {})

        if not stream or not payload:
            return

        local_ts = time.perf_counter_ns()

        try:
            if "forceOrder" in stream:
                await self._handle_liquidation(payload, local_ts)
            elif "depth" in stream:
                await self._handle_depth(stream, payload, local_ts)
            elif "aggTrade" in stream:
                await self._handle_agg_trade(stream, payload, local_ts)
        except Exception as e:  # noqa: BLE001
            logger.error(f"Error handling {stream}: {e}")

    async def _handle_liquidation(self, payload: dict, local_ts: int) -> None:
        """Process liquidation event from !forceOrder@arr."""
        try:
            order_data = payload.get("o", {})
            event = LiquidationEvent(
                symbol=order_data.get("s", ""),
                side=order_data.get("S", ""),  # BUY/SELL
                price=float(order_data.get("p", 0)),
                quantity=float(order_data.get("q", 0)),
                timestamp_exchange=order_data.get("T", 0),
                timestamp_local=local_ts,
                order_type=order_data.get("o", "LIMIT"),
                time_in_force=order_data.get("f", "GTC"),
            )
            if self.on_liquidation:
                await self._safe_callback(self.on_liquidation, event)
        except (KeyError, ValueError) as e:
            logger.warning(f"Invalid liquidation data: {e}")

    async def _handle_depth(self, stream: str, payload: dict, local_ts: int) -> None:
        """Process order book depth update."""
        try:
            symbol = stream.split("@")[0].upper()
            event = DepthEvent(
                symbol=symbol,
                bids=[[float(p), float(q)] for p, q in payload.get("b", [])],
                asks=[[float(p), float(q)] for p, q in payload.get("a", [])],
                timestamp_exchange=payload.get("E", 0),
                timestamp_local=local_ts,
                last_update_id=payload.get("u", 0),
            )
            if self.on_depth:
                await self._safe_callback(self.on_depth, event)
        except (KeyError, ValueError, IndexError) as e:
            logger.warning(f"Invalid depth data: {e}")

    async def _handle_agg_trade(self, stream: str, payload: dict, local_ts: int) -> None:
        """Process aggregated trade."""
        try:
            symbol = stream.split("@")[0].upper()
            event = AggTradeEvent(
                symbol=symbol,
                price=float(payload.get("p", 0)),
                quantity=float(payload.get("q", 0)),
                timestamp_exchange=payload.get("T", 0),
                timestamp_local=local_ts,
                is_buyer_maker=payload.get("m", False),
            )
            if self.on_agg_trade:
                await self._safe_callback(self.on_agg_trade, event)
        except (KeyError, ValueError) as e:
            logger.warning(f"Invalid aggTrade data: {e}")

    async def _safe_callback(self, callback: Callable, *args) -> None:
        """Safely execute callback, handling both sync and async functions."""
        try:
            if asyncio.iscoroutinefunction(callback):
                await callback(*args)
            else:
                callback(*args)
        except Exception as e:  # noqa: BLE001
            logger.error(f"Callback error: {e}")

    async def stop(self) -> None:
        """Stop the WebSocket client gracefully."""
        self._running = False
        if self._ws:
            await self._ws.close()
        if self._session:
            await self._session.close()
        logger.info("WebSocket client stopped")


async def create_binance_ws_client(
    symbols: list[str],
    ws_base_url: str,
    on_liquidation: Callable[[LiquidationEvent], Any] | None = None,
    on_depth: Callable[[DepthEvent], Any] | None = None,
    on_agg_trade: Callable[[AggTradeEvent], Any] | None = None,
) -> BinanceWSClient:
    """Factory function to create and start a Binance WS client."""
    client = BinanceWSClient(
        symbols=symbols,
        ws_base_url=ws_base_url,
        on_liquidation=on_liquidation,
        on_depth=on_depth,
        on_agg_trade=on_agg_trade,
    )
    return client