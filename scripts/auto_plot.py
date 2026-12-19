#!/usr/bin/env python3
"""
Auto-generate plots every N minutes and serve them via a simple HTTP endpoint.
Run this alongside the main bot for continuous plot updates.
"""
import asyncio
import time
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

async def generate_plots_periodically(interval_minutes: int = 5):
    """Run plot generation every interval_minutes."""
    print(f"Starting auto-plot generator (every {interval_minutes} minutes)")
    
    while True:
        try:
            print(f"\n[{time.strftime('%H:%M:%S')}] Generating plots...")
            result = subprocess.run([
                sys.executable, "scripts/generate_plots.py"
            ], capture_output=True, text=True, cwd=Path(__file__).parent.parent)
            
            if result.returncode == 0:
                print("Plots updated successfully")
            else:
                print(f"Error: {result.stderr}")
                
        except Exception as e:
            print(f"Exception: {e}")
        
        await asyncio.sleep(interval_minutes * 60)

if __name__ == "__main__":
    asyncio.run(generate_plots_periodically(5))