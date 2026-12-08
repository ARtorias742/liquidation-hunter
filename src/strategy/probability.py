"""
Directional Probability Model & Trade Signal Generation.

Combines Hawkes intensities and OFI into a calibrated directional probability P(Up).
Emits trade signals only when all conditions are met:
1. cascade_ratio >= CASCADE_THRESHOLD
2. |OFI| >= OFI_THRESHOLD and agrees with liquidation direction
3. Expected edge |P(model) - P(implied)| > FEE_BUFFER + MIN_EDGE
4. Cooldown timer and daily drawdown kill-switch pass.
"""
from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from enum import Enum

import numpy as np

from src.config import get_settings
from src.signals.hawkes import DualHawkesTracker
from src.signals.ofi import OFIState


class SignalDirection(Enum):
    LONG = "LONG"   # Expect price to go UP
    SHORT = "SHORT"  # Expect price to go DOWN
    NONE = "NONE"


class SignalReason(Enum):
    """Reasons for signal emission or rejection."""
    CASCADE_THRESHOLD_MET = "cascade_threshold_met"
    CASCADE_THRESHOLD_NOT_MET = "cascade_threshold_not_met"
    OFI_THRESHOLD_MET = "ofi_threshold_met"
    OFI_THRESHOLD_NOT_MET = "ofi_threshold_not_met"
    OFI_DIRECTION_AGREES = "ofi_direction_agrees"
    OFI_DIRECTION_DISAGREES = "ofi_direction_disagrees"
    EDGE_SUFFICIENT = "edge_sufficient"
    EDGE_INSUFFICIENT = "edge_insufficient"
    COOLDOWN_ACTIVE = "cooldown_active"
    DAILY_DRAWDOWN_KILL = "daily_drawdown_kill"
    MAX_POSITIONS_REACHED = "max_positions_reached"
    KILL_SWITCH_ACTIVE = "kill_switch_active"
    POSITION_LIMIT_REACHED = "position_limit_reached"


@dataclass
class TradeSignal:
    """Generated trade signal with all diagnostic info."""
    symbol: str
    direction: SignalDirection
    probability_up: float
    cascade_ratio: float
    ofi: float
    lambda_long: float
    lambda_short: float
    lambda_net: float
    edge: float
    implied_prob: float
    timestamp_ns: int
    reasons: list[SignalReason] = field(default_factory=list)
    position_size_usdt: float = 0.0
    entry_price: float = 0.0

    def to_dict(self) -> dict:
        return {
            "symbol": self.symbol,
            "direction": self.direction.value,
            "probability_up": self.probability_up,
            "cascade_ratio": self.cascade_ratio,
            "ofi": self.ofi,
            "lambda_long": self.lambda_long,
            "lambda_short": self.lambda_short,
            "lambda_net": self.lambda_net,
            "edge": self.edge,
            "implied_prob": self.implied_prob,
            "timestamp_ns": self.timestamp_ns,
            "reasons": [r.value for r in self.reasons],
            "position_size_usdt": self.position_size_usdt,
            "entry_price": self.entry_price,
        }


@dataclass
class ModelParams:
    """Calibrated logistic model parameters for P(Up) = sigmoid(w0 + w1*x1 + w2*x2 + w3*x3)."""
    w0: float = 0.0       # Intercept
    w1: float = 1.0       # Weight for normalized lambda_net
    w2: float = 1.5       # Weight for normalized OFI
    w3: float = 0.5       # Weight for cascade_ratio (log-scaled)

    def to_array(self) -> np.ndarray:
        return np.array([self.w0, self.w1, self.w2, self.w3], dtype=np.float64)

    @classmethod
    def from_array(cls, arr: np.ndarray) -> ModelParams:
        return cls(w0=arr[0], w1=arr[1], w2=arr[2], w3=arr[3])


class ProbabilityModel:
    """
    Logistic model combining Hawkes and OFI features into P(Up).

    Features:
    - x1: normalized lambda_net = (lambda_short - lambda_long) / mu
    - x2: normalized OFI (z-scored or raw)
    - x3: log(cascade_ratio) = log(max(lambda_long, lambda_short) / mu)
    """

    def __init__(self, params: ModelParams | None = None):
        self.params = params or ModelParams()
        self._feature_means = np.zeros(3)
        self._feature_stds = np.ones(3)
        self._fitted = False

    def predict_proba(self, features: np.ndarray) -> float:
        """Predict P(Up) given feature vector [x1, x2, x3]."""
        if not self._fitted:
            # Use raw features if not fitted
            x = features
        else:
            # Standardize
            x = (features - self._feature_means) / (self._feature_stds + 1e-8)

        logit = self.params.w0 + self.params.w1 * x[0] + self.params.w2 * x[1] + self.params.w3 * x[2]
        return 1.0 / (1.0 + math.exp(-logit))

    def extract_features(
        self,
        tracker: DualHawkesTracker,
        ofi_state: OFIState | None,
    ) -> np.ndarray:
        """Extract model features from Hawkes tracker and OFI state."""
        lambda_long, lambda_short = tracker.get_intensities()
        mu = tracker.params.mu

        # Feature 1: normalized net intensity
        lambda_net = lambda_short - lambda_long
        x1 = lambda_net / mu if mu > 0 else 0.0

        # Feature 2: OFI (raw, already in [-1, 1])
        x2 = ofi_state.ofi_value if ofi_state else 0.0

        # Feature 3: log cascade ratio
        cascade_ratio = max(lambda_long, lambda_short) / mu if mu > 0 else 1.0
        x3 = math.log(max(cascade_ratio, 1.0))

        return np.array([x1, x2, x3], dtype=np.float64)

    def fit(self, X: np.ndarray, y: np.ndarray) -> None:
        """Calibrate model parameters using logistic regression (offline)."""
        from sklearn.linear_model import LogisticRegression

        # Standardize features
        self._feature_means = X.mean(axis=0)
        self._feature_stds = X.std(axis=0) + 1e-8
        X_std = (X - self._feature_means) / self._feature_stds

        # Fit logistic regression
        clf = LogisticRegression(penalty='l2', C=1.0, solver='lbfgs', max_iter=1000)
        clf.fit(X_std, y)

        self.params.w0 = float(clf.intercept_[0])
        self.params.w1, self.params.w2, self.params.w3 = clf.coef_[0]
        self._fitted = True


class SignalEngine:
    """
    Core signal generation engine.
    Evaluates all conditions and emits trade signals.
    """

    def __init__(
        self,
        settings=None,
        probability_model: ProbabilityModel | None = None,
    ):
        self.settings = settings or get_settings()
        self.model = probability_model or ProbabilityModel()

        # Risk state
        self._last_signal_time: dict[str, float] = {}  # symbol -> timestamp
        self._daily_pnl: float = 0.0
        self._daily_start_equity: float = 100000.0  # Default, updated from broker
        self._kill_switch_active: bool = False
        self._open_positions: dict[str, dict] = {}  # symbol -> position info

    def update_equity(self, equity: float) -> None:
        """Update equity for drawdown calculation."""
        if self._daily_start_equity == 0:
            self._daily_start_equity = equity
        self._daily_pnl = equity - self._daily_start_equity

    def check_kill_switch(self) -> bool:
        """Check if daily drawdown kill-switch should activate."""
        if self._daily_start_equity > 0:
            drawdown = -self._daily_pnl / self._daily_start_equity
            if drawdown >= self.settings.max_daily_drawdown:
                self._kill_switch_active = True
                return True
        self._kill_switch_active = False
        return False

    def is_kill_switch_active(self) -> bool:
        return self._kill_switch_active

    def reset_daily(self) -> None:
        """Reset daily stats (call at start of new trading day)."""
        self._daily_pnl = 0.0
        self._daily_start_equity = 0.0
        self._kill_switch_active = False

    def register_position(self, symbol: str, position_info: dict) -> None:
        """Register an open position."""
        self._open_positions[symbol] = position_info

    def unregister_position(self, symbol: str) -> None:
        """Unregister a closed position."""
        self._open_positions.pop(symbol, None)

    def get_open_position_count(self) -> int:
        return len(self._open_positions)

    def evaluate(
        self,
        symbol: str,
        tracker: DualHawkesTracker,
        ofi_state: OFIState | None,
        mid_price: float,
        implied_prob: float = 0.5,
        timestamp_ns: int | None = None,
    ) -> TradeSignal:
        """
        Evaluate all signal conditions and generate trade signal if warranted.

        Args:
            symbol: Trading symbol
            tracker: DualHawkesTracker for this symbol
            ofi_state: Current OFI state
            mid_price: Current mid price for position sizing
            implied_prob: Market-implied probability (from options/order book)
            timestamp_ns: Current timestamp (nanoseconds)

        Returns:
            TradeSignal (direction may be NONE if no signal)
        """
        timestamp = timestamp_ns or time.perf_counter_ns()
        reasons = []

        # 1. Check kill switch
        if self.check_kill_switch():
            return TradeSignal(
                symbol=symbol,
                direction=SignalDirection.NONE,
                probability_up=0.5,
                cascade_ratio=0.0,
                ofi=0.0,
                lambda_long=0.0,
                lambda_short=0.0,
                lambda_net=0.0,
                edge=0.0,
                implied_prob=implied_prob,
                timestamp_ns=timestamp,
                reasons=[SignalReason.KILL_SWITCH_ACTIVE],
            )

        # 2. Check max open positions
        if self.get_open_position_count() >= self.settings.max_open_positions:
            return TradeSignal(
                symbol=symbol,
                direction=SignalDirection.NONE,
                probability_up=0.5,
                cascade_ratio=0.0,
                ofi=0.0,
                lambda_long=0.0,
                lambda_short=0.0,
                lambda_net=0.0,
                edge=0.0,
                implied_prob=implied_prob,
                timestamp_ns=timestamp,
                reasons=[SignalReason.MAX_POSITIONS_REACHED],
            )

        # 3. Check cooldown
        last_signal = self._last_signal_time.get(symbol, 0)
        if timestamp - last_signal < self.settings.signal_cooldown_seconds * 1e9:
            return TradeSignal(
                symbol=symbol,
                direction=SignalDirection.NONE,
                probability_up=0.5,
                cascade_ratio=0.0,
                ofi=0.0,
                lambda_long=0.0,
                lambda_short=0.0,
                lambda_net=0.0,
                edge=0.0,
                implied_prob=implied_prob,
                timestamp_ns=timestamp,
                reasons=[SignalReason.COOLDOWN_ACTIVE],
            )

        # Get current values
        lambda_long, lambda_short = tracker.get_intensities()
        lambda_net = tracker.get_lambda_net()
        cascade_ratio = tracker.get_cascade_ratio()
        cascade_direction = tracker.get_cascade_direction()
        ofi = ofi_state.ofi_value if ofi_state else 0.0

        # 4. Check cascade threshold
        if cascade_ratio < self.settings.cascade_threshold:
            return TradeSignal(
                symbol=symbol,
                direction=SignalDirection.NONE,
                probability_up=0.5,
                cascade_ratio=cascade_ratio,
                ofi=ofi,
                lambda_long=lambda_long,
                lambda_short=lambda_short,
                lambda_net=lambda_net,
                edge=0.0,
                implied_prob=implied_prob,
                timestamp_ns=timestamp,
                reasons=[SignalReason.CASCADE_THRESHOLD_NOT_MET],
            )
        reasons.append(SignalReason.CASCADE_THRESHOLD_MET)

        # 5. Check OFI threshold
        if abs(ofi) < self.settings.ofi_threshold:
            return TradeSignal(
                symbol=symbol,
                direction=SignalDirection.NONE,
                probability_up=0.5,
                cascade_ratio=cascade_ratio,
                ofi=ofi,
                lambda_long=lambda_long,
                lambda_short=lambda_short,
                lambda_net=lambda_net,
                edge=0.0,
                implied_prob=implied_prob,
                timestamp_ns=timestamp,
                reasons=[SignalReason.OFI_THRESHOLD_NOT_MET] + reasons,
            )
        reasons.append(SignalReason.OFI_THRESHOLD_MET)

        # 6. Check OFI direction agreement with cascade
        # Cascade DOWN (long liqs dominate) -> expect price DOWN -> need negative OFI (sell pressure)
        # Cascade UP (short liqs dominate) -> expect price UP -> need positive OFI (buy pressure)
        if cascade_direction == "DOWN" and ofi >= 0 or cascade_direction == "UP" and ofi <= 0:
            return TradeSignal(
                symbol=symbol,
                direction=SignalDirection.NONE,
                probability_up=0.5,
                cascade_ratio=cascade_ratio,
                ofi=ofi,
                lambda_long=lambda_long,
                lambda_short=lambda_short,
                lambda_net=lambda_net,
                edge=0.0,
                implied_prob=implied_prob,
                timestamp_ns=timestamp,
                reasons=[SignalReason.OFI_DIRECTION_DISAGREES] + reasons,
            )
        reasons.append(SignalReason.OFI_DIRECTION_AGREES)

        # 7. Compute model probability
        features = self.model.extract_features(tracker, ofi_state)
        p_up = self.model.predict_proba(features)

        # 8. Check edge
        edge = abs(p_up - implied_prob) - self.settings.fee_buffer - self.settings.min_edge
        if edge <= 0:
            return TradeSignal(
                symbol=symbol,
                direction=SignalDirection.NONE,
                probability_up=p_up,
                cascade_ratio=cascade_ratio,
                ofi=ofi,
                lambda_long=lambda_long,
                lambda_short=lambda_short,
                lambda_net=lambda_net,
                edge=edge,
                implied_prob=implied_prob,
                timestamp_ns=timestamp,
                reasons=[SignalReason.EDGE_INSUFFICIENT] + reasons,
            )
        reasons.append(SignalReason.EDGE_SUFFICIENT)

        # All checks passed - generate signal
        direction = SignalDirection.LONG if cascade_direction == "UP" else SignalDirection.SHORT

        # Position sizing (Kelly-inspired, capped at max)
        kelly_fraction = edge  # Simplified Kelly
        position_usdt = min(
            self.settings.max_position_usdt,
            self.settings.max_position_usdt * kelly_fraction * 2  # Scale factor
        )

        signal = TradeSignal(
            symbol=symbol,
            direction=direction,
            probability_up=p_up,
            cascade_ratio=cascade_ratio,
            ofi=ofi,
            lambda_long=lambda_long,
            lambda_short=lambda_short,
            lambda_net=lambda_net,
            edge=edge,
            implied_prob=implied_prob,
            timestamp_ns=timestamp,
            reasons=reasons,
            position_size_usdt=position_usdt,
            entry_price=mid_price,
        )

        # Update cooldown
        self._last_signal_time[symbol] = timestamp

        return signal


def implied_probability_from_book(bids: list[list[float]], asks: list[list[float]]) -> float:
    """
    Estimate implied probability from order book imbalance (microprice).
    Returns P(Up) based on book pressure.
    """
    if not bids or not asks:
        return 0.5

    # Weighted mid-price using top 5 levels
    bid_vol = sum(q for _, q in bids[:5])
    ask_vol = sum(q for _, q in asks[:5])

    if bid_vol + ask_vol == 0:
        return 0.5

    # Simple book pressure
    return bid_vol / (bid_vol + ask_vol)