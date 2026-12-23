#!/usr/bin/env python3
"""
Unified Data Manager - Single Interface for All Market Data

Provides unified access to:
- NSE/BSE Equities (Large/Mid/Small cap)
- NSE/BSE Derivatives (F&O)
- MCX/NCDEX Commodities
- International Crypto (Binance, Bybit, OKX, Deribit, Delta, etc.)
- International Commodities (CME, ICE, LME, etc.)
- Forex
- US Equities
"""

import asyncio
import json
import os
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Set

# Import our universe definitions
from scripts.universe_definitions import (
    get_all_nse_symbols,
    get_symbols_by_sector,
    get_mcx_symbols,
    get_ncdex_symbols,
    get_all_binance_futures_symbols,
    get_all_crypto_spot_symbols,
    get_all_forex_pairs,
    CRYPTO_EXCHANGES,
    COMMODITY_UNIVERSE,
    FOREX_PAIRS,
    INDIAN_EQUITY_UNIVERSE,
    US_EQUITY_UNIVERSE,
)


# =====================================================================
# Data Models
# =====================================================================

@dataclass
class MarketData:
    """Unified market data structure"""
    symbol: str
    exchange: str
    asset_class: str  # equity, derivative, commodity, crypto, forex
    timestamp: int  # Unix ms
    data: Dict  # Raw data
    
    def to_dict(self) -> Dict:
        return {
            "symbol": self.symbol,
            "exchange": self.exchange,
            "asset_class": self.asset_class,
            "timestamp": self.timestamp,
            "data": self.data
        }


@dataclass
class Subscription:
    """Subscription request"""
    exchange: str
    symbols: List[str]
    channels: List[str]  # depth, trades, liquidations, ticker, etc.
    kwargs: Dict = field(default_factory=dict)


# =====================================================================
# Feed Adapter Interface
# =====================================================================

class FeedAdapter(ABC):
    """Abstract base for feed adapters"""
    
    def __init__(self, on_data: Callable[[MarketData], None]):
        self.on_data = on_data
        self.subscriptions: List[Subscription] = []
        self.running = False
    
    @abstractmethod
    async def connect(self) -> bool:
        """Establish connection"""
        pass
    
    @abstractmethod
    async def disconnect(self) -> None:
        """Close connection"""
        pass
    
    @abstractmethod
    async def subscribe(self, subscription: Subscription) -> bool:
        """Subscribe to symbols/channels"""
        pass
    
    @abstractmethod
    async def unsubscribe(self, subscription: Subscription) -> bool:
        """Unsubscribe from symbols/channels"""
        pass
    
    def _emit(self, market_data: MarketData):
        """Emit data to callback"""
        try:
            if asyncio.iscoroutinefunction(self.on_data):
                asyncio.create_task(self.on_data(market_data))
            else:
                self.on_data(market_data)
        except Exception as e:
            print(f"Data callback error: {e}")


# =====================================================================
# Binance Adapter
# =====================================================================

class BinanceAdapter(FeedAdapter):
    """Binance Futures/Spot WebSocket Adapter"""
    
    def __init__(self, on_data: Callable[[MarketData], None], testnet: bool = False):
        super().__init__(on_data)
        self.testnet = testnet
        self.base_url = "wss://stream.binancefuture.com" if testnet else "wss://fstream.binance.com"
        self.spot_url = "wss://testnet.binance.vision" if testnet else "wss://stream.binance.com:9443"
        self._ws = None
        self._spot_ws = None
        self._running = False
        self._reconnect_delay = 1
        self._max_reconnect_delay = 60
        self._symbol_map = {}  # stream -> symbol
    
    async def connect(self) -> bool:
        self._running = True
        return True
    
    async def disconnect(self) -> None:
        self._running = False
        if self._ws:
            await self._ws.close()
        if self._spot_ws:
            await self._spot_ws.close()
    
    def _build_futures_url(self, symbols: List[str], channels: List[str]) -> str:
        streams = []
        for sym in symbols:
            s = sym.lower().replace("usdt", "usdt")
            for ch in channels:
                if ch == "liquidation":
                    streams.append(f"{s}@forceOrder@arr")
                elif ch == "depth":
                    streams.append(f"{s}@depth20@100ms")
                elif ch == "trade":
                    streams.append(f"{s}@aggTrade")
                elif ch == "ticker":
                    streams.append(f"{s}@ticker")
        return f"{self.base_url}/stream?streams={'/'.join(streams)}"
    
    def _build_spot_url(self, symbols: List[str], channels: List[str]) -> str:
        streams = []
        for sym in symbols:
            s = sym.lower().replace("usdt", "usdt")
            for ch in channels:
                if ch == "depth":
                    streams.append(f"{s}@depth20@100ms")
                elif ch == "trade":
                    streams.append(f"{s}@trade")
                elif ch == "ticker":
                    streams.append(f"{s}@ticker@100ms")
        return f"{self.spot_url}/stream?streams={'/'.join(streams)}"
    
    async def subscribe(self, subscription: Subscription) -> bool:
        if not self._running:
            return False
        
        symbols = [s.upper() for s in subscription.symbols]
        channels = subscription.channels
        
        is_futures = any("PERP" in s or "USDT" in s for s in symbols)
        url = self._build_futures_url(symbols, channels) if is_futures else self._build_spot_url(symbols, channels)
        
        try:
            ws = await websockets.connect(url, ping_interval=20, ping_timeout=10)
            if is_futures:
                self._ws = ws
            else:
                self._spot_ws = ws
            
            # Store mapping
            for s in symbols:
                self._symbol_map[s] = s
            
            asyncio.create_task(self._listen(ws, is_futures))
            return True
        except Exception as e:
            print(f"Binance subscribe error: {e}")
            return False
    
    async def _listen(self, ws, is_futures: bool):
        try:
            async for message in ws:
                if not self._running:
                    break
                await self._handle_message(message, is_futures)
        except Exception as e:
            print(f"Binance listen error: {e}")
            if self._running:
                await asyncio.sleep(self._reconnect_delay)
                self._reconnect_delay = min(self._reconnect_delay * 2, self._max_reconnect_delay)
    
    async def _handle_message(self, message: str, is_futures: bool):
        try:
            data = json.loads(message)
            
            if "stream" in data and "data" in data:
                stream = data["stream"]
                payload = data["data"]
                
                # Identify symbol from stream
                symbol = stream.split("@")[0].upper()
                
                if "@forceOrder" in stream or "!forceOrder" in stream:
                    await self._parse_liquidation(symbol, payload, is_futures)
                elif "@depth" in stream:
                    await self._parse_depth(symbol, payload)
                elif "@aggTrade" in stream or "@trade" in stream:
                    await self._parse_trade(symbol, payload)
                elif "@ticker" in stream:
                    await self._parse_ticker(symbol, payload)
        except Exception as e:
            print(f"Binance message error: {e}")
    
    async def _parse_liquidation(self, symbol: str, data: Dict, is_futures: bool):
        order = data.get("o", {})
        self._emit(MarketData(
            symbol=symbol,
            exchange="binance_futures" if is_futures else "binance_spot",
            asset_class="derivative" if is_futures else "spot",
            timestamp=int(time.time() * 1000),
            data={
                "side": order.get("S"),
                "price": float(order.get("p", 0)),
                "quantity": float(order.get("q", 0)),
                "status": order.get("X"),
            }
        ))
    
    async def _parse_depth(self, symbol: str, data: Dict):
        self._emit(MarketData(
            symbol=symbol,
            exchange="binance_futures" if "@depth20@100ms" in str(data) else "binance_spot",
            asset_class="derivative" if "20@100ms" in str(data) else "spot",
            timestamp=data.get("E", int(time.time() * 1000)),
            data={
                "bids": [[float(p), float(q)] for p, q in data.get("b", [])[:20]],
                "asks": [[float(p), float(q)] for p, q in data.get("a", [])[:20]],
            }
        ))
    
    async def _parse_trade(self, symbol: str, data: Dict):
        self._emit(MarketData(
            symbol=symbol,
            exchange="binance_futures",
            asset_class="derivative",
            timestamp=data.get("E", int(time.time() * 1000)),
            data={
                "price": float(data.get("p", 0)),
                "quantity": float(data.get("q", 0)),
                "side": "BUY" if data.get("m") else "SELL",
            }
        ))
    
    async def _parse_ticker(self, symbol: str, data: Dict):
        self._emit(MarketData(
            symbol=symbol,
            exchange="binance_futures",
            asset_class="derivative",
            timestamp=data.get("E", int(time.time() * 1000)),
            data={
                "price": float(data.get("c", 0)),
                "change_24h": float(data.get("P", 0)),
                "volume": float(data.get("v", 0)),
            }
        ))
    
    async def unsubscribe(self, subscription: Subscription) -> bool:
        # Binance doesn't support dynamic unsubscribe easily
        # Would need to reconnect with new subscription list
        return False


# =====================================================================
# Unified Data Manager
# =====================================================================

class UnifiedDataManager:
    """Single interface for all market data across all platforms"""
    
    def __init__(self, on_data: Callable[[MarketData], None]):
        self.on_data = on_data
        self.adapters: Dict[str, FeedAdapter] = {}
        self._running = False
        self._event_log: List[MarketData] = []
        self._max_log = 100000
        self._stats = {
            "total_events": 0,
            "by_exchange": {},
            "by_asset_class": {},
            "by_symbol": {},
            "start_time": time.time(),
        }
    
    def add_adapter(self, name: str, adapter: FeedAdapter):
        """Add a feed adapter"""
        self.adapters[name] = adapter
    
    def create_binance(self, name: str = "binance", testnet: bool = False):
        """Create Binance adapter"""
        adapter = BinanceAdapter(self._on_data, testnet)
        self.adapters[name] = adapter
        return adapter
    
    def _on_data(self, market_data: MarketData):
        """Central data handler with logging"""
        self._event_log.append(market_data)
        if len(self._event_log) > self._max_log:
            self._event_log = self._event_log[-self._max_log:]
        
        # Update stats
        self._stats["total_events"] += 1
        self._stats["by_exchange"][market_data.exchange] = self._stats["by_exchange"].get(market_data.exchange, 0) + 1
        self._stats["by_asset_class"][market_data.asset_class] = self._stats["by_asset_class"].get(market_data.asset_class, 0) + 1
        self._stats["by_symbol"][market_data.symbol] = self._stats["by_symbol"].get(market_data.symbol, 0) + 1
        
        # Forward to user callback
        try:
            if asyncio.iscoroutinefunction(self.on_data):
                asyncio.create_task(self.on_data(market_data))
            else:
                self.on_data(market_data)
        except Exception as e:
            print(f"Data callback error: {e}")
    
    async def start_all(self):
        """Start all adapters"""
        self._running = True
        for name, adapter in self.adapters.items():
            if hasattr(adapter, 'connect'):
                await adapter.connect()
            print(f"✅ Started adapter: {name}")
    
    async def stop_all(self):
        """Stop all adapters"""
        self._running = False
        for name, adapter in self.adapters.items():
            if hasattr(adapter, 'disconnect'):
                await adapter.disconnect()
            print(f"🛑 Stopped adapter: {name}")
    
    def get_stats(self) -> Dict:
        return {
            **self._stats,
            "uptime_seconds": time.time() - self._stats["start_time"],
            "active_adapters": list(self.adapters.keys()),
        }
    
    def get_recent_events(self, limit: int = 100) -> List[MarketData]:
        return self._event_log[-limit:]
    
    def subscribe(self, adapter_name: str, symbols: List[str], channels: List[str], **kwargs) -> bool:
        """Subscribe to symbols on adapter"""
        if adapter_name not in self.adapters:
            return False
        adapter = self.adapters[adapter_name]
        subscription = Subscription(
            exchange=adapter_name,
            symbols=symbols,
            channels=channels,
            kwargs=kwargs
        )
        if hasattr(adapter, 'subscribe'):
            return asyncio.create_task(adapter.subscribe(subscription))
        return False
    
    def get_symbols_for_exchange(self, exchange: str, asset_class: str = None) -> List[str]:
        """Get available symbols for exchange"""
        if exchange == "binance" or exchange == "binance_futures":
            return get_all_binance_futures_symbols()
        elif exchange == "binance_spot":
            return get_all_crypto_spot_symbols()
        elif exchange == "mcx":
            return get_mcx_symbols()
        elif exchange == "ncdex":
            return get_ncdex_symbols()
        elif exchange == "nse":
            return get_all_nse_symbols()
        elif exchange == "forex":
            return get_all_forex_pairs()
        elif exchange == "us_equity":
            return [s["symbol"] for s in US_EQUITY_UNIVERSE["large_cap"] + US_EQUITY_UNIVERSE["mid_cap"]]
        return []
    
    def get_symbol_info(self, symbol: str) -> Dict:
        """Get comprehensive info about a symbol"""
        info = {"symbol": symbol}
        
        # Check Indian equity
        for cap, sectors in INDIAN_EQUITY_UNIVERSE.items():
            for sector, stocks in sectors.items():
                for s in stocks:
                    if s["symbol"] == symbol:
                        info.update({
                            "market": "NSE",
                            "market_cap_category": cap,
                            "sector": sector,
                            "name": s["name"],
                            "market_cap_cr": s.get("market_cap_cr"),
                        })
                        return info
        
        # Check crypto
        for exchange, markets in CRYPTO_EXCHANGES.items():
            for market_type, symbols in markets.items():
                if symbol in symbols:
                    info.update({
                        "market": f"{exchange}_{market_type}",
                        "exchange": exchange,
                        "type": market_type,
                    })
                    return info
        
        # Check commodities
        for exchange, categories in COMMODITY_UNIVERSE.items():
            for category, contracts in categories.items():
                for c in contracts:
                    if c["symbol"] == symbol:
                        info.update({
                            "market": exchange,
                            "category": category,
                            "lot_size": c.get("lot_size"),
                            "tick_size": c.get("tick_size"),
                        })
                        return info
        
        # Check forex
        for category, pairs in FOREX_PAIRS.items():
            if symbol in pairs:
                info.update({
                    "market": "forex",
                    "category": category,
                })
                return info
        
        return info


# =====================================================================
# High-Level Data Collection
# =====================================================================

class DataCollector:
    """High-level data collection with automatic management"""
    
    def __init__(self, output_dir: str = "data/live"):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.manager = UnifiedDataManager(self._on_data)
        self._event_file = None
        self._write_buffer = []
        self._flush_count = 100
    
    def _on_data(self, data: MarketData):
        self._write_buffer.append(data.to_dict())
        if len(self._write_buffer) >= self._flush_count:
            self._flush()
    
    def _flush(self):
        if self._write_buffer and self._event_file:
            for evt in self._write_buffer:
                self._event_file.write(json.dumps(evt) + "\n")
            self._write_buffer.clear()
    
    async def collect_crypto_futures(self, 
                                     symbols: List[str] = None,
                                     duration_seconds: int = 3600,
                                     exchanges: List[str] = None):
        """Collect crypto futures data"""
        if symbols is None:
            symbols = get_all_binance_futures_symbols()[:20]
        if exchanges is None:
            exchanges = ["binance"]
        
        # Create adapters
        for ex in exchanges:
            if ex == "binance":
                self.manager.create_binance(f"binance_futures", testnet=False)
        
        # Subscribe
        for name in self.manager.adapters:
            await self.manager.adapters[name].subscribe(
                Subscription(
                    exchange=name,
                    symbols=symbols,
                    channels=["liquidation", "depth", "trade", "ticker"]
                )
            )
        
        # Start collection
        self._event_file = open(self.output_dir / f"crypto_futures_{datetime.now().strftime('%Y%m%d_%H%M%S')}.jsonl", "w")
        await self.manager.start_all()
        
        # Run for duration
        await asyncio.sleep(duration_seconds)
        
        await self.manager.stop_all()
        self._flush()
        self._event_file.close()
        
        return self.manager.get_stats()
    
    async def collect_crypto_spot(self,
                                  symbols: List[str] = None,
                                  duration_seconds: int = 3600):
        """Collect crypto spot data"""
        if symbols is None:
            symbols = get_all_crypto_spot_symbols()[:20]
        
        self.manager.create_binance("binance_spot", testnet=False)
        
        await self.manager.adapters["binance_spot"].subscribe(
            Subscription(
                exchange="binance_spot",
                symbols=symbols,
                channels=["depth", "trade", "ticker"]
            )
        )
        
        self._event_file = open(self.output_dir / f"crypto_spot_{datetime.now().strftime('%Y%m%d_%H%M%S')}.jsonl", "w")
        await self.manager.start_all()
        await asyncio.sleep(duration_seconds)
        await self.manager.stop_all()
        self._flush()
        self._event_file.close()
        return self.manager.get_stats()
    
    async def collect_forex(self,
                           pairs: List[str] = None,
                           duration_seconds: int = 3600):
        """Collect forex data (placeholder - needs forex feed)"""
        if pairs is None:
            pairs = FOREX_PAIRS["MAJORS"]
        print("Forex collection requires forex feed implementation")
        return {"status": "not_implemented"}
    
    async def collect_equity_nse(self,
                                 symbols: List[str] = None,
                                 duration_seconds: int = 23400):  # Market hours
        """Collect NSE equity data (placeholder - needs Kite Connect)"""
        if symbols is None:
            symbols = get_all_nse_symbols()[:50]
        print("NSE collection requires Kite Connect integration")
        return {"status": "needs_kite_connect"}
    
    async def collect_commodity_mcx(self,
                                    symbols: List[str] = None,
                                    duration_seconds: int = 23400):
        """Collect MCX commodity data (placeholder - needs Kite Connect)"""
        if symbols is None:
            symbols = get_mcx_symbols()[:20]
        print("MCX collection requires Kite Connect integration")
        return {"status": "needs_kite_connect"}


# =====================================================================
# Analysis Engine
# =====================================================================

class MarketAnalyzer:
    """Analyze collected market data"""
    
    def __init__(self, data: List[MarketData]):
        self.data = data
        self._by_symbol: Dict[str, List[MarketData]] = {}
        self._by_exchange: Dict[str, List[MarketData]] = {}
        self._by_asset_class: Dict[str, List[MarketData]] = {}
        self._organize()
    
    def _organize(self):
        for d in self.data:
            self._by_symbol.setdefault(d.symbol, []).append(d)
            self._by_exchange.setdefault(d.exchange, []).append(d)
            self._by_asset_class.setdefault(d.asset_class, []).append(d)
    
    def get_liquidation_analysis(self) -> Dict:
        """Analyze liquidation events"""
        liquidations = [d for d in self.data if d.data.get("side") in ["BUY", "SELL"]]
        
        by_symbol = {}
        for l in liquidations:
            sym = l.symbol
            if sym not in by_symbol:
                by_symbol[sym] = {"long_liqs": 0, "short_liqs": 0, "total_qty": 0}
            
            side = l.data.get("side")
            qty = l.data.get("quantity", 0)
            if side == "SELL":  # Long liquidated
                by_symbol[sym]["long_liqs"] += 1
                by_symbol[sym]["total_qty"] += qty
            elif side == "BUY":  # Short liquidated
                by_symbol[sym]["short_liqs"] += 1
                by_symbol[sym]["total_qty"] += qty
        
        # Find clusters
        clusters = []
        for sym, data in by_symbol.items():
            if data["long_liqs"] + data["short_liqs"] >= 5:
                clusters.append({
                    "symbol": sym,
                    "total_liquidations": data["long_liqs"] + data["short_liqs"],
                    "long_liqs": data["long_liqs"],
                    "short_liqs": data["short_liqs"],
                    "net_pressure": data["short_liqs"] - data["long_liqs"],
                })
        
        return {
            "total_liquidations": len(liquidations),
            "by_symbol": by_symbol,
            "clusters": clusters,
        }
    
    def get_depth_analysis(self) -> Dict:
        """Analyze order book depth"""
        depth_data = [d for d in self.data if d.asset_class in ["derivative", "spot"] and "bids" in d.data]
        
        by_symbol = {}
        for d in depth_data:
            sym = d.symbol
            if sym not in by_symbol:
                by_symbol[sym] = {"updates": 0, "avg_spread_bps": 0, "spreads": []}
            
            bids = d.data.get("bids", [])
            asks = d.data.get("asks", [])
            if bids and asks:
                best_bid = bids[0][0]
                best_ask = asks[0][0]
                mid = (best_bid + best_ask) / 2
                spread_bps = (best_ask - best_bid) / mid * 10000
                by_symbol[sym]["spreads"].append(spread_bps)
            by_symbol[sym]["updates"] += 1
        
        # Calculate average spreads
        for sym, data in by_symbol.items():
            if data["spreads"]:
                data["avg_spread_bps"] = sum(data["spreads"]) / len(data["spreads"])
                data["max_spread_bps"] = max(data["spreads"])
                data["min_spread_bps"] = min(data["spreads"])
        
        return by_symbol
    
    def get_trade_analysis(self) -> Dict:
        """Analyze trade flow"""
        trades = [d for d in self.data if d.asset_class in ["derivative", "spot"] and "price" in d.data and "quantity" in d.data]
        
        by_symbol = {}
        for t in trades:
            sym = t.symbol
            if sym not in by_symbol:
                by_symbol[sym] = {"buy_vol": 0, "sell_vol": 0, "buy_count": 0, "sell_count": 0, "prices": []}
            
            side = t.data.get("side")
            qty = t.data.get("quantity", 0)
            price = t.data.get("price", 0)
            
            by_symbol[sym]["prices"].append(price)
            if side == "BUY":
                by_symbol[sym]["buy_vol"] += qty
                by_symbol[sym]["buy_count"] += 1
            else:
                by_symbol[sym]["sell_vol"] += qty
                by_symbol[sym]["sell_count"] += 1
        
        # Calculate VWAP and stats
        for sym, data in by_symbol.items():
            prices = data["prices"]
            if prices:
                data["vwap"] = sum(prices) / len(prices)
                data["price_min"] = min(prices)
                data["price_max"] = max(prices)
                data["price_volatility"] = self._calc_volatility(prices)
            
            if data["sell_vol"] > 0:
                data["buy_sell_ratio"] = data["buy_vol"] / data["sell_vol"]
            else:
                data["buy_sell_ratio"] = float('inf')
        
        return by_symbol
    
    def _calc_volatility(self, prices: List[float]) -> float:
        if len(prices) < 2:
            return 0
        returns = [(prices[i] - prices[i-1]) / prices[i-1] for i in range(1, len(prices))]
        mean = sum(returns) / len(returns)
        var = sum((r - mean) ** 2 for r in returns) / len(returns)
        return var ** 0.5
    
    def generate_report(self) -> str:
        """Generate comprehensive analysis report"""
        liq = self.get_liquidation_analysis()
        depth = self.get_depth_analysis()
        trades = self.get_trade_analysis()
        
        report = f"""# Market Analysis Report
Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
Total Events: {len(self.data)}
Symbols: {len(self._by_symbol)}
Exchanges: {len(self._by_exchange)}
Asset Classes: {list(self._by_asset_class.keys())}

## Liquidation Analysis
- Total Liquidations: {liq['total_liquidations']}
- Clusters Detected: {len(liq['clusters'])}

"""
        for cluster in liq['clusters'][:10]:
            report += f"- **{cluster['symbol']}**: {cluster['total_liquidations']} liqs, Net: {cluster['net_pressure']}\n"
        
        report += "\n## Order Book Depth\n"
        for sym, data in list(depth.items())[:10]:
            report += f"- **{sym}**: {data['updates']} updates, Avg Spread: {data['avg_spread_bps']:.2f} bps\n"
        
        report += "\n## Trade Flow\n"
        for sym, data in list(trades.items())[:10]:
            report += f"- **{sym}**: Buy/Sell Ratio: {data.get('buy_sell_ratio', 0):.2f}, VWAP: {data.get('vwap', 0):.2f}\n"
        
        return report


# =====================================================================
# CLI Interface
# =====================================================================

async def main():
    parser = argparse.ArgumentParser(description="Unified Data Manager")
    parser.add_argument("--mode", choices=["collect", "analyze", "info"], default="collect")
    parser.add_argument("--asset-class", choices=["crypto", "equity", "commodity", "forex", "all"], default="crypto")
    parser.add_argument("--exchange", default="binance")
    parser.add_argument("--symbols", nargs="+")
    parser.add_argument("--duration", type=int, default=60, help="Minutes")
    parser.add_argument("--output", default="data/live")
    args = parser.parse_args()
    
    if args.mode == "info":
        # Print universe info
        collector = DataCollector()
        print(f"NSE Symbols: {len(get_all_nse_symbols())}")
        print(f"MCX Symbols: {len(get_mcx_symbols())}")
        print(f"NCDEX Symbols: {len(get_ncdex_symbols())}")
        print(f"Binance Futures: {len(get_all_binance_futures_symbols())}")
        print(f"Binance Spot: {len(get_all_crypto_spot_symbols())}")
        print(f"Forex Pairs: {len(get_all_forex_pairs())}")
        print(f"US Equity Large: {len(US_EQUITY_UNIVERSE['large_cap'])}")
        print(f"US Equity Mid: {len(US_EQUITY_UNIVERSE['mid_cap'])}")
        return
    
    if args.mode == "collect":
        collector = DataCollector(args.output)
        
        if args.asset_class == "crypto":
            if args.exchange == "binance":
                symbols = args.symbols or get_all_binance_futures_symbols()[:20]
                stats = await collector.collect_crypto_futures(symbols, args.duration * 60)
                print(f"Collection complete: {stats}")
            elif args.exchange == "binance_spot":
                symbols = args.symbols or get_all_crypto_spot_symbols()[:20]
                stats = await collector.collect_crypto_spot(symbols, args.duration * 60)
                print(f"Collection complete: {stats}")
        elif args.asset_class == "equity":
            symbols = args.symbols or get_all_nse_symbols()[:50]
            stats = await collector.collect_equity_nse(symbols, args.duration * 60)
            print(f"Collection complete: {stats}")
        elif args.asset_class == "commodity":
            if args.exchange == "mcx":
                symbols = args.symbols or get_mcx_symbols()[:20]
                stats = await collector.collect_commodity_mcx(symbols, args.duration * 60)
                print(f"Collection complete: {stats}")
        elif args.asset_class == "forex":
            pairs = args.symbols or FOREX_PAIRS["MAJORS"]
            stats = await collector.collect_forex(pairs, args.duration * 60)
            print(f"Collection complete: {stats}")


if __name__ == "__main__":
    # Quick test
    print("=== Universe Summary ===")
    from scripts.universe_definitions import get_universe_summary
    print(json.dumps(get_universe_summary(), indent=2))
    
    print("\n=== Sample Symbols ===")
    print(f"NSE Large Cap Banking: {get_symbols_by_sector('BANKING', ['large_cap'])}")
    print(f"MCX Bullion: {[c['symbol'] for c in COMMODITY_UNIVERSE['MCX']['BULLION'][:3]]}")
    print(f"Binance Futures: {get_all_binance_futures_symbols()[:10]}")
    print(f"Forex Majors: {FOREX_PAIRS['MAJORS']}")