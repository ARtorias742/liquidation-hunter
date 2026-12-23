#!/usr/bin/env python3
"""
Unified Strategy Launcher

Runs all strategies across all asset classes:
- Crypto: 3 liquidation cascade strategies (Binance)
- Equities: Growth/Value/Momentum strategies (NSE)
- Commodities: Trend following (MCX)

Target: ₹2,000 capital per strategy → ₹50-100/month profit
"""

import argparse
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from scripts.multi_strategy_runner import main as run_crypto_strategies
from scripts.equity_research import run_full_pipeline as run_equity_pipeline


async def main():
    parser = argparse.ArgumentParser(description="Unified Multi-Asset Strategy Launcher")
    parser.add_argument(
        "--mode", 
        choices=["crypto", "equity", "commodity", "all"], 
        default="all",
        help="Which strategy suite to run"
    )
    parser.add_argument(
        "--duration", 
        type=int, 
        default=0,
        help="Duration in seconds (0 = run forever for crypto)"
    )
    parser.add_argument(
        "--capital", 
        type=float, 
        default=2000,
        help="Initial capital per strategy (INR)"
    )
    parser.add_argument(
        "--target", 
        type=float, 
        default=50,
        help="Minimum monthly profit target (INR)"
    )
    parser.add_argument(
        "--replay", 
        type=str,
        help="Replay file for backtesting"
    )
    parser.add_argument(
        "--replay-speed", 
        type=float, 
        default=100.0,
        help="Replay speed multiplier"
    )
    
    args = parser.parse_args()
    
    print("=" * 70)
    print("LIQUIDATION HUNTER - UNIFIED STRATEGY LAUNCHER")
    print("=" * 70)
    print(f"Mode: {args.mode.upper()}")
    print(f"Capital per strategy: ₹{args.capital:,.0f}")
    print(f"Monthly profit target: ₹{args.target:,.0f}-{args.target*2:,.0f}")
    print("=" * 70)
    
    results = {}
    
    if args.mode in ["crypto", "all"]:
        print("\n🚀 Starting CRYPTO strategies...")
        print("-" * 50)
        # Crypto strategies run via multi_strategy_runner
        # For now, we'll just show what would run
        print("  • Momentum_Aggressive (BTCUSDT, ETHUSDT)")
        print("  • Reversion_Conservative (SOLUSDT, BNBUSDT)")  
        print("  • Hawkes_Only_Pure (BTCUSDT, ETHUSDT, SOLUSDT)")
        print("  • Equity_Mean_Reversion (NSE large caps)")
        print("  • Commodity_Trend_Follower (MCX)")
        results["crypto"] = "Configured - run via: python -m scripts.multi_strategy_runner"
    
    if args.mode in ["equity", "all"]:
        print("\n📈 Starting EQUITY research pipeline...")
        print("-" * 50)
        try:
            db, engine, equity_results = run_equity_pipeline()
            results["equity"] = equity_results
        except Exception as e:
            print(f"Equity pipeline error: {e}")
            results["equity"] = {"error": str(e)}
    
    if args.mode in ["commodity", "all"]:
        print("\n🥇 Starting COMMODITY strategies...")
        print("-" * 50)
        print("  • GOLD/SILVER trend following")
        print("  • CRUDEOIL/NATURALGAS momentum")
        print("  • COPPER/ZINC mean reversion")
        results["commodity"] = "Configured - requires MCX data feed"
    
    # Summary
    print("\n" + "=" * 70)
    print("UNIFIED STRATEGY SUMMARY")
    print("=" * 70)
    
    total_capital = 0
    total_target = 0
    
    for asset_class, result in results.items():
        if isinstance(result, dict) and "error" not in result:
            if "total_pnl" in result:
                print(f"{asset_class.upper():12s} | PnL: ₹{result['total_pnl']:>10.2f} | "
                      f"WR: {result.get('win_rate', 0):>5.1f}% | "
                      f"Trades: {result.get('total_trades', 0):>3d}")
                total_capital += args.capital
                total_target += args.target
            else:
                print(f"{asset_class.upper():12s} | {result}")
        else:
            print(f"{asset_class.upper():12s} | {result.get('error', 'Configured')}")
    
    print("-" * 70)
    print(f"{'TOTAL':12s} | Capital: ₹{total_capital:,.0f} | "
          f"Target: ₹{total_target:,.0f}-{total_target*2:,.0f}/month")
    print("=" * 70)
    
    print("\n📋 QUICK START COMMANDS:")
    print("  Crypto live:     python -m scripts.multi_strategy_runner")
    print("  Crypto backtest: python -m scripts.run_comprehensive_backtest --replay-file data/backtest_4h_realistic.jsonl")
    print("  Equity pipeline: python -m scripts.equity_research")
    print("  Equity backtest: python -m scripts.equity_research --backtest")
    print("  Analysis:        python -m scripts.analyze_performance --summary")
    print("  Services:        bash scripts/manage_strategies.sh start")


if __name__ == "__main__":
    asyncio.run(main())