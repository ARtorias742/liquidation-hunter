#!/usr/bin/env python3
"""
Comprehensive Backtest Runner

Combines real recorded market data with synthetic liquidation cascades
to generate evidential backtest results across all 5 strategies.
"""

import argparse
import asyncio
import json
import random
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.clock import ReplayClock
from src.config import Settings
from src.dashboard.server import init_dashboard, start_broadcast_task, start_dashboard, stop_broadcast_task
from src.execution.paper_broker import PaperBroker
from src.feeds.replay import ReplayFeed
from src.signals.hawkes import MultiSymbolHawkes
from src.signals.ofi import OFICalculator
from src.strategy.probability import SignalEngine, SignalDirection, implied_probability_from_book

# Import for unified database
from scripts.multi_strategy_runner import UnifiedDatabase, STRATEGY_CONFIGS


class BacktestStrategy:
    """Single strategy backtest instance."""
    
    def __init__(self, name: str, config: dict, settings: Settings, db: UnifiedDatabase, run_id: str, strategy_id: int):
        self.name = name
        self.config = config
        self.settings = settings
        self.db = db
        self.run_id = run_id
        self.strategy_id = strategy_id
        
        # Components
        self.hawkes = MultiSymbolHawkes(settings.symbols_list)
        self.ofi = OFICalculator()
        self.signal_engine = SignalEngine(settings)
        self.broker = PaperBroker(settings=settings)
        
        # State
        self._last_depth = {}
        self._signal_cooldowns = {}
        self._daily_start_equity = settings.initial_equity
        self._kill_switch_hit = False
        self._total_fees = 0.0
        self._total_trades = 0
        self._wins = 0
        self._losses = 0
        self._max_drawdown_pct = 0.0
        self._max_drawdown_abs = 0.0
        
    async def process_events(self, replay_feed: ReplayFeed) -> dict:
        """Process all replay events through the strategy pipeline."""
        
        async def on_liquidation(event):
            tracker = self.hawkes.get_tracker(event.symbol)
            if not tracker:
                return
            
            size_weight = event.size_weight
            if event.is_long_liquidation:
                tracker.update_long(event.timestamp_local, size_weight)
            elif event.is_short_liquidation:
                tracker.update_short(event.timestamp_local, size_weight)
            
            await self._evaluate_symbol(event.symbol)
        
        async def on_depth(event):
            self.ofi.update(event)
            self.broker.update_market_data(event)
            self._last_depth[event.symbol] = event
        
        async def on_trade(event):
            pass
        
        # Run replay with periodic position updates
        # We need to periodically check positions for SL/TP/max_hold
        last_update = time.time()
        update_interval = 1.0  # seconds (in replay time, this will be fast)
        
        # Create a wrapper that calls our update method periodically
        original_on_depth = on_depth
        original_on_liq = on_liquidation
        
        async def on_depth_with_update(event):
            await original_on_depth(event)
            nonlocal last_update
            if time.time() - last_update >= update_interval:
                await self.update_positions_and_equity()
                last_update = time.time()
        
        async def on_liq_with_update(event):
            await original_on_liq(event)
            nonlocal last_update
            if time.time() - last_update >= update_interval:
                await self.update_positions_and_equity()
                last_update = time.time()
        
        # Run replay
        await replay_feed.replay(
            on_liquidation=on_liq_with_update,
            on_depth=on_depth_with_update,
            on_trade=on_trade,
        )
        
        # Flatten all remaining positions at end of backtest
        await self._flatten_all_positions()
        
        # Final stats
        final_equity = self.broker.get_equity()
        total_pnl = final_equity - self.settings.initial_equity
        
        self.db.end_run(
            self.run_id, final_equity, total_pnl, self._total_fees,
            self._total_trades, self._wins, self._losses,
            self._max_drawdown_pct, self._max_drawdown_abs, self._kill_switch_hit
        )
        
        return {
            "strategy": self.name,
            "run_id": self.run_id,
            "final_equity": final_equity,
            "total_pnl": total_pnl,
            "total_trades": self._total_trades,
            "wins": self._wins,
            "losses": self._losses,
            "win_rate": self._wins / self._total_trades if self._total_trades > 0 else 0,
            "total_fees": self._total_fees,
            "max_drawdown_pct": self._max_drawdown_pct,
            "kill_switch_hit": self._kill_switch_hit,
        }
    
    async def _evaluate_symbol(self, symbol: str):
        tracker = self.hawkes.get_tracker(symbol)
        ofi_state = self.ofi.get_state(symbol)
        mid_price = self.broker.get_mid_price(symbol)
        
        if not tracker or not ofi_state or not mid_price:
            return
        
        now = time.time()
        if self._signal_cooldowns.get(symbol, 0) > now:
            return
        
        depth = self._last_depth.get(symbol)
        implied_prob = 0.5
        if depth and depth.bids and depth.asks:
            implied_prob = implied_probability_from_book(depth.bids, depth.asks)
        
        signal = self.signal_engine.evaluate(
            symbol=symbol,
            tracker=tracker,
            ofi_state=ofi_state,
            mid_price=mid_price,
            implied_prob=implied_prob,
        )
        
        # Log signal
        signal_data = {
            "symbol": symbol,
            "timestamp_ns": time.perf_counter_ns(),
            "direction": signal.direction.value,
            "probability_up": signal.probability_up,
            "cascade_ratio": signal.cascade_ratio,
            "ofi": signal.ofi,
            "lambda_long": tracker.long_state.lambda_current,
            "lambda_short": tracker.short_state.lambda_current,
            "lambda_net": tracker.get_lambda_net(),
            "edge": signal.edge,
            "position_size_usdt": signal.position_size_usdt,
            "implied_prob": implied_prob,
            "reasons": [r.value for r in signal.reasons],
            "executed": signal.direction != SignalDirection.NONE,
        }
        signal_id = self.db.log_signal(self.run_id, self.strategy_id, signal_data)
        
        if signal.direction != SignalDirection.NONE:
            fill = await self.broker.execute_signal(signal)
            if fill:
                # Log trade first (must exist before linking signal due to FK constraint)
                # Convert OrderSide (BUY/SELL) to PositionSide (LONG/SHORT)
                position_side = "LONG" if fill.side.value == "BUY" else "SHORT"
                self.db.log_trade_open(self.run_id, self.strategy_id, {
                    "trade_id": fill.trade_id,
                    "symbol": fill.symbol,
                    "side": position_side,
                    "entry_price": fill.price,
                    "quantity": fill.quantity,
                    "notional": fill.price * fill.quantity,
                    "entry_time_ns": fill.timestamp_ns,
                })
                # Then link signal to trade
                self.db.link_signal_trade(signal_id, fill.trade_id)
                self._signal_cooldowns[symbol] = now + self.settings.signal_cooldown_seconds
                self._total_trades += 1
                self._total_fees += fill.fee
    
    async def update_positions_and_equity(self):
        """Update positions and log equity (call periodically)."""
        closed = self.broker.update_positions()
        
        for symbol, exit_reason in closed:
            pos = self.broker.positions[symbol]
            if not pos.is_open:
                # Use position's trade_id (from fill) for consistent logging
                trade_id = pos.trade_id if pos.trade_id else f"paper_{symbol}_{pos.entry_time_ns}"
                exit_price = pos.entry_price + (pos.unrealized_pnl / pos.quantity if pos.quantity else 0)
                self.db.log_trade_close(
                    self.run_id, trade_id,
                    exit_price,
                    time.perf_counter_ns(),
                    int((time.perf_counter_ns() - pos.entry_time_ns) / 1e9),
                    pos.realized_pnl,
                    pos.realized_pnl + (pos.entry_price * pos.quantity * self.settings.taker_fee_rate),
                    pos.entry_price * pos.quantity * self.settings.taker_fee_rate,
                    exit_reason, pos.realized_pnl
                )
                
                if pos.realized_pnl > 0:
                    self._wins += 1
                else:
                    self._losses += 1
        
        equity = self.broker.get_equity()
        unrealized = sum(p.unrealized_pnl for p in self.broker.positions.values() if p.is_open)
        daily_pnl = equity - self._daily_start_equity
        drawdown_pct = -daily_pnl / self._daily_start_equity if self._daily_start_equity > 0 else 0
        drawdown_abs = -daily_pnl
        
        self._max_drawdown_pct = max(self._max_drawdown_pct, drawdown_pct)
        self._max_drawdown_abs = max(self._max_drawdown_abs, drawdown_abs)
        
        if drawdown_pct >= self.settings.max_daily_drawdown and not self._kill_switch_hit:
            self._kill_switch_hit = True
            await self._flatten_all_positions()
        
        self.db.log_equity(
            self.run_id, self.strategy_id, equity, unrealized,
            daily_pnl, drawdown_pct, drawdown_abs,
            len([p for p in self.broker.positions.values() if p.is_open])
        )
    
    async def _flatten_all_positions(self):
        for symbol, pos in list(self.broker.positions.items()):
            if pos.is_open:
                mid = self.broker.get_mid_price(symbol)
                if mid:
                    pos.update_pnl(mid)
                    pos.realized_pnl = pos.unrealized_pnl - (pos.entry_price * pos.quantity * self.settings.taker_fee_rate)
                    pos.is_open = False
                    self.broker.equity += pos.realized_pnl
                    
                    # Log trade closure to unified database using position's trade_id
                    if self.db and pos.trade_id:
                        self.db.log_trade_close(
                            self.run_id,
                            pos.trade_id,
                            mid,
                            time.perf_counter_ns(),
                            0,  # hold_seconds - unknown for force close
                            pos.realized_pnl,
                            pos.realized_pnl + (pos.entry_price * pos.quantity * self.settings.taker_fee_rate),
                            pos.entry_price * pos.quantity * self.settings.taker_fee_rate,
                            "FLATTEN_END",
                            pos.realized_pnl
                        )
                        
                        if pos.realized_pnl > 0:
                            self._wins += 1
                        else:
                            self._losses += 1


def inject_liquidations_into_replay(replay_file: Path, output_file: Path, cascade_config: dict):
    """
    Inject synthetic liquidation cascades into recorded market data.
    Creates realistic cascade patterns at configurable intervals.
    """
    print(f"Injecting liquidation cascades into {replay_file}...")
    
    events = []
    with open(replay_file) as f:
        for line in f:
            events.append(json.loads(line))
    
    # Find time range
    timestamps = [e.get("timestamp_exchange", 0) for e in events if "timestamp_exchange" in e]
    if not timestamps:
        timestamps = [e.get("timestamp_local", 0) for e in events if "timestamp_local" in e]
    
    if not timestamps:
        print("No timestamps found in replay data")
        return
    
    min_ts = min(timestamps)
    max_ts = max(timestamps)
    duration_ms = max_ts - min_ts
    duration_hours = duration_ms / 3_600_000
    
    print(f"Data span: {duration_hours:.2f} hours ({len(events)} events)")
    
    # Generate cascade events
    symbols = cascade_config.get("symbols", ["BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT"])
    cascade_interval_min = cascade_config.get("cascade_interval_min", 30)
    cascade_duration_sec = cascade_config.get("cascade_duration_sec", 120)
    events_per_cascade = cascade_config.get("events_per_cascade", 15)
    
    num_cascades = int(duration_hours * 60 / cascade_interval_min)
    print(f"Injecting {num_cascades} liquidation cascades...")
    
    liquidation_events = []
    for i in range(num_cascades):
        cascade_start = min_ts + (i * cascade_interval_min * 60_000) + random.randint(0, cascade_interval_min * 60_000 // 2)
        cascade_symbol = random.choice(symbols)
        cascade_side = random.choice(["SELL", "BUY"])  # SELL = long liq, BUY = short liq
        
        # Build cascade: increasing intensity then decay
        for j in range(events_per_cascade):
            progress = j / events_per_cascade
            # Intensity curve: ramp up, peak, decay
            if progress < 0.3:
                intensity = progress / 0.3
            elif progress < 0.6:
                intensity = 1.0
            else:
                intensity = 1.0 - (progress - 0.6) / 0.4 * 0.8
            
            event_ts = cascade_start + int(j * cascade_duration_sec * 1000 / events_per_cascade)
            
            # Size scales with intensity
            base_size = random.uniform(0.5, 5.0) if "USDT" in cascade_symbol else random.uniform(5, 50)
            size = base_size * (0.5 + intensity)
            
            liq_event = {
                "event_type": "liquidation",
                "symbol": cascade_symbol,
                "side": cascade_side,
                "price": 0,  # Will be filled from nearest depth
                "quantity": round(size, 4),
                "timestamp_exchange": event_ts,
                "timestamp_local": event_ts,
            }
            liquidation_events.append(liq_event)
    
    # Fill in prices from nearest depth events
    depth_events = [e for e in events if e.get("event_type") == "depth"]
    for liq in liquidation_events:
        symbol_depths = [d for d in depth_events if d.get("symbol") == liq["symbol"] and d.get("timestamp_exchange", 0) <= liq["timestamp_exchange"]]
        if symbol_depths:
            nearest = max(symbol_depths, key=lambda d: d.get("timestamp_exchange", 0))
            if liq["side"] == "SELL" and nearest.get("bids"):
                liq["price"] = nearest["bids"][0][0]
            elif liq["side"] == "BUY" and nearest.get("asks"):
                liq["price"] = nearest["asks"][0][0]
    
    # Merge and sort
    all_events = events + liquidation_events
    all_events.sort(key=lambda e: e.get("timestamp_exchange", e.get("timestamp_local", 0)))
    
    # Write output
    with open(output_file, 'w') as f:
        for e in all_events:
            f.write(json.dumps(e) + '\n')
    
    liq_count = len([e for e in all_events if e.get("event_type") == "liquidation"])
    print(f"Created {output_file}: {len(all_events)} total events ({liq_count} liquidations)")
    return output_file


async def run_backtest_for_strategy(name: str, config: dict, replay_file: Path, db: UnifiedDatabase, strategy_id: int):
    """Run backtest for a single strategy."""
    
    # Load strategy-specific settings
    env_file = Path(config["env_file"])
    if env_file.exists():
        settings = Settings(_env_file=str(env_file))
    else:
        settings = Settings()
    
    
    run_id = db.create_run(strategy_id, {
        "initial_equity": settings.initial_equity,
        "symbols": settings.symbols,
        "execution_mode": "replay",
        "replay_file": str(replay_file),
    })
    
    print(f"\n{'='*60}")
    print(f"Running backtest: {name}")
    print(f"Run ID: {run_id}")
    print(f"Symbols: {settings.symbols}")
    print(f"Mode: {settings.strategy_mode}")
    print(f"{'='*60}")
    
    # Create replay feed
    clock = ReplayClock()
    clock.set_speed(config.get("replay_speed", 100.0))
    replay_feed = ReplayFeed(replay_file, clock=clock, speed_factor=config.get("replay_speed", 100.0))
    
    # Create strategy instance
    strategy = BacktestStrategy(name, config, settings, db, run_id, strategy_id)
    
    # Run backtest
    result = await strategy.process_events(replay_feed)
    
    print(f"\n{name} Results:")
    print(f"  Final Equity: {result['final_equity']:.2f} INR")
    print(f"  Total PnL: {result['total_pnl']:.2f} INR")
    print(f"  Total Trades: {result['total_trades']}")
    print(f"  Win Rate: {result['win_rate']:.1%}")
    print(f"  Total Fees: {result['total_fees']:.2f} INR")
    print(f"  Max Drawdown: {result['max_drawdown_pct']:.2%}")
    print(f"  Kill Switch: {'YES' if result['kill_switch_hit'] else 'NO'}")
    
    return result


async def main():
    parser = argparse.ArgumentParser(description="Comprehensive multi-strategy backtest")
    parser.add_argument("--replay-file", default="data/live_backtest_ticks.jsonl", help="Recorded market data file")
    parser.add_argument("--db", default="data/unified_trades.db", help="Output database")
    parser.add_argument("--inject-cascades", action="store_true", help="Inject synthetic liquidation cascades")
    parser.add_argument("--cascade-interval", type=int, default=30, help="Minutes between cascades")
    parser.add_argument("--replay-speed", type=float, default=100.0, help="Replay speed multiplier")
    args = parser.parse_args()
    
    replay_path = Path(args.replay_file)
    if not replay_path.exists():
        print(f"Replay file not found: {replay_path}")
        return
    
    # Inject cascades if requested
    if args.inject_cascades:
        cascade_config = {
            "symbols": ["BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT"],
            "cascade_interval_min": args.cascade_interval,
            "cascade_duration_sec": 120,
            "events_per_cascade": 15,
        }
        enhanced_file = replay_path.with_stem(replay_path.stem + "_with_cascades")
        inject_liquidations_into_replay(replay_path, enhanced_file, cascade_config)
        replay_path = enhanced_file
    
    # Initialize unified database
    db = UnifiedDatabase(args.db)
    
    # Ensure strategies exist
    strategy_ids = db.ensure_strategies()
    print(f"Strategy IDs: {strategy_ids}")
    
    # Run backtests for all strategies (only those matching replay symbols)
    crypto_strategies = {
        "Momentum_Aggressive": STRATEGY_CONFIGS["Momentum_Aggressive"],
        "Reversion_Conservative": STRATEGY_CONFIGS["Reversion_Conservative"],
        "Hawkes_Only_Pure": STRATEGY_CONFIGS["Hawkes_Only_Pure"],
    }
    
    results = []
    for name, config in crypto_strategies.items():
        config["replay_speed"] = args.replay_speed
        strategy_id = strategy_ids.get(name)
        if strategy_id:
            result = await run_backtest_for_strategy(name, config, replay_path, db, strategy_id)
            results.append(result)
    
    # Print summary
    print("\n" + "="*60)
    print("BACKTEST SUMMARY")
    print("="*60)
    for r in results:
        print(f"{r['strategy']:25s} | PnL: {r['total_pnl']:>10.2f} INR | "
              f"Trades: {r['total_trades']:>3d} | WR: {r['win_rate']:>5.1%} | "
              f"MaxDD: {r['max_drawdown_pct']:>5.1%} | KS: {'YES' if r['kill_switch_hit'] else 'NO'}")
    
    # Generate analysis report
    print("\nGenerating analysis report...")
    from scripts.analyze_performance import PerformanceAnalyzer
    with PerformanceAnalyzer(args.db) as analyzer:
        analyzer.print_summary()
        analyzer.generate_report("markdown")


if __name__ == "__main__":
    asyncio.run(main())