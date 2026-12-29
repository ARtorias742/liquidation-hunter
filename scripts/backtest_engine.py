#!/usr/bin/env python3
"""
Vectorized Backtesting Engine

High-performance backtesting with walk-forward validation, realistic fill simulation,
and comprehensive metrics. Designed for multi-asset, multi-strategy testing.
"""

import polars as pl
import numpy as np
import json
import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Callable, Any, Tuple
from enum import Enum
import warnings
warnings.filterwarnings("ignore")


class OrderSide(Enum):
    BUY = "BUY"
    SELL = "SELL"


class OrderType(Enum):
    MARKET = "MARKET"
    LIMIT = "LIMIT"
    STOP = "STOP"
    STOP_LIMIT = "STOP_LIMIT"


class OrderStatus(Enum):
    PENDING = "PENDING"
    FILLED = "FILLED"
    PARTIAL = "PARTIAL"
    CANCELLED = "CANCELLED"
    REJECTED = "REJECTED"


class FillModel(Enum):
    """Fill simulation models"""
    NEXT_OPEN = "next_open"          # Fill at next bar open (conservative)
    NEXT_CLOSE = "next_close"        # Fill at next bar close
    VWAP = "vwap"                    # Volume-weighted average price
    BOOK_SWEEP = "book_sweep"        # Simulate order book sweep
    MARKET_ON_CLOSE = "moc"          # Market on close


@dataclass
class Order:
    symbol: str
    side: OrderSide
    order_type: OrderType
    quantity: float
    price: Optional[float] = None      # Limit/stop price
    stop_price: Optional[float] = None # Stop trigger price
    timestamp: int = 0                  # Order timestamp (ns)
    order_id: str = ""
    strategy: str = ""
    fill_model: FillModel = FillModel.NEXT_OPEN
    time_in_force: str = "DAY"         # DAY, GTC, IOC, FOK


@dataclass
class Fill:
    order_id: str
    symbol: str
    side: OrderSide
    price: float
    quantity: float
    fee: float
    timestamp: int
    fill_model: FillModel
    slippage_bps: float


@dataclass
class Position:
    symbol: str
    side: str  # LONG, SHORT
    quantity: float
    entry_price: float
    entry_time: int
    stop_loss: Optional[float] = None
    take_profit: Optional[float] = None
    unrealized_pnl: float = 0.0
    realized_pnl: float = 0.0


@dataclass
class Trade:
    trade_id: str
    symbol: str
    side: str
    entry_price: float
    exit_price: float
    quantity: float
    entry_time: int
    exit_time: int
    pnl: float
    pnl_pct: float
    fees: float
    exit_reason: str
    hold_seconds: int


@dataclass
class BacktestConfig:
    initial_capital: float = 100000.0
    commission_bps: float = 2.0        # Commission in basis points
    slippage_bps: float = 1.0          # Base slippage in bps
    max_positions: int = 10
    max_position_pct: float = 0.20     # Max 20% per position
    max_sector_pct: float = 0.30       # Max sector exposure
    max_drawdown_pct: float = 0.10     # Kill switch at 10% DD
    max_leverage: float = 1.0          # No leverage by default
    fill_model: FillModel = FillModel.NEXT_OPEN
    min_trade_size: float = 100.0      # Minimum trade size
    max_trade_size: float = 10000.0    # Max trade size
    allow_short: bool = True
    margin_requirement: float = 1.0    # 100% margin (no leverage)


@dataclass
class BacktestResult:
    config: BacktestConfig
    start_time: str
    end_time: str
    duration_days: float
    
    # Portfolio metrics
    initial_capital: float
    final_capital: float
    total_return: float
    total_return_pct: float
    annualized_return: float
    
    # Trade metrics
    total_trades: int
    winning_trades: int
    losing_trades: int
    win_rate: float
    avg_win: float
    avg_loss: float
    profit_factor: float
    expectancy: float
    
    # Risk metrics
    max_drawdown: float
    max_drawdown_pct: float
    max_drawdown_duration: int
    sharpe_ratio: float
    sortino_ratio: float
    calmar_ratio: float
    max_consecutive_wins: int
    max_consecutive_losses: int
    
    # Trade analysis
    avg_hold_time: float
    avg_bars_in_trade: float
    avg_win_hold: float
    avg_loss_hold: float
    
    # Trade list
    trades: List[Dict] = field(default_factory=list)
    
    # Equity curve
    equity_curve: List[Tuple[int, float]] = field(default_factory=list)
    
    # Monthly returns
    monthly_returns: Dict[str, float] = field(default_factory=dict)
    
    # Drawdown periods
    drawdown_periods: List[Dict] = field(default_factory=list)


class BacktestEngine:
    """
    High-performance vectorized backtesting engine.
    Supports multi-symbol, multi-strategy backtesting with realistic fills.
    """
    
    def __init__(self, config: BacktestConfig):
        self.config = config
        self.data: Dict[str, pl.DataFrame] = {}
        self.current_capital = config.initial_capital
        self.positions: Dict[str, Position] = {}
        self.open_orders: Dict[str, Order] = {}
        self.closed_trades: List[Trade] = []
        self.equity_curve: List[Tuple[int, float]] = []
        self.current_time = 0
        self.daily_high_water_mark = config.initial_capital
        self.kill_switch_triggered = False
        
        # Stats
        self.total_fees = 0.0
        self.total_slippage = 0.0
    
    def add_data(self, symbol: str, data: pl.DataFrame):
        """Add historical data for a symbol.
        
        DataFrame must have columns: timestamp, open, high, low, close, volume
        """
        df = data.sort("timestamp")
        # Ensure required columns
        required = ["timestamp", "open", "high", "low", "close", "volume"]
        for col in required:
            if col not in data.columns:
                raise ValueError(f"Missing required column: {col}")
        
        self.data[symbol] = data
        print(f"Added {len(data)} bars for {symbol}")
    
    def run(self, strategy_fn: Callable) -> BacktestResult:
        """
        Run backtest with given strategy function.
        
        Strategy function signature:
            strategy_fn(engine: BacktestEngine, data: Dict[str, pl.DataFrame], current_idx: int)
        
        Should call engine.place_order() to generate orders.
        """
        # Align all data to common timeline
        self._align_data()
        
        # Get unified timeline
        all_timestamps = set()
        for df in self.data.values():
            all_timestamps.update(df["timestamp"].to_list())
        timeline = sorted(all_timestamps)
        
        print(f"Running backtest on {len(timeline)} bars across {len(self.data)} symbols")
        
        for i, ts in enumerate(timeline):
            self.current_time = ts
            
            # Check kill switch
            if self._check_kill_switch():
                print(f"Kill switch triggered at {datetime.fromtimestamp(ts/1e9)}")
                break
            
            # Prepare current market data snapshot
            market_data = {}
            for symbol, df in self.data.items():
                # Get row at or before current timestamp
                mask = df["timestamp"] <= ts
                if mask.any():
                    row = df.filter(mask).tail(1)
                    if len(row) > 0:
                        market_data[symbol] = row.to_dicts()[0]
            
            if not market_data:
                continue
            
            # Update positions with current prices
            self._update_positions(market_data)
            
            # Check stop loss / take profit
            self._check_exits(market_data)
            
            # Run strategy
            try:
                strategy_fn(self, market_data, timeline.index(ts))
            except Exception as e:
                print(f"Strategy error at {ts}: {e}")
            
            # Process orders
            self._process_orders(market_data)
            
            # Record equity
            equity = self._calculate_equity(market_data)
            self.equity_curve.append((ts, equity))
            
            # Check kill switch after equity update
            self._check_kill_switch()
            
            # Daily reset
            self._check_daily_reset(ts)
            
            if i % 10000 == 0 and i > 0:
                equity = self._calculate_equity(market_data)
                print(f"  Progress: {i}/{len(timeline)} | Equity: {equity:.2f} | Positions: {len(self.positions)}")
        
        # Close all positions at end
        self._close_all_positions(market_data)
        
        return self._generate_results()
    
    def _align_data(self):
        """Ensure all data is sorted and has consistent timestamps"""
        for symbol, df in self.data.items():
            self.data[symbol] = df.sort("timestamp")
    
    def _check_kill_switch(self) -> bool:
        """Check portfolio-level kill switches"""
        if self.kill_switch_triggered:
            return True
        
        equity = self.current_capital + sum(p.unrealized_pnl for p in self.positions.values())
        drawdown = (self.config.initial_capital - equity) / self.config.initial_capital
        
        if drawdown >= self.config.max_drawdown_pct:
            self.kill_switch_triggered = True
            return True
        
        # Daily drawdown check
        daily_dd = (self.daily_high_water_mark - self.current_capital) / self.daily_high_water_mark
        if daily_dd >= self.config.max_drawdown_pct:
            self.kill_switch_triggered = True
            return True
        
        return False
    
    def _check_daily_reset(self, ts: int):
        """Reset daily tracking at midnight UTC"""
        dt = datetime.fromtimestamp(ts / 1e9)
        if dt.hour == 0 and dt.minute == 0:
            equity = self.current_capital + sum(p.unrealized_pnl for p in self.positions.values())
            self.daily_high_water_mark = max(self.daily_high_water_mark, equity)
    
    def _update_positions(self, market_data: Dict):
        """Update unrealized PnL for open positions"""
        for symbol, pos in self.positions.items():
            if symbol in market_data:
                md = market_data[symbol]
                mid = (md["high"] + md["low"]) / 2  # Approximate mid
                if pos.side == "LONG":
                    pos.unrealized_pnl = (mid - pos.entry_price) * pos.quantity
                else:
                    pos.unrealized_pnl = (pos.entry_price - mid) * pos.quantity
    
    def _check_exits(self, market_data: Dict):
        """Check stop loss / take profit for open positions"""
        for symbol, pos in list(self.positions.items()):
            if symbol not in market_data:
                continue
            
            md = market_data[symbol]
            high, low = md["high"], md["low"]
            
            if pos.side == "LONG":
                if pos.stop_loss and low <= pos.stop_loss:
                    self._close_position(symbol, pos.stop_loss, "STOP_LOSS")
                elif pos.take_profit and high >= pos.take_profit:
                    self._close_position(symbol, pos.take_profit, "TAKE_PROFIT")
            else:  # SHORT
                if pos.stop_loss and high >= pos.stop_loss:
                    self._close_position(symbol, pos.stop_loss, "STOP_LOSS")
                elif pos.take_profit and low <= pos.take_profit:
                    self._close_position(symbol, pos.take_profit, "TAKE_PROFIT")
    
    def _close_position(self, symbol: str, exit_price: float, reason: str):
        """Close a position and record trade"""
        pos = self.positions.pop(symbol)
        
        if pos.side == "LONG":
            pnl = (exit_price - pos.entry_price) * pos.quantity
        else:
            pnl = (pos.entry_price - exit_price) * pos.quantity
        
        # Calculate fees
        entry_notional = pos.entry_price * pos.quantity
        exit_notional = exit_price * pos.quantity
        fees = (entry_notional + exit_notional) * self.config.commission_bps / 10000
        
        net_pnl = pnl - fees
        
        # Update capital
        self.current_capital += net_pnl
        self.total_fees += fees
        
        # Record trade
        trade = Trade(
            trade_id=f"T_{len(self.closed_trades)}",
            symbol=symbol,
            side=pos.side,
            entry_price=pos.entry_price,
            exit_price=exit_price,
            quantity=pos.quantity,
            entry_time=pos.entry_time,
            exit_time=self.current_time,
            pnl=pnl,
            pnl_pct=pnl / (pos.entry_price * pos.quantity) * 100,
            fees=fees,
            exit_reason=reason,
            hold_seconds=(self.current_time - pos.entry_time) // 1_000_000_000
        )
        self.closed_trades.append(trade)
        
        # Return capital
        self.current_capital += pos.quantity * pos.entry_price  # Return margin
    
    def _close_all_positions(self, market_data: Dict):
        """Force close all open positions at end of backtest"""
        for symbol, pos in list(self.positions.items()):
            if symbol in market_data:
                md = market_data[symbol]
                exit_price = (md["high"] + md["low"]) / 2
            else:
                exit_price = pos.entry_price
            self._close_position(symbol, exit_price, "FORCE_CLOSE")
    
    def _process_orders(self, market_data: Dict):
        """Process pending orders"""
        for order_id, order in list(self.open_orders.items()):
            if order.symbol not in market_data:
                continue
            
            md = market_data[order.symbol]
            filled = False
            fill_price = 0
            
            # Check if order should fill based on type
            if order.order_type == OrderType.MARKET:
                # Market order fills at next available price
                if order.fill_model == FillModel.NEXT_OPEN:
                    fill_price = market_data[order.symbol]["open"]
                elif order.fill_model == FillModel.NEXT_CLOSE:
                    fill_price = market_data[order.symbol]["close"]
                else:
                    fill_price = market_data[order.symbol]["close"]
                filled = True
            
            elif order.order_type == OrderType.LIMIT:
                if order.side == OrderSide.BUY and market_data[order.symbol]["low"] <= order.price:
                    fill_price = order.price
                    filled = True
                elif order.side == OrderSide.SELL and market_data[order.symbol]["high"] >= order.price:
                    fill_price = order.price
                    filled = True
            
            elif order.order_type == OrderType.STOP:
                if order.side == OrderSide.BUY and market_data[order.symbol]["high"] >= order.stop_price:
                    fill_price = order.stop_price
                    filled = True
                elif order.side == OrderSide.SELL and market_data[order.symbol]["low"] <= order.stop_price:
                    fill_price = order.stop_price
                    filled = True
            
            if filled:
                # Apply slippage
                slippage = np.random.normal(0, self.config.slippage_bps / 10000)
                fill_price *= (1 + slippage * (1 if order.side == OrderSide.BUY else -1))
                
                # Calculate fee
                notional = fill_price * order.quantity
                fee = notional * self.config.commission_bps / 10000
                
                # Create fill
                fill = Fill(
                    order_id=order.order_id,
                    symbol=order.symbol,
                    side=order.side,
                    price=fill_price,
                    quantity=order.quantity,
                    fee=fee,
                    timestamp=self.current_time,
                    fill_model=order.fill_model,
                    slippage_bps=slippage * 10000
                )
                
                # Create position
                pos = Position(
                    symbol=order.symbol,
                    side="LONG" if order.side == OrderSide.BUY else "SHORT",
                    quantity=order.quantity,
                    entry_price=fill_price,
                    entry_time=self.current_time,
                    stop_loss=self._calculate_stop(order.side, fill_price),
                    take_profit=self._calculate_target(order.side, fill_price)
                )
                self.positions[order.symbol] = pos
                
                # Deduct fees from capital
                self.current_capital -= fee
                self.total_fees += fee
                
                # Remove order
                del self.open_orders[order_id]
    
    def _calculate_stop(self, side: OrderSide, price: float) -> float:
        """Calculate stop loss based on ATR or fixed %"""
        # Use 2% fixed for now, could use ATR
        if side == OrderSide.BUY:
            return price * 0.98
        else:
            return price * 1.02
    
    def _calculate_target(self, side: OrderSide, price: float) -> float:
        """Calculate take profit (2:1 R:R)"""
        # For simplicity, use fixed 3% target
        if side == OrderSide.BUY:
            return price * 1.03
        else:
            return price * 0.97
    
    def place_order(self, symbol: str, side: OrderSide, order_type: OrderType, 
                    quantity: float, price: float = None, stop_price: float = None,
                    fill_model: FillModel = FillModel.NEXT_OPEN) -> str:
        """Place an order (called by strategy)"""
        
        # Validate
        if symbol not in self.data:
            raise ValueError(f"Unknown symbol: {symbol}")
        
        # Check capital
        # Estimate required capital
        md = None
        for df in self.data.values():
            mask = df["timestamp"] <= self.current_time
            if mask.any():
                row = df.filter(mask).tail(1)
                if len(row) > 0:
                    md = row.to_dicts()[0]
                    break
        
        if md:
            price_est = price or md["close"]
            notional = price_est * quantity
            if notional > self.current_capital * self.config.max_position_pct:
                return ""
            if self.current_capital < notional * self.config.margin_requirement:
                return ""
        
        order_id = f"ORD_{len(self.open_orders)}_{self.current_time}"
        order = Order(
            symbol=symbol,
            side=side,
            order_type=order_type,
            quantity=quantity,
            price=price,
            stop_price=stop_price,
            timestamp=self.current_time,
            order_id=order_id,
            fill_model=fill_model
        )
        self.open_orders[order_id] = order
        return order_id
    
    def _calculate_equity(self, market_data: Dict) -> float:
        """Calculate total portfolio equity"""
        equity = self.current_capital
        for pos in self.positions.values():
            equity += pos.unrealized_pnl
        return equity
    
    def _generate_results(self) -> BacktestResult:
        """Generate comprehensive backtest results"""
        
        if not self.closed_trades:
            return BacktestResult(
                config=self.config,
                start_time=datetime.fromtimestamp(self.equity_curve[0][0]/1e9).isoformat() if self.equity_curve else "",
                end_time=datetime.fromtimestamp(self.equity_curve[-1][0]/1e9).isoformat() if self.equity_curve else "",
                duration_days=0,
                initial_capital=self.config.initial_capital,
                final_capital=self.config.initial_capital,
                total_return=0, total_return_pct=0, annualized_return=0,
                total_trades=0, winning_trades=0, losing_trades=0, win_rate=0,
                avg_win=0, avg_loss=0, profit_factor=0, expectancy=0,
                max_drawdown=0, max_drawdown_pct=0, max_drawdown_duration=0,
                sharpe_ratio=0, sortino_ratio=0, calmar_ratio=0,
                max_consecutive_wins=0, max_consecutive_losses=0,
                avg_hold_time=0, avg_bars_in_trade=0,
                avg_win_hold=0, avg_loss_hold=0,
                trades=[], equity_curve=self.equity_curve,
                monthly_returns={}, drawdown_periods=[]
            )
        
        # Calculate metrics
        trades = self.closed_trades
        wins = [t for t in trades if t.pnl > 0]
        losses = [t for t in trades if t.pnl <= 0]
        
        total_pnl = sum(t.pnl for t in trades)
        total_fees = sum(t.fees for t in trades)
        net_pnl = total_pnl - total_fees
        
        win_rate = len(wins) / len(trades) * 100 if trades else 0
        avg_win = np.mean([t.pnl for t in wins]) if wins else 0
        avg_loss = np.mean([t.pnl for t in losses]) if losses else 0
        
        gross_profit = sum(t.pnl for t in wins)
        gross_loss = abs(sum(t.pnl for t in losses))
        profit_factor = gross_profit / gross_loss if gross_loss > 0 else float('inf')
        expectancy = (win_rate/100 * avg_win) + ((100-win_rate)/100 * avg_loss)
        
        # Equity curve stats
        equity_values = [e[1] for e in self.equity_curve]
        peak = equity_values[0]
        max_dd = 0
        max_dd_dur = 0
        dd_dur = 0
        
        for eq in equity_values:
            if eq > peak:
                peak = eq
                dd_dur = 0
            else:
                dd = (peak - eq) / peak
                if dd > max_dd:
                    max_dd = dd
                dd_dur += 1
                max_dd_dur = max(max_dd_dur, dd_dur)
        
        # Sharpe ratio
        returns = np.diff([e[1] for e in self.equity_curve]) / np.array([e[1] for e in self.equity_curve[:-1]])
        if len(returns) > 1 and np.std(returns) > 0:
            sharpe = np.mean(returns) / np.std(returns) * np.sqrt(252 * 390)  # Annualized for 1min bars
        else:
            sharpe = 0
        
        # Monthly returns
        monthly = {}
        for ts, eq in self.equity_curve:
            dt = datetime.fromtimestamp(ts / 1e9)
            key = dt.strftime("%Y-%m")
            if key not in monthly:
                monthly[key] = eq
            else:
                # Track month-end
                monthly[key] = eq
        
        monthly_returns = {}
        prev = self.config.initial_capital
        for month, eq in sorted(monthly.items()):
            monthly_returns[month] = (eq - prev) / prev * 100
            prev = eq
        
        # Drawdown periods
        dd_periods = []
        in_dd = False
        dd_start = None
        dd_peak = 0
        
        for i, (ts, eq) in enumerate(self.equity_curve):
            if eq > dd_peak:
                dd_peak = eq
                if in_dd:
                    dd_periods.append({
                        "start": datetime.fromtimestamp(dd_start/1e9).isoformat(),
                        "end": datetime.fromtimestamp(ts/1e9).isoformat(),
                        "peak": dd_peak,
                        "trough": min(e for _, e in self.equity_curve[dd_start_idx:i]),
                        "max_dd_pct": (dd_peak - min(e for _, e in self.equity_curve[dd_start_idx:i])) / dd_peak * 100,
                        "duration_days": (ts - dd_start) / 86400000000000
                    })
                    in_dd = False
            elif eq < dd_peak * 0.95 and not in_dd:  # 5% drawdown threshold
                in_dd = True
                dd_start = ts
                dd_start_idx = i
                dd_peak = eq
        
        # Trade analysis
        hold_times = [t.hold_seconds for t in trades]
        win_holds = [t.hold_seconds for t in wins]
        loss_holds = [t.hold_seconds for t in losses]
        
        # Consecutive wins/losses
        max_consec_wins = 0
        max_consec_losses = 0
        cur_wins = 0
        cur_losses = 0
        for t in trades:
            if t.pnl > 0:
                cur_wins += 1
                cur_losses = 0
                max_consec_wins = max(max_consec_wins, cur_wins)
            else:
                cur_losses += 1
                cur_wins = 0
                max_consec_losses = max(max_consec_losses, cur_losses)
        
        return BacktestResult(
            config=self.config,
            start_time=datetime.fromtimestamp(self.equity_curve[0][0]/1e9).isoformat() if self.equity_curve else "",
            end_time=datetime.fromtimestamp(self.equity_curve[-1][0]/1e9).isoformat() if self.equity_curve else "",
            duration_days=(self.equity_curve[-1][0] - self.equity_curve[0][0]) / 86400000000000 if len(self.equity_curve) > 1 else 0,
            initial_capital=self.config.initial_capital,
            final_capital=self.current_capital + sum(p.unrealized_pnl for p in self.positions.values()),
            total_return=net_pnl,
            total_return_pct=net_pnl / self.config.initial_capital * 100,
            annualized_return=net_pnl / self.config.initial_capital * 100 * (365 / max(1, (self.equity_curve[-1][0] - self.equity_curve[0][0]) / 86400000000000)) if len(self.equity_curve) > 1 else 0,
            total_trades=len(trades),
            winning_trades=len(wins),
            losing_trades=len(losses),
            win_rate=win_rate,
            avg_win=avg_win,
            avg_loss=avg_loss,
            profit_factor=profit_factor,
            expectancy=expectancy,
            max_drawdown=max_dd * max(equity_values) if equity_values else 0,
            max_drawdown_pct=max_dd * 100,
            max_drawdown_duration=max_dd_dur,
            sharpe_ratio=sharpe,
            sortino_ratio=0,  # TODO
            calmar_ratio=0,  # TODO
            max_consecutive_wins=max_consec_wins,
            max_consecutive_losses=max_consec_losses,
            avg_hold_time=np.mean([t.hold_seconds for t in trades]) if trades else 0,
            avg_bars_in_trade=0,
            avg_win_hold=np.mean(win_holds) if win_holds else 0,
            avg_loss_hold=np.mean(loss_holds) if loss_holds else 0,
            trades=[{
                "trade_id": t.trade_id,
                "symbol": t.symbol,
                "side": t.side,
                "entry_price": t.entry_price,
                "exit_price": t.exit_price,
                "quantity": t.quantity,
                "entry_time": datetime.fromtimestamp(t.entry_time/1e9).isoformat(),
                "exit_time": datetime.fromtimestamp(t.exit_time/1e9).isoformat(),
                "pnl": t.pnl,
                "pnl_pct": t.pnl_pct,
                "fees": t.fees,
                "exit_reason": t.exit_reason,
                "hold_seconds": t.hold_seconds
            } for t in trades],
            equity_curve=self.equity_curve,
            monthly_returns=monthly_returns,
            drawdown_periods=dd_periods
        )
    
    def get_stats(self) -> Dict:
        return {
            "capital": self.current_capital,
            "positions": len(self.positions),
            "open_orders": len(self.open_orders),
            "trades": len(self.closed_trades),
            "equity": self._calculate_equity({}),
            "total_fees": self.total_fees,
            "kill_switch": self.kill_switch_triggered
        }


# =============================================================================
# Strategy Base Class
# =============================================================================

class StrategyBase:
    """Base class for strategies"""
    
    def __init__(self, name: str, params: Dict = None):
        self.name = name
        self.params = params or {}
    
    def on_data(self, engine: BacktestEngine, market_data: Dict, idx: int):
        """Called on each bar - implement in subclass"""
        raise NotImplementedError


# =============================================================================
# Example Strategies
# =============================================================================

class SMACrossoverStrategy(StrategyBase):
    """Simple SMA Crossover Strategy"""
    
    def __init__(self, fast_period=20, slow_period=50, **kwargs):
        super().__init__("SMA_Crossover", {"fast": fast_period, "slow": slow_period, **kwargs})
    
    def on_data(self, engine: BacktestEngine, market_data: Dict, idx: int):
        for symbol, md in market_data.items():
            # Need historical data for SMA - simplified
            # In practice, would use pre-computed indicators
            pass


class MeanReversionStrategy(StrategyBase):
    """RSI Mean Reversion"""
    
    def __init__(self, rsi_period=2, oversold=10, overbought=90, **kwargs):
        super().__init__("MeanReversion", {"rsi_period": rsi_period, "oversold": oversold, "overbought": overbought, **kwargs})
    
    def on_data(self, engine: BacktestEngine, market_data: Dict, idx: int):
        # Would use pre-computed RSI
        pass


class BreakoutStrategy(StrategyBase):
    """Donchian Channel Breakout"""
    
    def __init__(self, period=20, **kwargs):
        super().__init__("Breakout", {"period": period, **kwargs})
    
    def on_data(self, engine: BacktestEngine, market_data: Dict, idx: int):
        pass


# =============================================================================
# Walk-Forward Validation
# =============================================================================

class WalkForwardValidator:
    """
    Walk-forward validation for robust strategy testing.
    Splits data into training/testing windows and validates out-of-sample.
    """
    
    def __init__(self, 
                 train_window: int = 252,     # Trading days
                 test_window: int = 63,       # ~3 months
                 step_size: int = 21,         # Step forward ~1 month
                 min_train_size: int = 100):
        self.train_window = train_window
        self.test_window = test_window
        self.step_size = step_size
        self.min_train_size = min_train_size
    
    def validate(self, 
                 data: Dict[str, pl.DataFrame], 
                 strategy_class: type,
                 param_grid: Dict,
                 config: BacktestConfig) -> List[Dict]:
        """
        Run walk-forward validation across all symbols.
        """
        results = []
        
        # Get timeline from first symbol
        first_symbol = list(data.keys())[0]
        timestamps = data[first_symbol]["timestamp"].to_numpy()
        n_bars = len(timestamps)
        
        # Calculate split points
        min_start = self.min_train_size
        max_start = n_bars - self.train_window - self.test_window
        
        fold = 0
        for train_start in range(min_start, max_start, self.step_size):
            train_end = train_start + self.train_window
            test_end = min(train_end + self.test_window, n_bars)
            
            if train_end >= test_end:
                break
            
            print(f"\nFold {fold}: Train {train_start}-{train_end}, Test {train_end}-{test_end}")
            
            # Slice data for this fold
            train_data = {}
            test_data = {}
            for symbol, df in data.items():
                train_mask = (df["timestamp"] >= timestamps[train_start]) & (df["timestamp"] < timestamps[train_end])
                test_mask = (df["timestamp"] >= timestamps[train_end]) & (df["timestamp"] < timestamps[test_end])
                train_data[symbol] = df.filter(train_mask)
                test_data[symbol] = df.filter(test_mask)
            
            # Grid search on train data
            best_params = self._grid_search(train_data, strategy_class, param_grid, config)
            
            # Test on out-of-sample
            if best_params:
                config_copy = BacktestConfig(**vars(config))
                config_copy.__dict__.update(best_params)
                
                engine = BacktestEngine(config_copy)
                for sym, df in test_data.items():
                    engine.add_data(sym, df)
                
                # Need strategy instance with best params
                strategy = strategy_class(**best_params)
                
                def strat_fn(engine, md, idx):
                    # Call strategy with best params
                    pass
                
                result = asyncio.run(engine.run(strat_fn))
                results.append({
                    "fold": fold,
                    "train_start": timestamps[train_start],
                    "train_end": timestamps[train_end],
                    "test_start": timestamps[train_end],
                    "test_end": timestamps[test_end],
                    "params": best_params,
                    "result": result
                })
                
                print(f"  Net PnL: {result.net_pnl:.2f} | WR: {result.win_rate:.1f}% | Trades: {result.total_trades}")
            
            fold += 1
        
        return results
    
    def _grid_search(self, train_data, strategy_class, param_grid, config):
        """Simple grid search on training data"""
        # For now, return first param combo
        keys = list(param_grid.keys())
        values = [param_grid[k] for k in keys]
        
        best_score = -np.inf
        best_params = {}
        
        # Simple: just test a few combos
        for i, combo in enumerate(list(np.ndindex(*[len(v) for v in values]))[:20]):
            params = {k: values[i][j] for j, k in enumerate(keys)}
            
            # Quick backtest
            config_copy = BacktestConfig(**vars(config))
            config_copy.__dict__.update(params)
            
            engine = BacktestEngine(config_copy)
            for sym, df in train_data.items():
                engine.add_data(sym, df)
            
            # Run quick test
            try:
                result = asyncio.run(engine.run(lambda e, md, idx: None))
                score = result.net_pnl / max(1, result.total_trades) if result.total_trades > 0 else -1000
                
                if score > best_score:
                    best_score = score
                    best_params = params
            except:
                pass
        
        return best_params or list(param_grid.values())[0]


# =============================================================================
# Parameter Optimization
# =============================================================================

class ParameterOptimizer:
    """
    Bayesian optimization for strategy parameters using Optuna.
    """
    
    def __init__(self, n_trials: int = 100, timeout: int = 3600):
        self.n_trials = n_trials
        self.timeout = timeout
    
    def optimize(self, 
                 data: Dict[str, pl.DataFrame],
                 strategy_class: type,
                 param_space: Dict,
                 config: BacktestConfig,
                 metric: str = "sharpe_ratio") -> Dict:
        """
        Optimize strategy parameters using Optuna.
        
        param_space example:
        {
            "fast_period": ("int", 5, 50),
            "slow_period": ("int", 20, 200),
            "rsi_period": ("int", 2, 14),
            "stop_loss_pct": ("float", 0.01, 0.05),
        }
        """
        try:
            import optuna
        except ImportError:
            print("Optuna not installed. Run: pip install optuna")
            return {}
        
        def objective(trial):
            params = {}
            for name, spec in param_space.items():
                if spec[0] == "int":
                    params[name] = trial.suggest_int(name, spec[1], spec[2])
                elif spec[0] == "float":
                    params[name] = trial.suggest_float(name, spec[1], spec[2])
                elif spec[0] == "categorical":
                    params[name] = trial.suggest_categorical(name, spec[1])
            
            config_copy = BacktestConfig(**vars(config))
            config_copy.__dict__.update(params)
            
            engine = BacktestEngine(config_copy)
            for sym, df in data.items():
                engine.add_data(sym, df)
            
            strategy = strategy_class(**params)
            
            def strat_fn(engine, md, idx):
                pass
            
            try:
                result = asyncio.run(engine.run(strat_fn))
                if result.total_trades < 10:
                    return -1000  # Penalize too few trades
                return getattr(result, metric, 0)
            except Exception as e:
                print(f"Trial error: {e}")
                return -1000
        
        study = optuna.create_study(direction="maximize")
        study.optimize(objective, n_trials=self.n_trials, timeout=self.timeout)
        
        return study.best_params


# =============================================================================
# Performance Analysis
# =============================================================================

def analyze_backtest(result: BacktestResult) -> Dict:
    """Comprehensive post-backtest analysis"""
    
    trades = result.trades
    if not trades:
        return {"error": "No trades to analyze"}
    
    df = pl.DataFrame(trades)
    
    # By symbol
    by_symbol = df.group_by("symbol").agg([
        pl.count().alias("trades"),
        pl.col("pnl").sum().alias("total_pnl"),
        pl.col("pnl_pct").mean().alias("avg_pnl_pct"),
        (pl.col("pnl") > 0).sum().alias("wins"),
        (pl.col("pnl") <= 0).sum().alias("losses"),
    ])
    
    # By exit reason
    by_reason = df.group_by("exit_reason").agg([
        pl.count().alias("count"),
        pl.col("pnl").mean().alias("avg_pnl"),
        pl.col("pnl").sum().alias("total_pnl"),
    ])
    
    # By hour of day
    df = df.with_columns([
        pl.col("entry_time").dt.hour().alias("entry_hour"),
        pl.col("exit_time").dt.hour().alias("exit_hour"),
    ])
    
    by_hour = df.group_by("entry_hour").agg([
        pl.count().alias("trades"),
        pl.col("pnl").mean().alias("avg_pnl"),
        (pl.col("pnl") > 0).mean().alias("win_rate"),
    ])
    
    # By day of week
    df = df.with_columns([
        pl.col("entry_time").dt.weekday().alias("entry_dow"),
    ])
    
    by_dow = df.group_by("entry_dow").agg([
        pl.count().alias("trades"),
        pl.col("pnl").mean().alias("avg_pnl"),
        (pl.col("pnl") > 0).mean().alias("win_rate"),
    ])
    
    # Holding period analysis
    hold_analysis = df.group_by(
        pl.when(pl.col("hold_seconds") < 60).then(pl.lit("<1m"))
        .when(pl.col("hold_seconds") < 300).then(pl.lit("1-5m"))
        .when(pl.col("hold_seconds") < 600).then(pl.lit("5-10m"))
        .when(pl.col("hold_seconds") < 1800).then(pl.lit("10-30m"))
        .when(pl.col("hold_seconds") < 3600).then(pl.lit("30-60m"))
        .otherwise(pl.lit(">1h")).alias("hold_bucket")
    ).agg([
        pl.count().alias("trades"),
        pl.col("pnl").mean().alias("avg_pnl"),
        (pl.col("pnl") > 0).mean().alias("win_rate"),
    ])
    
    # Consecutive wins/losses
    df = df.sort("entry_time")
    df = df.with_columns([
        (pl.col("pnl") > 0).alias("is_win"),
    ])
    
    return {
        "by_symbol": by_symbol.to_dicts(),
        "by_exit_reason": by_reason.to_dicts(),
        "by_hour": by_hour.to_dicts(),
        "by_dow": by_dow.to_dicts(),
        "by_hold_time": hold_analysis.to_dicts(),
        "summary": {
            "total_trades": len(trades),
            "win_rate": (df["pnl"] > 0).mean(),
            "profit_factor": df.filter(pl.col("pnl") > 0)["pnl"].sum() / abs(df.filter(pl.col("pnl") <= 0)["pnl"].sum()),
            "avg_trade": df["pnl"].mean(),
            "best_trade": df["pnl"].max(),
            "worst_trade": df["pnl"].min(),
        }
    }


def generate_report(result: BacktestResult, output_path: str = None) -> str:
    """Generate markdown report from backtest result"""
    
    report = f"""# Backtest Report

**Strategy**: {result.config.__class__.__name__}  
**Period**: {result.start_time} to {result.end_time} ({result.duration_days:.1f} days)  
**Initial Capital**: ${result.initial_capital:,.2f}  
**Final Capital**: ${result.final_capital:,.2f}

## Performance Summary

| Metric | Value |
|--------|-------|
| Total Return | {result.total_return_pct:.2f}% |
| Annualized Return | {result.annualized_return:.2f}% |
| Net PnL | ${result.total_return:,.2f} |
| Total Fees | ${sum(t['fees'] for t in result.trades):,.2f} |
| Total Trades | {result.total_trades} |
| Win Rate | {result.win_rate:.1f}% |
| Profit Factor | {result.profit_factor:.2f} |
| Expectancy | ${result.expectancy:.2f} |
| Max Drawdown | {result.max_drawdown_pct:.2f}% |
| Sharpe Ratio | {result.sharpe_ratio:.2f} |
| Sortino Ratio | {result.sortino_ratio:.2f} |
| Calmar Ratio | {result.calmar_ratio:.2f} |

## Trade Analysis

| Metric | Value |
|--------|-------|
| Winning Trades | {result.winning_trades} |
| Losing Trades | {result.losing_trades} |
| Avg Win | ${result.avg_win:.2f} |
| Avg Loss | ${result.avg_loss:.2f} |
| Avg Hold Time | {result.avg_hold_time/3600:.1f}h |
| Max Consecutive Wins | {result.max_consecutive_wins} |
| Max Consecutive Losses | {result.max_consecutive_losses} |

## Monthly Returns
"""
    
    for month, ret in sorted(result.monthly_returns.items()):
        report += f"- **{month}**: {ret:+.2f}%\n"
    
    report += "\n## Drawdown Periods\n"
    for dd in result.drawdown_periods[:5]:
        report += f"- {dd['start']} to {dd['end']}: {dd['max_dd_pct']:.1f}% over {dd['duration_days']:.0f} days\n"
    
    report += "\n## Top Trades\n"
    trades_sorted = sorted(result.trades, key=lambda x: x['pnl'], reverse=True)
    for t in trades_sorted[:10]:
        report += f"- {t['symbol']} {t['side']}: ${t['pnl']:+,.2f} ({t['pnl_pct']:+.1f}%) [{t['exit_reason']}]\n"
    
    report += "\n## Worst Trades\n"
    for t in trades_sorted[-5:]:
        report += f"- {t['symbol']} {t['side']}: ${t['pnl']:+,.2f} ({t['pnl_pct']:+.1f}%) [{t['exit_reason']}]\n"
    
    if output_path:
        Path(output_path).write_text(report)
    
    return report


# =============================================================================
# CLI Interface
# =============================================================================

async def main():
    parser = argparse.ArgumentParser(description="Backtest Engine")
    parser.add_argument("--data-dir", default="data/historical", help="Data directory")
    parser.add_argument("--symbols", nargs="+", help="Symbols to test")
    parser.add_argument("--strategy", default="sma_cross", help="Strategy name")
    parser.add_argument("--duration", type=int, default=30, help="Days of data")
    parser.add_argument("--capital", type=float, default=100000, help="Initial capital")
    parser.add_argument("--commission", type=float, default=2.0, help="Commission bps")
    parser.add_argument("--optimize", action="store_true", help="Run optimization")
    parser.add_argument("--walk-forward", action="store_true", help="Run walk-forward validation")
    args = parser.parse_args()
    
    # Load data
    data_dir = Path(args.data_dir)
    data = {}
    for symbol in args.symbols or ["BTCUSDT", "ETHUSDT"]:
        # Try to load from parquet
        for ext in [".parquet", ".csv"]:
            f = data_dir / f"{symbol}{ext}"
            if f.exists():
                if ext == ".parquet":
                    data[symbol] = pl.read_parquet(f)
                else:
                    data[symbol] = pl.read_csv(f)
                break
        else:
            print(f"Data not found for {symbol}")
            return
    
    # Config
    config = BacktestConfig(
        initial_capital=args.capital,
        commission_bps=args.commission,
    )
    
    if args.optimize:
        optimizer = ParameterOptimizer(n_trials=50)
        best = optimizer.optimize(data, SMACrossoverStrategy, {
            "fast_period": ("int", 5, 50),
            "slow_period": ("int", 20, 200),
        }, config)
        print(f"Best params: {best}")
        return
    
    if args.walk_forward:
        validator = WalkForwardValidator()
        results = validator.validate(data, SMACrossoverStrategy, {
            "fast_period": [10, 20, 30],
            "slow_period": [40, 50, 60],
        }, config)
        for r in results:
            print(f"Fold {r['fold']}: PnL={r['result'].net_pnl:.2f}")
        return
    
    # Run single backtest
    engine = BacktestEngine(config)
    for symbol, df in data.items():
        engine.add_data(symbol, df)
    
    strategy = SMACrossoverStrategy()
    
    async def strat_fn(engine, market_data, idx):
        await strategy.on_data(engine, market_data, idx)
    
    result = await engine.run(strat_fn)
    
    print("\n" + "="*50)
    print("BACKTEST RESULTS")
    print("="*50)
    print(f"Net PnL: ${result.net_pnl:,.2f}")
    print(f"Return: {result.total_return_pct:.2f}%")
    print(f"Win Rate: {result.win_rate:.1f}%")
    print(f"Trades: {result.total_trades}")
    print(f"Sharpe: {result.sharpe_ratio:.2f}")
    print(f"Max DD: {result.max_drawdown_pct:.2f}%")
    
    # Generate report
    report = generate_report(result)
    print("\n" + report[:2000])


if __name__ == "__main__":
    asyncio.run(main())