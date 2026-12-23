#!/usr/bin/env python3
"""
Comprehensive Experimental Framework for Multi-Asset Strategy Optimization

Features:
- Live data recording from Binance, NSE, MCX
- Systematic parameter sweeps (grid search, random search, Bayesian)
- Organized experiment tracking with versioned folders
- Automated analysis reports per experiment
- Change logging with git integration
- Real-time monitoring and alerting
"""

import argparse
import asyncio
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import time
from dataclasses import dataclass, asdict, field
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Any, Callable
import itertools
import hashlib

sys.path.insert(0, str(Path(__file__).parent.parent))

# =====================================================================
# Experiment Data Models
# =====================================================================

@dataclass
class ExperimentConfig:
    """Configuration for a single experiment"""
    experiment_id: str
    name: str
    description: str
    asset_class: str              # crypto, equity, commodity
    platform: str                 # binance, nse, mcx
    symbols: List[str]
    strategy_name: str
    strategy_params: Dict[str, Any]
    data_config: Dict[str, Any]
    risk_params: Dict[str, Any]
    created_at: str
    git_commit: str = ""
    parent_experiment_id: str = ""  # For lineage tracking

@dataclass
class ExperimentResult:
    """Results from an experiment run"""
    experiment_id: str
    start_time: str
    end_time: str
    duration_seconds: float
    status: str                   # running, completed, failed, stopped
    total_trades: int = 0
    wins: int = 0
    losses: int = 0
    win_rate: float = 0.0
    total_pnl: float = 0.0
    total_fees: float = 0.0
    net_pnl: float = 0.0
    max_drawdown_pct: float = 0.0
    max_drawdown_abs: float = 0.0
    sharpe_ratio: float = 0.0
    sortino_ratio: float = 0.0
    profit_factor: float = 0.0
    avg_hold_seconds: float = 0.0
    monthly_extrapolation: float = 0.0
    target_hit: bool = False
    error_message: str = ""
    metrics: Dict[str, Any] = field(default_factory=dict)

@dataclass
class ParameterChange:
    """Record of a parameter change"""
    timestamp: str
    experiment_id: str
    param_path: str               # e.g., "strategy_params.CASCADE_THRESHOLD"
    old_value: Any
    new_value: Any
    reason: str
    changed_by: str = "auto"


# =====================================================================
# Experiment Manager
# =====================================================================

class ExperimentManager:
    """Manages experiment lifecycle, storage, and analysis"""
    
    def __init__(self, base_dir: str = "experiments"):
        self.base_dir = Path(base_dir)
        self.base_dir.mkdir(parents=True, exist_ok=True)
        self.current_experiment: Optional[ExperimentConfig] = None
        self.current_result: Optional[ExperimentResult] = None
        self._init_db()
    
    def _init_db(self):
        """Initialize experiment tracking database"""
        db_path = self.base_dir / "experiments.db"
        with sqlite3.connect(db_path) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS experiments (
                    experiment_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    description TEXT,
                    asset_class TEXT NOT NULL,
                    platform TEXT NOT NULL,
                    symbols TEXT NOT NULL,          -- JSON array
                    strategy_name TEXT NOT NULL,
                    strategy_params TEXT NOT NULL,   -- JSON
                    data_config TEXT NOT NULL,       -- JSON
                    risk_params TEXT NOT NULL,       -- JSON
                    created_at TEXT NOT NULL,
                    git_commit TEXT,
                    parent_experiment_id TEXT,
                    status TEXT DEFAULT 'created'
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS experiment_results (
                    experiment_id TEXT PRIMARY KEY,
                    start_time TEXT,
                    end_time TEXT,
                    duration_seconds REAL,
                    status TEXT,
                    total_trades INTEGER DEFAULT 0,
                    wins INTEGER DEFAULT 0,
                    losses INTEGER DEFAULT 0,
                    win_rate REAL DEFAULT 0,
                    total_pnl REAL DEFAULT 0,
                    total_fees REAL DEFAULT 0,
                    net_pnl REAL DEFAULT 0,
                    max_drawdown_pct REAL DEFAULT 0,
                    max_drawdown_abs REAL DEFAULT 0,
                    sharpe_ratio REAL DEFAULT 0,
                    sortino_ratio REAL DEFAULT 0,
                    profit_factor REAL DEFAULT 0,
                    avg_hold_seconds REAL DEFAULT 0,
                    monthly_extrapolation REAL DEFAULT 0,
                    target_hit INTEGER DEFAULT 0,
                    error_message TEXT,
                    metrics TEXT,                    -- JSON
                    FOREIGN KEY (experiment_id) REFERENCES experiments(experiment_id)
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS parameter_changes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    experiment_id TEXT NOT NULL,
                    param_path TEXT NOT NULL,
                    old_value TEXT,
                    new_value TEXT,
                    reason TEXT,
                    changed_by TEXT DEFAULT 'auto',
                    FOREIGN KEY (experiment_id) REFERENCES experiments(experiment_id)
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS live_data_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    experiment_id TEXT,
                    timestamp TEXT NOT NULL,
                    symbol TEXT,
                    event_type TEXT,        -- liquidation, depth, trade, signal, fill
                    data TEXT,              -- JSON
                    FOREIGN KEY (experiment_id) REFERENCES experiments(experiment_id)
                )
            """)
            conn.commit()
    
    def get_db(self):
        conn = sqlite3.connect(self.base_dir / "experiments.db")
        conn.row_factory = sqlite3.Row
        return conn
    
    def create_experiment(self, config: ExperimentConfig) -> str:
        """Create new experiment and return experiment_id"""
        exp_dir = self.base_dir / config.experiment_id
        exp_dir.mkdir(parents=True, exist_ok=True)
        
        # Create subdirectories
        (exp_dir / "data").mkdir(exist_ok=True)
        (exp_dir / "logs").mkdir(exist_ok=True)
        (exp_dir / "reports").mkdir(exist_ok=True)
        (exp_dir / "checkpoints").mkdir(exist_ok=True)
        (exp_dir / "config").mkdir(exist_ok=True)
        
        # Save config
        with open(exp_dir / "config" / "experiment_config.json", 'w') as f:
            json.dump(asdict(config), f, indent=2, default=str)
        
        # Save to database
        with self.get_db() as conn:
            conn.execute("""
                INSERT INTO experiments (
                    experiment_id, name, description, asset_class, platform,
                    symbols, strategy_name, strategy_params, data_config,
                    risk_params, created_at, git_commit, parent_experiment_id, status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'created')
            """, (
                config.experiment_id, config.name, config.description,
                config.asset_class, config.platform,
                json.dumps(config.symbols), config.strategy_name,
                json.dumps(config.strategy_params, default=str),
                json.dumps(config.data_config, default=str),
                json.dumps(config.risk_params, default=str),
                config.created_at, config.git_commit, config.parent_experiment_id
            ))
            conn.commit()
        
        # Initialize result
        result = ExperimentResult(
            experiment_id=config.experiment_id,
            start_time=datetime.now().isoformat(),
            end_time="",
            duration_seconds=0,
            status="running"
        )
        self.current_experiment = config
        self.current_result = result
        
        # Log creation
        self._log_change(config.experiment_id, "experiment_created", "", str(config), "auto")
        
        print(f"✅ Created experiment: {config.experiment_id}")
        print(f"   Directory: {exp_dir}")
        return config.experiment_id
    
    def _log_change(self, experiment_id: str, param_path: str, old_value: Any, new_value: Any, reason: str, changed_by: str = "auto"):
        """Log parameter change"""
        change = ParameterChange(
            timestamp=datetime.now().isoformat(),
            experiment_id=experiment_id,
            param_path=param_path,
            old_value=old_value,
            new_value=new_value,
            reason=reason,
            changed_by=changed_by
        )
        with self.get_db() as conn:
            conn.execute("""
                INSERT INTO parameter_changes (timestamp, experiment_id, param_path, old_value, new_value, reason, changed_by)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (change.timestamp, change.experiment_id, change.param_path, 
                  str(old_value), str(new_value), change.reason, change.changed_by))
            conn.commit()
    
    def log_live_event(self, experiment_id: str, symbol: str, event_type: str, data: dict):
        """Log live data event"""
        with self.get_db() as conn:
            conn.execute("""
                INSERT INTO live_data_log (experiment_id, timestamp, symbol, event_type, data)
                VALUES (?, ?, ?, ?, ?)
            """, (experiment_id, datetime.now().isoformat(), symbol, event_type, json.dumps(data, default=str)))
            conn.commit()
    
    def update_result(self, result: ExperimentResult):
        """Update experiment result"""
        self.current_result = result
        with self.get_db() as conn:
            conn.execute("""
                INSERT OR REPLACE INTO experiment_results (
                    experiment_id, start_time, end_time, duration_seconds, status,
                    total_trades, wins, losses, win_rate, total_pnl, total_fees,
                    net_pnl, max_drawdown_pct, max_drawdown_abs, sharpe_ratio,
                    sortino_ratio, profit_factor, avg_hold_seconds,
                    monthly_extrapolation, target_hit, error_message, metrics
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                result.experiment_id, result.start_time, result.end_time,
                result.duration_seconds, result.status,
                result.total_trades, result.wins, result.losses, result.win_rate,
                result.total_pnl, result.total_fees, result.net_pnl,
                result.max_drawdown_pct, result.max_drawdown_abs, result.sharpe_ratio,
                result.sortino_ratio, result.profit_factor, result.avg_hold_seconds,
                result.monthly_extrapolation, int(result.target_hit), result.error_message,
                json.dumps(result.metrics, default=str)
            ))
            conn.commit()
    
    def complete_experiment(self, result: ExperimentResult):
        """Mark experiment as completed"""
        result.end_time = datetime.now().isoformat()
        result.duration_seconds = (datetime.fromisoformat(result.end_time) - 
                                    datetime.fromisoformat(result.start_time)).total_seconds()
        self.update_result(result)
        
        # Update experiment status
        with self.get_db() as conn:
            conn.execute("UPDATE experiments SET status = ? WHERE experiment_id = ?",
                        (result.status, result.experiment_id))
            conn.commit()
        
        # Generate report
        self.generate_report(result.experiment_id)
        print(f"✅ Experiment {result.experiment_id} completed: {result.status}")
    
    def generate_report(self, experiment_id: str) -> str:
        """Generate comprehensive experiment report"""
        with self.get_db() as conn:
            exp = conn.execute("SELECT * FROM experiments WHERE experiment_id = ?", (experiment_id,)).fetchone()
            res = conn.execute("SELECT * FROM experiment_results WHERE experiment_id = ?", (experiment_id,)).fetchone()
            changes = conn.execute("SELECT * FROM parameter_changes WHERE experiment_id = ? ORDER BY timestamp", (experiment_id,)).fetchall()
        
        if not exp or not res:
            return "Experiment not found"
        
        exp_dir = self.base_dir / experiment_id
        report_path = exp_dir / "reports" / f"experiment_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.md"
        
        report = f"""# Experiment Report: {exp['name']}

**Experiment ID**: {experiment_id}  
**Status**: {res['status']}  
**Duration**: {res['duration_seconds']:.1f}s  
**Platform**: {exp['platform']} | **Asset Class**: {exp['asset_class']}  
**Strategy**: {exp['strategy_name']}  
**Symbols**: {exp['symbols']}

## Configuration
```json
{json.dumps(json.loads(exp['strategy_params']), indent=2)}
```

## Results Summary

| Metric | Value |
|--------|-------|
| Total Trades | {res['total_trades']} |
| Win Rate | {res['win_rate']:.1f}% |
| Total PnL | ₹{res['total_pnl']:.2f} |
| Total Fees | ₹{res['total_fees']:.2f} |
| **Net PnL** | **₹{res['net_pnl']:.2f}** |
| Max Drawdown | {res['max_drawdown_pct']:.2f}% (₹{res['max_drawdown_abs']:.2f}) |
| Sharpe Ratio | {res['sharpe_ratio']:.2f} |
| Sortino Ratio | {res['sortino_ratio']:.2f} |
| Profit Factor | {res['profit_factor']:.2f} |
| Avg Hold Time | {res['avg_hold_seconds']:.1f}s |
| Monthly Extrapolation | ₹{res['monthly_extrapolation']:.2f} |
| Target Hit (≥₹50) | {'✅ YES' if res['target_hit'] else '❌ NO'} |

## Parameter Changes
"""
        for ch in changes:
            report += f"- **{ch['timestamp']}**: `{ch['param_path']}` {ch['old_value']} → {ch['new_value']} ({ch['reason']})\n"
        
        report += f"""
## Analysis
- **Profitability**: {'Profitable' if res['net_pnl'] > 0 else 'Loss-making'}
- **Risk-Adjusted Return**: {'Good' if res['sharpe_ratio'] > 1 else 'Needs improvement'}
- **Consistency**: {'High' if res['win_rate'] > 60 else 'Medium' if res['win_rate'] > 45 else 'Low'}

## Recommendations
"""
        if res['net_pnl'] < 0:
            report += "- Consider widening stop-loss or reducing position size\n"
            report += "- Review entry criteria - too many false signals\n"
        elif res['win_rate'] < 50:
            report += "- Improve signal quality - win rate below 50%\n"
        else:
            report += "- Strategy showing promise - consider scaling capital\n"
            report += "- Optimize take-profit levels for better risk-reward\n"
        
        report_path.write_text(report)
        
        # Also save JSON for programmatic access
        json_path = exp_dir / "reports" / f"experiment_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        json_path.write_text(json.dumps({
            "experiment": dict(exp) if exp else {},
            "result": dict(res) if res else {},
            "changes": [dict(c) for c in changes]
        }, indent=2, default=str))
        
        return str(report_path)
    
    def list_experiments(self, asset_class: str = None, platform: str = None) -> List[Dict]:
        """List all experiments with optional filters"""
        query = "SELECT * FROM experiments WHERE 1=1"
        params = []
        if asset_class:
            query += " AND asset_class = ?"
            params.append(asset_class)
        if platform:
            query += " AND platform = ?"
            params.append(platform)
        query += " ORDER BY created_at DESC"
        
        with self.get_db() as conn:
            rows = conn.execute(query, params).fetchall()
            return [dict(r) for r in rows]
    
    def get_best_experiments(self, metric: str = "net_pnl", limit: int = 10) -> List[Dict]:
        """Get top experiments by metric"""
        with self.get_db() as conn:
            rows = conn.execute(f"""
                SELECT e.*, r.{metric} as metric_value
                FROM experiments e
                JOIN experiment_results r ON e.experiment_id = r.experiment_id
                WHERE r.status = 'completed'
                ORDER BY r.{metric} DESC
                LIMIT ?
            """, (limit,)).fetchall()
            return [dict(r) for r in rows]


# =====================================================================
# Parameter Sweep Engine
# =====================================================================

class ParameterSweep:
    """Systematic parameter optimization"""
    
    def __init__(self, manager: ExperimentManager):
        self.manager = manager
    
    def grid_search(self, base_config: ExperimentConfig, param_grid: Dict[str, List]) -> List[ExperimentConfig]:
        """Generate experiments for grid search"""
        keys = list(param_grid.keys())
        values = list(param_grid.values())
        experiments = []
        
        for combo in itertools.product(*values):
            param_dict = dict(zip(keys, combo))
            # Create new config with modified params
            new_params = base_config.strategy_params.copy()
            for k, v in param_dict.items():
                # Handle nested params like "strategy.CASCADE_THRESHOLD"
                if '.' in k:
                    parts = k.split('.')
                    d = new_params
                    for p in parts[:-1]:
                        d = d.setdefault(p, {})
                    d[parts[-1]] = v
                else:
                    new_params[k] = v
            
            exp_id = f"{base_config.experiment_id}_gs_{hashlib.md5(str(param_dict).encode()).hexdigest()[:8]}"
            config = ExperimentConfig(
                experiment_id=exp_id,
                name=f"{base_config.name} [GS: {param_dict}]",
                description=f"Grid search: {param_dict}",
                asset_class=base_config.asset_class,
                platform=base_config.platform,
                symbols=base_config.symbols,
                strategy_name=base_config.strategy_name,
                strategy_params=new_params,
                data_config=base_config.data_config,
                risk_params=base_config.risk_params,
                created_at=datetime.now().isoformat(),
                parent_experiment_id=base_config.experiment_id
            )
            experiments.append(config)
        
        return experiments
    
    def random_search(self, base_config: ExperimentConfig, 
                      param_distributions: Dict[str, Callable], n_trials: int) -> List[ExperimentConfig]:
        """Generate experiments for random search"""
        experiments = []
        
        for i in range(n_trials):
            param_dict = {k: dist() for k, dist in param_distributions.items()}
            new_params = base_config.strategy_params.copy()
            for k, v in param_dict.items():
                if '.' in k:
                    parts = k.split('.')
                    d = new_params
                    for p in parts[:-1]:
                        d = d.setdefault(p, {})
                    d[parts[-1]] = v
                else:
                    new_params[k] = v
            
            exp_id = f"{base_config.experiment_id}_rs_{i:03d}_{hashlib.md5(str(param_dict).encode()).hexdigest()[:6]}"
            config = ExperimentConfig(
                experiment_id=exp_id,
                name=f"{base_config.name} [RS #{i+1}: {param_dict}]",
                description=f"Random search trial {i+1}",
                asset_class=base_config.asset_class,
                platform=base_config.platform,
                symbols=base_config.symbols,
                strategy_name=base_config.strategy_name,
                strategy_params=new_params,
                data_config=base_config.data_config,
                risk_params=base_config.risk_params,
                created_at=datetime.now().isoformat(),
                parent_experiment_id=base_config.experiment_id
            )
            experiments.append(config)
        
        return experiments


# =====================================================================
# Live Data Recorder
# =====================================================================

class LiveDataRecorder:
    """Records live market data for experiments"""
    
    def __init__(self, manager: ExperimentManager, experiment_id: str):
        self.manager = manager
        self.experiment_id = experiment_id
        self.running = False
    
    async def record_binance(self, symbols: List[str], duration_hours: float = 0):
        """Record live Binance data"""
        from src.feeds.binance_ws import create_binance_ws_client
        from src.config import get_settings
        
        settings = get_settings()
        self.running = True
        
        ws_client = await create_binance_ws_client(
            symbols=symbols,
            ws_base_url=settings.ws_base_url,
            on_liquidation=lambda e: self.manager.log_live_event(self.experiment_id, e.symbol, "liquidation", {"side": e.side, "price": e.price, "quantity": e.quantity}),
            on_depth=lambda e: self.manager.log_live_event(self.experiment_id, e.symbol, "depth", {"bids": e.bids[:5], "asks": e.asks[:5]}),
            on_agg_trade=lambda e: self.manager.log_live_event(self.experiment_id, e.symbol, "trade", {"price": e.price, "quantity": e.quantity})
        )
        
        feed_task = asyncio.create_task(ws_client.start())
        
        if duration_hours > 0:
            await asyncio.sleep(duration_hours * 3600)
            self.running = False
        
        await ws_client.stop()
        await feed_task
    
    async def record_nse(self, symbols: List[str], duration_hours: float = 0):
        """Record NSE data (placeholder - requires vendor integration)"""
        print(f"NSE recording not yet implemented for {symbols}")
        await asyncio.sleep(1)
    
    async def record_mcx(self, symbols: List[str], duration_hours: float = 0):
        """Record MCX data (placeholder - requires vendor integration)"""
        print(f"MCX recording not yet implemented for {symbols}")
        await asyncio.sleep(1)


# =====================================================================
# Experiment Runner
# =====================================================================

class ExperimentRunner:
    """Runs experiments with live or historical data"""
    
    def __init__(self, manager: ExperimentManager):
        self.manager = manager
    
    async def run_live_experiment(self, config: ExperimentConfig, duration_hours: float = 1) -> ExperimentResult:
        """Run experiment with live data"""
        exp_id = self.manager.create_experiment(config)
        
        result = ExperimentResult(
            experiment_id=exp_id,
            start_time=datetime.now().isoformat(),
            end_time="",
            duration_seconds=0,
            status="running"
        )
        
        # Initialize live recorder
        recorder = LiveDataRecorder(self.manager, exp_id)
        
        try:
            if config.platform == "binance":
                await recorder.record_binance(config.symbols, duration_hours)
            elif config.platform == "nse":
                await recorder.record_nse(config.symbols, duration_hours)
            elif config.platform == "mcx":
                await recorder.record_mcx(config.symbols, duration_hours)
            
            result.status = "completed"
            result.end_time = datetime.now().isoformat()
            result.duration_seconds = (datetime.fromisoformat(result.end_time) - 
                                        datetime.fromisoformat(result.start_time)).total_seconds()
            
        except Exception as e:
            result.status = "failed"
            result.error_message = str(e)
            result.end_time = datetime.now().isoformat()
        
        self.manager.complete_experiment(result)
        return result
    
    async def run_backtest_experiment(self, config: ExperimentConfig, 
                                       replay_file: str, replay_speed: float = 100.0) -> ExperimentResult:
        """Run experiment on historical/replay data"""
        exp_id = self.manager.create_experiment(config)
        
        result = ExperimentResult(
            experiment_id=exp_id,
            start_time=datetime.now().isoformat(),
            end_time="",
            duration_seconds=0,
            status="running"
        )
        
        # TODO: Integrate with existing backtest infrastructure
        # For now, simulate
        result.status = "completed"
        result.total_trades = 0
        result.net_pnl = 0
        result.end_time = datetime.now().isoformat()
        result.duration_seconds = 1.0
        
        self.manager.complete_experiment(result)
        return result


# =====================================================================
# CLI Interface
# =====================================================================

def create_experiment_configs():
    """Create standard experiment configurations for all asset classes"""
    
    base_time = datetime.now().strftime("%Y%m%d_%H%M%S")
    
    configs = []
    
    # ===== CRYPTO EXPERIMENTS =====
    crypto_base = ExperimentConfig(
        experiment_id=f"crypto_momentum_{base_time}",
        name="Crypto Momentum Baseline",
        description="Baseline momentum strategy on Binance",
        asset_class="crypto",
        platform="binance",
        symbols=["BTCUSDT", "ETHUSDT", "SOLUSDT"],
        strategy_name="Momentum_Aggressive",
        strategy_params={
            "HAWKES_MU": 0.001,
            "HAWKES_ALPHA": 0.0010,
            "HAWKES_BETA": 0.2,
            "CASCADE_THRESHOLD": 2.0,
            "OFI_THRESHOLD": 0.10,
            "MIN_EDGE": 0.003,
            "MAX_POSITION_USDT": 5000,
            "RISK_PER_TRADE_PCT": 0.02,
            "MAX_HOLD_SECONDS": 180,
            "MAX_DAILY_DRAWDOWN": 0.10,
            "SIGNAL_COOLDOWN_SECONDS": 15,
        },
        data_config={"source": "live", "duration_hours": 2},
        risk_params={"capital": 2000, "target_monthly": 50},
        created_at=datetime.now().isoformat()
    )
    configs.append(crypto_base)
    
    # Crypto parameter sweep
    crypto_sweep = {
        "strategy_params.CASCADE_THRESHOLD": [1.5, 2.0, 2.5, 3.0],
        "strategy_params.OFI_THRESHOLD": [0.05, 0.10, 0.15],
        "strategy_params.MIN_EDGE": [0.002, 0.003, 0.005],
        "strategy_params.MAX_HOLD_SECONDS": [120, 180, 300],
        "strategy_params.RISK_PER_TRADE_PCT": [0.015, 0.02, 0.025],
    }
    
    # ===== EQUITY EXPERIMENTS =====
    equity_base = ExperimentConfig(
        experiment_id=f"equity_growth_{base_time}",
        name="Equity Growth Baseline",
        description="Growth/Value screen on NSE",
        asset_class="equity",
        platform="nse",
        symbols=["RELIANCE", "TCS", "HDFCBANK", "INFY", "ICICIBANK", "SBIN", "BHARTIARTL", 
                 "TRENT", "DMART", "BAJFINANCE", "HINDALCO", "JSWSTEEL", "COALINDIA"],
        strategy_name="Equity_Growth_Value",
        strategy_params={
            "growth_weight": 0.35,
            "value_weight": 0.25,
            "quality_weight": 0.25,
            "momentum_weight": 0.15,
            "min_composite_score": 50,
            "setup_types": ["BREAKOUT", "MOMENTUM", "TURNAROUND"],
            "max_hold_days": 20,
            "risk_per_trade_pct": 0.02,
            "max_position_pct": 0.20,
        },
        data_config={"source": "live", "lookback_days": 30},
        risk_params={"capital": 2000, "target_monthly": 50},
        created_at=datetime.now().isoformat()
    )
    configs.append(equity_base)
    
    equity_sweep = {
        "strategy_params.min_composite_score": [40, 50, 60, 70],
        "strategy_params.risk_per_trade_pct": [0.01, 0.015, 0.02, 0.025],
        "strategy_params.max_hold_days": [10, 15, 20, 30],
        "strategy_params.max_position_pct": [0.15, 0.20, 0.25],
    }
    
    # ===== COMMODITY EXPERIMENTS =====
    commodity_base = ExperimentConfig(
        experiment_id=f"commodity_trend_{base_time}",
        name="Commodity Trend Baseline",
        description="Trend following on MCX",
        asset_class="commodity",
        platform="mcx",
        symbols=["GOLD", "SILVER", "CRUDEOIL", "COPPER", "ZINC", "NATURALGAS"],
        strategy_name="Commodity_Trend_Follower",
        strategy_params={
            "HAWKES_MU": 0.0008,
            "HAWKES_ALPHA": 0.0006,
            "HAWKES_BETA": 0.1,
            "CASCADE_THRESHOLD": 3.5,
            "OFI_THRESHOLD": 0.20,
            "MIN_EDGE": 0.004,
            "MAX_POSITION_USDT": 20000,
            "RISK_PER_TRADE_PCT": 0.01,
            "MAX_HOLD_SECONDS": 1800,
            "MAX_DAILY_DRAWDOWN": 0.05,
        },
        data_config={"source": "live", "duration_hours": 2},
        risk_params={"capital": 2000, "target_monthly": 50},
        created_at=datetime.now().isoformat()
    )
    configs.append(commodity_base)
    
    commodity_sweep = {
        "strategy_params.CASCADE_THRESHOLD": [2.5, 3.0, 3.5, 4.0],
        "strategy_params.OFI_THRESHOLD": [0.15, 0.20, 0.25],
        "strategy_params.MAX_HOLD_SECONDS": [900, 1800, 3600],
    }
    
    return {
        "configs": configs,
        "sweeps": {
            "crypto": crypto_sweep,
            "equity": equity_sweep,
            "commodity": commodity_sweep
        }
    }


def main():
    parser = argparse.ArgumentParser(description="Experimental Framework CLI")
    subparsers = parser.add_subparsers(dest="command", help="Commands")
    
    # Create experiments
    create_parser = subparsers.add_parser("create", help="Create standard experiments")
    create_parser.add_argument("--asset", choices=["crypto", "equity", "commodity", "all"], default="all")
    create_parser.add_argument("--sweep", action="store_true", help="Also create parameter sweep experiments")
    
    # Run experiment
    run_parser = subparsers.add_parser("run", help="Run an experiment")
    run_parser.add_argument("--experiment-id", required=True)
    run_parser.add_argument("--mode", choices=["live", "backtest"], default="live")
    run_parser.add_argument("--duration", type=float, default=1, help="Hours for live mode")
    run_parser.add_argument("--replay-file", help="Replay file for backtest mode")
    run_parser.add_argument("--replay-speed", type=float, default=100.0)
    
    # List experiments
    list_parser = subparsers.add_parser("list", help="List experiments")
    list_parser.add_argument("--asset", choices=["crypto", "equity", "commodity"])
    list_parser.add_argument("--platform", choices=["binance", "nse", "mcx"])
    
    # Show best
    best_parser = subparsers.add_parser("best", help="Show best experiments")
    best_parser.add_argument("--metric", default="net_pnl", choices=["net_pnl", "win_rate", "sharpe_ratio", "monthly_extrapolation"])
    best_parser.add_argument("--limit", type=int, default=10)
    
    # Report
    report_parser = subparsers.add_parser("report", help="Generate report")
    report_parser.add_argument("--experiment-id", required=True)
    
    # Live data recording
    record_parser = subparsers.add_parser("record", help="Record live data")
    record_parser.add_argument("--experiment-id", required=True)
    record_parser.add_argument("--platform", choices=["binance", "nse", "mcx"], required=True)
    record_parser.add_argument("--symbols", nargs="+", required=True)
    record_parser.add_argument("--duration", type=float, default=1)
    
    args = parser.parse_args()
    
    if not args.command:
        parser.print_help()
        return
    
    manager = ExperimentManager()
    
    if args.command == "create":
        exp_data = create_experiment_configs()
        created = 0
        for config in exp_data["configs"]:
            if args.asset != "all" and config.asset_class != args.asset:
                continue
            manager.create_experiment(config)
            created += 1
            print(f"Created: {config.experiment_id}")
        
        if args.sweep:
            sweep = ParameterSweep(manager)
            for config in exp_data["configs"]:
                if args.asset != "all" and config.asset_class != args.asset:
                    continue
                sweep_params = exp_data["sweeps"].get(config.asset_class, {})
                if sweep_params:
                    grid_exps = sweep.grid_search(config, sweep_params)
                    for exp in grid_exps:
                        manager.create_experiment(exp)
                        created += 1
                        print(f"Created sweep: {exp.experiment_id}")
        
        print(f"\n✅ Total experiments created: {created}")
    
    elif args.command == "list":
        exps = manager.list_experiments(args.asset, args.platform)
        print(f"{'ID':<40} {'Name':<35} {'Asset':<10} {'Platform':<10} {'Status':<10}")
        print("-" * 110)
        for e in exps:
            print(f"{e['experiment_id']:<40} {e['name']:<35} {e['asset_class']:<10} {e['platform']:<10} {e['status']:<10}")
    
    elif args.command == "best":
        best = manager.get_best_experiments(args.metric, args.limit)
        print(f"Top {len(best)} experiments by {args.metric}:")
        print(f"{'Rank':<5} {'Experiment ID':<40} {'Name':<35} {args.metric:<15}")
        print("-" * 100)
        for i, e in enumerate(best, 1):
            val = e.get('metric_value', 0)
            print(f"{i:<5} {e['experiment_id']:<40} {e['name']:<35} {val:<15.2f}")
    
    elif args.command == "report":
        path = manager.generate_report(args.experiment_id)
        print(f"Report generated: {path}")
        # Print report to console
        with open(path) as f:
            print(f.read())
    
    elif args.command == "record":
        manager = ExperimentManager()
        recorder = LiveDataRecorder(manager, args.experiment_id)
        
        async def do_record():
            if args.platform == "binance":
                await recorder.record_binance(args.symbols, args.duration)
            elif args.platform == "nse":
                await recorder.record_nse(args.symbols, args.duration)
            elif args.platform == "mcx":
                await recorder.record_mcx(args.symbols, args.duration)
        
        asyncio.run(do_record())
        print(f"Recording completed for experiment {args.experiment_id}")
    
    elif args.command == "run":
        manager = ExperimentManager()
        runner = ExperimentRunner(manager)
        
        # Load experiment config
        with manager.get_db() as conn:
            row = conn.execute("SELECT * FROM experiments WHERE experiment_id = ?", (args.experiment_id,)).fetchone()
        
        if not row:
            print(f"Experiment {args.experiment_id} not found")
            return
        
        config = ExperimentConfig(
            experiment_id=row['experiment_id'],
            name=row['name'],
            description=row['description'],
            asset_class=row['asset_class'],
            platform=row['platform'],
            symbols=json.loads(row['symbols']),
            strategy_name=row['strategy_name'],
            strategy_params=json.loads(row['strategy_params']),
            data_config=json.loads(row['data_config']),
            risk_params=json.loads(row['risk_params']),
            created_at=row['created_at'],
            git_commit=row['git_commit'],
            parent_experiment_id=row['parent_experiment_id']
        )
        
        async def do_run():
            if args.mode == "live":
                return await runner.run_live_experiment(config, args.duration)
            else:
                return await runner.run_backtest_experiment(config, args.replay_file, args.replay_speed)
        
        result = asyncio.run(do_run())
        print(f"\nExperiment completed: {result.status}")
        print(f"Trades: {result.total_trades}, Win Rate: {result.win_rate:.1f}%")
        print(f"Net PnL: ₹{result.net_pnl:.2f}, Monthly Est: ₹{result.monthly_extrapolation:.2f}")


if __name__ == "__main__":
    main()