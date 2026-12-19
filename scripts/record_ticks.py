#!/usr/bin/env python3
"""
Record live market data ticks for later replay and calibration.

Records Binance Futures liquidations, depth, and aggTrades to JSONL or SQLite.
Run for specified duration or until interrupted.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import signal
import sys
import time
from pathlib import Path

from src.clock import LiveClock
from src.config import get_settings, Settings
from src.feeds.binance_ws import BinanceWSClient, create_binance_ws_client
from src.feeds.replay import TickRecorder
from loguru import logger


class TickRecordingSession:
    """Manages a tick recording session."""

    def __init__(
        self,
        settings: Settings,
        output_path: Path,
        use_sqlite: bool = False,
        flush_interval: int = 100,
    ):
        self.settings = settings
        self.output_path = output_path
        self.recorder = TickRecorder(output_path, flush_interval=flush_interval, use_sqlite=use_sqlite)
        self.ws_client: BinanceWSClient | None = None
        self._shutdown = asyncio.Event()
        self._event_counts = {"liquidation": 0, "depth": 0, "trade": 0}

    async def start(self) -> None:
        """Start recording."""
        logger.info(f"Starting tick recording to {self.output_path}")
        logger.info(f"Symbols: {self.settings.symbols}")

        # Create WebSocket client
        self.ws_client = await create_binance_ws_client(
            symbols=self.settings.symbols,
            ws_base_url=self.settings.ws_base_url,
            on_liquidation=self._on_liquidation,
            on_depth=self._on_depth,
            on_agg_trade=self._on_agg_trade,
        )

        # Start WebSocket feed
        feed_task = asyncio.create_task(self.ws_client.start())

        # Start stats reporting
        stats_task = asyncio.create_task(self._report_stats())

        try:
            await self._shutdown.wait()
        finally:
            feed_task.cancel()
            stats_task.cancel()
            try:
                await feed_task
            except asyncio.CancelledError:
                pass
            try:
                await stats_task
            except asyncio.CancelledError:
                pass

            if self.ws_client:
                await self.ws_client.stop()
            self.recorder.close()
            logger.info("Recording session ended")

    def _on_liquidation(self, event) -> None:
        """Handle liquidation event."""
        self.recorder.record_liquidation(event)
        self._event_counts["liquidation"] += 1

    def _on_depth(self, event) -> None:
        """Handle depth event."""
        self.recorder.record_depth(event)
        self._event_counts["depth"] += 1

    def _on_agg_trade(self, event) -> None:
        """Handle aggTrade event."""
        self.recorder.record_trade(event)
        self._event_counts["trade"] += 1

    async def _report_stats(self) -> None:
        """Periodically report recording stats."""
        while not self._shutdown.is_set():
            try:
                await asyncio.sleep(30)
                logger.info(
                    f"Recorded: {self._event_counts['liquidation']} liquidations, "
                    f"{self._event_counts['depth']} depth updates, "
                    f"{self._event_counts['trade']} trades"
                )
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Stats error: {e}")

    def shutdown(self) -> None:
        """Signal shutdown."""
        self._shutdown.set()


async def run_recording(
    hours: float,
    output: str,
    sqlite: bool,
    symbols: str,
    flush_interval: int,
) -> None:
    """Run the recording session."""
    settings = get_settings()

    # Override symbols if provided
    if symbols:
        settings.symbols = [s.strip().upper() for s in symbols.split(",")]

    output_path = Path(output)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    session = TickRecordingSession(
        settings=settings,
        output_path=output_path,
        use_sqlite=sqlite,
        flush_interval=flush_interval,
    )

    # Set up signal handlers
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        try:
            loop.add_signal_handler(sig, session.shutdown)
        except NotImplementedError:
            pass

    # Run for specified duration or until shutdown
    if hours > 0:
        async def auto_shutdown():
            await asyncio.sleep(hours * 3600)
            session.shutdown()
        asyncio.create_task(auto_shutdown())
        logger.info(f"Recording for {hours} hours...")

    await session.start()


def main() -> None:
    parser = argparse.ArgumentParser(description="Record Binance Futures market data ticks")
    parser.add_argument(
        "--hours",
        type=float,
        default=0,
        help="Hours to record (0 = run until interrupted)"
    )
    parser.add_argument(
        "--output",
        type=str,
        default="data/ticks.jsonl",
        help="Output file path (.jsonl or .db for SQLite)"
    )
    parser.add_argument(
        "--sqlite",
        action="store_true",
        help="Use SQLite instead of JSONL"
    )
    parser.add_argument(
        "--symbols",
        type=str,
        default="",
        help="Comma-separated symbols (overrides .env)"
    )
    parser.add_argument(
        "--flush-interval",
        type=int,
        default=100,
        help="Flush interval (events per batch)"
    )
    parser.add_argument(
        "--log-level",
        type=str,
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"]
    )

    args = parser.parse_args()

    # Setup logging
    logger.remove()
    logger.add(
        sys.stdout,
        level=args.log_level,
        format="<green>{time:YYYY-MM-DD HH:mm:ss.SSS}</green> | "
               "<level>{level: <8}</level> | "
               "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> - "
               "<level>{message}</level>",
        colorize=True,
    )

    # Determine format from extension
    if args.output.endswith(".db") or args.output.endswith(".sqlite"):
        sqlite = True
    else:
        sqlite = args.sqlite

    try:
        asyncio.run(run_recording(
            hours=args.hours,
            output=args.output,
            sqlite=sqlite,
            symbols=args.symbols,
            flush_interval=args.flush_interval,
        ))
    except KeyboardInterrupt:
        logger.info("Interrupted by user")
    except Exception as e:
        logger.exception(f"Fatal error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()