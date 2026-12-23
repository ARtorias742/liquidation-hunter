#!/usr/bin/env python3
"""
Equity Research & Growth Stock Screening Framework

Designed for ₹2,000 capital targeting ₹50-100/month (2.5-5% monthly)
Focus: NSE/BSE stocks with 30-day growth potential
"""

import json
import sqlite3
import argparse
from datetime import datetime, timedelta
from pathlib import Path
from dataclasses import dataclass, asdict
from typing import Optional, List, Dict
import random

DB_PATH = "data/equity_research.db"
SCHEMA_FILE = "scripts/equity_schema.sql"


# =====================================================================
# Data Models
# =====================================================================

@dataclass
class CompanyProfile:
    """Fundamental company profile for growth screening"""
    symbol: str
    name: str
    sector: str
    industry: str
    market_cap_cr: float          # Market cap in crores
    pe_ratio: float
    pb_ratio: float
    roe_pct: float                # Return on Equity %
    roce_pct: float               # Return on Capital Employed %
    debt_to_equity: float
    revenue_cagr_3y: float        # 3-year revenue CAGR %
    profit_cagr_3y: float         # 3-year profit CAGR %
    promoter_holding_pct: float
    fii_holding_pct: float
    dividend_yield_pct: float
    face_value: float
    book_value: float
    eps: float                    # Earnings per share
    last_updated: str
    
    # Computed scores
    growth_score: float = 0.0     # 0-100
    value_score: float = 0.0      # 0-100
    quality_score: float = 0.0    # 0-100
    momentum_score: float = 0.0   # 0-100
    composite_score: float = 0.0  # 0-100


@dataclass
class TechnicalSnapshot:
    """Technical analysis snapshot for entry timing"""
    symbol: str
    date: str
    close: float
    sma_20: float
    sma_50: float
    sma_200: float
    rsi_14: float
    macd: float
    macd_signal: float
    macd_histogram: float
    bollinger_upper: float
    bollinger_lower: float
    bollinger_mid: float
    volume: int
    avg_volume_20: int
    volume_ratio: float           # volume / avg_volume_20
    atr_14: float
    adx_14: float
    supertrend: float
    supertrend_direction: str     # BUY/SELL
    pivot_point: float
    resistance_1: float
    support_1: float
    
    # Pattern signals
    breakout_20d: bool = False
    breakout_50d: bool = False
    volume_surge: bool = False
    rsi_oversold: bool = False
    rsi_overbought: bool = False
    macd_bullish_cross: bool = False
    golden_cross: bool = False    # SMA50 > SMA200
    death_cross: bool = False     # SMA50 < SMA200


@dataclass
class TradeSetup:
    """Complete trade setup combining fundamental + technical"""
    symbol: str
    company_name: str
    setup_date: str
    entry_price: float
    stop_loss: float
    target_1: float
    target_2: float
    target_3: float
    risk_per_share: float
    reward_risk_ratio: float
    position_size: int            # shares
    capital_required: float       # INR
    expected_return_pct: float
    max_hold_days: int
    setup_type: str               # BREAKOUT, PULLBACK, MOMENTUM, TURNAROUND
    conviction: str               # HIGH, MEDIUM, LOW
    fundamental_score: float
    technical_score: float
    catalyst: str                 # EARNINGS, NEWS, SECTOR_TAILWIND, TECHNICAL
    notes: str = ""


@dataclass
class BacktestTrade:
    """Record of a backtested trade"""
    trade_id: str
    symbol: str
    setup: TradeSetup
    entry_date: str
    entry_price: float
    exit_date: str = ""
    exit_price: float = 0.0
    exit_reason: str = ""         # TARGET_1, TARGET_2, TARGET_3, STOP_LOSS, TIME_EXIT, MANUAL
    hold_days: int = 0
    pnl_per_share: float = 0.0
    pnl_pct: float = 0.0
    pnl_inr: float = 0.0
    fees_inr: float = 0.0
    net_pnl_inr: float = 0.0
    max_favorable_pct: float = 0.0
    max_adverse_pct: float = 0.0


# =====================================================================
# Database Schema
# =====================================================================

EQUITY_SCHEMA = """
PRAGMA foreign_keys = ON;
PRAGMA journal_mode = WAL;

-- Company fundamental profiles
CREATE TABLE IF NOT EXISTS companies (
    symbol TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    sector TEXT,
    industry TEXT,
    market_cap_cr REAL,
    pe_ratio REAL,
    pb_ratio REAL,
    roe_pct REAL,
    roce_pct REAL,
    debt_to_equity REAL,
    revenue_cagr_3y REAL,
    profit_cagr_3y REAL,
    promoter_holding_pct REAL,
    fii_holding_pct REAL,
    dividend_yield_pct REAL,
    face_value REAL,
    book_value REAL,
    eps REAL,
    last_updated TEXT,
    growth_score REAL DEFAULT 0,
    value_score REAL DEFAULT 0,
    quality_score REAL DEFAULT 0,
    momentum_score REAL DEFAULT 0,
    composite_score REAL DEFAULT 0
);

-- Technical snapshots (daily)
CREATE TABLE IF NOT EXISTS technicals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    symbol TEXT NOT NULL,
    date TEXT NOT NULL,
    close REAL,
    sma_20 REAL,
    sma_50 REAL,
    sma_200 REAL,
    rsi_14 REAL,
    macd REAL,
    macd_signal REAL,
    macd_histogram REAL,
    bollinger_upper REAL,
    bollinger_lower REAL,
    bollinger_mid REAL,
    volume INTEGER,
    avg_volume_20 INTEGER,
    volume_ratio REAL,
    atr_14 REAL,
    adx_14 REAL,
    supertrend REAL,
    supertrend_direction TEXT,
    pivot_point REAL,
    resistance_1 REAL,
    support_1 REAL,
    breakout_20d INTEGER DEFAULT 0,
    breakout_50d INTEGER DEFAULT 0,
    volume_surge INTEGER DEFAULT 0,
    rsi_oversold INTEGER DEFAULT 0,
    rsi_overbought INTEGER DEFAULT 0,
    macd_bullish_cross INTEGER DEFAULT 0,
    golden_cross INTEGER DEFAULT 0,
    death_cross INTEGER DEFAULT 0,
    FOREIGN KEY (symbol) REFERENCES companies(symbol),
    UNIQUE(symbol, date)
);
CREATE INDEX IF NOT EXISTS idx_technicals_symbol_date ON technicals(symbol, date);

-- Trade setups (generated signals)
CREATE TABLE IF NOT EXISTS trade_setups (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    setup_id TEXT UNIQUE NOT NULL,
    symbol TEXT NOT NULL,
    company_name TEXT,
    setup_date TEXT NOT NULL,
    entry_price REAL,
    stop_loss REAL,
    target_1 REAL,
    target_2 REAL,
    target_3 REAL,
    risk_per_share REAL,
    reward_risk_ratio REAL,
    position_size INTEGER,
    capital_required REAL,
    expected_return_pct REAL,
    max_hold_days INTEGER,
    setup_type TEXT,
    conviction TEXT,
    fundamental_score REAL,
    technical_score REAL,
    catalyst TEXT,
    notes TEXT,
    status TEXT DEFAULT 'ACTIVE',  -- ACTIVE, TRIGGERED, EXPIRED, CANCELLED
    FOREIGN KEY (symbol) REFERENCES companies(symbol)
);
CREATE INDEX IF NOT EXISTS idx_setups_symbol_date ON trade_setups(symbol, setup_date);

-- Backtest trades
CREATE TABLE IF NOT EXISTS backtest_trades (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    trade_id TEXT UNIQUE NOT NULL,
    setup_id TEXT,
    symbol TEXT NOT NULL,
    entry_date TEXT,
    entry_price REAL,
    exit_date TEXT,
    exit_price REAL,
    exit_reason TEXT,
    hold_days INTEGER,
    pnl_per_share REAL,
    pnl_pct REAL,
    pnl_inr REAL,
    fees_inr REAL,
    net_pnl_inr REAL,
    max_favorable_pct REAL,
    max_adverse_pct REAL,
    FOREIGN KEY (setup_id) REFERENCES trade_setups(setup_id),
    FOREIGN KEY (symbol) REFERENCES companies(symbol)
);
CREATE INDEX IF NOT EXISTS idx_trades_symbol_date ON backtest_trades(symbol, entry_date);

-- Portfolio tracking
CREATE TABLE IF NOT EXISTS portfolio_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    date TEXT NOT NULL,
    total_capital REAL,
    invested_capital REAL,
    cash REAL,
    unrealized_pnl REAL,
    realized_pnl REAL,
    total_value REAL,
    daily_return_pct REAL,
    max_drawdown_pct REAL
);
CREATE INDEX IF NOT EXISTS idx_portfolio_date ON portfolio_snapshots(date);

-- Watchlist
CREATE TABLE IF NOT EXISTS watchlist (
    symbol TEXT PRIMARY KEY,
    added_date TEXT,
    priority TEXT,        -- HIGH, MEDIUM, LOW
    target_entry REAL,
    notes TEXT,
    FOREIGN KEY (symbol) REFERENCES companies(symbol)
);

-- Research notes
CREATE TABLE IF NOT EXISTS research_notes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    symbol TEXT,
    date TEXT,
    category TEXT,        -- FUNDAMENTAL, TECHNICAL, NEWS, CATALYST
    title TEXT,
    content TEXT,
    source TEXT,
    importance INTEGER,   -- 1-5
    FOREIGN KEY (symbol) REFERENCES companies(symbol)
);
"""


# =====================================================================
# Sample NSE Stock Universe (Focus on ₹2000 capital suitability)
# =====================================================================

SAMPLE_COMPANIES = [
    # Large Cap (Stable, lower volatility)
    {"symbol": "RELIANCE", "name": "Reliance Industries", "sector": "Energy", "industry": "Oil & Gas", "market_cap_cr": 1700000, "pe_ratio": 24.5, "pb_ratio": 2.1, "roe_pct": 12.5, "roce_pct": 14.2, "debt_to_equity": 0.45, "revenue_cagr_3y": 15.2, "profit_cagr_3y": 18.5, "promoter_holding_pct": 50.3, "fii_holding_pct": 24.1, "dividend_yield_pct": 0.3, "face_value": 10, "book_value": 1350, "eps": 58.5},
    {"symbol": "TCS", "name": "Tata Consultancy Services", "sector": "IT", "industry": "Software Services", "market_cap_cr": 1350000, "pe_ratio": 28.5, "pb_ratio": 12.5, "roe_pct": 45.2, "roce_pct": 52.1, "debt_to_equity": 0.02, "revenue_cagr_3y": 12.8, "profit_cagr_3y": 11.5, "promoter_holding_pct": 72.4, "fii_holding_pct": 14.2, "dividend_yield_pct": 1.8, "face_value": 1, "book_value": 295, "eps": 112.3},
    {"symbol": "HDFCBANK", "name": "HDFC Bank", "sector": "Financial", "industry": "Private Bank", "market_cap_cr": 1100000, "pe_ratio": 19.5, "pb_ratio": 2.8, "roe_pct": 16.8, "roce_pct": 18.5, "debt_to_equity": 0.0, "revenue_cagr_3y": 18.5, "profit_cagr_3y": 20.2, "promoter_holding_pct": 25.5, "fii_holding_pct": 42.1, "dividend_yield_pct": 1.1, "face_value": 1, "book_value": 585, "eps": 62.4},
    
    # Mid Cap (Growth potential)
    {"symbol": "TRENT", "name": "Trent Ltd", "sector": "Consumer", "industry": "Retail", "market_cap_cr": 45000, "pe_ratio": 65.2, "pb_ratio": 14.5, "roe_pct": 25.8, "roce_pct": 32.1, "debt_to_equity": 0.15, "revenue_cagr_3y": 35.5, "profit_cagr_3y": 42.8, "promoter_holding_pct": 37.2, "fii_holding_pct": 28.5, "dividend_yield_pct": 0.2, "face_value": 1, "book_value": 185, "eps": 48.2},
    {"symbol": "DMART", "name": "Avenue Supermarts", "sector": "Consumer", "industry": "Retail", "market_cap_cr": 280000, "pe_ratio": 85.5, "pb_ratio": 18.2, "roe_pct": 22.5, "roce_pct": 28.5, "debt_to_equity": 0.08, "revenue_cagr_3y": 28.5, "profit_cagr_3y": 31.2, "promoter_holding_pct": 74.5, "fii_holding_pct": 12.3, "dividend_yield_pct": 0.0, "face_value": 10, "book_value": 1450, "eps": 105.6},
    {"symbol": "BAJFINANCE", "name": "Bajaj Finance", "sector": "Financial", "industry": "NBFC", "market_cap_cr": 350000, "pe_ratio": 32.5, "pb_ratio": 5.8, "roe_pct": 21.5, "roce_pct": 24.8, "debt_to_equity": 4.2, "revenue_cagr_3y": 22.8, "profit_cagr_3y": 25.5, "promoter_holding_pct": 52.8, "fii_holding_pct": 22.1, "dividend_yield_pct": 0.4, "face_value": 2, "book_value": 1450, "eps": 185.4},
    
    # Small/Mid Cap High Growth (Higher risk, higher reward)
    {"symbol": "POLICYBZR", "name": "PB Fintech", "sector": "Financial", "industry": "InsurTech", "market_cap_cr": 28000, "pe_ratio": -15.2, "pb_ratio": 3.5, "roe_pct": -18.5, "roce_pct": -12.5, "debt_to_equity": 0.05, "revenue_cagr_3y": 65.5, "profit_cagr_3y": -45.2, "promoter_holding_pct": 45.2, "fii_holding_pct": 18.5, "dividend_yield_pct": 0.0, "face_value": 2, "book_value": 185, "eps": -12.5},
    {"symbol": "ZOMATO", "name": "Zomato Ltd", "sector": "Consumer", "industry": "Food Delivery", "market_cap_cr": 120000, "pe_ratio": -45.8, "pb_ratio": 4.2, "roe_pct": -12.5, "roce_pct": -8.5, "debt_to_equity": 0.02, "revenue_cagr_3y": 78.5, "profit_cagr_3y": -35.8, "promoter_holding_pct": 12.5, "fii_holding_pct": 28.5, "dividend_yield_pct": 0.0, "face_value": 1, "book_value": 45, "eps": -3.2},
    {"symbol": "NYKAA", "name": "FSN E-Commerce", "sector": "Consumer", "industry": "Beauty E-commerce", "market_cap_cr": 35000, "pe_ratio": 125.5, "pb_ratio": 8.5, "roe_pct": 8.5, "roce_pct": 12.5, "debt_to_equity": 0.08, "revenue_cagr_3y": 42.5, "profit_cagr_3y": 55.2, "promoter_holding_pct": 52.8, "fii_holding_pct": 15.2, "dividend_yield_pct": 0.0, "face_value": 1, "book_value": 42, "eps": 2.8},
    
    # Turnaround / Value plays
    {"symbol": "IDEA", "name": "Vodafone Idea", "sector": "Telecom", "industry": "Telecom Services", "market_cap_cr": 45000, "pe_ratio": -8.5, "pb_ratio": 1.2, "roe_pct": -45.2, "roce_pct": -15.8, "debt_to_equity": 12.5, "revenue_cagr_3y": -8.5, "profit_cagr_3y": -125.5, "promoter_holding_pct": 48.5, "fii_holding_pct": 18.2, "dividend_yield_pct": 0.0, "face_value": 10, "book_value": 8.5, "eps": -4.2},
    {"symbol": "YESBANK", "name": "Yes Bank", "sector": "Financial", "industry": "Private Bank", "market_cap_cr": 38000, "pe_ratio": 18.5, "pb_ratio": 0.9, "roe_pct": 2.5, "roce_pct": 3.8, "debt_to_equity": 0.0, "revenue_cagr_3y": -12.5, "profit_cagr_3y": -85.2, "promoter_holding_pct": 0.0, "fii_holding_pct": 12.5, "dividend_yield_pct": 0.0, "face_value": 2, "book_value": 25.5, "eps": 1.8},
    
    # Commodity plays (MCX linked)
    {"symbol": "HINDALCO", "name": "Hindalco Industries", "sector": "Metals", "industry": "Aluminum", "market_cap_cr": 115000, "pe_ratio": 12.5, "pb_ratio": 1.4, "roe_pct": 12.8, "roce_pct": 15.5, "debt_to_equity": 0.65, "revenue_cagr_3y": 18.5, "profit_cagr_3y": 22.5, "promoter_holding_pct": 34.5, "fii_holding_pct": 22.8, "dividend_yield_pct": 1.2, "face_value": 1, "book_value": 385, "eps": 42.5},
    {"symbol": "JSWSTEEL", "name": "JSW Steel", "sector": "Metals", "industry": "Steel", "market_cap_cr": 165000, "pe_ratio": 14.2, "pb_ratio": 1.8, "roe_pct": 15.8, "roce_pct": 18.2, "debt_to_equity": 0.85, "revenue_cagr_3y": 20.5, "profit_cagr_3y": 28.5, "promoter_holding_pct": 42.5, "fii_holding_pct": 18.5, "dividend_yield_pct": 1.5, "face_value": 1, "book_value": 585, "eps": 68.5},
    {"symbol": "COALINDIA", "name": "Coal India", "sector": "Mining", "industry": "Coal", "market_cap_cr": 145000, "pe_ratio": 8.5, "pb_ratio": 1.2, "roe_pct": 35.5, "roce_pct": 42.5, "debt_to_equity": 0.05, "revenue_cagr_3y": 5.2, "profit_cagr_3y": 8.5, "promoter_holding_pct": 66.1, "fii_holding_pct": 8.2, "dividend_yield_pct": 8.5, "face_value": 10, "book_value": 125, "eps": 28.5},
]


# =====================================================================
# Scoring Algorithms
# =====================================================================

def calculate_fundamental_scores(company: CompanyProfile) -> CompanyProfile:
    """Calculate growth, value, quality, momentum scores (0-100)"""
    
    # Growth Score (0-100)
    growth_factors = [
        min(company.revenue_cagr_3y * 2, 30),           # Max 30 pts for 15%+ revenue growth
        min(company.profit_cagr_3y * 1.5, 25),          # Max 25 pts for 16%+ profit growth
        min(max(company.roe_pct - 10, 0) * 1.5, 25),    # Max 25 pts for 25%+ ROE
        min(max(company.roce_pct - 12, 0) * 1.2, 20),   # Max 20 pts for 30%+ ROCE
    ]
    company.growth_score = min(sum(growth_factors), 100)
    
    # Value Score (0-100) - lower is better for PE, PB
    value_factors = [
        max(0, 30 - company.pe_ratio * 0.8),            # Max 30 pts for PE < 15
        max(0, 25 - company.pb_ratio * 5),              # Max 25 pts for PB < 3
        min(company.dividend_yield_pct * 10, 20),       # Max 20 pts for 2%+ yield
        max(0, 25 - company.debt_to_equity * 10),       # Max 25 pts for D/E < 0.5
    ]
    company.value_score = min(sum(value_factors), 100)
    
    # Quality Score (0-100)
    quality_factors = [
        min(company.promoter_holding_pct * 0.4, 30),    # Max 30 pts for 75%+ promoter holding
        min(company.fii_holding_pct * 0.5, 20),         # Max 20 pts for 40%+ FII
        max(0, 25 - abs(company.profit_cagr_3y - company.revenue_cagr_3y) * 0.5),  # Earnings quality
        min(max(company.roe_pct, 0) * 0.8, 25),         # Profitability
    ]
    company.quality_score = min(sum(quality_factors), 100)
    
    # Momentum Score (placeholder - needs price data)
    company.momentum_score = 50  # Neutral default
    
    # Composite Score (weighted)
    company.composite_score = (
        company.growth_score * 0.35 +
        company.value_score * 0.25 +
        company.quality_score * 0.25 +
        company.momentum_score * 0.15
    )
    
    return company


def generate_technical_snapshot(symbol: str, base_price: float, date: str) -> TechnicalSnapshot:
    """Generate realistic technical snapshot (in production, fetch from data vendor)"""
    # Simulate realistic technical indicators
    close = base_price * random.uniform(0.95, 1.05)
    
    sma_20 = close * random.uniform(0.98, 1.02)
    sma_50 = close * random.uniform(0.95, 1.05)
    sma_200 = close * random.uniform(0.90, 1.10)
    
    rsi = random.uniform(30, 70)
    macd = random.uniform(-2, 2)
    macd_signal = macd + random.uniform(-0.5, 0.5)
    
    atr = close * 0.02
    
    return TechnicalSnapshot(
        symbol=symbol,
        date=date,
        close=round(close, 2),
        sma_20=round(sma_20, 2),
        sma_50=round(sma_50, 2),
        sma_200=round(sma_200, 2),
        rsi_14=round(rsi, 2),
        macd=round(macd, 4),
        macd_signal=round(macd_signal, 4),
        macd_histogram=round(macd - macd_signal, 4),
        bollinger_upper=round(close * 1.04, 2),
        bollinger_lower=round(close * 0.96, 2),
        bollinger_mid=round(close, 2),
        volume=random.randint(500000, 5000000),
        avg_volume_20=random.randint(1000000, 3000000),
        volume_ratio=random.uniform(0.5, 3.0),
        atr_14=round(atr, 2),
        adx_14=random.uniform(15, 35),
        supertrend=round(close * random.uniform(0.97, 1.03), 2),
        supertrend_direction=random.choice(["BUY", "SELL"]),
        pivot_point=round(close, 2),
        resistance_1=round(close * 1.03, 2),
        support_1=round(close * 0.97, 2),
        breakout_20d=close > sma_20 * 1.02,
        breakout_50d=close > sma_50 * 1.03,
        volume_surge=random.random() < 0.2,
        rsi_oversold=rsi < 30,
        rsi_overbought=rsi > 70,
        macd_bullish_cross=macd > macd_signal,
        golden_cross=sma_50 > sma_200,
        death_cross=sma_50 < sma_200,
    )


def generate_trade_setup(company: CompanyProfile, tech: TechnicalSnapshot, 
                         capital: float = 2000, risk_pct: float = 0.02) -> TradeSetup:
    """Generate a trade setup based on fundamental + technical analysis"""
    
    entry_price = tech.close
    atr = tech.atr_14
    
    # Stop loss: 1.5 ATR below entry (for swing trades)
    stop_loss = entry_price - 1.5 * atr
    risk_per_share = entry_price - stop_loss
    
    # Targets: 1:2, 1:3, 1:4 risk-reward
    target_1 = entry_price + 2 * risk_per_share
    target_2 = entry_price + 3 * risk_per_share
    target_3 = entry_price + 4 * risk_per_share
    
    # Position sizing
    max_risk_inr = capital * risk_pct
    position_size = int(max_risk_inr / risk_per_share) if risk_per_share > 0 else 0
    position_size = max(1, min(position_size, 100))  # Cap at 100 shares for small cap
    capital_required = position_size * entry_price
    
    # Determine setup type
    if tech.breakout_20d and tech.volume_surge:
        setup_type = "BREAKOUT"
    elif tech.golden_cross and tech.macd_bullish_cross:
        setup_type = "MOMENTUM"
    elif tech.rsi_oversold and tech.supertrend_direction == "BUY":
        setup_type = "PULLBACK"
    elif company.profit_cagr_3y > 20 and company.pe_ratio < 20:
        setup_type = "TURNAROUND"
    else:
        setup_type = "MOMENTUM"
    
    # Conviction based on scores
    avg_score = (company.composite_score + 50) / 2  # Include tech score
    if avg_score > 70:
        conviction = "HIGH"
    elif avg_score > 50:
        conviction = "MEDIUM"
    else:
        conviction = "LOW"
    
    # Expected return (conservative: target_1 hit probability ~50%)
    expected_return = (target_1 - entry_price) / entry_price * 100
    
    # Catalyst
    if company.profit_cagr_3y > 25:
        catalyst = "HIGH_GROWTH"
    elif tech.breakout_20d:
        catalyst = "TECHNICAL_BREAKOUT"
    elif company.revenue_cagr_3y > 20:
        catalyst = "SECTOR_TAILWIND"
    else:
        catalyst = "TECHNICAL"
    
    return TradeSetup(
        symbol=company.symbol,
        company_name=company.name,
        setup_date=tech.date,
        entry_price=round(entry_price, 2),
        stop_loss=round(stop_loss, 2),
        target_1=round(target_1, 2),
        target_2=round(target_2, 2),
        target_3=round(target_3, 2),
        risk_per_share=round(risk_per_share, 2),
        reward_risk_ratio=round(2.0, 2),
        position_size=position_size,
        capital_required=round(capital_required, 2),
        expected_return_pct=round(expected_return, 2),
        max_hold_days=20,
        setup_type=setup_type,
        conviction=conviction,
        fundamental_score=round(company.composite_score, 2),
        technical_score=50.0,  # Placeholder
        catalyst=catalyst,
        notes=f"Growth:{company.growth_score:.0f} Value:{company.value_score:.0f} Quality:{company.quality_score:.0f}"
    )


# =====================================================================
# Database Manager
# =====================================================================

class EquityResearchDB:
    def __init__(self, db_path: str = DB_PATH):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()
    
    def _init_db(self):
        with sqlite3.connect(self.db_path) as conn:
            conn.executescript(EQUITY_SCHEMA)
            conn.commit()
    
    def get_connection(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn
    
    def upsert_company(self, company: CompanyProfile):
        with self.get_connection() as conn:
            conn.execute("""
                INSERT OR REPLACE INTO companies (
                    symbol, name, sector, industry, market_cap_cr,
                    pe_ratio, pb_ratio, roe_pct, roce_pct, debt_to_equity,
                    revenue_cagr_3y, profit_cagr_3y, promoter_holding_pct,
                    fii_holding_pct, dividend_yield_pct, face_value,
                    book_value, eps, last_updated,
                    growth_score, value_score, quality_score,
                    momentum_score, composite_score
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                company.symbol, company.name, company.sector, company.industry,
                company.market_cap_cr, company.pe_ratio, company.pb_ratio,
                company.roe_pct, company.roce_pct, company.debt_to_equity,
                company.revenue_cagr_3y, company.profit_cagr_3y,
                company.promoter_holding_pct, company.fii_holding_pct,
                company.dividend_yield_pct, company.face_value,
                company.book_value, company.eps, company.last_updated,
                company.growth_score, company.value_score, company.quality_score,
                company.momentum_score, company.composite_score
            ))
            conn.commit()
    
    def insert_technical(self, tech: TechnicalSnapshot):
        with self.get_connection() as conn:
            conn.execute("""
                INSERT OR REPLACE INTO technicals (
                    symbol, date, close, sma_20, sma_50, sma_200,
                    rsi_14, macd, macd_signal, macd_histogram,
                    bollinger_upper, bollinger_lower, bollinger_mid,
                    volume, avg_volume_20, volume_ratio, atr_14, adx_14,
                    supertrend, supertrend_direction, pivot_point,
                    resistance_1, support_1,
                    breakout_20d, breakout_50d, volume_surge,
                    rsi_oversold, rsi_overbought, macd_bullish_cross,
                    golden_cross, death_cross
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                tech.symbol, tech.date, tech.close, tech.sma_20, tech.sma_50, tech.sma_200,
                tech.rsi_14, tech.macd, tech.macd_signal, tech.macd_histogram,
                tech.bollinger_upper, tech.bollinger_lower, tech.bollinger_mid,
                tech.volume, tech.avg_volume_20, tech.volume_ratio, tech.atr_14, tech.adx_14,
                tech.supertrend, tech.supertrend_direction, tech.pivot_point,
                tech.resistance_1, tech.support_1,
                int(tech.breakout_20d), int(tech.breakout_50d), int(tech.volume_surge),
                int(tech.rsi_oversold), int(tech.rsi_overbought), int(tech.macd_bullish_cross),
                int(tech.golden_cross), int(tech.death_cross)
            ))
            conn.commit()
    
    def insert_trade_setup(self, setup: TradeSetup) -> str:
        setup_id = f"SETUP_{setup.symbol}_{setup.setup_date.replace('-', '')}_{random.randint(1000,9999)}"
        with self.get_connection() as conn:
            conn.execute("""
                INSERT OR REPLACE INTO trade_setups (
                    setup_id, symbol, company_name, setup_date,
                    entry_price, stop_loss, target_1, target_2, target_3,
                    risk_per_share, reward_risk_ratio, position_size,
                    capital_required, expected_return_pct, max_hold_days,
                    setup_type, conviction, fundamental_score, technical_score,
                    catalyst, notes, status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'ACTIVE')
            """, (
                setup_id, setup.symbol, setup.company_name, setup.setup_date,
                setup.entry_price, setup.stop_loss, setup.target_1, setup.target_2, setup.target_3,
                setup.risk_per_share, setup.reward_risk_ratio, setup.position_size,
                setup.capital_required, setup.expected_return_pct, setup.max_hold_days,
                setup.setup_type, setup.conviction, setup.fundamental_score, setup.technical_score,
                setup.catalyst, setup.notes
            ))
            conn.commit()
        return setup_id
    
    def insert_backtest_trade(self, trade: BacktestTrade):
        with self.get_connection() as conn:
            conn.execute("""
                INSERT OR REPLACE INTO backtest_trades (
                    trade_id, setup_id, symbol, entry_date, entry_price,
                    exit_date, exit_price, exit_reason, hold_days,
                    pnl_per_share, pnl_pct, pnl_inr, fees_inr, net_pnl_inr,
                    max_favorable_pct, max_adverse_pct
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                trade.trade_id, trade.setup.setup_id if trade.setup else None,
                trade.symbol, trade.entry_date, trade.entry_price,
                trade.exit_date, trade.exit_price, trade.exit_reason, trade.hold_days,
                trade.pnl_per_share, trade.pnl_pct, trade.pnl_inr,
                trade.fees_inr, trade.net_pnl_inr,
                trade.max_favorable_pct, trade.max_adverse_pct
            ))
            conn.commit()
    
    def get_watchlist_candidates(self, min_score: float = 50) -> List[CompanyProfile]:
        with self.get_connection() as conn:
            rows = conn.execute("""
                SELECT * FROM companies WHERE composite_score >= ? ORDER BY composite_score DESC
            """, (min_score,)).fetchall()
            return [CompanyProfile(**dict(row)) for row in rows]
    
    def get_active_setups(self) -> List[dict]:
        with self.get_connection() as conn:
            return [dict(row) for row in conn.execute("""
                SELECT * FROM trade_setups WHERE status = 'ACTIVE' ORDER BY setup_date DESC
            """).fetchall()]
    
    def get_backtest_summary(self) -> dict:
        with self.get_connection() as conn:
            total = conn.execute("SELECT COUNT(*) FROM backtest_trades").fetchone()[0]
            wins = conn.execute("SELECT COUNT(*) FROM backtest_trades WHERE net_pnl_inr > 0").fetchone()[0]
            total_pnl = conn.execute("SELECT SUM(net_pnl_inr) FROM backtest_trades").fetchone()[0] or 0
            total_fees = conn.execute("SELECT SUM(fees_inr) FROM backtest_trades").fetchone()[0] or 0
            avg_hold = conn.execute("SELECT AVG(hold_days) FROM backtest_trades").fetchone()[0] or 0
            return {
                "total_trades": total,
                "wins": wins,
                "losses": total - wins,
                "win_rate": wins / total * 100 if total > 0 else 0,
                "total_pnl": total_pnl,
                "total_fees": total_fees,
                "net_pnl": total_pnl,
                "avg_hold_days": avg_hold
            }


# =====================================================================
# Backtest Engine
# =====================================================================

class EquityBacktestEngine:
    def __init__(self, db: EquityResearchDB, initial_capital: float = 2000):
        self.db = db
        self.initial_capital = initial_capital
        self.capital = initial_capital
        self.open_positions: Dict[str, BacktestTrade] = {}
        self.closed_trades: List[BacktestTrade] = []
        self.daily_capital: List[tuple] = []
    
    def run_backtest(self, start_date: str, end_date: str, 
                     symbols: List[str] = None) -> dict:
        """Run backtest on historical setups"""
        if symbols is None:
            # Get all symbols with setups
            with self.db.get_connection() as conn:
                symbols = [row[0] for row in conn.execute(
                    "SELECT DISTINCT symbol FROM trade_setups WHERE setup_date BETWEEN ? AND ?",
                    (start_date, end_date)).fetchall()]
        
        print(f"Running backtest from {start_date} to {end_date} on {len(symbols)} symbols...")
        
        # For each symbol, simulate trades
        for symbol in symbols:
            self._simulate_symbol(symbol, start_date, end_date)
        
        # Close any remaining positions at end
        self._close_all_positions(end_date)
        
        return self._generate_report()
    
    def _simulate_symbol(self, symbol: str, start_date: str, end_date: str):
        """Simulate trades for a single symbol"""
        with self.db.get_connection() as conn:
            # Get setups for this symbol
            setups = conn.execute("""
                SELECT * FROM trade_setups 
                WHERE symbol = ? AND setup_date BETWEEN ? AND ? AND status = 'ACTIVE'
                ORDER BY setup_date
            """, (symbol, start_date, end_date)).fetchall()
            
            # Get price data (technicals)
            price_data = conn.execute("""
                SELECT date, close, volume FROM technicals 
                WHERE symbol = ? AND date BETWEEN ? AND ?
                ORDER BY date
            """, (symbol, start_date, end_date)).fetchall()
        
        if not price_data:
            return
        
        # Convert to dict for easy access
        prices = {row['date']: row for row in price_data}
        dates = sorted(prices.keys())
        
        for setup_row in setups:
            setup_date = setup_row['setup_date']
            if setup_date not in prices:
                continue
            
            # Simulate entry
            entry_price = prices[setup_date]['close']
            setup = TradeSetup(
                symbol=setup_row['symbol'],
                company_name=setup_row['company_name'],
                setup_date=setup_row['setup_date'],
                entry_price=setup_row['entry_price'],
                stop_loss=setup_row['stop_loss'],
                target_1=setup_row['target_1'],
                target_2=setup_row['target_2'],
                target_3=setup_row['target_3'],
                risk_per_share=setup_row['risk_per_share'],
                reward_risk_ratio=setup_row['reward_risk_ratio'],
                position_size=setup_row['position_size'],
                capital_required=setup_row['capital_required'],
                expected_return_pct=setup_row['expected_return_pct'],
                max_hold_days=setup_row['max_hold_days'],
                setup_type=setup_row['setup_type'],
                conviction=setup_row['conviction'],
                fundamental_score=setup_row['fundamental_score'],
                technical_score=setup_row['technical_score'],
                catalyst=setup_row['catalyst'],
                notes=setup_row['notes']
            )
            setup.setup_id = setup_row['setup_id']
            
            # Check if we have capital
            if self.capital < setup.capital_required:
                continue
            
            # Create trade
            trade = BacktestTrade(
                trade_id=f"BT_{setup.symbol}_{setup_date.replace('-', '')}_{random.randint(1000,9999)}",
                symbol=setup.symbol,
                setup=setup,
                entry_date=setup_date,
                entry_price=entry_price
            )
            
            self.capital -= setup.capital_required
            self.open_positions[trade.trade_id] = trade
            
            # Simulate daily price movement
            entry_idx = dates.index(setup_date) if setup_date in dates else -1
            if entry_idx == -1:
                continue
            
            max_fav = 0
            max_adv = 0
            
            for i in range(entry_idx + 1, min(entry_idx + setup.max_hold_days + 1, len(dates))):
                date = dates[i]
                day_high = prices[date]['close'] * 1.02  # Approximate
                day_low = prices[date]['close'] * 0.98
                day_close = prices[date]['close']
                
                # Track max favorable/adverse
                fav = (day_high - entry_price) / entry_price * 100
                adv = (entry_price - day_low) / entry_price * 100
                max_fav = max(max_fav, fav)
                max_adv = max(max_adv, adv)
                
                # Check exit conditions
                exit_price = 0
                exit_reason = ""
                
                if day_low <= setup.stop_loss:
                    exit_price = setup.stop_loss
                    exit_reason = "STOP_LOSS"
                elif day_high >= setup.target_3:
                    exit_price = setup.target_3
                    exit_reason = "TARGET_3"
                elif day_high >= setup.target_2:
                    exit_price = setup.target_2
                    exit_reason = "TARGET_2"
                elif day_high >= setup.target_1:
                    exit_price = setup.target_1
                    exit_reason = "TARGET_1"
                elif i == entry_idx + setup.max_hold_days:
                    exit_price = day_close
                    exit_reason = "TIME_EXIT"
                
                if exit_reason:
                    hold_days = i - entry_idx
                    pnl_per_share = exit_price - entry_price
                    pnl_pct = pnl_per_share / entry_price * 100
                    pnl_inr = pnl_per_share * setup.position_size
                    fees = (entry_price + exit_price) * setup.position_size * 0.001  # 0.1% brokerage+STT
                    net_pnl = pnl_inr - fees
                    
                    trade.exit_date = date
                    trade.exit_price = exit_price
                    trade.exit_reason = exit_reason
                    trade.hold_days = hold_days
                    trade.pnl_per_share = pnl_per_share
                    trade.pnl_pct = pnl_pct
                    trade.pnl_inr = pnl_inr
                    trade.fees_inr = fees
                    trade.net_pnl_inr = net_pnl
                    trade.max_favorable_pct = max_fav
                    trade.max_adverse_pct = max_adv
                    
                    self.closed_trades.append(trade)
                    self.capital += setup.capital_required + net_pnl
                    del self.open_positions[trade.trade_id]
                    
                    # Log to database
                    self.db.insert_backtest_trade(trade)
                    break
    
    def _close_all_positions(self, end_date: str):
        """Force close all open positions at end of backtest"""
        for trade_id, trade in list(self.open_positions.items()):
            with self.db.get_connection() as conn:
                row = conn.execute(
                    "SELECT close FROM technicals WHERE symbol = ? AND date = ?",
                    (trade.symbol, end_date)).fetchone()
            
            if row:
                exit_price = row['close']
            else:
                exit_price = trade.entry_price
            
            pnl_per_share = exit_price - trade.entry_price
            pnl_pct = pnl_per_share / trade.entry_price * 100
            pnl_inr = pnl_per_share * trade.setup.position_size
            fees = (trade.entry_price + exit_price) * trade.setup.position_size * 0.001
            net_pnl = pnl_inr - fees
            
            trade.exit_date = end_date
            trade.exit_price = exit_price
            trade.exit_reason = "FORCE_CLOSE"
            trade.hold_days = 0
            trade.pnl_per_share = pnl_per_share
            trade.pnl_pct = pnl_pct
            trade.pnl_inr = pnl_inr
            trade.fees_inr = fees
            trade.net_pnl_inr = net_pnl
            
            self.closed_trades.append(trade)
            self.capital += trade.setup.capital_required + net_pnl
            self.db.insert_backtest_trade(trade)
        
        self.open_positions.clear()
    
    def _generate_report(self) -> dict:
        total = len(self.closed_trades)
        if total == 0:
            return {"error": "No trades executed"}
        
        wins = sum(1 for t in self.closed_trades if t.net_pnl_inr > 0)
        total_pnl = sum(t.net_pnl_inr for t in self.closed_trades)
        total_fees = sum(t.fees_inr for t in self.closed_trades)
        avg_hold = sum(t.hold_days for t in self.closed_trades) / total
        
        # By exit reason
        exit_stats = {}
        for t in self.closed_trades:
            if t.exit_reason not in exit_stats:
                exit_stats[t.exit_reason] = {"count": 0, "wins": 0, "total_pnl": 0}
            exit_stats[t.exit_reason]["count"] += 1
            if t.net_pnl_inr > 0:
                exit_stats[t.exit_reason]["wins"] += 1
            exit_stats[t.exit_reason]["total_pnl"] += t.net_pnl_inr
        
        return {
            "total_trades": total,
            "wins": wins,
            "losses": total - wins,
            "win_rate": wins / total * 100,
            "total_pnl": total_pnl,
            "total_fees": total_fees,
            "net_pnl": total_pnl,
            "return_pct": total_pnl / self.initial_capital * 100,
            "avg_hold_days": avg_hold,
            "final_capital": self.capital,
            "exit_reasons": exit_stats,
            "monthly_estimate": total_pnl / 30 * 30 if total > 0 else 0  # Approximate
        }


# =====================================================================
# Main Pipeline
# =====================================================================

def run_full_pipeline():
    """Run complete research -> setup -> backtest pipeline"""
    
    print("=" * 60)
    print("EQUITY RESEARCH & BACKTEST PIPELINE")
    print("Target: ₹2,000 capital → ₹50-100/month profit")
    print("=" * 60)
    
    # Initialize database
    db = EquityResearchDB()
    
    # Step 1: Load company profiles
    print("\n📊 Step 1: Loading company profiles...")
    for comp_data in SAMPLE_COMPANIES:
        company = CompanyProfile(**comp_data, last_updated=datetime.now().strftime("%Y-%m-%d"))
        company = calculate_fundamental_scores(company)
        db.upsert_company(company)
        print(f"  {company.symbol}: Composite={company.composite_score:.1f} "
              f"(G:{company.growth_score:.0f} V:{company.value_score:.0f} Q:{company.quality_score:.0f})")
    
    # Step 2: Generate technical snapshots (simulate 30 days)
    print("\n📈 Step 2: Generating technical snapshots (30 days)...")
    base_date = datetime.now() - timedelta(days=30)
    for comp_data in SAMPLE_COMPANIES:
        symbol = comp_data['symbol']
        base_price = comp_data['book_value'] * random.uniform(0.8, 1.5)
        for day in range(30):
            date = (base_date + timedelta(days=day)).strftime("%Y-%m-%d")
            tech = generate_technical_snapshot(symbol, base_price, date)
            db.insert_technical(tech)
    print(f"  Generated technicals for {len(SAMPLE_COMPANIES)} symbols x 30 days")
    
    # Step 3: Generate trade setups
    print("\n🎯 Step 3: Generating trade setups...")
    for comp_data in SAMPLE_COMPANIES:
        symbol = comp_data['symbol']
        company = CompanyProfile(**comp_data, last_updated=datetime.now().strftime("%Y-%m-%d"))
        company = calculate_fundamental_scores(company)
        
        # Get recent technical
        for day in range(25, 30):  # Last 5 days for setups
            date = (base_date + timedelta(days=day)).strftime("%Y-%m-%d")
            with db.get_connection() as conn:
                tech_row = conn.execute(
                    "SELECT * FROM technicals WHERE symbol = ? AND date = ?",
                    (symbol, date)).fetchone()
            
            if tech_row:
                # Exclude 'id' column from TechnicalSnapshot
                tech_data = {k: v for k, v in dict(tech_row).items() if k != 'id'}
                tech = TechnicalSnapshot(**tech_data)
                # Only generate if technical score is decent
                if tech.rsi_14 > 35 and tech.rsi_14 < 75:
                    setup = generate_trade_setup(company, tech)
                    setup_id = db.insert_trade_setup(setup)
                    print(f"  {setup.symbol} ({date}): {setup.setup_type} @ ₹{setup.entry_price:.2f} "
                          f"SL:₹{setup.stop_loss:.2f} T1:₹{setup.target_1:.2f} "
                          f"Size:{setup.position_size} Cap:₹{setup.capital_required:.0f} "
                          f"Conv:{setup.conviction}")
    
    # Step 4: Run backtest
    print("\n🔄 Step 4: Running backtest...")
    engine = EquityBacktestEngine(db, initial_capital=2000)
    start_date = (base_date + timedelta(days=25)).strftime("%Y-%m-%d")
    end_date = (base_date + timedelta(days=29)).strftime("%Y-%m-%d")
    
    results = engine.run_backtest(start_date, end_date)
    
    # Step 5: Print results
    print("\n" + "=" * 60)
    print("BACKTEST RESULTS")
    print("=" * 60)
    if "error" not in results:
        print(f"Total Trades:     {results['total_trades']}")
        print(f"Win Rate:         {results['win_rate']:.1f}%")
        print(f"Total PnL:        ₹{results['total_pnl']:.2f}")
        print(f"Total Fees:       ₹{results['total_fees']:.2f}")
        print(f"Net PnL:          ₹{results['net_pnl']:.2f}")
        print(f"Return:           {results['return_pct']:.2f}%")
        print(f"Final Capital:    ₹{results['final_capital']:.2f}")
        print(f"Avg Hold:         {results['avg_hold_days']:.1f} days")
        print(f"Monthly Estimate: ₹{results['monthly_estimate']:.2f}")
        
        print("\nExit Reasons:")
        for reason, stats in results['exit_reasons'].items():
            wr = stats['wins'] / stats['count'] * 100 if stats['count'] > 0 else 0
            print(f"  {reason:12s}: {stats['count']:2d} trades, WR: {wr:5.1f}%, PnL: ₹{stats['total_pnl']:.2f}")
        
        # Target assessment
        monthly_target_min = 50
        monthly_target_max = 100
        achieved = results['monthly_estimate']
        print(f"\n🎯 TARGET CHECK: ₹{monthly_target_min}-{monthly_target_max}/month")
        print(f"   Achieved: ₹{achieved:.2f}/month")
        if achieved >= monthly_target_min:
            print(f"   ✅ TARGET MET!")
        else:
            print(f"   ❌ Below target (need ₹{monthly_target_min - achieved:.2f} more)")
    else:
        print(results['error'])
    
    # Step 6: Show top candidates
    print("\n🏆 TOP CANDIDATES (by composite score):")
    candidates = db.get_watchlist_candidates(50)
    for c in candidates[:10]:
        print(f"  {c.symbol:12s} | {c.name:25s} | Score: {c.composite_score:5.1f} | "
              f"G:{c.growth_score:4.0f} V:{c.value_score:4.0f} Q:{c.quality_score:4.0f} | "
              f"PE:{c.pe_ratio:5.1f} ROE:{c.roe_pct:5.1f}%")
    
    print("\n✅ Pipeline complete!")
    return db, engine, results


if __name__ == "__main__":
    run_full_pipeline()