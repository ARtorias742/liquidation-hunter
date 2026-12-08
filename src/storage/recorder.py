"""
Batched SQLite recorder for event logging.

Provides non-blocking batched writes to SQLite with WAL mode,
bounded queue, and dedicated writer task.
"""
from __future__ import annotations

import asyncio
import sqlite3
import time
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from loguru import logger


@dataclass
class RecorderConfig:
    """Configuration for the recorder."""
    db_path: str = "data/trades.db"
    batch_size: int = 100
    flush_interval_ms: int = 100
    max_queue_size: int = 10000
    wal_mode: bool = True


@dataclass
class Record:
    """A single record to write."""
    table: str
    data: dict[str, Any]
    timestamp_ns: int = field(default_factory=lambda: time.perf_counter_ns())


class SQLiteRecorder:
    """
    Batched SQLite recorder with WAL mode and dedicated writer task.

    All writes go through a bounded queue to avoid blocking the event loop.
    A background task batches writes and flushes periodically.
    """

    def __init__(self, config: RecorderConfig | None = None):
        self.config = config or RecorderConfig()
        self._queue: asyncio.Queue = asyncio.Queue(maxsize=self.config.max_queue_size)
        self._writer_task: asyncio.Task | None = None
        self._running = False
        self._db_path = Path(self.config.db_path)
        self._conn: sqlite3.Connection | None = None
        self._init_db()

    def _init_db(self) -> None:
        """Initialize database with WAL mode and tables."""
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self._db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row

        if self.config.wal_mode:
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute("PRAGMA synchronous=NORMAL")

        # Create tables
        self._conn.executescript("""
            CREATE TABLE IF NOT EXISTS signals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp_ns INTEGER NOT NULL,
                timestamp_wall_ns INTEGER NOT NULL,
                symbol TEXT NOT NULL,
                direction TEXT NOT NULL,
                probability_up REAL,
                cascade_ratio REAL,
                ofi REAL,
                lambda_long REAL,
                lambda_short REAL,
                lambda_net REAL,
                edge REAL,
                implied_prob REAL,
                position_size_usdt REAL,
                entry_price REAL,
                reasons TEXT,
                failed_gate TEXT
            );

            CREATE TABLE IF NOT EXISTS fills (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp_ns INTEGER NOT NULL,
                timestamp_wall_ns INTEGER NOT NULL,
                symbol TEXT NOT NULL,
                side TEXT NOT NULL,
                price REAL NOT NULL,
                quantity REAL NOT NULL,
                fee REAL NOT NULL,
                order_id TEXT,
                trade_id TEXT,
                signal_id INTEGER
            );

            CREATE TABLE IF NOT EXISTS positions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                symbol TEXT NOT NULL,
                side TEXT NOT NULL,
                entry_price REAL NOT NULL,
                quantity REAL NOT NULL,
                entry_time_ns INTEGER NOT NULL,
                entry_time_wall_ns INTEGER NOT NULL,
                stop_loss REAL,
                take_profit REAL,
                exit_price REAL,
                exit_time_ns INTEGER,
                exit_time_wall_ns INTEGER,
                realized_pnl REAL,
                exit_reason TEXT,
                is_open INTEGER DEFAULT 1
            );

            CREATE TABLE IF NOT EXISTS equity_curve (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp_ns INTEGER NOT NULL,
                timestamp_wall_ns INTEGER NOT NULL,
                equity REAL NOT NULL,
                daily_pnl REAL NOT NULL,
                drawdown REAL NOT NULL
            );

            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp_ns INTEGER NOT NULL,
                timestamp_wall_ns INTEGER NOT NULL,
                event_type TEXT NOT NULL,
                symbol TEXT,
                data TEXT
            );

            CREATE TABLE IF NOT EXISTS rejections (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp_ns INTEGER NOT NULL,
                timestamp_wall_ns INTEGER NOT NULL,
                symbol TEXT NOT NULL,
                rejection_type TEXT NOT NULL,
                reason TEXT NOT NULL,
                details TEXT
            );

            CREATE INDEX IF NOT EXISTS idx_signals_symbol_time ON signals(symbol, timestamp_ns);
            CREATE INDEX IF NOT EXISTS idx_fills_symbol_time ON fills(symbol, timestamp_ns);
            CREATE INDEX IF NOT EXISTS idx_positions_symbol ON positions(symbol);
            CREATE INDEX IF NOT EXISTS idx_equity_time ON equity_curve(timestamp_ns);
            CREATE INDEX IF NOT EXISTS idx_events_type_time ON events(event_type, timestamp_ns);
            CREATE INDEX IF NOT EXISTS idx_rejections_symbol_time ON rejections(symbol, timestamp_ns);
        """)
        self._conn.commit()

    async def start(self) -> None:
        """Start the background writer task."""
        if self._writer_task is not None:
            return
        self._running = True
        self._writer_task = asyncio.create_task(self._writer_loop())
        logger.info("SQLite recorder started")

    async def stop(self) -> None:
        """Stop the writer task and flush remaining records."""
        self._running = False
        if self._writer_task:
            # Wait for queue to drain
            await self._queue.join()
            self._writer_task.cancel()
            try:
                await self._writer_task
            except asyncio.CancelledError:
                pass
        # Final flush
        await self._flush_batch()
        if self._conn:
            self._conn.close()
            self._conn = None
        logger.info("SQLite recorder stopped")

    def record_signal(
        self,
        symbol: str,
        direction: str,
        probability_up: float,
        cascade_ratio: float,
        ofi: float,
        lambda_long: float,
        lambda_short: float,
        lambda_net: float,
        edge: float,
        implied_prob: float,
        position_size_usdt: float,
        entry_price: float,
        reasons: list[str],
        failed_gate: str | None = None,
        timestamp_ns: int | None = None,
        timestamp_wall_ns: int | None = None,
    ) -> None:
        """Record a signal evaluation (including rejections)."""
        ts_ns = timestamp_ns or time.perf_counter_ns()
        ts_wall = timestamp_wall_ns or time.time_ns()
        self._queue.put_nowait(Record(
            table="signals",
            data={
                "timestamp_ns": ts_ns,
                "timestamp_wall_ns": ts_wall,
                "symbol": symbol,
                "direction": direction,
                "probability_up": probability_up,
                "cascade_ratio": cascade_ratio,
                "ofi": ofi,
                "lambda_long": lambda_long,
                "lambda_short": lambda_short,
                "lambda_net": lambda_net,
                "edge": edge,
                "implied_prob": implied_prob,
                "position_size_usdt": position_size_usdt,
                "entry_price": entry_price,
                "reasons": str(reasons),
                "failed_gate": failed_gate or "",
            }
        ))

    def record_fill(
        self,
        symbol: str,
        side: str,
        price: float,
        quantity: float,
        fee: float,
        order_id: str,
        trade_id: str,
        signal_id: int | None = None,
        timestamp_ns: int | None = None,
        timestamp_wall_ns: int | None = None,
    ) -> None:
        """Record a fill/execution."""
        ts_ns = timestamp_ns or time.perf_counter_ns()
        ts_wall = timestamp_wall_ns or time.time_ns()
        self._queue.put_nowait(Record(
            table="fills",
            data={
                "timestamp_ns": ts_ns,
                "timestamp_wall_ns": ts_wall,
                "symbol": symbol,
                "side": side,
                "price": price,
                "quantity": quantity,
                "fee": fee,
                "order_id": order_id,
                "trade_id": trade_id,
                "signal_id": signal_id,
            }
        ))

    def record_position_open(
        self,
        symbol: str,
        side: str,
        entry_price: float,
        quantity: float,
        stop_loss: float | None = None,
        take_profit: float | None = None,
        timestamp_ns: int | None = None,
        timestamp_wall_ns: int | None = None,
    ) -> None:
        """Record a new position opening."""
        ts_ns = timestamp_ns or time.perf_counter_ns()
        ts_wall = timestamp_wall_ns or time.time_ns()
        self._queue.put_nowait(Record(
            table="positions",
            data={
                "timestamp_ns": ts_ns,
                "timestamp_wall_ns": ts_wall,
                "symbol": symbol,
                "side": side,
                "entry_price": entry_price,
                "quantity": quantity,
                "entry_time_ns": ts_ns,
                "entry_time_wall_ns": ts_wall,
                "stop_loss": stop_loss,
                "take_profit": take_profit,
                "is_open": 1,
            }
        ))

    def record_position_close(
        self,
        symbol: str,
        exit_price: float,
        realized_pnl: float,
        exit_reason: str,
        timestamp_ns: int | None = None,
        timestamp_wall_ns: int | None = None,
    ) -> None:
        """Record a position closing (updates existing open position)."""
        # This is a special case - we need to UPDATE, not INSERT
        ts_ns = timestamp_ns or time.perf_counter_ns()
        ts_wall = timestamp_wall_ns or time.time_ns()
        self._queue.put_nowait(Record(
            table="positions_update",
            data={
                "symbol": symbol,
                "exit_price": exit_price,
                "exit_time_ns": ts_ns,
                "exit_time_wall_ns": ts_wall,
                "realized_pnl": realized_pnl,
                "exit_reason": exit_reason,
                "is_open": 0,
            }
        ))

    def record_equity(
        self,
        equity: float,
        daily_pnl: float,
        drawdown: float,
        timestamp_ns: int | None = None,
        timestamp_wall_ns: int | None = None,
    ) -> None:
        """Record equity curve point."""
        ts_ns = timestamp_ns or time.perf_counter_ns()
        ts_wall = timestamp_wall_ns or time.time_ns()
        self._queue.put_nowait(Record(
            table="equity_curve",
            data={
                "timestamp_ns": ts_ns,
                "timestamp_wall_ns": ts_wall,
                "equity": equity,
                "daily_pnl": daily_pnl,
                "drawdown": drawdown,
            }
        ))

    def record_event(
        self,
        event_type: str,
        symbol: str | None = None,
        data: dict | None = None,
        timestamp_ns: int | None = None,
        timestamp_wall_ns: int | None = None,
    ) -> None:
        """Record a generic event."""
        ts_ns = timestamp_ns or time.perf_counter_ns()
        ts_wall = timestamp_wall_ns or time.time_ns()
        import json
        self._queue.put_nowait(Record(
            table="events",
            data={
                "timestamp_ns": ts_ns,
                "timestamp_wall_ns": ts_wall,
                "event_type": event_type,
                "symbol": symbol or "",
                "data": json.dumps(data) if data else "",
            }
        ))

    def record_rejection(
        self,
        symbol: str,
        rejection_type: str,
        reason: str,
        details: str | None = None,
        timestamp_ns: int | None = None,
        timestamp_wall_ns: int | None = None,
    ) -> None:
        """Record a trade rejection (failed gate)."""
        ts_ns = timestamp_ns or time.perf_counter_ns()
        ts_wall = timestamp_wall_ns or time.time_ns()
        self._queue.put_nowait(Record(
            table="rejections",
            data={
                "timestamp_ns": ts_ns,
                "timestamp_wall_ns": ts_wall,
                "symbol": symbol,
                "rejection_type": rejection_type,
                "reason": reason,
                "details": details or "",
            }
        ))

    async def _writer_loop(self) -> None:
        """Background task that batches and writes records."""
        batch: list[Record] = []
        last_flush = time.monotonic()

        while self._running:
            try:
                # Wait for next record with timeout
                record = await asyncio.wait_for(
                    self._queue.get(),
                    timeout=self.config.flush_interval_ms / 1000.0
                )
                batch.append(record)
                self._queue.task_done()

            except TimeoutError:
                pass  # Timeout reached, flush if we have data

            # Flush if batch is full or interval elapsed
            now = time.monotonic()
            if (len(batch) >= self.config.batch_size or
                (batch and (now - last_flush) * 1000 >= self.config.flush_interval_ms)):
                await self._flush_batch(batch)
                batch.clear()
                last_flush = now

        # Final flush on shutdown
        if batch:
            await self._flush_batch(batch)

    async def _flush_batch(self, batch: list[Record] | None = None) -> None:
        """Flush a batch of records to SQLite."""
        if not self._conn:
            return

        records = batch if batch is not None else []
        # Drain queue if no batch provided
        if not records:
            while True:
                try:
                    records.append(self._queue.get_nowait())
                    self._queue.task_done()
                except asyncio.QueueEmpty:
                    break

        if not records:
            return

        try:
            # Group by table for batch inserts
            by_table: dict[str, list[dict]] = {}
            for rec in records:
                if rec.table not in by_table:
                    by_table[rec.table] = []
                by_table[rec.table].append(rec.data)

            # Execute batch inserts
            for table, rows in by_table.items():
                if table == "positions_update":
                    # Special handling for position updates
                    for row in rows:
                        self._conn.execute("""
                            UPDATE positions
                            SET exit_price = ?, exit_time_ns = ?, exit_time_wall_ns = ?,
                                realized_pnl = ?, exit_reason = ?, is_open = ?
                            WHERE symbol = ? AND is_open = 1
                            ORDER BY entry_time_ns DESC LIMIT 1
                        """, (
                            row["exit_price"], row["exit_time_ns"], row["exit_time_wall_ns"],
                            row["realized_pnl"], row["exit_reason"], row["is_open"],
                            row["symbol"]
                        ))
                else:
                    if not rows:
                        continue
                    columns = list(rows[0].keys())
                    placeholders = ", ".join(["?"] * len(columns))
                    cols_str = ", ".join(columns)
                    sql = f"INSERT INTO {table} ({cols_str}) VALUES ({placeholders})"
                    self._conn.executemany(sql, [tuple(r[c] for c in columns) for r in rows])

            self._conn.commit()

        except Exception as e:  # noqa: BLE001
            logger.error(f"Recorder flush error: {e}")
            try:
                self._conn.rollback()
            except Exception:  # noqa: BLE001, S110
                pass


@asynccontextmanager
async def create_recorder(config: RecorderConfig | None = None) -> AsyncGenerator[SQLiteRecorder, None]:
    """Context manager for recorder lifecycle."""
    recorder = SQLiteRecorder(config)
    await recorder.start()
    try:
        yield recorder
    finally:
        await recorder.stop()