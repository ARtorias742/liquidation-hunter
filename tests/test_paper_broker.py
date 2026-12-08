"""
Unit tests for Paper Broker fill simulation and risk management.
"""
from __future__ import annotations

import os
import time
from unittest.mock import MagicMock

import pytest

from src.config import Settings
from src.execution.paper_broker import (
    BrokerState,
    OrderSide,
    PaperBroker,
    PositionSide,
)
from src.feeds.binance_ws import DepthEvent
from src.strategy.probability import SignalDirection, SignalReason, TradeSignal


@pytest.fixture(autouse=True)
def clean_db():
    """Clean database before each test."""
    db_path = "data/trades.db"
    if os.path.exists(db_path):
        os.remove(db_path)
    yield
    if os.path.exists(db_path):
        os.remove(db_path)


@pytest.fixture
def settings():
    """Test settings."""
    return Settings(
        execution_mode="paper",
        paper_latency_ms=0,  # No latency for tests
        taker_fee_rate=0.0005,
        max_position_usdt=5000,
        max_open_positions=3,
        signal_cooldown_seconds=0,
        max_daily_drawdown=0.05,
    )


@pytest.fixture
def broker(settings):
    """Create a paper broker instance."""
    return PaperBroker(initial_equity=100000.0, settings=settings)


@pytest.fixture
def sample_depth():
    """Sample depth event for testing."""
    return DepthEvent(
        symbol="BTCUSDT",
        bids=[
            [50000.0, 1.0],
            [49999.0, 2.0],
            [49998.0, 3.0],
            [49997.0, 4.0],
            [49996.0, 5.0],
        ] * 4,  # 20 levels
        asks=[
            [50001.0, 1.0],
            [50002.0, 2.0],
            [50003.0, 3.0],
            [50004.0, 4.0],
            [50005.0, 5.0],
        ] * 4,
        timestamp_exchange=int(time.time() * 1000),
        timestamp_local=time.perf_counter_ns(),
    )


class TestPaperBrokerBasics:
    """Basic broker functionality tests."""

    def test_initial_state(self, broker):
        assert broker.equity == 100000.0
        assert broker.get_equity() == 100000.0
        assert len(broker.positions) == 0
        assert len(broker.open_orders) == 0

    def test_update_market_data(self, broker, sample_depth):
        broker.update_market_data(sample_depth)
        mid = broker.get_mid_price("BTCUSDT")
        assert mid == 50000.5

        bid, ask = broker.get_best_bid_ask("BTCUSDT")
        assert bid == 50000.0
        assert ask == 50001.0

    def test_get_state(self, broker):
        state = broker.get_state()
        assert isinstance(state, BrokerState)
        assert state.equity == 100000.0
        assert state.total_trades == 0
        assert state.total_fees == 0.0


class TestBookSweepSimulation:
    """Tests for L2 book sweep fill simulation."""

    @pytest.mark.asyncio
    async def test_buy_sweep_single_level(self, broker, sample_depth):
        """Buy order fills against ask levels."""
        broker.update_market_data(sample_depth)
        broker.latency_ms = 0  # Instant fill

        signal = TradeSignal(
            symbol="BTCUSDT",
            direction=SignalDirection.LONG,
            probability_up=0.6,
            cascade_ratio=5.0,
            ofi=0.2,
            lambda_long=0.001,
            lambda_short=0.01,
            lambda_net=0.009,
            edge=0.01,
            implied_prob=0.5,
            timestamp_ns=time.perf_counter_ns(),
            reasons=[SignalReason.EDGE_SUFFICIENT],
            position_size_usdt=1000.0,  # Small size
            entry_price=50000.5,
        )

        fill = await broker.execute_signal(signal)

        assert fill is not None
        assert fill.side == OrderSide.BUY
        assert fill.symbol == "BTCUSDT"
        assert fill.price >= 50001.0  # Should be at or above best ask
        assert fill.quantity > 0
        assert fill.fee > 0

    @pytest.mark.asyncio
    async def test_sell_sweep_single_level(self, broker, sample_depth):
        """Sell order fills against bid levels."""
        broker.update_market_data(sample_depth)
        broker.latency_ms = 0

        signal = TradeSignal(
            symbol="BTCUSDT",
            direction=SignalDirection.SHORT,
            probability_up=0.4,
            cascade_ratio=5.0,
            ofi=-0.2,
            lambda_long=0.01,
            lambda_short=0.001,
            lambda_net=-0.009,
            edge=0.01,
            implied_prob=0.5,
            timestamp_ns=time.perf_counter_ns(),
            reasons=[SignalReason.EDGE_SUFFICIENT],
            position_size_usdt=1000.0,
            entry_price=50000.5,
        )

        fill = await broker.execute_signal(signal)

        assert fill is not None
        assert fill.side == OrderSide.SELL
        assert fill.price <= 50000.0  # Should be at or below best bid

    @pytest.mark.asyncio
    async def test_sweep_multiple_levels(self, broker):
        """Large order sweeps multiple book levels."""
        # Create book with known liquidity
        depth = DepthEvent(
            symbol="BTCUSDT",
            bids=[[50000.0 - i, 1.0] for i in range(20)],
            asks=[[50001.0 + i, 1.0] for i in range(20)],
            timestamp_exchange=int(time.time() * 1000),
            timestamp_local=time.perf_counter_ns(),
        )
        broker.update_market_data(depth)
        broker.latency_ms = 0

        # Buy 15 BTC (need to sweep 15 ask levels)
        signal = TradeSignal(
            symbol="BTCUSDT",
            direction=SignalDirection.LONG,
            probability_up=0.6,
            cascade_ratio=5.0,
            ofi=0.2,
            lambda_long=0.001,
            lambda_short=0.01,
            lambda_net=0.009,
            edge=0.01,
            implied_prob=0.5,
            timestamp_ns=time.perf_counter_ns(),
            reasons=[SignalReason.EDGE_SUFFICIENT],
            position_size_usdt=750000.0,  # 15 BTC * ~50000
            entry_price=50010.0,
        )

        fill = await broker.execute_signal(signal)

        assert fill is not None
        # Average price should be weighted across levels 50001-50015
        assert 50001.0 <= fill.price <= 50016.0
        assert abs(fill.quantity - 15.0) < 0.01

    @pytest.mark.asyncio
    async def test_insufficient_liquidity(self, broker):
        """Order larger than book liquidity fills what's available."""
        depth = DepthEvent(
            symbol="BTCUSDT",
            bids=[[50000.0, 1.0]] * 20,
            asks=[[50001.0, 1.0]] * 3,  # Only 3 BTC on ask side
            timestamp_exchange=int(time.time() * 1000),
            timestamp_local=time.perf_counter_ns(),
        )
        broker.update_market_data(depth)
        broker.latency_ms = 0

        signal = TradeSignal(
            symbol="BTCUSDT",
            direction=SignalDirection.LONG,
            probability_up=0.6,
            cascade_ratio=5.0,
            ofi=0.2,
            lambda_long=0.001,
            lambda_short=0.01,
            lambda_net=0.009,
            edge=0.01,
            implied_prob=0.5,
            timestamp_ns=time.perf_counter_ns(),
            reasons=[SignalReason.EDGE_SUFFICIENT],
            position_size_usdt=1000000.0,  # Way more than book
            entry_price=50000.5,
        )

        fill = await broker.execute_signal(signal)

        assert fill is not None
        assert fill.quantity == 3.0  # Only 3 BTC available

    @pytest.mark.asyncio
    async def test_no_book_data(self, broker):
        """Should return None when no book data."""
        signal = TradeSignal(
            symbol="BTCUSDT",
            direction=SignalDirection.LONG,
            probability_up=0.6,
            cascade_ratio=5.0,
            ofi=0.2,
            lambda_long=0.001,
            lambda_short=0.01,
            lambda_net=0.009,
            edge=0.01,
            implied_prob=0.5,
            timestamp_ns=time.perf_counter_ns(),
            reasons=[SignalReason.EDGE_SUFFICIENT],
            position_size_usdt=1000.0,
            entry_price=50000.0,
        )

        fill = await broker.execute_signal(signal)
        assert fill is None


class TestFeeCalculation:
    """Tests for fee deduction."""

    @pytest.mark.asyncio
    async def test_fee_deducted_from_equity(self, broker, sample_depth):
        broker.update_market_data(sample_depth)
        broker.latency_ms = 0

        initial_equity = broker.equity
        signal = TradeSignal(
            symbol="BTCUSDT",
            direction=SignalDirection.LONG,
            probability_up=0.6,
            cascade_ratio=5.0,
            ofi=0.2,
            lambda_long=0.001,
            lambda_short=0.01,
            lambda_net=0.009,
            edge=0.01,
            implied_prob=0.5,
            timestamp_ns=time.perf_counter_ns(),
            reasons=[SignalReason.EDGE_SUFFICIENT],
            position_size_usdt=10000.0,
            entry_price=50000.5,
        )

        fill = await broker.execute_signal(signal)

        expected_fee = fill.price * fill.quantity * 0.0005
        assert abs(fill.fee - expected_fee) < 0.01
        assert broker.equity == initial_equity - fill.fee

    @pytest.mark.asyncio
    async def test_fee_on_position_close(self, broker, sample_depth):
        """Fee should be deducted when closing position."""
        broker.update_market_data(sample_depth)
        broker.latency_ms = 0

        # Open position
        signal = TradeSignal(
            symbol="BTCUSDT",
            direction=SignalDirection.LONG,
            probability_up=0.6,
            cascade_ratio=5.0,
            ofi=0.2,
            lambda_long=0.001,
            lambda_short=0.01,
            lambda_net=0.009,
            edge=0.01,
            implied_prob=0.5,
            timestamp_ns=time.perf_counter_ns(),
            reasons=[SignalReason.EDGE_SUFFICIENT],
            position_size_usdt=10000.0,
            entry_price=50000.5,
        )
        await broker.execute_signal(signal)

        # Move price up for profit
        new_depth = DepthEvent(
            symbol="BTCUSDT",
            bids=[[51000.0, 10.0]] * 20,
            asks=[[51001.0, 10.0]] * 20,
            timestamp_exchange=int(time.time() * 1000),
            timestamp_local=time.perf_counter_ns(),
        )
        broker.update_market_data(new_depth)

        # Manually trigger take profit check
        pos = broker.positions["BTCUSDT"]
        pos.take_profit = 51000.0  # Will be hit

        closed = broker.update_positions()
        assert len(closed) == 1

        # Equity should include realized PnL minus exit fee
        pos = broker.positions["BTCUSDT"]
        assert not pos.is_open
        assert pos.realized_pnl > 0


class TestPositionManagement:
    """Tests for position tracking and SL/TP."""

    @pytest.mark.asyncio
    async def test_stop_loss_trigger(self, broker, sample_depth):
        """Stop loss should close position when hit."""
        broker.update_market_data(sample_depth)
        broker.latency_ms = 0

        signal = TradeSignal(
            symbol="BTCUSDT",
            direction=SignalDirection.LONG,
            probability_up=0.6,
            cascade_ratio=5.0,
            ofi=0.2,
            lambda_long=0.001,
            lambda_short=0.01,
            lambda_net=0.009,
            edge=0.01,
            implied_prob=0.5,
            timestamp_ns=time.perf_counter_ns(),
            reasons=[SignalReason.EDGE_SUFFICIENT],
            position_size_usdt=10000.0,
            entry_price=50000.5,
        )
        await broker.execute_signal(signal)

        # Price drops below stop loss (2% default = 49000)
        sl_depth = DepthEvent(
            symbol="BTCUSDT",
            bids=[[48900.0, 10.0]] * 20,
            asks=[[48901.0, 10.0]] * 20,
            timestamp_exchange=int(time.time() * 1000),
            timestamp_local=time.perf_counter_ns(),
        )
        broker.update_market_data(sl_depth)

        closed = broker.update_positions()
        assert len(closed) == 1
        assert closed[0][1] == "STOP_LOSS"

        pos = broker.positions["BTCUSDT"]
        assert not pos.is_open
        assert pos.realized_pnl < 0  # Loss

    @pytest.mark.asyncio
    async def test_take_profit_trigger(self, broker, sample_depth):
        """Take profit should close position when hit."""
        broker.update_market_data(sample_depth)
        broker.latency_ms = 0

        signal = TradeSignal(
            symbol="BTCUSDT",
            direction=SignalDirection.LONG,
            probability_up=0.6,
            cascade_ratio=5.0,
            ofi=0.2,
            lambda_long=0.001,
            lambda_short=0.01,
            lambda_net=0.009,
            edge=0.01,
            implied_prob=0.5,
            timestamp_ns=time.perf_counter_ns(),
            reasons=[SignalReason.EDGE_SUFFICIENT],
            position_size_usdt=10000.0,
            entry_price=50000.5,
        )
        await broker.execute_signal(signal)

        # Price rises above take profit (3% default = 51500)
        tp_depth = DepthEvent(
            symbol="BTCUSDT",
            bids=[[51600.0, 10.0]] * 20,
            asks=[[51601.0, 10.0]] * 20,
            timestamp_exchange=int(time.time() * 1000),
            timestamp_local=time.perf_counter_ns(),
        )
        broker.update_market_data(tp_depth)

        closed = broker.update_positions()
        assert len(closed) == 1
        assert closed[0][1] == "TAKE_PROFIT"

        pos = broker.positions["BTCUSDT"]
        assert not pos.is_open
        assert pos.realized_pnl > 0  # Profit

    @pytest.mark.asyncio
    async def test_short_position_sl_tp(self, broker, sample_depth):
        """Stop loss and take profit for short positions."""
        broker.update_market_data(sample_depth)
        broker.latency_ms = 0

        signal = TradeSignal(
            symbol="BTCUSDT",
            direction=SignalDirection.SHORT,
            probability_up=0.4,
            cascade_ratio=5.0,
            ofi=-0.2,
            lambda_long=0.01,
            lambda_short=0.001,
            lambda_net=-0.009,
            edge=0.01,
            implied_prob=0.5,
            timestamp_ns=time.perf_counter_ns(),
            reasons=[SignalReason.EDGE_SUFFICIENT],
            position_size_usdt=10000.0,
            entry_price=50000.5,
        )
        await broker.execute_signal(signal)

        # Short: SL above entry, TP below entry
        # Price rises -> hits SL (2% above = 51000)
        sl_depth = DepthEvent(
            symbol="BTCUSDT",
            bids=[[51100.0, 10.0]] * 20,
            asks=[[51101.0, 10.0]] * 20,
            timestamp_exchange=int(time.time() * 1000),
            timestamp_local=time.perf_counter_ns(),
        )
        broker.update_market_data(sl_depth)

        closed = broker.update_positions()
        assert len(closed) == 1
        assert closed[0][1] == "STOP_LOSS"

        pos = broker.positions["BTCUSDT"]
        assert pos.side == PositionSide.SHORT
        assert pos.realized_pnl < 0


class TestRiskManagement:
    """Tests for risk limits and kill switch."""

    @pytest.mark.asyncio
    async def test_max_open_positions(self, broker, sample_depth):
        """Should reject signals when max positions reached."""
        broker.update_market_data(sample_depth)
        broker.latency_ms = 0
        broker.settings.max_open_positions = 2

        # Open first position
        signal1 = TradeSignal(
            symbol="BTCUSDT",
            direction=SignalDirection.LONG,
            probability_up=0.6,
            cascade_ratio=5.0,
            ofi=0.2,
            lambda_long=0.001,
            lambda_short=0.01,
            lambda_net=0.009,
            edge=0.01,
            implied_prob=0.5,
            timestamp_ns=time.perf_counter_ns(),
            reasons=[SignalReason.EDGE_SUFFICIENT],
            position_size_usdt=1000.0,
            entry_price=50000.5,
        )
        await broker.execute_signal(signal1)

        # Open second position (different symbol)
        eth_depth = DepthEvent(
            symbol="ETHUSDT",
            bids=[[3000.0, 10.0]] * 20,
            asks=[[3001.0, 10.0]] * 20,
            timestamp_exchange=int(time.time() * 1000),
            timestamp_local=time.perf_counter_ns(),
        )
        broker.update_market_data(eth_depth)

        signal2 = TradeSignal(
            symbol="ETHUSDT",
            direction=SignalDirection.LONG,
            probability_up=0.6,
            cascade_ratio=5.0,
            ofi=0.2,
            lambda_long=0.001,
            lambda_short=0.01,
            lambda_net=0.009,
            edge=0.01,
            implied_prob=0.5,
            timestamp_ns=time.perf_counter_ns(),
            reasons=[SignalReason.EDGE_SUFFICIENT],
            position_size_usdt=1000.0,
            entry_price=3000.5,
        )
        await broker.execute_signal(signal2)

        # Third position should be rejected
        sol_depth = DepthEvent(
            symbol="SOLUSDT",
            bids=[[100.0, 100.0]] * 20,
            asks=[[101.0, 100.0]] * 20,
            timestamp_exchange=int(time.time() * 1000),
            timestamp_local=time.perf_counter_ns(),
        )
        broker.update_market_data(sol_depth)

        signal3 = TradeSignal(
            symbol="SOLUSDT",
            direction=SignalDirection.LONG,
            probability_up=0.6,
            cascade_ratio=5.0,
            ofi=0.2,
            lambda_long=0.001,
            lambda_short=0.01,
            lambda_net=0.009,
            edge=0.01,
            implied_prob=0.5,
            timestamp_ns=time.perf_counter_ns(),
            reasons=[SignalReason.EDGE_SUFFICIENT],
            position_size_usdt=1000.0,
            entry_price=100.5,
        )
        fill = await broker.execute_signal(signal3)
        assert fill is None

    @pytest.mark.asyncio
    async def test_position_already_open(self, broker, sample_depth):
        """Should reject signal if position already open for symbol."""
        broker.update_market_data(sample_depth)
        broker.latency_ms = 0

        signal = TradeSignal(
            symbol="BTCUSDT",
            direction=SignalDirection.LONG,
            probability_up=0.6,
            cascade_ratio=5.0,
            ofi=0.2,
            lambda_long=0.001,
            lambda_short=0.01,
            lambda_net=0.009,
            edge=0.01,
            implied_prob=0.5,
            timestamp_ns=time.perf_counter_ns(),
            reasons=[SignalReason.EDGE_SUFFICIENT],
            position_size_usdt=1000.0,
            entry_price=50000.5,
        )
        await broker.execute_signal(signal)

        # Second signal for same symbol
        fill = await broker.execute_signal(signal)
        assert fill is None

    @pytest.mark.asyncio
    async def test_daily_drawdown_kill_switch(self, broker):
        """Kill switch should activate on excessive drawdown."""
        from src.strategy.probability import SignalEngine
        engine = SignalEngine(broker.settings)
        engine.update_equity(94000.0)  # 6% drawdown > 5% limit
        engine._daily_start_equity = 100000.0

        assert engine.check_kill_switch() is True
        assert engine.is_kill_switch_active() is True

        # Signal should be rejected
        signal = engine.evaluate(
            symbol="BTCUSDT",
            tracker=MagicMock(),
            ofi_state=MagicMock(),
            mid_price=50000.0,
        )
        assert signal.direction == SignalDirection.NONE
        assert SignalReason.KILL_SWITCH_ACTIVE in signal.reasons

    @pytest.mark.asyncio
    async def test_cooldown_prevents_signals(self, broker):
        """Cooldown should prevent rapid signals."""
        from src.strategy.probability import SignalEngine
        engine = SignalEngine(broker.settings)
        engine.settings.signal_cooldown_seconds = 60
        engine.settings.ofi_threshold = 0.15  # Override for test

        tracker = MagicMock()
        tracker.get_intensities.return_value = (0.001, 0.01)
        tracker.get_lambda_net.return_value = 0.009
        tracker.get_cascade_ratio.return_value = 10.0
        tracker.get_cascade_direction.return_value = "UP"
        tracker.is_cascade.return_value = True
        tracker.params.mu = 0.001

        ofi_state = MagicMock()
        ofi_state.ofi_value = 0.2

        # First signal
        signal1 = engine.evaluate("BTCUSDT", tracker, ofi_state, 50000.0)
        assert signal1.direction == SignalDirection.LONG

        # Immediate second signal should be rejected
        signal2 = engine.evaluate("BTCUSDT", tracker, ofi_state, 50000.0)
        assert signal2.direction == SignalDirection.NONE
        assert SignalReason.COOLDOWN_ACTIVE in signal2.reasons


class TestDatabaseLogging:
    """Tests for SQLite logging."""

    @pytest.mark.asyncio
    async def test_logs_signal_and_fill(self, broker, sample_depth):
        """Signals and fills should be logged to database."""
        broker.update_market_data(sample_depth)
        broker.latency_ms = 0

        signal = TradeSignal(
            symbol="BTCUSDT",
            direction=SignalDirection.LONG,
            probability_up=0.6,
            cascade_ratio=5.0,
            ofi=0.2,
            lambda_long=0.001,
            lambda_short=0.01,
            lambda_net=0.009,
            edge=0.01,
            implied_prob=0.5,
            timestamp_ns=time.perf_counter_ns(),
            reasons=[SignalReason.EDGE_SUFFICIENT],
            position_size_usdt=1000.0,
            entry_price=50000.5,
        )
        await broker.execute_signal(signal)

        # Check database
        signals = broker.get_recent_signals(10)
        assert len(signals) >= 1
        assert signals[0]["symbol"] == "BTCUSDT"
        assert signals[0]["direction"] == "LONG"

        fills = broker.get_recent_fills(10)
        assert len(fills) >= 1
        assert fills[0]["symbol"] == "BTCUSDT"
        assert fills[0]["side"] == "BUY"

    @pytest.mark.asyncio
    async def test_logs_position_lifecycle(self, broker, sample_depth):
        """Position open/close should be logged."""
        broker.update_market_data(sample_depth)
        broker.latency_ms = 0

        signal = TradeSignal(
            symbol="BTCUSDT",
            direction=SignalDirection.LONG,
            probability_up=0.6,
            cascade_ratio=5.0,
            ofi=0.2,
            lambda_long=0.001,
            lambda_short=0.01,
            lambda_net=0.009,
            edge=0.01,
            implied_prob=0.5,
            timestamp_ns=time.perf_counter_ns(),
            reasons=[SignalReason.EDGE_SUFFICIENT],
            position_size_usdt=10000.0,
            entry_price=50000.5,
        )
        await broker.execute_signal(signal)

        # Close via TP
        tp_depth = DepthEvent(
            symbol="BTCUSDT",
            bids=[[52000.0, 10.0]] * 20,
            asks=[[52001.0, 10.0]] * 20,
            timestamp_exchange=int(time.time() * 1000),
            timestamp_local=time.perf_counter_ns(),
        )
        broker.update_market_data(tp_depth)
        broker.update_positions()

        # Check position history in DB
        import sqlite3
        with sqlite3.connect(broker._db_path) as conn:
            conn.row_factory = sqlite3.Row
            pos = conn.execute("SELECT * FROM positions WHERE symbol = 'BTCUSDT'").fetchone()
            assert pos is not None
            assert pos["is_open"] == 0
            assert pos["exit_reason"] == "TAKE_PROFIT"
            assert pos["realized_pnl"] > 0


class TestEquityCurve:
    """Tests for equity curve logging."""

    @pytest.mark.asyncio
    async def test_equity_curve_logging(self, broker):
        """Equity should be logged periodically."""
        broker.log_equity()

        curve = broker.get_equity_curve(10)
        assert len(curve) >= 1
        assert "equity" in curve[0]
        assert "daily_pnl" in curve[0]
        assert "drawdown" in curve[0]


class TestTradeStats:
    """Tests for trade statistics."""

    @pytest.mark.asyncio
    async def test_get_trade_stats(self, broker, sample_depth):
        """Trade stats should calculate correctly."""
        broker.update_market_data(sample_depth)
        broker.latency_ms = 0

        # Winning trade
        signal = TradeSignal(
            symbol="BTCUSDT",
            direction=SignalDirection.LONG,
            probability_up=0.6,
            cascade_ratio=5.0,
            ofi=0.2,
            lambda_long=0.001,
            lambda_short=0.01,
            lambda_net=0.009,
            edge=0.01,
            implied_prob=0.5,
            timestamp_ns=time.perf_counter_ns(),
            reasons=[SignalReason.EDGE_SUFFICIENT],
            position_size_usdt=10000.0,
            entry_price=50000.5,
        )
        await broker.execute_signal(signal)

        tp_depth = DepthEvent(
            symbol="BTCUSDT",
            bids=[[52000.0, 10.0]] * 20,
            asks=[[52001.0, 10.0]] * 20,
            timestamp_exchange=int(time.time() * 1000),
            timestamp_local=time.perf_counter_ns(),
        )
        broker.update_market_data(tp_depth)
        broker.update_positions()

        # Losing trade
        eth_depth = DepthEvent(
            symbol="ETHUSDT",
            bids=[[3000.0, 10.0]] * 20,
            asks=[[3001.0, 10.0]] * 20,
            timestamp_exchange=int(time.time() * 1000),
            timestamp_local=time.perf_counter_ns(),
        )
        broker.update_market_data(eth_depth)

        signal2 = TradeSignal(
            symbol="ETHUSDT",
            direction=SignalDirection.LONG,
            probability_up=0.6,
            cascade_ratio=5.0,
            ofi=0.2,
            lambda_long=0.001,
            lambda_short=0.01,
            lambda_net=0.009,
            edge=0.01,
            implied_prob=0.5,
            timestamp_ns=time.perf_counter_ns(),
            reasons=[SignalReason.EDGE_SUFFICIENT],
            position_size_usdt=10000.0,
            entry_price=3000.5,
        )
        await broker.execute_signal(signal2)

        sl_depth = DepthEvent(
            symbol="ETHUSDT",
            bids=[[2900.0, 10.0]] * 20,
            asks=[[2901.0, 10.0]] * 20,
            timestamp_exchange=int(time.time() * 1000),
            timestamp_local=time.perf_counter_ns(),
        )
        broker.update_market_data(sl_depth)
        broker.update_positions()

        stats = broker.get_trade_stats()
        assert stats["total_trades"] == 2
        assert stats["wins"] == 1
        assert stats["losses"] == 1
        assert stats["win_rate"] == 0.5
        assert stats["net_pnl"] != 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])