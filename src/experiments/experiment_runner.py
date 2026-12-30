"""
Comprehensive Experiment Runner for Trading Strategy Validation.

Runs experiments across multiple universes with:
- ₹2000 initial capital
- ₹100-200 profit target in 30 days
- 10,000+ trades per experiment
- Dataset generation for terminal training
- Statistical analysis and benchmarking
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import random
import sys
import time
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from loguru import logger

from src.analytics.black_scholes import BlackScholesModel, OptionType
from src.analytics.monte_carlo import (
    MonteCarloEngine, SimulationConfig, GBMPathGenerator,
    estimate_var_monte_carlo, estimate_cvar_monte_carlo
)
from src.analytics.statistics import (
    StatisticalAnalyzer, DistributionFitter, RegimeDetector,
    compute_rolling_stats, jarque_bera_test, ljung_box_test,
    adf_test, hurst_exponent, half_life_mean_reversion,
    expected_shortfall, tail_ratio, gain_to_pain_ratio,
    omega_ratio, ulcer_index, martin_ratio, summarize_returns
)
from src.clock import ReplayClock
from src.config import Settings, get_settings
from src.execution.paper_broker import PaperBroker
from src.feeds.replay import ReplayFeed
from src.main import LiquidationHunter, create_broker
from src.signals.hawkes import DualHawkesTracker, HawkesParams
from src.signals.ofi import OFICalculator, OFIConfig
from src.strategy.probability import (
    SignalEngine, SignalDirection, TradeSignal, ModelParams, ProbabilityModel
)
from src.experiments.universe_manager import (
    UniverseManager, MarketSegment, get_nifty50_universe,
    get_midcap_universe, get_smallcap_universe, get_mcx_universe,
    get_crypto_universe, get_symbol_metadata, get_lot_size, get_sector
)


# ============================================================================
# Experiment Configuration
# ============================================================================

@dataclass
class ExperimentConfig:
    """Configuration for a single experiment run."""
    name: str
    universe_segment: MarketSegment
    symbols: list[str]
    initial_capital: float = 2000.0  # ₹2000
    target_profit_min: float = 100.0  # ₹100 minimum
    target_profit_max: float = 200.0  # ₹200 maximum
    target_days: int = 30
    min_trades: int = 1000  # Reduced for testing
    max_trades: int = 50000
    
    # Strategy parameters - more sensitive for synthetic data
    hawkes_mu: float = 0.0005  # Lower baseline for more sensitivity
    hawkes_alpha: float = 0.002  # Higher self-excitation
    hawkes_beta: float = 0.05  # Slower decay
    cascade_threshold: float = 1.2  # Lower threshold for cascade detection
    ofi_threshold: float = 0.05  # Lower OFI threshold
    min_edge: float = 0.005  # Lower edge requirement
    fee_buffer: float = 0.0003
    max_position_pct: float = 0.15  # 15% of capital per trade
    max_hold_seconds: int = 600  # 10 minutes max hold
    signal_cooldown: int = 15  # 15 second cooldown
    max_open_positions: int = 5  # More concurrent positions
    max_daily_drawdown: float = 0.05  # 5% daily drawdown limit
    
    # Execution
    execution_mode: str = "paper"
    taker_fee_rate: float = 0.0003  # 0.03% typical for Indian equities
    slippage_bps: float = 2.0  # 2 bps slippage
    
    # Output
    output_dir: str = "experiments/results"
    save_dataset: bool = True
    save_trades: bool = True
    save_signals: bool = True
    save_equity_curve: bool = True


@dataclass
class ExperimentResult:
    """Results from an experiment run."""
    config: ExperimentConfig
    start_time: datetime
    end_time: datetime
    duration_seconds: float
    
    # Performance
    initial_capital: float
    final_capital: float
    total_return: float
    total_return_pct: float
    target_achieved: bool
    
    # Trade statistics
    total_trades: int
    winning_trades: int
    losing_trades: int
    win_rate: float
    avg_win: float
    avg_loss: float
    profit_factor: float
    expectancy: float
    max_drawdown: float
    max_drawdown_pct: float
    sharpe_ratio: float
    sortino_ratio: float
    calmar_ratio: float
    
    # Trade analysis
    total_fees: float
    total_slippage: float
    avg_hold_time_seconds: float
    trades_per_day: float
    
    # Signal analysis
    total_signals: int
    actionable_signals: int
    signal_execution_rate: float
    
    # Risk metrics
    var_95: float
    cvar_95: float
    var_99: float
    cvar_99: float
    
    # Per-symbol breakdown
    symbol_performance: dict[str, dict] = field(default_factory=dict)
    
    # Dataset paths
    trades_file: str = ""
    signals_file: str = ""
    equity_file: str = ""
    dataset_file: str = ""
    
    # Errors
    error: str | None = None


# ============================================================================
# Synthetic Data Generator for Indian Markets
# ============================================================================

class IndianMarketDataGenerator:
    """Generates realistic synthetic market data for Indian equities and commodities."""
    
    def __init__(self, seed: int = 42):
        self.seed = seed
        np.random.seed(seed)
        random.seed(seed)
    
    def generate_equity_data(
        self,
        symbols: list[str],
        days: int = 30,
        freq: str = "1min",
        start_price_range: tuple = (100, 3000),
        volatility_range: tuple = (0.015, 0.040),
        trend_bias: float = 0.0001,
    ) -> list[dict]:
        """Generate realistic equity market data with liquidations."""
        events = []
        
        # Market regime (shared across symbols for consistent timeline)
        regime = "normal"
        regime_end = 0
        
        # Use single base timestamp for ALL symbols to ensure monotonic timeline
        base_timestamp_ns = int((time.time() - days * 24 * 3600) * 1e9)
        minutes_per_day = 375  # 9:15 to 15:30
        total_minutes = days * minutes_per_day
        
        # Pre-generate regime schedule for all minutes - more cascades for testing
        regimes = []
        for i in range(total_minutes):
            if i >= regime_end:
                regime = np.random.choice(
                    ["normal", "high_vol", "trending_up", "trending_down", "cascade"],
                    p=[0.55, 0.10, 0.05, 0.05, 0.25]  # 25% cascade regime
                )
                regime_duration = np.random.randint(30, 180)  # 30min to 3hrs
                regime_end = i + regime_duration
            regimes.append(regime)
        
        # Track cascade minutes for OFI correlation (shared)
        cascade_minutes = set()
        cascade_direction = {}
        
        # Generate price paths for each symbol
        symbol_data = {}
        for symbol in symbols:
            metadata = get_symbol_metadata(symbol)
            base_price = random.uniform(*start_price_range)
            daily_vol = random.uniform(*volatility_range)
            lot_size = metadata.get("lot_size", 1)
            
            prices = [base_price]
            for i in range(total_minutes):
                dt = 1/390  # 1 minute in trading day fraction
                
                r = regimes[i]
                # Base drift
                if r == "trending_up":
                    drift = trend_bias * 5
                elif r == "trending_down":
                    drift = -trend_bias * 5
                else:
                    drift = trend_bias
                
                # Volatility
                if r == "high_vol":
                    vol = daily_vol * 2.5
                elif r == "cascade":
                    vol = daily_vol * 4.0
                else:
                    vol = daily_vol
                
                # GBM step
                shock = np.random.normal(0, vol * np.sqrt(dt))
                new_price = prices[-1] * np.exp((drift - 0.5 * vol**2) * dt + shock)
                prices.append(max(new_price, 1.0))
                
                # Generate liquidation cascade events
                if r == "cascade" and np.random.random() < 0.8:
                    self._generate_cascade_events(
                        events, symbol, i, prices[-1], lot_size, base_timestamp_ns
                    )
                    # Mark this minute and next few minutes as cascade period
                    for m in range(i, min(i + 5, total_minutes)):  # 5 min cascade effect
                        cascade_minutes.add(m)
                        # Direction: long liquidations = DOWN (sell pressure)
                        cascade_direction[m] = "DOWN" if np.random.random() < 0.6 else "UP"
            
            symbol_data[symbol] = {
                "prices": prices,
                "lot_size": lot_size,
                "metadata": metadata,
            }
        
        # Generate depth and trade events for each minute (all symbols per minute)
        for minute_idx in range(total_minutes):
            timestamp = base_timestamp_ns + minute_idx * 60 * 1e9  # nanoseconds
            ts_exchange = int(timestamp / 1e6)
            
            for symbol in symbols:
                price = symbol_data[symbol]["prices"][minute_idx]
                lot_size = symbol_data[symbol]["lot_size"]
                
                # Depth event
                spread_bps = np.random.uniform(2, 10)
                spread = price * spread_bps / 10000
                bid = price - spread/2
                ask = price + spread/2
                
                # Create OFI imbalance during cascade minutes
                if minute_idx in cascade_minutes:
                    direction = cascade_direction.get(minute_idx, "DOWN")
                    if direction == "DOWN":
                        bid_vol_mult = 0.3
                        ask_vol_mult = 2.0
                    else:
                        bid_vol_mult = 2.0
                        ask_vol_mult = 0.3
                else:
                    bid_vol_mult = 1.0
                    ask_vol_mult = 1.0
                
                depth_event = {
                    "type": "depth",
                    "symbol": symbol,
                    "bids": [[bid - j * spread * 0.5, int(random.randint(100, 5000) * lot_size * bid_vol_mult)] for j in range(10)],
                    "asks": [[ask + j * spread * 0.5, int(random.randint(100, 5000) * lot_size * ask_vol_mult)] for j in range(10)],
                    "timestamp_exchange": ts_exchange,
                    "timestamp_local": int(timestamp),
                }
                events.append(depth_event)
                
                # Trade events (multiple per minute)
                n_trades = np.random.poisson(5)
                for _ in range(n_trades):
                    trade_price = price * (1 + np.random.normal(0, 0.0001))
                    trade_qty = random.randint(1, 50) * lot_size
                    is_buyer_maker = np.random.random() < 0.5
                    
                    trade_event = {
                        "type": "trade",
                        "symbol": symbol,
                        "price": trade_price,
                        "quantity": trade_qty,
                        "is_buyer_maker": is_buyer_maker,
                        "timestamp_exchange": ts_exchange,
                        "timestamp_local": int(timestamp + random.randint(0, 60_000_000_000)),
                    }
                    events.append(trade_event)
        
        return events
    
    def _generate_cascade_events(
        self, events: list, symbol: str, minute_idx: int, price: float, lot_size: int,
        base_timestamp_ns: int = 0
    ):
        """Generate liquidation cascade events."""
        n_liquidations = np.random.randint(5, 30)
        base_ts = base_timestamp_ns + minute_idx * 60 * 1e9
        
        for i in range(n_liquidations):
            # Direction biased by cascade type
            is_long_liq = np.random.random() < 0.6  # 60% long liquidations in cascade
            
            liq_event = {
                "type": "liquidation",
                "symbol": symbol,
                "side": "BUY" if is_long_liq else "SELL",  # BUY = long liquidated (sell pressure), SELL = short liquidated (buy pressure)
                "quantity": random.randint(10, 500) * lot_size,
                "price": price * (1 + np.random.normal(0, 0.002)),
                "timestamp_exchange": int(base_ts / 1e6 + i * 1000),  # ms apart
                "timestamp_local": int(base_ts + i * 1_000_000_000),  # 1s apart locally
            }
            events.append(liq_event)
    
    def generate_mcx_data(
        self,
        commodities: list[str],
        days: int = 30,
        freq: str = "1min",
    ) -> list[dict]:
        """Generate MCX commodity futures data with liquidation cascades."""
        events = []
        
        # Use single base timestamp for ALL commodities
        base_timestamp_ns = int((time.time() - days * 24 * 3600) * 1e9)
        minutes_per_day = 1440
        total_minutes = days * minutes_per_day
        
        # Pre-generate regime schedule for all minutes
        regime = "normal"
        regime_end = 0
        regimes = []
        for i in range(total_minutes):
            if i >= regime_end:
                regime = np.random.choice(
                    ["normal", "high_vol", "trending_up", "trending_down", "cascade"],
                    p=[0.55, 0.10, 0.05, 0.05, 0.25]  # 25% cascade regime
                )
                regime_duration = np.random.randint(30, 180)
                regime_end = i + regime_duration
            regimes.append(regime)
        
        # Track cascade minutes for OFI correlation
        cascade_minutes = set()
        cascade_direction = {}
        
        # Pre-generate price paths for each commodity
        commodity_data = {}
        for commodity in commodities:
            # Commodity-specific parameters
            if commodity in ["GOLD", "GOLDM"]:
                base_price = random.uniform(55000, 65000)
                daily_vol = random.uniform(0.008, 0.015)
            elif commodity in ["SILVER", "SILVERM"]:
                base_price = random.uniform(70000, 85000)
                daily_vol = random.uniform(0.012, 0.020)
            elif commodity in ["CRUDEOIL", "CRUDEOILM"]:
                base_price = random.uniform(5500, 7500)
                daily_vol = random.uniform(0.020, 0.035)
            elif commodity in ["NATURALGAS", "NATGASM"]:
                base_price = random.uniform(200, 400)
                daily_vol = random.uniform(0.030, 0.050)
            elif commodity in ["COPPER", "COPPERM"]:
                base_price = random.uniform(700, 900)
                daily_vol = random.uniform(0.015, 0.025)
            else:
                base_price = random.uniform(200, 500)
                daily_vol = random.uniform(0.015, 0.025)
            
            prices = [base_price]
            for i in range(total_minutes):
                dt = 1/1440
                r = regimes[i]
                if r == "trending_up":
                    drift = 0.0005
                elif r == "trending_down":
                    drift = -0.0005
                else:
                    drift = 0.00005
                
                if r == "high_vol":
                    vol = daily_vol * 2.5
                elif r == "cascade":
                    vol = daily_vol * 4.0
                else:
                    vol = daily_vol
                
                # Ensure positive volatility
                vol_mult = max(0.1, 1 + np.random.normal(0, 0.2))
                vol = vol * vol_mult
                
                shock = np.random.normal(0, vol * np.sqrt(dt))
                new_price = prices[-1] * np.exp((drift - 0.5 * vol**2) * dt + shock)
                prices.append(max(new_price, 1.0))
                
                # Generate liquidation cascade events
                if r == "cascade" and np.random.random() < 0.8:
                    # Generate liquidations for this commodity
                    n_liquidations = np.random.randint(5, 30)
                    base_ts = base_timestamp_ns + i * 60 * 1e9
                    current_price = prices[-1]
                    for liq_idx in range(n_liquidations):
                        is_long_liq = np.random.random() < 0.6
                        liq_event = {
                            "type": "liquidation",
                            "symbol": commodity,
                            "side": "BUY" if is_long_liq else "SELL",
                            "quantity": random.randint(10, 500),
                            "price": current_price * (1 + np.random.normal(0, 0.002)),
                            "timestamp_exchange": int(base_ts / 1e6 + liq_idx * 1000),
                            "timestamp_local": int(base_ts + liq_idx * 1_000_000_000),
                        }
                        events.append(liq_event)
                    for m in range(i, min(i + 5, total_minutes)):
                        cascade_minutes.add(m)
                        cascade_direction[m] = "DOWN" if np.random.random() < 0.6 else "UP"
            
            commodity_data[commodity] = {"prices": prices}
        
        # Generate events minute by minute (all commodities per minute)
        for minute_idx in range(total_minutes):
            timestamp = base_timestamp_ns + minute_idx * 60 * 1e9
            ts_exchange = int(timestamp / 1e6)
            
            for commodity in commodities:
                price = commodity_data[commodity]["prices"][minute_idx]
                
                spread = price * 0.0001
                bid = price - spread/2
                ask = price + spread/2
                
                # Create OFI imbalance during cascade minutes
                if minute_idx in cascade_minutes:
                    direction = cascade_direction.get(minute_idx, "DOWN")
                    if direction == "DOWN":
                        bid_vol_mult = 0.3
                        ask_vol_mult = 2.0
                    else:
                        bid_vol_mult = 2.0
                        ask_vol_mult = 0.3
                else:
                    bid_vol_mult = 1.0
                    ask_vol_mult = 1.0
                
                depth_event = {
                    "type": "depth",
                    "symbol": commodity,
                    "bids": [[bid - j * spread * 0.5, random.randint(10, 200) * bid_vol_mult] for j in range(5)],
                    "asks": [[ask + j * spread * 0.5, random.randint(10, 200) * ask_vol_mult] for j in range(5)],
                    "timestamp_exchange": ts_exchange,
                    "timestamp_local": int(timestamp),
                }
                events.append(depth_event)
                
                n_trades = np.random.poisson(3)
                for _ in range(n_trades):
                    trade_price = price * (1 + np.random.normal(0, 0.00005))
                    trade_qty = random.randint(1, 20)
                    is_buyer_maker = np.random.random() < 0.5
                    
                    trade_event = {
                        "type": "trade",
                        "symbol": commodity,
                        "price": trade_price,
                        "quantity": trade_qty,
                        "is_buyer_maker": is_buyer_maker,
                        "timestamp_exchange": ts_exchange,
                        "timestamp_local": int(timestamp + random.randint(0, 60_000_000_000)),
                    }
                    events.append(trade_event)
        
        return events
    
    def generate_crypto_data(
        self,
        symbols: list[str],
        days: int = 30,
        freq: str = "1min",
    ) -> list[dict]:
        """Generate crypto futures data (24/7) with liquidation cascades."""
        events = []
        
        # Use single base timestamp for ALL symbols
        base_timestamp_ns = int((time.time() - days * 24 * 3600) * 1e9)
        minutes_per_day = 1440
        total_minutes = days * minutes_per_day
        
        # Pre-generate regime schedule for all minutes
        regime = "normal"
        regime_end = 0
        regimes = []
        for i in range(total_minutes):
            if i >= regime_end:
                regime = np.random.choice(
                    ["normal", "high_vol", "trending_up", "trending_down", "cascade"],
                    p=[0.50, 0.10, 0.05, 0.05, 0.30]  # 30% cascade for crypto (more volatile)
                )
                regime_duration = np.random.randint(30, 180)
                regime_end = i + regime_duration
            regimes.append(regime)
        
        # Track cascade minutes for OFI correlation
        cascade_minutes = set()
        cascade_direction = {}
        
        # Pre-generate price paths for each symbol
        symbol_data = {}
        for symbol in symbols:
            if "BTC" in symbol:
                base_price = random.uniform(40000, 70000)
                daily_vol = random.uniform(0.03, 0.06)
            elif "ETH" in symbol:
                base_price = random.uniform(2000, 4000)
                daily_vol = random.uniform(0.04, 0.07)
            else:
                base_price = random.uniform(10, 200)
                daily_vol = random.uniform(0.05, 0.10)
            
            prices = [base_price]
            for i in range(total_minutes):
                dt = 1/1440
                r = regimes[i]
                if r == "trending_up":
                    drift = 0.001
                elif r == "trending_down":
                    drift = -0.001
                else:
                    drift = 0.0001
                
                if r == "high_vol":
                    vol = daily_vol * 2.5
                elif r == "cascade":
                    vol = daily_vol * 4.0
                else:
                    vol = daily_vol
                
                # Ensure positive volatility
                vol_mult = max(0.1, 1 + np.random.normal(0, 0.3))
                vol = vol * vol_mult
                
                shock = np.random.normal(0, vol * np.sqrt(dt))
                new_price = prices[-1] * np.exp((drift - 0.5 * vol**2) * dt + shock)
                prices.append(max(new_price, 0.01))
                
                # Generate liquidation cascade events
                if r == "cascade" and np.random.random() < 0.8:
                    n_liquidations = np.random.randint(10, 50)  # More liquidations for crypto
                    base_ts = base_timestamp_ns + i * 60 * 1e9
                    current_price = prices[-1]
                    for liq_idx in range(n_liquidations):
                        is_long_liq = np.random.random() < 0.6
                        liq_event = {
                            "type": "liquidation",
                            "symbol": symbol,
                            "side": "BUY" if is_long_liq else "SELL",
                            "quantity": random.uniform(0.1, 10.0),
                            "price": current_price * (1 + np.random.normal(0, 0.005)),
                            "timestamp_exchange": int(base_ts / 1e6 + liq_idx * 1000),
                            "timestamp_local": int(base_ts + liq_idx * 1_000_000_000),
                        }
                        events.append(liq_event)
                    for m in range(i, min(i + 5, total_minutes)):
                        cascade_minutes.add(m)
                        cascade_direction[m] = "DOWN" if np.random.random() < 0.6 else "UP"
            
            symbol_data[symbol] = {"prices": prices}
        
        # Generate events minute by minute (all symbols per minute)
        for minute_idx in range(total_minutes):
            timestamp = base_timestamp_ns + minute_idx * 60 * 1e9
            ts_exchange = int(timestamp / 1e6)
            
            for symbol in symbols:
                price = symbol_data[symbol]["prices"][minute_idx]
                
                spread = price * 0.0005
                bid = price - spread/2
                ask = price + spread/2
                
                # Create OFI imbalance during cascade minutes
                if minute_idx in cascade_minutes:
                    direction = cascade_direction.get(minute_idx, "DOWN")
                    if direction == "DOWN":
                        bid_vol_mult = 0.3
                        ask_vol_mult = 2.0
                    else:
                        bid_vol_mult = 2.0
                        ask_vol_mult = 0.3
                else:
                    bid_vol_mult = 1.0
                    ask_vol_mult = 1.0
                
                depth_event = {
                    "type": "depth",
                    "symbol": symbol,
                    "bids": [[bid - j * spread * 0.5, random.uniform(0.1, 10.0) * bid_vol_mult] for j in range(10)],
                    "asks": [[ask + j * spread * 0.5, random.uniform(0.1, 10.0) * ask_vol_mult] for j in range(10)],
                    "timestamp_exchange": ts_exchange,
                    "timestamp_local": int(timestamp),
                }
                events.append(depth_event)
                
                n_trades = np.random.poisson(10)
                for _ in range(n_trades):
                    trade_price = price * (1 + np.random.normal(0, 0.0002))
                    trade_qty = random.uniform(0.01, 5.0)
                    is_buyer_maker = np.random.random() < 0.5
                    
                    trade_event = {
                        "type": "trade",
                        "symbol": symbol,
                        "price": trade_price,
                        "quantity": trade_qty,
                        "is_buyer_maker": is_buyer_maker,
                        "timestamp_exchange": ts_exchange,
                        "timestamp_local": int(timestamp + random.randint(0, 60_000_000_000)),
                    }
                    events.append(trade_event)
        
        return events
    
    def save_to_jsonl(self, events: list[dict], filepath: Path):
        """Save events to JSONL file."""
        filepath.parent.mkdir(parents=True, exist_ok=True)
        with open(filepath, 'w') as f:
            for event in events:
                f.write(json.dumps(event) + '\n')
        logger.info(f"Saved {len(events)} events to {filepath}")


# ============================================================================
# Experiment Runner
# ============================================================================

class ExperimentRunner:
    """Runs comprehensive trading experiments."""
    
    def __init__(self, config: ExperimentConfig):
        self.config = config
        self.universe_manager = UniverseManager()
        self.data_generator = IndianMarketDataGenerator(seed=42)
        
        # Results storage
        self.trades = []
        self.signals = []
        self.equity_curve = []
        self.daily_pnl = []
        
        # Setup output directory
        self.output_dir = Path(config.output_dir) / config.name
        self.output_dir.mkdir(parents=True, exist_ok=True)
        
        # Configure logging
        logger.remove()
        logger.add(sys.stdout, level="INFO", format="<green>{time:HH:mm:ss}</green> | <level>{level: <8}</level> | {message}")
        logger.add(self.output_dir / "experiment.log", level="DEBUG", rotation="10 MB")
    
    async def run(self) -> ExperimentResult:
        """Run the complete experiment."""
        start_time = datetime.now()
        logger.info(f"Starting experiment: {self.config.name}")
        logger.info(f"Universe: {self.config.universe_segment.value} ({len(self.config.symbols)} symbols)")
        logger.info(f"Capital: ₹{self.config.initial_capital:,.2f}")
        logger.info(f"Target: ₹{self.config.target_profit_min}-{self.config.target_profit_max} in {self.config.target_days} days")
        logger.info(f"Min trades: {self.config.min_trades:,}")
        
        try:
            # Generate or load data
            replay_file = await self._prepare_data()
            
            # Run backtest
            await self._run_backtest(replay_file)
            
            # Analyze results
            result = self._analyze_results(start_time)
            
            # Save outputs
            if self.config.save_dataset:
                self._save_dataset(result)
            
            logger.success(f"Experiment completed: {result.total_return_pct:.2f}% return, "
                          f"{result.total_trades} trades, target={'ACHIEVED' if result.target_achieved else 'MISSED'}")
            
            return result
            
        except Exception as e:
            logger.exception(f"Experiment failed: {e}")
            end_time = datetime.now()
            return ExperimentResult(
                config=self.config,
                start_time=start_time,
                end_time=end_time,
                duration_seconds=(end_time - start_time).total_seconds(),
                initial_capital=self.config.initial_capital,
                final_capital=self.config.initial_capital,
                total_return=0,
                total_return_pct=0,
                target_achieved=False,
                total_trades=0,
                winning_trades=0,
                losing_trades=0,
                win_rate=0,
                avg_win=0,
                avg_loss=0,
                profit_factor=0,
                expectancy=0,
                max_drawdown=0,
                max_drawdown_pct=0,
                sharpe_ratio=0,
                sortino_ratio=0,
                calmar_ratio=0,
                total_fees=0,
                total_slippage=0,
                avg_hold_time_seconds=0,
                trades_per_day=0,
                total_signals=0,
                actionable_signals=0,
                signal_execution_rate=0,
                var_95=0,
                cvar_95=0,
                var_99=0,
                cvar_99=0,
                error=str(e),
            )
    
    async def _prepare_data(self) -> Path:
        """Generate or load replay data."""
        replay_file = self.output_dir / "replay_data.jsonl"
        
        if replay_file.exists():
            logger.info(f"Using existing replay data: {replay_file}")
            return replay_file
        
        logger.info("Generating synthetic market data...")
        
        # Generate data based on universe
        if self.config.universe_segment in [MarketSegment.NIFTY50, MarketSegment.MIDCAP, MarketSegment.SMALLCAP]:
            events = self.data_generator.generate_equity_data(
                self.config.symbols,
                days=self.config.target_days,
                freq="1min",
            )
        elif self.config.universe_segment == MarketSegment.MCX_COMMODITIES:
            events = self.data_generator.generate_mcx_data(
                self.config.symbols,
                days=self.config.target_days,
                freq="1min",
            )
        elif self.config.universe_segment == MarketSegment.CRYPTO_FUTURES:
            events = self.data_generator.generate_crypto_data(
                self.config.symbols,
                days=self.config.target_days,
                freq="1min",
            )
        else:
            events = self.data_generator.generate_equity_data(
                self.config.symbols,
                days=self.config.target_days,
                freq="1min",
            )
        
        # Sort by timestamp
        events.sort(key=lambda x: x.get("timestamp_local", 0))
        
        # Save
        self.data_generator.save_to_jsonl(events, replay_file)
        
        return replay_file
    
    async def _run_backtest(self, replay_file: Path):
        """Run backtest using the existing multi-strategy framework."""
        # Create settings for this experiment
        settings = Settings(
            execution_mode="paper",
            symbols=",".join(self.config.symbols),
            hawkes_mu=self.config.hawkes_mu,
            hawkes_alpha=self.config.hawkes_alpha,
            hawkes_beta=self.config.hawkes_beta,
            cascade_threshold=self.config.cascade_threshold,
            ofi_threshold=self.config.ofi_threshold,
            min_edge=self.config.min_edge,
            fee_buffer=self.config.fee_buffer,
            max_position_usdt=self.config.initial_capital * self.config.max_position_pct,
            risk_per_trade_pct=min(self.config.max_position_pct * 100, 9.99),
            max_hold_seconds=self.config.max_hold_seconds,
            max_daily_drawdown=self.config.max_daily_drawdown,
            signal_cooldown_seconds=self.config.signal_cooldown,
            max_open_positions=self.config.max_open_positions,
            initial_equity=self.config.initial_capital,
            taker_fee_rate=self.config.taker_fee_rate,
            slippage_model="fixed_bps",
            database_path=str(self.output_dir / "trades.db"),
            log_level="INFO",
            replay_file=str(replay_file),
            replay_speed=1000.0,  # Fast replay for backtesting
            binance_api_key="test_key",
            binance_api_secret="test_secret",
        )
        
        # Create clock and broker
        clock = ReplayClock()
        clock.set_speed(settings.replay_speed)
        
        broker = PaperBroker(settings=settings, clock=clock)
        
        # Create system
        system = LiquidationHunter(settings, broker=broker, clock=clock)
        
        # Create replay feed
        replay_feed = ReplayFeed(
            str(replay_file),
            clock=clock,
            speed_factor=settings.replay_speed,
        )
        system.set_replay_feed(replay_feed)
        
        # Start broker if it has async initialization
        if hasattr(broker, 'start'):
            await broker.start()
        
        # Run replay with debug
        print("DEBUG: Starting replay...")
        print(f"DEBUG: system.replay_feed = {system.replay_feed}")
        print(f"DEBUG: system._process_replay = {system._process_replay}")
        await system._process_replay()
        print("DEBUG: Replay completed")
        
        # Debug: Check signal engine state
        print(f"DEBUG: Signal engine last signal times: {system.signal_engine._last_signal_time}")
        print(f"DEBUG: Signal engine kill switch: {system.signal_engine.is_kill_switch_active()}")
        print(f"DEBUG: Open positions count: {system.signal_engine.get_open_position_count()}")
        
        # Final updates
        broker.update_positions()
        broker.log_equity()
        
        # Collect results from database
        await self._collect_results(broker)
        
        # Cleanup
        if hasattr(broker, 'stop'):
            await broker.stop()
    
    async def _collect_results(self, broker: PaperBroker):
        """Collect results from broker database."""
        import sqlite3
        
        db_path = self.output_dir / "trades.db"
        if not db_path.exists():
            logger.warning("Database not found")
            return
        
        conn = sqlite3.connect(db_path)
        conn.row_factory = sqlite3.Row
        
        try:
            # Trades (fills)
            trades = conn.execute("SELECT * FROM fills ORDER BY timestamp_ns").fetchall()
            self.trades = [dict(t) for t in trades]
            
            # Signals
            signals = conn.execute("SELECT * FROM signals ORDER BY timestamp_ns").fetchall()
            self.signals = [dict(s) for s in signals]
            
            # Equity curve
            equity = conn.execute("SELECT * FROM equity_curve ORDER BY timestamp_ns").fetchall()
            self.equity_curve = [dict(e) for e in equity]
            
            # Positions
            positions = conn.execute("SELECT * FROM positions ORDER BY entry_time_ns").fetchall()
            self.positions = [dict(p) for p in positions]
            
        finally:
            conn.close()
        
        logger.info(f"Collected {len(self.trades)} trades, {len(self.signals)} signals, "
                   f"{len(self.equity_curve)} equity points")
    
    def _analyze_results(self, start_time: datetime) -> ExperimentResult:
        """Analyze experiment results."""
        end_time = datetime.now()
        duration = (end_time - start_time).total_seconds()
        
        if not self.equity_curve:
            logger.warning("No equity curve data")
            return self._empty_result(start_time, end_time, duration)
        
        # Basic metrics
        initial_capital = self.config.initial_capital
        final_capital = self.equity_curve[-1]["equity"] if self.equity_curve else initial_capital
        total_return = final_capital - initial_capital
        total_return_pct = (total_return / initial_capital) * 100
        target_achieved = self.config.target_profit_min <= total_return <= self.config.target_profit_max
        
        # Trade analysis
        closed_positions = [p for p in getattr(self, 'positions', []) if p.get("is_open") == 0]
        if not closed_positions and self.trades:
            # Infer from fills
            closed_positions = self._infer_positions_from_fills()
        
        if closed_positions:
            pnls = [p["realized_pnl"] for p in closed_positions if p.get("realized_pnl") is not None]
            wins = [p for p in pnls if p > 0]
            losses = [p for p in pnls if p <= 0]
            
            total_trades = len(pnls)
            winning_trades = len(wins)
            losing_trades = len(losses)
            win_rate = winning_trades / total_trades if total_trades > 0 else 0
            avg_win = np.mean(wins) if wins else 0
            avg_loss = np.mean(losses) if losses else 0
            profit_factor = abs(sum(wins) / sum(losses)) if losses and sum(losses) != 0 else float('inf')
            expectancy = np.mean(pnls) if pnls else 0
            
            # Hold times
            hold_times = []
            for p in closed_positions:
                if p.get("entry_time_ns") and p.get("exit_time_ns"):
                    hold = (p["exit_time_ns"] - p["entry_time_ns"]) / 1e9
                    hold_times.append(hold)
            avg_hold_time = np.mean(hold_times) if hold_times else 0
        else:
            total_trades = 0
            winning_trades = 0
            losing_trades = 0
            win_rate = 0
            avg_win = 0
            avg_loss = 0
            profit_factor = 0
            expectancy = 0
            avg_hold_time = 0
        
        # Drawdown
        equity_values = [e["equity"] for e in self.equity_curve]
        peak = np.maximum.accumulate(equity_values)
        drawdown = (equity_values - peak) / peak
        max_drawdown = np.min(drawdown) * initial_capital
        max_drawdown_pct = np.min(drawdown) * 100
        
        # Returns for Sharpe
        returns = np.diff(equity_values) / equity_values[:-1]
        if len(returns) > 1 and np.std(returns) > 0:
            sharpe = np.mean(returns) / np.std(returns) * np.sqrt(252 * 390)  # Annualized for minute data
        else:
            sharpe = 0
        
        # Sortino
        downside_returns = returns[returns < 0]
        if len(downside_returns) > 1:
            sortino = np.mean(returns) / np.std(downside_returns) * np.sqrt(252 * 390)
        else:
            sortino = sharpe
        
        # Calmar
        calmar = (total_return_pct / 100) / abs(max_drawdown_pct / 100) if max_drawdown_pct != 0 else 0
        
        # Fees and slippage
        total_fees = sum(t.get("fee", 0) for t in self.trades)
        total_slippage = sum(t.get("slippage", 0) for t in self.trades)
        
        # Signal analysis
        total_signals = len(self.signals)
        actionable_signals = len([s for s in self.signals if s.get("direction") != "NONE"])
        signal_execution_rate = actionable_signals / total_signals if total_signals > 0 else 0
        
        # VaR/CVaR
        if len(returns) > 10:
            var_95 = -np.percentile(returns, 5) * final_capital
            cvar_95 = -np.mean(returns[returns <= np.percentile(returns, 5)]) * final_capital
            var_99 = -np.percentile(returns, 1) * final_capital
            cvar_99 = -np.mean(returns[returns <= np.percentile(returns, 1)]) * final_capital
        else:
            var_95 = cvar_95 = var_99 = cvar_99 = 0
        
        # Symbol performance
        symbol_performance = self._analyze_symbol_performance()
        
        # Trades per day
        trades_per_day = total_trades / self.config.target_days if self.config.target_days > 0 else 0
        
        return ExperimentResult(
            config=self.config,
            start_time=start_time,
            end_time=end_time,
            duration_seconds=duration,
            initial_capital=initial_capital,
            final_capital=final_capital,
            total_return=total_return,
            total_return_pct=total_return_pct,
            target_achieved=target_achieved,
            total_trades=total_trades,
            winning_trades=winning_trades,
            losing_trades=losing_trades,
            win_rate=win_rate,
            avg_win=avg_win,
            avg_loss=avg_loss,
            profit_factor=profit_factor,
            expectancy=expectancy,
            max_drawdown=max_drawdown,
            max_drawdown_pct=max_drawdown_pct,
            sharpe_ratio=sharpe,
            sortino_ratio=sortino,
            calmar_ratio=calmar,
            total_fees=total_fees,
            total_slippage=total_slippage,
            avg_hold_time_seconds=avg_hold_time,
            trades_per_day=trades_per_day,
            total_signals=total_signals,
            actionable_signals=actionable_signals,
            signal_execution_rate=signal_execution_rate,
            var_95=var_95,
            cvar_95=cvar_95,
            var_99=var_99,
            cvar_99=cvar_99,
            symbol_performance=symbol_performance,
            trades_file=str(self.output_dir / "trades.csv"),
            signals_file=str(self.output_dir / "signals.csv"),
            equity_file=str(self.output_dir / "equity.csv"),
            dataset_file=str(self.output_dir / "dataset.jsonl"),
        )
    
    def _infer_positions_from_fills(self) -> list[dict]:
        """Infer positions from fill data."""
        # Group fills by symbol and side to reconstruct positions
        positions = []
        # Simplified - would need proper position reconstruction
        return positions
    
    def _analyze_symbol_performance(self) -> dict:
        """Analyze performance per symbol."""
        perf = {}
        for symbol in self.config.symbols:
            symbol_trades = [t for t in self.trades if t.get("symbol") == symbol]
            symbol_pnls = [t.get("realized_pnl", 0) for t in symbol_trades if "realized_pnl" in t]
            if symbol_pnls:
                perf[symbol] = {
                    "trades": len(symbol_pnls),
                    "total_pnl": sum(symbol_pnls),
                    "win_rate": len([p for p in symbol_pnls if p > 0]) / len(symbol_pnls),
                    "avg_pnl": np.mean(symbol_pnls),
                }
        return perf
    
    def _empty_result(self, start_time: datetime, end_time: datetime, duration: float) -> ExperimentResult:
        return ExperimentResult(
            config=self.config,
            start_time=start_time,
            end_time=end_time,
            duration_seconds=duration,
            initial_capital=self.config.initial_capital,
            final_capital=self.config.initial_capital,
            total_return=0,
            total_return_pct=0,
            target_achieved=False,
            total_trades=0,
            winning_trades=0,
            losing_trades=0,
            win_rate=0,
            avg_win=0,
            avg_loss=0,
            profit_factor=0,
            expectancy=0,
            max_drawdown=0,
            max_drawdown_pct=0,
            sharpe_ratio=0,
            sortino_ratio=0,
            calmar_ratio=0,
            total_fees=0,
            total_slippage=0,
            avg_hold_time_seconds=0,
            trades_per_day=0,
            total_signals=0,
            actionable_signals=0,
            signal_execution_rate=0,
            var_95=0,
            cvar_95=0,
            var_99=0,
            cvar_99=0,
        )
    
    def _save_dataset(self, result: ExperimentResult):
        """Save comprehensive dataset for terminal training."""
        # Save trades
        if self.trades:
            trades_df = pd.DataFrame(self.trades)
            trades_df.to_csv(self.output_dir / "trades.csv", index=False)
        
        # Save signals
        if self.signals:
            signals_df = pd.DataFrame(self.signals)
            signals_df.to_csv(self.output_dir / "signals.csv", index=False)
        
        # Save equity curve
        if self.equity_curve:
            equity_df = pd.DataFrame(self.equity_curve)
            equity_df.to_csv(self.output_dir / "equity.csv", index=False)
        
        # Save JSONL dataset for LLM training
        dataset_records = []
        
        # Add trade records
        for trade in self.trades:
            record = {
                "type": "trade",
                "timestamp": trade.get("timestamp_ns"),
                "symbol": trade.get("symbol"),
                "side": trade.get("side"),
                "price": trade.get("price"),
                "quantity": trade.get("quantity"),
                "pnl": trade.get("realized_pnl"),
                "fee": trade.get("fee"),
                "slippage": trade.get("slippage"),
                "exit_reason": trade.get("exit_reason"),
            }
            dataset_records.append(record)
        
        # Add signal records
        for signal in self.signals:
            record = {
                "type": "signal",
                "timestamp": signal.get("timestamp_ns"),
                "symbol": signal.get("symbol"),
                "direction": signal.get("direction"),
                "probability_up": signal.get("probability_up"),
                "cascade_ratio": signal.get("cascade_ratio"),
                "ofi": signal.get("ofi"),
                "edge": signal.get("edge"),
                "reasons": signal.get("reasons"),
            }
            dataset_records.append(record)
        
        # Add equity snapshots
        for eq in self.equity_curve:
            record = {
                "type": "equity",
                "timestamp": eq.get("timestamp_ns"),
                "equity": eq.get("equity"),
                "drawdown": eq.get("drawdown"),
                "daily_pnl": eq.get("daily_pnl"),
            }
            dataset_records.append(record)
        
        # Save JSONL
        dataset_file = self.output_dir / "dataset.jsonl"
        with open(dataset_file, 'w') as f:
            for record in dataset_records:
                f.write(json.dumps(record) + '\n')
        
        # Save experiment summary
        summary_file = self.output_dir / "experiment_summary.json"
        with open(summary_file, 'w') as f:
            json.dump({
                "config": self.config.__dict__,
                "result": {
                    "total_return_pct": result.total_return_pct,
                    "target_achieved": result.target_achieved,
                    "total_trades": result.total_trades,
                    "win_rate": result.win_rate,
                    "profit_factor": result.profit_factor,
                    "max_drawdown_pct": result.max_drawdown_pct,
                    "sharpe_ratio": result.sharpe_ratio,
                    "sortino_ratio": result.sortino_ratio,
                    "calmar_ratio": result.calmar_ratio,
                    "var_95": result.var_95,
                    "cvar_95": result.cvar_95,
                    "symbol_performance": result.symbol_performance,
                },
                "timestamp": datetime.now().isoformat(),
            }, f, indent=2, default=str)
        
        logger.info(f"Dataset saved to {self.output_dir}")


# ============================================================================
# Multi-Experiment Orchestrator
# ============================================================================

class MultiExperimentOrchestrator:
    """Orchestrates multiple experiments across universes."""
    
    def __init__(
        self,
        base_config: ExperimentConfig,
        output_base: Path,
        max_parallel: int = 1,
    ):
        self.base_config = base_config
        self.output_base = Path(output_base)
        self.max_parallel = max_parallel
        self.results: list[ExperimentResult] = []
        
        self.output_base.mkdir(parents=True, exist_ok=True)
        
        logger.remove()
        logger.add(sys.stdout, level="INFO", format="<green>{time:HH:mm:ss}</green> | <level>{level: <8}</level> | {message}")
        logger.add(self.output_base / "orchestrator.log", level="DEBUG", rotation="10 MB")
    
    def create_experiment_configs(self) -> list[ExperimentConfig]:
        """Create experiment configs for all universes."""
        configs = []
        universe_manager = UniverseManager()
        
        segments = [
            MarketSegment.NIFTY50,
            MarketSegment.MIDCAP,
            MarketSegment.SMALLCAP,
            MarketSegment.MCX_COMMODITIES,
            MarketSegment.CRYPTO_FUTURES,
        ]
        
        for segment in segments:
            universe = universe_manager.get_universe(segment)
            symbols = universe.symbols[:20]  # Limit for testing
            
            config = ExperimentConfig(
                name=f"{segment.value}_experiment",
                universe_segment=segment,
                symbols=symbols,
                initial_capital=self.base_config.initial_capital,
                target_profit_min=self.base_config.target_profit_min,
                target_profit_max=self.base_config.target_profit_max,
                target_days=self.base_config.target_days,
                min_trades=self.base_config.min_trades,
                output_dir=str(self.output_base),
            )
            configs.append(config)
        
        return configs
    
    async def run_all(self) -> list[ExperimentResult]:
        """Run all experiments."""
        configs = self.create_experiment_configs()
        logger.info(f"Running {len(configs)} experiments")
        
        if self.max_parallel > 1:
            # Parallel execution
            semaphore = asyncio.Semaphore(self.max_parallel)
            
            async def run_with_semaphore(config):
                async with semaphore:
                    runner = ExperimentRunner(config)
                    return await runner.run()
            
            tasks = [run_with_semaphore(c) for c in configs]
            self.results = await asyncio.gather(*tasks, return_exceptions=True)
            
            # Handle exceptions
            final_results = []
            for i, result in enumerate(self.results):
                if isinstance(result, Exception):
                    logger.error(f"Experiment {configs[i].name} failed: {result}")
                    final_results.append(self._error_result(configs[i], str(result)))
                else:
                    final_results.append(result)
            self.results = final_results
        else:
            # Sequential execution
            for config in configs:
                logger.info(f"Running experiment: {config.name}")
                runner = ExperimentRunner(config)
                result = await runner.run()
                self.results.append(result)
        
        # Generate comparative report
        self._generate_comparative_report()
        
        return self.results
    
    def _error_result(self, config: ExperimentConfig, error: str) -> ExperimentResult:
        return ExperimentResult(
            config=config,
            start_time=datetime.now(),
            end_time=datetime.now(),
            duration_seconds=0,
            initial_capital=config.initial_capital,
            final_capital=config.initial_capital,
            total_return=0,
            total_return_pct=0,
            target_achieved=False,
            total_trades=0,
            winning_trades=0,
            losing_trades=0,
            win_rate=0,
            avg_win=0,
            avg_loss=0,
            profit_factor=0,
            expectancy=0,
            max_drawdown=0,
            max_drawdown_pct=0,
            sharpe_ratio=0,
            sortino_ratio=0,
            calmar_ratio=0,
            total_fees=0,
            total_slippage=0,
            avg_hold_time_seconds=0,
            trades_per_day=0,
            total_signals=0,
            actionable_signals=0,
            signal_execution_rate=0,
            var_95=0,
            cvar_95=0,
            var_99=0,
            cvar_99=0,
            error=error,
        )
    
    def _generate_comparative_report(self):
        """Generate comparative analysis report."""
        report_file = self.output_base / "comparative_report.md"
        
        with open(report_file, 'w') as f:
            f.write("# Multi-Universe Experiment Comparative Report\n\n")
            f.write(f"**Generated**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write(f"**Initial Capital**: ₹{self.base_config.initial_capital:,.2f}\n")
            f.write(f"**Target**: ₹{self.base_config.target_profit_min}-{self.base_config.target_profit_max} in {self.base_config.target_days} days\n")
            f.write(f"**Min Trades**: {self.base_config.min_trades:,}\n\n")
            
            successful = [r for r in self.results if not r.error]
            failed = [r for r in self.results if r.error]
            
            f.write(f"## Summary: {len(successful)}/{len(self.results)} Successful\n\n")
            
            if failed:
                f.write("### Failed Experiments\n\n")
                for r in failed:
                    f.write(f"- **{r.config.name}**: {r.error}\n")
                f.write("\n")
            
            if not successful:
                f.write("No successful experiments to compare.\n")
                return
            
            # Performance comparison table
            f.write("## Performance Comparison\n\n")
            f.write("| Universe | Return % | Target | Trades | Win Rate | PF | Max DD % | Sharpe | Sortino | Calmar |\n")
            f.write("|----------|----------|--------|--------|----------|----|----------|--------|---------|--------|\n")
            
            for r in successful:
                target_status = "✅" if r.target_achieved else "❌"
                f.write(f"| {r.config.universe_segment.value} | {r.total_return_pct:.2f}% | {target_status} | "
                        f"{r.total_trades:,} | {r.win_rate:.1%} | {r.profit_factor:.2f} | "
                        f"{r.max_drawdown_pct:.2f}% | {r.sharpe_ratio:.2f} | {r.sortino_ratio:.2f} | {r.calmar_ratio:.2f} |\n")
            
            f.write("\n")
            
            # Best performers
            f.write("## Best Performers\n\n")
            by_return = sorted(successful, key=lambda r: r.total_return_pct, reverse=True)
            by_sharpe = sorted(successful, key=lambda r: r.sharpe_ratio, reverse=True)
            by_winrate = sorted(successful, key=lambda r: r.win_rate, reverse=True)
            
            f.write(f"- **Best Return**: {by_return[0].config.universe_segment.value} ({by_return[0].total_return_pct:.2f}%)\n")
            f.write(f"- **Best Sharpe**: {by_sharpe[0].config.universe_segment.value} ({by_sharpe[0].sharpe_ratio:.2f})\n")
            f.write(f"- **Best Win Rate**: {by_winrate[0].config.universe_segment.value} ({by_winrate[0].win_rate:.1%})\n\n")
            
            # Risk comparison
            f.write("## Risk Comparison\n\n")
            f.write("| Universe | Max DD | VaR 95% | CVaR 95% | VaR 99% | CVaR 99% |\n")
            f.write("|----------|--------|---------|----------|---------|----------|\n")
            for r in successful:
                f.write(f"| {r.config.universe_segment.value} | {r.max_drawdown_pct:.2f}% | "
                        f"₹{r.var_95:,.0f} | ₹{r.cvar_95:,.0f} | "
                        f"₹{r.var_99:,.0f} | ₹{r.cvar_99:,.0f} |\n")
            
            f.write("\n")
            
            # Target achievement
            f.write("## Target Achievement (₹100-200 in 30 days)\n\n")
            achieved = [r for r in successful if r.target_achieved]
            f.write(f"**Achieved**: {len(achieved)}/{len(successful)} universes\n\n")
            
            for r in successful:
                status = "✅ ACHIEVED" if r.target_achieved else "❌ MISSED"
                f.write(f"- **{r.config.universe_segment.value}**: {status} (₹{r.total_return:,.0f})\n")
            
            f.write("\n---\n\n*Report generated by Liquidation Hunter Experiment Framework*")
        
        logger.info(f"Comparative report saved to {report_file}")


# ============================================================================
# Main Entry Point
# ============================================================================

async def main():
    parser = argparse.ArgumentParser(description="Run comprehensive trading experiments")
    parser.add_argument("--universe", choices=["nifty50", "midcap", "smallcap", "mcx", "crypto", "all"],
                       default="all", help="Universe to test")
    parser.add_argument("--capital", type=float, default=2000.0, help="Initial capital (INR)")
    parser.add_argument("--target-min", type=float, default=100.0, help="Minimum target profit (INR)")
    parser.add_argument("--target-max", type=float, default=200.0, help="Maximum target profit (INR)")
    parser.add_argument("--days", type=int, default=30, help="Target days")
    parser.add_argument("--min-trades", type=int, default=10000, help="Minimum trades per experiment")
    parser.add_argument("--output-dir", default="experiments/results", help="Output directory")
    parser.add_argument("--parallel", type=int, default=1, help="Parallel experiments")
    parser.add_argument("--symbols", type=int, default=20, help="Max symbols per universe")
    
    args = parser.parse_args()
    
    base_config = ExperimentConfig(
        name="base",
        universe_segment=MarketSegment.NIFTY50,
        symbols=[],
        initial_capital=args.capital,
        target_profit_min=args.target_min,
        target_profit_max=args.target_max,
        target_days=args.days,
        min_trades=args.min_trades,
        output_dir=args.output_dir,
    )
    
    orchestrator = MultiExperimentOrchestrator(
        base_config=base_config,
        output_base=Path(args.output_dir),
        max_parallel=args.parallel,
    )
    
    # Override universe selection
    if args.universe != "all":
        # Run single universe
        universe_manager = UniverseManager()
        segment_map = {
            "nifty50": MarketSegment.NIFTY50,
            "midcap": MarketSegment.MIDCAP,
            "smallcap": MarketSegment.SMALLCAP,
            "mcx": MarketSegment.MCX_COMMODITIES,
            "crypto": MarketSegment.CRYPTO_FUTURES,
        }
        segment = segment_map[args.universe]
        universe = universe_manager.get_universe(segment)
        symbols = universe.symbols[:args.symbols]
        
        config = ExperimentConfig(
            name=f"{args.universe}_experiment",
            universe_segment=segment,
            symbols=symbols,
            initial_capital=args.capital,
            target_profit_min=args.target_min,
            target_profit_max=args.target_max,
            target_days=args.days,
            min_trades=args.min_trades,
            output_dir=args.output_dir,
        )
        
        runner = ExperimentRunner(config)
        result = await runner.run()
        orchestrator.results = [result]
    else:
        await orchestrator.run_all()
    
    # Print summary
    print("\n" + "="*60)
    print("EXPERIMENT SUMMARY")
    print("="*60)
    for r in orchestrator.results:
        if r.error:
            print(f"  {r.config.name}: ERROR - {r.error}")
        else:
            status = "✅" if r.target_achieved else "❌"
            print(f"  {r.config.universe_segment.value}: {status} "
                  f"Return={r.total_return_pct:.2f}% Trades={r.total_trades:,} "
                  f"WinRate={r.win_rate:.1%} Sharpe={r.sharpe_ratio:.2f} "
                  f"MaxDD={r.max_drawdown_pct:.2f}%")
    print("="*60)


if __name__ == "__main__":
    asyncio.run(main())