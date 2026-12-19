# Small-Cap Discovery Process - Investment Framework

## Overview

Systematic process for identifying small-cap companies (₹500-5000 Cr market cap) with potential for 3-10x returns over 1-3 years. Focus on quality, growth, and undervaluation.

---

## Investment Philosophy

> **"Buy wonderful companies at fair prices, not fair companies at wonderful prices."**

But for small-caps: **"Buy wonderful SMALL companies at reasonable prices before institutions discover them."**

### Small-Cap Advantages
| Advantage | Explanation |
|-----------|-------------|
| **Institutional Neglect** | Below ₹1000 Cr = limited analyst coverage |
| **Growth Potential** | Small base = easier to double/triple revenue |
| **M&A Targets** | Larger peers acquire for technology/market |
| **Promoter Alignment** | High promoter holding = skin in the game |
| **Multibagger History** | Most 10-baggers start as small-caps |

### Small-Cap Risks
| Risk | Mitigation |
|------|------------|
| **Liquidity** | Limit position size, use limit orders |
| **Fraud/Governance** | Deep forensic accounting, promoter background |
| **Business Risk** | Diversify (8-12 positions), avoid single-product |
| **Market Cap Risk** | Only invest what you can afford to lose |
| **Exit Risk** | Have clear sell rules, monitor volume |

---

## Discovery Funnel

### Stage 1: Quantitative Screen (5000 → 100)
```python
def stage1_quant_screen():
    """
    Broad universe → manageable list
    """
    criteria = {
        # Size
        "market_cap": "500-5000 Cr",
        
        # Growth (3-year CAGR)
        "revenue_cagr_3y": "> 15%",
        "pat_cagr_3y": "> 20%",
        "eps_cagr_3y": "> 20%",
        
        # Profitability
        "roe_3y_avg": "> 15%",
        "roce_3y_avg": "> 18%",
        "opm_3y_avg": "> 12%",
        "npm_3y_avg": "> 8%",
        
        # Balance Sheet
        "debt_to_equity": "< 0.5",
        "interest_coverage": "> 5",
        "current_ratio": "> 1.2",
        
        # Cash Flow
        "ocf_positive_3y": True,
        "fcf_positive_2y": True,
        
        # Valuation (not too expensive)
        "pe_ttm": "< 30",
        "peg": "< 1.5",
        "price_to_fcf": "< 25",
        
        # Quality
        "promoter_holding": "> 40%",
        "pledged_pct": "< 10%",
        "fii_holding": "< 15%",  # Not yet discovered
        "dii_holding": "< 10%",
    }
    return apply_filters(criteria)
```

### Stage 2: Forensic Accounting (100 → 30)
```python
def stage2_forensic_check(company):
    """
    Red flag detection
    """
    red_flags = {
        # Revenue Quality
        "receivables_growth_gt_revenue": "Aggressive accounting",
        "cash_conversion_ratio": "< 0.8 (3y avg)",  # OCF/PAT
        "related_party_revenue": "> 20% of revenue",
        
        # Expense Manipulation
        "capex_vs_depn": "Capex < Depn for 3+ years",  # Under-investing
        "other_income_spike": "> 30% of PBT",  # Non-core income
        
        # Balance Sheet Tricks
        "advances_to_related": "> 10% of assets",
        "contingent_liabilities": "Large, undisclosed",
        "auditor_qualifications": "Any in last 3 years",
        "auditor_changes": "Frequent (red flag)",
        
        # Promoter Behavior
        "pledge_increase": "Last 4 quarters",
        "promoter_selling": "Open market sales",
        "warrant_conversion": "At deep discount",
        
        # Governance
        "independent_directors": "< 50% board",
        "related_party_transactions": "Complex, opaque",
        "family_dominated_board": "No independent voice",
    }
    return check_red_flags(company, red_flags)
```

### Stage 3: Business Quality Deep Dive (30 → 10)
```python
def stage3_business_analysis(company):
    """
    Moat, management, runway assessment
    """
    framework = {
        # MOAT (pick 1-2 primary)
        "moat_type": [
            "Switching Costs",      # ERP, specialized software
            "Network Effects",      # Platform, marketplace
            "Intangible Assets",    # Brand, patents, licenses
            "Cost Advantage",       # Scale, process, location
            "Efficient Scale",      # Niche market, natural monopoly
        ],
        
        # MANAGEMENT
        "capital_allocation": "Track record (ROIC > WACC)",
        "skin_in_game": "Promoter holding + buybacks",
        "transparency": "Clear communication, realistic guidance",
        "succession": "Plan in place (if promoter-led)",
        
        # RUNWAY
        "tam": "Total Addressable Market (₹Cr)",
        "market_share": "Current + achievable",
        "growth_drivers": "3-5 specific, quantifiable",
        "capex_plan": "Funded, ROIC-accretive",
        "regulatory_tailwind": "PLI, policy support, deregulation",
        
        # FINANCIAL TRAJECTORY
        "revenue_visibility": "Order book, contracts, recurring",
        "margin_expansion": "Operating leverage path",
        "fcf_conversion": "Target > 80% of PAT",
        "debt_reduction": "Path to net cash",
    }
    return score_business(company, framework)
```

### Stage 4: Valuation & Entry (10 → 3-5)
```python
def stage4_valuation_entry(company):
    """
    Multiple valuation methods, margin of safety
    """
    methods = {
        # DCF (conservative)
        "dcf": {
            "growth_5y": "Conservative (75% of historical)",
            "growth_terminal": "GDP + inflation (6-7%)",
            "wacc": "Cost of equity (small-cap premium)",
            "margin_of_safety": "30-40% below DCF",
        },
        
        # Relative (peer comparison)
        "relative": {
            "peers": "5-10 listed peers + global comps",
            "metrics": "PE, PEG, EV/EBITDA, P/FCF",
            "premium_discount": "Justify vs peers",
        },
        
        # Sum of Parts (if conglomerate)
        "sotp": {
            "segments": "Value each business separately",
            "holdco_discount": "15-25%",
        },
        
        # Acquisition Valuation
        "m_a": {
            "strategic_value": "What would competitor pay?",
            "precedent_transactions": "Recent deals in sector",
        },
    }
    
    # Entry rules
    entry_rules = {
        "initial_position": "30% of target at limit price",
        "add_on_dip": "Next 30% at 10-15% lower",
        "final": "Last 40% at 20% lower or breakout",
        "max_position": "5-8% of portfolio",
        "stop_loss": "20-25% from avg entry (thesis break)",
    }
    
    return valuation_range(company, methods), entry_rules
```

---

## Sector-Specific Small-Cap Hunting

### 1. Specialty Chemicals
```python
chemical_criteria = {
    "product_niche": "Non-commodity, custom synthesis",
    "client_stickiness": "Qualification barrier > 2 years",
    "r&d_pct": "> 3% of revenue",
    "patent_pipeline": "Active, granted",
    "china_plus_one": "Beneficiary",
    "capacity_util": "> 80% (expansion ready)",
}
```

### 2. Niche Manufacturing (Auto/Defense/Electronics)
```python
mfg_criteria = {
    "import_substitution": "Clear policy support",
    "client_list": "OEMs, Tier-1, Defense PSUs",
    "order_book": "> 2x revenue",
    "technical_collab": "Foreign JV/tech transfer",
    "pl_eligibility": "Qualified for PLI scheme",
    "working_capital": "Efficient (low inventory days)",
}
```

### 3. Software/SaaS (Indian B2B)
```python
saas_criteria = {
    "arr_growth": "> 50% YoY",
    "net_revenue_retention": "> 110%",
    "cac_payback": "< 12 months",
    "ltv_cac": "> 3x",
    "gross_margin": "> 75%",
    "founder_technical": "Product-led, not services",
}
```

### 4. Consumer Brands (New Age)
```python
consumer_criteria = {
    "omnichannel": "Online + offline + quick commerce",
    "repeat_rate": "> 40% within 6 months",
    "gross_margin": "> 55%",
    "marketing_efficiency": "CAC < 3 months revenue",
    "distribution_moat": "Exclusive/controlled",
    "scalability": "Contract manufacturing ready",
}
```

---

## Portfolio Construction

### Position Sizing Framework
```python
PORTFOLIO_RULES = {
    "total_smallcap_allocation": "20-30% of equity portfolio",
    "max_single_position": "8% (high conviction), 5% (normal)",
    "max_sector": "25%",
    "number_of_positions": "8-12 (diversified)",
    "cash_reserve": "10-15% for opportunities",
    
    # Conviction tiers
    "tier_1": {  # 3-4 names, 7-8% each
        "criteria": "All stages passed, clear moat, visible runway",
        "holding_period": "3-5 years",
    },
    "tier_2": {  # 4-5 names, 4-5% each
        "criteria": "Strong but 1-2 concerns, earlier stage",
        "holding_period": "2-3 years",
    },
    "tier_3": {  # 2-3 names, 2-3% each
        "criteria": "Speculative, binary outcomes, high optionality",
        "holding_period": "1-2 years or exit on thesis change",
    },
}
```

### Rebalancing Rules
```python
def rebalance_rules(portfolio):
    """
    Quarterly review
    """
    actions = []
    
    for position in portfolio:
        # Winner trimming
        if position.return_pct > 100 and position.weight > 8:
            actions.append({"action": "TRIM", "pct": 25, "reason": "Risk management"})
        
        # Loser review
        if position.return_pct < -25:
            if thesis_still_valid(position):
                actions.append({"action": "HOLD", "reason": "Thesis intact"})
            else:
                actions.append({"action": "EXIT", "reason": "Thesis broken"})
        
        # Thesis change
        if fundamental_deteriorated(position):
            actions.append({"action": "REDUCE_50", "reason": "Fundamentals weakening"})
    
    # Sector rebalancing
    for sector, weight in sector_weights(portfolio).items():
        if weight > 25:
            actions.append({"action": "REBALANCE_SECTOR", "sector": sector})
    
    return actions
```

---

## Monitoring Framework

### Quarterly Checklist
| Item | Source | Red Flag If |
|------|--------|-------------|
| **Results** | BSE/NSE | Revenue/PAT miss > 10%, margin compression |
| **Concall** | Transcript | Guidance cut, vague answers, capex delay |
| **Shareholding** | BSE | Promoter pledge ↑, FII/DII selling |
| **Announcements** | BSE | Related party, auditor change, investigation |
| **Industry Data** | SIAM, CMIE, Ministry | Demand slowdown, price cuts |
| **Competitor Moves** | Results | Market share loss, pricing pressure |

### Annual Deep Dive
```python
def annual_review(company):
    """
    Full re-underwriting
    """
    return {
        "moat_intact": reassess_moat(company),
        "management_execution": score_execution(company),
        "financial_trajectory": project_financials(company, years=3),
        "valuation_attractiveness": current_vs_intrinsic(company),
        "portfolio_fit": still_deserves_allocation(company),
        "new_risks": identify_emerging_risks(company),
    }
```

---

## Exit Discipline

### Sell Rules (Hard)
```python
HARD_SELL_RULES = {
    "thesis_broken": "Core assumption invalidated (e.g., lost key client, regulation change)",
    "fraud_suspected": "Forensic red flag confirmed",
    "promoter_pledge": "> 30% or rapid increase",
    "auditor_resigns": "Without clean successor",
    "sebi_investigation": "Formal probe announced",
    "debt_default": "Any payment missed",
}
```

### Sell Rules (Soft - Trim/Reduce)
```python
SOFT_SELL_RULES = {
    "valuation_extreme": "PE > 2x historical peak, PEG > 2",
    "better_opportunity": "New idea with superior risk/reward",
    "sector_rotation": "Structural shift against sector",
    "position_too_large": "> 10% of portfolio",
    "liquidity_improved": "Can exit without impact, rebalance",
    "time_stop": "3-5 years, thesis played out, no new catalyst",
}
```

---

## Tools & Resources

| Need | Tool/Source | Cost |
|------|-------------|------|
| **Screening** | Screener.in, Tijori, Trendlyne | Free - ₹2k/mo |
| **Financials** | Annual reports, Screener, Tijori | Free |
| **Concall Transcripts** | Transcripts.in, ValueResearch | ₹1-2k/mo |
| **Shareholding** | BSE/NSE, Prime Database | Free |
| **Industry Data** | CMIE, SIAM, Ministry reports | Free - ₹5k/mo |
| **Valuation** | Custom Excel/Google Sheets | Free |
| **Portfolio Tracking** | Smallcase, Kuvera, custom | Free - ₹500/mo |

---

## Integration with Trading System

The Hawkes+OFI liquidation cascade system can provide **entry timing** for investment positions:

```python
def investment_entry_timing(symbol, investment_thesis):
    """
    Use cascade detection for better entry on investment ideas
    """
    # Wait for:
    # 1. Cascade in direction of thesis (accumulation)
    # 2. OFI confirming institutional buying
    # 3. Price near support/VWAP
    
    cascade = hawkes.get_tracker(symbol)
    ofi = ofi_calc.get_state(symbol)
    
    if cascade.get_cascade_direction() == "UP" and ofi.ofi_value > 0.2:
        return "ACCUMULATE_AGGRESSIVELY"
    elif cascade.get_cascade_ratio() < 1.5 and ofi.ofi_value > 0:
        return "ACCUMULATE_NORMAL"
    elif cascade.get_cascade_direction() == "DOWN":
        return "WAIT"  # Let distribution finish
    
    return "MONITOR"
```

---

## Case Study Template

```
COMPANY: [Name]
SECTOR: [Sector]
MARKET CAP: [₹Cr]
DISCOVERY DATE: [Date]

THESIS (3 bullets):
1. [Moat]
2. [Growth Driver]
3. [Valuation]

KEY METRICS:
- Revenue CAGR 3Y: [%]  PAT CAGR 3Y: [%]
- ROE/ROCE: [%/%]     Debt/Equity: [x]
- Promoter Holding: [%]  Pledged: [%]
- PE/PEG: [x/x]       Price/FCF: [x]

RISKS:
1. [Risk 1 - Mitigation]
2. [Risk 2 - Mitigation]

ENTRY PLAN:
- Target allocation: [%]
- Entry zones: [Price range]
- Stop loss: [Price/Thesis]

MONITORING:
- Quarterly: [Key metrics]
- Annual: [Deep dive items]

OUTCOME: [To be filled]
```

---

## References

1. **Greenblatt (2010)** - "The Little Book That Beats the Market"
2. **Lynch (1989)** - "One Up On Wall Street"
3. **Fisher (1958)** - "Common Stocks and Uncommon Profits"
4. **Indian Context**: 
   - **Basu (2021)** - "Small Cap Investing in India"
   - **Capitalmind Podcast** - Smallcap episodes
   - **ValuePickr Forum** - Community research