"""
Paper Trading Broker with Realistic Fill Simulation.

Features:
- Configurable artificial latency (default 250ms)
- Fills against actual L2 order book at t+latency (book sweep slippage)
- Taker fee deduction (0.05% default)
- Tracks virtual positions with stop-loss/take-profit
- Logs all signals, fills, and PnL to SQLite
- Kill-switch integration
"""
from __future__ import annotations

import sqlite3
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path

from loguru import logger

from src.config import get_settings
from src.feeds.binance_ws import DepthEvent
from src.strategy.probability import SignalDirection, TradeSignal


class OrderSide(Enum):
    BUY = "BUY"
    SELL = "SELL"


class OrderType(Enum):
    MARKET = "MARKET"
    LIMIT = "LIMIT"


class PositionSide(Enum):
    LONG = "LONG"
    SHORT = "SHORT"


@dataclass
class Order:
    """Order representation."""
    symbol: str
    side: OrderSide
    type: OrderType
    quantity: float
    price: float | None = None  # For limit orders
    timestamp_ns: int = field(default_factory=lambda: time.perf_counter_ns())
    client_order_id: str = ""


@dataclass
class Fill:
    """Fill/execution representation."""
    symbol: str
    side: OrderSide
    price: float
    quantity: float
    fee: float
    timestamp_ns: int
    order_id: str
    trade_id: str


@dataclass
class Position:
    """Virtual position tracking."""
    symbol: str
    side: PositionSide
    entry_price: float
    quantity: float
    entry_time_ns: int
    stop_loss: float | None = None
    take_profit: float | None = None
    unrealized_pnl: float = 0.0
    realized_pnl: float = 0.0
    is_open: bool = True
    trade_id: str = ""  # Trade ID from fill for logging

    @property
    def notional(self) -> float:
        return self.entry_price * self.quantity

    def update_pnl(self, current_price: float) -> float:
        """Update unrealized PnL."""
        if self.side == PositionSide.LONG:
            self.unrealized_pnl = (current_price - self.entry_price) * self.quantity
        else:
            self.unrealized_pnl = (self.entry_price - current_price) * self.quantity
        return self.unrealized_pnl

    def check_exit(self, current_price: float) -> str | None:
        """Check if stop-loss or take-profit hit. Returns exit reason or None."""
        if not self.is_open:
            return None

        if self.side == PositionSide.LONG:
            if self.stop_loss and current_price <= self.stop_loss:
                return "STOP_LOSS"
            if self.take_profit and current_price >= self.take_profit:
                return "TAKE_PROFIT"
        else:  # SHORT
            if self.stop_loss and current_price >= self.stop_loss:
                return "STOP_LOSS"
            if self.take_profit and current_price <= self.take_profit:
                return "TAKE_PROFIT"
        return None


@dataclass
class BrokerState:
    """Current broker state snapshot."""
    equity: float
    positions: dict[str, Position]
    open_orders: list[Order]
    daily_pnl: float
    total_fees: float
    total_trades: int


class PaperBroker:
    """
    Realistic paper trading broker with L2 book-sweep fill simulation.
    """

    def __init__(
        self,
        initial_equity: float | None = None,
        settings=None,
        clock=None,
    ):
        from src.clock import Clock, LiveClock
        self.settings = settings or get_settings()
        self.initial_equity = initial_equity or self.settings.initial_equity
        self.equity = self.initial_equity
        self.positions: dict[str, Position] = {}
        self.open_orders: list[Order] = []
        self.fills_history: list[Fill] = []
        self.signals_log: list[dict] = []

        self._db_path = Path(self.settings.database_path)
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

        # Clock for time operations (enables deterministic replay)
        self.clock: Clock = clock or LiveClock()

        # Latency simulation
        self.latency_ms = self.settings.paper_latency_ms
        self.latency_jitter_ms = self.settings.paper_latency_jitter_ms
        self.fee_rate = self.settings.taker_fee_rate

        # Current market data (for fill simulation)
        self._latest_depth: dict[str, DepthEvent] = {}
        self._latest_mid_price: dict[str, float] = {}

        # Stats
        self.total_fees = 0.0
        self.total_trades = 0
        self.daily_start_equity = self.initial_equity

    def _init_db(self) -> None:
        """Initialize SQLite database with required tables."""
        with self._db_connection() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS signals (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp_ns INTEGER NOT NULL,
                    symbol TEXT NOT NULL,
                    direction TEXT NOT NULL,
                    probability_up REAL,
                    cascade_ratio REAL,
                    ofi REAL,
                    lambda_long REAL,
                    lambda_short REAL,
                    lambda_net REAL,
                    edge REAL,
                    position_size_usdt REAL,
                    reasons TEXT
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS fills (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp_ns INTEGER NOT NULL,
                    symbol TEXT NOT NULL,
                    side TEXT NOT NULL,
                    price REAL NOT NULL,
                    quantity REAL NOT NULL,
                    fee REAL NOT NULL,
                    order_id TEXT,
                    trade_id TEXT,
                    signal_id INTEGER
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS positions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    symbol TEXT NOT NULL,
                    side TEXT NOT NULL,
                    entry_price REAL NOT NULL,
                    quantity REAL NOT NULL,
                    entry_time_ns INTEGER NOT NULL,
                    stop_loss REAL,
                    take_profit REAL,
                    exit_price REAL,
                    exit_time_ns INTEGER,
                    realized_pnl REAL,
                    exit_reason TEXT,
                    is_open INTEGER DEFAULT 1
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS equity_curve (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp_ns INTEGER NOT NULL,
                    equity REAL NOT NULL,
                    daily_pnl REAL NOT NULL,
                    drawdown REAL NOT NULL
                )
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_signals_symbol_time ON signals(symbol, timestamp_ns)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_fills_symbol_time ON fills(symbol, timestamp_ns)")

    @contextmanager
    def _db_connection(self):
        """Context manager for database connections."""
        conn = sqlite3.connect(self._db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def update_market_data(self, depth_event: DepthEvent) -> None:
        """Update latest order book for fill simulation."""
        self._latest_depth[depth_event.symbol] = depth_event
        if depth_event.bids and depth_event.asks:
            best_bid = depth_event.bids[0][0]
            best_ask = depth_event.asks[0][0]
            self._latest_mid_price[depth_event.symbol] = (best_bid + best_ask) / 2

    def get_mid_price(self, symbol: str) -> float | None:
        """Get current mid price."""
        return self._latest_mid_price.get(symbol)

    def get_best_bid_ask(self, symbol: str) -> tuple[float | None, float | None]:
        """Get current best bid and ask."""
        depth = self._latest_depth.get(symbol)
        if depth and depth.bids and depth.asks:
            return depth.bids[0][0], depth.asks[0][0]
        return None, None

    async def execute_signal(self, signal: TradeSignal) -> Fill | None:
        """
        Execute a trade signal with realistic latency and slippage.
        Returns Fill if executed, None if rejected.
        """
        if signal.direction == SignalDirection.NONE:
            return None

        # Check position limits
        if signal.symbol in self.positions and self.positions[signal.symbol].is_open:
            logger.warning(f"Position already open for {signal.symbol}, skipping signal")
            return None

        if len(self.positions) >= self.settings.max_open_positions:
            logger.warning(f"Max open positions reached, skipping signal for {signal.symbol}")
            return None

        # Simulate latency using clock (skip in replay mode to avoid clock advancement)
        # ReplayClock.sleep advances time by speed_factor, which breaks replay determinism
        from src.clock import ReplayClock
        is_replay = isinstance(self.clock, ReplayClock)
        
        if self.latency_ms > 0 and not is_replay:
            latency = self.latency_ms
            if self.latency_jitter_ms > 0:
                import random
                latency += random.uniform(-self.latency_jitter_ms, self.latency_jitter_ms)
            await self.clock.sleep(latency / 1000.0)

        # Get order book at t+latency
        depth = self._latest_depth.get(signal.symbol)
        if not depth or not depth.bids or not depth.asks:
            logger.warning(f"No order book data for {signal.symbol}, cannot execute")
            return None

        # Determine order side
        side = OrderSide.BUY if signal.direction == SignalDirection.LONG else OrderSide.SELL

        # Calculate fill price using book sweep
        fill_price, fill_qty = self._simulate_book_sweep(signal.symbol, side, signal.position_size_usdt)

        if fill_qty <= 0:
            logger.warning(f"Zero fill quantity for {signal.symbol}")
            return None

        # Calculate fee
        notional = fill_price * fill_qty
        fee = notional * self.fee_rate

        # Generate timestamp first
        fill_ts = self.clock.now_ns()

        # Create fill
        fill = Fill(
            symbol=signal.symbol,
            side=side,
            price=fill_price,
            quantity=fill_qty,
            fee=fee,
            timestamp_ns=fill_ts,
            order_id=f"paper_{signal.symbol}_{fill_ts}",
            trade_id=f"trade_{fill_ts}",
        )

        # Update position
        position_side = PositionSide.LONG if side == OrderSide.BUY else PositionSide.SHORT
        position = Position(
            symbol=signal.symbol,
            side=position_side,
            entry_price=fill_price,
            quantity=fill_qty,
            entry_time_ns=self.clock.now_ns(),
            stop_loss=self._calculate_stop_loss(position_side, fill_price),
            take_profit=self._calculate_take_profit(position_side, fill_price),
            trade_id=fill.trade_id,
        )
        self.positions[signal.symbol] = position

        # Update equity (deduct fee immediately)
        self.equity -= fee
        self.total_fees += fee
        self.total_trades += 1

        # Log to database
        self._log_signal(signal)
        self._log_fill(fill)
        self._log_position_open(position)

        logger.info(
            f"PAPER FILL: {signal.symbol} {side.value} {fill_qty:.6f} @ {fill_price:.2f} "
            f"(fee: {fee:.4f}, equity: {self.equity:.2f})"
        )

        return fill

    def _simulate_book_sweep(
        self,
        symbol: str,
        side: OrderSide,
        target_notional: float,
    ) -> tuple[float, float]:
        """
        Simulate market order fill by sweeping the order book.
        Returns (avg_fill_price, filled_quantity).
        """
        depth = self._latest_depth.get(symbol)
        if not depth:
            return 0.0, 0.0

        levels = depth.asks if side == OrderSide.BUY else depth.bids
        if not levels:
            return 0.0, 0.0

        remaining_notional = target_notional
        total_qty = 0.0
        total_cost = 0.0

        for price, qty in levels:
            level_notional = price * qty
            if remaining_notional >= level_notional:
                # Take entire level
                total_qty += qty
                total_cost += level_notional
                remaining_notional -= level_notional
            else:
                # Partial fill at this level
                fill_qty = remaining_notional / price
                total_qty += fill_qty
                total_cost += remaining_notional
                remaining_notional = 0
                break

        if total_qty == 0:
            return 0.0, 0.0

        avg_price = total_cost / total_qty
        return avg_price, total_qty

    def _calculate_stop_loss(self, side: PositionSide, entry_price: float) -> float:
        """Calculate stop-loss price (2% default)."""
        if side == PositionSide.LONG:
            return entry_price * 0.98
        return entry_price * 1.02

    def _calculate_take_profit(self, side: PositionSide, entry_price: float) -> float:
        """Calculate take-profit price (3% default, 1.5:1 R:R)."""
        if side == PositionSide.LONG:
            return entry_price * 1.03
        return entry_price * 0.97

    def update_positions(self) -> list[tuple[str, str]]:
        """
        Check all open positions for stop-loss/take-profit.
        Returns list of (symbol, exit_reason) for closed positions.
        """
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
                # Close position
                realized = position.unrealized_pnl - (position.entry_price * position.quantity * self.fee_rate)
                position.realized_pnl = realized
                position.is_open = False
                self.equity += realized
                self._log_position_close(position, exit_reason, mid_price)
                closed.append((symbol, exit_reason))
                logger.info(
                    f"POSITION CLOSED: {symbol} {position.side.value} @ {mid_price:.2f} "
                    f"({exit_reason}, PnL: {realized:.2f}, equity: {self.equity:.2f})"
                )

        return closed

    def get_state(self) -> BrokerState:
        """Get current broker state."""
        return BrokerState(
            equity=self.equity,
            positions=dict(self.positions),
            open_orders=list(self.open_orders),
            daily_pnl=self.equity - self.daily_start_equity,
            total_fees=self.total_fees,
            total_trades=self.total_trades,
        )

    def get_equity(self) -> float:
        """Get current equity including unrealized PnL."""
        total = self.equity
        for pos in self.positions.values():
            if pos.is_open:
                total += pos.unrealized_pnl
        return total

    def reset_daily(self) -> None:
        """Reset daily tracking (call at start of new day)."""
        self.daily_start_equity = self.get_equity()

    # ---------------------------------------------------------------------
    # Database Logging
    # ---------------------------------------------------------------------

    def _log_signal(self, signal: TradeSignal) -> None:
        with self._db_connection() as conn:
            conn.execute("""
                INSERT INTO signals (
                    timestamp_ns, symbol, direction, probability_up,
                    cascade_ratio, ofi, lambda_long, lambda_short,
                    lambda_net, edge, position_size_usdt, reasons
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                signal.timestamp_ns,
                signal.symbol,
                signal.direction.value,
                signal.probability_up,
                signal.cascade_ratio,
                signal.ofi,
                signal.lambda_long,
                signal.lambda_short,
                signal.lambda_net,
                signal.edge,
                signal.position_size_usdt,
                str([r.value for r in signal.reasons]),
            ))

    def _log_fill(self, fill: Fill) -> None:
        with self._db_connection() as conn:
            conn.execute("""
                INSERT INTO fills (
                    timestamp_ns, symbol, side, price, quantity, fee, order_id, trade_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                fill.timestamp_ns,
                fill.symbol,
                fill.side.value,
                fill.price,
                fill.quantity,
                fill.fee,
                fill.order_id,
                fill.trade_id,
            ))

    def _log_position_open(self, position: Position) -> None:
        with self._db_connection() as conn:
            conn.execute("""
                INSERT INTO positions (
                    symbol, side, entry_price, quantity, entry_time_ns,
                    stop_loss, take_profit, is_open
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 1)
            """, (
                position.symbol,
                position.side.value,
                position.entry_price,
                position.quantity,
                position.entry_time_ns,
                position.stop_loss,
                position.take_profit,
            ))

    def _log_position_close(
        self,
        position: Position,
        exit_reason: str,
        exit_price: float,
    ) -> None:
        with self._db_connection() as conn:
            conn.execute("""
                UPDATE positions
                SET exit_price = ?, exit_time_ns = ?, realized_pnl = ?,
                    exit_reason = ?, is_open = 0
                WHERE symbol = ? AND is_open = 1
                ORDER BY entry_time_ns DESC LIMIT 1
            """, (
                exit_price,
                time.perf_counter_ns(),
                position.realized_pnl,
                exit_reason,
                position.symbol,
            ))

    def log_equity(self) -> None:
        """Log current equity to database."""
        equity = self.get_equity()
        daily_pnl = equity - self.daily_start_equity
        drawdown = -daily_pnl / self.daily_start_equity if self.daily_start_equity > 0 else 0.0

        with self._db_connection() as conn:
            conn.execute("""
                INSERT INTO equity_curve (timestamp_ns, equity, daily_pnl, drawdown)
                VALUES (?, ?, ?, ?)
            """, (self.clock.now_ns(), equity, daily_pnl, drawdown))

    # ---------------------------------------------------------------------
    # Query Methods
    # ---------------------------------------------------------------------

    def get_recent_signals(self, limit: int = 100) -> list[dict]:
        with self._db_connection() as conn:
            rows = conn.execute(
                "SELECT * FROM signals ORDER BY timestamp_ns DESC LIMIT ?", (limit,)
            ).fetchall()
            return [dict(r) for r in rows]

    def get_recent_fills(self, limit: int = 100) -> list[dict]:
        with self._db_connection() as conn:
            rows = conn.execute(
                "SELECT * FROM fills ORDER BY timestamp_ns DESC LIMIT ?", (limit,)
            ).fetchall()
            return [dict(r) for r in rows]

    def get_equity_curve(self, limit: int = 1000) -> list[dict]:
        with self._db_connection() as conn:
            rows = conn.execute(
                "SELECT * FROM equity_curve ORDER BY timestamp_ns DESC LIMIT ?", (limit,)
            ).fetchall()
            return [dict(r) for r in rows]

    def get_open_positions(self) -> list[dict]:
        with self._db_connection() as conn:
            rows = conn.execute(
                "SELECT * FROM positions WHERE is_open = 1"
            ).fetchall()
            return [dict(r) for r in rows]

    def get_trade_stats(self) -> dict:
        """Get summary trading statistics."""
        with self._db_connection() as conn:
            # Total trades
            total = conn.execute("SELECT COUNT(*) as n FROM fills").fetchone()['n']

            # Win rate
            wins = conn.execute("""
                SELECT COUNT(*) as n FROM positions
                WHERE is_open = 0 AND realized_pnl > 0
            """).fetchone()['n']

            losses = conn.execute("""
                SELECT COUNT(*) as n FROM positions
                WHERE is_open = 0 AND realized_pnl <= 0
            """).fetchone()['n']

            # Total PnL
            total_pnl = conn.execute("""
                SELECT SUM(realized_pnl) as pnl FROM positions WHERE is_open = 0
            """).fetchone()['pnl'] or 0.0

            # Total fees
            total_fees = conn.execute("SELECT SUM(fee) as fees FROM fills").fetchone()['fees'] or 0.0

            return {
                "total_trades": total,
                "wins": wins,
                "losses": losses,
                "win_rate": wins / (wins + losses) if (wins + losses) > 0 else 0.0,
                "total_pnl": total_pnl,
                "total_fees": total_fees,
                "net_pnl": total_pnl - total_fees,
            }


# =====================================================================
# Broker Interface (for pluggable execution adapters)
# =====================================================================

class BrokerInterface:
    """Abstract interface for execution adapters."""

    async def execute_signal(self, signal: TradeSignal) -> Fill | None:
        raise NotImplementedError

    def update_market_data(self, depth_event: DepthEvent) -> None:
        raise NotImplementedError

    def get_mid_price(self, symbol: str) -> float | None:
        raise NotImplementedError

    def get_state(self) -> BrokerState:
        raise NotImplementedError

    def get_equity(self) -> float:
        raise NotImplementedError

    def update_positions(self) -> list[tuple[str, str]]:
        raise NotImplementedError

    def reset_daily(self) -> None:
        raise NotImplementedError