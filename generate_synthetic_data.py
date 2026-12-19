#!/usr/bin/env python3
"""
Generate synthetic market data for testing strategies.

Creates realistic liquidation, depth, and trade events for:
- Crypto (Binance-style)
- NSE Equities (Indian stocks)
- MCX Commodities (Indian futures)
"""
from __future__ import annotations

import argparse
import json
import random
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass
class MarketConfig:
    """Configuration for synthetic market generation."""
    symbol: str
    base_price: float
    tick_size: float
    lot_size: float
    volatility: float  # Annualized volatility
    liquidation_rate: float  # Liquidations per hour
    avg_liquidation_size: float  # In base currency
    depth_levels: int = 20
    spread_bps: float = 2.0


CRYPTO_MARKETS = [
    MarketConfig("BTCUSDT", 50000, 0.1, 0.001, 0.60, 50, 10.0),
    MarketConfig("ETHUSDT", 3000, 0.01, 0.01, 0.80, 40, 50.0),
    MarketConfig("SOLUSDT", 100, 0.001, 0.1, 1.20, 30, 500.0),
    MarketConfig("BNBUSDT", 400, 0.01, 0.01, 0.90, 20, 20.0),
]

NSE_MARKETS = [
    MarketConfig("RELIANCE", 2500, 0.05, 1, 0.25, 5, 100000),  # 1L shares
    MarketConfig("TCS", 3500, 0.05, 1, 0.20, 3, 50000),
    MarketConfig("HDFCBANK", 1600, 0.05, 1, 0.22, 4, 80000),
    MarketConfig("INFY", 1400, 0.05, 1, 0.23, 4, 70000),
    MarketConfig("ICICIBANK", 950, 0.05, 1, 0.28, 5, 120000),
    MarketConfig("SBIN", 600, 0.05, 1, 0.30, 6, 200000),
    MarketConfig("BHARTIARTL", 1100, 0.05, 1, 0.26, 4, 90000),
]

MCX_MARKETS = [
    MarketConfig("GOLD", 62000, 1, 1, 0.15, 10, 1),  # 1 kg lot
    MarketConfig("SILVER", 72000, 1, 1, 0.20, 8, 30),  # 30 kg lot
    MarketConfig("CRUDEOIL", 6500, 1, 1, 0.35, 15, 100),  # 100 bbl lot
    MarketConfig("COPPER", 750, 0.05, 1, 0.25, 6, 2500),  # 2500 kg lot
    MarketConfig("ZINC", 250, 0.05, 1, 0.28, 5, 5000),  # 5000 kg lot
    MarketConfig("NATURALGAS", 250, 0.1, 1, 0.45, 12, 1250),  # 1250 mmBtu lot
]


def generate_depth_snapshot(config: MarketConfig, mid_price: float, timestamp_ms: int) -> dict[str, Any]:
    """Generate a realistic order book snapshot."""
    half_spread = mid_price * config.spread_bps / 10000 / 2
    best_bid = round(mid_price - half_spread, int(-round(config.tick_size).bit_length()) if config.tick_size < 1 else 2)
    best_ask = round(mid_price + half_spread, int(-round(config.tick_size).bit_length()) if config.tick_size < 1 else 2)

    bids = []
    asks = []

    # Generate levels with exponential size decay
    for i in range(config.depth_levels):
        level_spread = half_spread * (i + 1) * 1.5
        bid_price = round(mid_price - level_spread, 2 if config.tick_size < 1 else 0)
        ask_price = round(mid_price + level_spread, 2 if config.tick_size < 1 else 0)

        # Size decreases with distance from mid
        base_size = config.avg_liquidation_size * random.uniform(0.5, 3.0)
        size_decay = 0.7 ** i
        bid_size = round(base_size * size_decay * random.uniform(0.8, 1.2), 4)
        ask_size = round(base_size * size_decay * random.uniform(0.8, 1.2), 4)

        bids.append([bid_price, bid_size])
        asks.append([ask_price, ask_size])

    return {
        "event_type": "depth",
        "symbol": config.symbol,
        "bids": bids,
        "asks": asks,
        "timestamp_exchange": timestamp_ms,
        "last_update_id": random.randint(1000000, 9999999),
    }


def generate_liquidation(config: MarketConfig, mid_price: float, timestamp_ms: int, cascade_intensity: float = 1.0) -> dict[str, Any]:
    """Generate a liquidation event."""
    # Direction: during cascade, more likely to be in trend direction
    is_long_liq = random.random() < 0.5  # 50/50 baseline
    side = "SELL" if is_long_liq else "BUY"

    # Size with cascade multiplier
    size = config.avg_liquidation_size * random.lognormvariate(0, 0.8) * cascade_intensity
    size = round(size, 4 if config.tick_size < 1 else 0)

    # Price near mid with some slippage
    slippage = random.uniform(-0.5, 0.5) * config.tick_size
    price = round(mid_price + slippage, 2 if config.tick_size < 1 else 0)

    return {
        "event_type": "liquidation",
        "symbol": config.symbol,
        "side": side,
        "price": price,
        "quantity": size,
        "timestamp_exchange": timestamp_ms,
    }


def generate_agg_trade(config: MarketConfig, mid_price: float, timestamp_ms: int) -> dict[str, Any]:
    """Generate an aggregated trade event."""
    is_buyer_maker = random.random() < 0.5
    price = round(mid_price + random.uniform(-1, 1) * config.tick_size, 2 if config.tick_size < 1 else 0)
    quantity = round(config.avg_liquidation_size * random.uniform(0.1, 2.0), 4)

    return {
        "event_type": "trade",
        "symbol": config.symbol,
        "price": price,
        "quantity": quantity,
        "timestamp_exchange": timestamp_ms,
        "is_buyer_maker": is_buyer_maker,
        "trade_id": random.randint(100000000, 999999999),
    }


def simulate_market(
    config: MarketConfig,
    duration_hours: float,
    start_timestamp_ms: int,
    cascade_periods: list[tuple[float, float, float]] | None = None,
) -> list[dict[str, Any]]:
    """
    Simulate market events for a given duration.

    Args:
        config: Market configuration
        duration_hours: Simulation duration in hours
        start_timestamp_ms: Starting timestamp in milliseconds
        cascade_periods: List of (start_hour, end_hour, intensity) for liquidation cascades
    """
    events = []
    current_price = config.base_price
    timestamp_ms = start_timestamp_ms

    # Event intervals (ms)
    depth_interval_ms = 100  # 10 updates/second
    trade_interval_ms = 500  # 2 trades/second avg
    liq_interval_ms = int(3600000 / config.liquidation_rate)  # Based on rate

    next_depth = timestamp_ms
    next_trade = timestamp_ms
    next_liq = timestamp_ms

    end_timestamp_ms = start_timestamp_ms + int(duration_hours * 3600000)

    # Volatility per ms
    vol_per_ms = config.volatility / (252 * 6.5 * 3600 * 1000) ** 0.5  # Approx

    while timestamp_ms < end_timestamp_ms:
        # Determine current cascade intensity
        cascade_intensity = 1.0
        current_hour = (timestamp_ms - start_timestamp_ms) / 3600000
        if cascade_periods:
            for start_h, end_h, intensity in cascade_periods:
                if start_h <= current_hour < end_h:
                    cascade_intensity = intensity
                    break

        # Generate depth update
        if timestamp_ms >= next_depth:
            depth_event = generate_depth_snapshot(config, current_price, timestamp_ms)
            events.append(depth_event)
            next_depth += depth_interval_ms

        # Generate trade
        if timestamp_ms >= next_trade:
            trade_event = generate_agg_trade(config, current_price, timestamp_ms)
            events.append(trade_event)
            next_trade += int(trade_interval_ms * random.uniform(0.5, 2.0))

        # Generate liquidation
        if timestamp_ms >= next_liq:
            liq_event = generate_liquidation(config, current_price, timestamp_ms, cascade_intensity)
            events.append(liq_event)
            next_liq += int(liq_interval_ms * random.uniform(0.3, 3.0))

        # Update price (random walk with drift)
        drift = 0  # No drift for now
        shock = random.gauss(0, vol_per_ms * current_price)
        current_price = max(current_price * 0.5, current_price + shock)  # Floor at 50%

        # Advance timestamp to next event
        next_event = min(next_depth, next_trade, next_liq)
        timestamp_ms = next_event

    # Sort by timestamp
    events.sort(key=lambda e: e["timestamp_exchange"])
    return events


def generate_crypto_data(output_file: Path, hours: float = 24, cascade_periods: list | None = None):
    """Generate crypto market data."""
    all_events = []
    start_ts = int(time.time() * 1000) - int(hours * 3600000)

    # Default cascade periods if not provided
    if cascade_periods is None:
        cascade_periods = [
            (2, 3, 5.0),    # Hour 2-3: 5x cascade
            (8, 9, 3.0),    # Hour 8-9: 3x cascade
            (14, 14.5, 8.0), # Hour 14-14.5: 8x cascade (major)
            (20, 21, 4.0),   # Hour 20-21: 4x cascade
        ]

    for config in CRYPTO_MARKETS:
        print(f"Generating {config.symbol}...")
        events = simulate_market(config, hours, start_ts, cascade_periods)
        all_events.extend(events)
        print(f"  Generated {len(events)} events")

    # Sort all events by timestamp
    all_events.sort(key=lambda e: e["timestamp_exchange"])

    # Write to JSONL
    with open(output_file, "w") as f:
        for event in all_events:
            f.write(json.dumps(event) + "\n")

    print(f"Total events: {len(all_events)} written to {output_file}")


def generate_nse_data(output_file: Path, hours: float = 6.5, cascade_periods: list | None = None):
    """Generate NSE equity market data (market hours only)."""
    all_events = []
    # NSE hours: 9:15 AM - 3:30 PM IST
    start_ts = int(time.time() * 1000) - int(hours * 3600000)

    if cascade_periods is None:
        cascade_periods = [
            (0.5, 1.0, 4.0),   # Opening volatility
            (3.0, 3.5, 3.0),   # Mid-day
            (5.5, 6.0, 5.0),   # Closing auction
        ]

    for config in NSE_MARKETS:
        print(f"Generating {config.symbol}...")
        events = simulate_market(config, hours, start_ts, cascade_periods)
        all_events.extend(events)
        print(f"  Generated {len(events)} events")

    all_events.sort(key=lambda e: e["timestamp_exchange"])

    with open(output_file, "w") as f:
        for event in all_events:
            f.write(json.dumps(event) + "\n")

    print(f"Total events: {len(all_events)} written to {output_file}")


def generate_mcx_data(output_file: Path, hours: float = 12, cascade_periods: list | None = None):
    """Generate MCX commodity market data (extended hours)."""
    all_events = []
    # MCX hours: 9:00 AM - 11:30/11:55 PM IST
    start_ts = int(time.time() * 1000) - int(hours * 3600000)

    if cascade_periods is None:
        cascade_periods = [
            (1, 2, 4.0),    # Morning session
            (5, 6, 6.0),    # European open overlap
            (9, 10, 5.0),   # US open overlap
        ]

    for config in MCX_MARKETS:
        print(f"Generating {config.symbol}...")
        events = simulate_market(config, hours, start_ts, cascade_periods)
        all_events.extend(events)
        print(f"  Generated {len(events)} events")

    all_events.sort(key=lambda e: e["timestamp_exchange"])

    with open(output_file, "w") as f:
        for event in all_events:
            f.write(json.dumps(event) + "\n")

    print(f"Total events: {len(all_events)} written to {output_file}")


def main():
    parser = argparse.ArgumentParser(description="Generate synthetic market data")
    parser.add_argument("--market", choices=["crypto", "nse", "mcx", "all"], default="crypto")
    parser.add_argument("--hours", type=float, default=24, help="Simulation hours")
    parser.add_argument("--output-dir", default="data/synthetic", help="Output directory")
    parser.add_argument("--seed", type=int, default=42, help="Random seed")

    args = parser.parse_args()

    random.seed(args.seed)

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    if args.market in ("crypto", "all"):
        generate_crypto_data(output_dir / "crypto_24h.jsonl", hours=args.hours)

    if args.market in ("nse", "all"):
        generate_nse_data(output_dir / "nse_6h.jsonl", hours=min(args.hours, 6.5))

    if args.market in ("mcx", "all"):
        generate_mcx_data(output_dir / "mcx_12h.jsonl", hours=min(args.hours, 12))


if __name__ == "__main__":
    main()