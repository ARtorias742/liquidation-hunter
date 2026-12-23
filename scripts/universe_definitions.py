#!/usr/bin/env python3
"""
Comprehensive Universe Definitions for All Markets

Covers:
- NSE/BSE Equities: Large/Mid/Small caps across sectors
- NSE/BSE Derivatives: Futures & Options
- MCX/NCDEX Commodities: All major contracts
- International Crypto: Binance, Bybit, OKX, Deribit, Delta
- International Equities: US, Global (via IBKR, etc.)
- Forex: Major pairs
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set
from enum import Enum
import json


class MarketCapCategory(Enum):
    LARGE_CAP = "large_cap"      # > ₹20,000 Cr
    MID_CAP = "mid_cap"          # ₹5,000 - ₹20,000 Cr
    SMALL_CAP = "small_cap"      # < ₹5,000 Cr
    MICRO_CAP = "micro_cap"      # < ₹500 Cr


class Sector(Enum):
    # Financial
    BANKING = "banking"
    NBFC = "nbfc"
    INSURANCE = "insurance"
    FINANCIAL_SERVICES = "financial_services"
    
    # Technology
    IT_SERVICES = "it_services"
    SOFTWARE_PRODUCTS = "software_products"
    
    # Consumer
    FMCG = "fmcg"
    CONSUMER_DURABLES = "consumer_durables"
    RETAIL = "retail"
    AUTOMOBILE = "automobile"
    AUTO_ANCILLARIES = "auto_ancillaries"
    
    # Industrial
    CEMENT = "cement"
    STEEL = "steel"
    METALS_MINING = "metals_mining"
    CHEMICALS = "chemicals"
    ENGINEERING = "engineering"
    CAPITAL_GOODS = "capital_goods"
    INFRASTRUCTURE = "infrastructure"
    CONSTRUCTION = "construction"
    
    # Energy
    OIL_GAS = "oil_gas"
    POWER = "power"
    RENEWABLE_ENERGY = "renewable_energy"
    
    # Healthcare
    PHARMACEUTICALS = "pharmaceuticals"
    HOSPITALS = "hospitals"
    DIAGNOSTICS = "diagnostics"
    
    # Telecom & Media
    TELECOM = "telecom"
    MEDIA_ENTERTAINMENT = "media_entertainment"
    
    # Real Estate
    REAL_ESTATE = "real_estate"
    
    # Others
    TEXTILES = "textiles"
    PACKAGING = "packaging"
    LOGISTICS = "logistics"
    HOSPITALITY = "hospitality"
    EDUCATION = "education"
    DEFENCE = "defence"
    RAILWAYS = "railways"
    AVIATION = "aviation"
    SHIPPING = "shipping"
    FERTILIZERS = "fertilizers"
    PESTICIDES = "pesticides"
    SUGAR = "sugar"
    PAPER = "paper"
    ALCOHOLIC_BEVERAGES = "alcoholic_beverages"
    TOBACCO = "tobacco"
    GAMING = "gaming"
    E_COMMERCE = "e_commerce"
    QUICK_COMMERCE = "quick_commerce"
    FINTECH = "fintech"
    ELECTRIC_VEHICLES = "electric_vehicles"
    GREEN_ENERGY = "green_energy"
    HYDROGEN = "hydrogen"
    SPACE_TECH = "space_tech"
    DRONES = "drones"
    SEMICONDUCTORS = "semiconductors"
    AI_ML = "ai_ml"
    CYBERSECURITY = "cybersecurity"
    DATA_CENTERS = "data_centers"
    CHIP_DESIGN = "chip_design"
    EV_COMPONENTS = "ev_components"
    BATTERY_TECH = "battery_tech"
    SOLAR = "solar"
    WIND = "wind"
    GREEN_HYDROGEN = "green_hydrogen"
    CARBON_CREDITS = "carbon_credits"
    WATER_TREATMENT = "water_treatment"
    WASTE_MANAGEMENT = "waste_management"
    RECYCLING = "recycling"
    CIRCULAR_ECONOMY = "circular_economy"


class Exchange(Enum):
    NSE = "NSE"
    BSE = "BSE"
    NFO = "NFO"  # NSE Futures & Options
    BFO = "BFO"  # BSE Futures & Options
    MCX = "MCX"
    NCDEX = "NCDEX"
    ICEX = "ICEX"  # Indian Commodity Exchange
    BINANCE = "BINANCE"
    BYBIT = "BYBIT"
    OKX = "OKX"
    DERIBIT = "DERIBIT"
    DELTA = "DELTA"
    KRAKEN = "KRAKEN"
    COINBASE = "COINBASE"
    KRAKEN_FUTURES = "KRAKEN_FUTURES"
    OKX_FUTURES = "OKX_FUTURES"
    BYBIT_FUTURES = "BYBIT_FUTURES"
    DYDX = "DYDX"
    GMX = "GMX"
    HYPERLIQUID = "HYPERLIQUID"
    AEVO = "AEVO"
    PARADIGM = "PARADIGM"
    CME = "CME"  # Chicago Mercantile Exchange
    CBOT = "CBOT"  # Chicago Board of Trade
    NYMEX = "NYMEX"  # New York Mercantile Exchange
    COMEX = "COMEX"  # Commodity Exchange
    LME = "LME"  # London Metal Exchange
    ICE = "ICE"  # Intercontinental Exchange
    EUREX = "EUREX"
    SGX = "SGX"  # Singapore Exchange
    HKEX = "HKEX"  # Hong Kong Exchange
    TSE = "TSE"  # Tokyo Stock Exchange
    SSE = "SSE"  # Shanghai Stock Exchange
    SZSE = "SZSE"  # Shenzhen Stock Exchange


# =====================================================================
# Indian Equity Universe - Comprehensive
# =====================================================================

INDIAN_EQUITY_UNIVERSE = {
    # LARGE CAP (> ₹20,000 Cr)
    "large_cap": {
        "BANKING": [
            {"symbol": "HDFCBANK", "name": "HDFC Bank", "market_cap_cr": 1100000, "sector": "BANKING"},
            {"symbol": "ICICIBANK", "name": "ICICI Bank", "market_cap_cr": 650000, "sector": "BANKING"},
            {"symbol": "KOTAKBANK", "name": "Kotak Mahindra Bank", "market_cap_cr": 350000, "sector": "BANKING"},
            {"symbol": "AXISBANK", "name": "Axis Bank", "market_cap_cr": 280000, "sector": "BANKING"},
            {"symbol": "SBIN", "name": "State Bank of India", "market_cap_cr": 500000, "sector": "BANKING"},
            {"symbol": "INDUSINDBK", "name": "IndusInd Bank", "market_cap_cr": 100000, "sector": "BANKING"},
            {"symbol": "FEDERALBNK", "name": "Federal Bank", "market_cap_cr": 35000, "sector": "BANKING"},
            {"symbol": "BANKBARODA", "name": "Bank of Baroda", "market_cap_cr": 80000, "sector": "BANKING"},
            {"symbol": "PNB", "name": "Punjab National Bank", "market_cap_cr": 60000, "sector": "BANKING"},
            {"symbol": "CANBK", "name": "Canara Bank", "market_cap_cr": 55000, "sector": "BANKING"},
            {"symbol": "UNIONBANK", "name": "Union Bank of India", "market_cap_cr": 45000, "sector": "BANKING"},
            {"symbol": "IDFCFIRSTB", "name": "IDFC First Bank", "market_cap_cr": 40000, "sector": "BANKING"},
            {"symbol": "RBLBANK", "name": "RBL Bank", "market_cap_cr": 15000, "sector": "BANKING"},
            {"symbol": "CUB", "name": "City Union Bank", "market_cap_cr": 12000, "sector": "BANKING"},
            {"symbol": "KARURVYSYA", "name": "Karur Vysya Bank", "market_cap_cr": 10000, "sector": "BANKING"},
        ],
        "NBFC": [
            {"symbol": "BAJFINANCE", "name": "Bajaj Finance", "market_cap_cr": 350000, "sector": "NBFC"},
            {"symbol": "BAJAJFINSV", "name": "Bajaj Finserv", "market_cap_cr": 220000, "sector": "NBFC"},
            {"symbol": "SHRIRAMFIN", "name": "Shriram Finance", "market_cap_cr": 80000, "sector": "NBFC"},
            {"symbol": "CHOLAFIN", "name": "Cholamandalam Investment", "market_cap_cr": 60000, "sector": "NBFC"},
            {"symbol": "MUTHOOTFIN", "name": "Muthoot Finance", "market_cap_cr": 55000, "sector": "NBFC"},
            {"symbol": "MANAPPURAM", "name": "Manappuram Finance", "market_cap_cr": 20000, "sector": "NBFC"},
            {"symbol": "IIFL", "name": "IIFL Finance", "market_cap_cr": 15000, "sector": "NBFC"},
            {"symbol": "CREDITACC", "name": "CreditAccess Grameen", "market_cap_cr": 12000, "sector": "NBFC"},
            {"symbol": "FIVESTAR", "name": "Five-Star Business Finance", "market_cap_cr": 10000, "sector": "NBFC"},
            {"symbol": "AADHARHFC", "name": "Aadhar Housing Finance", "market_cap_cr": 8000, "sector": "NBFC"},
        ],
        "IT_SERVICES": [
            {"symbol": "TCS", "name": "Tata Consultancy Services", "market_cap_cr": 1350000, "sector": "IT_SERVICES"},
            {"symbol": "INFY", "name": "Infosys", "market_cap_cr": 600000, "sector": "IT_SERVICES"},
            {"symbol": "HCLTECH", "name": "HCL Technologies", "market_cap_cr": 300000, "sector": "IT_SERVICES"},
            {"symbol": "WIPRO", "name": "Wipro", "market_cap_cr": 220000, "sector": "IT_SERVICES"},
            {"symbol": "TECHM", "name": "Tech Mahindra", "market_cap_cr": 120000, "sector": "IT_SERVICES"},
            {"symbol": "LTIM", "name": "LTI Mindtree", "market_cap_cr": 100000, "sector": "IT_SERVICES"},
            {"symbol": "MPHASIS", "name": "Mphasis", "market_cap_cr": 45000, "sector": "IT_SERVICES"},
            {"symbol": "PERSISTENT", "name": "Persistent Systems", "market_cap_cr": 40000, "sector": "IT_SERVICES"},
            {"symbol": "COFORGE", "name": "Coforge", "market_cap_cr": 30000, "sector": "IT_SERVICES"},
            {"symbol": "KPITTECH", "name": "KPIT Technologies", "market_cap_cr": 25000, "sector": "IT_SERVICES"},
        ],
        "FMCG": [
            {"symbol": "HINDUNILVR", "name": "Hindustan Unilever", "market_cap_cr": 550000, "sector": "FMCG"},
            {"symbol": "ITC", "name": "ITC", "market_cap_cr": 500000, "sector": "FMCG"},
            {"symbol": "NESTLEIND", "name": "Nestle India", "market_cap_cr": 200000, "sector": "FMCG"},
            {"symbol": "BRITANNIA", "name": "Britannia Industries", "market_cap_cr": 100000, "sector": "FMCG"},
            {"symbol": "GODREJCP", "name": "Godrej Consumer Products", "market_cap_cr": 80000, "sector": "FMCG"},
            {"symbol": "DABUR", "name": "Dabur India", "market_cap_cr": 75000, "sector": "FMCG"},
            {"symbol": "MARICO", "name": "Marico", "market_cap_cr": 60000, "sector": "FMCG"},
            {"symbol": "COLPAL", "name": "Colgate Palmolive", "market_cap_cr": 50000, "sector": "FMCG"},
            {"symbol": "EMAMILTD", "name": "Emami", "market_cap_cr": 25000, "sector": "FMCG"},
            {"symbol": "JYOTHYLAB", "name": "Jyothy Labs", "market_cap_cr": 12000, "sector": "FMCG"},
        ],
        "PHARMACEUTICALS": [
            {"symbol": "SUNPHARMA", "name": "Sun Pharmaceutical", "market_cap_cr": 280000, "sector": "PHARMACEUTICALS"},
            {"symbol": "CIPLA", "name": "Cipla", "market_cap_cr": 100000, "sector": "PHARMACEUTICALS"},
            {"symbol": "DRREDDY", "name": "Dr Reddy's Laboratories", "market_cap_cr": 90000, "sector": "PHARMACEUTICALS"},
            {"symbol": "DIVISLAB", "name": "Divi's Laboratories", "market_cap_cr": 85000, "sector": "PHARMACEUTICALS"},
            {"symbol": "TORNTPHARM", "name": "Torrent Pharmaceuticals", "market_cap_cr": 55000, "sector": "PHARMACEUTICALS"},
            {"symbol": "LUPIN", "name": "Lupin", "market_cap_cr": 50000, "sector": "PHARMACEUTICALS"},
            {"symbol": "AUROPHARMA", "name": "Aurobindo Pharma", "market_cap_cr": 40000, "sector": "PHARMACEUTICALS"},
            {"symbol": "ZYDUSLIFE", "name": "Zydus Lifesciences", "market_cap_cr": 45000, "sector": "PHARMACEUTICALS"},
            {"symbol": "ALKEM", "name": "Alkem Laboratories", "market_cap_cr": 35000, "sector": "PHARMACEUTICALS"},
            {"symbol": "GLENMARK", "name": "Glenmark Pharmaceuticals", "market_cap_cr": 20000, "sector": "PHARMACEUTICALS"},
        ],
        "AUTOMOBILE": [
            {"symbol": "MARUTI", "name": "Maruti Suzuki", "market_cap_cr": 300000, "sector": "AUTOMOBILE"},
            {"symbol": "TATAMOTORS", "name": "Tata Motors", "market_cap_cr": 250000, "sector": "AUTOMOBILE"},
            {"symbol": "M&M", "name": "Mahindra & Mahindra", "market_cap_cr": 180000, "sector": "AUTOMOBILE"},
            {"symbol": "BAJAJ-AUTO", "name": "Bajaj Auto", "market_cap_cr": 120000, "sector": "AUTOMOBILE"},
            {"symbol": "EICHERMOT", "name": "Eicher Motors", "market_cap_cr": 80000, "sector": "AUTOMOBILE"},
            {"symbol": "HEROMOTOCO", "name": "Hero MotoCorp", "market_cap_cr": 70000, "sector": "AUTOMOBILE"},
            {"symbol": "TVSMOTOR", "name": "TVS Motor", "market_cap_cr": 55000, "sector": "AUTOMOBILE"},
            {"symbol": "ASHOKLEY", "name": "Ashok Leyland", "market_cap_cr": 45000, "sector": "AUTOMOBILE"},
        ],
        "AUTO_ANCILLARIES": [
            {"symbol": "MOTHERSON", "name": "Samvardhana Motherson", "market_cap_cr": 80000, "sector": "AUTO_ANCILLARIES"},
            {"symbol": "BHARATFORG", "name": "Bharat Forge", "market_cap_cr": 45000, "sector": "AUTO_ANCILLARIES"},
            {"symbol": "BALKRISIND", "name": "Balkrishna Industries", "market_cap_cr": 40000, "sector": "AUTO_ANCILLARIES"},
            {"symbol": "EXIDEIND", "name": "Exide Industries", "market_cap_cr": 30000, "sector": "AUTO_ANCILLARIES"},
            {"symbol": "AMARAJABAT", "name": "Amara Raja Batteries", "market_cap_cr": 25000, "sector": "AUTO_ANCILLARIES"},
            {"symbol": "SUNDRMFAST", "name": "Sundram Fasteners", "market_cap_cr": 20000, "sector": "AUTO_ANCILLARIES"},
            {"symbol": "ENDAV", "name": "Endurance Technologies", "market_cap_cr": 18000, "sector": "AUTO_ANCILLARIES"},
        ],
        "METALS_MINING": [
            {"symbol": "TATASTEEL", "name": "Tata Steel", "market_cap_cr": 160000, "sector": "METALS_MINING"},
            {"symbol": "JSWSTEEL", "name": "JSW Steel", "market_cap_cr": 165000, "sector": "METALS_MINING"},
            {"symbol": "HINDALCO", "name": "Hindalco Industries", "market_cap_cr": 115000, "sector": "METALS_MINING"},
            {"symbol": "VEDL", "name": "Vedanta", "market_cap_cr": 120000, "sector": "METALS_MINING"},
            {"symbol": "SAIL", "name": "Steel Authority of India", "market_cap_cr": 50000, "sector": "METALS_MINING"},
            {"symbol": "JINDALSTEL", "name": "Jindal Steel & Power", "market_cap_cr": 65000, "sector": "METALS_MINING"},
            {"symbol": "NMDC", "name": "NMDC", "market_cap_cr": 55000, "sector": "METALS_MINING"},
            {"symbol": "HINDZINC", "name": "Hindustan Zinc", "market_cap_cr": 50000, "sector": "METALS_MINING"},
            {"symbol": "NATIONALUM", "name": "National Aluminium", "market_cap_cr": 25000, "sector": "METALS_MINING"},
            {"symbol": "RATNAMANI", "name": "Ratnamani Metals", "market_cap_cr": 15000, "sector": "METALS_MINING"},
        ],
        "OIL_GAS": [
            {"symbol": "RELIANCE", "name": "Reliance Industries", "market_cap_cr": 1700000, "sector": "OIL_GAS"},
            {"symbol": "ONGC", "name": "Oil & Natural Gas Corporation", "market_cap_cr": 250000, "sector": "OIL_GAS"},
            {"symbol": "IOC", "name": "Indian Oil Corporation", "market_cap_cr": 150000, "sector": "OIL_GAS"},
            {"symbol": "BPCL", "name": "Bharat Petroleum", "market_cap_cr": 100000, "sector": "OIL_GAS"},
            {"symbol": "HPCL", "name": "Hindustan Petroleum", "market_cap_cr": 80000, "sector": "OIL_GAS"},
            {"symbol": "GAIL", "name": "GAIL India", "market_cap_cr": 90000, "sector": "OIL_GAS"},
            {"symbol": "PETRONET", "name": "Petronet LNG", "market_cap_cr": 40000, "sector": "OIL_GAS"},
            {"symbol": "IGL", "name": "Indraprastha Gas", "market_cap_cr": 35000, "sector": "OIL_GAS"},
            {"symbol": "MGL", "name": "Mahanagar Gas", "market_cap_cr": 25000, "sector": "OIL_GAS"},
        ],
        "POWER": [
            {"symbol": "NTPC", "name": "NTPC", "market_cap_cr": 280000, "sector": "POWER"},
            {"symbol": "POWERGRID", "name": "Power Grid Corporation", "market_cap_cr": 220000, "sector": "POWER"},
            {"symbol": "TATAPOWER", "name": "Tata Power", "market_cap_cr": 100000, "sector": "POWER"},
            {"symbol": "ADANIGREEN", "name": "Adani Green Energy", "market_cap_cr": 180000, "sector": "POWER"},
            {"symbol": "ADANIPOWER", "name": "Adani Power", "market_cap_cr": 90000, "sector": "POWER"},
            {"symbol": "NHPC", "name": "NHPC", "market_cap_cr": 70000, "sector": "POWER"},
            {"symbol": "SJVN", "name": "SJVN", "market_cap_cr": 40000, "sector": "POWER"},
            {"symbol": "TORNTPOWER", "name": "Torrent Power", "market_cap_cr": 35000, "sector": "POWER"},
        ],
        "CEMENT": [
            {"symbol": "ULTRACEMCO", "name": "UltraTech Cement", "market_cap_cr": 200000, "sector": "CEMENT"},
            {"symbol": "SHREECEM", "name": "Shree Cement", "market_cap_cr": 100000, "sector": "CEMENT"},
            {"symbol": "GRASIM", "name": "Grasim Industries", "market_cap_cr": 130000, "sector": "CEMENT"},
            {"symbol": "AMBUJACEM", "name": "Ambuja Cements", "market_cap_cr": 70000, "sector": "CEMENT"},
            {"symbol": "ACC", "name": "ACC", "market_cap_cr": 40000, "sector": "CEMENT"},
            {"symbol": "DALMIACEM", "name": "Dalmia Bharat", "market_cap_cr": 30000, "sector": "CEMENT"},
            {"symbol": "RAMCOCEM", "name": "Ramco Cements", "market_cap_cr": 25000, "sector": "CEMENT"},
            {"symbol": "JKCEMENT", "name": "JK Cement", "market_cap_cr": 20000, "sector": "CEMENT"},
        ],
        "CHEMICALS": [
            {"symbol": "PIDILITIND", "name": "Pidilite Industries", "market_cap_cr": 120000, "sector": "CHEMICALS"},
            {"symbol": "ASIANPAINT", "name": "Asian Paints", "market_cap_cr": 250000, "sector": "CHEMICALS"},
            {"symbol": "BERGERPAINT", "name": "Berger Paints", "market_cap_cr": 55000, "sector": "CHEMICALS"},
            {"symbol": "KANSAINER", "name": "Kansai Nerolac", "market_cap_cr": 25000, "sector": "CHEMICALS"},
            {"symbol": "SRF", "name": "SRF", "market_cap_cr": 65000, "sector": "CHEMICALS"},
            {"symbol": "NAVINFLUOR", "name": "Navin Fluorine", "market_cap_cr": 25000, "sector": "CHEMICALS"},
            {"symbol": "ATUL", "name": "Atul", "market_cap_cr": 20000, "sector": "CHEMICALS"},
            {"symbol": "TATACHEM", "name": "Tata Chemicals", "market_cap_cr": 25000, "sector": "CHEMICALS"},
            {"symbol": "GUJALKALI", "name": "Gujarat Alkalies", "market_cap_cr": 15000, "sector": "CHEMICALS"},
            {"symbol": "DEEPAKNTR", "name": "Deepak Nitrite", "market_cap_cr": 18000, "sector": "CHEMICALS"},
        ],
        "REAL_ESTATE": [
            {"symbol": "DLF", "name": "DLF", "market_cap_cr": 80000, "sector": "REAL_ESTATE"},
            {"symbol": "GODREJPROP", "name": "Godrej Properties", "market_cap_cr": 50000, "sector": "REAL_ESTATE"},
            {"symbol": "OBEROIRLTY", "name": "Oberoi Realty", "market_cap_cr": 35000, "sector": "REAL_ESTATE"},
            {"symbol": "BRIGADE", "name": "Brigade Enterprises", "market_cap_cr": 25000, "sector": "REAL_ESTATE"},
            {"symbol": "PRESTIGE", "name": "Prestige Estates", "market_cap_cr": 30000, "sector": "REAL_ESTATE"},
            {"symbol": "SOBHA", "name": "Sobha", "market_cap_cr": 20000, "sector": "REAL_ESTATE"},
            {"symbol": "PHOENIXLTD", "name": "The Phoenix Mills", "market_cap_cr": 22000, "sector": "REAL_ESTATE"},
        ],
        "TELECOM": [
            {"symbol": "BHARTIARTL", "name": "Bharti Airtel", "market_cap_cr": 500000, "sector": "TELECOM"},
            {"symbol": "INDUSTOWER", "name": "Indus Towers", "market_cap_cr": 60000, "sector": "TELECOM"},
        ],
        "CONSUMER_DURABLES": [
            {"symbol": "TITAN", "name": "Titan Company", "market_cap_cr": 250000, "sector": "CONSUMER_DURABLES"},
            {"symbol": "HAVELLS", "name": "Havells India", "market_cap_cr": 75000, "sector": "CONSUMER_DURABLES"},
            {"symbol": "VOLTAS", "name": "Voltas", "market_cap_cr": 30000, "sector": "CONSUMER_DURABLES"},
            {"symbol": "WHIRLPOOL", "name": "Whirlpool India", "market_cap_cr": 20000, "sector": "CONSUMER_DURABLES"},
            {"symbol": "BLUESTARCO", "name": "Blue Star", "market_cap_cr": 15000, "sector": "CONSUMER_DURABLES"},
            {"symbol": "CROMPTON", "name": "Crompton Greaves Consumer", "market_cap_cr": 18000, "sector": "CONSUMER_DURABLES"},
        ],
        "INSURANCE": [
            {"symbol": "LICI", "name": "Life Insurance Corporation", "market_cap_cr": 450000, "sector": "INSURANCE"},
            {"symbol": "ICICIGI", "name": "ICICI Lombard", "market_cap_cr": 65000, "sector": "INSURANCE"},
            {"symbol": "HDFCLIFE", "name": "HDFC Life Insurance", "market_cap_cr": 100000, "sector": "INSURANCE"},
            {"symbol": "SBILIFE", "name": "SBI Life Insurance", "market_cap_cr": 90000, "sector": "INSURANCE"},
            {"symbol": "ICICIPRULI", "name": "ICICI Prudential Life", "market_cap_cr": 70000, "sector": "INSURANCE"},
            {"symbol": "MAXFIN", "name": "Max Financial Services", "market_cap_cr": 25000, "sector": "INSURANCE"},
        ],
        "FINANCIAL_SERVICES": [
            {"symbol": "HDFCAMC", "name": "HDFC Asset Management", "market_cap_cr": 50000, "sector": "FINANCIAL_SERVICES"},
            {"symbol": "NIPPONAMC", "name": "Nippon Life India AMC", "market_cap_cr": 25000, "sector": "FINANCIAL_SERVICES"},
            {"symbol": "UTIAMC", "name": "UTI Asset Management", "market_cap_cr": 15000, "sector": "FINANCIAL_SERVICES"},
            {"symbol": "CAMS", "name": "Computer Age Management Services", "market_cap_cr": 12000, "sector": "FINANCIAL_SERVICES"},
            {"symbol": "KFINTECH", "name": "KFin Technologies", "market_cap_cr": 10000, "sector": "FINANCIAL_SERVICES"},
        ],
        "CAPITAL_GOODS": [
            {"symbol": "LT", "name": "Larsen & Toubro", "market_cap_cr": 350000, "sector": "CAPITAL_GOODS"},
            {"symbol": "BHEL", "name": "Bharat Heavy Electricals", "market_cap_cr": 50000, "sector": "CAPITAL_GOODS"},
            {"symbol": "SIEMENS", "name": "Siemens India", "market_cap_cr": 80000, "sector": "CAPITAL_GOODS"},
            {"symbol": "ABB", "name": "ABB India", "market_cap_cr": 65000, "sector": "CAPITAL_GOODS"},
            {"symbol": "CROMPTON", "name": "Crompton Greaves", "market_cap_cr": 18000, "sector": "CAPITAL_GOODS"},
            {"symbol": "THERMAX", "name": "Thermax", "market_cap_cr": 25000, "sector": "CAPITAL_GOODS"},
            {"symbol": "CUMMINSIND", "name": "Cummins India", "market_cap_cr": 35000, "sector": "CAPITAL_GOODS"},
            {"symbol": "KIRLOSENG", "name": "Kirloskar Engines", "market_cap_cr": 15000, "sector": "CAPITAL_GOODS"},
        ],
        "INFRASTRUCTURE": [
            {"symbol": "IRB", "name": "IRB Infrastructure", "market_cap_cr": 20000, "sector": "INFRASTRUCTURE"},
            {"symbol": "GMRINFRA", "name": "GMR Infrastructure", "market_cap_cr": 25000, "sector": "INFRASTRUCTURE"},
            {"symbol": "NBCC", "name": "NBCC India", "market_cap_cr": 15000, "sector": "INFRASTRUCTURE"},
            {"symbol": "RITES", "name": "RITES", "market_cap_cr": 12000, "sector": "INFRASTRUCTURE"},
            {"symbol": "RAILTEL", "name": "RailTel Corporation", "market_cap_cr": 10000, "sector": "INFRASTRUCTURE"},
            {"symbol": "IRCTC", "name": "IRCTC", "market_cap_cr": 45000, "sector": "INFRASTRUCTURE"},
        ],
        "RAILWAYS": [
            {"symbol": "RVNL", "name": "Rail Vikas Nigam", "market_cap_cr": 30000, "sector": "RAILWAYS"},
            {"symbol": "IRFC", "name": "Indian Railway Finance Corp", "market_cap_cr": 50000, "sector": "RAILWAYS"},
            {"symbol": "BEML", "name": "BEML", "market_cap_cr": 15000, "sector": "RAILWAYS"},
            {"symbol": "TEXRAIL", "name": "Texmaco Rail", "market_cap_cr": 8000, "sector": "RAILWAYS"},
        ],
        "DEFENCE": [
            {"symbol": "HAL", "name": "Hindustan Aeronautics", "market_cap_cr": 150000, "sector": "DEFENCE"},
            {"symbol": "BEL", "name": "Bharat Electronics", "market_cap_cr": 120000, "sector": "DEFENCE"},
            {"symbol": "MAZAGONDOC", "name": "Mazagon Dock Shipbuilders", "market_cap_cr": 40000, "sector": "DEFENCE"},
            {"symbol": "COCHINSHIP", "name": "Cochin Shipyard", "market_cap_cr": 20000, "sector": "DEFENCE"},
            {"symbol": "GARDENREACH", "name": "Garden Reach Shipbuilders", "market_cap_cr": 15000, "sector": "DEFENCE"},
            {"symbol": "GRSE", "name": "Garden Reach Shipbuilders", "market_cap_cr": 10000, "sector": "DEFENCE"},
            {"symbol": "MIDHANI", "name": "Mishra Dhatu Nigam", "market_cap_cr": 10000, "sector": "DEFENCE"},
        ],
        "AVIATION": [
            {"symbol": "INTERGLOBE", "name": "InterGlobe Aviation (IndiGo)", "market_cap_cr": 100000, "sector": "AVIATION"},
            {"symbol": "SPICEJET", "name": "SpiceJet", "market_cap_cr": 5000, "sector": "AVIATION"},
        ],
        "SHIPPING": [
            {"symbol": "SCI", "name": "Shipping Corporation of India", "market_cap_cr": 20000, "sector": "SHIPPING"},
            {"symbol": "GESHIP", "name": "Great Eastern Shipping", "market_cap_cr": 15000, "sector": "SHIPPING"},
        ],
        "TEXTILES": [
            {"symbol": "PAGEIND", "name": "Page Industries", "market_cap_cr": 40000, "sector": "TEXTILES"},
            {"symbol": "TRIDENT", "name": "Trident", "market_cap_cr": 20000, "sector": "TEXTILES"},
            {"symbol": "WELSPUNIND", "name": "Welspun India", "market_cap_cr": 15000, "sector": "TEXTILES"},
            {"symbol": "RAYMOND", "name": "Raymond", "market_cap_cr": 12000, "sector": "TEXTILES"},
            {"symbol": "VARDHMAN", "name": "Vardhman Textiles", "market_cap_cr": 10000, "sector": "TEXTILES"},
            {"symbol": "KPRMILL", "name": "KPR Mill", "market_cap_cr": 18000, "sector": "TEXTILES"},
        ],
        "PACKAGING": [
            {"symbol": "TCPLPACK", "name": "TCPL Packaging", "market_cap_cr": 8000, "sector": "PACKAGING"},
            {"symbol": "EPL", "name": "EPL (Essel Propack)", "market_cap_cr": 12000, "sector": "PACKAGING"},
        ],
        "LOGISTICS": [
            {"symbol": "CONCOR", "name": "Container Corporation", "market_cap_cr": 40000, "sector": "LOGISTICS"},
            {"symbol": "DELHIVERY", "name": "Delhivery", "market_cap_cr": 35000, "sector": "LOGISTICS"},
            {"symbol": "BLUEDART", "name": "Blue Dart Express", "market_cap_cr": 20000, "sector": "LOGISTICS"},
            {"symbol": "TCIEXP", "name": "TCI Express", "market_cap_cr": 12000, "sector": "LOGISTICS"},
        ],
        "HOSPITALITY": [
            {"symbol": "INDHOTEL", "name": "Indian Hotels (Taj)", "market_cap_cr": 45000, "sector": "HOSPITALITY"},
            {"symbol": "LEMONTREE", "name": "Lemon Tree Hotels", "market_cap_cr": 12000, "sector": "HOSPITALITY"},
            {"symbol": "CHALET", "name": "Chalet Hotels", "market_cap_cr": 10000, "sector": "HOSPITALITY"},
        ],
        "EDUCATION": [
            {"symbol": "NIITLTD", "name": "NIIT", "market_cap_cr": 8000, "sector": "EDUCATION"},
            {"symbol": "APTECHT", "name": "Aptech", "market_cap_cr": 5000, "sector": "EDUCATION"},
            {"symbol": "CAREERP", "name": "Career Point", "market_cap_cr": 3000, "sector": "EDUCATION"},
        ],
        "FERTILIZERS": [
            {"symbol": "COROMANDEL", "name": "Coromandel International", "market_cap_cr": 30000, "sector": "FERTILIZERS"},
            {"symbol": "CHAMBALFERT", "name": "Chambal Fertilisers", "market_cap_cr": 15000, "sector": "FERTILIZERS"},
            {"symbol": "GNFC", "name": "Gujarat Narmada Valley Fertilizers", "market_cap_cr": 12000, "sector": "FERTILIZERS"},
            {"symbol": "DEEPAKFERT", "name": "Deepak Fertilisers", "market_cap_cr": 10000, "sector": "FERTILIZERS"},
            {"symbol": "KRISHANA", "name": "Krishana Phoschem", "market_cap_cr": 5000, "sector": "FERTILIZERS"},
        ],
        "PESTICIDES": [
            {"symbol": "UPL", "name": "UPL", "market_cap_cr": 50000, "sector": "PESTICIDES"},
            {"symbol": "PIIND", "name": "PI Industries", "market_cap_cr": 45000, "sector": "PESTICIDES"},
            {"symbol": "BAYERCROP", "name": "Bayer CropScience", "market_cap_cr": 25000, "sector": "PESTICIDES"},
            {"symbol": "RALLIS", "name": "Rallis India", "market_cap_cr": 12000, "sector": "PESTICIDES"},
            {"symbol": "DHANUKA", "name": "Dhanuka Agritech", "market_cap_cr": 8000, "sector": "PESTICIDES"},
        ],
        "SUGAR": [
            {"symbol": "BAJAJHIND", "name": "Bajaj Hindusthan Sugar", "market_cap_cr": 10000, "sector": "SUGAR"},
            {"symbol": "BALRAMPUR", "name": "Balrampur Chini Mills", "market_cap_cr": 8000, "sector": "SUGAR"},
            {"symbol": "TRIVENIENG", "name": "Triveni Engineering", "market_cap_cr": 12000, "sector": "SUGAR"},
            {"symbol": "DHAMPURSUG", "name": "Dhampur Sugar Mills", "market_cap_cr": 5000, "sector": "SUGAR"},
        ],
        "PAPER": [
            {"symbol": "JKPAPER", "name": "JK Paper", "market_cap_cr": 10000, "sector": "PAPER"},
            {"symbol": "WESTCOAST", "name": "West Coast Paper Mills", "market_cap_cr": 5000, "sector": "PAPER"},
            {"symbol": "SESHPAPER", "name": "Seshasayee Paper", "market_cap_cr": 4000, "sector": "PAPER"},
        ],
        "ALCOHOLIC_BEVERAGES": [
            {"symbol": "UBL", "name": "United Breweries", "market_cap_cr": 40000, "sector": "ALCOHOLIC_BEVERAGES"},
            {"symbol": "RADICO", "name": "Radico Khaitan", "market_cap_cr": 15000, "sector": "ALCOHOLIC_BEVERAGES"},
            {"symbol": "SOMADIST", "name": "Som Distilleries", "market_cap_cr": 5000, "sector": "ALCOHOLIC_BEVERAGES"},
            {"symbol": "GLOBUSPR", "name": "Globus Spirits", "market_cap_cr": 4000, "sector": "ALCOHOLIC_BEVERAGES"},
        ],
        "TOBACCO": [
            {"symbol": "GODFRYPHLP", "name": "Godfrey Phillips India", "market_cap_cr": 10000, "sector": "TOBACCO"},
            {"symbol": "VSTIND", "name": "VST Industries", "market_cap_cr": 8000, "sector": "TOBACCO"},
        ],
        "QUICK_COMMERCE": [
            {"symbol": "ZOMATO", "name": "Zomato", "market_cap_cr": 120000, "sector": "QUICK_COMMERCE"},
            {"symbol": "POLICYBZR", "name": "PB Fintech", "market_cap_cr": 28000, "sector": "QUICK_COMMERCE"},
        ],
        "FINTECH": [
            {"symbol": "PAYTM", "name": "One97 Communications (Paytm)", "market_cap_cr": 35000, "sector": "FINTECH"},
            {"symbol": "POLICYBZR", "name": "PB Fintech (PolicyBazaar)", "market_cap_cr": 28000, "sector": "FINTECH"},
            {"symbol": "FSN", "name": "FSN E-Commerce (Nykaa)", "market_cap_cr": 35000, "sector": "FINTECH"},
        ],
        "ELECTRIC_VEHICLES": [
            {"symbol": "OLAELEC", "name": "Ola Electric", "market_cap_cr": 50000, "sector": "ELECTRIC_VEHICLES"},
        ],
        "GREEN_ENERGY": [
            {"symbol": "BORORENEW", "name": "Borosil Renewables", "market_cap_cr": 15000, "sector": "GREEN_ENERGY"},
            {"symbol": "WAAREEENER", "name": "Waaree Energies", "market_cap_cr": 25000, "sector": "GREEN_ENERGY"},
            {"symbol": "PREMIERENE", "name": "Premier Energies", "market_cap_cr": 10000, "sector": "GREEN_ENERGY"},
        ],
    },
    
    # MID CAP (₹5,000 - ₹20,000 Cr)
    "mid_cap": {
        "BANKING": [
            {"symbol": "KARURVYSYA", "name": "Karur Vysya Bank", "market_cap_cr": 10000, "sector": "BANKING"},
            {"symbol": "CUB", "name": "City Union Bank", "market_cap_cr": 12000, "sector": "BANKING"},
            {"symbol": "TMB", "name": "Tamilnad Mercantile Bank", "market_cap_cr": 8000, "sector": "BANKING"},
            {"symbol": "LAKSHVILAS", "name": "Lakshmi Vilas Bank", "market_cap_cr": 2000, "sector": "BANKING"},
            {"symbol": "DHANBANK", "name": "Dhanlaxmi Bank", "market_cap_cr": 1500, "sector": "BANKING"},
        ],
        "NBFC": [
            {"symbol": "IIFL", "name": "IIFL Finance", "market_cap_cr": 15000, "sector": "NBFC"},
            {"symbol": "CREDITACC", "name": "CreditAccess Grameen", "market_cap_cr": 12000, "sector": "NBFC"},
            {"symbol": "FIVESTAR", "name": "Five-Star Business Finance", "market_cap_cr": 10000, "sector": "NBFC"},
            {"symbol": "AADHARHFC", "name": "Aadhar Housing Finance", "market_cap_cr": 8000, "sector": "NBFC"},
            {"symbol": "CAPITALT", "name": "Capital Trust", "market_cap_cr": 5000, "sector": "NBFC"},
            {"symbol": "MASFIN", "name": "MAS Financial Services", "market_cap_cr": 5000, "sector": "NBFC"},
            {"symbol": "ARHAMFIN", "name": "Arham Financial", "market_cap_cr": 3000, "sector": "NBFC"},
        ],
        "IT_SERVICES": [
            {"symbol": "MPHASIS", "name": "Mphasis", "market_cap_cr": 45000, "sector": "IT_SERVICES"},
            {"symbol": "PERSISTENT", "name": "Persistent Systems", "market_cap_cr": 40000, "sector": "IT_SERVICES"},
            {"symbol": "COFORGE", "name": "Coforge", "market_cap_cr": 30000, "sector": "IT_SERVICES"},
            {"symbol": "KPITTECH", "name": "KPIT Technologies", "market_cap_cr": 25000, "sector": "IT_SERVICES"},
            {"symbol": "ZENSARTECH", "name": "Zensar Technologies", "market_cap_cr": 12000, "sector": "IT_SERVICES"},
            {"symbol": "CYIENT", "name": "Cyient", "market_cap_cr": 12000, "sector": "IT_SERVICES"},
            {"symbol": "SONATSOFTW", "name": "Sonata Software", "market_cap_cr": 8000, "sector": "IT_SERVICES"},
            {"symbol": "INTELLECT", "name": "Intellect Design Arena", "market_cap_cr": 8000, "sector": "IT_SERVICES"},
            {"symbol": "RAMCOSYS", "name": "Ramco Systems", "market_cap_cr": 5000, "sector": "IT_SERVICES"},
            {"symbol": "TAKE", "name": "Take Solutions", "market_cap_cr": 3000, "sector": "IT_SERVICES"},
        ],
        "PHARMACEUTICALS": [
            {"symbol": "AUROPHARMA", "name": "Aurobindo Pharma", "market_cap_cr": 40000, "sector": "PHARMACEUTICALS"},
            {"symbol": "ZYDUSLIFE", "name": "Zydus Lifesciences", "market_cap_cr": 45000, "sector": "PHARMACEUTICALS"},
            {"symbol": "ALKEM", "name": "Alkem Laboratories", "market_cap_cr": 35000, "sector": "PHARMACEUTICALS"},
            {"symbol": "GLENMARK", "name": "Glenmark Pharmaceuticals", "market_cap_cr": 20000, "sector": "PHARMACEUTICALS"},
            {"symbol": "NATCOPHARM", "name": "Natco Pharma", "market_cap_cr": 12000, "sector": "PHARMACEUTICALS"},
            {"symbol": "GRANULES", "name": "Granules India", "market_cap_cr": 12000, "sector": "PHARMACEUTICALS"},
            {"symbol": "STRIDES", "name": "Strides Pharma", "market_cap_cr": 8000, "sector": "PHARMACEUTICALS"},
            {"symbol": "SOLARA", "name": "Solara Active Pharma", "market_cap_cr": 5000, "sector": "PHARMACEUTICALS"},
            {"symbol": "SEQUENT", "name": "Sequent Scientific", "market_cap_cr": 5000, "sector": "PHARMACEUTICALS"},
            {"symbol": "AJANTPHARM", "name": "Ajanta Pharma", "market_cap_cr": 15000, "sector": "PHARMACEUTICALS"},
        ],
        "CHEMICALS": [
            {"symbol": "SRF", "name": "SRF", "market_cap_cr": 65000, "sector": "CHEMICALS"},
            {"symbol": "NAVINFLUOR", "name": "Navin Fluorine", "market_cap_cr": 25000, "sector": "CHEMICALS"},
            {"symbol": "ATUL", "name": "Atul", "market_cap_cr": 20000, "sector": "CHEMICALS"},
            {"symbol": "TATACHEM", "name": "Tata Chemicals", "market_cap_cr": 25000, "sector": "CHEMICALS"},
            {"symbol": "GUJALKALI", "name": "Gujarat Alkalies", "market_cap_cr": 15000, "sector": "CHEMICALS"},
            {"symbol": "DEEPAKNTR", "name": "Deepak Nitrite", "market_cap_cr": 18000, "sector": "CHEMICALS"},
            {"symbol": "CLEAN", "name": "Clean Science & Technology", "market_cap_cr": 15000, "sector": "CHEMICALS"},
            {"symbol": "FINEORG", "name": "Fine Organic Industries", "market_cap_cr": 12000, "sector": "CHEMICALS"},
            {"symbol": "VINATIORGA", "name": "Vinati Organics", "market_cap_cr": 10000, "sector": "CHEMICALS"},
            {"symbol": "ROSSARI", "name": "Rossari Biotech", "market_cap_cr": 8000, "sector": "CHEMICALS"},
        ],
        "AUTO_ANCILLARIES": [
            {"symbol": "EXIDEIND", "name": "Exide Industries", "market_cap_cr": 30000, "sector": "AUTO_ANCILLARIES"},
            {"symbol": "AMARAJABAT", "name": "Amara Raja Batteries", "market_cap_cr": 25000, "sector": "AUTO_ANCILLARIES"},
            {"symbol": "SUNDRMFAST", "name": "Sundram Fasteners", "market_cap_cr": 20000, "sector": "AUTO_ANCILLARIES"},
            {"symbol": "ENDAV", "name": "Endurance Technologies", "market_cap_cr": 18000, "sector": "AUTO_ANCILLARIES"},
            {"symbol": "GABRIEL", "name": "Gabriel India", "market_cap_cr": 5000, "sector": "AUTO_ANCILLARIES"},
            {"symbol": "JAMNAAUTO", "name": "Jamna Auto Industries", "market_cap_cr": 5000, "sector": "AUTO_ANCILLARIES"},
            {"symbol": "SUBROS", "name": "Subros", "market_cap_cr": 4000, "sector": "AUTO_ANCILLARIES"},
        ],
        "CEMENT": [
            {"symbol": "DALMIACEM", "name": "Dalmia Bharat", "market_cap_cr": 30000, "sector": "CEMENT"},
            {"symbol": "RAMCOCEM", "name": "Ramco Cements", "market_cap_cr": 25000, "sector": "CEMENT"},
            {"symbol": "JKCEMENT", "name": "JK Cement", "market_cap_cr": 20000, "sector": "CEMENT"},
            {"symbol": "HEIDELBERG", "name": "Heidelberg Cement India", "market_cap_cr": 8000, "sector": "CEMENT"},
            {"symbol": "PRISMCEM", "name": "Prism Johnson", "market_cap_cr": 5000, "sector": "CEMENT"},
        ],
        "REAL_ESTATE": [
            {"symbol": "OBEROIRLTY", "name": "Oberoi Realty", "market_cap_cr": 35000, "sector": "REAL_ESTATE"},
            {"symbol": "BRIGADE", "name": "Brigade Enterprises", "market_cap_cr": 25000, "sector": "REAL_ESTATE"},
            {"symbol": "PRESTIGE", "name": "Prestige Estates", "market_cap_cr": 30000, "sector": "REAL_ESTATE"},
            {"symbol": "SOBHA", "name": "Sobha", "market_cap_cr": 20000, "sector": "REAL_ESTATE"},
            {"symbol": "PHOENIXLTD", "name": "The Phoenix Mills", "market_cap_cr": 22000, "sector": "REAL_ESTATE"},
            {"symbol": "SUNTECK", "name": "Sunteck Realty", "market_cap_cr": 12000, "sector": "REAL_ESTATE"},
            {"symbol": "MAHINDLIFE", "name": "Mahindra Lifespace", "market_cap_cr": 8000, "sector": "REAL_ESTATE"},
            {"symbol": "ASHIANA", "name": "Ashiana Housing", "market_cap_cr": 3000, "sector": "REAL_ESTATE"},
        ],
        "TEXTILES": [
            {"symbol": "TRIDENT", "name": "Trident", "market_cap_cr": 20000, "sector": "TEXTILES"},
            {"symbol": "WELSPUNIND", "name": "Welspun India", "market_cap_cr": 15000, "sector": "TEXTILES"},
            {"symbol": "RAYMOND", "name": "Raymond", "market_cap_cr": 12000, "sector": "TEXTILES"},
            {"symbol": "VARDHMAN", "name": "Vardhman Textiles", "market_cap_cr": 10000, "sector": "TEXTILES"},
            {"symbol": "KPRMILL", "name": "KPR Mill", "market_cap_cr": 18000, "sector": "TEXTILES"},
            {"symbol": "SPENCERS", "name": "Spencer's Retail", "market_cap_cr": 5000, "sector": "TEXTILES"},
        ],
        "PESTICIDES": [
            {"symbol": "RALLIS", "name": "Rallis India", "market_cap_cr": 12000, "sector": "PESTICIDES"},
            {"symbol": "DHANUKA", "name": "Dhanuka Agritech", "market_cap_cr": 8000, "sector": "PESTICIDES"},
            {"symbol": "ASTEC", "name": "Astec Lifesciences", "market_cap_cr": 5000, "sector": "PESTICIDES"},
            {"symbol": "SHARDA", "name": "Sharda Cropchem", "market_cap_cr": 5000, "sector": "PESTICIDES"},
        ],
        "FERTILIZERS": [
            {"symbol": "COROMANDEL", "name": "Coromandel International", "market_cap_cr": 30000, "sector": "FERTILIZERS"},
            {"symbol": "CHAMBALFERT", "name": "Chambal Fertilisers", "market_cap_cr": 15000, "sector": "FERTILIZERS"},
            {"symbol": "GNFC", "name": "Gujarat Narmada Valley Fertilizers", "market_cap_cr": 12000, "sector": "FERTILIZERS"},
            {"symbol": "DEEPAKFERT", "name": "Deepak Fertilisers", "market_cap_cr": 10000, "sector": "FERTILIZERS"},
            {"symbol": "KRISHANA", "name": "Krishana Phoschem", "market_cap_cr": 5000, "sector": "FERTILIZERS"},
        ],
        "SUGAR": [
            {"symbol": "BALRAMPUR", "name": "Balrampur Chini Mills", "market_cap_cr": 8000, "sector": "SUGAR"},
            {"symbol": "TRIVENIENG", "name": "Triveni Engineering", "market_cap_cr": 12000, "sector": "SUGAR"},
            {"symbol": "DHAMPURSUG", "name": "Dhampur Sugar Mills", "market_cap_cr": 5000, "sector": "SUGAR"},
            {"symbol": "BAJAJHIND", "name": "Bajaj Hindusthan Sugar", "market_cap_cr": 10000, "sector": "SUGAR"},
            {"symbol": "SUGARMILL", "name": "Simbhaoli Sugars", "market_cap_cr": 3000, "sector": "SUGAR"},
        ],
        "PACKAGING": [
            {"symbol": "EPL", "name": "EPL (Essel Propack)", "market_cap_cr": 12000, "sector": "PACKAGING"},
            {"symbol": "TCPLPACK", "name": "TCPL Packaging", "market_cap_cr": 8000, "sector": "PACKAGING"},
            {"symbol": "MOLDTEK", "name": "Mold-Tek Packaging", "market_cap_cr": 5000, "sector": "PACKAGING"},
        ],
        "LOGISTICS": [
            {"symbol": "DELHIVERY", "name": "Delhivery", "market_cap_cr": 35000, "sector": "LOGISTICS"},
            {"symbol": "BLUEDART", "name": "Blue Dart Express", "market_cap_cr": 20000, "sector": "LOGISTICS"},
            {"symbol": "TCIEXP", "name": "TCI Express", "market_cap_cr": 12000, "sector": "LOGISTICS"},
            {"symbol": "MAHLOG", "name": "Mahindra Logistics", "market_cap_cr": 8000, "sector": "LOGISTICS"},
            {"symbol": "VRLLOG", "name": "VRL Logistics", "market_cap_cr": 5000, "sector": "LOGISTICS"},
        ],
        "HOSPITALITY": [
            {"symbol": "LEMONTREE", "name": "Lemon Tree Hotels", "market_cap_cr": 12000, "sector": "HOSPITALITY"},
            {"symbol": "CHALET", "name": "Chalet Hotels", "market_cap_cr": 10000, "sector": "HOSPITALITY"},
            {"symbol": "JUBILANT", "name": "Jubilant FoodWorks", "market_cap_cr": 30000, "sector": "HOSPITALITY"},
        ],
    },
    
    # SMALL CAP (< ₹5,000 Cr)
    "small_cap": {
        "BANKING": [
            {"symbol": "DHANBANK", "name": "Dhanlaxmi Bank", "market_cap_cr": 1500, "sector": "BANKING"},
            {"symbol": "EQUITAS", "name": "Equitas Small Finance Bank", "market_cap_cr": 8000, "sector": "BANKING"},
            {"symbol": "UJJIVANSFB", "name": "Ujjivan Small Finance Bank", "market_cap_cr": 7000, "sector": "BANKING"},
            {"symbol": "JANASFB", "name": "Jana Small Finance Bank", "market_cap_cr": 5000, "sector": "BANKING"},
        ],
        "NBFC": [
            {"symbol": "CAPITALT", "name": "Capital Trust", "market_cap_cr": 5000, "sector": "NBFC"},
            {"symbol": "MASFIN", "name": "MAS Financial Services", "market_cap_cr": 5000, "sector": "NBFC"},
            {"symbol": "ARHAMFIN", "name": "Arham Financial", "market_cap_cr": 3000, "sector": "NBFC"},
            {"symbol": "MUFIN", "name": "Mufin Green Finance", "market_cap_cr": 1000, "sector": "NBFC"},
            {"symbol": "PAISALO", "name": "Paisalo Digital", "market_cap_cr": 2000, "sector": "NBFC"},
            {"symbol": "MUTHOOTCAP", "name": "Muthoot Capital Services", "market_cap_cr": 1000, "sector": "NBFC"},
        ],
        "IT_SERVICES": [
            {"symbol": "ZENSARTECH", "name": "Zensar Technologies", "market_cap_cr": 12000, "sector": "IT_SERVICES"},
            {"symbol": "CYIENT", "name": "Cyient", "market_cap_cr": 12000, "sector": "IT_SERVICES"},
            {"symbol": "SONATSOFTW", "name": "Sonata Software", "market_cap_cr": 8000, "sector": "IT_SERVICES"},
            {"symbol": "INTELLECT", "name": "Intellect Design Arena", "market_cap_cr": 8000, "sector": "IT_SERVICES"},
            {"symbol": "RAMCOSYS", "name": "Ramco Systems", "market_cap_cr": 5000, "sector": "IT_SERVICES"},
            {"symbol": "TAKE", "name": "Take Solutions", "market_cap_cr": 3000, "sector": "IT_SERVICES"},
            {"symbol": "SUBEX", "name": "Subex", "market_cap_cr": 2000, "sector": "IT_SERVICES"},
            {"symbol": "NEWGEN", "name": "Newgen Software", "market_cap_cr": 3000, "sector": "IT_SERVICES"},
            {"symbol": "INFIBEAM", "name": "Infibeam Avenues", "market_cap_cr": 5000, "sector": "IT_SERVICES"},
        ],
        "PHARMACEUTICALS": [
            {"symbol": "NATCOPHARM", "name": "Natco Pharma", "market_cap_cr": 12000, "sector": "PHARMACEUTICALS"},
            {"symbol": "GRANULES", "name": "Granules India", "market_cap_cr": 12000, "sector": "PHARMACEUTICALS"},
            {"symbol": "STRIDES", "name": "Strides Pharma", "market_cap_cr": 8000, "sector": "PHARMACEUTICALS"},
            {"symbol": "SOLARA", "name": "Solara Active Pharma", "market_cap_cr": 5000, "sector": "PHARMACEUTICALS"},
            {"symbol": "SEQUENT", "name": "Sequent Scientific", "market_cap_cr": 5000, "sector": "PHARMACEUTICALS"},
            {"symbol": "AJANTPHARM", "name": "Ajanta Pharma", "market_cap_cr": 15000, "sector": "PHARMACEUTICALS"},
            {"symbol": "LAURUSLABS", "name": "Laurus Labs", "market_cap_cr": 20000, "sector": "PHARMACEUTICALS"},
            {"symbol": "METROPOLIS", "name": "Metropolis Healthcare", "market_cap_cr": 8000, "sector": "PHARMACEUTICALS"},
            {"symbol": "DRLALPATHL", "name": "Dr Lal PathLabs", "market_cap_cr": 12000, "sector": "PHARMACEUTICALS"},
            {"symbol": "VIMTALABS", "name": "Vimta Labs", "market_cap_cr": 2000, "sector": "PHARMACEUTICALS"},
        ],
        "CHEMICALS": [
            {"symbol": "CLEAN", "name": "Clean Science & Technology", "market_cap_cr": 15000, "sector": "CHEMICALS"},
            {"symbol": "FINEORG", "name": "Fine Organic Industries", "market_cap_cr": 12000, "sector": "CHEMICALS"},
            {"symbol": "VINATIORGA", "name": "Vinati Organics", "market_cap_cr": 10000, "sector": "CHEMICALS"},
            {"symbol": "ROSSARI", "name": "Rossari Biotech", "market_cap_cr": 8000, "sector": "CHEMICALS"},
            {"symbol": "AARTIIND", "name": "Aarti Industries", "market_cap_cr": 18000, "sector": "CHEMICALS"},
            {"symbol": "GHCL", "name": "GHCL", "market_cap_cr": 8000, "sector": "CHEMICALS"},
            {"symbol": "DCMSRIND", "name": "DCM Shriram Industries", "market_cap_cr": 5000, "sector": "CHEMICALS"},
            {"symbol": "IOLCP", "name": "IOL Chemicals", "market_cap_cr": 3000, "sector": "CHEMICALS"},
            {"symbol": "GALAXYSURF", "name": "Galaxy Surfactants", "market_cap_cr": 5000, "sector": "CHEMICALS"},
            {"symbol": "NOCIL", "name": "NOCIL", "market_cap_cr": 4000, "sector": "CHEMICALS"},
        ],
        "AUTO_ANCILLARIES": [
            {"symbol": "GABRIEL", "name": "Gabriel India", "market_cap_cr": 5000, "sector": "AUTO_ANCILLARIES"},
            {"symbol": "JAMNAAUTO", "name": "Jamna Auto Industries", "market_cap_cr": 5000, "sector": "AUTO_ANCILLARIES"},
            {"symbol": "SUBROS", "name": "Subros", "market_cap_cr": 4000, "sector": "AUTO_ANCILLARIES"},
            {"symbol": "MINDAIND", "name": "Minda Industries", "market_cap_cr": 12000, "sector": "AUTO_ANCILLARIES"},
            {"symbol": "FIEMIND", "name": "Fiem Industries", "market_cap_cr": 4000, "sector": "AUTO_ANCILLARIES"},
            {"symbol": "LUMAXIND", "name": "Lumax Industries", "market_cap_cr": 3000, "sector": "AUTO_ANCILLARIES"},
            {"symbol": "UNOMINDA", "name": "Uno Minda", "market_cap_cr": 15000, "sector": "AUTO_ANCILLARIES"},
        ],
        "TEXTILES": [
            {"symbol": "SPENCERS", "name": "Spencer's Retail", "market_cap_cr": 5000, "sector": "TEXTILES"},
            {"symbol": "CENTURYTEX", "name": "Century Textiles", "market_cap_cr": 12000, "sector": "TEXTILES"},
            {"symbol": "BOMBDYEING", "name": "Bombay Dyeing", "market_cap_cr": 8000, "sector": "TEXTILES"},
            {"symbol": "ALOKTEXT", "name": "Alok Industries", "market_cap_cr": 2000, "sector": "TEXTILES"},
            {"symbol": "MAHINDRAY", "name": "Mahindra Rayon", "market_cap_cr": 500, "sector": "TEXTILES"},
        ],
        "PESTICIDES": [
            {"symbol": "ASTEC", "name": "Astec Lifesciences", "market_cap_cr": 5000, "sector": "PESTICIDES"},
            {"symbol": "SHARDA", "name": "Sharda Cropchem", "market_cap_cr": 5000, "sector": "PESTICIDES"},
            {"symbol": "BHARATRAS", "name": "Bharat Rasayan", "market_cap_cr": 2000, "sector": "PESTICIDES"},
            {"symbol": "NAGARFERT", "name": "Nagarjuna Fertilizers", "market_cap_cr": 3000, "sector": "PESTICIDES"},
        ],
        "FERTILIZERS": [
            {"symbol": "KRISHANA", "name": "Krishana Phoschem", "market_cap_cr": 5000, "sector": "FERTILIZERS"},
            {"symbol": "MADRASFERT", "name": "Madras Fertilizers", "market_cap_cr": 2000, "sector": "FERTILIZERS"},
            {"symbol": "SOUTHERN", "name": "Southern Petrochemical", "market_cap_cr": 2000, "sector": "FERTILIZERS"},
        ],
        "SUGAR": [
            {"symbol": "SUGARMILL", "name": "Simbhaoli Sugars", "market_cap_cr": 3000, "sector": "SUGAR"},
            {"symbol": "UTTAMSUGAR", "name": "Uttam Sugar Mills", "market_cap_cr": 2000, "sector": "SUGAR"},
            {"symbol": "RANASUGAR", "name": "Rana Sugars", "market_cap_cr": 1000, "sector": "SUGAR"},
        ],
        "PACKAGING": [
            {"symbol": "MOLDTEK", "name": "Mold-Tek Packaging", "market_cap_cr": 5000, "sector": "PACKAGING"},
            {"symbol": "HCG", "name": "HealthCare Global", "market_cap_cr": 8000, "sector": "PACKAGING"},
        ],
        "LOGISTICS": [
            {"symbol": "VRLLOG", "name": "VRL Logistics", "market_cap_cr": 5000, "sector": "LOGISTICS"},
            {"symbol": "GATI", "name": "Gati", "market_cap_cr": 2000, "sector": "LOGISTICS"},
            {"symbol": "SAFEXPRESS", "name": "Safexpress", "market_cap_cr": 3000, "sector": "LOGISTICS"},
        ],
        "HOSPITALITY": [
            {"symbol": "EIHOTEL", "name": "EIH Hotels (Oberoi)", "market_cap_cr": 15000, "sector": "HOSPITALITY"},
            {"symbol": "ROYALE", "name": "Royale Hotels", "market_cap_cr": 500, "sector": "HOSPITALITY"},
        ],
        "PAPER": [
            {"symbol": "JKPAPER", "name": "JK Paper", "market_cap_cr": 10000, "sector": "PAPER"},
            {"symbol": "WESTCOAST", "name": "West Coast Paper Mills", "market_cap_cr": 5000, "sector": "PAPER"},
            {"symbol": "SESHPAPER", "name": "Seshasayee Paper", "market_cap_cr": 4000, "sector": "PAPER"},
            {"symbol": "ANDHRAPAPR", "name": "Andhra Paper", "market_cap_cr": 2000, "sector": "PAPER"},
        ],
        "ALCOHOLIC_BEVERAGES": [
            {"symbol": "SOMADIST", "name": "Som Distilleries", "market_cap_cr": 5000, "sector": "ALCOHOLIC_BEVERAGES"},
            {"symbol": "GLOBUSPR", "name": "Globus Spirits", "market_cap_cr": 4000, "sector": "ALCOHOLIC_BEVERAGES"},
            {"symbol": "TIL", "name": "TIL", "market_cap_cr": 2000, "sector": "ALCOHOLIC_BEVERAGES"},
        ],
        "TOBACCO": [
            {"symbol": "GODFRYPHLP", "name": "Godfrey Phillips India", "market_cap_cr": 10000, "sector": "TOBACCO"},
            {"symbol": "VSTIND", "name": "VST Industries", "market_cap_cr": 8000, "sector": "TOBACCO"},
            {"symbol": "NTCIND", "name": "NTC Industries", "market_cap_cr": 1000, "sector": "TOBACCO"},
        ],
    },
}


# =====================================================================
# BSE Small/Micro Cap Exclusive (not in NSE)
# =====================================================================

BSE_EXCLUSIVE = {
    "micro_cap": [
        {"symbol": "543210", "name": "Example Micro Cap", "market_cap_cr": 500, "sector": "IT_SERVICES"},
        # Add more BSE-exclusive symbols here
    ],
    "sme": [
        {"symbol": "SME123", "name": "SME Example", "market_cap_cr": 100, "sector": "MANUFACTURING"},
        # Add BSE SME platform symbols
    ],
}


# =====================================================================
# Commodity Universe - MCX & NCDEX
# =====================================================================

COMMODITY_UNIVERSE = {
    "MCX": {
        "BULLION": [
            {"symbol": "GOLD", "name": "Gold", "lot_size": 100, "tick_size": 1, "expiry_months": [2,4,6,8,10,12]},
            {"symbol": "GOLDM", "name": "Gold Mini", "lot_size": 10, "tick_size": 1, "expiry_months": [2,4,6,8,10,12]},
            {"symbol": "GOLDGUINEA", "name": "Gold Guinea", "lot_size": 8, "tick_size": 1, "expiry_months": [2,4,6,8,10,12]},
            {"symbol": "GOLDPETAL", "name": "Gold Petal", "lot_size": 1, "tick_size": 1, "expiry_months": [2,4,6,8,10,12]},
            {"symbol": "SILVER", "name": "Silver", "lot_size": 30, "tick_size": 1, "expiry_months": [3,5,7,9,12]},
            {"symbol": "SILVERM", "name": "Silver Mini", "lot_size": 5, "tick_size": 1, "expiry_months": [3,5,7,9,12]},
            {"symbol": "SILVERMIC", "name": "Silver Micro", "lot_size": 1, "tick_size": 1, "expiry_months": [3,5,7,9,12]},
        ],
        "ENERGY": [
            {"symbol": "CRUDEOIL", "name": "Crude Oil", "lot_size": 100, "tick_size": 1, "expiry_months": list(range(1,13))},
            {"symbol": "CRUDEOILM", "name": "Crude Oil Mini", "lot_size": 10, "tick_size": 1, "expiry_months": list(range(1,13))},
            {"symbol": "NATURALGAS", "name": "Natural Gas", "lot_size": 1250, "tick_size": 0.1, "expiry_months": list(range(1,13))},
        ],
        "BASE_METALS": [
            {"symbol": "COPPER", "name": "Copper", "lot_size": 2500, "tick_size": 0.05, "expiry_months": list(range(1,13))},
            {"symbol": "COPPERM", "name": "Copper Mini", "lot_size": 250, "tick_size": 0.05, "expiry_months": list(range(1,13))},
            {"symbol": "ALUMINIUM", "name": "Aluminium", "lot_size": 5000, "tick_size": 0.05, "expiry_months": list(range(1,13))},
            {"symbol": "ALUMINIUMM", "name": "Aluminium Mini", "lot_size": 500, "tick_size": 0.05, "expiry_months": list(range(1,13))},
            {"symbol": "ZINC", "name": "Zinc", "lot_size": 5000, "tick_size": 0.05, "expiry_months": list(range(1,13))},
            {"symbol": "ZINCM", "name": "Zinc Mini", "lot_size": 500, "tick_size": 0.05, "expiry_months": list(range(1,13))},
            {"symbol": "LEAD", "name": "Lead", "lot_size": 5000, "tick_size": 0.05, "expiry_months": list(range(1,13))},
            {"symbol": "LEADM", "name": "Lead Mini", "lot_size": 500, "tick_size": 0.05, "expiry_months": list(range(1,13))},
            {"symbol": "NICKEL", "name": "Nickel", "lot_size": 250, "tick_size": 0.05, "expiry_months": list(range(1,13))},
        ],
        "AGRICULTURAL": [
            {"symbol": "COTTON", "name": "Cotton", "lot_size": 25000, "tick_size": 10, "expiry_months": [1,3,5,7,9,11]},
            {"symbol": "CPO", "name": "Crude Palm Oil", "lot_size": 10, "tick_size": 0.1, "expiry_months": list(range(1,13))},
            {"symbol": "MENTHAOIL", "name": "Mentha Oil", "lot_size": 360, "tick_size": 0.1, "expiry_months": list(range(1,13))},
            {"symbol": "KAPAS", "name": "Kapas (Raw Cotton)", "lot_size": 20000, "tick_size": 10, "expiry_months": [1,3,5,7,9,11]},
        ],
    },
    "NCDEX": {
        "AGRICULTURAL": [
            {"symbol": "GUARSEED10", "name": "Guar Seed 10", "lot_size": 10, "tick_size": 1, "expiry_months": [1,2,3,4,5,6,7,8,9,10,11,12]},
            {"symbol": "GUARGUM5", "name": "Guar Gum 5", "lot_size": 5, "tick_size": 1, "expiry_months": [1,2,3,4,5,6,7,8,9,10,11,12]},
            {"symbol": "JEERA", "name": "Jeera (Cumin)", "lot_size": 15, "tick_size": 1, "expiry_months": [1,2,3,4,5,6,7,8,9,10,11,12]},
            {"symbol": "DHANIYA", "name": "Dhaniya (Coriander)", "lot_size": 10, "tick_size": 1, "expiry_months": [1,2,3,4,5,6,7,8,9,10,11,12]},
            {"symbol": "SOYBEAN", "name": "Soybean", "lot_size": 10, "tick_size": 1, "expiry_months": [1,2,3,4,5,6,7,8,9,10,11,12]},
            {"symbol": "RMSEED", "name": "R-Mustard Seed", "lot_size": 10, "tick_size": 1, "expiry_months": [1,2,3,4,5,6,7,8,9,10,11,12]},
            {"symbol": "CASTORSEED", "name": "Castor Seed", "lot_size": 10, "tick_size": 1, "expiry_months": [1,2,3,4,5,6,7,8,9,10,11,12]},
            {"symbol": "TURMERIC", "name": "Turmeric", "lot_size": 10, "tick_size": 1, "expiry_months": [1,2,3,4,5,6,7,8,9,10,11,12]},
            {"symbol": "CHILLI", "name": "Chilli", "lot_size": 10, "tick_size": 1, "expiry_months": [1,2,3,4,5,6,7,8,9,10,11,12]},
            {"symbol": "PEPPER", "name": "Pepper", "lot_size": 10, "tick_size": 1, "expiry_months": [1,2,3,4,5,6,7,8,9,10,11,12]},
            {"symbol": "CARDAMOM", "name": "Cardamom", "lot_size": 100, "tick_size": 1, "expiry_months": [1,2,3,4,5,6,7,8,9,10,11,12]},
        ],
        "ENERGY": [
            {"symbol": "CRUDEOIL", "name": "Crude Oil", "lot_size": 100, "tick_size": 1, "expiry_months": list(range(1,13))},
        ],
    },
    "ICEX": {
        "DIAMONDS": [
            {"symbol": "DIAMOND", "name": "Diamond", "lot_size": 1, "tick_size": 100, "expiry_months": [1,3,5,7,9,11]},
        ],
    },
}


# =====================================================================
# International Crypto Exchanges
# =====================================================================

CRYPTO_EXCHANGES = {
    "BINANCE": {
        "spot": ["BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT", "XRPUSDT", "ADAUSDT", "DOGEUSDT", "MATICUSDT", "DOTUSDT", "LTCUSDT", "LINKUSDT", "AVAXUSDT", "UNIUSDT", "ATOMUSDT", "ETCUSDT", "XLMUSDT", "BCHUSDT", "FILUSDT", "TRXUSDT", "APTUSDT", "ARBUSDT", "OPUSDT", "SUIUSDT", "SEIUSDT", "TIAUSDT"],
        "futures": ["BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT", "XRPUSDT", "ADAUSDT", "DOGEUSDT", "MATICUSDT", "DOTUSDT", "1000SHIBUSDT", "1000PEPEUSDT"],
        "options": ["BTCUSDT", "ETHUSDT"],
        "leverage_tokens": ["BTCDOWN", "BTCUP", "ETHDOWN", "ETHUP"],
    },
    "BYBIT": {
        "spot": ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "ADAUSDT", "DOGEUSDT"],
        "futures": ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "DOGEUSDT", "1000PEPEUSDT"],
        "options": ["BTCUSDT", "ETHUSDT"],
        "inverse_futures": ["BTCUSD", "ETHUSD"],
    },
    "OKX": {
        "spot": ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "ADAUSDT", "DOGEUSDT", "APTUSDT", "SUIUSDT", "SEIUSDT", "TIAUSDT"],
        "futures": ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "DOGEUSDT"],
        "options": ["BTCUSDT", "ETHUSDT"],
        "perp": ["BTCUSDT", "ETHUSDT", "SOLUSDT"],
    },
    "DERIBIT": {
        "options": ["BTC", "ETH"],
        "futures": ["BTC", "ETH"],
    },
    "DELTA": {
        "spot": ["BTCUSDT", "ETHUSDT", "SOLUSDT"],
        "futures": ["BTCUSDT", "ETHUSDT", "SOLUSDT", "BTCUSDT_PERP", "ETHUSDT_PERP"],
        "options": ["BTCUSDT", "ETHUSDT"],
    },
    "KRAKEN": {
        "spot": ["BTCUSD", "ETHUSD", "SOLUSD", "XRPUSD", "ADAUSD", "DOTUSD"],
        "futures": ["BTCUSD", "ETHUSD", "SOLUSD"],
    },
    "COINBASE": {
        "spot": ["BTCUSD", "ETHUSD", "SOLUSD", "XRPUSD", "ADAUSD"],
    },
    "KRAKEN_FUTURES": {
        "futures": ["PI_BTCUSD", "PI_ETHUSD", "PI_SOLUSD", "PI_XRPUSD"],
    },
    "BYBIT_FUTURES": {
        "futures": ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "DOGEUSDT"],
    },
    "OKX_FUTURES": {
        "futures": ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT"],
    },
    "DYDX": {
        "perp": ["BTCUSDT", "ETHUSDT", "SOLUSDT", "AVAXUSDT", "DOGEUSDT"],
    },
    "GMX": {
        "perp": ["BTCUSDT", "ETHUSDT", "SOLUSDT"],
    },
    "HYPERLIQUID": {
        "perp": ["BTCUSDT", "ETHUSDT", "SOLUSDT", "ARBUSDT", "OPUSDT", "TIAUSDT", "SEIUSDT"],
    },
    "AEVO": {
        "options": ["BTCUSDT", "ETHUSDT", "SOLUSDT"],
        "perp": ["BTCUSDT", "ETHUSDT", "SOLUSDT"],
    },
    "PARADIGM": {
        "options": ["BTCUSDT", "ETHUSDT"],
    },
}


# =====================================================================
# International Commodity Exchanges
# =====================================================================

INTERNATIONAL_COMMODITY_EXCHANGES = {
    "CME": {
        "futures": {
            "ENERGY": ["CL", "NG", "HO", "RB", "BZ"],  # Crude, NatGas, Heating Oil, Gasoline, Brent
            "METALS": ["GC", "SI", "HG", "PL", "PA"],  # Gold, Silver, Copper, Platinum, Palladium
            "AGRICULTURE": ["ZC", "ZW", "ZS", "ZM", "ZL", "KE", "GF", "HE", "LE"],  # Corn, Wheat, Soybeans, Meal, Oil, KC Wheat, Feeder Cattle, Lean Hogs, Live Cattle
            "FINANCIAL": ["ES", "NQ", "YM", "RTY", "ZB", "ZN", "ZF", "ZT", "GC", "SI"],  # E-mini S&P, Nasdaq, Dow, Russell, Bonds
        },
        "options": ["ES", "NQ", "CL", "GC", "ZC", "ZS", "ZW"],
    },
    "CBOT": {
        "futures": {
            "GRAINS": ["ZC", "ZW", "ZS", "ZM", "ZL"],  # Corn, Wheat, Soybeans, Meal, Oil
        },
    },
    "NYMEX": {
        "futures": {
            "ENERGY": ["CL", "NG", "HO", "RB", "BZ"],  # WTI Crude, NatGas, Heating Oil, Gasoline, Brent
        },
    },
    "COMEX": {
        "futures": {
            "METALS": ["GC", "SI", "HG", "PL", "PA"],  # Gold, Silver, Copper, Platinum, Palladium
        },
    },
    "LME": {
        "futures": {
            "BASE_METALS": ["CA", "AH", "NI", "PB", "ZN", "SN", "AL"],  # Copper, Aluminium, Nickel, Lead, Zinc, Tin
        },
    },
    "ICE": {
        "futures": {
            "ENERGY": ["B", "CT", "CC", "KC", "SB", "KC"],  # Brent, Cotton, Cocoa, Coffee, Sugar
            "FINANCIAL": ["DX", "EUR", "JPY", "GBP"],  # Dollar Index, FX
        },
    },
    "EUREX": {
        "futures": {
            "INDEX": ["FESX", "FVS", "FDAX", "FCPO", "FSTA"],  # Euro Stoxx, VSTOXX, DAX, CAC, Swiss
            "INTEREST_RATE": ["FGBL", "FGBM", "FGBS", "FGBX", "FEUB", "FEUL"],  # Bund, Bobl, Schatz, Buxl, Euro-Bund, Euro-Bobl
            "EQUITY": ["FDXS", "FDXM", "FDXL"],  # STOXX Europe 600
        },
        "options": ["OESX", "ODAX", "OGBL"],
    },
    "SGX": {
        "futures": {
            "INDEX": ["CN", "TW", "IN", "NK", "JP"],  # China A50, Taiwan, India Nifty 50, Nikkei, JPY
            "COMMODITY": ["FE", "IO", "RB"],  # Iron Ore, Rebar
        },
    },
    "HKEX": {
        "futures": {
            "INDEX": ["HSI", "MHI", "HSCEI"],  # Hang Seng, Mini HSI, HSCEI
            "EQUITY": ["SINGLE_STOCK_FUTURES"],  # Individual stocks
        },
        "options": ["HSI", "HSCEI"],
    },
    "SGX_NIFTY": {
        "futures": ["SGX_NIFTY"],  # SGX Nifty 50
    },
    "FTX": {
        "spot": ["BTCUSD", "ETHUSD", "SOLUSD"],  # Historical - FTX collapsed
    },
}


# =====================================================================
# Forex Pairs
# =====================================================================

FOREX_PAIRS = {
    "MAJORS": [
        "EURUSD", "GBPUSD", "USDJPY", "USDCHF", "USDCAD", "AUDUSD", "NZDUSD",
    ],
    "CROSSES": [
        "EURGBP", "EURJPY", "GBPJPY", "CHFJPY", "CADJPY", "AUDJPY", "NZDJPY",
        "EURCHF", "EURCAD", "AUDCAD", "NZDCAD", "GBPCHF", "GBPCAD", "GBPAUD",
        "EURAUD", "EURNZD", "GBPNZD", "AUDNZD", "CADCHF", "AUDCHF",
    ],
    "EXOTICS": [
        "USDINR", "USDCNH", "USDHKD", "USDSGD", "USDTHB", "USDMXN", "USDZAR",
        "USDTRY", "USDBRL", "USDRUB", "USDPLN", "USDHUF", "USDCZK", "USDILS",
        "EURINR", "GBPINR", "JPYINR",
    ],
    "CRYPTO_FOREX": [
        "BTCUSD", "ETHUSD", "SOLUSD", "BTCUSDT", "ETHUSDT",
    ],
}


# =====================================================================
# US Equities (for IBKR/Alpaca integration)
# =====================================================================

US_EQUITY_UNIVERSE = {
    "large_cap": [
        {"symbol": "AAPL", "name": "Apple", "sector": "TECHNOLOGY", "market_cap_b": 3000},
        {"symbol": "MSFT", "name": "Microsoft", "sector": "TECHNOLOGY", "market_cap_b": 2800},
        {"symbol": "GOOGL", "name": "Alphabet", "sector": "TECHNOLOGY", "market_cap_b": 1800},
        {"symbol": "AMZN", "name": "Amazon", "sector": "CONSUMER_CYCLICAL", "market_cap_b": 1500},
        {"symbol": "NVDA", "name": "NVIDIA", "sector": "TECHNOLOGY", "market_cap_b": 2200},
        {"symbol": "TSLA", "name": "Tesla", "sector": "AUTOMOBILE", "market_cap_b": 800},
        {"symbol": "META", "name": "Meta Platforms", "sector": "COMMUNICATION_SERVICES", "market_cap_b": 900},
        {"symbol": "BRK.B", "name": "Berkshire Hathaway", "sector": "FINANCIAL_SERVICES", "market_cap_b": 800},
        {"symbol": "LLY", "name": "Eli Lilly", "sector": "HEALTHCARE", "market_cap_b": 600},
        {"symbol": "JPM", "name": "JPMorgan Chase", "sector": "FINANCIAL_SERVICES", "market_cap_b": 500},
        {"symbol": "V", "name": "Visa", "sector": "FINANCIAL_SERVICES", "market_cap_b": 500},
        {"symbol": "UNH", "name": "UnitedHealth", "sector": "HEALTHCARE", "market_cap_b": 450},
        {"symbol": "XOM", "name": "Exxon Mobil", "sector": "ENERGY", "market_cap_b": 450},
        {"symbol": "MA", "name": "Mastercard", "sector": "FINANCIAL_SERVICES", "market_cap_b": 400},
        {"symbol": "HD", "name": "Home Depot", "sector": "CONSUMER_CYCLICAL", "market_cap_b": 350},
        {"symbol": "PG", "name": "Procter & Gamble", "sector": "CONSUMER_DEFENSIVE", "market_cap_b": 350},
        {"symbol": "AVGO", "name": "Broadcom", "sector": "TECHNOLOGY", "market_cap_b": 600},
        {"symbol": "COST", "name": "Costco", "sector": "CONSUMER_DEFENSIVE", "market_cap_b": 300},
        {"symbol": "ASML", "name": "ASML Holding", "sector": "TECHNOLOGY", "market_cap_b": 300},
        {"symbol": "ADBE", "name": "Adobe", "sector": "TECHNOLOGY", "market_cap_b": 280},
        {"symbol": "NFLX", "name": "Netflix", "sector": "COMMUNICATION_SERVICES", "market_cap_b": 250},
    ],
    "mid_cap": [
        {"symbol": "AMD", "name": "Advanced Micro Devices", "sector": "TECHNOLOGY", "market_cap_b": 200},
        {"symbol": "CRM", "name": "Salesforce", "sector": "TECHNOLOGY", "market_cap_b": 200},
        {"symbol": "INTC", "name": "Intel", "sector": "TECHNOLOGY", "market_cap_b": 150},
        {"symbol": "PYPL", "name": "PayPal", "sector": "FINANCIAL_SERVICES", "market_cap_b": 80},
        {"symbol": "SQ", "name": "Block (Square)", "sector": "FINANCIAL_SERVICES", "market_cap_b": 50},
        {"symbol": "COIN", "name": "Coinbase", "sector": "FINANCIAL_SERVICES", "market_cap_b": 40},
        {"symbol": "MSTR", "name": "MicroStrategy", "sector": "TECHNOLOGY", "market_cap_b": 30},
        {"symbol": "MARA", "name": "Marathon Digital", "sector": "TECHNOLOGY", "market_cap_b": 5},
        {"symbol": "RIOT", "name": "Riot Platforms", "sector": "TECHNOLOGY", "market_cap_b": 3},
    ],
    "growth_stocks": [
        {"symbol": "PLTR", "name": "Palantir", "sector": "TECHNOLOGY"},
        {"symbol": "SNOW", "name": "Snowflake", "sector": "TECHNOLOGY"},
        {"symbol": "DDOG", "name": "Datadog", "sector": "TECHNOLOGY"},
        {"symbol": "CRWD", "name": "CrowdStrike", "sector": "TECHNOLOGY"},
        {"symbol": "ZS", "name": "Zscaler", "sector": "TECHNOLOGY"},
        {"symbol": "OKTA", "name": "Okta", "sector": "TECHNOLOGY"},
        {"symbol": "NET", "name": "Cloudflare", "sector": "TECHNOLOGY"},
        {"symbol": "TEAM", "name": "Atlassian", "sector": "TECHNOLOGY"},
        {"symbol": "ROKU", "name": "Roku", "sector": "COMMUNICATION_SERVICES"},
        {"symbol": "RBLX", "name": "Roblox", "sector": "COMMUNICATION_SERVICES"},
        {"symbol": "U", "name": "Unity", "sector": "TECHNOLOGY"},
        {"symbol": "APP", "name": "AppLovin", "sector": "TECHNOLOGY"},
        {"symbol": "TTD", "name": "Trade Desk", "sector": "TECHNOLOGY"},
        {"symbol": "RIVN", "name": "Rivian", "sector": "AUTOMOBILE"},
        {"symbol": "LCID", "name": "Lucid", "sector": "AUTOMOBILE"},
        {"symbol": "NIO", "name": "NIO", "sector": "AUTOMOBILE"},
        {"symbol": "XPEV", "name": "XPeng", "sector": "AUTOMOBILE"},
        {"symbol": "LI", "name": "Li Auto", "sector": "AUTOMOBILE"},
    ],
    "crypto_related": [
        {"symbol": "COIN", "name": "Coinbase", "sector": "FINANCIAL_SERVICES"},
        {"symbol": "MSTR", "name": "MicroStrategy", "sector": "TECHNOLOGY"},
        {"symbol": "MARA", "name": "Marathon Digital", "sector": "TECHNOLOGY"},
        {"symbol": "RIOT", "name": "Riot Platforms", "sector": "TECHNOLOGY"},
        {"symbol": "HUT", "name": "Hut 8 Mining", "sector": "TECHNOLOGY"},
        {"symbol": "CLSK", "name": "CleanSpark", "sector": "TECHNOLOGY"},
        {"symbol": "BITF", "name": "Bitfarms", "sector": "TECHNOLOGY"},
    ],
}


# =====================================================================
# Helper Functions
# =====================================================================

def get_all_nse_symbols(market_caps: List[str] = None) -> List[str]:
    """Get all NSE symbols for given market cap categories"""
    if market_caps is None:
        market_caps = ["large_cap", "mid_cap", "small_cap"]
    
    symbols = []
    for mc in market_caps:
        if mc in INDIAN_EQUITY_UNIVERSE:
            for sector, stocks in INDIAN_EQUITY_UNIVERSE[mc].items():
                symbols.extend([s["symbol"] for s in stocks])
    return list(set(symbols))


def get_symbols_by_sector(sector: str, market_caps: List[str] = None) -> List[str]:
    """Get symbols for a specific sector"""
    if market_caps is None:
        market_caps = ["large_cap", "mid_cap", "small_cap"]
    
    symbols = []
    for mc in market_caps:
        if mc in INDIAN_EQUITY_UNIVERSE and sector in INDIAN_EQUITY_UNIVERSE[mc]:
            symbols.extend([s["symbol"] for s in INDIAN_EQUITY_UNIVERSE[mc][sector]])
    return list(set(symbols))


def get_all_binance_futures_symbols() -> List[str]:
    """Get all Binance futures symbols"""
    symbols = set()
    for exchange_data in CRYPTO_EXCHANGES.values():
        if "futures" in exchange_data:
            symbols.update(exchange_data["futures"])
        if "perp" in exchange_data:
            symbols.update(exchange_data["perp"])
        if "inverse_futures" in exchange_data:
            symbols.update(exchange_data["inverse_futures"])
    return list(symbols)


def get_all_crypto_spot_symbols() -> List[str]:
    """Get all crypto spot symbols across exchanges"""
    symbols = set()
    for exchange_data in CRYPTO_EXCHANGES.values():
        if "spot" in exchange_data:
            symbols.update(exchange_data["spot"])
    return list(symbols)


def get_mcx_symbols() -> List[str]:
    """Get all MCX symbols"""
    symbols = []
    for category, contracts in COMMODITY_UNIVERSE["MCX"].items():
        symbols.extend([c["symbol"] for c in contracts])
    return symbols


def get_ncdex_symbols() -> List[str]:
    """Get all NCDEX symbols"""
    symbols = []
    for category, contracts in COMMODITY_UNIVERSE["NCDEX"].items():
        symbols.extend([c["symbol"] for c in contracts])
    return symbols


def get_all_commodity_symbols() -> Dict[str, List[str]]:
    """Get all commodity symbols by exchange"""
    return {
        "MCX": get_mcx_symbols(),
        "NCDEX": get_ncdex_symbols(),
    }


def get_all_forex_pairs() -> List[str]:
    """Get all forex pairs"""
    pairs = []
    for category, pairs_list in FOREX_PAIRS.items():
        pairs.extend(pairs_list)
    return pairs


def get_universe_summary() -> Dict:
    """Get summary of all universes"""
    return {
        "indian_equity": {
            "large_cap": sum(len(stocks) for sector, stocks in INDIAN_EQUITY_UNIVERSE["large_cap"].items()),
            "mid_cap": sum(len(stocks) for sector, stocks in INDIAN_EQUITY_UNIVERSE["mid_cap"].items()),
            "small_cap": sum(len(stocks) for sector, stocks in INDIAN_EQUITY_UNIVERSE["small_cap"].items()),
            "total_sectors": len(set().union(*[INDIAN_EQUITY_UNIVERSE[mc].keys() for mc in INDIAN_EQUITY_UNIVERSE])),
        },
        "crypto": {
            "exchanges": len(CRYPTO_EXCHANGES),
            "spot_symbols": len(get_all_crypto_spot_symbols()),
            "futures_symbols": len(get_all_binance_futures_symbols()),
        },
        "commodity": {
            "exchanges": len(COMMODITY_UNIVERSE),
            "mcx_symbols": len(get_mcx_symbols()),
            "ncdex_symbols": len(get_ncdex_symbols()),
        },
        "forex": {
            "total_pairs": len(get_all_forex_pairs()),
        },
        "us_equity": {
            "large_cap": len(US_EQUITY_UNIVERSE["large_cap"]),
            "mid_cap": len(US_EQUITY_UNIVERSE["mid_cap"]),
            "growth": len(US_EQUITY_UNIVERSE["growth_stocks"]),
            "crypto_related": len(US_EQUITY_UNIVERSE["crypto_related"]),
        },
    }


def export_universe_to_json(filepath: str):
    """Export all universe definitions to JSON"""
    data = {
        "indian_equity": INDIAN_EQUITY_UNIVERSE,
        "bse_exclusive": BSE_EXCLUSIVE,
        "commodity": COMMODITY_UNIVERSE,
        "crypto_exchanges": CRYPTO_EXCHANGES,
        "international_commodity": INTERNATIONAL_COMMODITY_EXCHANGES,
        "forex": FOREX_PAIRS,
        "us_equity": US_EQUITY_UNIVERSE,
        "metadata": {
            "generated_at": str(datetime.now()),
            "version": "1.0",
        }
    }
    
    with open(filepath, 'w') as f:
        json.dump(data, f, indent=2, default=str)
    
    print(f"Exported universe definitions to {filepath}")


from datetime import datetime


if __name__ == "__main__":
    # Print summary
    summary = get_universe_summary()
    print(json.dumps(summary, indent=2))
    
    # Export to file
    export_universe_to_json("data/universe_definitions.json")
    
    # Print some examples
    print("\n=== Sample Large Cap Banking ===")
    for s in INDIAN_EQUITY_UNIVERSE["large_cap"]["BANKING"][:5]:
        print(f"  {s['symbol']}: {s['name']} (₹{s['market_cap_cr']} Cr)")
    
    print("\n=== Sample MCX Commodities ===")
    for cat, contracts in COMMODITY_UNIVERSE["MCX"].items():
        print(f"  {cat}: {[c['symbol'] for c in contracts[:3]]}...")
    
    print("\n=== Binance Futures Sample ===")
    print(f"  {get_all_binance_futures_symbols()[:10]}")
    
    print("\n=== Forex Majors ===")
    print(f"  {FOREX_PAIRS['MAJORS']}")