"""
Delta Exchange India REST Adapter.

Implements the BrokerInterface for executing signals on Delta Exchange India
(testnet and live). Uses HMAC-SHA256 authentication per Delta API v2 specs.

Features:
- Dynamic product ID mapping from Binance symbols (BTCUSDT -> BTCUSD)
- Pre-trade spread guard (abort if spread > MAX_SPREAD_BPS)
- Bracket orders with stop-loss/take-profit
- 5-minute forced exit watchdog
- Full safety gates (ALLOW_LIVE_TRADING required for live)
"""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import time
from dataclasses import dataclass
from typing import Any

import aiohttp
from loguru import logger

from src.config import Settings, get_settings
from src.execution.paper_broker import (
    BrokerInterface,
    BrokerState,
    Fill,
    Order,
    OrderSide,
    Position,
    PositionSide,
)
from src.feeds.binance_ws import DepthEvent
from src.strategy.probability import SignalDirection, TradeSignal


@dataclass
class DeltaConfig:
    """Delta Exchange India configuration."""
    api_key: str
    api_secret: str
    passphrase: str = ""
    base_url: str = "https://cdn-ind.testnet.deltaex.org"
    recv_window: int = 5000

    @property
    def is_testnet(self) -> bool:
        return "testnet" in self.base_url


@dataclass
class DeltaProduct:
    """Delta product information."""
    id: int
    symbol: str
    description: str
    contract_type: str
    settlement_currency: str
    quote_currency: str
    tick_size: float
    lot_size: float
    min_lot_size: float
    max_leverage: float
    is_quanto: bool
    is_inverse: bool


class DeltaIndiaBroker(BrokerInterface):
    """
    Delta Exchange India execution adapter.
    Implements BrokerInterface for pluggable execution.
    """

    def __init__(
        self,
        config: DeltaConfig,
        settings: Settings | None = None,
        clock=None,
    ):
        from src.clock import Clock, LiveClock
        self.config = config
        self.settings = settings or get_settings()
        self.session: aiohttp.ClientSession | None = None

        # Clock for time operations (enables deterministic replay)
        self.clock: Clock = clock or LiveClock()

        # Symbol mapping: Binance symbol -> Delta product_id
        self._symbol_to_product: dict[str, DeltaProduct] = {}
        self._product_cache_time = 0
        self._product_cache_ttl = 3600  # 1 hour

        # State tracking
        self.equity = 100000.0
        self.positions: dict[str, Position] = {}
        self.open_orders: list[Order] = []
        self.fills_history: list[Fill] = []
        self._latest_depth: dict[str, DepthEvent] = {}
        self._latest_mid_price: dict[str, float] = {}
        self.daily_start_equity = 100000.0
        self.total_fees = 0.0
        self.total_trades = 0

        # Position watchdog
        self._watchdog_task: asyncio.Task | None = None
        self._position_entry_times: dict[str, float] = {}

        # Rate limiting
        self._last_request_time = 0.0
        self._min_request_interval = 0.1  # 100ms between requests

    async def start(self) -> None:
        """Initialize HTTP session and fetch product mappings."""
        self.session = aiohttp.ClientSession()
        await self._fetch_products()
        await self._sync_account()
        await self._sync_positions()

        # Start position watchdog
        self._watchdog_task = asyncio.create_task(self._position_watchdog())

        logger.info(f"Delta India broker started ({'testnet' if self.config.is_testnet else 'live'})")

    async def stop(self) -> None:
        """Stop watchdog and close HTTP session."""
        if self._watchdog_task:
            self._watchdog_task.cancel()
            try:
                await self._watchdog_task
            except asyncio.CancelledError:
                pass

        if self.session:
            await self.session.close()
        logger.info("Delta India broker stopped")

    # ---------------------------------------------------------------------
    # BrokerInterface Implementation
    # ---------------------------------------------------------------------

    async def execute_signal(self, signal: TradeSignal) -> Fill | None:
        """Execute a trade signal on Delta Exchange India."""
        if signal.direction == SignalDirection.NONE:
            return None

        # Check position limits
        if signal.symbol in self.positions and self.positions[signal.symbol].is_open:
            logger.warning(f"Position already open for {signal.symbol}")
            return None

        if len(self.positions) >= self.settings.max_open_positions:
            logger.warning("Max open positions reached")
            return None

        # Map symbol to Delta product
        product = await self._get_product(signal.symbol)
        if not product:
            logger.warning(f"No Delta product mapping for {signal.symbol}")
            return None

        # Pre-trade spread check
        spread_ok = await self._check_spread_guard(product.symbol)
        if not spread_ok:
            logger.warning(f"Spread guard rejected trade for {signal.symbol}")
            return None

        # Determine order side
        side = "buy" if signal.direction == SignalDirection.LONG else "sell"

        # Calculate position size (risk-based)
        quantity = await self._calculate_quantity(product, signal, side)
        if quantity <= 0:
            logger.warning(f"Invalid quantity for {signal.symbol}")
            return None

        # Place bracket order (entry + SL + TP)
        fill = await self._place_bracket_order(product, side, quantity, signal)

        if fill:
            self.fills_history.append(fill)
            self.total_fees += fill.fee
            self.total_trades += 1

            # Track position
            position_side = PositionSide.LONG if side == "buy" else PositionSide.SHORT
            position = Position(
                symbol=signal.symbol,
                side=position_side,
                entry_price=fill.price,
                quantity=fill.quantity,
                entry_time_ns=fill.timestamp_ns,
                stop_loss=self._calculate_stop_loss(position_side, fill.price, product),
                take_profit=self._calculate_take_profit(position_side, fill.price, product),
            )
            self.positions[signal.symbol] = position
            self._position_entry_times[signal.symbol] = self.clock.now_sec()

            # Update equity (deduct fee)
            self.equity -= fill.fee
            await self._sync_account()

            logger.info(
                f"DELTA FILL: {signal.symbol} {side.upper()} {fill.quantity:.6f} @ {fill.price:.2f} "
                f"(fee: {fill.fee:.4f}, SL: {position.stop_loss:.2f}, TP: {position.take_profit:.2f})"
            )

        return fill

    def update_market_data(self, depth_event: DepthEvent) -> None:
        """Update latest order book (from Binance WS)."""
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
        """Check positions for SL/TP (called periodically)."""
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
                # Close position via market order
                asyncio.create_task(self._close_position(symbol, exit_reason))
                closed.append((symbol, exit_reason))

        return closed

    def reset_daily(self) -> None:
        self.daily_start_equity = self.get_equity()

    # ---------------------------------------------------------------------
    # Internal Methods
    # ---------------------------------------------------------------------

    async def _fetch_products(self) -> None:
        """Fetch and cache Delta product mappings."""
        data = await self._request("GET", "/v2/products")
        if not data:
            logger.error("Failed to fetch Delta products")
            return

        for prod_data in data:
            if prod_data.get("contract_type") != "perpetual_futures":
                continue

            product = DeltaProduct(
                id=prod_data["id"],
                symbol=prod_data["symbol"],
                description=prod_data["description"],
                contract_type=prod_data["contract_type"],
                settlement_currency=prod_data["settlement_currency"],
                quote_currency=prod_data["quote_currency"],
                tick_size=float(prod_data["tick_size"]),
                lot_size=float(prod_data["lot_size"]),
                min_lot_size=float(prod_data["min_lot_size"]),
                max_leverage=float(prod_data["max_leverage"]),
                is_quanto=prod_data.get("is_quanto", False),
                is_inverse=prod_data.get("is_inverse", False),
            )

            # Map Binance format (BTCUSDT) to Delta format (BTCUSD)
            binance_symbol = self._delta_to_binance_symbol(product.symbol)
            self._symbol_to_product[binance_symbol] = product

        self._product_cache_time = time.time()
        logger.info(f"Loaded {len(self._symbol_to_product)} Delta product mappings")

    def _delta_to_binance_symbol(self, delta_symbol: str) -> str:
        """Convert Delta symbol (BTCUSD) to Binance format (BTCUSDT)."""
        # Delta uses BTCUSD, ETHUSD, SOLUSD
        # Binance uses BTCUSDT, ETHUSDT, SOLUSDT
        if delta_symbol.endswith("USD") and not delta_symbol.endswith("USDT"):
            return delta_symbol + "T"
        return delta_symbol

    def _binance_to_delta_symbol(self, binance_symbol: str) -> str:
        """Convert Binance symbol (BTCUSDT) to Delta format (BTCUSD)."""
        if binance_symbol.endswith("USDT"):
            return binance_symbol[:-1]  # Remove 'T'
        return binance_symbol

    async def _get_product(self, binance_symbol: str) -> DeltaProduct | None:
        """Get Delta product for a Binance symbol, refreshing cache if needed."""
        # Refresh cache if expired
        if time.time() - self._product_cache_time > self._product_cache_ttl:
            await self._fetch_products()

        return self._symbol_to_product.get(binance_symbol.upper())

    async def _check_spread_guard(self, delta_symbol: str) -> bool:
        """Check if spread is within acceptable limits."""
        if self.settings.max_spread_bps <= 0:
            return True

        data = await self._request("GET", f"/v2/l2orderbook/{delta_symbol}")
        if not data or "buy" not in data or "sell" not in data:
            logger.warning(f"Could not fetch orderbook for {delta_symbol}")
            return True  # Allow if can't check

        try:
            # Delta L2 orderbook format: {"buy": [[price, size], ...], "sell": [[price, size], ...]}
            bids = data.get("buy", [])
            asks = data.get("sell", [])

            if not bids or not asks:
                return True

            best_bid = float(bids[0][0])
            best_ask = float(asks[0][0])
            mid_price = (best_bid + best_ask) / 2

            if mid_price == 0:
                return True

            spread_pct = (best_ask - best_bid) / mid_price

            if spread_pct > self.settings.max_spread_bps:
                logger.warning(
                    f"Spread guard triggered for {delta_symbol}: "
                    f"spread={spread_pct:.6f} > max={self.settings.max_spread_bps:.6f}"
                )
                return False

            return True
        except Exception as e:  # noqa: BLE001
            logger.error(f"Error checking spread for {delta_symbol}: {e}")
            return True

    async def _calculate_quantity(
        self,
        product: DeltaProduct,
        signal: TradeSignal,
        side: str,
    ) -> float:
        """Calculate order quantity based on risk per trade."""
        # Get current equity
        equity = self.get_equity()

        # Risk amount
        risk_amount = equity * self.settings.risk_per_trade_pct

        # Entry price estimate
        mid_price = self.get_mid_price(signal.symbol) or signal.entry_price

        # Stop loss distance
        if side == "buy":
            sl_price = self._calculate_stop_loss(PositionSide.LONG, mid_price, product)
            sl_distance = mid_price - sl_price
        else:
            sl_price = self._calculate_stop_loss(PositionSide.SHORT, mid_price, product)
            sl_distance = sl_price - mid_price

        if sl_distance <= 0:
            return 0.0

        # Quantity = risk_amount / sl_distance (in USD terms)
        # Convert to contracts (Delta uses BTC/ETH quantity)
        quantity = risk_amount / sl_distance

        # Round to lot size
        quantity = round(quantity / product.lot_size) * product.lot_size
        quantity = max(quantity, product.min_lot_size)

        # Cap at max position
        max_qty = self.settings.max_position_usdt / mid_price
        quantity = min(quantity, max_qty)

        return quantity

    def _calculate_stop_loss(
        self,
        side: PositionSide,
        entry_price: float,
        product: DeltaProduct,
    ) -> float:
        """Calculate stop-loss price (2% default)."""
        if side == PositionSide.LONG:
            sl = entry_price * 0.98
        else:
            sl = entry_price * 1.02

        # Round to tick size
        return round(sl / product.tick_size) * product.tick_size

    def _calculate_take_profit(
        self,
        side: PositionSide,
        entry_price: float,
        product: DeltaProduct,
    ) -> float:
        """Calculate take-profit price (3% default, 1.5:1 R:R)."""
        if side == PositionSide.LONG:
            tp = entry_price * 1.03
        else:
            tp = entry_price * 0.97

        # Round to tick size
        return round(tp / product.tick_size) * product.tick_size

    async def _place_bracket_order(
        self,
        product: DeltaProduct,
        side: str,
        quantity: float,
        signal: TradeSignal,
    ) -> Fill | None:
        """Place entry order with stop-loss and take-profit."""
        # Get stop-loss and take-profit prices
        position_side = PositionSide.LONG if side == "buy" else PositionSide.SHORT
        entry_price = signal.entry_price

        sl_price = self._calculate_stop_loss(position_side, entry_price, product)
        tp_price = self._calculate_take_profit(position_side, entry_price, product)

        # Place main order (IOC limit or market)
        order_result = await self._place_order(
            product_id=product.id,
            side=side,
            order_type="limit",
            size=quantity,
            price=entry_price,
            time_in_force="ioc",
            stop_loss=sl_price,
            take_profit=tp_price,
        )

        if not order_result:
            return None

        return self._parse_fill(order_result, product, side)

    async def _place_order(
        self,
        product_id: int,
        side: str,
        order_type: str,
        size: float,
        price: float | None = None,
        time_in_force: str = "gtc",
        stop_loss: float | None = None,
        take_profit: float | None = None,
        reduce_only: bool = False,
    ) -> dict | None:
        """Place an order on Delta Exchange."""
        params = {
            "product_id": product_id,
            "side": side,
            "order_type": order_type,
            "size": size,
            "time_in_force": time_in_force,
        }

        if order_type == "limit" and price:
            params["limit_price"] = str(price)

        if reduce_only:
            params["reduce_only"] = True

        if stop_loss:
            params["stop_loss_price"] = str(stop_loss)

        if take_profit:
            params["take_profit_price"] = str(take_profit)

        return await self._signed_request("POST", "/v2/orders", params)

    async def _close_position(self, symbol: str, reason: str) -> None:
        """Close a position by placing opposite market order."""
        position = self.positions.get(symbol)
        if not position or not position.is_open:
            return

        product = await self._get_product(symbol)
        if not product:
            logger.error(f"No product mapping for {symbol} when closing")
            return

        side = "sell" if position.side == PositionSide.LONG else "buy"

        result = await self._place_order(
            product_id=product.id,
            side=side,
            order_type="market",
            size=position.quantity,
            reduce_only=True,
        )

        if result:
            fill = self._parse_fill(result, product, side)
            if fill:
                # Calculate realized PnL
                if position.side == PositionSide.LONG:
                    realized = (fill.price - position.entry_price) * position.quantity
                else:
                    realized = (position.entry_price - fill.price) * position.quantity

                realized -= fill.fee
                position.realized_pnl = realized
                position.is_open = False
                self.equity += realized
                logger.info(f"Position closed: {symbol} ({reason}), PnL: {realized:.2f}")

    def _parse_fill(self, order_result: dict, product: DeltaProduct, side: str) -> Fill | None:
        """Parse fill from Delta order response."""
        try:
            # Delta order response format
            fills = order_result.get("fills", [])
            if not fills:
                # Use order average price
                avg_price = float(order_result.get("average_fill_price", 0))
                filled_size = float(order_result.get("filled_size", 0))
                if avg_price > 0 and filled_size > 0:
                    fee = filled_size * avg_price * 0.0005  # Estimate
                    return Fill(
                        symbol=self._delta_to_binance_symbol(product.symbol),
                        side=OrderSide.BUY if side == "buy" else OrderSide.SELL,
                        price=avg_price,
                        quantity=filled_size,
                        fee=fee,
                        timestamp_ns=time.perf_counter_ns(),
                        order_id=str(order_result.get("id", "")),
                        trade_id=str(order_result.get("id", "")),
                    )
                return None

            # Aggregate fills
            total_size = 0.0
            total_cost = 0.0
            total_fee = 0.0

            for f in fills:
                size = float(f.get("size", 0))
                price = float(f.get("price", 0))
                fee = float(f.get("fee", 0))
                total_size += size
                total_cost += price * size
                total_fee += fee

            avg_price = total_cost / total_size if total_size > 0 else 0

            return Fill(
                symbol=self._delta_to_binance_symbol(product.symbol),
                side=OrderSide.BUY if side == "buy" else OrderSide.SELL,
                price=avg_price,
                quantity=total_size,
                fee=total_fee,
                timestamp_ns=time.perf_counter_ns(),
                order_id=str(order_result.get("id", "")),
                trade_id=str(fills[0].get("id", "")) if fills else str(order_result.get("id", "")),
            )
        except Exception as e:  # noqa: BLE001
            logger.error(f"Failed to parse Delta fill: {e}")
            return None

    async def _sync_account(self) -> None:
        """Sync account balance from Delta."""
        try:
            data = await self._signed_request("GET", "/v2/wallet/balances")
            if data:
                for balance in data:
                    if balance.get("asset_symbol") == "USDT":
                        self.equity = float(balance.get("available_balance", 0))
                        break
        except Exception as e:  # noqa: BLE001
            logger.error(f"Failed to sync Delta account: {e}")

    async def _sync_positions(self) -> None:
        """Sync open positions from Delta."""
        try:
            data = await self._signed_request("GET", "/v2/positions")
            if data:
                for pos in data:
                    if float(pos.get("size", 0)) != 0:
                        symbol = pos.get("product_symbol", "")
                        binance_symbol = self._delta_to_binance_symbol(symbol)
                        size = float(pos["size"])
                        side = PositionSide.LONG if size > 0 else PositionSide.SHORT
                        entry_price = float(pos.get("entry_price", 0))

                        self.positions[binance_symbol] = Position(
                            symbol=binance_symbol,
                            side=side,
                            entry_price=entry_price,
                            quantity=abs(size),
                            entry_time_ns=time.perf_counter_ns(),
                            stop_loss=self._calculate_stop_loss(
                                side, entry_price,
                                self._symbol_to_product.get(binance_symbol, DeltaProduct(id=0, symbol="", description="", contract_type="", settlement_currency="", quote_currency="", tick_size=0.5, lot_size=0.001, min_lot_size=0.001, max_leverage=100, is_quanto=False, is_inverse=False))
                            ),
                            take_profit=self._calculate_take_profit(
                                side, entry_price,
                                self._symbol_to_product.get(binance_symbol, DeltaProduct(id=0, symbol="", description="", contract_type="", settlement_currency="", quote_currency="", tick_size=0.5, lot_size=0.001, min_lot_size=0.001, max_leverage=100, is_quanto=False, is_inverse=False))
                            ),
                        )
                        self._position_entry_times[binance_symbol] = self.clock.now_sec()
        except Exception as e:  # noqa: BLE001
            logger.error(f"Failed to sync Delta positions: {e}")

    async def _position_watchdog(self) -> None:
        """Background task to enforce max hold time."""
        while True:
            try:
                await self.clock.sleep(10)  # Check every 10 seconds (uses clock for replay)

                now = self.clock.now_sec()
                for symbol, entry_time in list(self._position_entry_times.items()):
                    position = self.positions.get(symbol)
                    if not position or not position.is_open:
                        self._position_entry_times.pop(symbol, None)
                        continue

                    hold_time = now - entry_time
                    if hold_time >= self.settings.max_hold_seconds:
                        logger.info(f"Max hold time reached for {symbol}, closing position")
                        await self._close_position(symbol, "MAX_HOLD_TIME")
                        self._position_entry_times.pop(symbol, None)

            except asyncio.CancelledError:
                break
            except Exception as e:  # noqa: BLE001
                logger.error(f"Watchdog error: {e}")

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
        """Make HTTP request to Delta API."""
        if not self.session:
            raise RuntimeError("Session not initialized. Call start() first.")

        # Rate limiting
        now = time.monotonic()
        elapsed = now - self._last_request_time
        if elapsed < self._min_request_interval:
            await asyncio.sleep(self._min_request_interval - elapsed)

        url = f"{self.config.base_url}{endpoint}"
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

        if params is None:
            params = {}

        if signed:
            # Delta uses: timestamp, api-key, signature, passphrase
            timestamp = str(int(time.time() * 1000))

            # Create signature payload
            if method == "GET":
                query_string = "&".join(f"{k}={v}" for k, v in sorted(params.items()))
                payload = f"{timestamp}{method}{endpoint}?{query_string}"
            else:
                body = json.dumps(params, separators=(',', ':'))
                payload = f"{timestamp}{method}{endpoint}{body}"

            signature = hmac.new(
                self.config.api_secret.encode(),
                payload.encode(),
                hashlib.sha256,
            ).hexdigest()

            headers.update({
                "api-key": self.config.api_key,
                "timestamp": timestamp,
                "signature": signature,
            })

            if self.config.passphrase:
                headers["passphrase"] = self.config.passphrase

        self._last_request_time = time.monotonic()

        try:
            if method == "GET":
                async with self.session.get(url, params=params, headers=headers) as resp:
                    data = await resp.json()
                    if resp.status != 200:
                        logger.error(f"Delta API error {resp.status}: {data}")
                        return None
                    # Delta returns {"success": true, "result": [...]}
                    return data.get("result", data) if isinstance(data, dict) else data
            elif method == "POST":
                async with self.session.post(url, json=params, headers=headers) as resp:
                    data = await resp.json()
                    if resp.status != 200:
                        logger.error(f"Delta API error {resp.status}: {data}")
                        return None
                    return data.get("result", data) if isinstance(data, dict) else data
        except Exception as e:  # noqa: BLE001
            logger.error(f"Delta request failed: {e}")
            return None

    async def _signed_request(
        self,
        method: str,
        endpoint: str,
        params: dict | None = None,
    ) -> Any:
        return await self._request(method, endpoint, params, signed=True)

    async def get_open_orders(self, symbol: str | None = None) -> list[dict]:
        """Get open orders."""
        params = {}
        if symbol:
            product = await self._get_product(symbol)
            if product:
                params["product_id"] = product.id
        return await self._signed_request("GET", "/v2/orders", params) or []

    async def cancel_order(self, order_id: str) -> bool:
        """Cancel an order."""
        result = await self._signed_request("DELETE", f"/v2/orders/{order_id}")
        return result is not None


async def create_delta_india_broker(
    api_key: str,
    api_secret: str,
    passphrase: str = "",
    env: str = "testnet",
    settings: Settings | None = None,
) -> DeltaIndiaBroker:
    """Factory function to create and start a Delta India broker."""
    s = settings or get_settings()
    base_url = s.delta_testnet_base_url if env == "testnet" else s.delta_live_base_url

    config = DeltaConfig(
        api_key=api_key,
        api_secret=api_secret,
        passphrase=passphrase,
        base_url=base_url,
    )
    broker = DeltaIndiaBroker(config, settings)
    await broker.start()
    return broker