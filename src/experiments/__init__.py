"""
Comprehensive Experiment Framework for Trading Strategy Validation.

Features:
- Nifty50, Midcap, Smallcap, MCX commodity universes
- ₹2000 initial capital with ₹100-200/30d targets
- 10,000+ trades per experiment
- Dataset generation for terminal training
- Low-latency terminal implementation
- Benchmark testing and optimization
"""
from __future__ import annotations

from src.experiments.experiment_runner import ExperimentRunner, ExperimentConfig
from src.experiments.universe_manager import UniverseManager, get_nifty50_universe, get_midcap_universe, get_smallcap_universe, get_mcx_universe
from src.experiments.terminal import LowLatencyTerminal, TerminalBenchmark

__all__ = [
    "ExperimentRunner",
    "ExperimentConfig", 
    "UniverseManager",
    "get_nifty50_universe",
    "get_midcap_universe", 
    "get_smallcap_universe",
    "get_mcx_universe",
    "LowLatencyTerminal",
    "TerminalBenchmark",
]