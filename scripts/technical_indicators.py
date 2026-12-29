#!/usr/bin/env python3
"""
Technical Indicators Pipeline

Vectorized technical indicators using TA-Lib wrapped with Polars for performance.
Supports 50+ indicators across trend, momentum, volatility, volume categories.
"""

import polars as pl
import numpy as np
import talib
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass
from enum import Enum
import warnings

# Suppress TA-Lib warnings
warnings.filterwarnings("ignore", category=UserWarning, module="talib")


class IndicatorCategory(Enum):
    TREND = "trend"
    MOMENTUM = "momentum"
    VOLATILITY = "volatility"
    VOLUME = "volume"
    PATTERN = "pattern"


@dataclass
class IndicatorConfig:
    name: str
    category: IndicatorCategory
    params: Dict
    output_columns: List[str]
    description: str


# =============================================================================
# INDICATOR REGISTRY - All 50+ indicators defined here
# =============================================================================

INDICATOR_REGISTRY: Dict[str, IndicatorConfig] = {
    # ==================== TREND INDICATORS ====================
    "SMA": IndicatorConfig(
        name="SMA",
        category=IndicatorCategory.TREND,
        params={"timeperiod": 20},
        output_columns=["SMA_20"],
        description="Simple Moving Average"
    ),
    "SMA_50": IndicatorConfig(
        name="SMA_50",
        category=IndicatorCategory.TREND,
        params={"timeperiod": 50},
        output_columns=["SMA_50"],
        description="Simple Moving Average 50"
    ),
    "SMA_200": IndicatorConfig(
        name="SMA_200",
        category=IndicatorCategory.TREND,
        params={"timeperiod": 200},
        output_columns=["SMA_200"],
        description="Simple Moving Average 200"
    ),
    "EMA_9": IndicatorConfig(
        name="EMA_9",
        category=IndicatorCategory.TREND,
        params={"timeperiod": 9},
        output_columns=["EMA_9"],
        description="Exponential Moving Average 9"
    ),
    "EMA_21": IndicatorConfig(
        name="EMA_21",
        category=IndicatorCategory.TREND,
        params={"timeperiod": 21},
        output_columns=["EMA_21"],
        description="Exponential Moving Average 21"
    ),
    "EMA_50": IndicatorConfig(
        name="EMA_50",
        category=IndicatorCategory.TREND,
        params={"timeperiod": 50},
        output_columns=["EMA_50"],
        description="Exponential Moving Average 50"
    ),
    "MACD": IndicatorConfig(
        name="MACD",
        category=IndicatorCategory.TREND,
        params={"fastperiod": 12, "slowperiod": 26, "signalperiod": 9},
        output_columns=["MACD", "MACD_SIGNAL", "MACD_HIST"],
        description="Moving Average Convergence Divergence"
    ),
    "ADX": IndicatorConfig(
        name="ADX",
        category=IndicatorCategory.TREND,
        params={"timeperiod": 14},
        output_columns=["ADX"],
        description="Average Directional Index"
    ),
    "ADX_14": IndicatorConfig(
        name="ADX_14",
        category=IndicatorCategory.TREND,
        params={"timeperiod": 14},
        output_columns=["ADX_14"],
        description="Average Directional Index 14"
    ),
    "SUPER_TREND": IndicatorConfig(
        name="SUPER_TREND",
        category=IndicatorCategory.TREND,
        params={"period": 10, "multiplier": 3.0},
        output_columns=["SUPER_TREND", "SUPER_TREND_DIR"],
        description="Supertrend Indicator"
    ),
    "PARABOLIC_SAR": IndicatorConfig(
        name="PARABOLIC_SAR",
        category=IndicatorCategory.TREND,
        params={"acceleration": 0.02, "maximum": 0.2},
        output_columns=["SAR"],
        description="Parabolic SAR"
    ),
    "ICHIMOKU": IndicatorConfig(
        name="ICHIMOKU",
        category=IndicatorCategory.TREND,
        params={"tenkan": 9, "kijun": 26, "senkou_b": 52},
        output_columns=["TENKAN", "KIJUN", "SENKOU_A", "SENKOU_B", "CHIKOU"],
        description="Ichimoku Cloud"
    ),
    "AROON": IndicatorConfig(
        name="AROON",
        category=IndicatorCategory.TREND,
        params={"timeperiod": 14},
        output_columns=["AROON_UP", "AROON_DOWN", "AROON_OSC"],
        description="Aroon Indicator"
    ),
    "TRIX": IndicatorConfig(
        name="TRIX",
        category=IndicatorCategory.TREND,
        params={"timeperiod": 14},
        output_columns=["TRIX"],
        description="Triple Exponential Average"
    ),

    # ==================== MOMENTUM INDICATORS ====================
    "RSI_14": IndicatorConfig(
        name="RSI_14",
        category=IndicatorCategory.MOMENTUM,
        params={"timeperiod": 14},
        output_columns=["RSI_14"],
        description="Relative Strength Index 14"
    ),
    "RSI_2": IndicatorConfig(
        name="RSI_2",
        category=IndicatorCategory.MOMENTUM,
        params={"timeperiod": 2},
        output_columns=["RSI_2"],
        description="RSI 2-period for mean reversion"
    ),
    "STOCH_RSI": IndicatorConfig(
        name="STOCH_RSI",
        category=IndicatorCategory.MOMENTUM,
        params={"timeperiod": 14, "fastk_period": 14, "fastd_period": 3, "fastd_matype": 0},
        output_columns=["STOCH_RSI_K", "STOCH_RSI_D"],
        description="Stochastic RSI"
    ),
    "CCI": IndicatorConfig(
        name="CCI",
        category=IndicatorCategory.MOMENTUM,
        params={"timeperiod": 20},
        output_columns=["CCI_20"],
        description="Commodity Channel Index"
    ),
    "MFI": IndicatorConfig(
        name="MFI",
        category=IndicatorCategory.MOMENTUM,
        params={"timeperiod": 14},
        output_columns=["MFI_14"],
        description="Money Flow Index"
    ),
    "WILLR": IndicatorConfig(
        name="WILLR",
        category=IndicatorCategory.MOMENTUM,
        params={"timeperiod": 14},
        output_columns=["WILLR_14"],
        description="Williams %R"
    ),
    "ROC": IndicatorConfig(
        name="ROC",
        category=IndicatorCategory.MOMENTUM,
        params={"timeperiod": 12},
        output_columns=["ROC_12"],
        description="Rate of Change"
    ),
    "MOM": IndicatorConfig(
        name="MOM",
        category=IndicatorCategory.MOMENTUM,
        params={"timeperiod": 10},
        output_columns=["MOM_10"],
        description="Momentum"
    ),
    "ULTOSC": IndicatorConfig(
        name="ULTOSC",
        category=IndicatorCategory.MOMENTUM,
        params={"timeperiod1": 7, "timeperiod2": 14, "timeperiod3": 28},
        output_columns=["ULTOSC"],
        description="Ultimate Oscillator"
    ),
    "STOCH": IndicatorConfig(
        name="STOCH",
        category=IndicatorCategory.MOMENTUM,
        params={"fastk_period": 14, "slowk_period": 3, "slowk_matype": 0, "slowd_period": 3, "slowd_matype": 0},
        output_columns=["STOCH_K", "STOCH_D"],
        description="Stochastic Oscillator"
    ),

    # ==================== VOLATILITY INDICATORS ====================
    "BBANDS": IndicatorConfig(
        name="BBANDS",
        category=IndicatorCategory.VOLATILITY,
        params={"timeperiod": 20, "nbdevup": 2, "nbdevdn": 2, "matype": 0},
        output_columns=["BB_UPPER", "BB_MIDDLE", "BB_LOWER", "BB_WIDTH", "BB_PCT"],
        description="Bollinger Bands"
    ),
    "KC": IndicatorConfig(
        name="KELTNER_CHANNELS",
        category=IndicatorCategory.VOLATILITY,
        params={"timeperiod": 20, "multiplier": 2.0},
        output_columns=["KC_UPPER", "KC_MIDDLE", "KC_LOWER", "KC_WIDTH"],
        description="Keltner Channels"
    ),
    "DONCHIAN": IndicatorConfig(
        name="DONCHIAN",
        category=IndicatorCategory.VOLATILITY,
        params={"timeperiod": 20},
        output_columns=["DC_UPPER", "DC_LOWER", "DC_MIDDLE", "DC_WIDTH"],
        description="Donchian Channels"
    ),
    "ATR": IndicatorConfig(
        name="ATR",
        category=IndicatorCategory.VOLATILITY,
        params={"timeperiod": 14},
        output_columns=["ATR_14"],
        description="Average True Range"
    ),
    "NATR": IndicatorConfig(
        name="NATR",
        category=IndicatorCategory.VOLATILITY,
        params={"timeperiod": 14},
        output_columns=["NATR_14"],
        description="Normalized ATR"
    ),
    "HIST_VOL": IndicatorConfig(
        name="HISTORICAL_VOLATILITY",
        category=IndicatorCategory.VOLATILITY,
        params={"timeperiod": 20, "annualize": True},
        output_columns=["HIST_VOL_20"],
        description="Historical Volatility"
    ),

    # ==================== VOLUME INDICATORS ====================
    "OBV": IndicatorConfig(
        name="OBV",
        category=IndicatorCategory.VOLUME,
        params={},
        output_columns=["OBV"],
        description="On Balance Volume"
    ),
    "VWAP": IndicatorConfig(
        name="VWAP",
        category=IndicatorCategory.VOLUME,
        params={"anchor": "session"},
        output_columns=["VWAP", "VWAP_UPPER", "VWAP_LOWER"],
        description="Volume Weighted Average Price"
    ),
    "ANCHORED_VWAP": IndicatorConfig(
        name="ANCHORED_VWAP",
        category=IndicatorCategory.VOLUME,
        params={"anchor": "session"},
        output_columns=["AVWAP"],
        description="Anchored VWAP"
    ),
    "VOLUME_PROFILE": IndicatorConfig(
        name="VOLUME_PROFILE",
        category=IndicatorCategory.VOLUME,
        params={"bins": 50},
        output_columns=["VP_HVN", "VP_LVN", "VPOC"],
        description="Volume Profile (HVNs, LVNs, POC)"
    ),
    "VOLUME_RATIO": IndicatorConfig(
        name="VOLUME_RATIO",
        category=IndicatorCategory.VOLUME,
        params={"short_window": 5, "long_window": 20},
        output_columns=["VOL_RATIO"],
        description="Volume Ratio (Short/Long MA)"
    ),
    "MFI": IndicatorConfig(
        name="MFI",
        category=IndicatorCategory.VOLUME,
        params={"timeperiod": 14},
        output_columns=["MFI_14"],
        description="Money Flow Index"
    ),
    "CMF": IndicatorConfig(
        name="CMF",
        category=IndicatorCategory.VOLUME,
        params={"timeperiod": 20},
        output_columns=["CMF_20"],
        description="Chaikin Money Flow"
    ),
    "FI": IndicatorConfig(
        name="FORCE_INDEX",
        category=IndicatorCategory.VOLUME,
        params={"timeperiod": 13},
        output_columns=["FI_13"],
        description="Force Index"
    ),
    "EMV": IndicatorConfig(
        name="EASE_OF_MOVEMENT",
        category=IndicatorCategory.VOLUME,
        params={"timeperiod": 14},
        output_columns=["EMV_14"],
        description="Ease of Movement"
    ),

    # ==================== PATTERN / OTHER ====================
    "PIVOT_POINTS": IndicatorConfig(
        name="PIVOT_POINTS",
        category=IndicatorCategory.PATTERN,
        params={},
        output_columns=["PP", "R1", "R2", "R3", "S1", "S2", "S3"],
        description="Pivot Points (Standard)"
    ),
    "FIB_RETRACEMENT": IndicatorConfig(
        name="FIB_RETRACEMENT",
        category=IndicatorCategory.PATTERN,
        params={"lookback": 100},
        output_columns=["FIB_0", "FIB_236", "FIB_382", "FIB_500", "FIB_618", "FIB_786", "FIB_100"],
        description="Fibonacci Retracement Levels"
    ),
    "SUPPORT_RESISTANCE": IndicatorConfig(
        name="SUPPORT_RESISTANCE",
        category=IndicatorCategory.PATTERN,
        params={"window": 20, "min_touches": 2},
        output_columns=["RESISTANCE", "SUPPORT", "TOUCHES_R", "TOUCHES_S"],
        description="Dynamic Support/Resistance"
    ),
    "ZIGZAG": IndicatorConfig(
        name="ZIGZAG",
        category=IndicatorCategory.PATTERN,
        params={"deviation": 5.0},
        output_columns=["ZZ_PEAKS", "ZZ_TROUGHS"],
        description="ZigZag Peak/Trough Detection"
    ),
}


# =============================================================================
# INDICATOR ENGINE - Main computation class
# =============================================================================

class TechnicalIndicatorEngine:
    """
    Vectorized technical indicator computation using TA-Lib + Polars.
    Optimized for batch processing of OHLCV data.
    """
    
    def __init__(self):
        self.registry = INDICATOR_REGISTRY
        self._validate_talib()
    
    def _validate_talib(self):
        """Verify TA-Lib is working"""
        try:
            test = np.array([1.0, 2.0, 3.0, 4.0, 5.0])
            talib.SMA(test, timeperiod=3)
        except Exception as e:
            raise RuntimeError(f"TA-Lib not working: {e}")
    
    def compute_all(self, df: pl.DataFrame, indicators: List[str] = None) -> pl.DataFrame:
        """
        Compute all requested indicators on a Polars DataFrame.
        
        Args:
            df: Polars DataFrame with columns: open, high, low, close, volume, timestamp
            indicators: List of indicator names from registry (None = all)
            
        Returns:
            DataFrame with original columns + indicator columns
        """
        if indicators is None:
            indicators = list(self.registry.keys())
        
        # Convert to numpy arrays for TA-Lib (much faster)
        o = df["open"].to_numpy()
        h = df["high"].to_numpy()
        l = df["low"].to_numpy()
        c = df["close"].to_numpy()
        v = df["volume"].to_numpy()
        
        # Prepare result dictionary
        result_cols = {}
        
        for indicator_name in indicators:
            if indicator_name not in self.registry:
                print(f"Warning: Unknown indicator '{indicator_name}', skipping")
                continue
            
            config = self.registry[indicator_name]
            try:
                outputs = self._compute_indicator(config, o, h, l, c, v)
                for col_name, values in zip(config.output_columns, outputs):
                    result_cols[col_name] = values
            except Exception as e:
                print(f"Error computing {indicator_name}: {e}")
                # Fill with NaN
                for col in config.output_columns:
                    result_cols[col] = np.full(len(c), np.nan)
        
        # Add computed columns to DataFrame
        for col_name, values in result_cols.items():
            df = df.with_columns(pl.Series(col_name, values))
        
        return df
    
    def _compute_indicator(self, config: IndicatorConfig, o, h, l, c, v) -> List[np.ndarray]:
        """Dispatch to appropriate TA-Lib function"""
        name = config.name
        params = config.params
        
        # ==================== TREND ====================
        if name in ["SMA", "SMA_50", "SMA_200"]:
            period = params.get("timeperiod", 20)
            out = talib.SMA(config.output_columns[0].split("_")[-1] if "_" in config.output_columns[0] else c, timeperiod=params.get("timeperiod", 20))
            return [out]
        
        if name == "EMA_9":
            return [talib.EMA(c, timeperiod=9)]
        if name == "EMA_21":
            return [talib.EMA(c, timeperiod=21)]
        if name == "EMA_50":
            return [talib.EMA(c, timeperiod=50)]
        
        if name == "MACD":
            fast, slow, signal = params["fastperiod"], params["slowperiod"], params["signalperiod"]
            macd, signal, hist = talib.MACD(c, fastperiod=fast, slowperiod=slow, signalperiod=signal)
            return [macd, signal, hist]
        
        if name in ["ADX", "ADX_14"]:
            return [talib.ADX(h, l, c, timeperiod=params.get("timeperiod", 14))]
        
        if name == "SUPER_TREND":
            return self._supertrend(h, l, c, params.get("period", 10), params.get("multiplier", 3.0))
        
        if name == "PARABOLIC_SAR":
            return [talib.SAR(h, l, acceleration=params.get("acceleration", 0.02), maximum=params.get("maximum", 0.2))]
        
        if name == "ICHIMOKU":
            return self._ichimoku(h, l, c, params.get("tenkan", 9), params.get("kijun", 26), params.get("senkou_b", 52))
        
        if name == "AROON":
            up, down = talib.AROON(h, l, timeperiod=params.get("timeperiod", 14))
            osc = up - down
            return [up, down, osc]
        
        if name == "TRIX":
            return [talib.TRIX(c, timeperiod=params.get("timeperiod", 14))]
        
        # ==================== MOMENTUM ====================
        if name == "RSI_14":
            return [talib.RSI(c, timeperiod=14)]
        if name == "RSI_2":
            return [talib.RSI(c, timeperiod=2)]
        if name == "STOCH_RSI":
            fastk, fastd = talib.STOCHRSI(c, timeperiod=params.get("timeperiod", 14), 
                                           fastk_period=params.get("fastk_period", 14),
                                           fastd_period=params.get("fastd_period", 3),
                                           fastd_matype=params.get("fastd_matype", 0))
            return [fastk, fastd]
        if name == "CCI":
            return [talib.CCI(h, l, c, timeperiod=params.get("timeperiod", 20))]
        if name == "MFI":
            return [talib.MFI(h, l, c, v, timeperiod=params.get("timeperiod", 14))]
        if name == "WILLR":
            return [talib.WILLR(h, l, c, timeperiod=params.get("timeperiod", 14))]
        if name == "ROC":
            return [talib.ROC(c, timeperiod=params.get("timeperiod", 12))]
        if name == "MOM":
            return [talib.MOM(c, timeperiod=params.get("timeperiod", 10))]
        if name == "ULTOSC":
            return [talib.ULTOSC(h, l, c, 
                                  timeperiod1=params.get("timeperiod1", 7),
                                  timeperiod2=params.get("timeperiod2", 14),
                                  timeperiod3=params.get("timeperiod3", 28))]
        if name == "STOCH":
            slowk, slowd = talib.STOCH(h, l, c,
                                        fastk_period=params.get("fastk_period", 14),
                                        slowk_period=params.get("slowk_period", 3),
                                        slowk_matype=params.get("slowk_matype", 0),
                                        slowd_period=params.get("slowd_period", 3),
                                        slowd_matype=params.get("slowd_matype", 0))
            return [slowk, slowd]
        
        # ==================== VOLATILITY ====================
        if name == "BBANDS":
            upper, middle, lower = talib.BBANDS(c, 
                                                  timeperiod=params.get("timeperiod", 20),
                                                  nbdevup=params.get("nbdevup", 2),
                                                  nbdevdn=params.get("nbdevdn", 2),
                                                  matype=params.get("matype", 0))
            width = (upper - lower) / middle * 100
            pct = (c - lower) / (upper - lower) * 100
            return [upper, middle, lower, width, pct]
        
        if name == "KELTNER_CHANNELS":
            return self._keltner_channels(h, l, c, params.get("timeperiod", 20), params.get("multiplier", 2.0))
        
        if name == "DONCHIAN":
            return self._donchian_channels(h, l, params.get("timeperiod", 20))
        
        if name == "ATR":
            return [talib.ATR(h, l, c, timeperiod=params.get("timeperiod", 14))]
        
        if name == "NATR":
            return [talib.NATR(h, l, c, timeperiod=params.get("timeperiod", 14))]
        
        if name == "HISTORICAL_VOLATILITY":
            return [self._historical_volatility(c, params.get("timeperiod", 20), params.get("annualize", True))]
        
        # ==================== VOLUME ====================
        if name == "OBV":
            return [talib.OBV(c, v)]
        if name == "VWAP":
            return self._vwap(h, l, c, v)
        if name == "ANCHORED_VWAP":
            return self._anchored_vwap(h, l, c, v)
        if name == "VOLUME_PROFILE":
            return self._volume_profile(c, v, params.get("bins", 50))
        if name == "VOLUME_RATIO":
            return [self._volume_ratio(v, params.get("short_window", 5), params.get("long_window", 20))]
        if name == "MFI":
            return [talib.MFI(h, l, c, v, timeperiod=params.get("timeperiod", 14))]
        if name == "CMF":
            return [talib.ADOSC(h, l, c, v, fastperiod=3, slowperiod=10)]
        if name == "FORCE_INDEX":
            return [talib.FORCEINDEX(c, v, timeperiod=params.get("timeperiod", 13))]
        if name == "EASE_OF_MOVEMENT":
            return [talib.EMV(h, l, c, v, timeperiod=params.get("timeperiod", 14))]
        
        # ==================== PATTERN ====================
        if name == "PIVOT_POINTS":
            return self._pivot_points(h, l, c)
        if name == "FIB_RETRACEMENT":
            return self._fibonacci_retracement(h, l, c, params.get("lookback", 100))
        if name == "SUPPORT_RESISTANCE":
            return self._support_resistance(h, l, c, params.get("window", 20), params.get("min_touches", 2))
        if name == "ZIGZAG":
            return self._zigzag(h, l, c, params.get("deviation", 5.0))
        
        return [np.full(len(c), np.nan) for _ in config.output_columns]
    
    # ==================== HELPER METHODS ====================
    
    def _supertrend(self, h, l, c, period=10, multiplier=3.0):
        """Supertrend Indicator"""
        atr = talib.ATR(h, l, c, timeperiod=period)
        hl2 = (h + l) / 2
        
        upper_band = hl2 + multiplier * atr
        lower_band = hl2 - multiplier * atr
        
        supertrend = np.full(len(c), np.nan)
        direction = np.full(len(c), np.nan)
        
        for i in range(1, len(c)):
            if i == 0:
                supertrend[i] = lower_band[i]
                direction[i] = 1
                continue
            
            if c[i] > upper_band[i-1]:
                direction[i] = 1
            elif c[i] < lower_band[i-1]:
                direction[i] = -1
            else:
                direction[i] = direction[i-1]
            
            if direction[i] == 1:
                supertrend[i] = lower_band[i]
            else:
                supertrend[i] = upper_band[i]
        
        return [supertrend, direction]
    
    def _ichimoku(self, h, l, c, tenkan=9, kijun=26, senkou_b=52):
        tenkan_sen = (talib.MAX(h, timeperiod=tenkan) + talib.MIN(l, timeperiod=tenkan)) / 2
        kijun_sen = (talib.MAX(h, timeperiod=kijun) + talib.MIN(l, timeperiod=kijun)) / 2
        senkou_span_a = ((tenkan_sen + kijun_sen) / 2)
        senkou_span_b = (talib.MAX(h, timeperiod=senkou_b) + talib.MIN(l, timeperiod=senkou_b)) / 2
        chikou_span = np.roll(c, -26)  # Chikou span lagged 26 periods
        
        # Shift senkou spans forward 26 periods
        senkou_span_a = np.roll(senkou_span_a, 26)
        senkou_span_b = np.roll(senkou_span_b, 26)
        
        return [tenkan_sen, kijun_sen, senkou_span_a, senkou_span_b, chikou_span]
    
    def _keltner_channels(self, h, l, c, period=20, multiplier=2.0):
        ema = talib.EMA(c, timeperiod=period)
        atr = talib.ATR(h, l, c, timeperiod=period)
        upper = ema + multiplier * atr
        lower = ema - multiplier * atr
        width = (upper - lower) / c * 100
        return [upper, ema, lower, width]
    
    def _donchian_channels(self, h, l, period=20):
        upper = talib.MAX(h, timeperiod=period)
        lower = talib.MIN(l, timeperiod=period)
        middle = (upper + lower) / 2
        width = (upper - lower) / ((upper + lower) / 2) * 100
        return [upper, lower, middle, width]
    
    def _historical_volatility(self, c, period=20, annualize=True):
        returns = np.diff(np.log(c))
        if len(returns) < period:
            return np.full(len(c), np.nan)
        vol = np.full(len(c), np.nan)
        for i in range(period, len(returns)):
            vol[i] = np.std(returns[i-period:i]) * np.sqrt(252 if annualize else 1)
        return vol
    
    def _vwap(self, h, l, c, v):
        typical = (h + l + c) / 3
        cum_vol = np.cumsum(v)
        cum_pv = np.cumsum(typical * v)
        vwap = cum_pv / cum_vol
        return [vwap, vwap * 1.002, vwap * 0.998]  # vwap, upper, lower bands
    
    def _anchored_vwap(self, h, l, c, v):
        # Simplified: session VWAP
        return self._vwap(h, l, c, v)
    
    def _volume_profile(self, c, v, bins=50):
        # Simplified: return VPOC, HVN, LVN
        price_bins = np.linspace(c.min(), c.max(), bins)
        vol_profile = np.zeros(bins - 1)
        for i in range(len(c)):
            idx = np.searchsorted(price_bins, c[i]) - 1
            if 0 <= idx < bins - 1:
                vol_profile[idx] += v[i]
        
        poc_idx = np.argmax(vol_profile)
        vpoc = c[np.searchsorted(price_bins, price_bins[poc_idx])]
        
        # Find HVN/LVN (simplified)
        hvn = price_bins[np.argmax(vol_profile)]
        lvn = price_bins[np.argmin(vol_profile[vol_profile > 0])]
        
        return [np.full(len(c), hvn), np.full(len(c), lvn), np.full(len(c), price_bins[poc_idx])]
    
    def _volume_ratio(self, v, short_window=5, long_window=20):
        short_ma = talib.SMA(v.astype(float), timeperiod=short_window)
        long_ma = talib.SMA(v.astype(float), timeperiod=long_window)
        return np.where(long_ma != 0, short_ma / long_ma, 1.0)
    
    def _pivot_points(self, h, l, c):
        pp = (h + l + c) / 3
        r1 = 2 * pp - l
        r2 = pp + (h - l)
        r3 = h + 2 * (pp - l)
        s1 = 2 * pp - h
        s2 = pp - (h - l)
        s3 = l - 2 * (h - pp)
        return [pp, r1, r2, r3, s1, s2, s3]
    
    def _fibonacci_retracement(self, h, l, c, lookback=100):
        high = talib.MAX(h, timeperiod=lookback)
        low = talib.MIN(l, timeperiod=lookback)
        diff = high - low
        
        levels = {
            "FIB_0": high,
            "FIB_236": high - 0.236 * diff,
            "FIB_382": high - 0.382 * diff,
            "FIB_500": high - 0.5 * diff,
            "FIB_618": high - 0.618 * diff,
            "FIB_786": high - 0.786 * diff,
            "FIB_100": low,
        }
        return [levels[k] for k in ["FIB_0", "FIB_236", "FIB_382", "FIB_500", "FIB_618", "FIB_786", "FIB_100"]]
    
    def _support_resistance(self, h, l, c, window=20, min_touches=2):
        # Simplified: rolling high/low as dynamic S/R
        resistance = talib.MAX(h, timeperiod=window)
        support = talib.MIN(l, timeperiod=window)
        
        # Count touches (simplified)
        touches_r = np.zeros(len(c))
        touches_s = np.zeros(len(c))
        
        for i in range(window, len(c)):
            recent_h = h[i-window:i]
            recent_l = l[i-window:i]
            touches_r[i] = np.sum(np.abs(recent_h - resistance[i]) < (resistance[i] * 0.001))
            touches_s[i] = np.sum(np.abs(recent_l - support[i]) < (support[i] * 0.001))
        
        return [resistance, support, touches_r, touches_s]
    
    def _zigzag(self, h, l, c, deviation=5.0):
        # Simplified ZigZag
        peaks = np.zeros(len(c), dtype=bool)
        troughs = np.zeros(len(c), dtype=bool)
        
        # Find local maxima/minima
        for i in range(2, len(c) - 2):
            if h[i] == max(h[i-2:i+3]):
                peaks[i] = True
            if l[i] == min(l[i-2:i+3]):
                troughs[i] = True
        
        return [peaks.astype(float), troughs.astype(float)]


# =============================================================================
# FEATURE ENGINEERING HELPERS
# =============================================================================

def compute_derived_features(df: pl.DataFrame) -> pl.DataFrame:
    """Compute derived features from base indicators"""
    
    # Price relative to MAs
    if "SMA_20" in df.columns and "close" in df.columns:
        df = df.with_columns([
            (pl.col("close") / pl.col("SMA_20") - 1).alias("PRICE_VS_SMA20_PCT"),
            (pl.col("close") / pl.col("SMA_50") - 1).alias("PRICE_VS_SMA50_PCT") if "SMA_50" in df.columns else pl.lit(None).alias("PRICE_VS_SMA50_PCT"),
        ])
    
    # MA Cross signals
    if "SMA_20" in df.columns and "SMA_50" in df.columns:
        df = df.with_columns([
            ((pl.col("SMA_20") > pl.col("SMA_50")) & (pl.col("SMA_20").shift(1) <= pl.col("SMA_50").shift(1))).alias("GOLDEN_CROSS"),
            ((pl.col("SMA_20") < pl.col("SMA_50")) & (pl.col("SMA_20").shift(1) >= pl.col("SMA_50").shift(1))).alias("DEATH_CROSS"),
        ])
    
    # RSI signals
    if "RSI_14" in df.columns:
        df = df.with_columns([
            (pl.col("RSI_14") < 30).alias("RSI_OVERSOLD"),
            (pl.col("RSI_14") > 70).alias("RSI_OVERBOUGHT"),
            ((pl.col("RSI_14") < 30) & (pl.col("RSI_14").shift(1) >= 30)).alias("RSI_OVERSOLD_CROSS"),
        ])
    
    # MACD signals
    if "MACD" in df.columns and "MACD_SIGNAL" in df.columns:
        df = df.with_columns([
            ((pl.col("MACD") > pl.col("MACD_SIGNAL")) & (pl.col("MACD").shift(1) <= pl.col("MACD_SIGNAL").shift(1))).alias("MACD_BULLISH_CROSS"),
            ((pl.col("MACD") < pl.col("MACD_SIGNAL")) & (pl.col("MACD").shift(1) >= pl.col("MACD_SIGNAL").shift(1))).alias("MACD_BEARISH_CROSS"),
        ])
    
    # Bollinger Band position
    if "BB_UPPER" in df.columns and "BB_LOWER" in df.columns and "BB_MIDDLE" in df.columns:
        df = df.with_columns([
            ((pl.col("close") - pl.col("BB_LOWER")) / (pl.col("BB_UPPER") - pl.col("BB_LOWER"))).alias("BB_POSITION"),
        ])
    
    return df


def compute_session_vwap(df: pl.DataFrame, session_anchor: str = "09:15") -> pl.DataFrame:
    """Compute session-anchored VWAP for Indian markets (9:15 AM IST)"""
    # This would require timestamp parsing and session grouping
    # Placeholder for now
    return df


# =============================================================================
# MAIN ENTRY POINT
# =============================================================================

def compute_all_indicators(df: pl.DataFrame, 
                           categories: List[IndicatorCategory] = None) -> pl.DataFrame:
    """
    Convenience function to compute all indicators.
    
    Args:
        df: Polars DataFrame with OHLCV columns
        categories: List of IndicatorCategory to compute (None = all)
    
    Returns:
        DataFrame with all indicator columns added
    """
    engine = TechnicalIndicatorEngine()
    
    if categories is None:
        indicators = list(INDICATOR_REGISTRY.keys())
    else:
        indicators = [k for k, v in INDICATOR_REGISTRY.items() if v.category in categories]
    
    df = engine.compute_all(df, indicators)
    df = compute_derived_features(df)
    return df


if __name__ == "__main__":
    # Quick test
    import polars as pl
    import numpy as np
    
    # Generate sample data
    np.random.seed(42)
    n = 1000
    dates = pl.datetime_range(start=datetime(2024, 1, 1), periods=n, interval="1m", eager=True)
    
    # Random walk price
    returns = np.random.normal(0, 0.001, n)
    close = 100 * np.exp(np.cumsum(returns))
    high = close * (1 + np.abs(np.random.normal(0, 0.002, n)))
    low = close * (1 - np.abs(np.random.normal(0, 0.002, n)))
    open_ = np.roll(close, 1)
    open_[0] = close[0]
    volume = np.random.lognormal(10, 1, n).astype(int)
    
    df = pl.DataFrame({
        "timestamp": dates,
        "open": open_,
        "high": high,
        "low": low,
        "close": close,
        "volume": volume,
    })
    
    print("Input shape:", df.shape)
    
    # Compute all indicators
    result = compute_all_indicators(df)
    
    print(f"Output shape: {result.shape}")
    print(f"Columns: {result.columns}")
    
    # Show some key indicators
    key_cols = ["close", "SMA_20", "EMA_9", "RSI_14", "MACD", "BB_UPPER", "BB_LOWER", "ATR_14", "RSI_14"]
    available = [c for c in key_cols if c in result.columns]
    print(result.select(available).tail(5))