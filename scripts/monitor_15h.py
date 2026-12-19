#!/usr/bin/env python3
"""
Monitor the bot for 15 hours with periodic status updates.
"""
import asyncio
import requests
import time
from datetime import datetime, timedelta
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent.parent))

async def monitor_bot(duration_hours: int = 15, check_interval_minutes: int = 10):
    """Monitor bot status for specified duration."""
    start_time = datetime.now()
    end_time = start_time + timedelta(hours=duration_hours)
    
    print(f"=" * 60)
    print(f"LIQUIDATION HUNTER - 15 HOUR MONITOR")
    print(f"=" * 60)
    print(f"Start:  {start_time.strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"End:    {end_time.strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"Check interval: {check_interval_minutes} minutes")
    print(f"=" * 60)
    
    check_count = 0
    
    while datetime.now() < end_time:
        check_count += 1
        current_time = datetime.now()
        elapsed = current_time - start_time
        remaining = end_time - current_time
        
        print(f"\n[{current_time.strftime('%H:%M:%S')}] CHECK #{check_count}")
        print(f"  Elapsed: {str(elapsed).split('.')[0]} | Remaining: {str(remaining).split('.')[0]}")
        
        try:
            # Check API
            resp = requests.get('http://localhost:8000/api/state', timeout=5)
            state = resp.json()
            
            print(f"  Equity: {state['equity']:.4f} USDT")
            print(f"  Daily PnL: {state['daily_pnl']:+.4f} USDT")
            print(f"  Total Trades: {state['total_trades']}")
            print(f"  Open Positions: {len(state['open_positions'])}")
            
            # Check cascade alerts
            resp = requests.get('http://localhost:8000/api/cascade-alerts', timeout=5)
            alerts = resp.json()
            if alerts['alerts']:
                print(f"  ⚡ CASCADE ALERTS:")
                for a in alerts['alerts']:
                    print(f"    {a['symbol']}: {a['direction']} (ratio={a['cascade_ratio']:.2f}x)")
            else:
                print(f"  Cascade Alerts: None (waiting for ≥3.0x)")
            
            # Check recent signals
            resp = requests.get('http://localhost:8000/api/signals/recent?limit=5', timeout=5)
            signals = resp.json()
            if signals['signals']:
                print(f"  Recent Signals:")
                for s in signals['signals'][:3]:
                    print(f"    {s['symbol']} {s['direction']} @ {s['entry_price']:.2f} (edge={s['edge']:.4f})")
            
            # Check Hawkes intensities
            for symbol in ['BTCUSDT', 'ETHUSDT', 'SOLUSDT']:
                if symbol in state['symbols']:
                    s = state['symbols'][symbol]
                    print(f"  {symbol}: λ_long={s['lambda_long']:.4f} λ_short={s['lambda_short']:.4f} OFI={s.get('ofi', 0):.3f}")
                    
        except Exception as e:
            print(f"  Error checking status: {e}")
        
        # Check if plots were updated
        plot_dir = Path("docs/plots")
        if plot_dir.exists():
            files = list(plot_dir.glob("*.png"))
            if files:
                latest = max(files, key=lambda f: f.stat().st_mtime)
                age = (time.time() - latest.stat().st_mtime) / 60
                print(f"  Latest plot: {latest.name} ({age:.1f} min ago)")
        
        # Sleep until next check
        if datetime.now() < end_time:
            print(f"  Next check in {check_interval_minutes} minutes...")
            await asyncio.sleep(check_interval_minutes * 60)
    
    print(f"\n{'=' * 60}")
    print(f"MONITORING COMPLETE - 15 HOURS ELAPSED")
    print(f"{'=' * 60}")

if __name__ == "__main__":
    asyncio.run(monitor_bot(15, 10))