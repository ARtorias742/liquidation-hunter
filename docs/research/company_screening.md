# 30-Day Explosion Screening - Company Research Framework

## Overview

Systematic framework for identifying stocks/companies with high probability of significant price movement (>20-50%) within 30 days. Combines fundamental catalysts, technical setups, and market microstructure signals.

## Screening Philosophy

> **"Catalyst + Setup + Flow = Explosion"**
> 
> 1. **Catalyst** - Fundamental reason for move (earnings, news, sector rotation)
> 2. **Setup** - Technical pattern ready to break (compression, accumulation)
> 3. **Flow** - Institutional/smart money accumulating (volume, OFI, options)

---

## Phase 1: Fundamental Catalyst Screening

### Earnings Momentum
```python
# Screen for earnings acceleration
earnings_criteria = {
    "eps_surprise_pct": "> 10%",           # Last quarter surprise
    "eps_growth_yoy": "> 25%",             # Year-over-year growth
    "eps_growth_qoq": "> 15%",             # Sequential growth
    "revenue_surprise_pct": "> 5%",        # Revenue beat
    "guidance_raised": True,               # Forward guidance raised
    "estimate_revisions_3m": "> 10%",      # Analyst upgrades
}
```

### Sector Rotation Signals
```python
# Identify sectors gaining institutional favor
sector_signals = {
    "relative_strength_vs_nifty": "> 5% (1m)",  # Sector outperforming
    "fii_net_buying_1m": "> 500 Cr",            # FII inflows
    "dii_net_buying_1m": "> 200 Cr",            # DII inflows
    "sector_pe_vs_historical": "< 80th percentile",  # Not overvalued
    "government_policy_tailwind": True,          # PLI, subsidies, etc.
}
```

### Corporate Action Catalysts
| Catalyst | Typical Move | Lead Time | Screening |
|----------|--------------|-----------|-----------|
| **Stock Split** | +10-30% | 2-4 weeks | Ratio > 1:5 |
| **Bonus Issue** | +15-40% | 1-3 weeks | Ratio > 1:2 |
| **Buyback** | +10-25% | Announcement | > 5% of mcap |
| **Demerger/Spinoff** | +20-50% | 1-2 months | Clear value unlock |
| **M&A / Acquisition** | +15-40% | Rumor to close | Strategic fit |
| **Fund Raise (QIP/Preferential)** | -5% to +20% | Announcement | Premium to CMP |

---

## Phase 2: Technical Setup Screening

### Price Compression Patterns
```python
# Volatility contraction = coiled spring
compression_criteria = {
    "atr_20d_vs_50d": "< 0.6",              # ATR contracting
    "bb_width_20d": "< 0.05",               # Bollinger Band width < 5%
    "price_range_20d": "< 15%",             # 20-day range < 15%
    "volume_dry_up": "volume_5d < 0.5 * volume_20d",  # Volume drying up
    "higher_lows": True,                    # Support holding
    "lower_highs": False,                   # No lower highs (bullish)
}
```

### Accumulation Patterns
```python
# Smart money accumulating quietly
accumulation_signals = {
    "obv_trend": "rising",                  # On-Balance Volume up
    "cmf_20d": "> 0.1",                     # Chaikin Money Flow positive
    "volume_on_up_days": "> volume_on_down_days * 1.5",
    "institutional_ownership_change": "> 2% (quarterly)",
    "promoter_holding": "stable or increasing",
    "pledge_percentage": "< 20%",           # Low promoter pledge
}
```

### Breakout Readiness
```python
# Ready to break key resistance
breakout_criteria = {
    "near_52w_high": "within 5%",           # Near highs
    "resistance_tested_3plus": True,        # Tested resistance 3+ times
    "volume_on_breakout": "> 2x avg_20d",   # Volume surge ready
    "rsi_14": "50-65",                      # Not overbought
    "macd_histogram": "turning positive",   # Momentum shifting
    "above_20_50_200_ma": True,             # All MAs aligned
}
```

---

## Phase 3: Market Microstructure Flow

### Options Flow (Smart Money)
```python
# Unusual options activity = informed positioning
options_signals = {
    "call_oi_change_5d": "> 50%",           # Call OI surging
    "put_call_ratio": "< 0.7",              # Bullish skew
    "iv_rank": "< 30",                      # Low IV (cheap options)
    "large_call_sweeps": "> 5 in 5d",       # Aggressive call buying
    "max_pain_vs_spot": "spot < max_pain",  # Magnet toward max pain
    "gamma_exposure": "positive",           # Dealers long gamma
}
```

### Order Flow (Intraday)
```python
# Real-time accumulation detection
order_flow_signals = {
    "vwap_reclaim": "price > vwap after below",  # Reclaiming VWAP
    "ofi_persistent": "> 0.2 for 3+ days",       # Sustained bid pressure
    "large_buy_prints": "> 3x avg in 30min",     # Block trades
    "dark_pool_index": "> 60%",                  # Dark pool buying
    "short_interest_change": "decreasing",       # Short covering
}
```

---

## Combined Scoring Model

```python
def calculate_explosion_score(fundamental, technical, flow):
    """
    Composite score 0-100
    > 70: High probability
    50-70: Medium probability  
    < 50: Low probability
    """
    weights = {
        "fundamental": 0.40,   # Catalyst strength
        "technical": 0.35,     # Setup quality
        "flow": 0.25,          # Smart money confirmation
    }
    
    score = (
        weights["fundamental"] * fundamental.score +
        weights["technical"] * technical.score +
        weights["flow"] * flow.score
    )
    
    # Bonus multipliers
    if fundamental.has_hard_catalyst: score *= 1.2
    if technical.pattern == "cup_and_handle": score *= 1.15
    if flow.options_sweeps > 10: score *= 1.1
    
    return min(score, 100)
```

---

## Sector-Specific Screens (Indian Market)

### Banking/Financial Services
```python
bank_specific = {
    "npa_ratio": "< 3% and declining",
    "pci_ratio": "> 70%",                    # Provision coverage
    "nim": "> 3.5%",                         # Net interest margin
    "loan_growth": "> 15% YoY",
    "casa_ratio": "> 40%",                   # Low-cost deposits
    "roa": "> 1%", "roe": "> 15%",
}
```

### IT Services
```python
it_specific = {
    "tcv_book_to_bill": "> 1.2",             # Total contract value
    "deal_win_rate": "> 40%",
    "attrition": "< 18%",
    "digital_revenue_pct": "> 50%",
    "client_concentration": "< 20% top 5",
    "guidance_raised": True,
}
```

### Manufacturing/Industrial
```python
mfg_specific = {
    "order_book_growth": "> 30% YoY",
    "capex_cycle": "expansion phase",
    "govt_capex_allocation": "increasing",
    "raw_material_cost": "stable/declining",
    "capacity_utilization": "> 80%",
    "export_revenue_growth": "> 20%",
}
```

### Consumer/Retail
```python
consumer_specific = {
    "same_store_sales_growth": "> 10%",
    "footfall_growth": "> 15%",
    "new_store_additions": "> 20% YoY",
    "gross_margin": "stable/expanding",
    "inventory_days": "< 60 and declining",
    "online_revenue_mix": "> 15%",
}
```

---

## Watchlist Management

### Tier 1: High Conviction (Score > 75)
- **Position Size**: 5-8% per name
- **Max Positions**: 3-4
- **Review**: Daily
- **Stop Loss**: 8-10% from entry

### Tier 2: Medium Conviction (Score 60-75)
- **Position Size**: 3-5% per name
- **Max Positions**: 5-6
- **Review**: Every 2 days
- **Stop Loss**: 10-12%

### Tier 3: Speculative (Score 50-60)
- **Position Size**: 1-2% per name
- **Max Positions**: 8-10
- **Review**: Weekly
- **Stop Loss**: 15%

---

## Daily Screening Routine

### Pre-Market (8:30-9:15 AM)
1. Run fundamental screen (updated earnings/estimates)
2. Check technical setups (compression, near resistance)
3. Review options flow (previous day OI changes)
4. Check news/catalysts (results, announcements, sector news)

### Market Hours (9:15 AM - 3:30 PM)
1. Monitor Tier 1 for volume/price action
2. Track OFI/VWAP for accumulation signs
3. Watch for breakout triggers (volume surge > 2x)
4. Note unusual options activity (real-time)

### Post-Market (3:30-5:00 PM)
1. Update scores based on day's action
2. Adjust position sizes
3. Plan next day's watchlist
4. Journal key observations

---

## Risk Management

### Portfolio-Level
```python
portfolio_rules = {
    "max_sector_exposure": "25%",
    "max_single_stock": "8%",
    "max_correlated_positions": "15% (same theme)",
    "cash_minimum": "10-20%",
    "daily_loss_limit": "2% of portfolio",
    "monthly_loss_limit": "6% of portfolio",
}
```

### Position-Level
```python
position_rules = {
    "entry": "breakout + volume OR pullback to support + OFI",
    "initial_stop": "below breakout level / recent swing low",
    "trailing_stop": "20-day MA or 2x ATR",
    "profit_target_1": "30% (sell 30%)",
    "profit_target_2": "50% (sell 30%)",
    "profit_target_3": "100% (sell 40%)",
    "time_stop": "30 days (if not moved, review)",
}
```

---

## Performance Tracking

### Metrics to Monitor
| Metric | Target | Review Frequency |
|--------|--------|------------------|
| **Hit Rate** | > 55% | Monthly |
| **Avg Winner / Avg Loser** | > 2:1 | Monthly |
| **Expectancy** | > 0.5R | Monthly |
| **Max Drawdown** | < 15% | Weekly |
| **Sharpe Ratio** | > 1.5 | Quarterly |
| **Win Rate by Tier** | T1: 65%, T2: 55%, T3: 45% | Monthly |

### Attribution Analysis
```python
def analyze_performance(trades):
    return {
        "by_catalyst": group_by(trades, "catalyst_type"),
        "by_sector": group_by(trades, "sector"),
        "by_setup": group_by(trades, "technical_pattern"),
        "by_holding_period": group_by(trades, "days_held"),
        "by_market_regime": group_by(trades, "nifty_trend"),
    }
```

---

## Tools & Data Sources

| Data Need | Source | Cost |
|-----------|--------|------|
| **Fundamentals** | Screener.in, Tijori, ValueResearch | Free - ₹2k/mo |
| **Technical Charts** | TradingView, Chartink, Investing.com | Free - ₹1.5k/mo |
| **Options Flow** | Sensibull, Opstra, NSE India | ₹2-5k/mo |
| **Institutional Data** | Prime Database, BSE/NSE bulk deals | Free |
| **News/Events** | Moneycontrol, ET Markets, Twitter | Free |
| **FII/DII Flows** | NSDL, CDSL, SEBI reports | Free |

---

## Automation Roadmap

1. **Phase 1** (Manual): Daily spreadsheet screening
2. **Phase 2** (Semi-auto): Python scripts for fundamental/technical screens
3. **Phase 3** (Full auto): Real-time alerts via Telegram/Email
4. **Phase 4** (ML-enhanced): ML model for score calibration

---

## Sample Watchlist Template

| Symbol | Score | Tier | Catalyst | Setup | Entry Zone | Stop | Target | Status |
|--------|-------|------|----------|-------|------------|------|--------|--------|
| RELIANCE | 82 | T1 | Demerger + O2C growth | Cup & Handle | 2850-2900 | 2700 | 3300 | Watching |
| TATAELXSI | 78 | T1 | ER&D deal wins | Flag breakout | 7200-7300 | 6800 | 8500 | Partial |
| ... | | | | | | | | |

---

## Notes for Liquidation Hunter Integration

The Hawkes+OFI system can be adapted for equities:
- **Hawkes**: Large block trades / delivery volume spikes
- **OFI**: Level 2 order book pressure (NSE depth)
- **Catalyst**: Earnings dates, corporate actions as regime markers

This creates a unified framework for both crypto (24/7) and equities (market hours).