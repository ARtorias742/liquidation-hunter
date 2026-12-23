"""
Base event dataclasses for market data feeds.

All events carry both exchange timestamp (wall-clock) and local receipt timestamp
(monotonic). Never compare monotonic and wall-clock times directly.
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from enum import Enum
from typing import Any


class LiquidationSide(Enum):
    """Side of liquidation from exchange perspective."""
    BUY = "BUY"    # Short liquidated -> buy pressure (upward)
    SELL = "SELL"  # Long liquidated -> sell pressure (downward)


@dataclass
class LiquidationEvent:
    """
    Normalized liquidation event.

    Binance forceOrder field mapping:
    - o.S == "SELL" means a LONG was liquidated (downward pressure) -> updates lambda_long
    - o.S == "BUY" means a SHORT was liquidated (upward pressure) -> updates lambda_short

    Size weight uses log1p normalization: w = log1p(notional_usd / W_REF)
    """
    symbol: str
    side: LiquidationSide  # BUY=short liq, SELL=long liq
    price: float
    quantity: float
    timestamp_exchange: int          # Exchange timestamp (milliseconds, wall-clock)
    timestamp_received_ns: int       # Local receipt time (monotonic nanoseconds)
    timestamp_wall_ns: int           # Local receipt time (wall-clock nanoseconds)
    notional_usd: float = 0.0
    size_weight: float = 0.0
    order_type: str = "LIMIT"
    time_in_force: str = "GTC"

    def __post_init__(self) -> None:
        self.notional_usd = self.price * self.quantity
        self.size_weight = self._compute_size_weight()

    def _compute_size_weight(self) -> float:
        """Size weight for Hawkes excitation (log1p normalized notional)."""
        from src.config import get_settings
        w_ref = get_settings().hawkes_w_ref
        import math
        return math.log1p(self.notional_usd / w_ref)

    @property
    def is_long_liquidation(self) -> bool:
        """True if a long position was liquidated (SELL side = downward pressure)."""
        return self.side == LiquidationSide.SELL

    @property
    def is_short_liquidation(self) -> bool:
        """True if a short position was liquidated (BUY side = upward pressure)."""
        return self.side == LiquidationSide.BUY


@dataclass
class BookEvent:
    """
    Normalized order book depth snapshot.

    Carries top N bid/ask levels with prices and quantities.
    Includes both exchange timestamp and local receipt timestamps.
    """
    symbol: str
    bids: list[list[float]]          # [[price, qty], ...] top N, best first
    asks: list[list[float]]          # [[price, qty], ...] top N, best first
    timestamp_exchange: int          # Exchange timestamp (milliseconds, wall-clock)
    timestamp_received_ns: int       # Local receipt time (monotonic nanoseconds)
    timestamp_wall_ns: int           # Local receipt time (wall-clock nanoseconds)
    last_update_id: int = 0          # Exchange update ID for gap detection
    is_crossed: bool = False         # True if best_bid >= best_ask
    is_locked: bool = False          # True if best_bid == best_ask

    def __post_init__(self) -> None:
        # Check for crossed/locked book
        if self.bids and self.asks:
            best_bid = self.bids[0][0]
            best_ask = self.asks[0][0]
            if best_bid > best_ask:
                self.is_crossed = True
            elif best_bid == best_ask:
                self.is_locked = True

    @property
    def best_bid(self) -> float | None:
        return self.bids[0][0] if self.bids else None

    @property
    def best_ask(self) -> float | None:
        return self.asks[0][0] if self.asks else None

    @property
    def mid_price(self) -> float | None:
        if self.best_bid is not None and self.best_ask is not None:
            return (self.best_bid + self.best_ask) / 2
        return None

    @property
    def spread(self) -> float | None:
        if self.best_bid is not None and self.best_ask is not None:
            return self.best_ask - self.best_bid
        return None

    @property
    def spread_bps(self) -> float | None:
        """Spread in basis points (fraction of mid price)."""
        mid = self.mid_price
        spr = self.spread
        if mid and mid > 0 and spr is not None:
            return spr / mid
        return None

    def is_stale(self, max_age_ms: int) -> bool:
        """Check if book is older than max_age_ms (using exchange timestamp)."""
        now_wall_ms = time.time_ns() // 1_000_000
        age_ms = now_wall_ms - self.timestamp_exchange
        return age_ms > max_age_ms


@dataclass
class TradeEvent:
    """
    Normalized aggregated trade event.

    Used for reference price and volume tracking.
    """
    symbol: str
    price: float
    quantity: float
    timestamp_exchange: int          # Exchange timestamp (milliseconds, wall-clock)
    timestamp_received_ns: int       # Local receipt time (monotonic nanoseconds)
    timestamp_wall_ns: int           # Local receipt time (wall-clock nanoseconds)
    is_buyer_maker: bool = False     # True if buyer was maker (taker sold)
    trade_id: int = 0


# Convenience factory functions for creating events with timestamps

def make_liquidation_event(
    symbol: str,
    side: str,  # "BUY" or "SELL"
    price: float,
    quantity: float,
    timestamp_exchange: int,
    clock: Any | None = None,
) -> LiquidationEvent:
    """Create LiquidationEvent with timestamps from clock."""
    if clock is None:
        clock = __import__('time')
        recv_ns = clock.perf_counter_ns()
        wall_ns = clock.time_ns()
    else:
        recv_ns = clock.now_ns()
        wall_ns = clock.wall_now_ns()

    liq_side = LiquidationSide(side.upper())
    return LiquidationEvent(
        symbol=symbol,
        side=liq_side,
        price=price,
        quantity=quantity,
        timestamp_exchange=timestamp_exchange,
        timestamp_received_ns=recv_ns,
        timestamp_wall_ns=wall_ns,
    )


def make_book_event(
    symbol: str,
    bids: list[list[float]],
    asks: list[list[float]],
    timestamp_exchange: int,
    last_update_id: int = 0,
    clock: Any | None = None,
) -> BookEvent:
    """Create BookEvent with timestamps from clock."""
    if clock is None:
        import time
        recv_ns = time.perf_counter_ns()
        wall_ns = time.time_ns()
    else:
        recv_ns = clock.now_ns()
        wall_ns = clock.wall_now_ns()

    return BookEvent(
        symbol=symbol,
        bids=bids,
        asks=asks,
        timestamp_exchange=timestamp_exchange,
        timestamp_received_ns=recv_ns,
        timestamp_wall_ns=wall_ns,
        last_update_id=last_update_id,
    )


def make_trade_event(
    symbol: str,
    price: float,
    quantity: float,
    timestamp_exchange: int,
    is_buyer_maker: bool = False,
    trade_id: int = 0,
    clock: Any | None = None,
) -> TradeEvent:
    """Create TradeEvent with timestamps from clock."""
    if clock is None:
        import time
        recv_ns = time.perf_counter_ns()
        wall_ns = time.time_ns()
    else:
        recv_ns = clock.now_ns()
        wall_ns = clock.wall_now_ns()

    return TradeEvent(
        symbol=symbol,
        price=price,
        quantity=quantity,
        timestamp_exchange=timestamp_exchange,
        timestamp_received_ns=recv_ns,
        timestamp_wall_ns=wall_ns,
        is_buyer_maker=is_buyer_maker,
        trade_id=trade_id,
    )