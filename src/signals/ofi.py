"""
Multi-Level Order Flow Imbalance (OFI) Calculator.

Computes OFI across top N bid/ask levels with exponentially decaying depth weights:
    OFI = (sum(w_i * Q_bid_i) - sum(w_i * Q_ask_i)) / (sum(w_i * Q_bid_i) + sum(w_i * Q_ask_i))

Where:
- w_i = exp(-depth_decay * i) for level i (0-indexed)
- Q_bid_i, Q_ask_i: quantities at level i

OFI ranges from -1 (pure sell pressure) to +1 (pure buy pressure).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from src.config import get_settings
from src.feeds.binance_ws import DepthEvent


@dataclass
class OFIConfig:
    """Configuration for OFI calculation."""
    levels: int = 10
    depth_decay: float = 0.3

    def __post_init__(self) -> None:
        if self.levels < 1:
            raise ValueError("levels must be >= 1")
        if self.depth_decay <= 0:
            raise ValueError("depth_decay must be positive")
        # Pre-compute weights
        self.weights = np.array([
            math.exp(-self.depth_decay * i) for i in range(self.levels)
        ], dtype=np.float64)
        # Normalize weights to sum to 1 for interpretability
        self.weights = self.weights / self.weights.sum()


@dataclass
class OFIState:
    """Current OFI state for a symbol."""
    symbol: str
    ofi_value: float = 0.0
    bid_quantities: list[float] = field(default_factory=list)
    ask_quantities: list[float] = field(default_factory=list)
    timestamp_exchange: int = 0
    timestamp_local: int = 0
    weight_sum_bid: float = 0.0
    weight_sum_ask: float = 0.0

    def to_dict(self) -> dict:
        return {
            "symbol": self.symbol,
            "ofi": self.ofi_value,
            "bid_quantities": self.bid_quantities,
            "ask_quantities": self.ask_quantities,
            "timestamp_exchange": self.timestamp_exchange,
            "timestamp_local": self.timestamp_local,
        }


class OFICalculator:
    """
    Multi-level OFI calculator with exponential depth weighting.

    Computes OFI on each depth update using the top N levels.
    O(N) per update where N = number of levels (default 10).
    """

    def __init__(self, config: OFIConfig | None = None):
        self.config = config or OFIConfig(
            levels=get_settings().ofi_levels,
            depth_decay=get_settings().ofi_depth_decay,
        )
        self._states: dict[str, OFIState] = {}
        self._weights = self.config.weights

    def update(self, depth_event: DepthEvent) -> OFIState:
        """Process a depth update and compute new OFI."""
        symbol = depth_event.symbol
        levels = min(self.config.levels, len(depth_event.bids), len(depth_event.asks))

        if levels == 0:
            return self._states.get(symbol, OFIState(symbol=symbol))

        # Extract quantities for top N levels
        bid_qtys = np.array([depth_event.bids[i][1] for i in range(levels)], dtype=np.float64)
        ask_qtys = np.array([depth_event.asks[i][1] for i in range(levels)], dtype=np.float64)

        # Use weights for available levels
        weights = self._weights[:levels]

        # Weighted sums
        weighted_bid = np.sum(weights * bid_qtys)
        weighted_ask = np.sum(weights * ask_qtys)

        # OFI formula
        total = weighted_bid + weighted_ask
        if total > 0:
            ofi = (weighted_bid - weighted_ask) / total
        else:
            ofi = 0.0

        # Update state
        state = OFIState(
            symbol=symbol,
            ofi_value=ofi,
            bid_quantities=bid_qtys.tolist(),
            ask_quantities=ask_qtys.tolist(),
            timestamp_exchange=depth_event.timestamp_exchange,
            timestamp_local=depth_event.timestamp_local,
            weight_sum_bid=float(weighted_bid),
            weight_sum_ask=float(weighted_ask),
        )
        self._states[symbol] = state

        return state

    def get_state(self, symbol: str) -> OFIState | None:
        """Get current OFI state for a symbol."""
        return self._states.get(symbol)

    def get_ofi(self, symbol: str) -> float:
        """Get current OFI value for a symbol."""
        state = self._states.get(symbol)
        return state.ofi_value if state else 0.0

    def get_all_ofi(self) -> dict[str, float]:
        """Get OFI values for all tracked symbols."""
        return {s: state.ofi_value for s, state in self._states.items()}

    def get_all_states(self) -> dict[str, OFIState]:
        """Get all OFI states."""
        return self._states.copy()

    def reset(self, symbol: str | None = None) -> None:
        """Reset OFI state for a symbol or all symbols."""
        if symbol:
            self._states.pop(symbol, None)
        else:
            self._states.clear()


def compute_ofi_from_snapshot(
    bids: list[list[float]],
    asks: list[list[float]],
    levels: int = 10,
    depth_decay: float = 0.3,
) -> tuple[float, float, float]:
    """
    Standalone OFI computation from order book snapshot.
    Returns (ofi, weighted_bid_sum, weighted_ask_sum).
    """
    levels = min(levels, len(bids), len(asks))
    if levels == 0:
        return 0.0, 0.0, 0.0

    weights = np.array([math.exp(-depth_decay * i) for i in range(levels)], dtype=np.float64)
    weights = weights / weights.sum()

    bid_qtys = np.array([bids[i][1] for i in range(levels)], dtype=np.float64)
    ask_qtys = np.array([asks[i][1] for i in range(levels)], dtype=np.float64)

    weighted_bid = np.sum(weights * bid_qtys)
    weighted_ask = np.sum(weights * ask_qtys)

    total = weighted_bid + weighted_ask
    ofi = (weighted_bid - weighted_ask) / total if total > 0 else 0.0

    return ofi, float(weighted_bid), float(weighted_ask)


def compute_ofi_delta(
    prev_bids: list[list[float]],
    prev_asks: list[list[float]],
    curr_bids: list[list[float]],
    curr_asks: list[list[float]],
    levels: int = 10,
    depth_decay: float = 0.3,
) -> float:
    """
    Compute OFI as the change in weighted quantities (alternative definition).
    This is the "true" OFI as defined in literature: change in bid qty - change in ask qty.
    """
    levels = min(levels, len(prev_bids), len(prev_asks), len(curr_bids), len(curr_asks))
    if levels == 0:
        return 0.0

    weights = np.array([math.exp(-depth_decay * i) for i in range(levels)], dtype=np.float64)

    prev_bid_qtys = np.array([prev_bids[i][1] for i in range(levels)], dtype=np.float64)
    prev_ask_qtys = np.array([prev_asks[i][1] for i in range(levels)], dtype=np.float64)
    curr_bid_qtys = np.array([curr_bids[i][1] for i in range(levels)], dtype=np.float64)
    curr_ask_qtys = np.array([curr_asks[i][1] for i in range(levels)], dtype=np.float64)

    delta_bid = np.sum(weights * (curr_bid_qtys - prev_bid_qtys))
    delta_ask = np.sum(weights * (curr_ask_qtys - prev_ask_qtys))

    total = abs(delta_bid) + abs(delta_ask)
    if total > 0:
        return (delta_bid - delta_ask) / total
    return 0.0


# =====================================================================
# Normalization Helpers
# =====================================================================

def normalize_ofi(
    ofi: float,
    lookback_window: list[float],
    min_periods: int = 50,
) -> float:
    """
    Normalize OFI using rolling statistics (z-score).
    Returns z-score clipped to [-5, 5] for stability.
    """
    if len(lookback_window) < min_periods:
        return 0.0

    arr = np.array(lookback_window[-min_periods:], dtype=np.float64)
    mean = arr.mean()
    std = arr.std()

    if std < 1e-10:
        return 0.0

    zscore = (ofi - mean) / std
    return float(np.clip(zscore, -5.0, 5.0))


def ofi_to_probability(ofi: float, temperature: float = 1.0) -> float:
    """
    Convert OFI to directional probability using sigmoid.
    P(Up) = 1 / (1 + exp(-temperature * OFI))
    """
    return 1.0 / (1.0 + math.exp(-temperature * ofi))