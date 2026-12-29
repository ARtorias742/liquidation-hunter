#!/usr/bin/env python3
"""
Liquidation Hunter - Trading Engine Startup Script

Usage:
    python start_trading.py --mode paper --config config/trading.yaml
    python start_trading.py --mode live --capital 2000 --target 500
    python start_trading.py --mode backtest --config config/backtest.yaml
"""

import argparse
import asyncio
import sys
import os
from pathlib import Path

# Add scripts to path
sys.path.insert(0, str(Path(__file__).parent / "scripts"))

from scripts.trading_engine import main

if __name__ == "__main__":
    asyncio.run(main())