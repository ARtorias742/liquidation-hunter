"""
Analytics module for statistical analysis, option pricing, and risk modeling.
"""
from __future__ import annotations

from src.analytics.black_scholes import (
    BlackScholesModel,
    black_scholes_price,
    black_scholes_greeks,
    implied_volatility,
)

from src.analytics.monte_carlo import (
    MonteCarloEngine,
    GBMPathGenerator,
    JumpDiffusionPathGenerator,
    HestonPathGenerator,
    simulate_terminal_distribution,
    estimate_var_monte_carlo,
    estimate_cvar_monte_carlo,
)

from src.analytics.statistics import (
    StatisticalAnalyzer,
    DistributionFitter,
    RegimeDetector,
    compute_rolling_stats,
    jarque_bera_test,
    ljung_box_test,
    adf_test,
    hurst_exponent,
    half_life_mean_reversion,
)

__all__ = [
    # Black-Scholes
    "BlackScholesModel",
    "black_scholes_price",
    "black_scholes_greeks",
    "implied_volatility",
    # Monte Carlo
    "MonteCarloEngine",
    "GBMPathGenerator",
    "JumpDiffusionPathGenerator",
    "HestonPathGenerator",
    "simulate_terminal_distribution",
    "estimate_var_monte_carlo",
    "estimate_cvar_monte_carlo",
    # Statistics
    "StatisticalAnalyzer",
    "DistributionFitter",
    "RegimeDetector",
    "compute_rolling_stats",
    "jarque_bera_test",
    "ljung_box_test",
    "adf_test",
    "hurst_exponent",
    "half_life_mean_reversion",
]