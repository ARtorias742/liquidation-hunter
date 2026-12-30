#!/usr/bin/env python3
"""
Comprehensive Experiment Runner for Liquidation Hunter.

Runs experiments across all Indian market universes:
- Nifty50 (Large Cap)
- Nifty Midcap 150
- Nifty Smallcap 250
- MCX Commodities
- Delta Exchange India Crypto Futures

Target: ₹2000 capital, ₹100-200 profit in 30 days, 10,000+ trades per experiment
"""
from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.experiments.experiment_runner import (
    ExperimentRunner, ExperimentConfig, MultiExperimentOrchestrator
)
from src.experiments.universe_manager import MarketSegment
from src.experiments.terminal import LowLatencyTerminal, TerminalBenchmark, TerminalUI


async def run_single_universe(
    universe: str,
    capital: float = 2000.0,
    target_min: float = 100.0,
    target_max: float = 200.0,
    days: int = 30,
    min_trades: int = 10000,
    output_dir: str = "experiments/results",
    symbols_limit: int = 20,
):
    """Run experiment for a single universe."""
    
    universe_map = {
        "nifty50": MarketSegment.NIFTY50,
        "midcap": MarketSegment.MIDCAP,
        "smallcap": MarketSegment.SMALLCAP,
        "mcx": MarketSegment.MCX_COMMODITIES,
        "crypto": MarketSegment.CRYPTO_FUTURES,
    }
    
    if universe not in universe_map:
        print(f"Unknown universe: {universe}")
        return
    
    segment = universe_map[universe]
    
    # Import universe manager
    from src.experiments.universe_manager import UniverseManager
    um = UniverseManager()
    universe_config = um.get_universe(segment)
    symbols = universe_config.symbols[:symbols_limit]
    
    config = ExperimentConfig(
        name=f"{universe}_experiment",
        universe_segment=segment,
        symbols=symbols,
        initial_capital=capital,
        target_profit_min=target_min,
        target_profit_max=target_max,
        target_days=days,
        min_trades=min_trades,
        output_dir=output_dir,
    )
    
    runner = ExperimentRunner(config)
    result = await runner.run()
    
    print(f"\n{'='*60}")
    print(f"RESULT: {universe.upper()}")
    print(f"{'='*60}")
    print(f"Return: {result.total_return_pct:.2f}% (₹{result.total_return:,.0f})")
    print(f"Target: {'ACHIEVED' if result.target_achieved else 'MISSED'} (₹{target_min}-{target_max})")
    print(f"Trades: {result.total_trades:,}")
    print(f"Win Rate: {result.win_rate:.1%}")
    print(f"Profit Factor: {result.profit_factor:.2f}")
    print(f"Max Drawdown: {result.max_drawdown_pct:.2f}%")
    print(f"Sharpe: {result.sharpe_ratio:.2f}")
    print(f"Sortino: {result.sortino_ratio:.2f}")
    print(f"Calmar: {result.calmar_ratio:.2f}")
    print(f"VaR 95%: ₹{result.var_95:,.0f}")
    print(f"CVaR 95%: ₹{result.cvar_95:,.0f}")
    if result.error:
        print(f"Error: {result.error}")
    print(f"{'='*60}")


async def run_all_universes(
    capital: float = 2000.0,
    target_min: float = 100.0,
    target_max: float = 200.0,
    days: int = 30,
    min_trades: int = 10000,
    output_dir: str = "experiments/results",
    parallel: int = 1,
    symbols_limit: int = 20,
):
    """Run experiments for all universes."""
    
    base_config = ExperimentConfig(
        name="base",
        universe_segment=MarketSegment.NIFTY50,
        symbols=[],
        initial_capital=capital,
        target_profit_min=target_min,
        target_profit_max=target_max,
        target_days=days,
        min_trades=min_trades,
        output_dir=output_dir,
    )
    
    orchestrator = MultiExperimentOrchestrator(
        base_config=base_config,
        output_base=Path(output_dir),
        max_parallel=parallel,
    )
    
    results = await orchestrator.run_all()
    
    print(f"\n{'='*60}")
    print("COMPREHENSIVE EXPERIMENT SUMMARY")
    print(f"{'='*60}")
    for r in results:
        if r.error:
            print(f"  {r.config.universe_segment.value}: ERROR - {r.error}")
        else:
            status = "✅" if r.target_achieved else "❌"
            print(f"  {r.config.universe_segment.value}: {status} "
                  f"Return={r.total_return_pct:.2f}% Trades={r.total_trades:,} "
                  f"WinRate={r.win_rate:.1%} Sharpe={r.sharpe_ratio:.2f} "
                  f"MaxDD={r.max_drawdown_pct:.2f}%")
    print(f"{'='*60}")


async def run_terminal_demo():
    """Run terminal demo with benchmarking."""
    from src.experiments.universe_manager import get_nifty50_universe
    
    universe = get_nifty50_universe()
    symbols = universe.symbols[:10]
    
    print("Creating Low-Latency Terminal...")
    terminal = LowLatencyTerminal(
        symbols=symbols,
        initial_capital=2000.0,
        max_position_pct=0.10,
        max_daily_loss_pct=0.03,
        latency_target_ms=1.0,
    )
    
    # Run benchmark
    print("\nRunning benchmark...")
    results = terminal.run_benchmark(10000)
    print(f"Orders/sec: {results['orders_per_second']:.0f}")
    print(f"Avg latency: {results['latency_avg_ms']:.3f}ms")
    print(f"P99 latency: {results['latency_p99_ms']:.3f}ms")
    print(f"Target met: {results['target_met']}")
    
    # Run full benchmark suite
    print("\nRunning full benchmark suite...")
    benchmark = TerminalBenchmark(terminal)
    full_results = benchmark.run_full_benchmark()
    print(f"Overall Score: {full_results['overall_score']:.1f}/100")
    
    # Run UI
    print("\nStarting Terminal UI...")
    ui = TerminalUI(terminal)
    ui.run()


async def run_terminal_server(
    symbols: list[str],
    capital: float = 2000.0,
    host: str = "127.0.0.1",
    port: int = 8001,
):
    """Run terminal WebSocket server."""
    from src.experiments.terminal import AsyncTerminalServer
    
    terminal = LowLatencyTerminal(symbols=symbols, initial_capital=capital)
    server = AsyncTerminalServer(terminal, host, port)
    await server.start()


def main():
    parser = argparse.ArgumentParser(description="Liquidation Hunter - Comprehensive Experiments")
    subparsers = parser.add_subparsers(dest="command", help="Commands")
    
    # Single universe experiment
    single = subparsers.add_parser("single", help="Run single universe experiment")
    single.add_argument("--universe", choices=["nifty50", "midcap", "smallcap", "mcx", "crypto"], required=True)
    single.add_argument("--capital", type=float, default=2000.0)
    single.add_argument("--target-min", type=float, default=100.0)
    single.add_argument("--target-max", type=float, default=200.0)
    single.add_argument("--days", type=int, default=30)
    single.add_argument("--min-trades", type=int, default=10000)
    single.add_argument("--output-dir", default="experiments/results")
    single.add_argument("--symbols", type=int, default=20)
    
    # All universes experiment
    all_parser = subparsers.add_parser("all", help="Run all universe experiments")
    all_parser.add_argument("--capital", type=float, default=2000.0)
    all_parser.add_argument("--target-min", type=float, default=100.0)
    all_parser.add_argument("--target-max", type=float, default=200.0)
    all_parser.add_argument("--days", type=int, default=30)
    all_parser.add_argument("--min-trades", type=int, default=10000)
    all_parser.add_argument("--output-dir", default="experiments/results")
    all_parser.add_argument("--parallel", type=int, default=1)
    all_parser.add_argument("--symbols", type=int, default=20)
    
    # Terminal demo
    term = subparsers.add_parser("terminal", help="Run terminal demo with benchmarking")
    
    # Terminal server
    server = subparsers.add_parser("server", help="Run terminal WebSocket server")
    server.add_argument("--symbols", nargs="+", default=["RELIANCE", "TCS", "HDFCBANK"])
    server.add_argument("--capital", type=float, default=2000.0)
    server.add_argument("--host", default="127.0.0.1")
    server.add_argument("--port", type=int, default=8001)
    
    args = parser.parse_args()
    
    if args.command == "single":
        asyncio.run(run_single_universe(
            universe=args.universe,
            capital=args.capital,
            target_min=args.target_min,
            target_max=args.target_max,
            days=args.days,
            min_trades=args.min_trades,
            output_dir=args.output_dir,
            symbols_limit=args.symbols,
        ))
    elif args.command == "all":
        asyncio.run(run_all_universes(
            capital=args.capital,
            target_min=args.target_min,
            target_max=args.target_max,
            days=args.days,
            min_trades=args.min_trades,
            output_dir=args.output_dir,
            parallel=args.parallel,
            symbols_limit=args.symbols,
        ))
    elif args.command == "terminal":
        asyncio.run(run_terminal_demo())
    elif args.command == "server":
        asyncio.run(run_terminal_server(
            symbols=args.symbols,
            capital=args.capital,
            host=args.host,
            port=args.port,
        ))
    else:
        parser.print_help()


if __name__ == "__main__":
    main()