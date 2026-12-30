"""
Feed replay module for deterministic historical simulation.

Replays recorded market data (liquidations, depth, trades) from JSONL or SQLite
using a ReplayClock for exact time reproduction.
"""
from __future__ import annotations

import asyncio
import json
import sqlite3
from collections.abc import Callable
from pathlib import Path
from typing import Any

from src.clock import Clock, ReplayClock
from src.feeds.base import (
    BookEvent,
    LiquidationEvent,
    TradeEvent,
    make_book_event,
    make_liquidation_event,
    make_trade_event,
)


class ReplayFeed:
    """
    Replays recorded market data events in timestamp order.

    Supports both JSONL (one JSON per line) and SQLite databases.
    Uses ReplayClock for deterministic time advancement.
    """

    def __init__(
        self,
        source: str | Path,
        clock: Clock | None = None,
        speed_factor: float = 1.0,
        max_gap_s: float = 60.0,
    ):
        """
        Args:
            source: Path to JSONL file or SQLite database
            clock: ReplayClock instance (created if not provided)
            speed_factor: Replay speed (1.0 = real-time, >1 = faster)
            max_gap_s: Maximum allowed gap between events before warning
        """
        self.source = Path(source)
        self.clock = clock or ReplayClock()
        if hasattr(self.clock, 'set_speed'):
            self.clock.set_speed(speed_factor)
        self.max_gap_s = max_gap_s
        self._last_event_time_ns: int | None = None
        self._event_count = 0

    async def replay(
        self,
        on_liquidation: Callable[[LiquidationEvent], Any] | None = None,
        on_depth: Callable[[BookEvent], Any] | None = None,
        on_trade: Callable[[TradeEvent], Any] | None = None,
    ) -> None:
        """Replay all events in timestamp order."""
        print(f"DEBUG replay: Source={self.source}, suffix={self.source.suffix}")
        if self.source.suffix == ".jsonl":
            print("DEBUG replay: Using JSONL path")
            await self._replay_jsonl(on_liquidation, on_depth, on_trade)
        elif self.source.suffix in (".db", ".sqlite", ".sqlite3"):
            print("DEBUG replay: Using SQLite path")
            await self._replay_sqlite(on_liquidation, on_depth, on_trade)
        else:
            raise ValueError(f"Unsupported file format: {self.source.suffix}")

    async def _replay_jsonl(
        self,
        on_liquidation: Callable[[LiquidationEvent], Any] | None = None,
        on_depth: Callable[[BookEvent], Any] | None = None,
        on_trade: Callable[[TradeEvent], Any] | None = None,
    ) -> None:
        """Replay events from JSONL file."""

        def _load_jsonl() -> list[dict]:
            local_events = []
            with open(self.source, "r") as f:
                for i, line in enumerate(f):
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        data = json.loads(line)
                        local_events.append(data)
                    except json.JSONDecodeError as e:
                        print(f"Warning: Failed to parse line {i}: {e}")
                        continue
            print(f"DEBUG _load_jsonl: Loaded {len(local_events)} events")
            return local_events

        print("DEBUG _replay_jsonl: Loading events...")
        events = await asyncio.to_thread(_load_jsonl)
        print(f"DEBUG _replay_jsonl: Loaded {len(events)} events, sorting...")

        # Sort by exchange timestamp, then by local timestamp, then by event type for consistency
        # Event type order: liquidation (0) -> depth (1) -> trade (2) to process signals in logical order
        type_order = {"liquidation": 0, "depth": 1, "trade": 2}
        events.sort(key=lambda e: (
            e.get("timestamp_exchange", 0),
            e.get("timestamp_local", 0),
            type_order.get(e.get("type", ""), 99)
        ))

        # Ensure monotonic timestamps by adjusting any that go backwards
        last_ts = 0
        for i, data in enumerate(events):
            ts = data.get("timestamp_exchange", 0)
            if ts < last_ts:
                print(f"DEBUG: Fixing timestamp at index {i}: {ts} -> {last_ts}")
                data["timestamp_exchange"] = last_ts
            else:
                last_ts = ts

        # Replay in order
        for data in events:
            await self._process_event(data, on_liquidation, on_depth, on_trade)

    async def _replay_sqlite(
        self,
        on_liquidation: Callable[[LiquidationEvent], Any] | None = None,
        on_depth: Callable[[BookEvent], Any] | None = None,
        on_trade: Callable[[TradeEvent], Any] | None = None,
    ) -> None:
        """Replay events from SQLite database."""
        conn = sqlite3.connect(self.source)
        conn.row_factory = sqlite3.Row

        try:
            # Query all events in timestamp order with type ordering
            rows = conn.execute("""
                SELECT 'liquidation' as type, * FROM liquidations
                UNION ALL
                SELECT 'depth' as type, * FROM depth_events
                UNION ALL
                SELECT 'trade' as type, * FROM trade_events
                ORDER BY timestamp_exchange ASC,
                    CASE type WHEN 'liquidation' THEN 0 WHEN 'depth' THEN 1 WHEN 'trade' THEN 2 ELSE 99 END
            """).fetchall()

            for row in rows:
                data = dict(row)
                event_type = data.pop("type")
                await self._process_event(data, on_liquidation, on_depth, on_trade, event_type)
        finally:
            conn.close()

    async def _process_event(
        self,
        data: dict,
        on_liquidation: Callable[[LiquidationEvent], Any] | None = None,
        on_depth: Callable[[BookEvent], Any] | None = None,
        on_trade: Callable[[TradeEvent], Any] | None = None,
        event_type: str | None = None,
    ) -> None:
        """Process a single event, advancing clock and calling handlers."""
        if event_type is None:
            event_type = data.get("type", data.get("event_type", "unknown"))

        # Get exchange timestamp
        exch_ts_ms = data.get("timestamp_exchange", 0)
        if exch_ts_ms == 0:
            return

        # Advance replay clock
        exch_ts_ns = exch_ts_ms * 1_000_000
        print(f"DEBUG _process_event: type={event_type}, ts={exch_ts_ms}")
        if hasattr(self.clock, 'set_time'):
            self.clock.set_time(exch_ts_ns)

        # Check for feed gaps
        if self._last_event_time_ns is not None:
            gap_s = (exch_ts_ns - self._last_event_time_ns) / 1e9
            if gap_s > self.max_gap_s:
                print(f"Warning: Feed gap detected: {gap_s:.1f}s between events")
        self._last_event_time_ns = exch_ts_ns

        # Create and dispatch event
        try:
            if event_type == "liquidation":
                event = self._make_liquidation(data)
                print(f"DEBUG LIQUIDATION: {event.symbol} side={event.side} qty={event.quantity} on_liquidation={on_liquidation is not None}")
                if on_liquidation:
                    print(f"DEBUG: Calling on_liquidation callback")
                    await self._safe_call(on_liquidation, event)
                else:
                    print("DEBUG: on_liquidation is None!")
            elif event_type == "depth":
                event = self._make_depth(data)
                if on_depth:
                    await self._safe_call(on_depth, event)
            elif event_type == "trade":
                event = self._make_trade(data)
                if on_trade:
                    await self._safe_call(on_trade, event)

            self._event_count += 1

        except Exception as e:  # noqa: BLE001
            print(f"Error processing event: {e}")

    def _make_liquidation(self, data: dict) -> LiquidationEvent:
        """Create LiquidationEvent from replay data."""
        print(f"DEBUG _make_liquidation: {data.get('symbol')} side={data.get('side')}")
        event = make_liquidation_event(
            symbol=data["symbol"],
            side=data["side"],
            price=data["price"],
            quantity=data["quantity"],
            timestamp_exchange=data["timestamp_exchange"],
            clock=self.clock,
        )
        # Add timestamp_local for compatibility with Binance WS callbacks
        event.timestamp_local = event.timestamp_received_ns
        return event

    def _make_depth(self, data: dict) -> BookEvent:
        """Create BookEvent from replay data."""
        event = make_book_event(
            symbol=data["symbol"],
            bids=data["bids"],
            asks=data["asks"],
            timestamp_exchange=data["timestamp_exchange"],
            last_update_id=data.get("last_update_id", 0),
            clock=self.clock,
        )
        # Add timestamp_local for compatibility with Binance WS callbacks
        event.timestamp_local = event.timestamp_received_ns
        return event

    def _make_trade(self, data: dict) -> TradeEvent:
        """Create TradeEvent from replay data."""
        event = make_trade_event(
            symbol=data["symbol"],
            price=data["price"],
            quantity=data["quantity"],
            timestamp_exchange=data["timestamp_exchange"],
            is_buyer_maker=data.get("is_buyer_maker", False),
            trade_id=data.get("trade_id", 0),
            clock=self.clock,
        )
        # Add timestamp_local for compatibility with Binance WS callbacks
        event.timestamp_local = event.timestamp_received_ns
        return event

    async def _safe_call(self, callback: Callable, *args) -> None:
        """Safely execute callback, handling both sync and async functions."""
        if asyncio.iscoroutinefunction(callback):
            await callback(*args)
        else:
            callback(*args)


class TickRecorder:
    """
    Records live market data events to JSONL or SQLite for later replay.

    Thread-safe batched writes with configurable flush interval.
    """

    def __init__(
        self,
        output_path: str | Path,
        flush_interval: int = 100,
        use_sqlite: bool = False,
    ):
        """
        Args:
            output_path: Path to output file (.jsonl or .db)
            flush_interval: Number of events before flushing to disk
            use_sqlite: If True, write to SQLite; otherwise JSONL
        """
        self.output_path = Path(output_path)
        self.flush_interval = flush_interval
        self.use_sqlite = use_sqlite
        self._buffer: list[dict] = []
        self._conn: sqlite3.Connection | None = None

        if use_sqlite:
            self._init_sqlite()

    def _init_sqlite(self) -> None:
        """Initialize SQLite database with tables."""
        self.output_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.output_path)
        self._conn.execute("""
            CREATE TABLE IF NOT EXISTS liquidations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                symbol TEXT NOT NULL,
                side TEXT NOT NULL,
                price REAL NOT NULL,
                quantity REAL NOT NULL,
                timestamp_exchange INTEGER NOT NULL,
                notional_usd REAL,
                size_weight REAL
            )
        """)
        self._conn.execute("""
            CREATE TABLE IF NOT EXISTS depth_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                symbol TEXT NOT NULL,
                bids TEXT NOT NULL,
                asks TEXT NOT NULL,
                timestamp_exchange INTEGER NOT NULL,
                last_update_id INTEGER
            )
        """)
        self._conn.execute("""
            CREATE TABLE IF NOT EXISTS trade_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                symbol TEXT NOT NULL,
                price REAL NOT NULL,
                quantity REAL NOT NULL,
                timestamp_exchange INTEGER NOT NULL,
                is_buyer_maker INTEGER,
                trade_id INTEGER
            )
        """)
        self._conn.execute("CREATE INDEX IF NOT EXISTS idx_liq_time ON liquidations(timestamp_exchange)")
        self._conn.execute("CREATE INDEX IF NOT EXISTS idx_depth_time ON depth_events(timestamp_exchange)")
        self._conn.execute("CREATE INDEX IF NOT EXISTS idx_trade_time ON trade_events(timestamp_exchange)")

    def record_liquidation(self, event: LiquidationEvent) -> None:
        """Record a liquidation event."""
        data = {
            "event_type": "liquidation",
            "symbol": event.symbol,
            "side": event.side.value,
            "price": event.price,
            "quantity": event.quantity,
            "timestamp_exchange": event.timestamp_exchange,
            "notional_usd": event.notional_usd,
            "size_weight": event.size_weight,
        }
        self._buffer.append(data)
        if len(self._buffer) >= self.flush_interval:
            self.flush()

    def record_depth(self, event: BookEvent) -> None:
        """Record a depth event."""
        data = {
            "event_type": "depth",
            "symbol": event.symbol,
            "bids": event.bids,
            "asks": event.asks,
            "timestamp_exchange": event.timestamp_exchange,
            "last_update_id": event.last_update_id,
        }
        self._buffer.append(data)
        if len(self._buffer) >= self.flush_interval:
            self.flush()

    def record_trade(self, event: TradeEvent) -> None:
        """Record a trade event."""
        data = {
            "event_type": "trade",
            "symbol": event.symbol,
            "price": event.price,
            "quantity": event.quantity,
            "timestamp_exchange": event.timestamp_exchange,
            "is_buyer_maker": event.is_buyer_maker,
            "trade_id": event.trade_id,
        }
        self._buffer.append(data)
        if len(self._buffer) >= self.flush_interval:
            self.flush()

    def flush(self) -> None:
        """Flush buffer to disk."""
        if not self._buffer:
            return

        if self.use_sqlite and self._conn:
            self._flush_sqlite()
        else:
            self._flush_jsonl()

        self._buffer.clear()

    def _flush_jsonl(self) -> None:
        """Write buffered events to JSONL file."""
        self.output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.output_path, "a") as f:
            f.writelines(json.dumps(event) + "\n" for event in self._buffer)

    def _flush_sqlite(self) -> None:
        """Write buffered events to SQLite database."""
        if not self._conn:
            return

        import json
        liq_data = []
        depth_data = []
        trade_data = []

        for event in self._buffer:
            if event["event_type"] == "liquidation":
                liq_data.append((
                    event["symbol"], event["side"], event["price"], event["quantity"],
                    event["timestamp_exchange"], event.get("notional_usd", 0),
                    event.get("size_weight", 0)
                ))
            elif event["event_type"] == "depth":
                depth_data.append((
                    event["symbol"], json.dumps(event["bids"]), json.dumps(event["asks"]),
                    event["timestamp_exchange"], event.get("last_update_id", 0)
                ))
            elif event["event_type"] == "trade":
                trade_data.append((
                    event["symbol"], event["price"], event["quantity"],
                    event["timestamp_exchange"],
                    int(event.get("is_buyer_maker", False)),
                    event.get("trade_id", 0)
                ))

        if liq_data:
            self._conn.executemany(
                "INSERT INTO liquidations (symbol, side, price, quantity, timestamp_exchange, notional_usd, size_weight) VALUES (?, ?, ?, ?, ?, ?, ?)",
                liq_data
            )
        if depth_data:
            self._conn.executemany(
                "INSERT INTO depth_events (symbol, bids, asks, timestamp_exchange, last_update_id) VALUES (?, ?, ?, ?, ?)",
                depth_data
            )
        if trade_data:
            self._conn.executemany(
                "INSERT INTO trade_events (symbol, price, quantity, timestamp_exchange, is_buyer_maker, trade_id) VALUES (?, ?, ?, ?, ?, ?)",
                trade_data
            )

        self._conn.commit()

    def close(self) -> None:
        """Flush remaining events and close connections."""
        self.flush()
        if self._conn:
            self._conn.close()
            self._conn = None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()


async def replay_file(
    file_path: str | Path,
    on_liquidation: Callable[[LiquidationEvent], Any] | None = None,
    on_depth: Callable[[BookEvent], Any] | None = None,
    on_trade: Callable[[TradeEvent], Any] | None = None,
    speed_factor: float = 1.0,
    max_gap_s: float = 60.0,
) -> None:
    """Convenience function to replay a file."""
    clock = ReplayClock()
    clock.set_speed(speed_factor)
    feed = ReplayFeed(file_path, clock=clock, speed_factor=speed_factor, max_gap_s=max_gap_s)
    await feed.replay(on_liquidation, on_depth, on_trade)