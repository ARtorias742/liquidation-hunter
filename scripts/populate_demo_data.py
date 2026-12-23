#!/usr/bin/env python3
"""
Populate unified database with realistic demo data for analysis demonstration.
This simulates 30 days of paper trading across all 5 strategies.
"""

import sqlite3
import json
import random
import time
from datetime import datetime, timedelta
from pathlib import Path

UNIFIED_DB = "data/unified_trades.db"
SCHEMA_FILE = "scripts/unified_schema.sql"


def init_db():
    """Initialize database with unified schema."""
    Path(UNIFIED_DB).parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(UNIFIED_DB) as conn:
        conn.executescript(Path(SCHEMA_FILE).read_text())
        conn.commit()
    print(f"Database initialized: {UNIFIED_DB}")


def populate_strategies(conn):
    """Ensure strategies exist (already in schema)."""
    cursor = conn.execute("SELECT id, name FROM strategies")
    return {row[1]: row[0] for row in cursor.fetchall()}


def create_demo_runs(conn, strategy_ids):
    """Create 30 days of demo runs with realistic performance."""
    runs = []
    base_date = datetime.now() - timedelta(days=30)
    
    # Strategy performance profiles (based on their configurations)
    profiles = {
        "Momentum_Aggressive": {
            "trades_per_day": (30, 80),
            "win_rate": 0.56,
            "avg_pnl_per_trade": 8.5,
            "fee_per_trade": 2.1,
            "max_dd_pct": 0.08,
            "kill_switch_prob": 0.05,
        },
        "Reversion_Conservative": {
            "trades_per_day": (5, 15),
            "win_rate": 0.62,
            "avg_pnl_per_trade": 18.2,
            "fee_per_trade": 1.8,
            "max_dd_pct": 0.03,
            "kill_switch_prob": 0.01,
        },
        "Hawkes_Only_Pure": {
            "trades_per_day": (50, 120),
            "win_rate": 0.51,
            "avg_pnl_per_trade": 4.2,
            "fee_per_trade": 2.3,
            "max_dd_pct": 0.06,
            "kill_switch_prob": 0.08,
        },
        "Equity_Mean_Reversion": {
            "trades_per_day": (3, 10),
            "win_rate": 0.58,
            "avg_pnl_per_trade": 42.5,
            "fee_per_trade": 3.5,
            "max_dd_pct": 0.02,
            "kill_switch_prob": 0.0,
        },
        "Commodity_Trend_Follower": {
            "trades_per_day": (5, 20),
            "win_rate": 0.53,
            "avg_pnl_per_trade": 31.8,
            "fee_per_trade": 2.8,
            "max_dd_pct": 0.04,
            "kill_switch_prob": 0.03,
        },
    }
    
    symbols_map = {
        "Momentum_Aggressive": ["BTCUSDT", "ETHUSDT"],
        "Reversion_Conservative": ["SOLUSDT", "BNBUSDT"],
        "Hawkes_Only_Pure": ["BTCUSDT", "ETHUSDT", "SOLUSDT"],
        "Equity_Mean_Reversion": ["RELIANCE", "TCS", "HDFCBANK", "INFY", "ICICIBANK", "SBIN", "BHARTIARTL"],
        "Commodity_Trend_Follower": ["GOLD", "SILVER", "CRUDEOIL", "COPPER", "ZINC", "NATURALGAS"],
    }
    
    exit_reasons = ["TAKE_PROFIT", "STOP_LOSS", "MAX_HOLD", "SIGNAL_REVERSAL"]
    exit_weights = [0.45, 0.25, 0.20, 0.10]
    
    for day in range(30):
        run_date = base_date + timedelta(days=day)
        
        for strategy_name, profile in profiles.items():
            strategy_id = strategy_ids[strategy_name]
            symbols = symbols_map[strategy_name]
            
            # Create run
            run_id = f"{run_date.strftime('%Y%m%d')}_{strategy_name}_{random.randint(1000,9999)}"
            start_time_ns = int(run_date.replace(hour=9, minute=15).timestamp() * 1e9)
            end_time_ns = int(run_date.replace(hour=15, minute=30).timestamp() * 1e9)
            start_equity = 2000.0
            
            # Determine daily trades
            n_trades = random.randint(*profile["trades_per_day"])
            n_wins = int(n_trades * profile["win_rate"] + random.uniform(-2, 2))
            n_wins = max(0, min(n_trades, n_wins))
            n_losses = n_trades - n_wins
            
            # Calculate PnL
            win_pnls = [random.uniform(5, profile["avg_pnl_per_trade"] * 2) for _ in range(n_wins)]
            loss_pnls = [-random.uniform(1, abs(profile["avg_pnl_per_trade"]) * 1.5) for _ in range(n_losses)]
            total_pnl = sum(win_pnls) + sum(loss_pnls)
            total_fees = n_trades * profile["fee_per_trade"]
            net_pnl = total_pnl - total_fees
            
            end_equity = start_equity + net_pnl
            max_dd = random.uniform(0, profile["max_dd_pct"] * start_equity)
            kill_switch = random.random() < profile["kill_switch_prob"]
            
            hit_target = net_pnl >= 500
            
            # Insert run
            conn.execute("""
                INSERT INTO strategy_runs (
                    strategy_id, run_id, start_time_ns, end_time_ns,
                    start_equity, end_equity, total_pnl, total_fees,
                    total_trades, win_count, loss_count,
                    max_drawdown_pct, max_drawdown_abs,
                    kill_switch_hit, status, config_snapshot
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'completed', ?)
            """, (
                strategy_id, run_id, start_time_ns, end_time_ns,
                start_equity, end_equity, net_pnl, total_fees,
                n_trades, n_wins, n_losses,
                max_dd / start_equity, max_dd,
                1 if kill_switch else 0,
                json.dumps({"initial_equity": 2000, "symbols": ",".join(symbols)})
            ))
            
            runs.append({
                "run_id": run_id,
                "strategy_id": strategy_id,
                "strategy_name": strategy_name,
                "date": run_date,
                "start_time_ns": start_time_ns,
                "end_time_ns": end_time_ns,
                "start_equity": start_equity,
                "end_equity": end_equity,
                "total_pnl": net_pnl,
                "total_fees": total_fees,
                "n_trades": n_trades,
                "n_wins": n_wins,
                "n_losses": n_losses,
                "symbols": symbols,
                "kill_switch": kill_switch,
                "hit_target": hit_target,
            })
    
    conn.commit()
    return runs


def populate_trades_and_signals(conn, runs):
    """Populate trades and signals for each run."""
    trade_id = 0
    signal_id = 0
    
    for run in runs:
        strategy_name = run["strategy_name"]
        run_id = run["run_id"]
        strategy_id = run["strategy_id"]
        symbols = run["symbols"]
        n_trades = run["n_trades"]
        n_wins = run["n_wins"]
        
        start_ts = run["start_time_ns"]
        end_ts = run["end_time_ns"]
        duration_ns = end_ts - start_ts
        
        # Generate trades
        for i in range(n_trades):
            trade_id += 1
            symbol = random.choice(symbols)
            side = random.choice(["LONG", "SHORT"])
            
            # Entry time distributed through the day
            entry_time_ns = start_ts + int(duration_ns * random.random())
            entry_price = random.uniform(100, 50000) if "USDT" in symbol else random.uniform(500, 5000)
            quantity = random.uniform(0.01, 2.0) if "USDT" in symbol else random.uniform(10, 500)
            notional = entry_price * quantity
            
            # Determine if win
            is_win = i < n_wins
            if is_win:
                pnl_pct = random.uniform(0.005, 0.03)
                exit_reason = random.choices(["TAKE_PROFIT", "MAX_HOLD", "SIGNAL_REVERSAL"], [0.6, 0.2, 0.2])[0]
            else:
                pnl_pct = -random.uniform(0.005, 0.025)
                exit_reason = random.choices(["STOP_LOSS", "MAX_HOLD", "SIGNAL_REVERSAL"], [0.5, 0.3, 0.2])[0]
            
            gross_pnl = notional * pnl_pnl = notional * pnl_pct
            fees = notional * 0.0005 * 2  # entry + exit
            realized_pnl = gross_pnl - fees
            pnl_inr = realized_pnl * 83  # USDT to INR approx
            
            # Hold time
            hold_seconds = random.randint(60, 1800)
            exit_time_ns = entry_time_ns + hold_seconds * 1_000_000_000
            exit_price = entry_price * (1 + pnl_pct) if side == "LONG" else entry_price * (1 - pnl_pct)
            
            # Insert trade
            conn.execute("""
                INSERT INTO trades (
                    run_id, strategy_id, trade_id, symbol, side,
                    entry_price, exit_price, quantity, notional,
                    entry_time_ns, exit_time_ns, hold_seconds,
                    realized_pnl, gross_pnl, fees_paid, exit_reason,
                    is_open, pnl_inr
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?)
            """, (
                run_id, strategy_id, f"trade_{trade_id}", symbol, side,
                entry_price, exit_price, quantity, notional,
                entry_time_ns, exit_time_ns, hold_seconds,
                realized_pnl, gross_pnl, fees, exit_reason, pnl_inr
            ))
            
            # Insert corresponding signal
            signal_id += 1
            cascade_ratio = random.uniform(2.0, 8.0)
            ofi = random.uniform(-0.5, 0.5)
            lambda_long = random.uniform(0.001, 0.05)
            lambda_short = random.uniform(0.001, 0.05)
            lambda_net = lambda_long - lambda_short
            edge = random.uniform(0.002, 0.015)
            implied_prob = 0.5 + random.uniform(-0.15, 0.15)
            
            conn.execute("""
                INSERT INTO signals (
                    run_id, strategy_id, symbol, timestamp_ns,
                    direction, probability_up, cascade_ratio, ofi,
                    lambda_long, lambda_short, lambda_net, edge,
                    position_size_usdt, implied_prob, reasons_json, executed
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
            """, (
                run_id, strategy_id, symbol, entry_time_ns,
                side, implied_prob, cascade_ratio, ofi,
                lambda_long, lambda_short, lambda_net, edge,
                notional, implied_prob,
                json.dumps(["CASCADE_DETECTED", "OFI_CONFIRMED", "EDGE_SUFFICIENT"]),
            ))
            
            # Add some non-executed signals (2-3x more)
            for _ in range(random.randint(2, 4)):
                signal_id += 1
                ns_symbol = random.choice(symbols)
                ns_side = random.choice(["LONG", "SHORT", "NONE"])
                ns_time = start_ts + int(duration_ns * random.random())
                
                conn.execute("""
                    INSERT INTO signals (
                        run_id, strategy_id, symbol, timestamp_ns,
                        direction, probability_up, cascade_ratio, ofi,
                        lambda_long, lambda_short, lambda_net, edge,
                        position_size_usdt, implied_prob, reasons_json, executed
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)
                """, (
                    run_id, strategy_id, ns_symbol, ns_time,
                    ns_side, random.uniform(0.3, 0.7), random.uniform(1.0, 5.0),
                    random.uniform(-0.3, 0.3), random.uniform(0.001, 0.03),
                    random.uniform(0.001, 0.03), random.uniform(-0.02, 0.02),
                    random.uniform(0.0005, 0.01), random.uniform(1000, 5000),
                    0.5 + random.uniform(-0.2, 0.2),
                    json.dumps(["INSUFFICIENT_CASCADE", "COOLDOWN_ACTIVE"]),
                ))
        
        # Generate equity curve points (every 5 minutes during trading hours)
        equity = run["start_equity"]
        current_ts = start_ts
        interval_ns = 5 * 60 * 1_000_000_000  # 5 minutes
        
        while current_ts < end_ts:
            # Simulate equity changes
            equity += random.uniform(-50, 50)
            unrealized = random.uniform(-100, 100)
            daily_pnl = equity - run["start_equity"]
            drawdown_pct = max(0, -daily_pnl / run["start_equity"])
            drawdown_abs = max(0, -daily_pnl)
            open_pos = random.randint(0, 3)
            
            conn.execute("""
                INSERT INTO equity_curve (
                    run_id, strategy_id, timestamp_ns, equity,
                    unrealized_pnl, daily_pnl, drawdown_pct,
                    drawdown_abs, open_positions
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                run_id, strategy_id, current_ts, equity,
                unrealized, daily_pnl, drawdown_pct, drawdown_abs, open_pos
            ))
            current_ts += interval_ns
    
    conn.commit()
    print(f"Populated {trade_id} trades and {signal_id} signals")


def main():
    init_db()
    
    with sqlite3.connect(UNIFIED_DB) as conn:
        strategy_ids = populate_strategies(conn)
        print(f"Strategy IDs: {strategy_ids}")
        
        runs = create_demo_runs(conn, strategy_ids)
        print(f"Created {len(runs)} runs")
        
        populate_trades_and_signals(conn, runs)
        print("Demo data populated successfully!")
        
        # Print summary
        cursor = conn.execute("""
            SELECT s.name, COUNT(r.run_id) as runs, SUM(r.total_pnl) as total_pnl,
                   SUM(r.total_trades) as total_trades,
                   SUM(r.win_count) as wins, SUM(r.loss_count) as losses
            FROM strategy_runs r
            JOIN strategies s ON r.strategy_id = s.id
            GROUP BY s.name
        """)
        print("\nSummary:")
        for row in cursor.fetchall():
            wr = row[4] / (row[4] + row[5]) * 100 if (row[4] + row[5]) > 0 else 0
            print(f"  {row[0]}: {row[1]} runs, {row[3]} trades, {wr:.1f}% WR, PnL: {row[2]:.2f} INR")


if __name__ == "__main__":
    main()