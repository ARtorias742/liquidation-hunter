#!/usr/bin/env python3
"""
Live Data Analysis Runner

Runs live data collection and analysis across:
- Binance Futures (Crypto)
- NSE via Kite Connect (Equity) 
- MCX via Kite Connect (Commodity)
- Delta Exchange India (Crypto/Commodity)

Features:
- Real-time data collection from live exchanges
- Per-symbol, per-exchange analysis
- Cross-platform correlation analysis
- Automated report generation
- Experiment tracking with git integration
"""

import argparse
import asyncio
import json
import os
import signal
import sys
import time
from dataclasses import dataclass, asdict
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Any

sys.path.insert(0, str(Path(__file__).parent.parent))

from scripts.live_data_feeds import (
    MultiExchangeManager, LiveEvent, EventType,
    LiveFeedFactory, BinanceFuturesFeed, KiteConnectFeed, DeltaExchangeFeed
)
from scripts.experiment_framework import (
    ExperimentManager, ExperimentConfig, ExperimentResult,
    ParameterSweep
)


# =====================================================================
# Live Analysis Engine
# =====================================================================

class LiveAnalysisEngine:
    """Analyzes live market data in real-time"""
    
    def __init__(self, experiment_id: str, manager: ExperimentManager):
        self.experiment_id = experiment_id
        self.manager = manager
        self.feed_manager = MultiExchangeManager(self._on_event)
        
        # Analysis state
        self.symbol_stats: Dict[str, Dict] = {}
        self.cross_correlations: Dict[str, float] = {}
        self.liquidation_clusters: List[Dict] = []
        self.orderbook_snapshots: Dict[str, List] = {}
        self._start_time = time.time()
        self._event_count = 0
        
        # Ensure experiment directory exists
        self.exp_dir = Path(f"experiments/live_analysis_{experiment_id}")
        self.exp_dir.mkdir(parents=True, exist_ok=True)
        (self.exp_dir / "raw_events").mkdir(exist_ok=True)
        (self.exp_dir / "analysis").mkdir(exist_ok=True)
        (self.exp_dir / "reports").mkdir(exist_ok=True)
        
        # Event log file
        self._event_log_file = self.exp_dir / "raw_events" / f"events_{datetime.now().strftime('%Y%m%d_%H%M%S')}.jsonl"
        self._event_buffer = []
        self._flush_interval = 100
    
    def _on_event(self, event: LiveEvent):
        """Process incoming live event"""
        self._event_count += 1
        self._event_buffer.append(event.to_dict())
        
        # Update symbol stats
        sym = event.symbol
        if sym not in self.symbol_stats:
            self.symbol_stats[sym] = {
                "exchange": event.exchange,
                "event_counts": {e.value: 0 for e in EventType},
                "first_seen": time.time(),
                "last_seen": time.time(),
                "liquidations": [],
                "trades": [],
                "depth_updates": 0,
                "price_history": []
            }
        
        stats = self.symbol_stats[sym]
        stats["event_counts"][event.event_type.value] += 1
        stats["last_seen"] = time.time()
        
        # Process by event type
        if event.event_type == EventType.LIQUIDATION:
            stats["liquidations"].append({
                "time": event.timestamp_exchange,
                "side": event.data.get("side"),
                "price": event.data.get("price"),
                "quantity": event.data.get("quantity")
            })
            self._check_liquidation_cluster(event)
            
        elif event.event_type == EventType.TRADE:
            stats["trades"].append({
                "time": event.timestamp_exchange,
                "price": event.data.get("price"),
                "quantity": event.data.get("quantity"),
                "side": event.data.get("side")
            })
            if "price" in event.data:
                stats["price_history"].append(event.data["price"])
                if len(stats["price_history"]) > 1000:
                    stats["price_history"] = stats["price_history"][-1000:]
                    
        elif event.event_type == EventType.DEPTH:
            stats["depth_updates"] += 1
            # Store snapshot for analysis
            if sym not in self.orderbook_snapshots:
                self.orderbook_snapshots[sym] = []
            self.orderbook_snapshots[sym].append({
                "time": event.timestamp_exchange,
                "bids": event.data.get("bids", [])[:5],
                "asks": event.data.get("asks", [])[:5]
            })
            if len(self.orderbook_snapshots[sym]) > 500:
                self.orderbook_snapshots[sym] = self.orderbook_snapshots[sym][-500:]
        
        # Flush buffer periodically
        if len(self._event_buffer) >= self._flush_interval:
            self._flush_events()
    
    def _check_liquidation_cluster(self, event: LiveEvent):
        """Detect liquidation clusters (cascades)"""
        sym = event.symbol
        recent = [l for l in self.symbol_stats[sym]["liquidations"] 
                 if event.timestamp_exchange - l["time"] < 300000]  # 5 min window
        
        if len(recent) >= 5:  # 5+ liquidations in 5 min = cluster
            cluster = {
                "symbol": sym,
                "start_time": recent[0]["time"],
                "end_time": recent[-1]["time"],
                "count": len(recent),
                "total_quantity": sum(l["quantity"] for l in recent),
                "dominant_side": max(set(l["side"] for l in recent), 
                                   key=lambda s: sum(1 for l in recent if l["side"] == s))
            }
            self.liquidation_clusters.append(cluster)
            print(f"🔥 LIQUIDATION CLUSTER: {sym} - {len(recent)} events, side={cluster['dominant_side']}")
    
    def _flush_events(self):
        """Write buffered events to disk"""
        if self._event_buffer:
            with open(self._event_log_file, 'a') as f:
                for evt in self._event_buffer:
                    f.write(json.dumps(evt) + '\n')
            self._event_buffer.clear()
    
    def get_symbol_analysis(self, symbol: str) -> Dict:
        """Get comprehensive analysis for a symbol"""
        if symbol not in self.symbol_stats:
            return {}
        
        stats = self.symbol_stats[symbol]
        
        # Calculate price stats
        prices = stats["price_history"]
        price_stats = {}
        if prices:
            price_stats = {
                "current": prices[-1],
                "min": min(prices),
                "max": max(prices),
                "avg": sum(prices) / len(prices),
                "volatility": self._calc_volatility(prices)
            }
        
        # Calculate trade stats
        trades = stats["trades"]
        trade_stats = {}
        if trades:
            buy_vol = sum(t["quantity"] for t in trades if t["side"] == "BUY")
            sell_vol = sum(t["quantity"] for t in trades if t["side"] == "SELL")
            trade_stats = {
                "total_trades": len(trades),
                "buy_volume": buy_vol,
                "sell_volume": sell_vol,
                "buy_sell_ratio": buy_vol / sell_vol if sell_vol > 0 else float('inf'),
                "avg_trade_size": sum(t["quantity"] for t in trades) / len(trades)
            }
        
        # Liquidation stats
        liqs = stats["liquidations"]
        liq_stats = {}
        if liqs:
            long_liqs = sum(l["quantity"] for l in liqs if l["side"] == "SELL")
            short_liqs = sum(l["quantity"] for l in liqs if l["side"] == "BUY")
            liq_stats = {
                "total_liquidations": len(liqs),
                "long_liquidated_qty": long_liqs,
                "short_liquidated_qty": short_liqs,
                "net_liq_pressure": short_liqs - long_liqs  # Positive = upward pressure
            }
        
        return {
            "symbol": symbol,
            "exchange": stats["exchange"],
            "duration_seconds": time.time() - stats["first_seen"],
            "event_counts": stats["event_counts"],
            "depth_updates": stats["depth_updates"],
            "price_stats": price_stats,
            "trade_stats": trade_stats,
            "liquidation_stats": liq_stats,
            "liquidation_clusters": len([c for c in self.liquidation_clusters if c["symbol"] == symbol])
        }
    
    def _calc_volatility(self, prices: List[float]) -> float:
        """Calculate price volatility (std dev of returns)"""
        if len(prices) < 2:
            return 0.0
        returns = [(prices[i] - prices[i-1]) / prices[i-1] for i in range(1, len(prices))]
        if not returns:
            return 0.0
        mean_ret = sum(returns) / len(returns)
        variance = sum((r - mean_ret) ** 2 for r in returns) / len(returns)
        return variance ** 0.5
    
    def generate_report(self) -> str:
        """Generate comprehensive analysis report"""
        report = f"""# Live Market Analysis Report

**Experiment**: {self.experiment_id}  
**Generated**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}  
**Duration**: {(time.time() - self._start_time) / 60:.1f} minutes  
**Total Events**: {self._event_count}  
**Symbols Tracked**: {len(self.symbol_stats)}

## Symbol Analysis

"""
        
        for symbol in sorted(self.symbol_stats.keys()):
            analysis = self.get_symbol_analysis(symbol)
            if not analysis:
                continue
            
            report += f"### {symbol} ({analysis['exchange']})\n\n"
            report += f"- **Duration**: {analysis['duration_seconds']:.0f}s\n"
            report += f"- **Events**: {analysis['event_counts']}\n"
            report += f"- **Depth Updates**: {analysis['depth_updates']}\n"
            
            if analysis["price_stats"]:
                ps = analysis["price_stats"]
                report += f"- **Price**: ₹{ps['current']:.2f} (Range: {ps['min']:.2f}-{ps['max']:.2f}, Vol: {ps['volatility']*100:.2f}%)\n"
            
            if analysis["trade_stats"]:
                ts = analysis["trade_stats"]
                report += f"- **Trades**: {ts['total_trades']} | Buy/Sell: {ts['buy_volume']:.2f}/{ts['sell_volume']:.2f} | Ratio: {ts['buy_sell_ratio']:.2f}\n"
            
            if analysis["liquidation_stats"]:
                ls = analysis["liquidation_stats"]
                report += f"- **Liquidations**: {ls['total_liquidations']} | Long: {ls['long_liquidated_qty']:.2f} | Short: {ls['short_liquidated_qty']:.2f} | Net: {ls['net_liq_pressure']:.2f}\n"
            
            if analysis["liquidation_clusters"] > 0:
                report += f"- **🔥 Clusters**: {analysis['liquidation_clusters']}\n"
            
            report += "\n"
        
        # Liquidation clusters
        if self.liquidation_clusters:
            report += "## 🔥 Liquidation Clusters Detected\n\n"
            for cluster in self.liquidation_clusters[-10:]:
                report += f"- **{cluster['symbol']}**: {cluster['count']} liqs, {cluster['dominant_side']} side, {cluster['total_quantity']:.2f} qty\n"
            report += "\n"
        
        # Cross-symbol correlations
        report += "## Cross-Symbol Analysis\n\n"
        symbols = list(self.symbol_stats.keys())
        if len(symbols) > 1:
            report += self._calc_correlations()
        
        # Save report
        report_path = self.exp_dir / "reports" / f"live_analysis_{datetime.now().strftime('%Y%m%d_%H%M%S')}.md"
        report_path.parent.mkdir(exist_ok=True)
        report_path.write_text(report)
        
        return str(report_path)
    
    def _calc_correlations(self) -> str:
        """Calculate price correlations between symbols"""
        report = ""
        symbols = list(self.symbol_stats.keys())
        
        for i, s1 in enumerate(symbols):
            for s2 in symbols[i+1:]:
                p1 = self.symbol_stats[s1]["price_history"]
                p2 = self.symbol_stats[s2]["price_history"]
                
                # Align by time (simplified - use min length)
                min_len = min(len(p1), len(p2))
                if min_len > 10:
                    p1_tail = p1[-min_len:]
                    p2_tail = p2[-min_len:]
                    
                    # Calculate correlation
                    mean1 = sum(p1_tail) / min_len
                    mean2 = sum(p2_tail) / min_len
                    
                    cov = sum((p1_tail[i] - mean1) * (p2_tail[i] - mean2) for i in range(min_len)) / min_len
                    std1 = (sum((x - mean1) ** 2 for x in p1_tail) / min_len) ** 0.5
                    std2 = (sum((x - mean2) ** 2 for x in p2_tail) / min_len) ** 0.5
                    
                    if std1 > 0 and std2 > 0:
                        corr = cov / (std1 * std2)
                        if abs(corr) > 0.3:  # Only report significant correlations
                            report += f"- **{s1} ↔ {s2}**: {corr:.3f}\n"
        
        return report + "\n"
    
    async def run(self, feeds_config: List[Dict], duration_seconds: int = 3600):
        """Run live analysis with given feed configuration"""

        # Create and add feeds
        for feed_config in feeds_config:
            feed = LiveFeedFactory.create_feed(
                exchange=feed_config["exchange"],
                symbols=feed_config["symbols"],
                on_event=self._on_event,
                **feed_config.get("kwargs", {})
            )
            self.feed_manager.add_feed(feed_config["name"], feed)

        print(f"🚀 Starting live analysis: {self.experiment_id}")
        print(f"   Feeds: {[f['name'] for f in feeds_config]}")
        print(f"   Duration: {duration_seconds/60:.0f} minutes")

        # Start feeds with timeout
        feed_task = asyncio.create_task(self.feed_manager.start_all())
        timeout_task = asyncio.create_task(asyncio.sleep(duration_seconds))

        # Periodic reporting
        report_interval = 60  # 1 minute
        next_report = time.time() + report_interval

        try:
            done, pending = await asyncio.wait(
                [feed_task, timeout_task],
                return_when=asyncio.FIRST_COMPLETED
            )
            
            # Cancel remaining tasks
            for task in pending:
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass
        
        except KeyboardInterrupt:
            print("\n⏹️ Stopping...")
        finally:
            self._flush_events()
            await self.feed_manager.stop_all()
            final_report = self.generate_report()
            print(f"📊 Final report: {final_report}")
        
        return self.exp_dir


# =====================================================================
# Predefined Feed Configurations
# =====================================================================

def get_default_feed_configs() -> List[Dict]:
    """Get default feed configurations for all platforms"""
    
    configs = []
    
    # Binance Futures (works immediately, no API key needed for public streams)
    configs.append({
        "name": "binance_crypto",
        "exchange": "binance",
        "symbols": ["BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT", "XRPUSDT", "ADAUSDT"],
        "kwargs": {"testnet": False}
    })
    
    # Delta Exchange India (requires API keys)
    # configs.append({
    #     "name": "delta_crypto",
    #     "exchange": "delta",
    #     "symbols": ["BTCUSDT", "ETHUSDT", "SOLUSDT"],
    #     "kwargs": {
    #         "api_key": os.getenv("DELTA_API_KEY", ""),
    #         "api_secret": os.getenv("DELTA_API_SECRET", ""),
    #         "testnet": True
    #     }
    # })
    
    # NSE Equity via Kite (requires kiteconnect + tokens)
    # configs.append({
    #     "name": "nse_equity",
    #     "exchange": "kite",
    #     "symbols": ["RELIANCE", "TCS", "HDFCBANK", "INFY", "ICICIBANK"],
    #     "kwargs": {
    #         "api_key": os.getenv("KITE_API_KEY", ""),
    #         "access_token": os.getenv("KITE_ACCESS_TOKEN", ""),
    #         "exchange": "NSE"
    #     }
    # })
    
    # MCX Commodity via Kite
    # configs.append({
    #     "name": "mcx_commodity",
    #     "exchange": "kite",
    #     "symbols": ["GOLD", "SILVER", "CRUDEOIL", "COPPER"],
    #     "kwargs": {
    #         "api_key": os.getenv("KITE_API_KEY", ""),
    #         "access_token": os.getenv("KITE_ACCESS_TOKEN", ""),
    #         "exchange": "MCX"
    #     }
    # })
    
    return configs


# =====================================================================
# Main CLI
# =====================================================================

async def run_live_analysis(experiment_name: str, duration_minutes: int = 60, 
                            feeds: List[Dict] = None):
    """Run live analysis experiment"""
    
    experiment_id = f"{experiment_name}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    
    # Initialize experiment tracking
    exp_manager = ExperimentManager()
    config = ExperimentConfig(
        experiment_id=experiment_id,
        name=f"Live Analysis: {experiment_name}",
        description=f"Live market analysis for {duration_minutes} minutes",
        asset_class="multi",
        platform="multi",
        symbols=[],
        strategy_name="Live_Analysis",
        strategy_params={},
        data_config={"feeds": feeds or get_default_feed_configs()},
        risk_params={},
        created_at=datetime.now().isoformat()
    )
    exp_manager.create_experiment(config)
    
    # Run analysis
    engine = LiveAnalysisEngine(experiment_id, exp_manager)
    feeds = feeds or get_default_feed_configs()
    
    exp_dir = await engine.run(feeds, duration_minutes * 60)
    
    # Complete experiment
    result = ExperimentResult(
        experiment_id=experiment_id,
        start_time=datetime.fromtimestamp(engine._start_time).isoformat(),
        end_time=datetime.now().isoformat(),
        duration_seconds=time.time() - engine._start_time,
        status="completed",
        total_trades=0,
        metrics={"symbols_analyzed": len(engine.symbol_stats), 
                 "total_events": engine._event_count,
                 "clusters_detected": len(engine.liquidation_clusters)}
    )
    exp_manager.complete_experiment(result)
    
    print(f"\n✅ Experiment complete: {experiment_id}")
    print(f"📁 Data: {exp_dir}")
    print(f"📊 Reports: {exp_dir}/reports/")
    
    return exp_dir


def main():
    parser = argparse.ArgumentParser(description="Live Market Data Analysis")
    parser.add_argument("--name", default="live_analysis", help="Experiment name")
    parser.add_argument("--duration", type=int, default=60, help="Duration in minutes")
    parser.add_argument("--feeds", nargs="+", choices=["binance", "delta", "nse", "mcx", "all"], 
                       default=["binance"], help="Which feeds to use")
    parser.add_argument("--symbols", nargs="+", help="Override default symbols")
    parser.add_argument("--delta-key", help="Delta Exchange API key")
    parser.add_argument("--delta-secret", help="Delta Exchange API secret")
    parser.add_argument("--kite-key", help="Kite Connect API key")
    parser.add_argument("--kite-token", help="Kite Connect access token")
    
    args = parser.parse_args()
    
    # Build feed configs based on args
    feeds = []
    
    if "binance" in args.feeds or "all" in args.feeds:
        symbols = args.symbols or ["BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT"]
        feeds.append({
            "name": "binance_crypto",
            "exchange": "binance",
            "symbols": symbols,
            "kwargs": {"testnet": False}
        })
    
    if "delta" in args.feeds or "all" in args.feeds:
        if args.delta_key and args.delta_secret:
            symbols = args.symbols or ["BTCUSDT", "ETHUSDT"]
            feeds.append({
                "name": "delta_crypto",
                "exchange": "delta",
                "symbols": symbols,
                "kwargs": {
                    "api_key": args.delta_key,
                    "api_secret": args.delta_secret,
                    "testnet": True
                }
            })
        else:
            print("⚠️ Delta requires --delta-key and --delta-secret")
    
    if "nse" in args.feeds or "all" in args.feeds:
        if args.kite_key and args.kite_token:
            symbols = args.symbols or ["RELIANCE", "TCS", "HDFCBANK"]
            feeds.append({
                "name": "nse_equity",
                "exchange": "kite",
                "symbols": symbols,
                "kwargs": {
                    "api_key": args.kite_key,
                    "access_token": args.kite_token,
                    "exchange": "NSE"
                }
            })
        else:
            print("⚠️ NSE requires --kite-key and --kite-token")
    
    if "mcx" in args.feeds or "all" in args.feeds:
        if args.kite_key and args.kite_token:
            symbols = args.symbols or ["GOLD", "SILVER", "CRUDEOIL"]
            feeds.append({
                "name": "mcx_commodity",
                "exchange": "kite",
                "symbols": symbols,
                "kwargs": {
                    "api_key": args.kite_key,
                    "access_token": args.kite_token,
                    "exchange": "MCX"
                }
            })
        else:
            print("⚠️ MCX requires --kite-key and --kite-token")
    
    if not feeds:
        print("No valid feeds configured. Using Binance only.")
        feeds = get_default_feed_configs()
    
    print(f"🚀 Starting Live Analysis: {args.name}")
    print(f"   Feeds: {[f['name'] for f in feeds]}")
    print(f"   Duration: {args.duration} minutes")
    
    asyncio.run(run_live_analysis(args.name, args.duration, feeds))


if __name__ == "__main__":
    main()