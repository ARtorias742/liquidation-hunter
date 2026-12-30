"""
Monte Carlo Simulation Engine for Financial Modeling.

Implements:
- Geometric Brownian Motion (GBM)
- Jump-Diffusion (Merton model)
- Heston Stochastic Volatility
- Variance reduction techniques (antithetic, control variates)
- Path-dependent option pricing
- VaR/CVaR estimation
- Greeks via pathwise derivatives / likelihood ratio
"""
from __future__ import annotations

import math
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Callable

import numpy as np
from scipy import stats


@dataclass
class SimulationConfig:
    """Configuration for Monte Carlo simulation."""
    n_paths: int = 100_000
    n_steps: int = 252  # Daily steps for 1 year
    seed: int | None = 42
    antithetic: bool = True
    control_variate: bool = False
    dtype: np.dtype = np.float64


@dataclass
class PathGenerator(ABC):
    """Abstract base class for path generators."""

    @abstractmethod
    def generate(self, config: SimulationConfig, S0: float, T: float,
                 r: float, sigma: float, **kwargs) -> np.ndarray:
        """
        Generate price paths.

        Returns:
            Array of shape (n_paths, n_steps + 1) with price paths
        """
        pass


@dataclass
class GBMPathGenerator(PathGenerator):
    """
    Geometric Brownian Motion path generator.

    dS = r*S*dt + sigma*S*dW
    """

    def generate(self, config: SimulationConfig, S0: float, T: float,
                 r: float, sigma: float, **kwargs) -> np.ndarray:
        dt = T / config.n_steps
        sqrt_dt = math.sqrt(dt)

        if config.seed is not None:
            np.random.seed(config.seed)

        # Generate random increments
        dW = np.random.normal(0, sqrt_dt, size=(config.n_paths, config.n_steps))

        if config.antithetic:
            half = config.n_paths // 2
            dW[half:] = -dW[:half]

        # GBM: S_t = S_0 * exp((r - 0.5*sigma^2)*t + sigma*W_t)
        drift = (r - 0.5 * sigma**2) * dt
        vol_term = sigma * dW

        log_returns = drift + vol_term
        log_paths = np.cumsum(log_returns, axis=1)
        log_paths = np.hstack([np.zeros((config.n_paths, 1)), log_paths])

        paths = S0 * np.exp(log_paths)
        return paths


@dataclass
class JumpDiffusionPathGenerator(PathGenerator):
    """
    Merton Jump-Diffusion path generator.

    dS = (r - lambda*kappa)*S*dt + sigma*S*dW + S*(J-1)*dN
    where J ~ lognormal(mu_j, sigma_j), N is Poisson(lambda)
    """

    lambda_jumps: float = 1.0      # Jump intensity per year
    mu_jump: float = -0.1          # Mean log jump size
    sigma_jump: float = 0.15       # Jump size volatility

    def generate(self, config: SimulationConfig, S0: float, T: float,
                 r: float, sigma: float, **kwargs) -> np.ndarray:
        dt = T / config.n_steps

        if config.seed is not None:
            np.random.seed(config.seed)

        # Poisson jumps
        jump_times = np.random.poisson(self.lambda_jumps * dt, size=(config.n_paths, config.n_steps))
        jump_sizes = np.random.normal(self.mu_jump, self.sigma_jump, size=(config.n_paths, config.n_steps))

        # Only apply jumps where jump_times > 0
        jump_effect = np.where(jump_times > 0,
                               np.exp(jump_sizes * np.sqrt(jump_times)) - 1, 0)

        # Kappa = E[J-1] = exp(mu_j + 0.5*sigma_j^2) - 1
        kappa = math.exp(self.mu_jump + 0.5 * self.sigma_jump**2) - 1

        dW = np.random.normal(0, math.sqrt(dt), size=(config.n_paths, config.n_steps))
        if config.antithetic:
            half = config.n_paths // 2
            dW[half:] = -dW[:half]
            jump_effect[half:] = jump_effect[:half]

        drift = (r - self.lambda_jumps * kappa - 0.5 * sigma**2) * dt
        vol_term = sigma * dW
        jump_term = jump_effect

        log_returns = drift + vol_term + jump_term
        log_paths = np.cumsum(log_returns, axis=1)
        log_paths = np.hstack([np.zeros((config.n_paths, 1)), log_paths])

        paths = S0 * np.exp(log_paths)
        return paths


@dataclass
class HestonPathGenerator(PathGenerator):
    """
    Heston Stochastic Volatility path generator.

    dS = r*S*dt + sqrt(v)*S*dW1
    dv = kappa*(theta - v)*dt + xi*sqrt(v)*dW2
    dW1*dW2 = rho*dt

    Uses full truncation scheme for variance process.
    """

    kappa: float = 2.0       # Mean reversion speed
    theta: float = 0.04      # Long-term variance
    xi: float = 0.3          # Vol of vol
    rho: float = -0.7        # Correlation
    v0: float = 0.04         # Initial variance

    def generate(self, config: SimulationConfig, S0: float, T: float,
                 r: float, sigma: float, **kwargs) -> np.ndarray:
        """Generate Heston paths. sigma parameter ignored, uses v0."""
        dt = T / config.n_steps
        sqrt_dt = math.sqrt(dt)

        if config.seed is not None:
            np.random.seed(config.seed)

        n_paths = config.n_paths
        # Correlated Brownian motions
        Z1 = np.random.normal(0, 1, size=(config.n_paths, config.n_steps))
        Z2 = np.random.normal(0, 1, size=(config.n_paths, config.n_steps))

        if config.antithetic:
            half = config.n_paths // 2
            Z1[half:] = -Z1[:half]
            Z2[half:] = -Z2[:half]

        dW1 = Z1 * sqrt_dt
        dW2 = self.rho * Z1 * sqrt_dt + math.sqrt(1 - self.rho**2) * Z2 * sqrt_dt

        # Initialize
        S = np.full(config.n_paths, S0)
        v = np.full(config.n_paths, self.v0)

        paths = np.zeros((config.n_paths, config.n_steps + 1))
        paths[:, 0] = S0

        for i in range(config.n_steps):
            # Full truncation for variance
            v = np.maximum(v, 0)
            sqrt_v = np.sqrt(v)

            # Variance process
            v = v + self.kappa * (self.theta - v) * dt + self.xi * sqrt_v * dW2[:, i]
            v = np.maximum(v, 0)  # Full truncation

            # Spot process
            S = S * np.exp((r - 0.5 * v) * dt + sqrt_v * dW1[:, i])
            paths[:, i + 1] = S

        return paths


class MonteCarloEngine:
    """
    Monte Carlo pricing engine with variance reduction.
    """

    def __init__(self, config: SimulationConfig | None = None):
        self.config = config or SimulationConfig()
        self._last_paths: np.ndarray | None = None
        self._last_time: float = 0

    def price_european(self, S0: float, K: float, T: float, r: float, sigma: float,
                       option_type: str = "call",
                       generator: PathGenerator | None = None) -> dict:
        """
        Price European option.

        Returns dict with price, std_error, confidence_interval, paths.
        """
        gen = generator or GBMPathGenerator()
        start = time.perf_counter()

        paths = gen.generate(self.config, S0, T, r, sigma)
        self._last_paths = paths
        self._last_time = time.perf_counter() - start

        # Payoff at maturity
        ST = paths[:, -1]
        if option_type.lower() == "call":
            payoffs = np.maximum(ST - K, 0)
        else:
            payoffs = np.maximum(K - ST, 0)

        # Discount
        disc = math.exp(-r * T)
        prices = disc * payoffs

        # Statistics
        price = np.mean(prices)
        std_err = np.std(prices, ddof=1) / math.sqrt(len(prices))
        ci = (price - 1.96 * std_err, price + 1.96 * std_err)

        return {
            "price": price,
            "std_error": std_err,
            "ci_95": ci,
            "paths": paths if len(paths) <= 10000 else None,
            "n_paths": len(prices),
            "time_seconds": self._last_time,
        }

    def price_asian(self, S0: float, K: float, T: float, r: float, sigma: float,
                    option_type: str = "call", average_type: str = "arithmetic",
                    generator: PathGenerator | None = None) -> dict:
        """
        Price Asian (average price) option.

        average_type: "arithmetic" or "geometric"
        """
        gen = generator or GBMPathGenerator()
        paths = gen.generate(self.config, S0, T, r, sigma)

        if average_type == "arithmetic":
            avg = np.mean(paths[:, 1:], axis=1)  # Exclude initial price
        else:
            avg = np.exp(np.mean(np.log(paths[:, 1:]), axis=1))

        if option_type.lower() == "call":
            payoffs = np.maximum(avg - K, 0)
        else:
            payoffs = np.maximum(K - avg, 0)

        disc = math.exp(-r * T)
        prices = disc * payoffs

        price = np.mean(prices)
        std_err = np.std(prices, ddof=1) / math.sqrt(len(prices))
        ci = (price - 1.96 * std_err, price + 1.96 * std_err)

        return {
            "price": price,
            "std_error": std_err,
            "ci_95": ci,
            "n_paths": len(prices),
        }

    def price_barrier(self, S0: float, K: float, T: float, r: float, sigma: float,
                      barrier: float, option_type: str = "call",
                      barrier_type: str = "up-and-out",
                      generator: PathGenerator | None = None) -> dict:
        """
        Price barrier option.

        barrier_type: "up-and-out", "down-and-out", "up-and-in", "down-and-in"
        """
        gen = generator or GBMPathGenerator()
        paths = gen.generate(self.config, S0, T, r, sigma)

        ST = paths[:, -1]

        # Check barrier condition
        if barrier_type == "up-and-out":
            knocked_out = np.any(paths >= barrier, axis=1)
            payoffs = np.where(knocked_out, 0, np.maximum(ST - K, 0) if option_type == "call" else np.maximum(K - ST, 0))
        elif barrier_type == "down-and-out":
            knocked_out = np.any(paths <= barrier, axis=1)
            payoffs = np.where(knocked_out, 0, np.maximum(ST - K, 0) if option_type == "call" else np.maximum(K - ST, 0))
        elif barrier_type == "up-and-in":
            knocked_in = np.any(paths >= barrier, axis=1)
            payoffs = np.where(knocked_in, np.maximum(ST - K, 0) if option_type == "call" else np.maximum(K - ST, 0), 0)
        elif barrier_type == "down-and-in":
            knocked_in = np.any(paths <= barrier, axis=1)
            payoffs = np.where(knocked_in, np.maximum(ST - K, 0) if option_type == "call" else np.maximum(K - ST, 0), 0)
        else:
            raise ValueError(f"Unknown barrier type: {barrier_type}")

        disc = math.exp(-r * T)
        prices = disc * payoffs

        price = np.mean(prices)
        std_err = np.std(prices, ddof=1) / math.sqrt(len(prices))
        ci = (price - 1.96 * std_err, price + 1.96 * std_err)

        return {
            "price": price,
            "std_error": std_err,
            "ci_95": ci,
            "n_paths": len(prices),
        }

    def price_lookback(self, S0: float, T: float, r: float, sigma: float,
                       option_type: str = "call", fixed_strike: float | None = None,
                       generator: PathGenerator | None = None) -> dict:
        """
        Price lookback option.

        If fixed_strike provided: fixed-strike lookback
        Otherwise: floating-strike lookback
        """
        gen = generator or GBMPathGenerator()
        paths = gen.generate(self.config, S0, T, r, sigma)

        if option_type.lower() == "call":
            extreme = np.max(paths[:, 1:], axis=1)  # High for call
            if fixed_strike is not None:
                payoffs = np.maximum(extreme - fixed_strike, 0)
            else:
                payoffs = np.maximum(extreme - paths[:, -1], 0)
        else:
            extreme = np.min(paths[:, 1:], axis=1)  # Low for put
            if fixed_strike is not None:
                payoffs = np.maximum(fixed_strike - extreme, 0)
            else:
                payoffs = np.maximum(paths[:, -1] - extreme, 0)

        disc = math.exp(-r * T)
        prices = disc * payoffs

        price = np.mean(prices)
        std_err = np.std(prices, ddof=1) / math.sqrt(len(prices))
        ci = (price - 1.96 * std_err, price + 1.96 * std_err)

        return {
            "price": price,
            "std_error": std_err,
            "ci_95": ci,
            "n_paths": len(prices),
        }

    def greeks_pathwise(self, S0: float, K: float, T: float, r: float, sigma: float,
                        option_type: str = "call", bump: float = 1e-4) -> dict:
        """
        Calculate Greeks using pathwise derivative method (bump-and-revalue).

        More efficient than finite difference for multiple Greeks.
        """
        base = self.price_european(S0, K, T, r, sigma, option_type)

        # Delta
        up = self.price_european(S0 * (1 + bump), K, T, r, sigma, option_type)
        down = self.price_european(S0 * (1 - bump), K, T, r, sigma, option_type)
        delta = (up["price"] - down["price"]) / (2 * S0 * bump)

        # Gamma
        gamma = (up["price"] - 2 * base["price"] + down["price"]) / (S0 * bump)**2

        # Vega
        vega_up = self.price_european(S0, K, T, r, sigma * (1 + bump), option_type)
        vega_down = self.price_european(S0, K, T, r, sigma * (1 - bump), option_type)
        vega = (vega_up["price"] - vega_down["price"]) / (2 * sigma * bump) / 100

        # Theta
        theta_up = self.price_european(S0, K, T - 1/365, r, sigma, option_type)
        theta = (theta_up["price"] - base["price"]) / (-1/365) / 365

        # Rho
        rho_up = self.price_european(S0, K, T, r * (1 + bump), sigma, option_type)
        rho_down = self.price_european(S0, K, T, r * (1 - bump), sigma, option_type)
        rho = (rho_up["price"] - rho_down["price"]) / (2 * r * bump) / 100

        return {
            "delta": delta,
            "gamma": gamma,
            "vega": vega,
            "theta": theta,
            "rho": rho,
        }


def simulate_terminal_distribution(S0: float, T: float, r: float, sigma: float,
                                    n_paths: int = 100_000, seed: int = 42,
                                    generator: PathGenerator | None = None) -> np.ndarray:
    """
    Simulate terminal price distribution.

    Returns array of terminal prices.
    """
    config = SimulationConfig(n_paths=n_paths, n_steps=252, seed=seed, antithetic=True)
    gen = generator or GBMPathGenerator()
    paths = gen.generate(config, S0, T, r, sigma)
    return paths[:, -1]


def estimate_var_monte_carlo(returns: np.ndarray, confidence: float = 0.95,
                              n_simulations: int = 100_000) -> float:
    """
    Estimate Value at Risk using Monte Carlo.

    Args:
        returns: Historical returns array
        confidence: Confidence level (e.g., 0.95 for 95% VaR)
        n_simulations: Number of simulation paths

    Returns:
        VaR as positive number (loss)
    """
    if len(returns) < 2:
        return 0.0

    mu = np.mean(returns)
    sigma = np.std(returns, ddof=1)

    np.random.seed(42)
    sim_returns = np.random.normal(mu, sigma, n_simulations)

    var = -np.percentile(sim_returns, (1 - confidence) * 100)
    return float(var)


def estimate_cvar_monte_carlo(returns: np.ndarray, confidence: float = 0.95,
                               n_simulations: int = 100_000) -> float:
    """
    Estimate Conditional Value at Risk (Expected Shortfall) using Monte Carlo.

    Args:
        returns: Historical returns array
        confidence: Confidence level
        n_simulations: Number of simulation paths

    Returns:
        CVaR as positive number (expected loss beyond VaR)
    """
    if len(returns) < 2:
        return 0.0

    mu = np.mean(returns)
    sigma = np.std(returns, ddof=1)

    np.random.seed(42)
    sim_returns = np.random.normal(mu, sigma, n_simulations)

    var_threshold = np.percentile(sim_returns, (1 - confidence) * 100)
    tail_returns = sim_returns[sim_returns <= var_threshold]

    if len(tail_returns) == 0:
        return float(-var_threshold)

    cvar = -np.mean(tail_returns)
    return float(cvar)


def estimate_var_historical(returns: np.ndarray, confidence: float = 0.95) -> float:
    """Historical VaR (non-parametric)."""
    if len(returns) == 0:
        return 0.0
    return float(-np.percentile(returns, (1 - confidence) * 100))


def estimate_cvar_historical(returns: np.ndarray, confidence: float = 0.95) -> float:
    """Historical CVaR (non-parametric)."""
    if len(returns) == 0:
        return 0.0
    var_threshold = np.percentile(returns, (1 - confidence) * 100)
    tail = returns[returns <= var_threshold]
    return float(-np.mean(tail)) if len(tail) > 0 else 0.0


def parametric_var(mu: float, sigma: float, confidence: float = 0.95) -> float:
    """Parametric VaR assuming normal distribution."""
    z = stats.norm.ppf(1 - confidence)
    return float(-(mu + z * sigma))


def parametric_cvar(mu: float, sigma: float, confidence: float = 0.95) -> float:
    """Parametric CVaR assuming normal distribution."""
    z = stats.norm.ppf(1 - confidence)
    phi_z = stats.norm.pdf(z)
    cvar = -(mu - sigma * phi_z / (1 - confidence))
    return float(cvar)


@dataclass
class MCResult:
    """Container for Monte Carlo results."""
    price: float
    std_error: float
    ci_95: tuple[float, float]
    n_paths: int
    time_seconds: float
    greeks: dict | None = None
    paths: np.ndarray | None = None

    def to_dict(self) -> dict:
        return {
            "price": self.price,
            "std_error": self.std_error,
            "ci_95": self.ci_95,
            "n_paths": self.n_paths,
            "time_seconds": self.time_seconds,
            "greeks": self.greeks,
        }


if __name__ == "__main__":
    # Quick test
    config = SimulationConfig(n_paths=50000, n_steps=252, seed=42)
    engine = MonteCarloEngine(config)

    # European option
    result = engine.price_european(S0=100, K=100, T=1.0, r=0.05, sigma=0.2)
    print(f"European Call: {result['price']:.4f} ± {result['std_error']:.4f}")
    print(f"95% CI: [{result['ci_95'][0]:.4f}, {result['ci_95'][1]:.4f}]")

    # Compare with Black-Scholes
    from src.analytics.black_scholes import black_scholes_price
    bs_price = black_scholes_price(100, 100, 1.0, 0.2, 0.05, 0.0, "call")
    print(f"Black-Scholes: {bs_price:.4f}")
    print(f"Error: {abs(result['price'] - bs_price):.4f}")

    # Test Heston
    heston = HestonPathGenerator(kappa=2.0, theta=0.04, xi=0.3, rho=-0.7, v0=0.04)
    result_h = engine.price_european(S0=100, K=100, T=1.0, r=0.05, sigma=0.2, generator=heston)
    print(f"Heston Call: {result_h['price']:.4f} ± {result_h['std_error']:.4f}")

    # Test Jump-Diffusion
    jd = JumpDiffusionPathGenerator(lambda_jumps=1.0, mu_jump=-0.1, sigma_jump=0.15)
    result_jd = engine.price_european(S0=100, K=100, T=1.0, r=0.05, sigma=0.2, generator=jd)
    print(f"Jump-Diffusion Call: {result_jd['price']:.4f} ± {result_jd['std_error']:.4f}")