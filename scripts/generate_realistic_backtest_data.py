#!/usr/bin/env python3
"""
Generate realistic backtest data with:
- Realistic order book microstructure (based on Binance depth20)
- Realistic trade flow (aggTrades)
- Controlled liquidation cascades with Hawkes-like self-exciting properties
- Multiple symbols with different characteristics (Crypto, NSE Equities, MCX Commodities)
"""

import json
import random
import math
from datetime import datetime
from pathlib import Path


# Unified symbol configurations for all asset classes
SYMBOLS_CONFIG = {
    # Crypto (Binance perpetuals)
    "BTCUSDT": {
        "base_price": 47000,
        "tick_size": 0.1,
        "lot_size": 0.001,
        "typical_spread_bps": 1.5,
        "depth_levels": 20,
        "base_volume": 2.0,
        "volatility": 0.015,
    },
    "ETHUSDT": {
        "base_price": 1570,
        "tick_size": 0.01,
        "lot_size": 0.01,
        "typical_spread_bps": 2.0,
        "depth_levels": 20,
        "base_volume": 15.0,
        "volatility": 0.020,
    },
    "SOLUSDT": {
        "base_price": 60.5,
        "tick_size": 0.01,
        "lot_size": 0.1,
        "typical_spread_bps": 3.0,
        "depth_levels": 20,
        "base_volume": 500.0,
        "volatility": 0.035,
    },
    "BNBUSDT": {
        "base_price": 455,
        "tick_size": 0.01,
        "lot_size": 0.01,
        "typical_spread_bps": 2.5,
        "depth_levels": 20,
        "base_volume": 30.0,
        "volatility": 0.025,
    },
    # NSE Equities (Indian stocks)
    "RELIANCE": {
        "base_price": 2850,
        "tick_size": 0.05,
        "lot_size": 1,
        "typical_spread_bps": 3.0,
        "depth_levels": 10,
        "base_volume": 500,
        "volatility": 0.018,
    },
    "TCS": {
        "base_price": 3850,
        "tick_size": 0.05,
        "lot_size": 1,
        "typical_spread_bps": 2.5,
        "depth_levels": 10,
        "base_volume": 300,
        "volatility": 0.015,
    },
    "HDFCBANK": {
        "base_price": 1650,
        "tick_size": 0.05,
        "lot_size": 1,
        "typical_spread_bps": 3.5,
        "depth_levels": 10,
        "base_volume": 400,
        "volatility": 0.020,
    },
    "INFY": {
        "base_price": 1450,
        "tick_size": 0.05,
        "lot_size": 1,
        "typical_spread_bps": 3.0,
        "depth_levels": 10,
        "base_volume": 350,
        "volatility": 0.018,
    },
    "ICICIBANK": {
        "base_price": 1150,
        "tick_size": 0.05,
        "lot_size": 1,
        "typical_spread_bps": 4.0,
        "depth_levels": 10,
        "base_volume": 450,
        "volatility": 0.022,
    },
    "SBIN": {
        "base_price": 780,
        "tick_size": 0.05,
        "lot_size": 1,
        "typical_spread_bps": 5.0,
        "depth_levels": 10,
        "base_volume": 500,
        "volatility": 0.025,
    },
    "BHARTIARTL": {
        "base_price": 1150,
        "tick_size": 0.05,
        "lot_size": 1,
        "typical_spread_bps": 4.0,
        "depth_levels": 10,
        "base_volume": 400,
        "volatility": 0.020,
    },
    # MCX Commodities
    "GOLD": {
        "base_price": 62000,
        "tick_size": 1,
        "lot_size": 1,
        "typical_spread_bps": 2.0,
        "depth_levels": 15,
        "base_volume": 50,
        "volatility": 0.012,
    },
    "SILVER": {
        "base_price": 72000,
        "tick_size": 1,
        "lot_size": 1,
        "typical_spread_bps": 3.0,
        "depth_levels": 15,
        "base_volume": 40,
        "volatility": 0.018,
    },
    "CRUDEOIL": {
        "base_price": 6500,
        "tick_size": 1,
        "lot_size": 1,
        "typical_spread_bps": 4.0,
        "depth_levels": 15,
        "base_volume": 60,
        "volatility": 0.030,
    },
    "COPPER": {
        "base_price": 750,
        "tick_size": 0.05,
        "lot_size": 1,
        "typical_spread_bps": 3.5,
        "depth_levels": 15,
        "base_volume": 80,
        "volatility": 0.022,
    },
    "ZINC": {
        "base_price": 240,
        "tick_size": 0.05,
        "lot_size": 1,
        "typical_spread_bps": 4.0,
        "depth_levels": 15,
        "base_volume": 100,
        "volatility": 0.025,
    },
    "NATURALGAS": {
        "base_price": 180,
        "tick_size": 0.1,
        "lot_size": 1,
        "typical_spread_bps": 5.0,
        "depth_levels": 15,
        "base_volume": 120,
        "volatility": 0.035,
    },
}


def generate_order_book(symbol: str, config: dict, mid_price: float, timestamp: int):
    """Generate realistic L2 order book."""
    spread = mid_price * config["typical_spread_bps"] / 10000
    best_bid = mid_price - spread / 2
    best_ask = mid_price + spread / 2
    
    tick = config["tick_size"]
    best_bid = round(best_bid / tick) * tick
    best_ask = round(best_ask / tick) * tick
    
    bids = []
    asks = []
    
    for i in range(config["depth_levels"]):
        bid_price = best_bid - i * tick
        ask_price = best_ask + i * tick
        
        base_vol = config["base_volume"] * math.exp(-i * 0.15)
        vol_mult = random.uniform(0.5, 2.0)
        bid_vol = round(base_vol * vol_mult / config["lot_size"]) * config["lot_size"]
        ask_vol = round(base_vol * random.uniform(0.5, 2.0) / config["lot_size"]) * config["lot_size"]
        
        # Whale orders
        if random.random() < 0.05:
            bid_vol *= random.uniform(5, 20)
        if random.random() < 0.05:
            ask_vol *= random.uniform(5, 20)
        
        bids.append([round(bid_price, 2), round(bid_vol, 4)])
        asks.append([round(ask_price, 2), round(ask_vol, 4)])
    
    return {
        "event_type": "depth",
        "symbol": symbol,
        "bids": bids,
        "asks": asks,
        "timestamp_exchange": timestamp,
        "timestamp_local": timestamp,
        "last_update_id": random.randint(1_000_000, 9_999_999),
    }


def generate_agg_trade(symbol: str, config: dict, mid_price: float, timestamp: int):
    """Generate realistic aggregated trade."""
    base_size = config["base_volume"] * random.uniform(0.01, 0.5)
    size = round(base_size / config["lot_size"]) * config["lot_size"]
    
    spread = mid_price * config["typical_spread_bps"] / 10000
    is_buy = random.random() > 0.5
    if is_buy:
        price = mid_price + spread / 2 * random.uniform(0, 1)
    else:
        price = mid_price - spread / 2 * random.uniform(0, 1)
    
    price = round(price / config["tick_size"]) * config["tick_size"]
    
    return {
        "event_type": "aggTrade",
        "symbol": symbol,
        "price": price,
        "quantity": size,
        "side": "BUY" if is_buy else "SELL",
        "timestamp_exchange": timestamp,
        "timestamp_local": timestamp,
        "trade_id": random.randint(1_000_000_000, 9_999_999_999),
    }


def generate_liquidation_cascade(symbol: str, config: dict, mid_price: float, 
                                  start_ts: int, duration_sec: int, 
                                  intensity: float, side: str):
    """Generate a realistic liquidation cascade with Hawkes-like self-excitation."""
    events = []
    num_events = random.randint(8, 25)
    
    current_ts = start_ts
    
    for i in range(num_events):
        progress = i / num_events
        base_rate = intensity * (1 + 2 * (1 - progress))
        inter_event = random.expovariate(base_rate * 10)
        inter_event = min(inter_event, duration_sec / num_events * 2)
        current_ts += int(inter_event * 1000)
        
        if current_ts > start_ts + duration_sec * 1000:
            break
        
        size_multiplier = 1.0 + intensity * (1 - abs(progress - 0.5) * 2)
        base_size = config["base_volume"] * random.uniform(5.0, 50.0) * size_multiplier  # Larger for Hawkes
        size = round(base_size / config["lot_size"]) * config["lot_size"]
        
        spread = mid_price * config["typical_spread_bps"] / 10000
        price = mid_price + random.uniform(-spread, spread)
        price = round(price / config["tick_size"]) * config["tick_size"]
        
        events.append({
            "event_type": "liquidation",
            "symbol": symbol,
            "side": side,
            "price": price,
            "quantity": round(size, 4),
            "timestamp_exchange": current_ts,
            "timestamp_local": current_ts,
        })
    
    return events


def generate_market_data(duration_hours: float = 4.0, output_file: Path = None):
    """Generate complete realistic market data for backtesting."""
    
    if output_file is None:
        output_file = Path(f"data/backtest_data_{int(duration_hours)}h.jsonl")
    
    output_file.parent.mkdir(parents=True, exist_ok=True)
    
    symbols_list = list(SYMBOLS_CONFIG.keys())
    
    duration_ms = int(duration_hours * 3_600_000)
    start_ts = int(datetime.now().timestamp() * 1000) - duration_ms
    end_ts = start_ts + duration_ms
    
    print(f"Generating {duration_hours}h of market data for {len(symbols_list)} symbols...")
    print(f"Time range: {datetime.fromtimestamp(start_ts/1000)} to {datetime.fromtimestamp(end_ts/1000)}")
    
    total_events = 0
    total_liquidations = 0
    
    # Initialize prices
    prices = {s: c["base_price"] for s, c in SYMBOLS_CONFIG.items()}
    
    with open(output_file, 'w') as f:
        current_ts = start_ts
        
        # Generate cascade schedule (only for crypto symbols)
        crypto_symbols = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT"]
        cascade_interval_min = random.randint(20, 40)
        num_cascades = int(duration_hours * 60 / cascade_interval_min)
        
        cascade_schedule = []
        for i in range(num_cascades):
            cascade_ts = start_ts + i * cascade_interval_min * 60_000 + random.randint(-5, 5) * 60_000
            cascade_symbol = random.choice(crypto_symbols)
            cascade_side = random.choice(["SELL", "BUY"])
            cascade_intensity = random.uniform(0.5, 2.0)
            cascade_duration = random.randint(60, 300)
            cascade_schedule.append((cascade_ts, cascade_symbol, cascade_side, cascade_intensity, cascade_duration))
        
        print(f"Scheduled {num_cascades} liquidation cascades on crypto symbols")
        
        cascade_idx = 0
        
        while current_ts < end_ts:
            # Check for cascade at this time
            if cascade_idx < len(cascade_schedule):
                cascade_ts, cascade_symbol, cascade_side, intensity, duration = cascade_schedule[cascade_idx]
                if current_ts >= cascade_ts and current_ts < cascade_ts + duration * 1000:
                    config = SYMBOLS_CONFIG[cascade_symbol]
                    mid_price = prices[cascade_symbol]
                    cascade_events = generate_liquidation_cascade(
                        cascade_symbol, config, mid_price,
                        current_ts, duration, intensity, cascade_side
                    )
                    for e in cascade_events:
                        f.write(json.dumps(e) + '\n')
                        total_liquidations += 1
                    total_events += len(cascade_events)
                    cascade_idx += 1
                    current_ts += random.randint(100, 500)
                    continue
            
            # Generate regular market data for each symbol
            for symbol in symbols_list:
                config = SYMBOLS_CONFIG[symbol]
                
                # Price evolution
                vol = config["volatility"] / math.sqrt(3600)
                drift = random.uniform(-vol, vol)
                prices[symbol] = max(0.01, prices[symbol] * (1 + drift))
                mid_price = prices[symbol]
                
                # Depth update (~10/sec per symbol)
                if random.random() < 0.1:
                    depth_event = generate_order_book(symbol, config, mid_price, current_ts)
                    f.write(json.dumps(depth_event) + '\n')
                    total_events += 1
                
                # AggTrade (~5/sec per symbol)
                if random.random() < 0.05:
                    trade_event = generate_agg_trade(symbol, config, mid_price, current_ts)
                    f.write(json.dumps(trade_event) + '\n')
                    total_events += 1
            
            current_ts += 100
            
            if total_events % 50000 == 0 and total_events > 0:
                elapsed = (current_ts - start_ts) / 3_600_000
                print(f"  Progress: {elapsed:.2f}/{duration_hours}h, Events: {total_events}, Liquidations: {total_liquidations}")
    
    print(f"\nGenerated {output_file}")
    print(f"Total events: {total_events}")
    print(f"Liquidation events: {total_liquidations}")
    print(f"Symbols: {symbols_list}")
    
    return output_file


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--hours", type=float, default=4.0, help="Duration in hours")
    parser.add_argument("--output", type=str, default=None, help="Output file")
    args = parser.parse_args()
    
    output = Path(args.output) if args.output else None
    generate_market_data(args.hours, output)