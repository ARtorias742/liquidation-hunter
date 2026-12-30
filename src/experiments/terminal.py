"""
Low-Latency Terminal for Trading Operations.

Features:
- Sub-millisecond order routing
- Real-time market data display
- Risk monitoring dashboard
- Strategy control panel
- Historical replay viewer
- LLM decision logging
- Benchmark testing suite
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
import time
import uuid
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any, Callable, Optional

import numpy as np

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from loguru import logger


class OrderSide(Enum):
    BUY = "BUY"
    SELL = "SELL"


class OrderType(Enum):
    MARKET = "MARKET"
    LIMIT = "LIMIT"
    STOP = "STOP"
    STOP_LIMIT = "STOP_LIMIT"
    IOC = "IOC"
    FOK = "FOK"


class OrderStatus(Enum):
    PENDING = "PENDING"
    SUBMITTED = "SUBMITTED"
    PARTIAL = "PARTIAL"
    FILLED = "FILLED"
    CANCELLED = "CANCELLED"
    REJECTED = "REJECTED"
    EXPIRED = "EXPIRED"


@dataclass
class Order:
    """Order representation."""
    symbol: str
    side: OrderSide
    quantity: float
    order_type: OrderType = OrderType.MARKET
    price: float | None = None
    stop_price: float | None = None
    client_order_id: str = field(default_factory=lambda: str(uuid.uuid4())[:8])
    exchange_order_id: str | None = None
    status: OrderStatus = OrderStatus.PENDING
    filled_quantity: float = 0.0
    avg_fill_price: float = 0.0
    commission: float = 0.0
    created_at: float = field(default_factory=time.perf_counter)
    updated_at: float = field(default_factory=time.perf_counter)
    metadata: dict = field(default_factory=dict)
    
    def to_dict(self) -> dict:
        return {
            "client_order_id": self.client_order_id,
            "exchange_order_id": self.exchange_order_id,
            "symbol": self.symbol,
            "side": self.side.value,
            "quantity": self.quantity,
            "order_type": self.order_type.value,
            "price": self.price,
            "stop_price": self.stop_price,
            "status": self.status.value,
            "filled_quantity": self.filled_quantity,
            "avg_fill_price": self.avg_fill_price,
            "commission": self.commission,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }


@dataclass
class Position:
    """Position representation."""
    symbol: str
    quantity: float = 0.0
    avg_entry_price: float = 0.0
    mark_price: float = 0.0
    unrealized_pnl: float = 0.0
    realized_pnl: float = 0.0
    margin_used: float = 0.0
    leverage: float = 1.0
    entry_time: float | None = None
    updated_at: float = field(default_factory=time.perf_counter)


@dataclass
class MarketData:
    """Market data snapshot."""
    symbol: str
    bid: float = 0.0
    ask: float = 0.0
    last: float = 0.0
    volume: float = 0.0
    open_interest: float = 0.0
    bid_size: float = 0.0
    ask_size: float = 0.0
    timestamp: float = field(default_factory=time.perf_counter)
    
    @property
    def mid(self) -> float:
        if self.bid > 0 and self.ask > 0:
            return (self.bid + self.ask) / 2
        return self.last
    
    @property
    def spread(self) -> float:
        return self.ask - self.bid
    
    @property
    def spread_bps(self) -> float:
        if self.mid > 0:
            return (self.spread / self.mid) * 10000
        return 0.0


@dataclass
class LLMDecision:
    """Log of LLM trading decision."""
    decision_id: str
    timestamp: float
    symbol: str
    decision: str  # BUY, SELL, HOLD, CLOSE
    confidence: float
    reasoning: str
    market_context: dict
    signal_data: dict
    risk_checks: dict
    executed: bool = False
    order_id: str | None = None
    outcome: str | None = None  # FILLED, REJECTED, CANCELLED, PARTIAL
    pnl: float | None = None


class LowLatencyTerminal:
    """
    Low-latency trading terminal with real-time capabilities.
    
    Features:
    - Order management (OMS)
    - Position management (PMS)
    - Risk management (RMS)
    - Market data handler
    - Strategy execution engine
    - LLM decision logging
    - Performance benchmarking
    """
    
    def __init__(
        self,
        symbols: list[str],
        initial_capital: float = 2000.0,
        max_position_pct: float = 0.10,
        max_daily_loss_pct: float = 0.03,
        max_open_positions: int = 3,
        latency_target_ms: float = 1.0,  # Sub-millisecond target
        log_dir: str = "terminal_logs",
    ):
        self.symbols = symbols
        self.initial_capital = initial_capital
        self.max_position_pct = max_position_pct
        self.max_daily_loss_pct = max_daily_loss_pct
        self.max_open_positions = max_open_positions
        self.latency_target_ms = latency_target_ms
        
        # State
        self.orders: dict[str, Order] = {}
        self.positions: dict[str, Position] = {}
        self.market_data: dict[str, MarketData] = {}
        self.equity_curve: deque = deque(maxlen=10000)
        self.daily_pnl = 0.0
        self.day_start_equity = initial_capital
        self.kill_switch_active = False
        
        # Latency tracking
        self.latency_samples: deque = deque(maxlen=10000)
        self.order_latencies: dict[str, float] = {}
        
        # LLM decision log
        self.llm_decisions: list[LLMDecision] = []
        self.decision_log_file = Path(log_dir) / f"llm_decisions_{datetime.now().strftime('%Y%m%d_%H%M%S')}.jsonl"
        self.decision_log_file.parent.mkdir(parents=True, exist_ok=True)
        
        # Callbacks
        self.on_order_update: Callable[[Order], None] | None = None
        self.on_position_update: Callable[[Position], None] = None
        self.on_market_data: Callable[[MarketData], None] = None
        self.on_risk_alert: Callable[[str, dict], None] = None
        
        # Benchmark mode
        self.benchmark_mode = False
        self.benchmark_results: list[dict] = []
        
        # Initialize market data
        for symbol in symbols:
            self.market_data[symbol] = MarketData(symbol=symbol)
    
    def update_market_data(self, data: MarketData):
        """Update market data with latency tracking."""
        start = time.perf_counter()
        
        if data.symbol in self.market_data:
            self.market_data[data.symbol] = data
            
            # Update position mark prices
            if data.symbol in self.positions:
                pos = self.positions[data.symbol]
                pos.mark_price = data.mid
                pos.unrealized_pnl = (data.mid - pos.avg_entry_price) * pos.quantity
                pos.updated_at = time.perf_counter()
                
                if self.on_position_update:
                    self.on_position_update(pos)
        
        latency_ms = (time.perf_counter() - start) * 1000
        self.latency_samples.append(latency_ms)
        
        if self.on_market_data:
            self.on_market_data(data)
    
    def place_order(
        self,
        symbol: str,
        side: OrderSide,
        quantity: float,
        order_type: OrderType = OrderType.MARKET,
        price: float | None = None,
        stop_price: float | None = None,
        llm_decision: LLMDecision | None = None,
    ) -> Order | None:
        """Place a new order with risk checks."""
        start = time.perf_counter()
        
        # Risk checks
        if self.kill_switch_active:
            logger.warning("Kill switch active - order rejected")
            return None
        
        # Check position limits
        if len([p for p in self.positions.values() if abs(p.quantity) > 0]) >= self.max_open_positions:
            if symbol not in self.positions or self.positions[symbol].quantity == 0:
                logger.warning(f"Max open positions reached - order rejected for {symbol}")
                return None
        
        # Check daily loss limit
        if self.daily_pnl <= -self.initial_capital * self.max_daily_loss_pct:
            self.kill_switch_active = True
            logger.error("Daily loss limit exceeded - kill switch activated")
            return None
        
        # Check position size
        max_position_value = self.initial_capital * self.max_position_pct
        mark_price = self.market_data.get(symbol, MarketData(symbol=symbol)).mid
        if mark_price > 0:
            position_value = quantity * mark_price
            if position_value > max_position_value:
                logger.warning(f"Position size exceeds limit: {position_value:.2f} > {max_position_value:.2f}")
                return None
        
        # Create order
        order = Order(
            symbol=symbol,
            side=side,
            quantity=quantity,
            order_type=order_type,
            price=price,
            stop_price=stop_price,
        )
        
        self.orders[order.client_order_id] = order
        
        # Simulate order submission latency
        latency_ms = (time.perf_counter() - start) * 1000
        self.order_latencies[order.client_order_id] = latency_ms
        
        # Link LLM decision
        if llm_decision:
            llm_decision.executed = True
            llm_decision.order_id = order.client_order_id
            self._log_llm_decision(llm_decision)
        
        # In paper/sim mode, fill immediately
        self._simulate_fill(order)
        
        return order
    
    def _simulate_fill(self, order: Order):
        """Simulate order fill (for paper trading)."""
        market = self.market_data.get(order.symbol)
        if not market or market.mid <= 0:
            order.status = OrderStatus.REJECTED
            return
        
        # Determine fill price
        if order.order_type == OrderType.MARKET:
            fill_price = market.ask if order.side == OrderSide.BUY else market.bid
        elif order.order_type == OrderType.LIMIT:
            if order.side == OrderSide.BUY and order.price and order.price >= market.ask:
                fill_price = order.price
            elif order.side == OrderSide.SELL and order.price and order.price <= market.bid:
                fill_price = order.price
            else:
                order.status = OrderStatus.PENDING
                return
        else:
            fill_price = market.mid
        
        # Apply slippage (1-5 bps)
        slippage_bps = np.random.uniform(1, 5)
        if order.side == OrderSide.BUY:
            fill_price *= (1 + slippage_bps / 10000)
        else:
            fill_price *= (1 - slippage_bps / 10000)
        
        # Fill
        order.status = OrderStatus.FILLED
        order.filled_quantity = order.quantity
        order.avg_fill_price = fill_price
        order.commission = fill_price * order.quantity * 0.0003  # 3 bps
        order.updated_at = time.perf_counter()
        
        # Update position
        self._update_position_from_fill(order)
        
        # Update equity
        self._update_equity(order)
        
        if self.on_order_update:
            self.on_order_update(order)
    
    def _update_position_from_fill(self, order: Order):
        """Update position from fill."""
        symbol = order.symbol
        qty = order.filled_quantity if order.side == OrderSide.BUY else -order.filled_quantity
        
        if symbol not in self.positions:
            self.positions[symbol] = Position(symbol=symbol, entry_time=time.perf_counter())
        
        pos = self.positions[symbol]
        
        if pos.quantity == 0:
            # New position
            pos.quantity = qty
            pos.avg_entry_price = order.avg_fill_price
            pos.entry_time = time.perf_counter()
        elif (pos.quantity > 0 and qty > 0) or (pos.quantity < 0 and qty < 0):
            # Adding to position
            total_qty = pos.quantity + qty
            pos.avg_entry_price = (pos.avg_entry_price * pos.quantity + order.avg_fill_price * qty) / total_qty
            pos.quantity = total_qty
        else:
            # Reducing/closing position
            close_qty = min(abs(pos.quantity), abs(qty))
            if (pos.quantity > 0 and qty < 0) or (pos.quantity < 0 and qty > 0):
                # Closing
                realized_pnl = (order.avg_fill_price - pos.avg_entry_price) * close_qty * (1 if pos.quantity > 0 else -1)
                pos.realized_pnl += realized_pnl - order.commission
                pos.quantity += qty
                
                if pos.quantity == 0:
                    pos.avg_entry_price = 0
                    pos.entry_time = None
            else:
                # Adding opposite side (shouldn't happen in normal flow)
                pos.quantity += qty
        
        pos.mark_price = self.market_data.get(symbol, MarketData(symbol=symbol)).mid
        pos.unrealized_pnl = (pos.mark_price - pos.avg_entry_price) * pos.quantity if pos.quantity != 0 else 0
        pos.updated_at = time.perf_counter()
        pos.margin_used = abs(pos.quantity) * pos.avg_entry_price * 0.1  # 10% margin
        
        if self.on_position_update:
            self.on_position_update(pos)
    
    def _update_equity(self, order: Order):
        """Update equity curve."""
        total_equity = self.initial_capital + self.daily_pnl
        for pos in self.positions.values():
            total_equity += pos.unrealized_pnl + pos.realized_pnl
        
        self.daily_pnl = total_equity - self.initial_capital
        
        equity_point = {
            "timestamp": time.perf_counter(),
            "equity": total_equity,
            "daily_pnl": self.daily_pnl,
            "drawdown": (total_equity - self.day_start_equity) / self.day_start_equity if self.day_start_equity > 0 else 0,
        }
        self.equity_curve.append(equity_point)
    
    def cancel_order(self, client_order_id: str) -> bool:
        """Cancel an order."""
        if client_order_id in self.orders:
            order = self.orders[client_order_id]
            if order.status in [OrderStatus.PENDING, OrderStatus.SUBMITTED, OrderStatus.PARTIAL]:
                order.status = OrderStatus.CANCELLED
                order.updated_at = time.perf_counter()
                if self.on_order_update:
                    self.on_order_update(order)
                return True
        return False
    
    def close_position(self, symbol: str, llm_decision: LLMDecision | None = None) -> Order | None:
        """Close a position."""
        if symbol not in self.positions:
            return None
        
        pos = self.positions[symbol]
        if pos.quantity == 0:
            return None
        
        side = OrderSide.SELL if pos.quantity > 0 else OrderSide.BUY
        quantity = abs(pos.quantity)
        
        return self.place_order(
            symbol=symbol,
            side=side,
            quantity=quantity,
            order_type=OrderType.MARKET,
            llm_decision=llm_decision,
        )
    
    def close_all_positions(self) -> list[Order]:
        """Close all open positions."""
        orders = []
        for symbol, pos in self.positions.items():
            if pos.quantity != 0:
                order = self.close_position(symbol)
                if order:
                    orders.append(order)
        return orders
    
    def get_account_summary(self) -> dict:
        """Get account summary."""
        total_unrealized = sum(p.unrealized_pnl for p in self.positions.values())
        total_realized = sum(p.realized_pnl for p in self.positions.values())
        total_margin = sum(p.margin_used for p in self.positions.values())
        total_equity = self.initial_capital + self.daily_pnl
        
        return {
            "initial_capital": self.initial_capital,
            "total_equity": total_equity,
            "daily_pnl": self.daily_pnl,
            "daily_pnl_pct": (self.daily_pnl / self.initial_capital) * 100 if self.initial_capital > 0 else 0,
            "unrealized_pnl": total_unrealized,
            "realized_pnl": total_realized,
            "total_margin_used": total_margin,
            "margin_available": total_equity - total_margin,
            "open_positions": len([p for p in self.positions.values() if p.quantity != 0]),
            "max_positions": self.max_open_positions,
            "kill_switch": self.kill_switch_active,
            "latency_avg_ms": np.mean(self.latency_samples) if self.latency_samples else 0,
            "latency_p99_ms": np.percentile(self.latency_samples, 99) if self.latency_samples else 0,
        }
    
    def get_position_summary(self) -> list[dict]:
        """Get all positions summary."""
        return [
            {
                "symbol": p.symbol,
                "quantity": p.quantity,
                "entry_price": p.avg_entry_price,
                "mark_price": p.mark_price,
                "unrealized_pnl": p.unrealized_pnl,
                "realized_pnl": p.realized_pnl,
                "margin_used": p.margin_used,
                "pnl_pct": (p.unrealized_pnl / (p.avg_entry_price * abs(p.quantity)) * 100) if p.quantity != 0 else 0,
            }
            for p in self.positions.values() if p.quantity != 0
        ]
    
    def log_llm_decision(
        self,
        symbol: str,
        decision: str,
        confidence: float,
        reasoning: str,
        market_context: dict,
        signal_data: dict,
        risk_checks: dict,
    ) -> LLMDecision:
        """Log an LLM trading decision."""
        llm_decision = LLMDecision(
            decision_id=str(uuid.uuid4())[:8],
            timestamp=time.perf_counter(),
            symbol=symbol,
            decision=decision,
            confidence=confidence,
            reasoning=reasoning,
            market_context=market_context,
            signal_data=signal_data,
            risk_checks=risk_checks,
        )
        
        self.llm_decisions.append(llm_decision)
        self._log_llm_decision(llm_decision)
        
        return llm_decision
    
    def _log_llm_decision(self, decision: LLMDecision):
        """Write LLM decision to log file."""
        try:
            with open(self.decision_log_file, 'a') as f:
                f.write(json.dumps({
                    "decision_id": decision.decision_id,
                    "timestamp": decision.timestamp,
                    "symbol": decision.symbol,
                    "decision": decision.decision,
                    "confidence": decision.confidence,
                    "reasoning": decision.reasoning,
                    "market_context": decision.market_context,
                    "signal_data": decision.signal_data,
                    "risk_checks": decision.risk_checks,
                    "executed": decision.executed,
                    "order_id": decision.order_id,
                    "outcome": decision.outcome,
                    "pnl": decision.pnl,
                }) + '\n')
        except Exception as e:
            logger.error(f"Failed to log LLM decision: {e}")
    
    def run_benchmark(self, num_orders: int = 10000) -> dict:
        """Run latency benchmark."""
        self.benchmark_mode = True
        self.benchmark_results = []
        
        symbols = self.symbols
        latencies = []
        
        # Warm up
        for _ in range(100):
            symbol = np.random.choice(symbols)
            self.place_order(symbol, OrderSide.BUY, 1, OrderType.MARKET)
        
        # Benchmark
        start = time.perf_counter()
        for i in range(num_orders):
            symbol = np.random.choice(symbols)
            order_start = time.perf_counter()
            self.place_order(symbol, OrderSide.BUY, 1, OrderType.MARKET)
            latencies.append((time.perf_counter() - order_start) * 1000)
        
        total_time = time.perf_counter() - start
        
        results = {
            "num_orders": num_orders,
            "total_time_seconds": total_time,
            "orders_per_second": num_orders / total_time,
            "latency_avg_ms": np.mean(latencies),
            "latency_median_ms": np.median(latencies),
            "latency_p95_ms": np.percentile(latencies, 95),
            "latency_p99_ms": np.percentile(latencies, 99),
            "latency_p999_ms": np.percentile(latencies, 99.9),
            "latency_max_ms": np.max(latencies),
            "latency_min_ms": np.min(latencies),
            "target_met": np.mean(latencies) < self.latency_target_ms,
        }
        
        self.benchmark_mode = False
        
        logger.info(f"Benchmark: {results['orders_per_second']:.0f} orders/sec, "
                   f"avg latency: {results['latency_avg_ms']:.3f}ms, "
                   f"p99: {results['latency_p99_ms']:.3f}ms")
        
        return results
    
    def save_state(self, filepath: Path):
        """Save terminal state."""
        state = {
            "timestamp": time.perf_counter(),
            "initial_capital": self.initial_capital,
            "positions": {s: p.__dict__ for s, p in self.positions.items()},
            "orders": {k: v.to_dict() for k, v in self.orders.items()},
            "equity_curve": list(self.equity_curve),
            "daily_pnl": self.daily_pnl,
            "kill_switch_active": self.kill_switch_active,
            "latency_stats": {
                "avg_ms": np.mean(self.latency_samples) if self.latency_samples else 0,
                "p99_ms": np.percentile(self.latency_samples, 99) if self.latency_samples else 0,
            },
        }
        
        filepath.parent.mkdir(parents=True, exist_ok=True)
        with open(filepath, 'w') as f:
            json.dump(state, f, indent=2, default=str)
    
    def load_state(self, filepath: Path):
        """Load terminal state."""
        with open(filepath, 'r') as f:
            state = json.load(f)
        
        self.initial_capital = state.get("initial_capital", self.initial_capital)
        self.daily_pnl = state.get("daily_pnl", 0)
        self.kill_switch_active = state.get("kill_switch_active", False)
        
        for symbol, pos_data in state.get("positions", {}).items():
            pos = Position(symbol=symbol)
            pos.__dict__.update(pos_data)
            self.positions[symbol] = pos
        
        for order_id, order_data in state.get("orders", {}).items():
            order = Order(
                symbol=order_data["symbol"],
                side=OrderSide(order_data["side"]),
                quantity=order_data["quantity"],
                order_type=OrderType(order_data["order_type"]),
                price=order_data.get("price"),
                stop_price=order_data.get("stop_price"),
            )
            order.__dict__.update(order_data)
            self.orders[order_id] = order
        
        self.equity_curve = deque(state.get("equity_curve", []), maxlen=10000)
    
    def export_llm_decisions(self, filepath: Path):
        """Export LLM decisions for analysis."""
        filepath.parent.mkdir(parents=True, exist_ok=True)
        
        with open(filepath, 'w') as f:
            for decision in self.llm_decisions:
                f.write(json.dumps({
                    "decision_id": decision.decision_id,
                    "timestamp": decision.timestamp,
                    "symbol": decision.symbol,
                    "decision": decision.decision,
                    "confidence": decision.confidence,
                    "reasoning": decision.reasoning,
                    "market_context": decision.market_context,
                    "signal_data": decision.signal_data,
                    "risk_checks": decision.risk_checks,
                    "executed": decision.executed,
                    "order_id": decision.order_id,
                    "outcome": decision.outcome,
                    "pnl": decision.pnl,
                }) + '\n')


class TerminalBenchmark:
    """Benchmark suite for terminal performance."""
    
    def __init__(self, terminal: LowLatencyTerminal):
        self.terminal = terminal
        self.results: list[dict] = []
    
    def run_full_benchmark(self) -> dict:
        """Run comprehensive benchmark suite."""
        logger.info("Starting full benchmark suite...")
        
        results = {
            "order_placement": self._benchmark_order_placement(),
            "market_data_update": self._benchmark_market_data(),
            "position_management": self._benchmark_position_mgmt(),
            "risk_checks": self._benchmark_risk_checks(),
            "llm_decision_logging": self._benchmark_llm_logging(),
            "memory_usage": self._benchmark_memory(),
            "concurrent_operations": self._benchmark_concurrency(),
        }
        
        # Overall score
        results["overall_score"] = self._calculate_score(results)
        results["timestamp"] = datetime.now().isoformat()
        
        self.results.append(results)
        
        # Save results
        self._save_results(results)
        
        return results
    
    def _benchmark_order_placement(self) -> dict:
        """Benchmark order placement latency."""
        latencies = []
        num_orders = 10000
        
        for i in range(num_orders):
            symbol = np.random.choice(self.terminal.symbols)
            start = time.perf_counter()
            self.terminal.place_order(symbol, OrderSide.BUY, 1, OrderType.MARKET)
            latencies.append((time.perf_counter() - start) * 1000)
        
        return {
            "operations": num_orders,
            "avg_ms": np.mean(latencies),
            "median_ms": np.median(latencies),
            "p95_ms": np.percentile(latencies, 95),
            "p99_ms": np.percentile(latencies, 99),
            "p999_ms": np.percentile(latencies, 99.9),
            "max_ms": np.max(latencies),
            "throughput_ops_sec": num_orders / (np.sum(latencies) / 1000),
        }
    
    def _benchmark_market_data(self) -> dict:
        """Benchmark market data update latency."""
        latencies = []
        num_updates = 100000
        
        for i in range(num_updates):
            symbol = np.random.choice(self.terminal.symbols)
            data = MarketData(
                symbol=symbol,
                bid=100.0 + np.random.normal(0, 0.1),
                ask=100.0 + np.random.normal(0, 0.1) + 0.05,
                last=100.0 + np.random.normal(0, 0.1),
                volume=np.random.randint(100, 10000),
                timestamp=time.perf_counter(),
            )
            start = time.perf_counter()
            self.terminal.update_market_data(data)
            latencies.append((time.perf_counter() - start) * 1000)
        
        return {
            "operations": num_updates,
            "avg_ms": np.mean(latencies),
            "median_ms": np.median(latencies),
            "p95_ms": np.percentile(latencies, 95),
            "p99_ms": np.percentile(latencies, 99),
            "throughput_ops_sec": num_updates / (np.sum(latencies) / 1000),
        }
    
    def _benchmark_position_mgmt(self) -> dict:
        """Benchmark position management operations."""
        latencies = []
        num_ops = 10000
        
        for i in range(num_ops):
            symbol = np.random.choice(self.terminal.symbols)
            start = time.perf_counter()
            _ = self.terminal.get_position_summary()
            latencies.append((time.perf_counter() - start) * 1000)
        
        return {
            "operations": num_ops,
            "avg_ms": np.mean(latencies),
            "median_ms": np.median(latencies),
            "p95_ms": np.percentile(latencies, 95),
            "throughput_ops_sec": num_ops / (np.sum(latencies) / 1000),
        }
    
    def _benchmark_risk_checks(self) -> dict:
        """Benchmark risk check latency."""
        latencies = []
        num_checks = 10000
        
        for i in range(num_checks):
            symbol = np.random.choice(self.terminal.symbols)
            start = time.perf_counter()
            # Simulate risk check
            _ = self.terminal.get_account_summary()
            latencies.append((time.perf_counter() - start) * 1000)
        
        return {
            "operations": num_checks,
            "avg_ms": np.mean(latencies),
            "median_ms": np.median(latencies),
            "p95_ms": np.percentile(latencies, 95),
            "throughput_ops_sec": num_checks / (np.sum(latencies) / 1000),
        }
    
    def _benchmark_llm_logging(self) -> dict:
        """Benchmark LLM decision logging."""
        latencies = []
        num_logs = 1000
        
        for i in range(num_logs):
            start = time.perf_counter()
            self.terminal.log_llm_decision(
                symbol=np.random.choice(self.terminal.symbols),
                decision="BUY",
                confidence=0.8,
                reasoning="Test",
                market_context={},
                signal_data={},
                risk_checks={},
            )
            latencies.append((time.perf_counter() - start) * 1000)
        
        return {
            "operations": num_logs,
            "avg_ms": np.mean(latencies),
            "median_ms": np.median(latencies),
            "p95_ms": np.percentile(latencies, 95),
            "throughput_ops_sec": num_logs / (np.sum(latencies) / 1000),
        }
    
    def _benchmark_memory(self) -> dict:
        """Benchmark memory usage."""
        import psutil
        import os
        
        process = psutil.Process(os.getpid())
        mem_before = process.memory_info().rss / 1024 / 1024  # MB
        
        # Create many objects
        for i in range(10000):
            self.terminal.place_order(
                np.random.choice(self.terminal.symbols),
                OrderSide.BUY, 1, OrderType.MARKET
            )
        
        mem_after = process.memory_info().rss / 1024 / 1024  # MB
        
        return {
            "memory_before_mb": mem_before,
            "memory_after_mb": mem_after,
            "memory_delta_mb": mem_after - mem_before,
            "orders_in_memory": len(self.terminal.orders),
            "positions_in_memory": len(self.terminal.positions),
        }
    
    def _benchmark_concurrency(self) -> dict:
        """Benchmark concurrent operations."""
        async def concurrent_orders(num_tasks: int):
            async def place_order_task():
                symbol = np.random.choice(self.terminal.symbols)
                self.terminal.place_order(symbol, OrderSide.BUY, 1, OrderType.MARKET)
            
            tasks = [place_order_task() for _ in range(num_tasks)]
            start = time.perf_counter()
            await asyncio.gather(*tasks)
            return time.perf_counter() - start
        
        # Run with different concurrency levels
        results = {}
        for num_tasks in [100, 500, 1000, 5000]:
            duration = asyncio.run(concurrent_orders(num_tasks))
            results[f"concurrent_{num_tasks}"] = {
                "duration_seconds": duration,
                "throughput_ops_sec": num_tasks / duration,
            }
        
        return results
    
    def _calculate_score(self, results: dict) -> float:
        """Calculate overall benchmark score (0-100)."""
        scores = []
        
        # Order placement score (target: <1ms avg)
        order_latency = results["order_placement"]["avg_ms"]
        order_score = max(0, 100 - order_latency * 20)  # 1ms = 80, 0.5ms = 90
        scores.append(order_score)
        
        # Market data score (target: <0.1ms avg)
        md_latency = results["market_data_update"]["avg_ms"]
        md_score = max(0, 100 - md_latency * 200)  # 0.1ms = 80
        scores.append(md_score)
        
        # Position management score
        pos_latency = results["position_management"]["avg_ms"]
        pos_score = max(0, 100 - pos_latency * 50)
        scores.append(pos_score)
        
        # Risk checks score
        risk_latency = results["risk_checks"]["avg_ms"]
        risk_score = max(0, 100 - risk_latency * 50)
        scores.append(risk_score)
        
        # LLM logging score
        llm_latency = results["llm_decision_logging"]["avg_ms"]
        llm_score = max(0, 100 - llm_latency * 10)
        scores.append(llm_score)
        
        # Concurrency score
        conc_score = min(100, results["concurrent_operations"].get("concurrent_1000", {}).get("throughput_ops_sec", 0) / 100)
        scores.append(conc_score)
        
        return np.mean(scores)
    
    def _save_results(self, results: dict):
        """Save benchmark results."""
        filepath = Path("terminal_logs") / f"benchmark_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        filepath.parent.mkdir(parents=True, exist_ok=True)
        
        with open(filepath, 'w') as f:
            json.dump(results, f, indent=2, default=str)
        
        logger.info(f"Benchmark results saved to {filepath}")
        logger.info(f"Overall Score: {results['overall_score']:.1f}/100")


# ============================================================================
# Text-based UI for Terminal
# ============================================================================

class TerminalUI:
    """Text-based UI for the trading terminal."""
    
    def __init__(self, terminal: LowLatencyTerminal):
        self.terminal = terminal
        self.running = False
    
    def run(self):
        """Run the terminal UI loop."""
        self.running = True
        
        print("\n" + "="*80)
        print("LIQUIDATION HUNTER - LOW LATENCY TRADING TERMINAL")
        print("="*80)
        print("Commands: [1] Account  [2] Positions  [3] Orders  [4] Market Data")
        print("          [5] Place Order  [6] Close Position  [7] Close All  [8] Benchmark")
        print("          [9] LLM Decisions  [0] Exit")
        print("="*80)
        
        while self.running:
            try:
                cmd = input("\n> ").strip()
                self._handle_command(cmd)
            except KeyboardInterrupt:
                print("\nShutting down...")
                self.running = False
            except EOFError:
                break
    
    def _handle_command(self, cmd: str):
        if cmd == "1" or cmd == "account":
            self._show_account()
        elif cmd == "2" or cmd == "positions":
            self._show_positions()
        elif cmd == "3" or cmd == "orders":
            self._show_orders()
        elif cmd == "4" or cmd == "market":
            self._show_market_data()
        elif cmd == "5" or cmd == "order":
            self._place_order_interactive()
        elif cmd == "6" or cmd == "close":
            self._close_position_interactive()
        elif cmd == "7" or cmd == "closeall":
            self._close_all()
        elif cmd == "8" or cmd == "benchmark":
            self._run_benchmark()
        elif cmd == "9" or cmd == "llm":
            self._show_llm_decisions()
        elif cmd == "0" or cmd == "exit" or cmd == "quit":
            self.running = False
        else:
            print("Unknown command. Use 0-9 or 'help'")
    
    def _show_account(self):
        summary = self.terminal.get_account_summary()
        print(f"\n{'='*60}")
        print(f"ACCOUNT SUMMARY")
        print(f"{'='*60}")
        print(f"Initial Capital:    ₹{summary['initial_capital']:,.2f}")
        print(f"Total Equity:       ₹{summary['total_equity']:,.2f}")
        print(f"Daily P&L:          ₹{summary['daily_pnl']:,.2f} ({summary['daily_pnl_pct']:+.2f}%)")
        print(f"Unrealized P&L:     ₹{summary['unrealized_pnl']:,.2f}")
        print(f"Realized P&L:       ₹{summary['realized_pnl']:,.2f}")
        print(f"Margin Used:        ₹{summary['total_margin_used']:,.2f}")
        print(f"Margin Available:   ₹{summary['margin_available']:,.2f}")
        print(f"Open Positions:     {summary['open_positions']}/{summary['max_positions']}")
        print(f"Kill Switch:        {'ACTIVE' if summary['kill_switch'] else 'INACTIVE'}")
        print(f"Avg Latency:        {summary['latency_avg_ms']:.3f}ms")
        print(f"P99 Latency:        {summary['latency_p99_ms']:.3f}ms")
    
    def _show_positions(self):
        positions = self.terminal.get_position_summary()
        print(f"\n{'='*80}")
        print(f"POSITIONS ({len(positions)} open)")
        print(f"{'='*80}")
        print(f"{'Symbol':<12} {'Qty':>8} {'Entry':>10} {'Mark':>10} {'Unrealized':>12} {'Realized':>10} {'P&L%':>8}")
        print(f"{'-'*80}")
        for p in positions:
            print(f"{p['symbol']:<12} {p['quantity']:>8.2f} {p['entry_price']:>10.2f} "
                  f"{p['mark_price']:>10.2f} {p['unrealized_pnl']:>+12.2f} "
                  f"{p['realized_pnl']:>+10.2f} {p['pnl_pct']:>+7.2f}%")
        if not positions:
            print("No open positions")
    
    def _show_orders(self):
        print(f"\n{'='*80}")
        print(f"ORDERS ({len(self.terminal.orders)} total)")
        print(f"{'='*80}")
        print(f"{'OrderID':<10} {'Symbol':<12} {'Side':>4} {'Qty':>8} {'Type':>8} {'Price':>10} {'Status':>10}")
        print(f"{'-'*80}")
        for order in list(self.terminal.orders.values())[-20:]:  # Last 20
            print(f"{order.client_order_id:<10} {order.symbol:<12} {order.side.value:>4} "
                  f"{order.quantity:>8.2f} {order.order_type.value:>8} "
                  f"{str(order.price) if order.price else 'MKT':>10} {order.status.value:>10}")
    
    def _show_market_data(self):
        print(f"\n{'='*80}")
        print(f"MARKET DATA")
        print(f"{'='*80}")
        print(f"{'Symbol':<12} {'Bid':>10} {'Ask':>10} {'Mid':>10} {'Spread(bps)':>10} {'Volume':>12}")
        print(f"{'-'*80}")
        for symbol in self.terminal.symbols[:20]:
            md = self.terminal.market_data.get(symbol)
            if md and md.mid > 0:
                print(f"{symbol:<12} {md.bid:>10.2f} {md.ask:>10.2f} {md.mid:>10.2f} "
                      f"{md.spread_bps:>10.1f} {md.volume:>12.0f}")
    
    def _place_order_interactive(self):
        try:
            symbol = input("Symbol: ").strip().upper()
            if symbol not in self.terminal.symbols:
                print(f"Symbol not in universe: {symbol}")
                return
            
            side = input("Side (BUY/SELL): ").strip().upper()
            if side not in ["BUY", "SELL"]:
                print("Invalid side")
                return
            
            quantity = float(input("Quantity: "))
            order_type = input("Type (MARKET/LIMIT): ").strip().upper() or "MARKET"
            
            price = None
            if order_type == "LIMIT":
                price = float(input("Price: "))
            
            order = self.terminal.place_order(
                symbol=symbol,
                side=OrderSide(side),
                quantity=quantity,
                order_type=OrderType(order_type),
                price=price,
            )
            
            if order:
                print(f"Order placed: {order.client_order_id} - {order.status.value}")
            else:
                print("Order rejected")
                
        except ValueError:
            print("Invalid input")
        except Exception as e:
            print(f"Error: {e}")
    
    def _close_position_interactive(self):
        symbol = input("Symbol to close: ").strip().upper()
        order = self.terminal.close_position(symbol)
        if order:
            print(f"Close order placed: {order.client_order_id} - {order.status.value}")
        else:
            print("No position to close or order rejected")
    
    def _close_all(self):
        orders = self.terminal.close_all_positions()
        print(f"Closed {len(orders)} positions")
        for o in orders:
            print(f"  {o.symbol}: {o.client_order_id} - {o.status.value}")
    
    def _run_benchmark(self):
        print("Running benchmark (this may take a while)...")
        results = self.terminal.run_benchmark(10000)
        print(f"\nBenchmark Results:")
        print(f"  Orders/sec:     {results['orders_per_second']:.0f}")
        print(f"  Avg Latency:    {results['latency_avg_ms']:.3f}ms")
        print(f"  P99 Latency:    {results['latency_p99_ms']:.3f}ms")
        print(f"  Target Met:     {'YES' if results['target_met'] else 'NO'}")
    
    def _show_llm_decisions(self):
        print(f"\n{'='*80}")
        print(f"LLM DECISIONS ({len(self.terminal.llm_decisions)} total)")
        print(f"{'='*80}")
        for d in self.terminal.llm_decisions[-10:]:
            print(f"  {d.decision_id} | {d.symbol} | {d.decision} | "
                  f"Conf: {d.confidence:.0%} | Exec: {d.executed} | {d.reasoning[:50]}...")


# ============================================================================
# Async Terminal Server (for web dashboard integration)
# ============================================================================

class AsyncTerminalServer:
    """Async server for terminal WebSocket connections."""
    
    def __init__(self, terminal: LowLatencyTerminal, host: str = "127.0.0.1", port: int = 8001):
        self.terminal = terminal
        self.host = host
        self.port = port
        self.clients: set = set()
    
    async def start(self):
        """Start WebSocket server."""
        import websockets
        
        async def handler(websocket):
            self.clients.add(websocket)
            try:
                await self._handle_client(websocket)
            finally:
                self.clients.remove(websocket)
        
        server = await websockets.serve(handler, self.host, self.port)
        logger.info(f"Terminal WebSocket server started on {self.host}:{self.port}")
        
        # Broadcast loop
        asyncio.create_task(self._broadcast_loop())
        
        await server.wait_closed()
    
    async def _handle_client(self, websocket):
        async for message in websocket:
            try:
                data = json.loads(message)
                await self._process_message(websocket, data)
            except Exception as e:
                logger.error(f"Client message error: {e}")
    
    async def _process_message(self, websocket, data: dict):
        msg_type = data.get("type")
        
        if msg_type == "get_account":
            await websocket.send(json.dumps({
                "type": "account",
                "data": self.terminal.get_account_summary(),
            }))
        elif msg_type == "get_positions":
            await websocket.send(json.dumps({
                "type": "positions",
                "data": self.terminal.get_position_summary(),
            }))
        elif msg_type == "get_market":
            await websocket.send(json.dumps({
                "type": "market",
                "data": {s: md.__dict__ for s, md in self.terminal.market_data.items()},
            }))
        elif msg_type == "place_order":
            order = self.terminal.place_order(
                symbol=data["symbol"],
                side=OrderSide(data["side"]),
                quantity=data["quantity"],
                order_type=OrderType(data.get("order_type", "MARKET")),
                price=data.get("price"),
            )
            await websocket.send(json.dumps({
                "type": "order_result",
                "data": order.to_dict() if order else {"error": "Order rejected"},
            }))
        elif msg_type == "close_position":
            order = self.terminal.close_position(data["symbol"])
            await websocket.send(json.dumps({
                "type": "order_result",
                "data": order.to_dict() if order else {"error": "No position"},
            }))
    
    async def _broadcast_loop(self):
        """Broadcast updates to all connected clients."""
        while True:
            if self.clients:
                # Broadcast account summary
                account_data = self.terminal.get_account_summary()
                message = json.dumps({"type": "account_update", "data": account_data})
                
                disconnected = set()
                for client in self.clients:
                    try:
                        await client.send(message)
                    except Exception:
                        disconnected.add(client)
                
                self.clients -= disconnected
            
            await asyncio.sleep(0.1)  # 10Hz updates


# ============================================================================
# Main entry point
# ============================================================================

def create_terminal(
    symbols: list[str],
    initial_capital: float = 2000.0,
    **kwargs,
) -> LowLatencyTerminal:
    """Factory function to create terminal."""
    return LowLatencyTerminal(symbols=symbols, initial_capital=initial_capital, **kwargs)


async def run_terminal_server(
    symbols: list[str],
    initial_capital: float = 2000.0,
    host: str = "127.0.0.1",
    port: int = 8001,
):
    """Run terminal with WebSocket server."""
    terminal = create_terminal(symbols, initial_capital)
    server = AsyncTerminalServer(terminal, host, port)
    await server.start()


if __name__ == "__main__":
    # Demo
    symbols = ["RELIANCE", "TCS", "HDFCBANK", "ICICIBANK", "INFY"]
    terminal = create_terminal(symbols, initial_capital=2000.0)
    
    # Run benchmark
    print("Running benchmark...")
    results = terminal.run_benchmark(10000)
    print(f"Score: {results['orders_per_second']:.0f} orders/sec")
    print(f"Avg latency: {results['latency_avg_ms']:.3f}ms")
    print(f"P99 latency: {results['latency_p99_ms']:.3f}ms")
    print(f"Target met: {results['target_met']}")
    
    # Run UI
    ui = TerminalUI(terminal)
    ui.run()