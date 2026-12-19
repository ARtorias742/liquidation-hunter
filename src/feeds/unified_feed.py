"""
Unified Multi-Platform Feed Manager.

Manages simultaneous connections to:
- Binance Futures (crypto)
- NSE (Indian equities) 
- MCX (Indian commodities)
- Delta Exchange India (crypto)

Routes data to appropriate signal engines per platform.
"""
from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Optional

from loguru import logger

from src.config import Settings, get_settings
from src.feeds.binance_ws import (
    BinanceWSClient,
    DepthEvent,
    LiquidationEvent,
    AggTradeEvent,
    create_binance_ws_client,
)
from src.feeds.nse_ws import NSEWSClient, NSERestClient, create_nse_ws_client
from src.feeds.mcx_ws import MCXWSClient, create_mcx_ws_client
from src.feeds.replay import ReplayFeed
from src.clock import Clock, LiveClock, ReplayClock


@dataclass
class PlatformConfig:
    """Configuration for a trading platform."""
    name: str
    enabled: bool = True
    symbols: list[str] = field(default_factory=list)
    vendor: str = ""
    api_key: str = ""
    api_secret: str = ""
    access_token: str = ""


@dataclass
class FeedManagerConfig:
    """Overall feed manager configuration."""
    platforms: list[PlatformConfig] = field(default_factory=list)
    replay_file: str = ""
    replay_speed: float = 1.0


class UnifiedFeedManager:
    """
    Manages all market data feeds across platforms.
    
    Features:
    - Multi-platform support (Binance, NSE, MCX, Delta)
    - Per-platform symbol routing
    - Unified callback interface
    - Replay mode support
    - Health monitoring
    """
    
    def __init__(
        self,
        config: FeedManagerConfig,
        settings: Settings,
        clock: Clock,
        on_liquidation: Callable[[LiquidationEvent], Any] | None = None,
        on_depth: Callable[[DepthEvent], Any] | None = None,
        on_trade: Callable[[AggTradeEvent], Any] | None = None,
    ):
        self.config = config
        self.settings = settings
        self.clock = clock
        self.on_liquidation = on_liquidation
        self.on_depth = on_depth
        self.on_trade = on_trade
        
        # Feed clients
        self.binance_ws: BinanceWSClient | None = None
        self.nse_ws: NSEWSClient | None = None
        self.mcx_ws: MCXWSClient | None = None
        self.replay_feed: ReplayFeed | None = None
        
        # REST clients
        self.nse_rest: NSERestClient | None = None
        self.mcx_rest: Any = None  # MCX rest client if needed
        
        # State
        self._running = False
        self._tasks: list[asyncio.Task] = []

    async def start(self) -> None:
        """Start all enabled feeds."""
        self._running = True
        
        # Start replay if configured
        if self.config.replay_file:
            await self._start_replay()
            return
        
        # Start live feeds for each enabled platform
        for platform in self.config.platforms:
            if not platform.enabled:
                continue
                
            if platform.name.lower() == "binance":
                await self._start_binance(platform)
            elif platform.name.lower() == "nse":
                await self._start_nse(platform)
            elif platform.name.lower() == "mcx":
                await self._start_mcx(platform)
            elif platform.name.lower() == "delta":
                await self._start_delta(platform)
        
        logger.info(f"UnifiedFeedManager started with {len(self._tasks)} feed tasks")

    async def _start_binance(self, platform: PlatformConfig) -> None:
        """Start Binance Futures feed."""
        logger.info(f"Starting Binance feed for {platform.symbols}")
        
        self.binance_ws = await create_binance_ws_client(
            symbols=platform.symbols,
            ws_base_url=self.settings.ws_base_url,
            on_liquidation=self.on_liquidation,
            on_depth=self.on_depth,
            on_agg_trade=self.on_trade,
        )
        
        task = asyncio.create_task(self.binance_ws.start())
        self._tasks.append(task)

    async def _start_nse(self, platform: PlatformConfig) -> None:
        """Start NSE feed."""
        logger.info(f"Starting NSE feed for {platform.symbols} via {platform.vendor}")
        
        nse_config = PlatformConfig(
            vendor=platform.vendor,
            api_key=platform.api_key,
            api_secret=platform.api_secret,
            access_token=platform.access_token,
        )
        
        self.nse_ws = NSEWSClient(
            symbols=platform.symbols,
            config=nse_config,
            on_depth=self.on_depth,
            on_trade=self.on_trade,
        )
        
        task = asyncio.create_task(self.nse_ws.start())
        self._tasks.append(task)
        
        # Also start REST client for historical data
        self.nse_rest = NSERestClient(nse_config)
        await self.nse_rest.start()

    async def _start_mcx(self, platform: PlatformConfig) -> None:
        """Start MCX feed."""
        logger.info(f"Starting MCX feed for {platform.symbols} via {platform.vendor}")
        
        mcx_config = MCXConfig(
            vendor=platform.vendor,
            api_key=platform.api_key,
            api_secret=platform.api_secret,
            access_token=platform.access_token,
        )
        
        self.mcx_ws = MCXWSClient(
            commodities=platform.symbols,
            config=mcx_config,
            on_depth=self.on_depth,
            on_trade=self.on_trade,
        )
        
        task = asyncio.create_task(self.mcx_ws.start())
        self._tasks.append(task)

    async def _start_delta(self, platform: PlatformConfig) -> None:
        """Start Delta Exchange feed (reuses Binance WS format)."""
        logger.info(f"Starting Delta feed for {platform.symbols}")
        # Delta uses similar WS format, could be implemented here
        pass

    async def _start_replay(self) -> None:
        """Start replay mode."""
        logger.info(f"Starting replay from {self.config.replay_file} at {self.config.replay_speed}x")
        
        if isinstance(self.clock, ReplayClock):
            self.clock.set_speed(self.config.replay_speed)
        
        self.replay_feed = ReplayFeed(
            self.config.replay_file,
            clock=self.clock,
            speed_factor=self.config.replay_speed,
        )
        
        task = asyncio.create_task(self._run_replay())
        self._tasks.append(task)

    async def _run_replay(self) -> None:
        """Run replay feed."""
        if not self.replay_feed:
            return
            
        await self.replay_feed.replay(
            on_liquidation=self.on_liquidation,
            on_depth=self.on_depth,
            on_trade=self.on_trade,
        )
        logger.info("Replay completed")

    async def stop(self) -> None:
        """Stop all feeds."""
        self._running = False
        
        if self.binance_ws:
            await self.binance_ws.stop()
        
        if self.nse_ws:
            await self.nse_ws.stop()
            
        if self.nse_rest:
            await self.nse_rest.stop()
        
        if self.mcx_ws:
            await self.mcx_ws.stop()
        
        for task in self._tasks:
            if not task.done():
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass
        
        logger.info("UnifiedFeedManager stopped")

    def get_feed_status(self) -> dict:
        """Get status of all feeds."""
        return {
            "binance": {
                "connected": self.binance_ws is not None and getattr(self.binance_ws, '_running', False),
                "symbols": self.config.platforms[0].symbols if self.config.platforms else [],
            },
            "nse": {
                "connected": self.nse_ws is not None and getattr(self.nse_ws, '_running', False),
                "symbols": self.config.platforms[1].symbols if len(self.config.platforms) > 1 else [],
            },
            "mcx": {
                "connected": self.mcx_ws is not None and getattr(self.mcx_ws, '_running', False),
                "symbols": self.config.platforms[2].symbols if len(self.config.platforms) > 2 else [],
            },
            "replay": {
                "active": self.replay_feed is not None,
            },
        }


def create_feed_manager_from_settings(
    settings: Settings,
    clock: Clock,
    on_liquidation: Callable[[LiquidationEvent], Any] | None = None,
    on_depth: Callable[[DepthEvent], Any] | None = None,
    on_trade: Callable[[AggTradeEvent], Any] | None = None,
) -> UnifiedFeedManager:
    """Create feed manager from settings."""
    
    platforms = []
    
    # Binance platform
    if settings.execution_mode in ("paper", "binance_testnet", "live") or True:  # Always enable for data
        binance_symbols = getattr(settings, 'binance_symbols', settings.symbols_list)
        if binance_symbols:
            platforms.append(PlatformConfig(
                name="binance",
                enabled=True,
                symbols=binance_symbols,
            ))
    
    # NSE platform
    if getattr(settings, 'nse_enabled', False):
        nse_symbols = getattr(settings, 'nse_symbols', "")
        if nse_symbols:
            platforms.append(PlatformConfig(
                name="nse",
                enabled=True,
                symbols=[s.strip() for s in nse_symbols.split(",")],
                vendor=getattr(settings, 'nse_vendor', "kite"),
                api_key=getattr(settings, 'nse_api_key', ""),
                api_secret=getattr(settings, 'nse_api_secret', ""),
                access_token=getattr(settings, 'nse_access_token', ""),
            ))
    
    # MCX platform
    if getattr(settings, 'mcx_enabled', False):
        mcx_symbols = getattr(settings, 'mcx_symbols', "")
        if mcx_symbols:
            platforms.append(PlatformConfig(
                name="mcx",
                enabled=True,
                symbols=[s.strip() for s in mcx_symbols.split(",")],
                vendor=getattr(settings, 'mcx_vendor', "kite"),
                api_key=getattr(settings, 'mcx_api_key', ""),
                api_secret=getattr(settings, 'mcx_api_secret', ""),
                access_token=getattr(settings, 'mcx_access_token', ""),
            ))
    
    config = FeedManagerConfig(
        platforms=platforms,
        replay_file=getattr(settings, 'replay_file', ""),
        replay_speed=getattr(settings, 'replay_speed', 1.0),
    )
    
    return UnifiedFeedManager(
        config=config,
        settings=settings,
        clock=clock,
        on_liquidation=on_liquidation,
        on_depth=on_depth,
        on_trade=on_trade,
    )