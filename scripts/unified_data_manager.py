#!/usr/bin/env python3
"""
Unified Data Manager - Single Interface for All Market Data

Provides unified access to:
- Binance Futures (Crypto)
- Delta Exchange India (Crypto/Commodity)
- NSE/BSE via Kite Connect (Equity/F&O)
- MCX/NCDEX via Kite Connect (Commodities)
- International: Bybit, OKX, Deribit, CME, ICE, etc.

Features:
- Unified MarketData schema across all sources
- Multi-exchange subscription management
- Real-time analytics (spreads, liquidation clusters, correlations)
- Automated data persistence (JSONL + Parquet)
- Cross-asset analysis and correlation tracking
"""

import asyncio
import json
import time
import os
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Set
from collections import defaultdict
from enum import Enum
import asyncio


class AssetClass(Enum):
    CRYPTO = "crypto"
    EQUITY = "equity"
    COMMODITY = "commodity"
    FOREX = "forex"
    INDEX = "index"


class DataType(Enum):
    DEPTH = "depth"
    TRADE = "trade"
    LIQUIDATION = "liquidation"
    TICKER = "ticker"
    CANDLE = "candle"
    OI = "oi"
    FUNDING = "funding"
    MARK_PRICE = "mark_price"
    GREEKS = "greeks"


@dataclass
class MarketData:
    """Unified market data structure across all exchanges"""
    symbol: str
    exchange: str
    asset_class: AssetClass
    data_type: DataType
    timestamp_exchange: int          # Exchange timestamp (ms)
    timestamp_received: int          # Local receipt (ns)
    data: Dict                       # Normalized payload
    
    def to_dict(self) -> Dict:
        return {
            "symbol": self.symbol,
            "exchange": self.exchange,
            "asset_class": self.asset_class.value,
            "data_type": self.data_type.value,
            "timestamp_exchange": self.timestamp_exchange,
            "timestamp_received": self.timestamp_received,
            "data": self.data
        }


@dataclass
class Subscription:
    exchange: str
    symbols: List[str]
    channels: List[str]
    kwargs: Dict = field(default_factory=dict)


class FeedAdapter(ABC):
    """Abstract base for feed adapters"""
    
    def __init__(self, on_data: Callable[[MarketData], None]):
        self.on_data = on_data
        self.subscriptions: List[Subscription] = []
        self.running = False
        self.stats = {"events": 0, "errors": 0, "start_time": 0}
    
    @abstractmethod
    async def connect(self) -> bool:
        pass
    
    @abstractmethod
    async def disconnect(self) -> None:
        pass
    
    @abstractmethod
    async def subscribe(self, subscription: Subscription) -> bool:
        pass
    
    @abstractmethod
    async def unsubscribe(self, subscription: Subscription) -> bool:
        pass
    
    def _emit(self, market_data: MarketData):
        """Emit data to callback"""
        self.stats["events"] += 1
        try:
            if asyncio.iscoroutinefunction(self.on_data):
                asyncio.create_task(self.on_data(market_data))
            else:
                self.on_data(market_data)
        except Exception as e:
            self.stats["errors"] += 1
            print(f"Data callback error: {e}")


# =============================================================================
# Binance Adapter (Futures & Spot)
# =============================================================================

class BinanceAdapter(FeedAdapter):
    """Binance Futures/Spot WebSocket Adapter"""
    
    STREAMS = {
        "liquidation": "!forceOrder@arr",
        "depth": "@depth20@100ms",
        "trade": "@aggTrade",
        "ticker": "@ticker",
        "mark_price": "@markPrice@1s",
        "kline": "@kline_1m",
    }
    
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
        self._symbol_map = {}
    
    async def connect(self) -> bool:
        self._running = True
        self.stats["start_time"] = time.time()
        return True
    
    def _build_url(self, symbols: List[str], channels: List[str], is_futures: bool = True) -> str:
        streams = []
        base = self.base_url if is_futures else self.spot_url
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
                elif ch == "kline":
                    streams.append(f"{s}@kline_1m")
        return f"{base}/stream?streams={'/'.join(streams)}"
    
    async def subscribe(self, subscription: Subscription) -> bool:
        is_futures = subscription.kwargs.get("futures", True)
        url = self._build_url(subscription.symbols, subscription.channels, is_futures)
        
        try:
            ws = await websockets.connect(url, ping_interval=20, ping_timeout=10)
            if subscription.kwargs.get("futures", True):
                self._ws = ws
            else:
                self._spot_ws = ws
            
            # Store symbol mapping
            for s in subscription.symbols:
                self._symbol_map[s] = s
            
            asyncio.create_task(self._listen(ws, subscription.kwargs.get("futures", True)))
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
            if self._running:
                print(f"Binance listen error: {e}")
                await asyncio.sleep(self._reconnect_delay)
                self._reconnect_delay = min(self._reconnect_delay * 2, self._max_reconnect_delay)
    
    async def _handle_message(self, message: str, is_futures: bool):
        try:
            data = json.loads(message)
            
            if "stream" in data and "data" in data:
                stream = data["stream"]
                payload = data["data"]
                
                if "@forceOrder" in stream or "!forceOrder" in stream:
                    await self._parse_liquidation(payload, is_futures)
                elif "@depth" in stream:
                    await self._parse_depth(payload)
                elif "@aggTrade" in stream or "@trade" in stream:
                    await self._parse_trade(payload)
                elif "@ticker" in stream:
                    await self._parse_ticker(payload)
                elif "@kline" in stream:
                    await self._parse_kline(payload)
        except Exception as e:
            print(f"Binance message error: {e}")
    
    async def _parse_liquidation(self, data: Dict, is_futures: bool):
        order = data.get("o", {})
        event = MarketData(
            symbol=order.get("s", "").replace("USDT", "USDT"),
            exchange="binance",
            asset_class=AssetClass.CRYPTO,
            data_type=DataType.LIQUIDATION,
            timestamp_exchange=data.get("E", int(time.time() * 1000)),
            timestamp_received=time.time_ns(),
            data={
                "side": order.get("S"),  # BUY=short liq, SELL=long liq
                "price": float(order.get("p", 0)),
                "quantity": float(order.get("q", 0)),
                "status": order.get("X"),
            }
        )
        self._emit(event)
    
    async def _parse_depth(self, data: Dict):
        event = MarketData(
            symbol=data.get("s", ""),
            exchange="binance",
            asset_class=AssetClass.CRYPTO,
            data_type=DataType.DEPTH,
            timestamp_exchange=data.get("E", int(time.time() * 1000)),
            timestamp_received=time.time_ns(),
            data={
                "bids": [[float(p), float(q)] for p, q in data.get("b", [])[:20]],
                "asks": [[float(p), float(q)] for p, q in data.get("a", [])[:20]],
                "last_update_id": data.get("u", 0),
            }
        )
        self._emit(event)
    
    async def _parse_trade(self, data: Dict):
        event = MarketData(
            symbol=data.get("s", ""),
            exchange="binance",
            asset_class=AssetClass.CRYPTO,
            data_type=DataType.TRADE,
            timestamp_exchange=data.get("E", int(time.time() * 1000)),
            timestamp_received=time.time_ns(),
            data={
                "price": float(data.get("p", 0)),
                "quantity": float(data.get("q", 0)),
                "side": "BUY" if data.get("m") else "SELL",
                "trade_id": data.get("a", 0),
            }
        )
        self._emit(event)
    
    async def _parse_ticker(self, data: Dict):
        event = MarketData(
            symbol=data.get("s", ""),
            exchange="binance",
            asset_class=AssetClass.CRYPTO,
            data_type=DataType.TICKER,
            timestamp_exchange=data.get("E", int(time.time() * 1000)),
            timestamp_received=time.time_ns(),
            data={
                "price": float(data.get("c", 0)),
                "change_24h": float(data.get("P", 0)),
                "volume": float(data.get("v", 0)),
            }
        )
        self._emit(event)
    
    async def _parse_kline(self, data: Dict):
        k = data.get("k", {})
        event = MarketData(
            symbol=k.get("s", ""),
            exchange="binance",
            asset_class=AssetClass.CRYPTO,
            data_type=DataType.CANDLE,
            timestamp_exchange=k.get("t", int(time.time() * 1000)),
            timestamp_received=time.time_ns(),
            data={
                "open": float(k.get("o", 0)),
                "high": float(k.get("h", 0)),
                "low": float(k.get("l", 0)),
                "close": float(k.get("c", 0)),
                "volume": float(k.get("v", 0)),
                "interval": k.get("i", "1m"),
            }
        )
        self._emit(event)
    
    async def unsubscribe(self, subscription: Subscription) -> bool:
        return True
    
    async def disconnect(self) -> None:
        self._running = False
        if self._ws:
            await self._ws.close()
        if self._spot_ws:
            await self._spot_ws.close()


# =============================================================================
# Unified Data Manager
# =============================================================================

class UnifiedDataManager:
    """Single interface for all market data across all exchanges"""
    
    def __init__(self, on_data: Callable[[MarketData], None]):
        self.on_data = on_data
        self.adapters: Dict[str, FeedAdapter] = {}
        self._running = False
        self._event_log: List[MarketData] = []
        self._max_log = 100000
        self._stats = {
            "total_events": 0,
            "by_exchange": defaultdict(int),
            "by_asset_class": defaultdict(int),
            "by_symbol": defaultdict(int),
            "by_type": defaultdict(int),
            "start_time": time.time(),
        }
        
        # Symbol info cache
        self._symbol_info: Dict[str, Dict] = {}
    
    def add_adapter(self, name: str, adapter: FeedAdapter):
        """Add a feed adapter"""
        self.adapters[name] = adapter
    
    def create_binance(self, name: str = "binance", testnet: bool = False):
        """Create Binance adapter"""
        adapter = BinanceAdapter(self._on_data, testnet)
        self.adapters[name] = adapter
        return adapter
    
    def create_binance_spot(self, name: str = "binance_spot", testnet: bool = False):
        """Create Binance Spot adapter"""
        # Would need separate implementation for spot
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
        self._stats["by_exchange"][market_data.exchange] += 1
        self._stats["by_asset_class"][market_data.asset_class.value] += 1
        self._stats["by_symbol"][market_data.symbol] += 1
        self._stats["by_type"][market_data.data_type.value] += 1
        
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
    
    async def subscribe(self, adapter_name: str, symbols: List[str], 
                       channels: List[str], **kwargs) -> bool:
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
        return await adapter.subscribe(subscription)
    
    def get_stats(self) -> Dict:
        return {
            **self._stats,
            "uptime_seconds": time.time() - self._stats["start_time"],
            "active_adapters": list(self.adapters.keys()),
        }
    
    def get_recent_events(self, limit: int = 100) -> List[MarketData]:
        return self._event_log[-limit:]
    
    def get_symbol_info(self, symbol: str) -> Dict:
        """Get comprehensive info about a symbol across all markets"""
        info = {"symbol": symbol}
        
        # Check crypto
        if symbol in self._get_binance_futures_symbols():
            info["binance_futures"] = True
        if symbol in self._get_binance_spot_symbols():
            info["binance_spot"] = True
        
        # Check crypto exchanges
        for exchange, markets in CRYPTO_EXCHANGES.items():
            for market_type, symbols in markets.items():
                if symbol in symbols:
                    info[f"{exchange}_{market_type}"] = True
        
        # Check equity
        if symbol in self._get_all_nse_symbols():
            info["nse_equity"] = True
        
        # Check commodity
        for exchange, categories in COMMODITY_UNIVERSE.items():
            for cat, contracts in categories.items():
                for c in contracts:
                    if c["symbol"] == symbol:
                        info[f"{exchange}_{cat}"] = True
        
        # Check forex
        for cat, pairs in FOREX_PAIRS.items():
            if symbol in pairs:
                info[f"forex_{cat}"] = True
        
        return info
    
    def _get_binance_futures_symbols(self) -> Set[str]:
        return set(get_all_binance_futures_symbols())
    
    def _get_binance_spot_symbols(self) -> Set[str]:
        return set(get_all_crypto_spot_symbols())
    
    def _get_all_nse_symbols(self) -> Set[str]:
        return set(get_all_nse_symbols())


# =============================================================================
# Symbol Universe Helpers (from universe_definitions)
# =============================================================================

# Import from universe_definitions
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


# =============================================================================
# Market Analyzer
# =============================================================================

class MarketAnalyzer:
    """Analyze collected market data"""
    
    def __init__(self, data: List[MarketData]):
        self.data = data
        self._by_symbol: Dict[str, List[MarketData]] = defaultdict(list)
        self._by_exchange: Dict[str, List[MarketData]] = defaultdict(list)
        self._by_asset_class: Dict[str, List[MarketData]] = defaultdict(list)
        self._organize()
    
    def _organize(self):
        for d in self.data:
            self._by_symbol[d.symbol].append(d)
            self._by_exchange[d.exchange].append(d)
            self._by_asset_class[d.asset_class.value].append(d)
    
    def get_liquidation_analysis(self) -> Dict:
        """Analyze liquidation events"""
        liquidations = [d for d in self.data if d.data_type == DataType.LIQUIDATION]
        
        by_symbol = defaultdict(lambda: {"long_liqs": 0, "short_liqs": 0, "total_qty": 0})
        for l in liquidations:
            sym = l.symbol
            side = l.data.get("side", "")
            qty = l.data.get("quantity", 0)
            if side == "SELL":  # Long liquidated
                by_symbol[sym]["long_liqs"] += 1
                by_symbol[sym]["total_qty"] += qty
            elif side == "BUY":  # Short liquidated
                by_symbol[sym]["short_liqs"] += 1
                by_symbol[sym]["total_qty"] += qty
        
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
            "by_symbol": dict(by_symbol),
            "clusters": clusters,
        }
    
    def get_depth_analysis(self) -> Dict:
        """Analyze order book depth"""
        depth_data = [d for d in self.data if d.data_type == DataType.DEPTH]
        
        by_symbol = defaultdict(lambda: {"updates": 0, "avg_spread_bps": 0, "spreads": []})
        for d in depth_data:
            sym = d.symbol
            bids = d.data.get("bids", [])
            asks = d.data.get("asks", [])
            if bids and asks:
                best_bid = bids[0][0]
                best_ask = asks[0][0]
                mid = (best_bid + best_ask) / 2
                spread_bps = (best_ask - best_bid) / mid * 10000
                by_symbol[sym]["spreads"].append(spread_bps)
            by_symbol[sym]["updates"] += 1
        
        for sym, data in by_symbol.items():
            if data["spreads"]:
                data["avg_spread_bps"] = sum(data["spreads"]) / len(data["spreads"])
                data["max_spread_bps"] = max(data["spreads"])
                data["min_spread_bps"] = min(data["spreads"])
        
        return dict(by_symbol)
    
    def get_trade_analysis(self) -> Dict:
        """Analyze trade flow"""
        trades = [d for d in self.data if d.data_type == DataType.TRADE]
        
        by_symbol = defaultdict(lambda: {"buy_vol": 0, "sell_vol": 0, "buy_count": 0, "sell_count": 0, "prices": []})
        for t in trades:
            sym = t.symbol
            side = t.data.get("side", "")
            qty = t.data.get("quantity", 0)
            price = t.data.get("price", 0)
            
            by_symbol[sym]["prices"].append(price)
            if side == "BUY":
                by_symbol[sym]["buy_vol"] += qty
                by_symbol[sym]["buy_count"] += 1
            else:
                by_symbol[sym]["sell_vol"] += qty
                by_symbol[sym]["sell_count"] += 1
        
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
        
        return dict(by_symbol)
    
    def _calc_volatility(self, prices: List[float]) -> float:
        if len(prices) < 2:
            return 0
        returns = [(prices[i] - prices[i-1]) / prices[i-1] for i in range(1, len(prices))]
        mean = sum(returns) / len(returns)
        var = sum((r - mean) ** 2 for r in returns) / len(returns)
        return var ** 0.5
    
    def get_correlations(self) -> Dict:
        """Calculate price correlations between symbols"""
        symbols = list(set(d.symbol for d in self.data if d.data_type in [DataType.TRADE, DataType.TICKER, DataType.CANDLE]))
        correlations = {}
        
        for i, s1 in enumerate(symbols):
            for s2 in symbols[i+1:]:
                p1 = [d.data.get("price") or d.data.get("close") for d in self.data if d.symbol == s1 and d.data_type in [DataType.TRADE, DataType.TICKER, DataType.CANDLE]]
                p2 = [d.data.get("price") or d.data.get("close") for d in self.data if d.symbol == s2 and d.data_type in [DataType.TRADE, DataType.TICKER, DataType.CANDLE]]
                
                min_len = min(len(p1), len(p2))
                if min_len > 10:
                    p1_tail = p1[-min_len:]
                    p2_tail = p2[-min_len:]
                    
                    mean1 = sum(p1_tail) / min_len
                    mean2 = sum(p2_tail) / min_len
                    cov = sum((p1_tail[i] - mean1) * (p2_tail[i] - mean2) for i in range(min_len)) / min_len
                    std1 = (sum((x - mean1) ** 2 for x in p1_tail) / min_len) ** 0.5
                    std2 = (sum((x - mean2) ** 2 for x in p2_tail) / min_len) ** 0.5
                    
                    if std1 > 0 and std2 > 0:
                        corr = cov / (std1 * std2)
                        if abs(corr) > 0.3:
                            correlations[f"{s1}↔{s2}"] = corr
        
        return correlations
    
    def generate_report(self) -> str:
        """Generate comprehensive analysis report"""
        liq = self.get_liquidation_analysis()
        depth = self.get_depth_analysis()
        trades = self.get_trade_analysis()
        corr = self.get_correlations()
        
        report = f"""# Market Analysis Report
Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
Total Events: {len(self.data)}
Symbols: {len(set(d.symbol for d in self.data))}
Exchanges: {len(set(d.exchange for d in self.data))}

## Liquidation Analysis
- Total Liquidations: {liq['total_liquidations']}
- Clusters Detected: {len(liq['clusters'])}

"""
        for cluster in liq['clusters'][:10]:
            report += f"- **{cluster['symbol']}**: {cluster['total_liquidations']} liqs, Net: {cluster['net_pressure']}\n"
        
        report += "\n## Order Book Depth\n"
        for sym, data in sorted(depth.items(), key=lambda x: -x[1]['updates'])[:10]:
            report += f"- **{sym}**: {data['updates']} updates, Avg Spread: {data['avg_spread_bps']:.2f} bps\n"
        
        report += "\n## Trade Flow\n"
        for sym, data in list(trades.items())[:10]:
            report += f"- **{sym}**: Buy/Sell Ratio: {data.get('buy_sell_ratio', 0):.2f}, VWAP: {data.get('vwap', 0):.2f}\n"
        
        report += "\n## Correlations\n"
        for pair, corr in sorted(corr.items(), key=lambda x: -abs(x[1]))[:10]:
            report += f"- **{pair}**: {corr:.3f}\n"
        
        return report


# =============================================================================
# Data Collector
# =============================================================================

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
                self.manager.create_binance(f"{ex}_futures", testnet=False)
        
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
        
        self.manager.create_binance_spot("binance_spot", testnet=False)
        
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
    
    async def collect_equity_nse(self,
                                 symbols: List[str] = None,
                                 duration_seconds: int = 23400):  # 6.5 hours
        """Collect NSE equity data (requires Kite Connect)"""
        if symbols is None:
            symbols = get_all_nse_symbols()[:50]
        print("NSE collection requires Kite Connect integration")
        return {"status": "needs_kite_connect"}
    
    async def collect_commodity_mcx(self,
                                    symbols: List[str] = None,
                                    duration_seconds: int = 23400):
        """Collect MCX commodity data (requires Kite Connect)"""
        if symbols is None:
            symbols = get_mcx_symbols()[:20]
        print("MCX collection requires Kite Connect integration")
        return {"status": "needs_kite_connect"}


# =============================================================================
# CLI Interface
# =============================================================================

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
        collector = DataCollector()
        print(f"NSE Symbols: {len(get_all_nse_symbols())}")
        print(f"MCX Symbols: {len(get_mcx_symbols())}")
        print(f"NCDEX Symbols: {len(get_ncdex_symbols())}")
        print(f"Binance Futures: {len(get_all_binance_futures_symbols())}")
        print(f"Binance Spot: {len(get_all_crypto_spot_symbols())}")
        print(f"Forex Pairs: {len(get_all_forex_pairs())}")
        print(f"US Equity Large: {len(US_EQUITY_UNIVERSE['large_cap'])}")
        print(f"US Equity Mid: {len(US_EQUITY_UNIVERSE['mid_cap'])}")
        print(f"US Equity Growth: {len(US_EQUITY_UNIVERSE['growth_stocks'])}")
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


if __name__ == "__main__":
    # Quick test
    print("=== Universe Summary ===")
    from scripts.universe_definitions import get_universe_summary
    print(json.dumps(get_universe_summary(), indent=2))
    
    print("\n=== Sample Symbols ===")
    print(f"NSE Banking: {get_symbols_by_sector('BANKING', ['large_cap'])}")
    print(f"MCX Bullion: {[c['symbol'] for c in COMMODITY_UNIVERSE['MCX']['BULLION'][:3]]}")
    print(f"Binance Futures: {get_all_binance_futures_symbols()[:10]}")
    print(f"Forex Majors: {FOREX_PAIRS['MAJORS']}")