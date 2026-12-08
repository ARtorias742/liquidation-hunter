"""
Dual-sided Recursive Hawkes Process for Liquidation Cascade Detection.

Implements two separate O(1) recursive Hawkes intensity trackers per symbol:
- lambda_long: intensity of forced long liquidations (downward price pressure)
- lambda_short: intensity of forced short liquidations (upward price pressure)

Recursive update formula (O(1) per event):
    lambda(t_k) = mu + (lambda(t_{k-1}) - mu) * exp(-beta * dt) + alpha * size_weight

Where:
- mu: baseline intensity (events/second)
- alpha: excitation magnitude per unit size
- beta: decay rate (per second)
- dt: time since last event (seconds)
- size_weight: normalized notional of liquidation

Stationarity condition: alpha / beta < 1
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import numpy as np

from src.config import get_settings


@dataclass
class HawkesParams:
    """Hawkes process parameters with validation."""
    mu: float = 0.001
    alpha: float = 0.0005
    beta: float = 0.1

    def __post_init__(self) -> None:
        if self.mu <= 0:
            raise ValueError("mu must be positive")
        if self.alpha < 0:
            raise ValueError("alpha must be non-negative")
        if self.beta <= 0:
            raise ValueError("beta must be positive")
        if self.alpha / self.beta >= 1.0:
            raise ValueError(
                f"Stationarity violated: alpha/beta = {self.alpha/self.beta:.4f} >= 1.0"
            )

    @property
    def stationary_ratio(self) -> float:
        """Alpha/beta ratio (must be < 1 for stationarity)."""
        return self.alpha / self.beta

    @property
    def half_life(self) -> float:
        """Half-life of excitation decay in seconds."""
        return math.log(2) / self.beta

    def to_tuple(self) -> tuple[float, float, float]:
        return (self.mu, self.alpha, self.beta)

    @classmethod
    def from_tuple(cls, params: tuple[float, float, float]) -> HawkesParams:
        return cls(mu=params[0], alpha=params[1], beta=params[2])


@dataclass
class HawkesState:
    """Current state of a single Hawkes intensity tracker."""
    lambda_current: float
    last_event_time: float = 0.0  # Local monotonic time (perf_counter_ns)
    event_count: int = 0
    total_excitation: float = 0.0

    def reset(self, mu: float) -> None:
        """Reset to baseline intensity."""
        self.lambda_current = mu
        self.last_event_time = 0.0
        self.event_count = 0
        self.total_excitation = 0.0


class DualHawkesTracker:
    """
    Dual-sided Hawkes tracker for a single symbol.
    Maintains separate intensities for long and short liquidations.
    """

    def __init__(
        self,
        symbol: str,
        params: HawkesParams | None = None,
        settings: Any | None = None,
    ):
        self.symbol = symbol
        self.params = params or HawkesParams(
            mu=get_settings().hawkes_mu,
            alpha=get_settings().hawkes_alpha,
            beta=get_settings().hawkes_beta,
        )
        self.settings = settings or get_settings()

        # Two independent trackers
        self.long_state = HawkesState(lambda_current=self.params.mu)
        self.short_state = HawkesState(lambda_current=self.params.mu)

        # For cascade detection
        self._cascade_threshold = self.settings.cascade_threshold

    def update_long(self, timestamp_ns: int, size_weight: float) -> float:
        """
        Update long liquidation intensity (forced BUY liquidations = sell pressure).
        Returns updated lambda_long.
        """
        return self._update_state(self.long_state, timestamp_ns, size_weight)

    def update_short(self, timestamp_ns: int, size_weight: float) -> float:
        """
        Update short liquidation intensity (forced SELL liquidations = buy pressure).
        Returns updated lambda_short.
        """
        return self._update_state(self.short_state, timestamp_ns, size_weight)

    def _update_state(
        self,
        state: HawkesState,
        timestamp_ns: int,
        size_weight: float,
    ) -> float:
        """Core O(1) recursive Hawkes update."""
        current_time_sec = timestamp_ns / 1e9

        if state.last_event_time > 0:
            dt = current_time_sec - (state.last_event_time / 1e9)
            # Decay from previous intensity toward baseline
            decay_factor = math.exp(-self.params.beta * max(dt, 0))
            state.lambda_current = (
                self.params.mu
                + (state.lambda_current - self.params.mu) * decay_factor
                + self.params.alpha * size_weight
            )
        else:
            # First event
            state.lambda_current = self.params.mu + self.params.alpha * size_weight

        state.last_event_time = timestamp_ns
        state.event_count += 1
        state.total_excitation += self.params.alpha * size_weight

        return state.lambda_current

    def get_intensities(self) -> tuple[float, float]:
        """Get current (lambda_long, lambda_short)."""
        return (self.long_state.lambda_current, self.short_state.lambda_current)

    def get_lambda_net(self) -> float:
        """Net directional intensity: lambda_short - lambda_long.
        Positive = net upward pressure (more short liquidations).
        Negative = net downward pressure (more long liquidations).
        """
        return self.short_state.lambda_current - self.long_state.lambda_current

    def get_cascade_ratio(self) -> float:
        """Cascade ratio: max(lambda_long, lambda_short) / mu.
        Values >> 1 indicate cascade regime.
        """
        max_lambda = max(self.long_state.lambda_current, self.short_state.lambda_current)
        return max_lambda / self.params.mu if self.params.mu > 0 else 0.0

    def is_cascade(self) -> bool:
        """Check if cascade threshold is exceeded."""
        return self.get_cascade_ratio() >= self._cascade_threshold

    def get_cascade_direction(self) -> str | None:
        """Get cascade direction if in cascade regime."""
        if not self.is_cascade():
            return None
        if self.long_state.lambda_current > self.short_state.lambda_current:
            return "DOWN"  # Long liquidations dominate -> downward pressure
        return "UP"  # Short liquidations dominate -> upward pressure

    def decay_to_now(self, timestamp_ns: int) -> tuple[float, float]:
        """Apply time decay to both intensities without new events.
        Useful for getting current intensities at arbitrary times.
        """
        current_time_sec = timestamp_ns / 1e9

        for state in (self.long_state, self.short_state):
            if state.last_event_time > 0:
                dt = current_time_sec - (state.last_event_time / 1e9)
                if dt > 0:
                    decay_factor = math.exp(-self.params.beta * dt)
                    state.lambda_current = (
                        self.params.mu
                        + (state.lambda_current - self.params.mu) * decay_factor
                    )

        return self.get_intensities()

    def reset(self) -> None:
        """Reset both trackers to baseline."""
        self.long_state.reset(self.params.mu)
        self.short_state.reset(self.params.mu)

    def get_stats(self) -> dict:
        """Get diagnostic statistics."""
        return {
            "symbol": self.symbol,
            "lambda_long": self.long_state.lambda_current,
            "lambda_short": self.short_state.lambda_current,
            "lambda_net": self.get_lambda_net(),
            "cascade_ratio": self.get_cascade_ratio(),
            "cascade_direction": self.get_cascade_direction(),
            "long_events": self.long_state.event_count,
            "short_events": self.short_state.event_count,
            "params": {
                "mu": self.params.mu,
                "alpha": self.params.alpha,
                "beta": self.params.beta,
                "stationarity": self.params.stationary_ratio,
            },
        }


class MultiSymbolHawkes:
    """Manages Hawkes trackers for multiple symbols."""

    def __init__(self, symbols: list[str], params: HawkesParams | None = None):
        self.trackers: dict[str, DualHawkesTracker] = {
            symbol: DualHawkesTracker(symbol, params) for symbol in symbols
        }

    def get_tracker(self, symbol: str) -> DualHawkesTracker | None:
        return self.trackers.get(symbol)

    def update_long(self, symbol: str, timestamp_ns: int, size_weight: float) -> float:
        tracker = self.trackers.get(symbol)
        if tracker:
            return tracker.update_long(timestamp_ns, size_weight)
        return 0.0

    def update_short(self, symbol: str, timestamp_ns: int, size_weight: float) -> float:
        tracker = self.trackers.get(symbol)
        if tracker:
            return tracker.update_short(timestamp_ns, size_weight)
        return 0.0

    def get_all_intensities(self) -> dict[str, tuple[float, float]]:
        return {s: t.get_intensities() for s, t in self.trackers.items()}

    def get_all_lambda_net(self) -> dict[str, float]:
        return {s: t.get_lambda_net() for s, t in self.trackers.items()}

    def get_all_cascade_ratios(self) -> dict[str, float]:
        return {s: t.get_cascade_ratio() for s, t in self.trackers.items()}

    def get_cascade_alerts(self) -> list[dict]:
        """Get symbols currently in cascade regime."""
        alerts = []
        for symbol, tracker in self.trackers.items():
            if tracker.is_cascade():
                alerts.append({
                    "symbol": symbol,
                    "direction": tracker.get_cascade_direction(),
                    "cascade_ratio": tracker.get_cascade_ratio(),
                    "lambda_long": tracker.long_state.lambda_current,
                    "lambda_short": tracker.short_state.lambda_current,
                    "lambda_net": tracker.get_lambda_net(),
                })
        return alerts

    def decay_all(self, timestamp_ns: int) -> None:
        """Apply time decay to all trackers."""
        for tracker in self.trackers.values():
            tracker.decay_to_now(timestamp_ns)


# =====================================================================
# Exact (Brute-Force) Hawkes for Validation/Testing
# =====================================================================

def exact_hawkes_intensity(
    event_times: list[float],
    event_sizes: list[float],
    t: float,
    mu: float,
    alpha: float,
    beta: float,
) -> float:
    """
    Exact Hawkes intensity computation (O(n) per query).
    lambda(t) = mu + sum_{t_i < t} alpha * size_i * exp(-beta * (t - t_i))
    Used for validating the recursive O(1) implementation.
    """
    if not event_times:
        return mu

    intensity = mu
    for ti, size in zip(event_times, event_sizes):
        if ti < t:
            intensity += alpha * size * math.exp(-beta * (t - ti))
    return intensity


def validate_recursive_vs_exact(
    params: HawkesParams,
    event_times: list[float],
    event_sizes: list[float],
    tolerance: float = 1e-9,
) -> tuple[bool, float]:
    """
    Validate recursive O(1) implementation matches exact O(n) formula.
    Returns (passed, max_error).
    
    The recursive version computes intensity AFTER incorporating each event.
    The exact formula at time t computes intensity from events strictly before t.
    To compare, we check recursive intensity after event i matches exact at t_i + epsilon.
    """
    # Build recursive tracker
    state = HawkesState(lambda_current=params.mu)

    max_error = 0.0
    all_passed = True

    for i, (ti, size) in enumerate(zip(event_times, event_sizes)):
        # Update recursive (incorporates event i)
        timestamp_ns = int(ti * 1e9)
        recursive_lambda = _update_state_recursive(state, timestamp_ns, size, params)

        # Compute exact just after this event (t_i + epsilon)
        # This should include event i in the sum
        exact_lambda = exact_hawkes_intensity(
            event_times[:i+1], event_sizes[:i+1], ti + 1e-9, params.mu, params.alpha, params.beta
        )

        error = abs(recursive_lambda - exact_lambda)
        max_error = max(max_error, error)

        if error > tolerance:
            all_passed = False
            print(f"Mismatch at event {i}: recursive={recursive_lambda:.10f}, "
                  f"exact={exact_lambda:.10f}, error={error:.2e}")

    # Also verify decay between events matches
    for i in range(len(event_times) - 1):
        _ = event_times[i]
        t2 = event_times[i + 1]
        
        # Reset and run up to event i
        state = HawkesState(lambda_current=params.mu)
        for j in range(i + 1):
            _update_state_recursive(state, int(event_times[j] * 1e9), event_sizes[j], params)
        
        # Decay to just before next event
        recursive_decayed = state.lambda_current
        if state.last_event_time > 0:
            dt = t2 - 1e-9 - (state.last_event_time / 1e9)
            if dt > 0:
                decay_factor = math.exp(-params.beta * dt)
                recursive_decayed = params.mu + (recursive_decayed - params.mu) * decay_factor
        
        # Exact at t2 - epsilon
        exact_decayed = exact_hawkes_intensity(
            event_times[:i+1], event_sizes[:i+1], t2 - 1e-9, params.mu, params.alpha, params.beta
        )
        
        error = abs(recursive_decayed - exact_decayed)
        max_error = max(max_error, error)
        if error > tolerance:
            all_passed = False
            print(f"Decay mismatch between event {i} and {i+1}: "
                  f"recursive={recursive_decayed:.10f}, exact={exact_decayed:.10f}, error={error:.2e}")

    return all_passed, max_error


def _update_state_recursive(
    state: HawkesState,
    timestamp_ns: int,
    size_weight: float,
    params: HawkesParams,
) -> float:
    """Helper for validation."""
    current_time_sec = timestamp_ns / 1e9

    if state.last_event_time > 0:
        dt = current_time_sec - (state.last_event_time / 1e9)
        decay_factor = math.exp(-params.beta * max(dt, 0))
        state.lambda_current = (
            params.mu
            + (state.lambda_current - params.mu) * decay_factor
            + params.alpha * size_weight
        )
    else:
        state.lambda_current = params.mu + params.alpha * size_weight

    state.last_event_time = timestamp_ns
    return state.lambda_current


# =====================================================================
# MLE Calibration (offline)
# =====================================================================

def negative_log_likelihood(
    params: tuple[float, float, float],
    event_times: list[float],
    event_sizes: list[float],
    observation_window: float,
) -> float:
    """
    Negative log-likelihood for Hawkes process (for MLE calibration).
    L = -sum(log(lambda(t_i))) + integral_0^T lambda(t) dt

    For exponential kernel, the integral has closed form:
    integral = mu * T + sum(alpha * size_i / beta * (1 - exp(-beta * (T - t_i))))
    """
    mu, alpha, beta = params

    if mu <= 0 or alpha < 0 or beta <= 0 or alpha / beta >= 1.0:
        return 1e10  # Penalty for invalid params

    n_events = len(event_times)
    if n_events == 0:
        return mu * observation_window

    # Compute intensities at event times using exact formula
    log_likelihood = 0.0
    for i, (ti, size) in enumerate(zip(event_times, event_sizes)):
        lambda_ti = exact_hawkes_intensity(
            event_times[:i], event_sizes[:i], ti, mu, alpha, beta
        )
        if lambda_ti <= 0:
            return 1e10
        log_likelihood += math.log(lambda_ti)

    # Compute integral of intensity over observation window
    integral = mu * observation_window
    for ti, size in zip(event_times, event_sizes):
        if ti < observation_window:
            integral += (alpha * size / beta) * (1 - math.exp(-beta * (observation_window - ti)))

    return integral - log_likelihood


def calibrate_hawkes_mle(
    event_times: list[float],
    event_sizes: list[float],
    observation_window: float,
    initial_params: HawkesParams | None = None,
    bounds: list[tuple[float, float]] | None = None,
) -> HawkesParams:
    """
    Calibrate Hawkes parameters using MLE with L-BFGS-B optimization.

    Args:
        event_times: List of event timestamps (seconds)
        event_sizes: List of size weights for each event
        observation_window: Total observation time (seconds)
        initial_params: Starting parameters
        bounds: Parameter bounds [(mu_min, mu_max), (alpha_min, alpha_max), (beta_min, beta_max)]

    Returns:
        Calibrated HawkesParams
    """
    from scipy.optimize import minimize

    if initial_params is None:
        initial_params = HawkesParams()

    if bounds is None:
        bounds = [
            (1e-6, 1.0),      # mu
            (1e-6, 1.0),      # alpha
            (1e-3, 10.0),     # beta
        ]

    x0 = initial_params.to_tuple()

    result = minimize(
        negative_log_likelihood,
        x0,
        args=(event_times, event_sizes, observation_window),
        method="L-BFGS-B",
        bounds=bounds,
        options={"maxiter": 500, "ftol": 1e-8, "gtol": 1e-6},
    )

    if not result.success:
        print(f"Warning: Calibration did not converge: {result.message}")

    mu, alpha, beta = result.x

    # Enforce stationarity
    if alpha / beta >= 1.0:
        beta = alpha * 1.01  # Slightly increase beta to satisfy alpha/beta < 1

    return HawkesParams(mu=mu, alpha=alpha, beta=beta)


# =====================================================================
# Simulation Helper (for testing)
# =====================================================================

def simulate_hawkes(
    params: HawkesParams,
    duration: float,
    seed: int | None = None,
) -> tuple[list[float], list[float]]:
    """
    Simulate Hawkes process using Ogata's thinning algorithm.
    Returns (event_times, event_sizes).
    """
    if seed is not None:
        np.random.seed(seed)

    events = []
    sizes = []
    t = 0.0
    lambda_t = params.mu

    # Upper bound for thinning (conservative)
    lambda_max = params.mu + params.alpha * 10  # Assume max size weight ~10

    while t < duration:
        # Generate candidate from homogeneous Poisson with rate lambda_max
        u = np.random.uniform()
        t += -math.log(u) / lambda_max

        if t >= duration:
            break

        # Compute true intensity at t
        lambda_t = exact_hawkes_intensity(events, sizes, t, params.mu, params.alpha, params.beta)

        # Acceptance probability
        if np.random.uniform() < lambda_t / lambda_max:
            events.append(t)
            # Generate size weight (simplified: log-normal around 1.0)
            size = np.random.lognormal(mean=0.0, sigma=0.5)
            sizes.append(size)

            # Update lambda_max if needed
            lambda_max = max(lambda_max, lambda_t + params.alpha * size)

    return events, sizes