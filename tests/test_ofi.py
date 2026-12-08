"""
Unit tests for Order Flow Imbalance (OFI) calculation.
"""
from __future__ import annotations

import numpy as np
import pytest

from src.feeds.binance_ws import DepthEvent
from src.signals.ofi import (
    OFICalculator,
    OFIConfig,
    OFIState,
    compute_ofi_delta,
    compute_ofi_from_snapshot,
    normalize_ofi,
    ofi_to_probability,
)


class TestOFIConfig:
    """Tests for OFI configuration."""

    def test_default_config(self):
        config = OFIConfig()
        assert config.levels == 10
        assert config.depth_decay == 0.3
        assert len(config.weights) == 10
        assert abs(config.weights.sum() - 1.0) < 1e-10
        # Weights should decay exponentially
        assert config.weights[0] > config.weights[1] > config.weights[-1]

    def test_custom_config(self):
        config = OFIConfig(levels=5, depth_decay=0.5)
        assert config.levels == 5
        assert len(config.weights) == 5

    def test_invalid_levels(self):
        with pytest.raises(ValueError):
            OFIConfig(levels=0)
        with pytest.raises(ValueError):
            OFIConfig(levels=-1)

    def test_invalid_decay(self):
        with pytest.raises(ValueError):
            OFIConfig(depth_decay=0)
        with pytest.raises(ValueError):
            OFIConfig(depth_decay=-0.1)


class TestComputeOFIFromSnapshot:
    """Tests for standalone OFI computation."""

    def test_balanced_book(self):
        """Equal bid/ask quantities should give OFI = 0."""
        bids = [[100.0, 10.0]] * 10
        asks = [[101.0, 10.0]] * 10

        ofi, wb, wa = compute_ofi_from_snapshot(bids, asks, levels=10, depth_decay=0.3)
        assert abs(ofi) < 1e-10
        assert wb == wa

    def test_bid_heavy_book(self):
        """More bid quantity should give positive OFI."""
        bids = [[100.0, 20.0]] * 10
        asks = [[101.0, 10.0]] * 10

        ofi, wb, wa = compute_ofi_from_snapshot(bids, asks, levels=10, depth_decay=0.3)
        assert ofi > 0
        assert wb > wa

    def test_ask_heavy_book(self):
        """More ask quantity should give negative OFI."""
        bids = [[100.0, 10.0]] * 10
        asks = [[101.0, 20.0]] * 10

        ofi, wb, wa = compute_ofi_from_snapshot(bids, asks, levels=10, depth_decay=0.3)
        assert ofi < 0
        assert wb < wa

    def test_extreme_imbalance(self):
        """All bids, no asks -> OFI = 1."""
        bids = [[100.0, 10.0]] * 10
        asks = [[101.0, 0.0]] * 10

        ofi, _wb, _wa = compute_ofi_from_snapshot(bids, asks, levels=10, depth_decay=0.3)
        assert abs(ofi - 1.0) < 1e-10

    def test_no_liquidity(self):
        """Empty book -> OFI = 0."""
        bids = [[100.0, 0.0]] * 10
        asks = [[101.0, 0.0]] * 10

        ofi, _wb, _wa = compute_ofi_from_snapshot(bids, asks, levels=10, depth_decay=0.3)
        assert ofi == 0.0

    def test_fewer_levels_than_configured(self):
        """Should handle books with fewer levels."""
        bids = [[100.0, 10.0]] * 3
        asks = [[101.0, 5.0]] * 3

        ofi, _wb, _wa = compute_ofi_from_snapshot(bids, asks, levels=10, depth_decay=0.3)
        assert ofi > 0  # More bids


class TestComputeOFIDelta:
    """Tests for OFI delta (change in weighted quantities)."""

    def test_no_change(self):
        """No change in book -> OFI delta = 0."""
        bids = [[100.0, 10.0]] * 5
        asks = [[101.0, 10.0]] * 5

        ofi = compute_ofi_delta(bids, asks, bids, asks, levels=5, depth_decay=0.3)
        assert abs(ofi) < 1e-10

    def test_bid_increase(self):
        """Bid quantity increase -> positive OFI."""
        prev_bids = [[100.0, 10.0]] * 5
        prev_asks = [[101.0, 10.0]] * 5
        curr_bids = [[100.0, 20.0]] * 5
        curr_asks = [[101.0, 10.0]] * 5

        ofi = compute_ofi_delta(prev_bids, prev_asks, curr_bids, curr_asks, levels=5, depth_decay=0.3)
        assert ofi > 0

    def test_ask_increase(self):
        """Ask quantity increase -> negative OFI."""
        prev_bids = [[100.0, 10.0]] * 5
        prev_asks = [[101.0, 10.0]] * 5
        curr_bids = [[100.0, 10.0]] * 5
        curr_asks = [[101.0, 20.0]] * 5

        ofi = compute_ofi_delta(prev_bids, prev_asks, curr_bids, curr_asks, levels=5, depth_decay=0.3)
        assert ofi < 0


class TestOFICalculator:
    """Tests for OFICalculator class."""

    def setup_method(self):
        self.calc = OFICalculator(OFIConfig(levels=5, depth_decay=0.3))

    def test_update_creates_state(self):
        event = DepthEvent(
            symbol="BTCUSDT",
            bids=[[100.0, 10.0]] * 5,
            asks=[[101.0, 5.0]] * 5,
            timestamp_exchange=1000,
            timestamp_local=1_000_000_000,
        )

        state = self.calc.update(event)
        assert isinstance(state, OFIState)
        assert state.symbol == "BTCUSDT"
        assert state.ofi_value > 0  # More bids
        assert len(state.bid_quantities) == 5

    def test_get_state(self):
        event = DepthEvent(
            symbol="BTCUSDT",
            bids=[[100.0, 10.0]] * 5,
            asks=[[101.0, 5.0]] * 5,
            timestamp_exchange=1000,
            timestamp_local=1_000_000_000,
        )
        self.calc.update(event)

        state = self.calc.get_state("BTCUSDT")
        assert state is not None
        assert state.symbol == "BTCUSDT"

        # Non-existent symbol
        assert self.calc.get_state("ETHUSDT") is None

    def test_get_ofi(self):
        event = DepthEvent(
            symbol="BTCUSDT",
            bids=[[100.0, 10.0]] * 5,
            asks=[[101.0, 5.0]] * 5,
            timestamp_exchange=1000,
            timestamp_local=1_000_000_000,
        )
        self.calc.update(event)

        ofi = self.calc.get_ofi("BTCUSDT")
        assert ofi > 0

        # Non-existent
        assert self.calc.get_ofi("ETHUSDT") == 0.0

    def test_get_all_ofi(self):
        for sym in ["BTCUSDT", "ETHUSDT"]:
            event = DepthEvent(
                symbol=sym,
                bids=[[100.0, 10.0]] * 5,
                asks=[[101.0, 5.0]] * 5,
                timestamp_exchange=1000,
                timestamp_local=1_000_000_000,
            )
            self.calc.update(event)

        all_ofi = self.calc.get_all_ofi()
        assert len(all_ofi) == 2
        assert all_ofi["BTCUSDT"] > 0
        assert all_ofi["ETHUSDT"] > 0

    def test_reset(self):
        event = DepthEvent(
            symbol="BTCUSDT",
            bids=[[100.0, 10.0]] * 5,
            asks=[[101.0, 5.0]] * 5,
            timestamp_exchange=1000,
            timestamp_local=1_000_000_000,
        )
        self.calc.update(event)

        self.calc.reset("BTCUSDT")
        assert self.calc.get_state("BTCUSDT") is None

        self.calc.update(event)
        self.calc.reset()
        assert self.calc.get_state("BTCUSDT") is None

    def test_multiple_updates(self):
        """OFI should update with new depth events."""
        # Initial balanced
        event1 = DepthEvent(
            symbol="BTCUSDT",
            bids=[[100.0, 10.0]] * 5,
            asks=[[101.0, 10.0]] * 5,
            timestamp_exchange=1000,
            timestamp_local=1_000_000_000,
        )
        state1 = self.calc.update(event1)
        assert abs(state1.ofi_value) < 0.01

        # Bid heavy
        event2 = DepthEvent(
            symbol="BTCUSDT",
            bids=[[100.0, 20.0]] * 5,
            asks=[[101.0, 10.0]] * 5,
            timestamp_exchange=2000,
            timestamp_local=2_000_000_000,
        )
        state2 = self.calc.update(event2)
        assert state2.ofi_value > 0.2

        # Ask heavy
        event3 = DepthEvent(
            symbol="BTCUSDT",
            bids=[[100.0, 10.0]] * 5,
            asks=[[101.0, 20.0]] * 5,
            timestamp_exchange=3000,
            timestamp_local=3_000_000_000,
        )
        state3 = self.calc.update(event3)
        assert state3.ofi_value < -0.2


class TestNormalization:
    """Tests for OFI normalization."""

    def test_normalize_ofi_insufficient_data(self):
        """Should return 0 with insufficient lookback."""
        ofi = normalize_ofi(0.5, [0.1, 0.2], min_periods=10)
        assert ofi == 0.0

    def test_normalize_ofi_zscore(self):
        """Should compute z-score correctly."""
        lookback = [0.0] * 50  # Mean 0, std 0
        ofi = normalize_ofi(0.5, lookback, min_periods=10)
        assert ofi == 0.0  # Zero std -> 0

        # Need at least min_periods varying elements at the end
        lookback = [0.0] * 40 + [0.1] * 5 + [-0.1] * 5  # Last 10 vary, mean 0, std 0.1
        ofi = normalize_ofi(0.5, lookback, min_periods=10)
        # z = (0.5 - 0) / 0.1 = 5, clipped to 5
        assert abs(ofi - 5.0) < 1e-10

        ofi = normalize_ofi(-0.5, lookback, min_periods=10)
        assert abs(ofi + 5.0) < 1e-10

    def test_normalize_ofi_clipping(self):
        """Should clip at +/-5."""
        lookback = [0.0] * 50
        # This gives inf std, but with our code std=0 -> returns 0
        # Use varying data
        lookback = np.random.normal(0, 0.1, 100).tolist()
        ofi = normalize_ofi(10.0, lookback, min_periods=50)  # Extreme value
        assert ofi == 5.0  # Clipped


class TestOFIToProbability:
    """Tests for OFI to probability conversion."""

    def test_neutral_ofi(self):
        """OFI = 0 -> P(Up) = 0.5"""
        p = ofi_to_probability(0.0)
        assert abs(p - 0.5) < 1e-10

    def test_positive_ofi(self):
        """Positive OFI -> P(Up) > 0.5"""
        p = ofi_to_probability(0.5)
        assert p > 0.5

        p = ofi_to_probability(1.0)
        assert p > 0.7

    def test_negative_ofi(self):
        """Negative OFI -> P(Up) < 0.5"""
        p = ofi_to_probability(-0.5)
        assert p < 0.5

        p = ofi_to_probability(-1.0)
        assert p < 0.3

    def test_temperature(self):
        """Higher temperature -> more extreme probabilities."""
        p_low = ofi_to_probability(0.5, temperature=0.5)
        p_high = ofi_to_probability(0.5, temperature=2.0)
        assert p_high > p_low


if __name__ == "__main__":
    pytest.main([__file__, "-v"])