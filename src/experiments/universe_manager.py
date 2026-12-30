"""
Universe Manager for Indian Markets.

Provides symbol universes for:
- Nifty50 (large cap)
- Nifty Midcap 150
- Nifty Smallcap 250
- MCX Commodities
- Delta Exchange India crypto futures
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Literal

import numpy as np


class MarketSegment(Enum):
    NIFTY50 = "nifty50"
    MIDCAP = "midcap"
    SMALLCAP = "smallcap"
    MCX_COMMODITIES = "mcx"
    CRYPTO_FUTURES = "crypto"


# ============================================================================
# Nifty50 Universe (as of 2024)
# ============================================================================
NIFTY50_SYMBOLS = [
    "RELIANCE", "TCS", "HDFCBANK", "ICICIBANK", "HINDUNILVR",
    "INFY", "ITC", "SBIN", "BHARTIARTL", "KOTAKBANK",
    "LT", "AXISBANK", "ASIANPAINT", "MARUTI", "SUNPHARMA",
    "TITAN", "ULTRACEMCO", "WIPRO", "NESTLEIND", "POWERGRID",
    "NTPC", "TECHM", "TATAMOTORS", "BAJFINANCE", "HCLTECH",
    "JSWSTEEL", "ADANIENT", "ADANIPORTS", "COALINDIA", "GRASIM",
    "DRREDDY", "EICHERMOT", "DIVISLAB", "BPCL", "CIPLA",
    "APOLLOHOSP", "HEROMOTOCO", "BAJAJFINSV", "BRITANNIA", "INDUSINDBK",
    "ONGC", "TATACONSUM", "UPL", "SBILIFE", "HDFCLIFE"
]

# ============================================================================
# Nifty Midcap 150 (representative subset - top 50 by market cap)
# ============================================================================
MIDCAP_SYMBOLS = [
    "MPHASIS", "PERSISTENT", "COFORGE", "LTIM", "MINDTREE",
    "MUTHOOTFIN", "CHOLAFIN", "SHRIRAMFIN", "LICHSGFIN", "MANAPPURAM",
    "GODREJCP", "DABUR", "MARICO", "COLPAL", "EMAMILTD",
    "JUBLFOOD", "DEVYANI", "SAPPHIRE", "WESTLIFE", "SPECIALITY",
    "TRENT", "TRENT", "DMART", "TRENT", "TRENT",
    "TRENT", "TRENT", "TRENT", "TRENT", "TRENT",
    "TRENT", "TRENT", "TRENT", "TRENT", "TRENT",
]

# Better midcap list - top liquid midcaps
MIDCAP_SYMBOLS = [
    "MPHASIS", "PERSISTENT", "COFORGE", "LTIM", "MINDTREE",
    "MUTHOOTFIN", "CHOLAFIN", "SHRIRAMFIN", "LICHSGFIN", "MANAPPURAM",
    "GODREJCP", "DABUR", "MARICO", "COLPAL", "EMAMILTD",
    "JUBLFOOD", "DEVYANI", "WESTLIFE", "SPECIALITY", "TRENT",
    "DMART", "PAGEIND", "BATAINDIA", "RELAXO", "METROPOLIS",
    "LALPATHLAB", "DRLALPATHL", "THYROCARE", "VIJAYA", "KIMS",
    "MAXHEALTH", "FORTIS", "NARAYANA", "AARTIIND", "NAVINFLUOR",
    "DEEPAKNTR", "ROSSARI", "CLEAN", "GARMENTS", "RAINBOW",
]

# ============================================================================
# Nifty Smallcap 250 (representative subset - top 50 liquid smallcaps)
# ============================================================================
SMALLCAP_SYMBOLS = [
    "KPITTECH", "TANLA", "ROUTE", "HAPPSTMNDS", "KELLTONTEC",
    "AFFLE", "BRIGHTCOM", "INTELLECT", "NEWGEN", "ZENSARTECH",
    "SONATSOFTW", "TAKE", "CYIENT", "MASTEK", "RAMCOSYS",
    "TEJASNET", "HFCL", "STERLITE", "GTL", "VTL",
    "CHEMCON", "ROSSARI", "LXN", "HERANBA", "GHCL",
    "GUJALKALI", "DCMSHRIRAM", "TATACHEM", "GSFC", "GNFC",
    "IEX", "PTC", "NHPC", "SJVN", "NLCINDIA",
    "RVNL", "IRCON", "RAILTEL", "RITES", "IRFC",
]

# ============================================================================
# MCX Commodities - Liquid contracts
# ============================================================================
MCX_COMMODITIES = [
    "GOLD", "GOLDM", "SILVER", "SILVERM", "CRUDEOIL", "CRUDEOILM",
    "NATURALGAS", "NATGASM", "COPPER", "COPPERM", "ZINC", "ZINCMINI",
    "LEAD", "LEADMINI", "NICKEL", "NICKELM", "ALUMINIUM", "ALUMINI",
    "COTTON", "CARDAMOM", "CPO", "KAPAS"
]

# ============================================================================
# Delta Exchange India - Crypto Futures (USDT pairs)
# ============================================================================
DELTA_CRYPTO_SYMBOLS = [
    "BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT", "XRPUSDT",
    "ADAUSDT", "DOGEUSDT", "MATICUSDT", "DOTUSDT", "LTCUSDT",
    "AVAXUSDT", "LINKUSDT", "UNIUSDT", "ATOMUSDT", "FILUSDT",
    "NEARUSDT", "ARBUSDT", "OPUSDT", "INJUSDT", "TIAUSDT"
]

# ============================================================================
# Binance Futures - Crypto Perpetuals
# ============================================================================
BINANCE_CRYPTO_SYMBOLS = [
    "BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT", "XRPUSDT",
    "ADAUSDT", "DOGEUSDT", "MATICUSDT", "DOTUSDT", "LTCUSDT",
    "AVAXUSDT", "LINKUSDT", "UNIUSDT", "ATOMUSDT", "FILUSDT",
    "NEARUSDT", "ARBUSDT", "OPUSDT", "INJUSDT", "TIAUSDT",
    "SHIBUSDT", "PEPEUSDT", "WIFUSDT", "BONKUSDT", "JUPUSDT",
    "RENDERUSDT", "FETUSDT", "TAOUSDT", "SEIUSDT", "PYTHUSDT"
]


@dataclass
class UniverseConfig:
    """Configuration for a trading universe."""
    name: str
    segment: MarketSegment
    symbols: list[str]
    exchange: str  # NSE, MCX, DELTA, BINANCE
    lot_size: int = 1
    tick_size: float = 0.05
    trading_hours: tuple[str, str] = ("09:15", "15:30")
    timezone: str = "Asia/Kolkata"
    margin_pct: float = 0.10  # 10% margin for futures
    max_position_pct: float = 0.20  # 20% of capital per position


# Predefined universe configurations
UNIVERSE_CONFIGS = {
    MarketSegment.NIFTY50: UniverseConfig(
        name="Nifty50",
        segment=MarketSegment.NIFTY50,
        symbols=NIFTY50_SYMBOLS,
        exchange="NSE",
        lot_size=1,
        tick_size=0.05,
        margin_pct=0.20,  # 20% margin for equity
        max_position_pct=0.15,
    ),
    MarketSegment.MIDCAP: UniverseConfig(
        name="Midcap",
        segment=MarketSegment.MIDCAP,
        symbols=MIDCAP_SYMBOLS,
        exchange="NSE",
        lot_size=1,
        tick_size=0.05,
        margin_pct=0.25,
        max_position_pct=0.10,
    ),
    MarketSegment.SMALLCAP: UniverseConfig(
        name="Smallcap",
        segment=MarketSegment.SMALLCAP,
        symbols=SMALLCAP_SYMBOLS,
        exchange="NSE",
        lot_size=1,
        tick_size=0.05,
        margin_pct=0.30,
        max_position_pct=0.05,
    ),
    MarketSegment.MCX_COMMODITIES: UniverseConfig(
        name="MCX Commodities",
        segment=MarketSegment.MCX_COMMODITIES,
        symbols=MCX_COMMODITIES,
        exchange="MCX",
        lot_size=1,
        tick_size=1.0,
        trading_hours=("09:00", "23:30"),
        margin_pct=0.10,
        max_position_pct=0.15,
    ),
    MarketSegment.CRYPTO_FUTURES: UniverseConfig(
        name="Delta Crypto Futures",
        segment=MarketSegment.CRYPTO_FUTURES,
        symbols=DELTA_CRYPTO_SYMBOLS,
        exchange="DELTA",
        lot_size=1,
        tick_size=0.01,
        trading_hours=("00:00", "23:59"),
        margin_pct=0.05,
        max_position_pct=0.10,
    ),
}


class UniverseManager:
    """Manages trading universes and symbol metadata."""
    
    def __init__(self, custom_universes: dict[MarketSegment, UniverseConfig] | None = None):
        self.universes = UNIVERSE_CONFIGS.copy()
        if custom_universes:
            self.universes.update(custom_universes)
    
    def get_universe(self, segment: MarketSegment) -> UniverseConfig:
        return self.universes[segment]
    
    def get_symbols(self, segment: MarketSegment) -> list[str]:
        return self.universes[segment].symbols
    
    def get_all_symbols(self, segments: list[MarketSegment] | None = None) -> list[str]:
        if segments is None:
            segments = list(MarketSegment)
        symbols = []
        for seg in segments:
            if seg in self.universes:
                symbols.extend(self.universes[seg].symbols)
        return list(set(symbols))  # Deduplicate
    
    def get_universe_info(self, segment: MarketSegment) -> dict:
        config = self.universes[segment]
        return {
            "name": config.name,
            "segment": config.segment.value,
            "exchange": config.exchange,
            "num_symbols": len(config.symbols),
            "symbols": config.symbols[:10] + (["..."] if len(config.symbols) > 10 else []),
            "trading_hours": config.trading_hours,
            "margin_pct": config.margin_pct,
            "max_position_pct": config.max_position_pct,
        }
    
    def filter_by_liquidity(self, segment: MarketSegment, min_avg_volume: float = 1e6) -> list[str]:
        """Filter symbols by minimum average volume (placeholder - would need real data)."""
        # In production, this would query historical volume data
        return self.get_symbols(segment)
    
    def get_random_subset(self, segment: MarketSegment, n: int, seed: int = 42) -> list[str]:
        """Get random subset of symbols for testing."""
        np.random.seed(seed)
        symbols = self.get_symbols(segment)
        return list(np.random.choice(symbols, size=min(n, len(symbols)), replace=False))


def get_nifty50_universe() -> UniverseConfig:
    return UNIVERSE_CONFIGS[MarketSegment.NIFTY50]


def get_midcap_universe() -> UniverseConfig:
    return UNIVERSE_CONFIGS[MarketSegment.MIDCAP]


def get_smallcap_universe() -> UniverseConfig:
    return UNIVERSE_CONFIGS[MarketSegment.SMALLCAP]


def get_mcx_universe() -> UniverseConfig:
    return UNIVERSE_CONFIGS[MarketSegment.MCX_COMMODITIES]


def get_crypto_universe() -> UniverseConfig:
    return UNIVERSE_CONFIGS[MarketSegment.CRYPTO_FUTURES]


# ============================================================================
# Symbol Metadata for NSE
# ============================================================================
NSE_SYMBOL_METADATA = {
    # Nifty50
    "RELIANCE": {"sector": "Oil & Gas", "market_cap": "Large", "lot_size": 250},
    "TCS": {"sector": "IT", "market_cap": "Large", "lot_size": 150},
    "HDFCBANK": {"sector": "Banking", "market_cap": "Large", "lot_size": 300},
    "ICICIBANK": {"sector": "Banking", "market_cap": "Large", "lot_size": 700},
    "HINDUNILVR": {"sector": "FMCG", "market_cap": "Large", "lot_size": 200},
    "INFY": {"sector": "IT", "market_cap": "Large", "lot_size": 300},
    "ITC": {"sector": "FMCG", "market_cap": "Large", "lot_size": 1600},
    "SBIN": {"sector": "Banking", "market_cap": "Large", "lot_size": 1500},
    "BHARTIARTL": {"sector": "Telecom", "market_cap": "Large", "lot_size": 851},
    "KOTAKBANK": {"sector": "Banking", "market_cap": "Large", "lot_size": 400},
    "LT": {"sector": "Construction", "market_cap": "Large", "lot_size": 300},
    "AXISBANK": {"sector": "Banking", "market_cap": "Large", "lot_size": 600},
    "ASIANPAINT": {"sector": "Paints", "market_cap": "Large", "lot_size": 200},
    "MARUTI": {"sector": "Auto", "market_cap": "Large", "lot_size": 100},
    "SUNPHARMA": {"sector": "Pharma", "market_cap": "Large", "lot_size": 700},
    "TITAN": {"sector": "Consumer", "market_cap": "Large", "lot_size": 150},
    "ULTRACEMCO": {"sector": "Cement", "market_cap": "Large", "lot_size": 100},
    "WIPRO": {"sector": "IT", "market_cap": "Large", "lot_size": 1500},
    "NESTLEIND": {"sector": "FMCG", "market_cap": "Large", "lot_size": 50},
    "POWERGRID": {"sector": "Power", "market_cap": "Large", "lot_size": 4000},
    "NTPC": {"sector": "Power", "market_cap": "Large", "lot_size": 5000},
    "TECHM": {"sector": "IT", "market_cap": "Large", "lot_size": 600},
    "TATAMOTORS": {"sector": "Auto", "market_cap": "Large", "lot_size": 700},
    "BAJFINANCE": {"sector": "NBFC", "market_cap": "Large", "lot_size": 125},
    "HCLTECH": {"sector": "IT", "market_cap": "Large", "lot_size": 350},
    "JSWSTEEL": {"sector": "Steel", "market_cap": "Large", "lot_size": 675},
    "ADANIENT": {"sector": "Conglomerate", "market_cap": "Large", "lot_size": 500},
    "ADANIPORTS": {"sector": "Ports", "market_cap": "Large", "lot_size": 800},
    "COALINDIA": {"sector": "Mining", "market_cap": "Large", "lot_size": 2200},
    "GRASIM": {"sector": "Cement", "market_cap": "Large", "lot_size": 375},
    "DRREDDY": {"sector": "Pharma", "market_cap": "Large", "lot_size": 125},
    "EICHERMOT": {"sector": "Auto", "market_cap": "Large", "lot_size": 25},
    "DIVISLAB": {"sector": "Pharma", "market_cap": "Large", "lot_size": 150},
    "BPCL": {"sector": "Oil & Gas", "market_cap": "Large", "lot_size": 900},
    "CIPLA": {"sector": "Pharma", "market_cap": "Large", "lot_size": 650},
    "APOLLOHOSP": {"sector": "Healthcare", "market_cap": "Large", "lot_size": 125},
    "HEROMOTOCO": {"sector": "Auto", "market_cap": "Large", "lot_size": 200},
    "BAJAJFINSV": {"sector": "Financial Services", "market_cap": "Large", "lot_size": 125},
    "BRITANNIA": {"sector": "FMCG", "market_cap": "Large", "lot_size": 200},
    "INDUSINDBK": {"sector": "Banking", "market_cap": "Large", "lot_size": 300},
    "ONGC": {"sector": "Oil & Gas", "market_cap": "Large", "lot_size": 3500},
    "TATACONSUM": {"sector": "FMCG", "market_cap": "Large", "lot_size": 900},
    "UPL": {"sector": "Chemicals", "market_cap": "Large", "lot_size": 1300},
    "SBILIFE": {"sector": "Insurance", "market_cap": "Large", "lot_size": 500},
    "HDFCLIFE": {"sector": "Insurance", "market_cap": "Large", "lot_size": 550},
    
    # Midcap (sample)
    "MPHASIS": {"sector": "IT", "market_cap": "Mid", "lot_size": 300},
    "PERSISTENT": {"sector": "IT", "market_cap": "Mid", "lot_size": 150},
    "COFORGE": {"sector": "IT", "market_cap": "Mid", "lot_size": 150},
    "LTIM": {"sector": "IT", "market_cap": "Mid", "lot_size": 100},
    "MINDTREE": {"sector": "IT", "market_cap": "Mid", "lot_size": 300},
    "MUTHOOTFIN": {"sector": "NBFC", "market_cap": "Mid", "lot_size": 750},
    "CHOLAFIN": {"sector": "NBFC", "market_cap": "Mid", "lot_size": 1250},
    "SHRIRAMFIN": {"sector": "NBFC", "market_cap": "Mid", "lot_size": 500},
    "LICHSGFIN": {"sector": "Housing Finance", "market_cap": "Mid", "lot_size": 550},
    "MANAPPURAM": {"sector": "NBFC", "market_cap": "Mid", "lot_size": 6000},
    "GODREJCP": {"sector": "FMCG", "market_cap": "Mid", "lot_size": 500},
    "DABUR": {"sector": "FMCG", "market_cap": "Mid", "lot_size": 1250},
    "MARICO": {"sector": "FMCG", "market_cap": "Mid", "lot_size": 1300},
    "COLPAL": {"sector": "FMCG", "market_cap": "Mid", "lot_size": 350},
    "EMAMILTD": {"sector": "FMCG", "market_cap": "Mid", "lot_size": 400},
    "JUBLFOOD": {"sector": "Consumer", "market_cap": "Mid", "lot_size": 250},
    "DEVYANI": {"sector": "Consumer", "market_cap": "Mid", "lot_size": 800},
    "WESTLIFE": {"sector": "Consumer", "market_cap": "Mid", "lot_size": 300},
    "SPECIALITY": {"sector": "Chemicals", "market_cap": "Mid", "lot_size": 100},
    "TRENT": {"sector": "Retail", "market_cap": "Mid", "lot_size": 300},
    "DMART": {"sector": "Retail", "market_cap": "Mid", "lot_size": 50},
    "PAGEIND": {"sector": "Textiles", "market_cap": "Mid", "lot_size": 20},
    "BATAINDIA": {"sector": "Consumer", "market_cap": "Mid", "lot_size": 225},
    "RELAXO": {"sector": "Consumer", "market_cap": "Mid", "lot_size": 350},
    "METROPOLIS": {"sector": "Healthcare", "market_cap": "Mid", "lot_size": 150},
    "LALPATHLAB": {"sector": "Healthcare", "market_cap": "Mid", "lot_size": 100},
    "DRLALPATHL": {"sector": "Healthcare", "market_cap": "Mid", "lot_size": 100},
    "THYROCARE": {"sector": "Healthcare", "market_cap": "Mid", "lot_size": 500},
    "VIJAYA": {"sector": "Healthcare", "market_cap": "Mid", "lot_size": 200},
    "KIMS": {"sector": "Healthcare", "market_cap": "Mid", "lot_size": 300},
    "MAXHEALTH": {"sector": "Healthcare", "market_cap": "Mid", "lot_size": 400},
    "FORTIS": {"sector": "Healthcare", "market_cap": "Mid", "lot_size": 1000},
    "NARAYANA": {"sector": "Healthcare", "market_cap": "Mid", "lot_size": 1000},
    "AARTIIND": {"sector": "Chemicals", "market_cap": "Mid", "lot_size": 375},
    "NAVINFLUOR": {"sector": "Chemicals", "market_cap": "Mid", "lot_size": 150},
    "DEEPAKNTR": {"sector": "Chemicals", "market_cap": "Mid", "lot_size": 100},
    "ROSSARI": {"sector": "Chemicals", "market_cap": "Mid", "lot_size": 200},
    "CLEAN": {"sector": "Chemicals", "market_cap": "Mid", "lot_size": 100},
    "GARMENTS": {"sector": "Textiles", "market_cap": "Mid", "lot_size": 200},
    "RAINBOW": {"sector": "Chemicals", "market_cap": "Mid", "lot_size": 100},
    
    # Smallcap (sample)
    "KPITTECH": {"sector": "IT", "market_cap": "Small", "lot_size": 400},
    "TANLA": {"sector": "IT", "market_cap": "Small", "lot_size": 500},
    "ROUTE": {"sector": "IT", "market_cap": "Small", "lot_size": 400},
    "HAPPSTMNDS": {"sector": "IT", "market_cap": "Small", "lot_size": 200},
    "KELLTONTEC": {"sector": "IT", "market_cap": "Small", "lot_size": 2000},
    "AFFLE": {"sector": "IT", "market_cap": "Small", "lot_size": 200},
    "BRIGHTCOM": {"sector": "IT", "market_cap": "Small", "lot_size": 5000},
    "INTELLECT": {"sector": "IT", "market_cap": "Small", "lot_size": 300},
    "NEWGEN": {"sector": "IT", "market_cap": "Small", "lot_size": 350},
    "ZENSARTECH": {"sector": "IT", "market_cap": "Small", "lot_size": 800},
    "SONATSOFTW": {"sector": "IT", "market_cap": "Small", "lot_size": 300},
    "TAKE": {"sector": "IT", "market_cap": "Small", "lot_size": 500},
    "CYIENT": {"sector": "IT", "market_cap": "Small", "lot_size": 250},
    "MASTEK": {"sector": "IT", "market_cap": "Small", "lot_size": 300},
    "RAMCOSYS": {"sector": "IT", "market_cap": "Small", "lot_size": 200},
    "TEJASNET": {"sector": "IT", "market_cap": "Small", "lot_size": 500},
    "HFCL": {"sector": "Telecom", "market_cap": "Small", "lot_size": 3500},
    "STERLITE": {"sector": "Telecom", "market_cap": "Small", "lot_size": 1000},
    "GTL": {"sector": "Telecom", "market_cap": "Small", "lot_size": 5000},
    "VTL": {"sector": "Telecom", "market_cap": "Small", "lot_size": 1000},
    "CHEMCON": {"sector": "Chemicals", "market_cap": "Small", "lot_size": 150},
    "LXN": {"sector": "Chemicals", "market_cap": "Small", "lot_size": 200},
    "HERANBA": {"sector": "Chemicals", "market_cap": "Small", "lot_size": 300},
    "GHCL": {"sector": "Chemicals", "market_cap": "Small", "lot_size": 500},
    "GUJALKALI": {"sector": "Chemicals", "market_cap": "Small", "lot_size": 1000},
    "DCMSHRIRAM": {"sector": "Chemicals", "market_cap": "Small", "lot_size": 200},
    "TATACHEM": {"sector": "Chemicals", "market_cap": "Small", "lot_size": 500},
    "GSFC": {"sector": "Fertilisers", "market_cap": "Small", "lot_size": 1500},
    "GNFC": {"sector": "Fertilisers", "market_cap": "Small", "lot_size": 500},
    "IEX": {"sector": "Power Exchange", "market_cap": "Small", "lot_size": 2000},
    "PTC": {"sector": "Power", "market_cap": "Small", "lot_size": 4000},
    "NHPC": {"sector": "Power", "market_cap": "Small", "lot_size": 20000},
    "SJVN": {"sector": "Power", "market_cap": "Small", "lot_size": 15000},
    "NLCINDIA": {"sector": "Power", "market_cap": "Small", "lot_size": 5000},
    "RVNL": {"sector": "Railways", "market_cap": "Small", "lot_size": 2000},
    "IRCON": {"sector": "Railways", "market_cap": "Small", "lot_size": 1500},
    "RAILTEL": {"sector": "Railways", "market_cap": "Small", "lot_size": 2000},
    "RITES": {"sector": "Railways", "market_cap": "Small", "lot_size": 500},
    "IRFC": {"sector": "Railways", "market_cap": "Small", "lot_size": 20000},
}


def get_symbol_metadata(symbol: str) -> dict:
    """Get metadata for a symbol (sector, lot size, etc.)."""
    return NSE_SYMBOL_METADATA.get(symbol, {
        "sector": "Unknown",
        "market_cap": "Unknown",
        "lot_size": 1,
    })


def get_lot_size(symbol: str) -> int:
    """Get lot size for a symbol."""
    return get_symbol_metadata(symbol).get("lot_size", 1)


def get_sector(symbol: str) -> str:
    """Get sector for a symbol."""
    return get_symbol_metadata(symbol).get("sector", "Unknown")