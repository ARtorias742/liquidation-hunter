"""
Base execution interfaces and data classes.

Defines the BrokerInterface that all execution adapters must implement,
along with common data classes for orders, fills, positions, and signals.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum

from src.feeds.binance_ws import DepthEvent


class OrderSide(Enum):
    BUY = "BUY"
    SELL = "SELL"


class OrderType(Enum):
    MARKET = "MARKET"
    LIMIT = "LIMIT"


class PositionSide(Enum):
    LONG = "LONG"
    SHORT = "SHORT"


class SignalDirection(Enum):
    LONG = "LONG"
    SHORT = "SHORT"
    NONE = "NONE"


class SignalReason(Enum):
    CASCADE_THRESHOLD_MET = "cascade_threshold_met"
    CASCADE_THRESHOLD_NOT_MET = "cascade_threshold_not_met"
    OFI_THRESHOLD_MET = "ofi_threshold_met"
    OFI_THRESHOLD_NOT_MET = "ofi_threshold_not_met"
    OFI_DIRECTION_AGREES = "ofi_direction_agrees"
    OFI_DIRECTION_DISAGREES = "ofi_direction_disagrees"
    EDGE_SUFFICIENT = "edge_sufficient"
    EDGE_INSUFFICIENT = "edge_insufficient"
    COOLDOWN_ACTIVE = "cooldown_active"
    DAILY_DRAWDOWN_KILL = "daily_drawdown_kill"
    MAX_POSITIONS_REACHED = "max_positions_reached"
    KILL_SWITCH_ACTIVE = "kill_switch_active"
    POSITION_LIMIT_REACHED = "position_limit_reached"
    SPREAD_GUARD_REJECTED = "spread_guard_rejected"
    UNMAPPED_SYMBOL = "unmapped_symbol"


@dataclass
class Order:
    """Order representation."""
    symbol: str
    side: OrderSide
    type: OrderType
    quantity: float
    price: float | None = None  # For limit orders
    timestamp_ns: int = field(default_factory=lambda: __import__('time').perf_counter_ns())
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


@dataclass
class TradeSignal:
    """Generated trade signal with all diagnostic info."""
    symbol: str
    direction: SignalDirection
    probability_up: float
    cascade_ratio: float
    ofi: float
    lambda_long: float
    lambda_short: float
    lambda_net: float
    edge: float
    implied_prob: float
    timestamp_ns: int
    reasons: list[SignalReason] = field(default_factory=list)
    position_size_usdt: float = 0.0
    entry_price: float = 0.0

    def to_dict(self) -> dict:
        return {
            "symbol": self.symbol,
            "direction": self.direction.value,
            "probability_up": self.probability_up,
            "cascade_ratio": self.cascade_ratio,
            "ofi": self.ofi,
            "lambda_long": self.lambda_long,
            "lambda_short": self.lambda_short,
            "lambda_net": self.lambda_net,
            "edge": self.edge,
            "implied_prob": self.implied_prob,
            "timestamp_ns": self.timestamp_ns,
            "reasons": [r.value for r in self.reasons],
            "position_size_usdt": self.position_size_usdt,
            "entry_price": self.entry_price,
        }


class BrokerInterface(ABC):
    """Abstract interface for execution adapters."""

    @abstractmethod
    async def execute_signal(self, signal: TradeSignal) -> Fill | None:
        raise NotImplementedError

    @abstractmethod
    def update_market_data(self, depth_event: DepthEvent) -> None:
        raise NotImplementedError

    @abstractmethod
    def get_mid_price(self, symbol: str) -> float | None:
        raise NotImplementedError

    @abstractmethod
    def get_state(self) -> BrokerState:
        raise NotImplementedError

    @abstractmethod
    def get_equity(self) -> float:
        raise NotImplementedError

    @abstractmethod
    def update_positions(self) -> list[tuple[str, str]]:
        raise NotImplementedError

    @abstractmethod
    def reset_daily(self) -> None:
        raise NotImplementedError

    @abstractmethod
    async def start(self) -> None:
        """Initialize the broker (async setup)."""
        raise NotImplementedError

    @abstractmethod
    async def stop(self) -> None:
        """Clean up the broker (async teardown)."""
        raise NotImplementedError