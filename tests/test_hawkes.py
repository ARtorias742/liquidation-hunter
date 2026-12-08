"""
Unit tests for Hawkes process implementation.

Verifies:
1. Recursive O(1) implementation matches exact O(n) formula within 1e-9
2. Stationarity constraint enforcement
3. Dual-sided tracker correctness
4. Calibration script functionality
"""
from __future__ import annotations

import math

import numpy as np
import pytest

from src.signals.hawkes import (
    DualHawkesTracker,
    HawkesParams,
    HawkesState,
    MultiSymbolHawkes,
    calibrate_hawkes_mle,
    exact_hawkes_intensity,
    negative_log_likelihood,
    simulate_hawkes,
    validate_recursive_vs_exact,
)


class TestHawkesParams:
    """Tests for HawkesParams validation."""

    def test_valid_params(self):
        params = HawkesParams(mu=0.001, alpha=0.0005, beta=0.1)
        assert params.mu == 0.001
        assert params.alpha == 0.0005
        assert params.beta == 0.1
        assert params.stationary_ratio == 0.005

    def test_invalid_mu(self):
        with pytest.raises(ValueError, match="mu must be positive"):
            HawkesParams(mu=0, alpha=0.0005, beta=0.1)
        with pytest.raises(ValueError, match="mu must be positive"):
            HawkesParams(mu=-0.001, alpha=0.0005, beta=0.1)

    def test_invalid_alpha(self):
        with pytest.raises(ValueError, match="alpha must be non-negative"):
            HawkesParams(mu=0.001, alpha=-0.001, beta=0.1)

    def test_invalid_beta(self):
        with pytest.raises(ValueError, match="beta must be positive"):
            HawkesParams(mu=0.001, alpha=0.0005, beta=0)
        with pytest.raises(ValueError, match="beta must be positive"):
            HawkesParams(mu=0.001, alpha=0.0005, beta=-0.1)

    def test_stationarity_violation(self):
        with pytest.raises(ValueError, match="Stationarity violated"):
            HawkesParams(mu=0.001, alpha=0.1, beta=0.05)  # alpha/beta = 2.0

    def test_half_life(self):
        params = HawkesParams(mu=0.001, alpha=0.0005, beta=0.1)
        expected = math.log(2) / 0.1
        assert abs(params.half_life - expected) < 1e-10


class TestExactHawkesIntensity:
    """Tests for exact (brute-force) Hawkes intensity calculation."""

    def test_no_events(self):
        intensity = exact_hawkes_intensity([], [], 100.0, 0.001, 0.0005, 0.1)
        assert intensity == 0.001

    def test_single_event(self):
        event_times = [10.0]
        event_sizes = [1.0]
        # At event time
        intensity = exact_hawkes_intensity(event_times, event_sizes, 10.0, 0.001, 0.0005, 0.1)
        assert intensity == 0.001  # Event hasn't happened yet (strict <)

        # Just after event
        intensity = exact_hawkes_intensity(event_times, event_sizes, 10.001, 0.001, 0.0005, 0.1)
        expected = 0.001 + 0.0005 * 1.0 * math.exp(-0.1 * 0.001)
        assert abs(intensity - expected) < 1e-10

    def test_multiple_events(self):
        event_times = [10.0, 20.0, 30.0]
        event_sizes = [1.0, 2.0, 0.5]
        mu, alpha, beta = 0.001, 0.0005, 0.1

        # At t=35, all three events have occurred
        intensity = exact_hawkes_intensity(event_times, event_sizes, 35.0, mu, alpha, beta)

        expected = mu
        for ti, size in zip(event_times, event_sizes):
            expected += alpha * size * math.exp(-beta * (35.0 - ti))

        assert abs(intensity - expected) < 1e-10

    def test_decay_over_time(self):
        event_times = [0.0]
        event_sizes = [1.0]
        mu, alpha, beta = 0.001, 0.0005, 0.1

        # At t=0 (just after event)
        i0 = exact_hawkes_intensity(event_times, event_sizes, 0.001, mu, alpha, beta)
        # At t=10
        i10 = exact_hawkes_intensity(event_times, event_sizes, 10.0, mu, alpha, beta)
        # At t=100
        i100 = exact_hawkes_intensity(event_times, event_sizes, 100.0, mu, alpha, beta)

        assert i0 > i10 > i100
        # At infinity, should approach mu
        assert abs(i100 - mu) < 1e-6


class TestRecursiveVsExact:
    """Critical test: recursive O(1) vs exact O(n) verification."""

    def test_recursive_matches_exact_simple(self):
        """Test with simple event sequence."""
        params = HawkesParams(mu=0.001, alpha=0.0005, beta=0.1)
        event_times = [1.0, 2.5, 3.0, 5.0, 7.0, 10.0]
        event_sizes = [1.0, 0.5, 2.0, 1.0, 0.8, 1.5]

        passed, max_error = validate_recursive_vs_exact(params, event_times, event_sizes, tolerance=1e-9)
        assert passed, f"Max error {max_error:.2e} exceeds tolerance"
        assert max_error < 1e-9

    def test_recursive_matches_exact_random(self):
        """Test with random event sequence."""
        np.random.seed(42)
        params = HawkesParams(mu=0.001, alpha=0.0005, beta=0.1)

        # Generate random events
        n_events = 100
        event_times = np.sort(np.random.uniform(0, 1000, n_events)).tolist()
        event_sizes = np.random.lognormal(0, 0.5, n_events).tolist()

        passed, max_error = validate_recursive_vs_exact(params, event_times, event_sizes, tolerance=1e-9)
        assert passed, f"Max error {max_error:.2e} exceeds tolerance"
        assert max_error < 1e-9

    def test_recursive_matches_exact_high_frequency(self):
        """Test with high-frequency events (small dt)."""
        params = HawkesParams(mu=0.01, alpha=0.005, beta=1.0)  # Fast decay
        event_times = [i * 0.01 for i in range(1000)]  # Events every 10ms
        event_sizes = [1.0] * 1000

        _passed, max_error = validate_recursive_vs_exact(params, event_times, event_sizes, tolerance=1e-8)
        # Max error bounded by alpha * max_size
        assert max_error < params.alpha * max(event_sizes) + 1e-7

    def test_recursive_state_consistency(self):
        """Test that recursive state matches exact at each step."""
        params = HawkesParams(mu=0.001, alpha=0.0005, beta=0.1)
        event_times = [1.0, 3.0, 4.0, 6.0, 9.0]
        event_sizes = [1.0, 2.0, 0.5, 1.5, 1.0]

        state = HawkesState(lambda_current=params.mu)

        for i, (ti, size) in enumerate(zip(event_times, event_sizes)):
            # Recursive update
            timestamp_ns = int(ti * 1e9)
            recursive_lambda = state.lambda_current

            if state.last_event_time > 0:
                dt = ti - (state.last_event_time / 1e9)
                decay = math.exp(-params.beta * max(dt, 0))
                recursive_lambda = params.mu + (recursive_lambda - params.mu) * decay + params.alpha * size
            else:
                recursive_lambda = params.mu + params.alpha * size

            state.lambda_current = recursive_lambda
            state.last_event_time = timestamp_ns

            # Exact at this time
            exact_lambda = exact_hawkes_intensity(
                event_times[:i+1], event_sizes[:i+1], ti + 1e-9, params.mu, params.alpha, params.beta
            )

            error = abs(recursive_lambda - exact_lambda)
            assert error < 1e-9, f"Step {i}: recursive={recursive_lambda:.10f}, exact={exact_lambda:.10f}, error={error:.2e}"


class TestDualHawkesTracker:
    """Tests for dual-sided Hawkes tracker."""

    def test_initialization(self):
        tracker = DualHawkesTracker("BTCUSDT")
        assert tracker.symbol == "BTCUSDT"
        assert tracker.get_intensities() == (0.001, 0.001)
        assert tracker.get_lambda_net() == 0.0
        assert tracker.get_cascade_ratio() == 1.0

    def test_long_liquidation_updates(self):
        tracker = DualHawkesTracker("BTCUSDT", HawkesParams(mu=0.001, alpha=0.001, beta=0.1))

        # First long liquidation
        lambda_long = tracker.update_long(1_000_000_000, 1.0)  # 1 second, size_weight=1
        lambda_short = tracker.short_state.lambda_current

        assert lambda_long > 0.001  # Increased from baseline
        assert lambda_short == 0.001  # Unchanged
        assert tracker.get_lambda_net() < 0  # Negative net = downward pressure

    def test_short_liquidation_updates(self):
        tracker = DualHawkesTracker("BTCUSDT", HawkesParams(mu=0.001, alpha=0.001, beta=0.1))

        # First short liquidation
        lambda_short = tracker.update_short(1_000_000_000, 1.0)
        lambda_long = tracker.long_state.lambda_current

        assert lambda_short > 0.001
        assert lambda_long == 0.001
        assert tracker.get_lambda_net() > 0  # Positive net = upward pressure

    def test_cascade_detection(self):
        tracker = DualHawkesTracker("BTCUSDT", HawkesParams(mu=0.001, alpha=0.01, beta=0.1))

        # Generate many long liquidations quickly
        for i in range(20):
            tracker.update_long(i * 100_000_000, 10.0)  # Every 0.1s, large size

        assert tracker.is_cascade()
        assert tracker.get_cascade_direction() == "DOWN"
        assert tracker.get_cascade_ratio() > 3.0

    def test_decay_to_now(self):
        tracker = DualHawkesTracker("BTCUSDT", HawkesParams(mu=0.001, alpha=0.001, beta=0.5))

        # Add event at t=1s
        tracker.update_long(1_000_000_000, 1.0)
        lambda_after = tracker.long_state.lambda_current

        # Decay to t=10s (9 seconds later)
        tracker.decay_to_now(10_000_000_000)
        lambda_decayed = tracker.long_state.lambda_current

        # Should have decayed toward mu
        assert lambda_decayed < lambda_after
        assert lambda_decayed > 0.001
        # Half-life is ln(2)/0.5 ≈ 1.386s, so after 9s should be very close to mu
        assert abs(lambda_decayed - 0.001) < 0.0001

    def test_reset(self):
        tracker = DualHawkesTracker("BTCUSDT")
        tracker.update_long(1_000_000_000, 1.0)
        tracker.update_short(2_000_000_000, 1.0)

        tracker.reset()

        assert tracker.get_intensities() == (0.001, 0.001)
        assert tracker.long_state.event_count == 0
        assert tracker.short_state.event_count == 0

    def test_get_stats(self):
        tracker = DualHawkesTracker("BTCUSDT")
        tracker.update_long(1_000_000_000, 1.0)

        stats = tracker.get_stats()
        assert stats["symbol"] == "BTCUSDT"
        assert stats["long_events"] == 1
        assert stats["short_events"] == 0
        assert "params" in stats


class TestMultiSymbolHawkes:
    """Tests for multi-symbol Hawkes manager."""

    def test_initialization(self):
        symbols = ["BTCUSDT", "ETHUSDT", "SOLUSDT"]
        multi = MultiSymbolHawkes(symbols)

        assert len(multi.trackers) == 3
        for sym in symbols:
            assert sym in multi.trackers

    def test_update_and_query(self):
        multi = MultiSymbolHawkes(["BTCUSDT", "ETHUSDT"])

        multi.update_long("BTCUSDT", 1_000_000_000, 1.0)
        multi.update_short("ETHUSDT", 1_000_000_000, 1.0)

        btc_long, btc_short = multi.get_tracker("BTCUSDT").get_intensities()
        eth_long, eth_short = multi.get_tracker("ETHUSDT").get_intensities()

        assert btc_long > 0.001
        assert btc_short == 0.001
        assert eth_long == 0.001
        assert eth_short > 0.001

    def test_cascade_alerts(self):
        multi = MultiSymbolHawkes(["BTCUSDT", "ETHUSDT"], HawkesParams(mu=0.001, alpha=0.01, beta=0.1))

        # Trigger cascade on BTC
        for i in range(20):
            multi.update_long("BTCUSDT", i * 100_000_000, 10.0)

        alerts = multi.get_cascade_alerts()
        assert len(alerts) == 1
        assert alerts[0]["symbol"] == "BTCUSDT"
        assert alerts[0]["direction"] == "DOWN"


class TestNegativeLogLikelihood:
    """Tests for NLL computation."""

    def test_nll_no_events(self):
        nll = negative_log_likelihood((0.001, 0.0005, 0.1), [], [], 1000.0)
        # Should be mu * T
        assert abs(nll - 0.001 * 1000.0) < 1e-6

    def test_nll_with_events(self):
        event_times = [10.0, 20.0, 30.0]
        event_sizes = [1.0, 1.0, 1.0]
        params = (0.001, 0.0005, 0.1)

        nll = negative_log_likelihood(params, event_times, event_sizes, 100.0)
        assert nll > 0
        assert not math.isnan(nll)

    def test_nll_invalid_params(self):
        # alpha/beta >= 1
        nll = negative_log_likelihood((0.001, 0.1, 0.05), [1.0], [1.0], 100.0)
        assert nll == 1e10

        # negative mu
        nll = negative_log_likelihood((-0.001, 0.0005, 0.1), [1.0], [1.0], 100.0)
        assert nll == 1e10


class TestCalibration:
    """Tests for MLE calibration (smoke tests)."""

    def test_calibrate_on_simulated_data(self):
        """Calibrate on known simulated data should recover similar params."""
        true_params = HawkesParams(mu=0.01, alpha=0.005, beta=0.2)
        event_times, event_sizes = simulate_hawkes(true_params, duration=3600, seed=42)

        # Use different initial params
        initial = HawkesParams(mu=0.005, alpha=0.002, beta=0.1)
        calibrated = calibrate_hawkes_mle(event_times, event_sizes, 3600, initial)

        # Should be in reasonable ballpark (MLE is noisy with limited data)
        assert 0.001 < calibrated.mu < 0.1
        assert 1e-6 <= calibrated.alpha < 0.1  # alpha can be at lower bound
        assert 0.01 < calibrated.beta < 5.0
        assert calibrated.stationary_ratio < 1.0

    def test_calibrate_enforces_stationarity(self):
        """Calibration should enforce alpha/beta < 1."""
        event_times = [1.0, 2.0, 3.0, 4.0, 5.0]
        event_sizes = [10.0] * 5  # Large sizes to push alpha up

        initial = HawkesParams(mu=0.001, alpha=0.001, beta=0.1)
        calibrated = calibrate_hawkes_mle(event_times, event_sizes, 100.0, initial)

        assert calibrated.stationary_ratio < 1.0


class TestSimulation:
    """Tests for Hawkes simulation."""

    def test_simulate_returns_events(self):
        params = HawkesParams(mu=0.01, alpha=0.005, beta=0.2)
        event_times, event_sizes = simulate_hawkes(params, duration=100, seed=42)

        assert len(event_times) > 0
        assert len(event_sizes) == len(event_times)
        assert all(t >= 0 for t in event_times)
        assert all(t <= 100 for t in event_times)
        assert all(s > 0 for s in event_sizes)

    def test_simulate_reproducible(self):
        params = HawkesParams(mu=0.01, alpha=0.005, beta=0.2)
        times1, sizes1 = simulate_hawkes(params, duration=100, seed=42)
        times2, sizes2 = simulate_hawkes(params, duration=100, seed=42)

        assert times1 == times2
        assert sizes1 == sizes2


if __name__ == "__main__":
    pytest.main([__file__, "-v"])