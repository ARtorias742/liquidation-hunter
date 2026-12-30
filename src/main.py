"""
Liquidation Hunter - Main Entry Point.

Orchestrates:
- Binance WebSocket feeds (liquidations, depth, aggTrades)
- Dual-sided Hawkes process per symbol
- Multi-level OFI calculation
- Signal generation with probability model
- Paper trading broker (or testnet/live adapters)
- FastAPI dashboard with WebSocket live updates
- SQLite logging
"""
from __future__ import annotations

import argparse
import asyncio
import signal
import sys
import time
from pathlib import Path

from loguru import logger

from src.clock import Clock, LiveClock, ReplayClock
from src.config import Settings, get_settings
from src.dashboard.server import (
    init_dashboard,
    start_broadcast_task,
    start_dashboard,
    stop_broadcast_task,
)
from src.execution.base import BrokerInterface
from src.execution.paper_broker import PaperBroker
from src.feeds.binance_ws import (
    BinanceWSClient,
    DepthEvent,
    LiquidationEvent,
    create_binance_ws_client,
)
from src.feeds.replay import ReplayFeed
from src.signals.hawkes import MultiSymbolHawkes
from src.signals.ofi import OFICalculator
from src.strategy.probability import (
    SignalEngine,
    implied_probability_from_book,
)

# Optional imports for live/testnet brokers
try:
    from src.execution.binance_testnet import BinanceTestnetBroker
except ImportError:
    BinanceTestnetBroker = None

try:
    from src.execution.delta_india import DeltaIndiaBroker
except ImportError:
    DeltaIndiaBroker = None

# Global state for shutdown handling
_shutdown_event = asyncio.Event()
_tasks: list[asyncio.Task] = []


class LiquidationHunter:
    """Main system orchestrator."""

    def __init__(
        self,
        settings: Settings,
        broker: BrokerInterface | None = None,
        clock: Clock | None = None,
    ):
        self.settings = settings
        self.symbols = settings.symbols_list
        self.clock = clock or LiveClock()

        # Core components
        self.hawkes = MultiSymbolHawkes(self.symbols)
        self.ofi = OFICalculator()
        self.signal_engine = SignalEngine(settings)
        self.broker = broker or PaperBroker(settings=settings, clock=self.clock)

        # Feed client
        self.ws_client: BinanceWSClient | None = None
        self.replay_feed: ReplayFeed | None = None

        # State tracking
        self._last_depth: dict[str, DepthEvent] = {}
        self._running = False

    async def start(self) -> None:
        """Start all components."""
        logger.info("Starting Liquidation Hunter...")
        logger.info(f"Execution mode: {self.settings.execution_mode}")
        logger.info(f"Symbols: {self.symbols}")
        if isinstance(self.clock, ReplayClock):
            logger.info("REPLAY MODE - using deterministic clock")

        self._running = True

        # Initialize dashboard
        init_dashboard(self.hawkes, self.ofi, self.signal_engine, self.broker)
        await start_broadcast_task()

        # Start dashboard server in background
        dashboard_task = asyncio.create_task(start_dashboard())
        _tasks.append(dashboard_task)

        # Start feed (live or replay)
        if self.settings.execution_mode == "replay":
            await self._start_replay()
        else:
            await self._start_live_feed()

        # Start main processing loop
        loop_task = asyncio.create_task(self._main_loop())
        _tasks.append(loop_task)

        logger.info("All components started successfully")

    async def _start_live_feed(self) -> None:
        """Start live WebSocket feed from Binance."""
        self.ws_client = await create_binance_ws_client(
            symbols=self.settings.symbols_list,
            ws_base_url=self.settings.ws_base_url,
            on_liquidation=self._on_liquidation,
            on_depth=self._on_depth,
            on_agg_trade=self._on_agg_trade,
        )

        feed_task = asyncio.create_task(self.ws_client.start())
        _tasks.append(feed_task)

    async def _start_replay(self) -> None:
        """Start replay feed from recorded data."""
        # This would be set externally via --replay argument

    def set_replay_feed(self, replay_feed: ReplayFeed) -> None:
        """Set the replay feed (called externally)."""
        self.replay_feed = replay_feed

    async def stop(self) -> None:
        """Stop all components gracefully."""
        logger.info("Stopping Liquidation Hunter...")
        self._running = False

        if self.ws_client:
            await self.ws_client.stop()

        await stop_broadcast_task()

        for task in _tasks:
            if not task.done():
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass

        logger.info("Shutdown complete")

    async def _main_loop(self) -> None:
        """Main processing loop - position management, equity logging, replay processing."""
        equity_log_interval = 10.0  # seconds
        last_equity_log = time.monotonic()

        # If replay mode, process replay events
        if self.replay_feed:
            await self._process_replay()

        while self._running:
            try:
                await asyncio.sleep(1.0)

                # Update positions (check SL/TP)
                self.broker.update_positions()

                # Sync signal engine equity for kill-switch
                self.signal_engine.update_equity(self.broker.get_equity())

                # Log equity periodically
                now = time.monotonic()
                if now - last_equity_log >= equity_log_interval:
                    self.broker.log_equity()
                    last_equity_log = now

                # Reset daily at midnight UTC (simplified)
                # In production, use proper timezone handling

            except asyncio.CancelledError:
                raise
            except Exception as e:  # noqa: BLE001
                logger.error(f"Main loop error: {e}")
                await asyncio.sleep(1.0)

    async def _process_replay(self) -> None:
        """Process replay feed events through the signal pipeline."""
        if not self.replay_feed:
            return

        event_count = 0
        equity_log_interval = 1000  # Log equity every 1000 events

        async def on_liquidation(event):
            print(f"DEBUG _process_replay: on_liquidation called for {event.symbol}")
            await self._on_liquidation(event)

        async def on_depth(event):
            await self._on_depth(event)

        async def on_trade(event):
            await self._on_agg_trade(event)

        print("DEBUG _process_replay: Starting replay...")
        # We need to wrap the callbacks to count events and log equity
        async def counting_on_liquidation(event):
            nonlocal event_count
            await on_liquidation(event)
            event_count += 1
            if event_count % equity_log_interval == 0:
                self.broker.log_equity()

        async def counting_on_depth(event):
            nonlocal event_count
            await on_depth(event)
            event_count += 1
            if event_count % equity_log_interval == 0:
                self.broker.log_equity()

        async def counting_on_trade(event):
            nonlocal event_count
            await on_trade(event)
            event_count += 1
            if event_count % equity_log_interval == 0:
                self.broker.log_equity()

        await self.replay_feed.replay(
            on_liquidation=counting_on_liquidation,
            on_depth=counting_on_depth,
            on_trade=counting_on_trade,
        )
        # Final equity log
        self.broker.log_equity()
        print("DEBUG _process_replay: Replay completed")
        logger.info("Replay completed")

    # ---------------------------------------------------------------------
    # Feed Callbacks
    # ---------------------------------------------------------------------

    async def _on_liquidation(self, event: LiquidationEvent) -> None:
        """Process liquidation event through Hawkes trackers."""
        tracker = self.hawkes.get_tracker(event.symbol)
        if not tracker:
            print(f"DEBUG _on_liquidation: No tracker for {event.symbol}")
            return

        size_weight = event.size_weight
        print(f"DEBUG _on_liquidation: {event.symbol} side={event.side} is_long={event.is_long_liquidation} size_weight={size_weight:.2f} ts={event.timestamp_local}")

        if event.is_long_liquidation:
            # Long liquidated -> sell pressure -> lambda_long increases
            tracker.update_long(event.timestamp_local, size_weight)
            lambda_long, lambda_short = tracker.get_intensities()
            print(f"DEBUG _on_liquidation: after update lambda_long={lambda_long:.4f}, lambda_short={lambda_short:.4f}, cascade={tracker.is_cascade()}, ratio={tracker.get_cascade_ratio():.2f}")
        elif event.is_short_liquidation:
            # Short liquidated -> buy pressure -> lambda_short increases
            tracker.update_short(event.timestamp_local, size_weight)
            lambda_long, lambda_short = tracker.get_intensities()
            print(f"DEBUG _on_liquidation: after update lambda_long={lambda_long:.4f}, lambda_short={lambda_short:.4f}, cascade={tracker.is_cascade()}, ratio={tracker.get_cascade_ratio():.2f}")

        # Check for cascade and generate signal
        await self._evaluate_symbol(event.symbol)

    async def _on_depth(self, event: DepthEvent) -> None:
        """Process depth update through OFI and broker."""
        # Update OFI
        self.ofi.update(event)

        # Update broker market data for fill simulation
        self.broker.update_market_data(event)

        # Store for signal evaluation
        self._last_depth[event.symbol] = event

        # Evaluate signals after OFI update
        await self._evaluate_symbol(event.symbol)

    async def _on_agg_trade(self, event) -> None:
        """Process aggregated trade (for reference price)."""
        # Could update last trade price if needed

    async def _evaluate_symbol(self, symbol: str) -> None:
        """Evaluate signal conditions for a symbol."""
        tracker = self.hawkes.get_tracker(symbol)
        ofi_state = self.ofi.get_state(symbol)
        mid_price = self.broker.get_mid_price(symbol)

        if not tracker or not ofi_state or not mid_price:
            print(f"DEBUG _evaluate_symbol: Missing data for {symbol} - tracker={tracker is not None}, ofi_state={ofi_state is not None}, mid_price={mid_price}")
            return

        # Get implied probability from order book
        depth = self._last_depth.get(symbol)
        implied_prob = 0.5
        if depth and depth.bids and depth.asks:
            implied_prob = implied_probability_from_book(depth.bids, depth.asks)

        # Generate signal with current replay clock time
        timestamp_ns = self.clock.now_ns() if hasattr(self.clock, 'now_ns') else time.perf_counter_ns()
        signal = self.signal_engine.evaluate(
            symbol=symbol,
            tracker=tracker,
            ofi_state=ofi_state,
            mid_price=mid_price,
            implied_prob=implied_prob,
            timestamp_ns=timestamp_ns,
        )
        print(f"DEBUG _evaluate_symbol: {symbol} -> direction={signal.direction}, cascade={signal.cascade_ratio:.2f}, ofi={signal.ofi:.4f}, edge={signal.edge:.4f}, reasons={signal.reasons}")

        # Log signal (even if NONE for debugging)
        if signal.direction != signal.direction.NONE:
            logger.info(
                f"SIGNAL: {symbol} {signal.direction.value} "
                f"P(Up)={signal.probability_up:.3f} "
                f"Cascade={signal.cascade_ratio:.2f}x "
                f"OFI={signal.ofi:.3f} "
                f"Edge={signal.edge:.4f}"
            )

        # Execute if actionable
        if signal.direction != signal.direction.NONE:
            await self.broker.execute_signal(signal)


def create_broker(settings: Settings, clock: Clock) -> BrokerInterface:
    """Factory function to create the appropriate broker based on execution mode."""
    mode = settings.execution_mode

    if mode == "paper":
        return PaperBroker(settings=settings, clock=clock)

    elif mode == "binance_testnet":
        if BinanceTestnetBroker is None:
            raise RuntimeError("Binance testnet broker not available")
        # The BinanceTestnetBroker manages its own session
        broker = BinanceTestnetBroker(
            api_key=settings.binance_api_key,
            api_secret=settings.binance_api_secret,
            settings=settings,
        )
        return broker

    elif mode == "delta":
        if DeltaIndiaBroker is None:
            raise RuntimeError("Delta India broker not available")
        broker = DeltaIndiaBroker(
            api_key=settings.delta_api_key,
            api_secret=settings.delta_api_secret,
            passphrase=settings.delta_passphrase,
            env=settings.delta_env,
            settings=settings,
            clock=clock,
        )
        return broker

    elif mode == "live":
        # Live mode uses the same adapters but with live credentials
        if settings.delta_env == "live" and DeltaIndiaBroker:
            broker = DeltaIndiaBroker(
                api_key=settings.delta_api_key,
                api_secret=settings.delta_api_secret,
                passphrase=settings.delta_passphrase,
                env="live",
                settings=settings,
                clock=clock,
            )
            return broker
        elif settings.binance_api_key and BinanceTestnetBroker:
            # Use Binance live (BinanceTestnetBroker supports live URLs)
            broker = BinanceTestnetBroker(
                api_key=settings.binance_api_key,
                api_secret=settings.binance_api_secret,
                settings=settings,
            )
            return broker
        else:
            raise RuntimeError("No live broker configured")

    else:
        raise ValueError(f"Unknown execution mode: {mode}")


def setup_logging(settings: Settings) -> None:
    """Configure loguru logging."""
    logger.remove()
    logger.add(
        sys.stdout,
        level=settings.log_level,
        format="<green>{time:YYYY-MM-DD HH:mm:ss.SSS}</green> | "
               "<level>{level: <8}</level> | "
               "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> - "
               "<level>{message}</level>",
        colorize=True,
    )
    # File logging
    log_path = Path("logs/liquidation_hunter.log")
    log_path.parent.mkdir(exist_ok=True)
    logger.add(
        log_path,
        level=settings.log_level,
        rotation="100 MB",
        retention="7 days",
        compression="gz",
    )


async def run(
    settings: Settings,
    replay_file: str | None = None,
    replay_speed: float = 1.0,
) -> None:
    """Run the system."""
    setup_logging(settings)

    # Live gate banner
    if settings.execution_mode in ("live", "delta") and settings.delta_env == "live":
        logger.warning("=" * 60)
        logger.warning("LIVE TRADING MODE ENABLED - REAL MONEY AT RISK")
        logger.warning(f"Max notional: ${settings.max_live_notional_usd:,.2f}")
        logger.warning("=" * 60)

    # Handle shutdown signals
    loop = asyncio.get_running_loop()

    def signal_handler():
        logger.info("Shutdown signal received")
        _shutdown_event.set()

    for sig in (signal.SIGTERM, signal.SIGINT):
        try:
            loop.add_signal_handler(sig, signal_handler)
        except NotImplementedError:
            # Windows doesn't support add_signal_handler
            pass

    # Create clock
    clock: Clock
    if replay_file:
        clock = ReplayClock()
        clock.set_speed(replay_speed)
    else:
        clock = LiveClock()

    # Create broker
    broker = create_broker(settings, clock)

    system = LiquidationHunter(settings, broker=broker, clock=clock)

    # Set up replay if requested
    if replay_file:
        replay_path = Path(replay_file)
        if not replay_path.exists():
            logger.error(f"Replay file not found: {replay_file}")
            sys.exit(1)

        clock.set_speed(replay_speed)
        replay_feed = ReplayFeed(replay_path, clock=clock, speed_factor=replay_speed)
        system.set_replay_feed(replay_feed)
        logger.info(f"Replay mode: {replay_file} at {replay_speed}x speed")

    try:
        # Start broker if it has async initialization
        if hasattr(broker, 'start'):
            await broker.start()

        await system.start()
        await _shutdown_event.wait()
    finally:
        await system.stop()
        if hasattr(broker, 'stop'):
            await broker.stop()


def main() -> None:
    """Entry point."""
    parser = argparse.ArgumentParser(description="Liquidation Hunter - Crypto Liquidation Cascade Detection")
    parser.add_argument(
        "--replay",
        type=str,
        help="Path to replay file (.jsonl or .db)",
    )
    parser.add_argument(
        "--replay-speed",
        type=float,
        default=1.0,
        help="Replay speed factor (default 1.0)",
    )
    parser.add_argument(
        "--config-check",
        action="store_true",
        help="Validate config and exit",
    )
    parser.add_argument(
        "--version",
        action="version",
        version="liquidation-hunter 1.0.0",
    )

    args = parser.parse_args()

    settings = get_settings()

    # Config check mode
    if args.config_check:
        logger.info("Configuration validation passed")
        logger.info(f"Execution mode: {settings.execution_mode}")
        logger.info(f"Symbols: {settings.symbols}")
        sys.exit(0)

    # Validate execution mode
    if settings.execution_mode == "live":
        logger.warning("=" * 60)
        logger.warning("LIVE TRADING MODE ENABLED - REAL MONEY AT RISK")
        logger.warning(f"Max notional: ${settings.max_live_notional_usd:,.2f}")
        logger.warning("=" * 60)

    try:
        asyncio.run(run(settings, replay_file=args.replay, replay_speed=args.replay_speed))
    except KeyboardInterrupt:
        logger.info("Interrupted by user")
    except Exception as e:  # noqa: BLE001
        logger.exception(f"Fatal error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()