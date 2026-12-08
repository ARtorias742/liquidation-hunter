"""
Binance Futures Testnet REST Adapter.

Implements the same BrokerInterface as PaperBroker for live testnet trading.
Uses Binance Futures Testnet API: https://testnet.binancefuture.com
"""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import time
from dataclasses import dataclass
from typing import Any

import aiohttp
from loguru import logger

from src.config import get_settings
from src.execution.paper_broker import (
    BrokerInterface,
    BrokerState,
    Fill,
    Order,
    OrderSide,
    Position,
    PositionSide,
    SignalDirection,
    TradeSignal,
)
from src.feeds.binance_ws import DepthEvent


@dataclass
class BinanceConfig:
    """Binance API configuration."""
    api_key: str
    api_secret: str
    base_url: str = "https://testnet.binancefuture.com"
    recv_window: int = 5000


class BinanceTestnetBroker(BrokerInterface):
    """
    Binance Futures Testnet execution adapter.
    Implements BrokerInterface for pluggable execution.
    """

    def __init__(
        self,
        config: BinanceConfig,
        settings=None,
    ):
        self.config = config
        self.settings = settings or get_settings()
        self.session: aiohttp.ClientSession | None = None

        # State tracking (mirrors paper broker)
        self.equity = 100000.0  # Will be updated from account
        self.positions: dict[str, Position] = {}
        self.open_orders: list[Order] = []
        self.fills_history: list[Fill] = []
        self._latest_depth: dict[str, DepthEvent] = {}
        self._latest_mid_price: dict[str, float] = {}
        self.daily_start_equity = 100000.0
        self.total_fees = 0.0
        self.total_trades = 0

        # Rate limiting
        self._last_request_time = 0.0
        self._min_request_interval = 0.1  # 100ms between requests

    async def start(self) -> None:
        """Initialize HTTP session and verify connection."""
        self.session = aiohttp.ClientSession()
        await self._sync_account()
        await self._sync_positions()
        logger.info("Binance Testnet broker started")

    async def stop(self) -> None:
        """Close HTTP session."""
        if self.session:
            await self.session.close()
        logger.info("Binance Testnet broker stopped")

    # ---------------------------------------------------------------------
    # BrokerInterface Implementation
    # ---------------------------------------------------------------------

    async def execute_signal(self, signal: TradeSignal) -> Fill | None:
        """Execute a trade signal on Binance Testnet."""
        if signal.direction == SignalDirection.NONE:
            return None

        # Check position limits
        if signal.symbol in self.positions and self.positions[signal.symbol].is_open:
            logger.warning(f"Position already open for {signal.symbol}")
            return None

        if len(self.positions) >= self.settings.max_open_positions:
            logger.warning("Max open positions reached")
            return None

        # Determine order side
        side = "BUY" if signal.direction == SignalDirection.LONG else "SELL"

        # Get current price for quantity calculation
        mid_price = self.get_mid_price(signal.symbol)
        if not mid_price:
            logger.warning(f"No mid price for {signal.symbol}")
            return None

        # Calculate quantity from notional
        quantity = self._calculate_quantity(signal.symbol, signal.position_size_usdt, mid_price)
        if quantity <= 0:
            logger.warning(f"Invalid quantity for {signal.symbol}")
            return None

        # Place market order
        order_result = await self._place_order(
            symbol=signal.symbol,
            side=side,
            order_type="MARKET",
            quantity=quantity,
        )

        if not order_result:
            return None

        # Parse fill from order result
        fill = self._parse_fill(order_result, signal)
        if fill:
            self.fills_history.append(fill)
            self.total_fees += fill.fee
            self.total_trades += 1

            # Update position
            position_side = PositionSide.LONG if side == "BUY" else PositionSide.SHORT
            position = Position(
                symbol=signal.symbol,
                side=position_side,
                entry_price=fill.price,
                quantity=fill.quantity,
                entry_time_ns=fill.timestamp_ns,
                stop_loss=self._calculate_stop_loss(position_side, fill.price),
                take_profit=self._calculate_take_profit(position_side, fill.price),
            )
            self.positions[signal.symbol] = position

            # Update equity
            self.equity -= fill.fee
            await self._sync_account()

            logger.info(
                f"TESTNET FILL: {signal.symbol} {side} {fill.quantity:.6f} @ {fill.price:.2f} "
                f"(fee: {fill.fee:.4f})"
            )

        return fill

    def update_market_data(self, depth_event: DepthEvent) -> None:
        """Update latest order book."""
        self._latest_depth[depth_event.symbol] = depth_event
        if depth_event.bids and depth_event.asks:
            best_bid = depth_event.bids[0][0]
            best_ask = depth_event.asks[0][0]
            self._latest_mid_price[depth_event.symbol] = (best_bid + best_ask) / 2

    def get_mid_price(self, symbol: str) -> float | None:
        return self._latest_mid_price.get(symbol)

    def get_state(self) -> BrokerState:
        return BrokerState(
            equity=self.equity,
            positions=dict(self.positions),
            open_orders=list(self.open_orders),
            daily_pnl=self.equity - self.daily_start_equity,
            total_fees=self.total_fees,
            total_trades=self.total_trades,
        )

    def get_equity(self) -> float:
        total = self.equity
        for pos in self.positions.values():
            if pos.is_open:
                mid = self._latest_mid_price.get(pos.symbol)
                if mid:
                    pos.update_pnl(mid)
                    total += pos.unrealized_pnl
        return total

    def update_positions(self) -> list[tuple[str, str]]:
        """Check positions for stop-loss/take-profit (polling-based)."""
        closed = []
        for symbol, position in list(self.positions.items()):
            if not position.is_open:
                continue

            mid_price = self._latest_mid_price.get(symbol)
            if mid_price is None:
                continue

            position.update_pnl(mid_price)
            exit_reason = position.check_exit(mid_price)

            if exit_reason:
                # Place closing order
                asyncio.create_task(self._close_position(symbol, exit_reason))
                closed.append((symbol, exit_reason))

        return closed

    def reset_daily(self) -> None:
        self.daily_start_equity = self.get_equity()

    # ---------------------------------------------------------------------
    # Internal Methods
    # ---------------------------------------------------------------------

    async def _sync_account(self) -> None:
        """Sync account balance from Binance."""
        try:
            account = await self._signed_request("GET", "/fapi/v2/account")
            if account:
                # Find USDT balance
                for asset in account.get("assets", []):
                    if asset["asset"] == "USDT":
                        self.equity = float(asset["availableBalance"])
                        break
        except Exception as e:  # noqa: BLE001
            logger.error(f"Failed to sync account: {e}")

    async def _sync_positions(self) -> None:
        """Sync open positions from Binance."""
        try:
            positions = await self._signed_request("GET", "/fapi/v2/positionRisk")
            if positions:
                for pos in positions:
                    symbol = pos["symbol"]
                    amt = float(pos["positionAmt"])
                    if abs(amt) > 0:
                        side = PositionSide.LONG if amt > 0 else PositionSide.SHORT
                        entry_price = float(pos["entryPrice"])
                        self.positions[symbol] = Position(
                            symbol=symbol,
                            side=side,
                            entry_price=entry_price,
                            quantity=abs(amt),
                            entry_time_ns=time.perf_counter_ns(),
                            stop_loss=self._calculate_stop_loss(side, entry_price),
                            take_profit=self._calculate_take_profit(side, entry_price),
                        )
        except Exception as e:  # noqa: BLE001
            logger.error(f"Failed to sync positions: {e}")

    async def _close_position(self, symbol: str, reason: str) -> None:
        """Close a position by placing opposite market order."""
        position = self.positions.get(symbol)
        if not position or not position.is_open:
            return

        side = "SELL" if position.side == PositionSide.LONG else "BUY"
        result = await self._place_order(
            symbol=symbol,
            side=side,
            order_type="MARKET",
            quantity=position.quantity,
            reduce_only=True,
        )

        if result:
            fill = self._parse_fill(result)
            if fill:
                position.realized_pnl = fill.price * fill.quantity - position.entry_price * position.quantity
                if position.side == PositionSide.SHORT:
                    position.realized_pnl = -position.realized_pnl
                position.realized_pnl -= fill.fee
                position.is_open = False
                self.equity += position.realized_pnl
                logger.info(f"Position closed: {symbol} ({reason}), PnL: {position.realized_pnl:.2f}")

    def _calculate_quantity(self, symbol: str, notional_usdt: float, price: float) -> float:
        """Calculate order quantity from notional value."""
        # Get symbol precision info (simplified)
        # In production, fetch from exchangeInfo
        qty = notional_usdt / price
        # Round to appropriate precision (3 decimals for most USDT pairs)
        return round(qty, 3)

    def _calculate_stop_loss(self, side: PositionSide, entry_price: float) -> float:
        if side == PositionSide.LONG:
            return round(entry_price * 0.98, 2)
        return round(entry_price * 1.02, 2)

    def _calculate_take_profit(self, side: PositionSide, entry_price: float) -> float:
        if side == PositionSide.LONG:
            return round(entry_price * 1.03, 2)
        return round(entry_price * 0.97, 2)

    def _parse_fill(self, order_result: dict, signal: TradeSignal | None = None) -> Fill | None:
        """Parse fill from Binance order response."""
        try:
            # For MARKET orders, fills are in the response
            fills = order_result.get("fills", [])
            if not fills:
                # Fallback: use avgPrice from order
                avg_price = float(order_result.get("avgPrice", 0))
                executed_qty = float(order_result.get("executedQty", 0))
                if avg_price > 0 and executed_qty > 0:
                    fee = avg_price * executed_qty * self.settings.taker_fee_rate
                    return Fill(
                        symbol=order_result["symbol"],
                        side=OrderSide(order_result["side"]),
                        price=avg_price,
                        quantity=executed_qty,
                        fee=fee,
                        timestamp_ns=time.perf_counter_ns(),
                        order_id=str(order_result["orderId"]),
                        trade_id=str(order_result["orderId"]),
                    )
                return None

            # Use first fill (or aggregate)
            total_qty = 0.0
            total_cost = 0.0
            total_fee = 0.0
            for f in fills:
                qty = float(f["qty"])
                price = float(f["price"])
                fee = float(f["commission"])
                total_qty += qty
                total_cost += price * qty
                total_fee += fee

            avg_price = total_cost / total_qty if total_qty > 0 else 0

            return Fill(
                symbol=order_result["symbol"],
                side=OrderSide(order_result["side"]),
                price=avg_price,
                quantity=total_qty,
                fee=total_fee,
                timestamp_ns=time.perf_counter_ns(),
                order_id=str(order_result["orderId"]),
                trade_id=str(fills[0]["tradeId"]) if fills else str(order_result["orderId"]),
            )
        except Exception as e:  # noqa: BLE001
            logger.error(f"Failed to parse fill: {e}")
            return None

    # ---------------------------------------------------------------------
    # HTTP Request Helpers
    # ---------------------------------------------------------------------

    async def _request(
        self,
        method: str,
        endpoint: str,
        params: dict | None = None,
        signed: bool = False,
    ) -> Any:
        """Make HTTP request to Binance API."""
        if not self.session:
            raise RuntimeError("Session not initialized. Call start() first.")

        # Rate limiting
        now = time.monotonic()
        elapsed = now - self._last_request_time
        if elapsed < self._min_request_interval:
            await asyncio.sleep(self._min_request_interval - elapsed)

        url = f"{self.config.base_url}{endpoint}"
        headers = {"X-MBX-APIKEY": self.config.api_key}

        if params is None:
            params = {}

        if signed:
            params["timestamp"] = int(time.time() * 1000)
            params["recvWindow"] = self.config.recv_window
            query_string = "&".join(f"{k}={v}" for k, v in sorted(params.items()))
            signature = hmac.new(
                self.config.api_secret.encode(),
                query_string.encode(),
                hashlib.sha256,
            ).hexdigest()
            params["signature"] = signature

        self._last_request_time = time.monotonic()

        try:
            if method == "GET":
                async with self.session.get(url, params=params, headers=headers) as resp:
                    data = await resp.json()
                    if resp.status != 200:
                        logger.error(f"API error {resp.status}: {data}")
                        return None
                    return data
            elif method == "POST":
                async with self.session.post(url, data=params, headers=headers) as resp:
                    data = await resp.json()
                    if resp.status != 200:
                        logger.error(f"API error {resp.status}: {data}")
                        return None
                    return data
        except Exception as e:  # noqa: BLE001
            logger.error(f"Request failed: {e}")
            return None

    async def _signed_request(
        self,
        method: str,
        endpoint: str,
        params: dict | None = None,
    ) -> Any:
        return await self._request(method, endpoint, params, signed=True)

    async def _place_order(
        self,
        symbol: str,
        side: str,
        order_type: str,
        quantity: float,
        price: float | None = None,
        reduce_only: bool = False,
    ) -> dict | None:
        """Place an order on Binance Futures."""
        params = {
            "symbol": symbol,
            "side": side,
            "type": order_type,
            "quantity": quantity,
        }

        if order_type == "LIMIT" and price:
            params["price"] = price
            params["timeInForce"] = "GTC"

        if reduce_only:
            params["reduceOnly"] = "true"

        return await self._signed_request("POST", "/fapi/v1/order", params)

    async def get_open_orders(self, symbol: str | None = None) -> list[dict]:
        """Get open orders."""
        params = {}
        if symbol:
            params["symbol"] = symbol
        return await self._signed_request("GET", "/fapi/v1/openOrders", params) or []

    async def cancel_order(self, symbol: str, order_id: int) -> bool:
        """Cancel an order."""
        result = await self._signed_request("DELETE", "/fapi/v1/order", {
            "symbol": symbol,
            "orderId": order_id,
        })
        return result is not None


async def create_binance_testnet_broker(
    api_key: str,
    api_secret: str,
    settings=None,
) -> BinanceTestnetBroker:
    """Factory function to create and start a Binance Testnet broker."""
    config = BinanceConfig(api_key=api_key, api_secret=api_secret)
    broker = BinanceTestnetBroker(config, settings)
    await broker.start()
    return broker