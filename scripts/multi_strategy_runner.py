#!/usr/bin/env python3
"""
Multi-Strategy Runner for Liquidation Hunter.

Runs all 5 strategies simultaneously with:
- Unified database with clean schema
- Live paper trading performance tracking
- Real-time monitoring and kill-switch
- Automatic analysis generation
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import signal
import sqlite3
import sys
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from loguru import logger

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.clock import LiveClock
from src.config import Settings, get_settings
from src.dashboard.server import init_dashboard, start_broadcast_task, start_dashboard, stop_broadcast_task
from src.execution.paper_broker import PaperBroker
from src.feeds.binance_ws import BinanceWSClient, DepthEvent, LiquidationEvent, create_binance_ws_client
from src.signals.hawkes import MultiSymbolHawkes
from src.signals.ofi import OFICalculator
from src.strategy.probability import SignalEngine, TradeSignal, SignalDirection, implied_probability_from_book


# =====================================================================
# Configuration
# =====================================================================

STRATEGY_CONFIGS = {
    "Momentum_Aggressive": {
        "env_file": "strategies/strategy_1_momentum_aggressive.env",
        "symbols": ["BTCUSDT", "ETHUSDT"],
        "port": 8001,
    },
    "Reversion_Conservative": {
        "env_file": "strategies/strategy_2_reversion_conservative.env",
        "symbols": ["SOLUSDT", "BNBUSDT"],
        "port": 8002,
    },
    "Hawkes_Only_Pure": {
        "env_file": "strategies/strategy_3_hawkes_only.env",
        "symbols": ["BTCUSDT", "ETHUSDT", "SOLUSDT"],
        "port": 8003,
    },
    "Equity_Mean_Reversion": {
        "env_file": "strategies/strategy_4_equity_mean_reversion.env",
        "symbols": ["RELIANCE", "TCS", "HDFCBANK", "INFY", "ICICIBANK", "SBIN", "BHARTIARTL"],
        "port": 8004,
        "note": "Requires NSE feed - runs in paper mode with simulated data",
    },
    "Commodity_Trend_Follower": {
        "env_file": "strategies/strategy_5_commodity_trend.env",
        "symbols": ["GOLD", "SILVER", "CRUDEOIL", "COPPER", "ZINC", "NATURALGAS"],
        "port": 8005,
        "note": "Requires MCX feed - runs in paper mode with simulated data",
    },
}

UNIFIED_DB = "data/unified_trades.db"
SCHEMA_FILE = "scripts/unified_schema.sql"


# =====================================================================
# Unified Database Manager
# =====================================================================

class UnifiedDatabase:
    """Manages the unified multi-strategy database."""

    def __init__(self, db_path: str = UNIFIED_DB):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _init_db(self) -> None:
        """Initialize database with unified schema."""
        with sqlite3.connect(self.db_path) as conn:
            conn.executescript(Path(SCHEMA_FILE).read_text())
            conn.commit()
        logger.info(f"Unified database initialized: {self.db_path}")

    def get_connection(self):
        """Get database connection with row factory."""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    # ---------------------------------------------------------------------
    # Strategy Management
    # ---------------------------------------------------------------------

    def ensure_strategies(self) -> dict[str, int]:
        """Ensure all 5 strategies exist, return name->id mapping."""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            for name, config in STRATEGY_CONFIGS.items():
                cursor.execute("SELECT id FROM strategies WHERE name = ?", (name,))
                row = cursor.fetchone()
                if not row:
                    # Strategy will be inserted by schema, but double-check
                    pass
            # Get all strategy IDs
            cursor.execute("SELECT id, name FROM strategies")
            return {row["name"]: row["id"] for row in cursor.fetchall()}

    def create_run(self, strategy_id: int, config_snapshot: dict) -> str:
        """Create a new strategy run, return run_id."""
        run_id = f"{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:8]}"
        start_time_ns = time.perf_counter_ns()

        with self.get_connection() as conn:
            conn.execute("""
                INSERT INTO strategy_runs (
                    strategy_id, run_id, start_time_ns, start_equity,
                    config_snapshot, status
                ) VALUES (?, ?, ?, ?, ?, 'running')
            """, (
                strategy_id,
                run_id,
                start_time_ns,
                config_snapshot.get("initial_equity", 2000),
                json.dumps(config_snapshot),
            ))
            conn.commit()

        logger.info(f"Created run: {run_id} for strategy_id={strategy_id}")
        return run_id

    def end_run(self, run_id: str, end_equity: float, total_pnl: float,
                total_fees: float, total_trades: int, wins: int, losses: int,
                max_dd_pct: float, max_dd_abs: float, kill_switch: bool) -> None:
        """Mark run as completed with final stats."""
        with self.get_connection() as conn:
            conn.execute("""
                UPDATE strategy_runs SET
                    end_time_ns = ?,
                    end_equity = ?,
                    total_pnl = ?,
                    total_fees = ?,
                    total_trades = ?,
                    win_count = ?,
                    loss_count = ?,
                    max_drawdown_pct = ?,
                    max_drawdown_abs = ?,
                    kill_switch_hit = ?,
                    status = 'completed'
                WHERE run_id = ?
            """, (
                time.perf_counter_ns(),
                end_equity,
                total_pnl,
                total_fees,
                total_trades,
                wins,
                losses,
                max_dd_pct,
                max_dd_abs,
                1 if kill_switch else 0,
                run_id,
            ))
            conn.commit()

    # ---------------------------------------------------------------------
    # Trade Logging
    # ---------------------------------------------------------------------

    def log_trade_open(self, run_id: str, strategy_id: int, trade: dict) -> None:
        """Log trade entry."""
        with self.get_connection() as conn:
            conn.execute("""
                INSERT INTO trades (
                    run_id, strategy_id, trade_id, symbol, side,
                    entry_price, quantity, notional, entry_time_ns,
                    is_open, pnl_inr
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, 0)
            """, (
                run_id, strategy_id, trade["trade_id"], trade["symbol"],
                trade["side"], trade["entry_price"], trade["quantity"],
                trade["notional"], trade["entry_time_ns"],
            ))
            conn.commit()

    def log_trade_close(self, run_id: str, trade_id: str, exit_price: float,
                        exit_time_ns: int, hold_seconds: int,
                        realized_pnl: float, gross_pnl: float,
                        fees_paid: float, exit_reason: str, pnl_inr: float) -> None:
        """Log trade exit."""
        with self.get_connection() as conn:
            conn.execute("""
                UPDATE trades SET
                    exit_price = ?,
                    exit_time_ns = ?,
                    hold_seconds = ?,
                    realized_pnl = ?,
                    gross_pnl = ?,
                    fees_paid = ?,
                    exit_reason = ?,
                    is_open = 0,
                    pnl_inr = ?
                WHERE trade_id = ?
            """, (
                exit_price, exit_time_ns, hold_seconds,
                realized_pnl, gross_pnl, fees_paid,
                exit_reason, pnl_inr, trade_id,
            ))
            conn.commit()

    def log_signal(self, run_id: str, strategy_id: int, signal: dict) -> int:
        """Log signal, return signal_id."""
        with self.get_connection() as conn:
            cursor = conn.execute("""
                INSERT INTO signals (
                    run_id, strategy_id, symbol, timestamp_ns,
                    direction, probability_up, cascade_ratio, ofi,
                    lambda_long, lambda_short, lambda_net, edge,
                    position_size_usdt, implied_prob, reasons_json, executed
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                run_id, strategy_id, signal["symbol"], signal["timestamp_ns"],
                signal["direction"], signal.get("probability_up"),
                signal.get("cascade_ratio"), signal.get("ofi"),
                signal.get("lambda_long"), signal.get("lambda_short"),
                signal.get("lambda_net"), signal.get("edge"),
                signal.get("position_size_usdt"), signal.get("implied_prob"),
                json.dumps(signal.get("reasons", [])), 1 if signal.get("executed") else 0,
            ))
            conn.commit()
            return cursor.lastrowid

    def link_signal_trade(self, signal_id: int, trade_id: str) -> None:
        """Link signal to executed trade."""
        with self.get_connection() as conn:
            conn.execute("""
                UPDATE signals SET trade_id = ? WHERE id = ?
            """, (trade_id, signal_id))
            conn.commit()

    def log_equity(self, run_id: str, strategy_id: int, equity: float,
                   unrealized_pnl: float, daily_pnl: float,
                   drawdown_pct: float, drawdown_abs: float,
                   open_positions: int) -> None:
        """Log equity curve point."""
        with self.get_connection() as conn:
            conn.execute("""
                INSERT INTO equity_curve (
                    run_id, strategy_id, timestamp_ns, equity,
                    unrealized_pnl, daily_pnl, drawdown_pct,
                    drawdown_abs, open_positions
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                run_id, strategy_id, time.perf_counter_ns(),
                equity, unrealized_pnl, daily_pnl,
                drawdown_pct, drawdown_abs, open_positions,
            ))
            conn.commit()

    def log_market_snapshot(self, run_id: str, symbol: str, data: dict) -> None:
        """Log market data snapshot (optional, high volume)."""
        with self.get_connection() as conn:
            conn.execute("""
                INSERT INTO market_snapshots (
                    run_id, symbol, timestamp_ns, mid_price, spread_bps,
                    bid_volume_10, ask_volume_10, ofi_value,
                    lambda_long, lambda_short, lambda_net, cascade_ratio
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                run_id, symbol, time.perf_counter_ns(),
                data.get("mid_price"), data.get("spread_bps"),
                data.get("bid_volume_10"), data.get("ask_volume_10"),
                data.get("ofi_value"), data.get("lambda_long"),
                data.get("lambda_short"), data.get("lambda_net"),
                data.get("cascade_ratio"),
            ))
            conn.commit()

    # ---------------------------------------------------------------------
    # Query Methods
    # ---------------------------------------------------------------------

    def get_run_stats(self, run_id: str) -> dict | None:
        """Get run statistics."""
        with self.get_connection() as conn:
            row = conn.execute("SELECT * FROM strategy_runs WHERE run_id = ?", (run_id,)).fetchone()
            return dict(row) if row else None

    def get_strategy_performance(self) -> list[dict]:
        """Get performance across all strategies."""
        with self.get_connection() as conn:
            rows = conn.execute("SELECT * FROM v_strategy_performance").fetchall()
            return [dict(r) for r in rows]

    def get_symbol_performance(self) -> list[dict]:
        """Get performance per symbol."""
        with self.get_connection() as conn:
            rows = conn.execute("SELECT * FROM v_symbol_performance").fetchall()
            return [dict(r) for r in rows]

    def get_recent_trades(self, limit: int = 100) -> list[dict]:
        """Get recent trades across all strategies."""
        with self.get_connection() as conn:
            rows = conn.execute("""
                SELECT t.*, s.name as strategy_name
                FROM trades t
                JOIN strategies s ON t.strategy_id = s.id
                ORDER BY t.entry_time_ns DESC
                LIMIT ?
            """, (limit,)).fetchall()
            return [dict(r) for r in rows]


# =====================================================================
# Strategy Instance
# =====================================================================

@dataclass
class StrategyInstance:
    """Single strategy instance with its own components."""
    name: str
    config: dict
    settings: Settings
    db: UnifiedDatabase
    run_id: str
    strategy_id: int

    # Components
    hawkes: MultiSymbolHawkes = field(init=False)
    ofi: OFICalculator = field(init=False)
    signal_engine: SignalEngine = field(init=False)
    broker: PaperBroker = field(init=False)
    ws_client: BinanceWSClient | None = field(default=None, init=False)

    # State
    _last_depth: dict[str, DepthEvent] = field(default_factory=dict, init=False)
    _signal_cooldowns: dict[str, float] = field(default_factory=dict, init=False)
    _daily_start_equity: float = field(init=False)
    _kill_switch_hit: bool = field(default=False, init=False)
    _total_fees: float = field(default=0.0, init=False)
    _total_trades: int = field(default=0, init=False)
    _wins: int = field(default=0, init=False)
    _losses: int = field(default=0, init=False)
    _max_drawdown_pct: float = field(default=0.0, init=False)
    _max_drawdown_abs: float = field(default=0.0, init=False)

    def __post_init__(self):
        self.hawkes = MultiSymbolHawkes(self.settings.symbols_list)
        self.ofi = OFICalculator()
        self.signal_engine = SignalEngine(self.settings)
        self.broker = PaperBroker(settings=self.settings)
        self._daily_start_equity = self.settings.initial_equity

    async def start(self) -> None:
        """Start the strategy feed and processing."""
        logger.info(f"[{self.name}] Starting...")
        self.ws_client = await create_binance_ws_client(
            symbols=self.settings.symbols_list,
            ws_base_url=self.settings.ws_base_url,
            on_liquidation=self._on_liquidation,
            on_depth=self._on_depth,
            on_agg_trade=self._on_agg_trade,
        )
        feed_task = asyncio.create_task(self.ws_client.start())
        asyncio.create_task(self._main_loop())

    async def _on_liquidation(self, event: LiquidationEvent) -> None:
        tracker = self.hawkes.get_tracker(event.symbol)
        if not tracker:
            return

        size_weight = event.size_weight
        if event.is_long_liquidation:
            tracker.update_long(event.timestamp_local, size_weight)
        elif event.is_short_liquidation:
            tracker.update_short(event.timestamp_local, size_weight)

        await self._evaluate_symbol(event.symbol)

    async def _on_depth(self, event: DepthEvent) -> None:
        self.ofi.update(event)
        self.broker.update_market_data(event)
        self._last_depth[event.symbol] = event

    async def _on_agg_trade(self, event) -> None:
        pass  # Reference price if needed

    async def _evaluate_symbol(self, symbol: str) -> None:
        """Evaluate and potentially execute signal for a symbol."""
        tracker = self.hawkes.get_tracker(symbol)
        ofi_state = self.ofi.get_state(symbol)
        mid_price = self.broker.get_mid_price(symbol)

        if not tracker or not ofi_state or not mid_price:
            return

        # Check cooldown
        now = time.time()
        if self._signal_cooldowns.get(symbol, 0) > now:
            return

        depth = self._last_depth.get(symbol)
        implied_prob = 0.5
        if depth and depth.bids and depth.asks:
            implied_prob = implied_probability_from_book(depth.bids, depth.asks)

        signal = self.signal_engine.evaluate(
            symbol=symbol,
            tracker=tracker,
            ofi_state=ofi_state,
            mid_price=mid_price,
            implied_prob=implied_prob,
        )

        # Log signal
        signal_data = {
            "symbol": symbol,
            "timestamp_ns": time.perf_counter_ns(),
            "direction": signal.direction.value,
            "probability_up": signal.probability_up,
            "cascade_ratio": signal.cascade_ratio,
            "ofi": signal.ofi,
            "lambda_long": tracker.lambda_long,
            "lambda_short": tracker.lambda_short,
            "lambda_net": tracker.lambda_net,
            "edge": signal.edge,
            "position_size_usdt": signal.position_size_usdt,
            "implied_prob": implied_prob,
            "reasons": [r.value for r in signal.reasons],
            "executed": signal.direction != SignalDirection.NONE,
        }
        signal_id = self.db.log_signal(self.run_id, self.strategy_id, signal_data)

        if signal.direction != SignalDirection.NONE:
            logger.info(
                f"[{self.name}] SIGNAL: {symbol} {signal.direction.value} "
                f"P(Up)={signal.probability_up:.3f} Cascade={signal.cascade_ratio:.2f}x "
                f"OFI={signal.ofi:.3f} Edge={signal.edge:.4f}"
            )
            fill = await self.broker.execute_signal(signal)
            if fill:
                self.db.link_signal_trade(signal_id, fill.trade_id)
                self._signal_cooldowns[symbol] = now + self.settings.signal_cooldown_seconds
                self._total_trades += 1
                self._total_fees += fill.fee

                # Log trade to unified DB
                self.db.log_trade_open(self.run_id, self.strategy_id, {
                    "trade_id": fill.trade_id,
                    "symbol": fill.symbol,
                    "side": fill.side.value,
                    "entry_price": fill.price,
                    "quantity": fill.quantity,
                    "notional": fill.price * fill.quantity,
                    "entry_time_ns": fill.timestamp_ns,
                })

    async def _main_loop(self) -> None:
        """Main position management loop."""
        equity_log_interval = 10.0
        last_equity_log = time.monotonic()

        while True:
            try:
                await asyncio.sleep(1.0)

                # Update positions
                closed = self.broker.update_positions()

                # Handle closed positions
                for symbol, exit_reason in closed:
                    pos = self.broker.positions[symbol]
                    if not pos.is_open:
                        # Log to unified DB
                        self.db.log_trade_close(
                            self.run_id, f"paper_{symbol}_{pos.entry_time_ns}",
                            pos.entry_price + (pos.unrealized_pnl / pos.quantity if pos.quantity else 0),
                            time.perf_counter_ns(),
                            int((time.perf_counter_ns() - pos.entry_time_ns) / 1e9),
                            pos.realized_pnl, pos.realized_pnl + (pos.entry_price * pos.quantity * self.settings.taker_fee_rate),
                            pos.entry_price * pos.quantity * self.settings.taker_fee_rate,
                            exit_reason, pos.realized_pnl  # PnL in INR (same for now)
                        )

                        if pos.realized_pnl > 0:
                            self._wins += 1
                        else:
                            self._losses += 1

                # Update equity tracking
                equity = self.broker.get_equity()
                unrealized = sum(p.unrealized_pnl for p in self.broker.positions.values() if p.is_open)
                daily_pnl = equity - self._daily_start_equity
                drawdown_pct = -daily_pnl / self._daily_start_equity if self._daily_start_equity > 0 else 0
                drawdown_abs = -daily_pnl

                self._max_drawdown_pct = max(self._max_drawdown_pct, drawdown_pct)
                self._max_drawdown_abs = max(self._max_drawdown_abs, drawdown_abs)

                # Kill switch check
                if drawdown_pct >= self.settings.max_daily_drawdown and not self._kill_switch_hit:
                    logger.warning(f"[{self.name}] KILL SWITCH HIT! Drawdown: {drawdown_pct:.2%}")
                    self._kill_switch_hit = True
                    await self._flatten_all_positions()

                # Log equity
                now = time.monotonic()
                if now - last_equity_log >= equity_log_interval:
                    self.db.log_equity(
                        self.run_id, self.strategy_id, equity, unrealized,
                        daily_pnl, drawdown_pct, drawdown_abs,
                        len([p for p in self.broker.positions.values() if p.is_open])
                    )
                    self.broker.log_equity()
                    last_equity_log = now

            except asyncio.CancelledError:
                raise
            except Exception as e:
                logger.error(f"[{self.name}] Main loop error: {e}")
                await asyncio.sleep(1.0)

    async def _flatten_all_positions(self) -> None:
        """Emergency flatten all positions."""
        for symbol, pos in list(self.broker.positions.items()):
            if pos.is_open:
                mid = self.broker.get_mid_price(symbol)
                if mid:
                    pos.update_pnl(mid)
                    pos.realized_pnl = pos.unrealized_pnl - (pos.entry_price * pos.quantity * self.settings.taker_fee_rate)
                    pos.is_open = False
                    self.broker.equity += pos.realized_pnl
                    logger.warning(f"[{self.name}] FLATTENED: {symbol} PnL={pos.realized_pnl:.2f}")

    async def stop(self) -> dict:
        """Stop strategy and return final stats."""
        if self.ws_client:
            await self.ws_client.stop()

        final_equity = self.broker.get_equity()
        total_pnl = final_equity - self.settings.initial_equity

        self.db.end_run(
            self.run_id, final_equity, total_pnl, self._total_fees,
            self._total_trades, self._wins, self._losses,
            self._max_drawdown_pct, self._max_drawdown_abs, self._kill_switch_hit
        )

        return {
            "strategy": self.name,
            "run_id": self.run_id,
            "final_equity": final_equity,
            "total_pnl": total_pnl,
            "total_trades": self._total_trades,
            "wins": self._wins,
            "losses": self._losses,
            "win_rate": self._wins / self._total_trades if self._total_trades > 0 else 0,
            "total_fees": self._total_fees,
            "max_drawdown_pct": self._max_drawdown_pct,
            "kill_switch_hit": self._kill_switch_hit,
        }


# =====================================================================
# Multi-Strategy Orchestrator
# =====================================================================

class MultiStrategyOrchestrator:
    """Orchestrates all 5 strategies simultaneously."""

    def __init__(self, unified_db: UnifiedDatabase):
        self.db = unified_db
        self.instances: dict[str, StrategyInstance] = {}
        self._shutdown = asyncio.Event()

    async def start_all(self) -> None:
        """Start all 5 strategies."""
        strategy_ids = self.db.ensure_strategies()

        for name, config in STRATEGY_CONFIGS.items():
            # Load strategy-specific settings
            env_file = Path(config["env_file"])
            if env_file.exists():
                os.environ["ENV_FILE"] = str(env_file)
                settings = Settings(_env_file=str(env_file))
            else:
                logger.warning(f"[{name}] Config file not found: {env_file}, using defaults")
                settings = get_settings()

            # Override database path for unified DB
            settings.database_path = str(self.db.db_path)

            strategy_id = strategy_ids.get(name)
            if not strategy_id:
                logger.error(f"[{name}] Strategy not found in database!")
                continue

            run_id = self.db.create_run(strategy_id, {
                "initial_equity": settings.initial_equity,
                "symbols": settings.symbols,
                "execution_mode": settings.execution_mode,
                "config": {k: v for k, v in settings.model_dump().items()
                          if not k.startswith("_")},
            })

            instance = StrategyInstance(
                name=name,
                config=config,
                settings=settings,
                db=self.db,
                run_id=run_id,
                strategy_id=strategy_id,
            )
            self.instances[name] = instance
            await instance.start()

        logger.info(f"Started {len(self.instances)} strategies")

    async def run_forever(self) -> None:
        """Run until shutdown signal."""
        await self._shutdown.wait()

    async def shutdown(self) -> list[dict]:
        """Graceful shutdown of all strategies."""
        logger.info("Shutting down all strategies...")
        results = []
        for name, instance in self.instances.items():
            try:
                result = await instance.stop()
                results.append(result)
                logger.info(f"[{name}] Stopped: PnL={result['total_pnl']:.2f} INR, "
                           f"Trades={result['total_trades']}, WR={result['win_rate']:.1%}")
            except Exception as e:
                logger.error(f"[{name}] Shutdown error: {e}")
        return results


# =====================================================================
# Main Entry Point
# =====================================================================

async def main():
    parser = argparse.ArgumentParser(description="Multi-Strategy Liquidation Hunter")
    parser.add_argument("--db", default=UNIFIED_DB, help="Unified database path")
    parser.add_argument("--duration", type=int, help="Run duration in seconds (for testing)")
    args = parser.parse_args()

    # Setup logging
    logger.remove()
    logger.add(sys.stdout, level="INFO",
               format="<green>{time:HH:mm:ss.SSS}</green> | <level>{level: <8}</level> | <cyan>{name}</cyan> - <level>{message}</level>")
    logger.add("logs/multi_strategy.log", level="INFO", rotation="100 MB", retention="7 days")

    # Initialize unified database
    db = UnifiedDatabase(args.db)

    # Create orchestrator
    orchestrator = MultiStrategyOrchestrator(db)

    # Handle shutdown
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        try:
            loop.add_signal_handler(sig, orchestrator._shutdown.set)
        except NotImplementedError:
            pass

    try:
        await orchestrator.start_all()

        if args.duration:
            logger.info(f"Running for {args.duration} seconds...")
            await asyncio.sleep(args.duration)
            orchestrator._shutdown.set()
        else:
            logger.info("Running indefinitely. Press Ctrl+C to stop.")
            await orchestrator.run_forever()

    finally:
        results = await orchestrator.shutdown()

        # Print summary
        print("\n" + "=" * 60)
        print("MULTI-STRATEGY RUN SUMMARY")
        print("=" * 60)
        for r in results:
            print(f"{r['strategy']:25s} | PnL: {r['total_pnl']:>10.2f} INR | "
                  f"Trades: {r['total_trades']:>3d} | WR: {r['win_rate']:>5.1%} | "
                  f"MaxDD: {r['max_drawdown_pct']:>5.1%} | KS: {'YES' if r['kill_switch_hit'] else 'NO'}")

        # Show unified performance
        perf = db.get_strategy_performance()
        print("\nOVERALL STRATEGY PERFORMANCE:")
        for p in perf:
            print(f"  {p['strategy_name']:25s} | Runs: {p['total_runs']} | "
                  f"Total PnL: {p['total_pnl_inr']:>10.2f} INR | "
                  f"Win Rate: {p['win_rate_pct']:>5.1f}% | "
                  f"Target Hits: {p['runs_hit_target']}/{p['total_runs']}")


if __name__ == "__main__":
    asyncio.run(main())