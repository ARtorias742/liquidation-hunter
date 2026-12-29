#!/usr/bin/env python3
"""
Liquidation Hunter - Complete Trading Engine

Unified trading engine that combines:
- Live data feeds (Binance, Delta, Kite/NSE/MCX)
- Multi-strategy execution (Scalp, Swing, Position, Commodity)
- Risk management (kill switches, position limits, DD controls)
- Real-time analytics & reporting
- Systemd service integration

Usage:
    python -m scripts.trading_engine --mode live --config config/trading.yaml
    python -m scripts.trading_engine --mode backtest --config config/backtest.yaml
"""

import asyncio
import json
import signal
import sys
import time
import os
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Any, Callable
from enum import Enum
import yaml


class EngineMode(Enum):
    LIVE = "live"
    BACKTEST = "backtest"
    PAPER = "paper"
    REPLAY = "replay"


class StrategyType(Enum):
    SCALP = "scalp"
    SWING = "swing"
    POSITION = "position"
    COMMODITY_TREND = "commodity_trend"
    EQUITY_MEAN_REVERSION = "equity_mean_reversion"
    ARBITRAGE = "arbitrage"


@dataclass
class EngineConfig:
    mode: EngineMode = EngineMode.PAPER
    initial_capital: float = 2000.0  # INR
    target_monthly_profit: float = 500.0  # INR
    max_daily_drawdown_pct: float = 0.05  # 5%
    max_positions: int = 10
    max_position_pct: float = 0.20  # 20% per position
    max_sector_pct: float = 0.30
    commission_bps: float = 2.0  # 2 bps
    slippage_bps: float = 1.0
    max_leverage: float = 1.0
    kill_switch_daily_dd: float = 0.05
    kill_switch_total_dd: float = 0.15
    
    # Data feeds
    enable_binance: bool = True
    enable_delta: bool = False
    enable_kite_nse: bool = False
    enable_kite_mcx: bool = False
    enable_kite_ncdex: bool = False
    
    # API Keys (from environment)
    binance_api_key: str = ""
    binance_api_secret: str = ""
    delta_api_key: str = ""
    delta_api_secret: str = ""
    kite_api_key: str = ""
    kite_access_token: str = ""
    
    # Strategy configs
    strategies: List[Dict] = field(default_factory=list)
    
    # Data
    data_dir: str = "data"
    log_dir: str = "logs"
    report_dir: str = "reports"


class TradingEngine:
    """
    Main trading engine orchestrating all components.
    """
    
    def __init__(self, config: EngineConfig):
        self.config = config
        self.running = False
        self.start_time = time.time()
        
        # State
        self.capital = config.initial_capital
        self.positions: Dict[str, Dict] = {}
        self.open_orders: Dict[str, Dict] = {}
        self.trade_history: List[Dict] = []
        self.daily_pnl = 0.0
        self.max_equity = config.initial_capital
        self.kill_switch_active = False
        
        # Components
        self.data_manager = None
        self.strategy_engines: Dict[str, Any] = {}
        self.risk_manager = None
        self.execution_engine = None
        self.analytics = None
        
        # Stats
        self.stats = {
            "total_trades": 0,
            "winning_trades": 0,
            "losing_trades": 0,
            "total_pnl": 0.0,
            "total_fees": 0.0,
            "max_drawdown": 0.0,
            "max_drawdown_pct": 0.0,
            "start_time": time.time(),
        }
        
        # Setup signal handlers
        signal.signal(signal.SIGINT, self._signal_handler)
        signal.signal(signal.SIGTERM, self._signal_handler)
    
    def _signal_handler(self, signum, frame):
        print(f"\n🛑 Received signal {signum}, shutting down gracefully...")
        asyncio.create_task(self.shutdown())
    
    async def initialize(self):
        """Initialize all engine components"""
        print("🚀 Initializing Trading Engine...")
        
        # Create directories
        for dir_path in [self.config.data_dir, self.config.log_dir, self.config.report_dir]:
            Path(dir_path).mkdir(parents=True, exist_ok=True)
        
        # Initialize data manager
        from scripts.unified_data_manager import UnifiedDataManager
        self.data_manager = UnifiedDataManager(self._on_market_data)
        
        # Initialize data feeds based on config
        await self._initialize_feeds()
        
        # Initialize strategies
        await self._initialize_strategies()
        
        # Initialize risk manager
        self.risk_manager = RiskManager(self.config)
        
        # Initialize execution engine
        self.execution_engine = ExecutionEngine(self.config)
        
        # Initialize analytics
        from scripts.unified_data_manager import MarketAnalyzer
        self.analytics = MarketAnalyzer([])
        
        print("✅ Trading Engine initialized")
    
    async def _initialize_feeds(self):
        """Initialize data feeds based on config"""
        
        if self.config.enable_binance:
            self.data_manager.create_binance("binance_futures", testnet=False)
            print("✅ Binance Futures feed created")
        
        if self.config.enable_delta:
            # Delta Exchange would be initialized here
            print("⚠️ Delta Exchange feed not yet implemented")
        
        if self.config.enable_kite_nse:
            print("⚠️ Kite NSE feed requires Kite Connect credentials")
        
        if self.config.enable_kite_mcx:
            print("⚠️ Kite MCX feed requires Kite Connect credentials")
        
        if self.config.enable_kite_ncdex:
            print("⚠️ Kite NCDEX feed requires Kite Connect credentials")
    
    async def _initialize_strategies(self):
        """Initialize trading strategies from config"""
        
        default_strategies = [
            {
                "name": "scalp_crypto",
                "type": StrategyType.SCALP,
                "symbols": ["BTCUSDT", "ETHUSDT", "SOLUSDT"],
                "exchange": "binance",
                "params": {
                    "cascade_threshold": 2.0,
                    "ofi_threshold": 0.10,
                    "min_edge": 0.003,
                    "max_hold_seconds": 180,
                    "stop_loss_pct": 0.02,
                    "take_profit_pct": 0.03,
                    "risk_per_trade_pct": 0.02,
                    "cooldown_seconds": 15,
                },
                "capital_allocation": 0.30,  # 30% of capital
            },
            {
                "name": "swing_crypto",
                "type": StrategyType.SWING,
                "symbols": ["BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT"],
                "exchange": "binance",
                "params": {
                    "supertrend_period": 10,
                    "supertrend_multiplier": 3.0,
                    "max_hold_hours": 4,
                    "stop_loss_pct": 0.02,
                    "take_profit_pct": 0.04,
                    "risk_per_trade_pct": 0.015,
                },
                "capital_allocation": 0.30,
            },
            {
                "name": "equity_mean_reversion",
                "type": StrategyType.EQUITY_MEAN_REVERSION,
                "symbols": ["RELIANCE", "TCS", "HDFCBANK", "INFY", "ICICIBANK"],
                "exchange": "nse",
                "params": {
                    "rsi_period": 2,
                    "oversold": 10,
                    "overbought": 90,
                    "max_hold_days": 10,
                    "stop_loss_pct": 0.03,
                    "take_profit_pct": 0.05,
                },
                "capital_allocation": 0.20,
            },
            {
                "name": "commodity_trend",
                "type": StrategyType.COMMODITY_TREND,
                "symbols": ["GOLD", "SILVER", "CRUDEOIL", "COPPER"],
                "exchange": "mcx",
                "params": {
                    "supertrend_period": 10,
                    "supertrend_multiplier": 3.0,
                    "max_hold_days": 5,
                    "stop_loss_pct": 0.02,
                    "take_profit_pct": 0.05,
                },
                "capital_allocation": 0.20,
            },
        ]
        
        # Merge with config strategies
        all_strategies = self.config.strategies + default_strategies
        
        for strat_config in all_strategies:
            strategy = await self._create_strategy(strat_config)
            if strategy:
                self.strategy_engines[strat_config["name"]] = strategy
                print(f"✅ Strategy loaded: {strat_config['name']} ({strat_config['type'].value})")
    
    async def _create_strategy(self, config: Dict) -> Optional[Any]:
        """Factory to create strategy instances"""
        strategy_type = config.get("type")
        name = config.get("name")
        params = config.get("params", {})
        symbols = config.get("symbols", [])
        exchange = config.get("exchange", "binance")
        capital_alloc = config.get("capital_allocation", 0.25)
        
        strategy = None
        
        if strategy_type == StrategyType.SCALP:
            from scripts.trading_strategies import ScalpStrategy
            strategy = ScalpStrategy(name, symbols, params, capital_alloc)
        elif strategy_type == StrategyType.SWING:
            from scripts.trading_strategies import SwingStrategy
            strategy = SwingStrategy(name, symbols, params, capital_alloc)
        elif strategy_type == StrategyType.POSITION:
            from scripts.trading_strategies import PositionStrategy
            strategy = PositionStrategy(name, symbols, params, capital_alloc)
        elif strategy_type == StrategyType.COMMODITY_TREND:
            from scripts.trading_strategies import CommodityTrendStrategy
            strategy = CommodityTrendStrategy(name, symbols, params, capital_alloc)
        elif strategy_type == StrategyType.EQUITY_MEAN_REVERSION:
            from scripts.trading_strategies import EquityMeanReversionStrategy
            strategy = EquityMeanReversionStrategy(name, symbols, params, capital_alloc)
        elif strategy_type == StrategyType.ARBITRAGE:
            from scripts.trading_strategies import ArbitrageStrategy
            strategy = ArbitrageStrategy(name, symbols, params, capital_alloc)
        
        if strategy:
            strategy.exchange = exchange
            strategy.engine = self  # Reference to engine for data access
        
        return strategy
    
    def _on_market_data(self, market_data: Any):
        """Handle incoming market data"""
        # Forward to all strategies
        for strategy in self.strategy_engines.values():
            try:
                if hasattr(strategy, 'on_market_data'):
                    asyncio.create_task(strategy.on_market_data(market_data))
            except Exception as e:
                print(f"Strategy error: {e}")
        
        # Update analytics
        if self.analytics:
            self.analytics.data.append(market_data)
    
    async def run(self):
        """Main engine loop"""
        self.running = True
        print(f"\n🚀 Trading Engine started in {self.config.mode.value} mode")
        print(f"   Capital: ₹{self.config.initial_capital:,.2f}")
        print(f"   Target: ₹{self.config.target_monthly_profit:,.2f}/month")
        print(f"   Max DD: {self.config.max_daily_drawdown_pct*100:.1f}% daily, {self.config.kill_switch_total_dd*100:.1f}% total")
        print()
        
        # Start data feeds
        await self._start_feeds()
        
        # Main loop
        last_report = time.time()
        report_interval = 60  # seconds
        
        try:
            while self.running:
                # Check kill switches
                if self._check_kill_switches():
                    print("🛑 Kill switch triggered, shutting down...")
                    break
                
                # Process strategy signals
                await self._process_strategies()
                
                # Update positions
                await self._update_positions()
                
                # Risk checks
                self.risk_manager.check_portfolio_risk(self)
                
                # Periodic reporting
                if time.time() - last_report > report_interval:
                    await self._print_status()
                    last_report = time.time()
                
                await asyncio.sleep(1)  # Main loop tick
                
        except asyncio.CancelledError:
            pass
        except Exception as e:
            print(f"❌ Engine error: {e}")
            import traceback
            traceback.print_exc()
        finally:
            await self.shutdown()
    
    async def _start_feeds(self):
        """Start all data feeds"""
        # In live mode, would start WebSocket connections
        # For now, we'll use the data manager's feeds
        pass
    
    async def _process_strategies(self):
        """Process all strategy signals"""
        for name, strategy in self.strategy_engines.items():
            try:
                signals = await strategy.generate_signals()
                for signal in signals:
                    await self._execute_signal(signal, strategy)
            except Exception as e:
                print(f"Strategy {name} error: {e}")
    
    async def _execute_signal(self, signal: Dict, strategy: Any):
        """Execute a trading signal"""
        # Risk check
        if not self.risk_manager.validate_signal(signal, self):
            return
        
        # Execute via execution engine
        result = await self.execution_engine.execute(signal, self)
        
        if result.get("success"):
            self.stats["total_trades"] += 1
            if result.get("pnl", 0) > 0:
                self.stats["winning_trades"] += 1
            else:
                self.stats["losing_trades"] += 1
            self.stats["total_pnl"] += result.get("pnl", 0)
            self.stats["total_fees"] += result.get("fees", 0)
    
    async def _update_positions(self):
        """Update open positions with current market data"""
        for symbol, position in list(self.positions.items()):
            # Update unrealized PnL
            # Check stop loss / take profit
            # Update trailing stops
            pass
    
    def _check_kill_switches(self) -> bool:
        """Check all kill switch conditions"""
        equity = self.capital + sum(p.get("unrealized_pnl", 0) for p in self.positions.values())
        
        # Total drawdown
        total_dd = (self.config.initial_capital - equity) / self.config.initial_capital
        if total_dd >= self.config.kill_switch_total_dd:
            print(f"🛑 TOTAL DRAWDOWN KILL SWITCH: {total_dd*100:.1f}%")
            self.kill_switch_active = True
            return True
        
        # Daily drawdown
        daily_dd = (self.max_equity - equity) / self.max_equity
        if daily_dd >= self.config.kill_switch_daily_dd:
            print(f"🛑 DAILY DRAWDOWN KILL SWITCH: {daily_dd*100:.1f}%")
            self.kill_switch_active = True
            return True
        
        # Update max equity
        if equity > self.max_equity:
            self.max_equity = equity
        
        return False
    
    async def _print_status(self):
        """Print engine status"""
        equity = self.capital + sum(p.get("unrealized_pnl", 0) for p in self.positions.values())
        daily_pnl = equity - self.config.initial_capital
        dd_pct = (self.max_equity - equity) / self.max_equity * 100 if self.max_equity > 0 else 0
        
        print(f"\n{'='*60}")
        print(f"📊 ENGINE STATUS | {datetime.now().strftime('%H:%M:%S')}")
        print(f"{'='*60}")
        print(f"   Capital: ₹{self.capital:,.2f} | Equity: ₹{equity:,.2f}")
        print(f"   Daily PnL: ₹{daily_pnl:+,.2f} | DD: {dd_pct:.2f}%")
        print(f"   Positions: {len(self.positions)} | Trades: {self.stats['total_trades']}")
        print(f"   Win Rate: {self.stats['winning_trades']}/{self.stats['total_trades']} "
              f"({self.stats['winning_trades']/max(1,self.stats['total_trades'])*100:.1f}%)")
        print(f"   Total PnL: ₹{self.stats['total_pnl']:+,.2f} | Fees: ₹{self.stats['total_fees']:,.2f}")
        print(f"   Max DD: {self.stats['max_drawdown_pct']:.2f}%")
        print(f"   Kill Switch: {'ACTIVE' if self.kill_switch_active else 'OK'}")
        
        # Per-strategy status
        for name, strategy in self.strategy_engines.items():
            if hasattr(strategy, 'get_status'):
                status = strategy.get_status()
                print(f"   {name}: {status}")
    
    async def shutdown(self):
        """Graceful shutdown"""
        print("\n🛑 Shutting down Trading Engine...")
        self.running = False
        
        # Close all positions
        for symbol, position in list(self.positions.items()):
            print(f"   Closing position: {symbol}")
            # Would close via execution engine
        
        # Stop data feeds
        # Generate final report
        await self._generate_final_report()
        
        print("✅ Shutdown complete")
    
    async def _generate_final_report(self):
        """Generate final session report"""
        report = f"""
# Trading Session Report
**Date**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
**Duration**: {(time.time() - self.stats['start_time']) / 3600:.2f} hours

## Summary
- Initial Capital: ₹{self.config.initial_capital:,.2f}
- Final Equity: ₹{self.capital + sum(p.get('unrealized_pnl', 0) for p in self.positions.values()):,.2f}
- Total PnL: ₹{self.stats['total_pnl']:+,.2f}
- Total Fees: ₹{self.stats['total_fees']:,.2f}
- Net PnL: ₹{self.stats['total_pnl'] - self.stats['total_fees']:+,.2f}
- Total Trades: {self.stats['total_trades']}
- Win Rate: {self.stats['winning_trades']}/{self.stats['total_trades']} ({self.stats['winning_trades']/max(1,self.stats['total_trades'])*100:.1f}%)
- Max Drawdown: {self.stats['max_drawdown_pct']:.2f}%

## Strategy Performance
"""
        for name, strategy in self.strategy_engines.items():
            if hasattr(strategy, 'get_performance'):
                perf = strategy.get_performance()
                report += f"\n### {name}\n"
                for k, v in perf.items():
                    report += f"- {k}: {v}\n"
        
        # Save report
        report_path = Path(self.config.report_dir) / f"session_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.md"
        Path(self.config.report_dir).mkdir(parents=True, exist_ok=True)
        report_path.write_text(report)
        print(f"📄 Report saved: {report_path}")


# =============================================================================
# Risk Manager
# =============================================================================

class RiskManager:
    """Portfolio risk management"""
    
    def __init__(self, config: EngineConfig):
        self.config = config
        self.daily_losses = 0.0
        self.consecutive_losses = 0
        self.max_consecutive_losses = 5
    
    def validate_signal(self, signal: Dict, engine: 'TradingEngine') -> bool:
        """Validate signal against risk rules"""
        
        # Check kill switch
        if engine.kill_switch_active:
            return False
        
        # Check position limits
        if len(engine.positions) >= engine.config.max_positions:
            return False
        
        # Check sector exposure
        # (would need sector mapping)
        
        # Check capital
        signal_capital = signal.get("capital_required", 0)
        if signal_capital > engine.capital * engine.config.max_position_pct:
            return False
        
        # Check daily loss limit
        if self.daily_losses <= -engine.config.max_daily_drawdown_pct * engine.config.initial_capital:
            return False
        
        # Check consecutive losses
        if self.consecutive_losses >= self.max_consecutive_losses:
            return False
        
        return True
    
    def check_portfolio_risk(self, engine: 'TradingEngine'):
        """Check portfolio-level risk"""
        equity = engine.capital + sum(p.get("unrealized_pnl", 0) for p in engine.positions.values())
        
        # Update max equity
        if equity > engine.max_equity:
            engine.max_equity = equity
        
        # Check drawdown
        dd = (engine.max_equity - equity) / engine.max_equity if engine.max_equity > 0 else 0
        if dd > engine.config.max_daily_drawdown_pct:
            print(f"⚠️ Portfolio drawdown: {dd*100:.1f}%")
        
        # Check position concentration
        for symbol, pos in engine.positions.items():
            notional = pos.get("quantity", 0) * pos.get("entry_price", 0)
            if notional > engine.capital * engine.config.max_position_pct:
                print(f"⚠️ Position {symbol} exceeds limit: {notional/engine.capital*100:.1f}%")
    
    def record_trade_result(self, pnl: float):
        """Record trade result for risk tracking"""
        if pnl < 0:
            self.daily_losses += abs(pnl)
            self.consecutive_losses += 1
        else:
            self.consecutive_losses = 0


# =============================================================================
# Execution Engine
# =============================================================================

class ExecutionEngine:
    """Order execution engine"""
    
    def __init__(self, config: EngineConfig):
        self.config = config
        self.pending_orders: Dict[str, Dict] = {}
        self.order_history: List[Dict] = []
    
    async def execute(self, signal: Dict, engine: 'TradingEngine') -> Dict:
        """Execute a trading signal"""
        
        symbol = signal.get("symbol")
        side = signal.get("side")  # BUY/SELL
        quantity = signal.get("quantity", 0)
        price = signal.get("price")
        order_type = signal.get("order_type", "MARKET")
        stop_loss = signal.get("stop_loss")
        take_profit = signal.get("take_profit")
        
        # Get current market price
        # In live mode, would fetch from data feed
        market_price = price or self._get_market_price(symbol)
        
        if market_price <= 0:
            return {"success": False, "error": "No market price available"}
        
        # Calculate quantity if not specified
        if quantity <= 0:
            capital_alloc = signal.get("capital_allocation", 0.25)
            quantity = (engine.capital * capital_alloc) / market_price
        
        # Simulate fill (in live mode, would send to exchange)
        fill_price = market_price * (1 + np.random.normal(0, self.config.slippage_bps / 10000))
        fee = fill_price * quantity * self.config.commission_bps / 10000
        
        # Create position
        position = {
            "symbol": symbol,
            "side": "LONG" if side == "BUY" else "SHORT",
            "quantity": quantity,
            "entry_price": fill_price,
            "entry_time": time.time(),
            "stop_loss": stop_loss,
            "take_profit": take_profit,
            "unrealized_pnl": 0.0,
        }
        
        # Deduct fees from capital
        # engine.capital -= fee  # Would be done by engine
        
        return {
            "success": True,
            "symbol": symbol,
            "side": side,
            "quantity": quantity,
            "fill_price": fill_price,
            "fee": fee,
            "pnl": 0,  # Unrealized initially
            "fees": fee,
        }
    
    def _get_market_price(self, symbol: str) -> float:
        """Get current market price (placeholder)"""
        # In live mode, would fetch from data feed
        return 50000.0  # Placeholder


# =============================================================================
# Strategy Implementations
# =============================================================================

class BaseStrategy:
    """Base strategy class"""
    
    def __init__(self, name: str, symbols: List[str], params: Dict, capital_allocation: float):
        self.name = name
        self.symbols = symbols
        self.params = params
        self.capital_allocation = capital_allocation
        self.engine = None  # Set by engine
        self.performance = {
            "trades": 0,
            "wins": 0,
            "losses": 0,
            "total_pnl": 0.0,
            "max_drawdown": 0.0,
        }
    
    async def on_market_data(self, market_data: Any):
        """Handle incoming market data"""
        pass
    
    async def generate_signals(self) -> List[Dict]:
        """Generate trading signals - override in subclass"""
        return []
    
    def get_status(self) -> Dict:
        return {
            "name": self.name,
            "symbols": self.symbols,
            "performance": self.performance,
        }
    
    def get_performance(self) -> Dict:
        return self.performance
    
    def record_trade(self, pnl: float, win: bool):
        self.performance["trades"] += 1
        self.performance["total_pnl"] += pnl
        if win:
            self.performance["wins"] += 1
        else:
            self.performance["losses"] += 1
        
        # Update drawdown
        if self.performance["total_pnl"] < -self.performance["max_drawdown"]:
            self.performance["max_drawdown"] = abs(self.performance["total_pnl"])


class ScalpStrategy(BaseStrategy):
    """High-frequency scalping on liquidation cascades"""
    
    async def generate_signals(self) -> List[Dict]:
        signals = []
        
        for symbol in self.symbols:
            # Check if engine has data for this symbol
            if not self.engine or not self.engine.data_manager:
                continue
            
            # Get latest market data
            # In practice, would query data manager for latest depth, trades, liquidations
            
            # Simplified signal generation
            # Real implementation would use Hawkes cascade detection + OFI
            
            pass
        
        return []


class SwingStrategy(BaseStrategy):
    """Swing trading with Supertrend + MACD"""
    
    async def generate_signals(self) -> List[Dict]:
        signals = []
        # Implementation would use Supertrend + MACD crossover
        return []


class PositionStrategy(BaseStrategy):
    """Position trading with fundamental + technical"""
    
    async def generate_signals(self) -> List[Dict]:
        return []


class CommodityTrendStrategy(BaseStrategy):
    """Commodity trend following"""
    
    async def generate_signals(self) -> List[Dict]:
        return []


class EquityMeanReversionStrategy(BaseStrategy):
    """Equity mean reversion on RSI(2)"""
    
    async def generate_signals(self) -> List[Dict]:
        return []


class ArbitrageStrategy(BaseStrategy):
    """Cross-exchange arbitrage"""
    
    async def generate_signals(self) -> List[Dict]:
        return []


# =============================================================================
# Main Entry Point
# =============================================================================

async def main():
    parser = argparse.ArgumentParser(description="Liquidation Hunter Trading Engine")
    parser.add_argument("--mode", choices=["live", "paper", "backtest", "replay"], default="paper")
    parser.add_argument("--config", type=str, help="Config YAML file")
    parser.add_argument("--capital", type=float, default=2000, help="Initial capital (INR)")
    parser.add_argument("--target", type=float, default=500, help="Monthly profit target (INR)")
    parser.add_argument("--strategies", nargs="+", help="Strategies to run")
    parser.add_argument("--symbols", nargs="+", help="Symbols to trade")
    parser.add_argument("--duration", type=int, help="Duration in minutes (0 = infinite)")
    args = parser.parse_args()
    
    # Load config
    config = EngineConfig(
        mode=EngineMode(args.mode),
        initial_capital=args.capital,
        target_monthly_profit=args.target,
    )
    
    # Load from YAML if provided
    if args.config and Path(args.config).exists():
        with open(args.config) as f:
            yaml_config = yaml.safe_load(f)
            for k, v in yaml_config.items():
                if hasattr(config, k):
                    setattr(config, k, v)
    
    # Override with CLI args
    if args.strategies:
        config.strategies = [{"name": s, "type": s} for s in args.strategies]
    if args.symbols:
        # Would override strategy symbols
        pass
    
    # Create and run engine
    engine = TradingEngine(config)
    await engine.initialize()
    
    if args.duration:
        # Run for specified duration
        async def run_with_timeout():
            task = asyncio.create_task(engine.run())
            await asyncio.sleep(args.duration * 60)
            engine.running = False
            await task
        
        await run_with_timeout()
    else:
        # Run indefinitely
        await engine.run()


if __name__ == "__main__":
    # Load environment variables
    from dotenv import load_dotenv
    load_dotenv()
    
    asyncio.run(main())