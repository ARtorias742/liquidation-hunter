#!/usr/bin/env python3
"""
Multi-Strategy Runner for Liquidation Hunter.

Runs multiple strategies concurrently on replay data, each with isolated
configuration and database. Generates comprehensive analysis reports.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import shutil
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from loguru import logger

# Add src to path
sys.path.insert(0, str(Path(__file__).parent / "src"))

from src.clock import ReplayClock
from src.config import Settings, get_settings
from src.feeds.replay import ReplayFeed
from src.main import LiquidationHunter, create_broker


@dataclass
class StrategyConfig:
    """Configuration for a single strategy run."""
    name: str
    env_file: str
    replay_file: str
    replay_speed: float
    output_dir: Path
    dashboard_port: int


@dataclass
class StrategyResult:
    """Results from a strategy run."""
    name: str
    config: StrategyConfig
    db_path: Path
    equity_curve: list[dict] = field(default_factory=list)
    signals: list[dict] = field(default_factory=list)
    fills: list[dict] = field(default_factory=list)
    positions: list[dict] = field(default_factory=list)
    stats: dict = field(default_factory=dict)
    runtime_seconds: float = 0.0
    error: str | None = None


class StrategyRunner:
    """Runs a single strategy with isolated configuration."""

    def __init__(self, config: StrategyConfig):
        self.config = config
        self.result = StrategyResult(name=config.name, config=config)
        self._system: LiquidationHunter | None = None
        self._broker = None
        self._clock = None
        self._start_time = 0.0

    async def run(self) -> StrategyResult:
        """Run the strategy and collect results."""
        self._start_time = time.monotonic()
        logger.info(f"Starting strategy: {self.config.name}")

        try:
            # Load strategy-specific settings
            os.environ["ENV_FILE"] = self.config.env_file
            # We need to reload settings from the specific env file
            settings = self._load_strategy_settings()

            # Setup output directory
            self.config.output_dir.mkdir(parents=True, exist_ok=True)

            # Update database path to be in output directory
            db_path = self.config.output_dir / "trades.db"
            settings.database_path = str(db_path)

            # Create clock
            self._clock = ReplayClock()
            self._clock.set_speed(self.config.replay_speed)

            # Create broker
            self._broker = create_broker(settings, self._clock)
            if hasattr(self._broker, 'start'):
                await self._broker.start()

            # Create system
            self._system = LiquidationHunter(settings, broker=self._broker, clock=self._clock)

            # Setup replay feed
            replay_feed = ReplayFeed(
                self.config.replay_file,
                clock=self._clock,
                speed_factor=self.config.replay_speed,
            )
            self._system.set_replay_feed(replay_feed)

            # Start system (without dashboard for headless run)
            await self._run_headless(replay_feed)

            # Collect results
            await self._collect_results(db_path)

            self.result.runtime_seconds = time.monotonic() - self._start_time
            logger.success(f"Strategy {self.config.name} completed in {self.result.runtime_seconds:.1f}s")

        except Exception as e:
            logger.exception(f"Strategy {self.config.name} failed: {e}")
            self.result.error = str(e)
            self.result.runtime_seconds = time.monotonic() - self._start_time

        finally:
            await self._cleanup()

        return self.result

    def _load_strategy_settings(self) -> Settings:
        """Load settings from strategy-specific .env file."""
        from pydantic_settings import BaseSettings, SettingsConfigDict

        class StrategySettings(BaseSettings):
            model_config = SettingsConfigDict(
                env_file=self.config.env_file,
                env_file_encoding="utf-8",
                case_sensitive=False,
                extra="ignore",
            )

            # All the same fields as main Settings
            execution_mode: str = "paper"
            allow_live_trading: bool = False
            live_confirm: str = ""
            max_live_notional_usd: float = 0.0

            binance_api_key: str = ""
            binance_api_secret: str = ""

            delta_env: str = "testnet"
            delta_api_key: str = ""
            delta_api_secret: str = ""
            delta_passphrase: str = ""

            symbols: str = "BTCUSDT,ETHUSDT,SOLUSDT"

            hawkes_mu: float = 0.001
            hawkes_alpha: float = 0.0005
            hawkes_beta: float = 0.1
            hawkes_w_ref: float = 100000.0

            ofi_levels: int = 10
            ofi_depth_decay: float = 0.3
            ofi_event_mode: bool = True

            strategy_mode: str = "momentum"
            cascade_threshold: float = 3.0
            ofi_threshold: float = 0.25
            min_edge: float = 0.03
            fee_buffer: float = 0.002

            max_position_usdt: float = 5000.0
            risk_per_trade_pct: float = 1.0
            max_spread_bps: float = 0.0005
            max_hold_seconds: int = 300
            max_daily_drawdown: float = 0.03
            signal_cooldown_seconds: int = 60
            max_open_positions: int = 3
            max_feed_gap_s: float = 30.0
            book_stale_ms: int = 5000

            initial_equity: float = 100000.0
            paper_latency_ms: int = 250
            paper_latency_jitter_ms: int = 50
            taker_fee_rate: float = 0.0005
            slippage_model: str = "book_sweep"
            partial_fill_handling: str = "cancel_remainder"

            delta_entry_type: str = "ioc_limit"
            delta_entry_limit_slippage_bps: float = 2.0
            delta_symbol_map: str = ""
            delta_recv_window_s: int = 5
            orderbook_timeout_s: float = 2.0
            adopt_orphans: bool = False
            flatten_on_shutdown: bool = True

            database_path: str = "data/trades.db"
            log_level: str = "INFO"
            ws_heartbeat_interval: int = 30
            heartbeat_timeout_s: float = 60.0
            feed_ws_url: str = ""

            nse_enabled: bool = False
            nse_symbols: str = ""
            nse_vendor: str = "kite"
            nse_api_key: str = ""
            nse_api_secret: str = ""
            nse_access_token: str = ""

            mcx_enabled: bool = False
            mcx_symbols: str = ""
            mcx_vendor: str = "kite"
            mcx_api_key: str = ""
            mcx_api_secret: str = ""
            mcx_access_token: str = ""

            replay_file: str = ""
            replay_speed: float = 1.0

            dashboard_host: str = "127.0.0.1"
            dashboard_port: int = 8000
            dashboard_token: str = ""

            models_dir: str = "models"
            label_horizon_s: int = 300

            @property
            def symbols_list(self) -> list[str]:
                return [s.strip().upper() for s in self.symbols.split(",") if s.strip()]

            @property
            def binance_testnet_base_url(self) -> str:
                return "https://testnet.binancefuture.com"

            @property
            def binance_live_base_url(self) -> str:
                return "https://fapi.binance.com"

            @property
            def binance_ws_base_url(self) -> str:
                return "wss://fstream.binance.com"

            @property
            def binance_testnet_ws_base_url(self) -> str:
                return "wss://stream.binancefuture.com"

            @property
            def ws_base_url(self) -> str:
                if self.feed_ws_url:
                    return self.feed_ws_url
                if self.execution_mode == "binance_testnet":
                    return self.binance_testnet_ws_base_url
                return self.binance_ws_base_url

            @property
            def rest_base_url(self) -> str:
                if self.execution_mode == "binance_testnet":
                    return self.binance_testnet_base_url
                return self.binance_live_base_url

            @property
            def delta_testnet_base_url(self) -> str:
                return "https://cdn-ind.testnet.deltaex.org"

            @property
            def delta_live_base_url(self) -> str:
                return "https://api.india.delta.exchange"

            @property
            def delta_base_url(self) -> str:
                if self.delta_env == "testnet":
                    return self.delta_testnet_base_url
                return self.delta_live_base_url

            @property
            def binance_symbols(self) -> list[str]:
                return self.symbols_list

        return StrategySettings()

    async def _run_headless(self, replay_feed: ReplayFeed) -> None:
        """Run the system without dashboard, just processing replay."""
        logger.info(f"[{self.config.name}] Initializing components...")

        # Initialize components (without dashboard)
        self._system.hawkes = self._system.hawkes
        self._system.ofi = self._system.ofi
        self._system.signal_engine = self._system.signal_engine
        self._system.broker = self._system.broker

        # Process replay directly
        await replay_feed.replay(
            on_liquidation=self._system._on_liquidation,
            on_depth=self._system._on_depth,
            on_trade=self._system._on_agg_trade,
        )

        # Final position updates
        self._system.broker.update_positions()
        self._system.broker.log_equity()

        logger.info(f"[{self.config.name}] Replay processing complete")

    async def _collect_results(self, db_path: Path) -> None:
        """Collect results from strategy database."""
        import sqlite3

        if not db_path.exists():
            logger.warning(f"[{self.config.name}] Database not found: {db_path}")
            return

        self.result.db_path = db_path

        conn = sqlite3.connect(db_path)
        conn.row_factory = sqlite3.Row

        try:
            # Equity curve
            rows = conn.execute("SELECT * FROM equity_curve ORDER BY timestamp_ns").fetchall()
            self.result.equity_curve = [dict(r) for r in rows]

            # Signals
            rows = conn.execute("SELECT * FROM signals ORDER BY timestamp_ns").fetchall()
            self.result.signals = [dict(r) for r in rows]

            # Fills
            rows = conn.execute("SELECT * FROM fills ORDER BY timestamp_ns").fetchall()
            self.result.fills = [dict(r) for r in rows]

            # Positions
            rows = conn.execute("SELECT * FROM positions ORDER BY entry_time_ns").fetchall()
            self.result.positions = [dict(r) for r in rows]

            # Compute stats
            self.result.stats = self._compute_stats()

        finally:
            conn.close()

    def _compute_stats(self) -> dict:
        """Compute performance statistics."""
        import numpy as np

        stats = {}

        # Equity stats
        if self.result.equity_curve:
            equity = [r["equity"] for r in self.result.equity_curve]
            drawdown = [r["drawdown"] for r in self.result.equity_curve]
            daily_pnl = [r["daily_pnl"] for r in self.result.equity_curve]

            stats["final_equity"] = equity[-1] if equity else 0
            stats["total_return"] = (equity[-1] - equity[0]) / equity[0] if equity and equity[0] > 0 else 0
            stats["max_drawdown"] = max(drawdown) if drawdown else 0
            stats["max_daily_pnl"] = max(daily_pnl) if daily_pnl else 0
            stats["min_daily_pnl"] = min(daily_pnl) if daily_pnl else 0

            # Sharpe-like (daily returns)
            if len(daily_pnl) > 1:
                returns = np.diff(equity) / equity[:-1]
                if np.std(returns) > 0:
                    stats["sharpe"] = np.mean(returns) / np.std(returns) * np.sqrt(252)
                else:
                    stats["sharpe"] = 0

        # Trade stats
        closed_positions = [p for p in self.result.positions if p.get("is_open") == 0]
        if closed_positions:
            pnls = [p["realized_pnl"] for p in closed_positions if p["realized_pnl"] is not None]
            wins = [p for p in pnls if p > 0]
            losses = [p for p in pnls if p <= 0]

            stats["total_trades"] = len(pnls)
            stats["winning_trades"] = len(wins)
            stats["losing_trades"] = len(losses)
            stats["win_rate"] = len(wins) / len(pnls) if pnls else 0
            stats["avg_win"] = np.mean(wins) if wins else 0
            stats["avg_loss"] = np.mean(losses) if losses else 0
            stats["total_pnl"] = sum(pnls)
            stats["profit_factor"] = abs(sum(wins) / sum(losses)) if losses and sum(losses) != 0 else float('inf')
            stats["expectancy"] = np.mean(pnls) if pnls else 0

        # Signal stats
        actionable_signals = [s for s in self.result.signals if s["direction"] != "NONE"]
        stats["total_signals"] = len(self.result.signals)
        stats["actionable_signals"] = len(actionable_signals)
        stats["signal_rate"] = len(actionable_signals) / len(self.result.signals) if self.result.signals else 0

        # Fill stats
        stats["total_fills"] = len(self.result.fills)
        if self.result.fills:
            total_fees = sum(f["fee"] for f in self.result.fills)
            stats["total_fees"] = total_fees

        return stats

    async def _cleanup(self) -> None:
        """Cleanup resources."""
        if self._system:
            await self._system.stop()
        if self._broker and hasattr(self._broker, 'stop'):
            await self._broker.stop()


class MultiStrategyOrchestrator:
    """Orchestrates multiple strategy runs."""

    def __init__(
        self,
        replay_file: str,
        replay_speed: float,
        output_base: Path,
        strategies_dir: Path,
    ):
        self.replay_file = replay_file
        self.replay_speed = replay_speed
        self.output_base = output_base
        self.strategies_dir = strategies_dir
        self.results: list[StrategyResult] = []

    def discover_strategies(self) -> list[StrategyConfig]:
        """Discover strategy configurations."""
        configs = []

        strategy_files = sorted(self.strategies_dir.glob("strategy_*.env"))
        for i, env_file in enumerate(strategy_files):
            # Parse strategy name from filename
            name = env_file.stem

            # Read dashboard port from env file
            dashboard_port = 8000 + i + 1
            with open(env_file) as f:
                for line in f:
                    if line.startswith("DASHBOARD_PORT="):
                        dashboard_port = int(line.split("=")[1].strip())
                        break

            config = StrategyConfig(
                name=name,
                env_file=str(env_file),
                replay_file=self.replay_file,
                replay_speed=self.replay_speed,
                output_dir=self.output_base / name,
                dashboard_port=dashboard_port,
            )
            configs.append(config)

        return configs

    async def run_all(self, parallel: bool = False) -> list[StrategyResult]:
        """Run all discovered strategies."""
        configs = self.discover_strategies()
        logger.info(f"Discovered {len(configs)} strategies: {[c.name for c in configs]}")

        if parallel:
            # Run in parallel
            tasks = [StrategyRunner(config).run() for config in configs]
            self.results = await asyncio.gather(*tasks, return_exceptions=True)
            # Handle exceptions
            final_results = []
            for i, result in enumerate(self.results):
                if isinstance(result, Exception):
                    logger.error(f"Strategy {configs[i].name} failed with exception: {result}")
                    r = StrategyResult(name=configs[i].name, config=configs[i])
                    r.error = str(result)
                    final_results.append(r)
                else:
                    final_results.append(result)
            self.results = final_results
        else:
            # Run sequentially
            for config in configs:
                runner = StrategyRunner(config)
                result = await runner.run()
                self.results.append(result)

        return self.results

    def generate_reports(self) -> None:
        """Generate analysis reports for all strategies."""
        report_dir = self.output_base / "analysis"
        report_dir.mkdir(parents=True, exist_ok=True)

        # Individual strategy reports
        for result in self.results:
            self._generate_strategy_report(result, report_dir)

        # Comparative report
        self._generate_comparative_report(report_dir)

        logger.info(f"Reports generated in {report_dir}")

    def _generate_strategy_report(self, result: StrategyResult, report_dir: Path) -> None:
        """Generate detailed report for a single strategy."""
        report_path = report_dir / f"{result.name}_report.md"

        with open(report_path, "w") as f:
            f.write(f"# Strategy Analysis: {result.name}\n\n")
            f.write(f"**Generated**: {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write(f"**Replay File**: {result.config.replay_file}\n")
            f.write(f"**Replay Speed**: {result.config.replay_speed}x\n")
            f.write(f"**Runtime**: {result.runtime_seconds:.1f}s\n\n")

            if result.error:
                f.write(f"## ❌ ERROR\n\n{result.error}\n\n")
                return

            # Configuration
            f.write("## Configuration\n\n")
            f.write(f"- **Symbols**: {self._get_symbols_from_env(result.config.env_file)}\n")
            f.write(f"- **Strategy Mode**: {self._get_setting(result.config.env_file, 'STRATEGY_MODE')}\n")
            f.write(f"- **Cascade Threshold**: {self._get_setting(result.config.env_file, 'CASCADE_THRESHOLD')}\n")
            f.write(f"- **OFI Threshold**: {self._get_setting(result.config.env_file, 'OFI_THRESHOLD')}\n")
            f.write(f"- **Min Edge**: {self._get_setting(result.config.env_file, 'MIN_EDGE')}\n")
            f.write(f"- **Max Position**: ${self._get_setting(result.config.env_file, 'MAX_POSITION_USDT')}\n")
            f.write(f"- **Risk Per Trade**: {self._get_setting(result.config.env_file, 'RISK_PER_TRADE_PCT')}%\n")
            f.write(f"- **Max Hold**: {self._get_setting(result.config.env_file, 'MAX_HOLD_SECONDS')}s\n")
            f.write(f"- **Cooldown**: {self._get_setting(result.config.env_file, 'SIGNAL_COOLDOWN_SECONDS')}s\n\n")

            # Performance Summary
            f.write("## Performance Summary\n\n")
            stats = result.stats
            f.write(f"- **Final Equity**: ${stats.get('final_equity', 0):,.2f}\n")
            f.write(f"- **Total Return**: {stats.get('total_return', 0)*100:.2f}%\n")
            f.write(f"- **Max Drawdown**: {stats.get('max_drawdown', 0)*100:.2f}%\n")
            f.write(f"- **Sharpe Ratio**: {stats.get('sharpe', 0):.2f}\n")
            f.write(f"- **Total Trades**: {stats.get('total_trades', 0)}\n")
            f.write(f"- **Win Rate**: {stats.get('win_rate', 0)*100:.1f}%\n")
            f.write(f"- **Avg Win**: ${stats.get('avg_win', 0):.2f}\n")
            f.write(f"- **Avg Loss**: ${stats.get('avg_loss', 0):.2f}\n")
            f.write(f"- **Profit Factor**: {stats.get('profit_factor', 0):.2f}\n")
            f.write(f"- **Expectancy**: ${stats.get('expectancy', 0):.2f}\n")
            f.write(f"- **Total PnL**: ${stats.get('total_pnl', 0):.2f}\n")
            f.write(f"- **Total Fees**: ${stats.get('total_fees', 0):.2f}\n\n")

            # Signal Analysis
            f.write("## Signal Analysis\n\n")
            f.write(f"- **Total Signals**: {stats.get('total_signals', 0)}\n")
            f.write(f"- **Actionable Signals**: {stats.get('actionable_signals', 0)}\n")
            f.write(f"- **Signal Rate**: {stats.get('signal_rate', 0)*100:.1f}%\n")
            f.write(f"- **Total Fills**: {stats.get('total_fills', 0)}\n\n")

            # Direction breakdown
            if result.signals:
                long_sigs = [s for s in result.signals if s["direction"] == "LONG"]
                short_sigs = [s for s in result.signals if s["direction"] == "SHORT"]
                none_sigs = [s for s in result.signals if s["direction"] == "NONE"]

                f.write("### Signal Direction Breakdown\n\n")
                f.write(f"- **LONG**: {len(long_sigs)}\n")
                f.write(f"- **SHORT**: {len(short_sigs)}\n")
                f.write(f"- **NONE**: {len(none_sigs)}\n\n")

                if long_sigs:
                    avg_cascade_long = np.mean([s["cascade_ratio"] for s in long_sigs])
                    avg_ofi_long = np.mean([s["ofi"] for s in long_sigs])
                    avg_prob_long = np.mean([s["probability_up"] for s in long_sigs])
                    f.write(f"**LONG Signals Avg**: Cascade={avg_cascade_long:.2f}, OFI={avg_ofi_long:.3f}, P(Up)={avg_prob_long:.3f}\n\n")

                if short_sigs:
                    avg_cascade_short = np.mean([s["cascade_ratio"] for s in short_sigs])
                    avg_ofi_short = np.mean([s["ofi"] for s in short_sigs])
                    avg_prob_short = np.mean([s["probability_up"] for s in short_sigs])
                    f.write(f"**SHORT Signals Avg**: Cascade={avg_cascade_short:.2f}, OFI={avg_ofi_short:.3f}, P(Up)={avg_prob_short:.3f}\n\n")

            # Rejection analysis
            rejection_signals = [s for s in result.signals if s["direction"] == "NONE"]
            if rejection_signals:
                f.write("### Signal Rejection Reasons\n\n")
                reason_counts = {}
                for s in rejection_signals:
                    reasons = s.get("reasons", "[]")
                    try:
                        reason_list = eval(reasons) if isinstance(reasons, str) else reasons
                        for r in reason_list:
                            reason_counts[r] = reason_counts.get(r, 0) + 1
                    except Exception:
                        pass

                for reason, count in sorted(reason_counts.items(), key=lambda x: -x[1]):
                    f.write(f"- **{reason}**: {count}\n")
                f.write("\n")

            # Trade details
            if result.positions:
                closed = [p for p in result.positions if p.get("is_open") == 0]
                if closed:
                    f.write("## Trade Details\n\n")
                    f.write("| Symbol | Side | Entry | Exit | Qty | PnL | Reason | Hold (s) |\n")
                    f.write("|--------|------|-------|------|-----|-----|--------|----------|\n")
                    for p in closed[:50]:  # Limit to 50 trades
                        hold = ""
                        if p.get("entry_time_ns") and p.get("exit_time_ns"):
                            hold = f"{(p['exit_time_ns'] - p['entry_time_ns']) / 1e9:.0f}"
                        f.write(f"| {p.get('symbol','')} | {p.get('side','')} | "
                                f"{p.get('entry_price',0):.2f} | {p.get('exit_price',0):.2f} | "
                                f"{p.get('quantity',0):.6f} | ${p.get('realized_pnl',0):.2f} | "
                                f"{p.get('exit_reason','')} | {hold} |\n")
                    f.write("\n")

    def _generate_comparative_report(self, report_dir: Path) -> None:
        """Generate comparative analysis across all strategies."""
        report_path = report_dir / "comparative_analysis.md"

        successful = [r for r in self.results if not r.error]
        failed = [r for r in self.results if r.error]

        with open(report_path, "w") as f:
            f.write("# Comparative Strategy Analysis\n\n")
            f.write(f"**Generated**: {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write(f"**Replay File**: {self.replay_file}\n")
            f.write(f"**Replay Speed**: {self.replay_speed}x\n")
            f.write(f"**Strategies Run**: {len(self.results)} ({len(successful)} successful, {len(failed)} failed)\n\n")

            if failed:
                f.write("## Failed Strategies\n\n")
                for r in failed:
                    f.write(f"- **{r.name}**: {r.error}\n")
                f.write("\n")

            if not successful:
                f.write("No successful strategies to compare.\n")
                return

            # Summary table
            f.write("## Performance Comparison\n\n")
            f.write("| Strategy | Return % | Max DD % | Sharpe | Trades | Win Rate | Profit Factor | Expectancy | Total PnL |\n")
            f.write("|----------|----------|----------|--------|--------|----------|---------------|------------|-----------|\n")

            for r in successful:
                s = r.stats
                f.write(f"| {r.name} | {s.get('total_return',0)*100:.2f} | "
                        f"{s.get('max_drawdown',0)*100:.2f} | {s.get('sharpe',0):.2f} | "
                        f"{s.get('total_trades',0)} | {s.get('win_rate',0)*100:.1f}% | "
                        f"{s.get('profit_factor',0):.2f} | ${s.get('expectancy',0):.2f} | "
                        f"${s.get('total_pnl',0):.2f} |\n")
            f.write("\n")

            # Best/Worst
            f.write("## Best & Worst Performers\n\n")
            by_return = sorted(successful, key=lambda r: r.stats.get('total_return', 0), reverse=True)
            by_sharpe = sorted(successful, key=lambda r: r.stats.get('sharpe', 0), reverse=True)
            by_winrate = sorted(successful, key=lambda r: r.stats.get('win_rate', 0), reverse=True)
            by_pf = sorted(successful, key=lambda r: r.stats.get('profit_factor', 0), reverse=True)

            f.write(f"- **Best Total Return**: {by_return[0].name} ({by_return[0].stats.get('total_return',0)*100:.2f}%)\n")
            f.write(f"- **Best Sharpe**: {by_sharpe[0].name} ({by_sharpe[0].stats.get('sharpe',0):.2f})\n")
            f.write(f"- **Best Win Rate**: {by_winrate[0].name} ({by_winrate[0].stats.get('win_rate',0)*100:.1f}%)\n")
            f.write(f"- **Best Profit Factor**: {by_pf[0].name} ({by_pf[0].stats.get('profit_factor',0):.2f})\n\n")

            # Risk comparison
            f.write("## Risk Comparison\n\n")
            f.write("| Strategy | Max DD | Volatility (est) | VaR 95% (est) | Max Daily Loss |\n")
            f.write("|----------|--------|------------------|---------------|----------------|\n")
            for r in successful:
                s = r.stats
                f.write(f"| {r.name} | {s.get('max_drawdown',0)*100:.2f}% | "
                        f"{abs(s.get('min_daily_pnl',0))/max(s.get('final_equity',1),1)*100:.2f}% | "
                        f"N/A | ${abs(s.get('min_daily_pnl',0)):.2f} |\n")
            f.write("\n")

            # Signal efficiency
            f.write("## Signal Efficiency\n\n")
            f.write("| Strategy | Total Signals | Actionable | Signal Rate | Fills | Fill Rate |\n")
            f.write("|----------|---------------|------------|-------------|-------|-----------|\n")
            for r in successful:
                s = r.stats
                fill_rate = s.get('total_fills', 0) / max(s.get('actionable_signals', 1), 1) * 100
                f.write(f"| {r.name} | {s.get('total_signals',0)} | "
                        f"{s.get('actionable_signals',0)} | {s.get('signal_rate',0)*100:.1f}% | "
                        f"{s.get('total_fills',0)} | {fill_rate:.1f}% |\n")
            f.write("\n")

            # Parameter comparison
            f.write("## Key Parameter Comparison\n\n")
            f.write("| Strategy | Mode | Cascade Thresh | OFI Thresh | Min Edge | Max Pos | Risk % | Hold (s) | Cooldown |\n")
            f.write("|----------|------|----------------|------------|----------|---------|--------|----------|----------|\n")
            for r in successful:
                f.write(f"| {r.name} | "
                        f"{self._get_setting(r.config.env_file, 'STRATEGY_MODE')} | "
                        f"{self._get_setting(r.config.env_file, 'CASCADE_THRESHOLD')} | "
                        f"{self._get_setting(r.config.env_file, 'OFI_THRESHOLD')} | "
                        f"{self._get_setting(r.config.env_file, 'MIN_EDGE')} | "
                        f"${self._get_setting(r.config.env_file, 'MAX_POSITION_USDT')} | "
                        f"{self._get_setting(r.config.env_file, 'RISK_PER_TRADE_PCT')}% | "
                        f"{self._get_setting(r.config.env_file, 'MAX_HOLD_SECONDS')} | "
                        f"{self._get_setting(r.config.env_file, 'SIGNAL_COOLDOWN_SECONDS')} |\n")
            f.write("\n")

            # Recommendations
            f.write("## Recommendations\n\n")
            self._write_recommendations(f, successful)

    def _write_recommendations(self, f, successful: list[StrategyResult]) -> None:
        """Write improvement recommendations based on analysis."""
        f.write("### Immediate Improvements\n\n")

        # Find strategies with issues
        for r in successful:
            s = r.stats
            issues = []

            if s.get('total_trades', 0) < 10:
                issues.append("Very low trade count - consider lowering thresholds")
            if s.get('win_rate', 0) < 0.4:
                issues.append("Low win rate - tighten entry criteria or switch to reversion")
            if s.get('profit_factor', 0) < 1.2:
                issues.append("Low profit factor - improve risk/reward or filter quality")
            if s.get('max_drawdown', 0) > 0.1:
                issues.append("High drawdown - reduce position size or add stricter risk limits")
            if s.get('sharpe', 0) < 1.0:
                issues.append("Low Sharpe - optimize parameters or add regime filter")

            if issues:
                f.write(f"**{r.name}**:\n")
                for issue in issues:
                    f.write(f"- {issue}\n")
                f.write("\n")

        f.write("### Parameter Optimization Suggestions\n\n")
        f.write("1. **Cascade Threshold**: Test range 2.0-5.0 for momentum, 4.0-8.0 for reversion\n")
        f.write("2. **OFI Threshold**: Test 0.10-0.30; disable (0.0) for pure Hawkes strategies\n")
        f.write("3. **Min Edge**: Optimize per asset class (crypto: 0.002-0.01, equities: 0.005-0.02)\n")
        f.write("4. **Max Hold**: Crypto 60-300s, Equities 300-900s, Commodities 900-3600s\n")
        f.write("5. **Cooldown**: Inverse to signal frequency (10-60s for high freq, 60-300s for low)\n\n")

        f.write("### Feature Engineering Opportunities\n\n")
        f.write("1. **Funding Rate**: Add perpetual funding rate as regime filter\n")
        f.write("2. **Basis/Spot-Futures**: Calendar spread signals for mean reversion\n")
        f.write("3. **Volume Profile**: Volume-weighted price levels for better SL/TP\n")
        f.write("4. **Cross-Asset Correlation**: BTC dominance, ETH/BTC ratio for crypto\n")
        f.write("5. **Macro Events**: FOMC, CPI, earnings calendar for equities\n")
        f.write("6. **Seasonality**: Commodity seasonal patterns (gold in Q4, crude driving season)\n\n")

        f.write("### Architecture Improvements\n\n")
        f.write("1. **Multi-Exchange**: Aggregate Binance, Bybit, OKX, Deribit liquidations\n")
        f.write("2. **Smart Order Routing**: TWAP/VWAP for size > $100k notional\n")
        f.write("3. **Portfolio Margining**: Cross-margin optimization across symbols\n")
        f.write("4. **Dynamic Sizing**: Kelly criterion with drawdown-adjusted capital\n")
        f.write("5. **Regime Detection**: HMM for bull/bear/sideways regime classification\n")
        f.write("6. **Ensemble Signals**: Combine Hawkes+OFI+Funding+Basis for robustness\n\n")

    def _get_setting(self, env_file: str, key: str) -> str:
        """Extract a setting value from env file."""
        try:
            with open(env_file) as f:
                for line in f:
                    if line.startswith(f"{key}="):
                        return line.split("=", 1)[1].strip()
        except Exception:
            pass
        return "N/A"

    def _get_symbols_from_env(self, env_file: str) -> str:
        """Extract symbols from env file."""
        return self._get_setting(env_file, "SYMBOLS")


async def main():
    parser = argparse.ArgumentParser(description="Run multiple strategies on replay data")
    parser.add_argument("--replay-file", default="fixtures/sample.jsonl", help="Replay data file")
    parser.add_argument("--replay-speed", type=float, default=100.0, help="Replay speed factor")
    parser.add_argument("--output-dir", default="results", help="Output directory")
    parser.add_argument("--strategies-dir", default="strategies", help="Strategies directory")
    parser.add_argument("--parallel", action="store_true", help="Run strategies in parallel")
    parser.add_argument("--list", action="store_true", help="List discovered strategies and exit")

    args = parser.parse_args()

    # Setup logging
    logger.remove()
    logger.add(sys.stdout, level="INFO", format="<green>{time:HH:mm:ss}</green> | <level>{level: <8}</level> | {message}")

    replay_path = Path(args.replay_file)
    if not replay_path.exists():
        logger.error(f"Replay file not found: {replay_path}")
        sys.exit(1)

    output_base = Path(args.output_dir)
    strategies_dir = Path(args.strategies_dir)

    if not strategies_dir.exists():
        logger.error(f"Strategies directory not found: {strategies_dir}")
        sys.exit(1)

    orchestrator = MultiStrategyOrchestrator(
        replay_file=str(replay_path),
        replay_speed=args.replay_speed,
        output_base=output_base,
        strategies_dir=strategies_dir,
    )

    configs = orchestrator.discover_strategies()

    if args.list:
        print(f"Discovered {len(configs)} strategies:")
        for c in configs:
            print(f"  - {c.name} (port {c.dashboard_port})")
        return

    logger.info(f"Running {len(configs)} strategies on {replay_path} at {args.replay_speed}x speed")
    logger.info(f"Output directory: {output_base}")

    # Clean previous results
    if output_base.exists():
        shutil.rmtree(output_base)
    output_base.mkdir(parents=True)

    # Run all strategies
    results = await orchestrator.run_all(parallel=args.parallel)

    # Generate reports
    orchestrator.generate_reports()

    # Summary
    successful = [r for r in results if not r.error]
    logger.success(f"Completed: {len(successful)}/{len(results)} strategies successful")
    for r in successful:
        s = r.stats
        logger.info(f"  {r.name}: Return={s.get('total_return',0)*100:.2f}%, "
                    f"DD={s.get('max_drawdown',0)*100:.2f}%, "
                    f"Trades={s.get('total_trades',0)}, "
                    f"WinRate={s.get('win_rate',0)*100:.1f}%")

    logger.info(f"Reports available in: {output_base}/analysis/")


if __name__ == "__main__":
    # Need numpy for report generation
    import numpy as np
    asyncio.run(main())