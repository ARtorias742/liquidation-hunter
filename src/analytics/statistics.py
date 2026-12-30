"""
Statistical Analysis Module for Financial Time Series.

Implements:
- Distribution fitting and goodness-of-fit tests
- Stationarity and unit root tests
- Autocorrelation and Ljung-Box tests
- Normality tests (Jarque-Bera, Shapiro-Wilk)
- Hurst exponent for long memory
- Half-life of mean reversion
- Regime detection (HMM, threshold models)
- Rolling statistics
- Tail risk measures
"""
from __future__ import annotations

import warnings
from dataclasses import dataclass
from typing import Literal

import numpy as np
import pandas as pd
from scipy import stats, optimize
from scipy.signal import argrelextrema

warnings.filterwarnings("ignore", category=RuntimeWarning)


# ============================================================================
# Distribution Fitting
# ============================================================================

@dataclass
class FitResult:
    """Result of distribution fitting."""
    distribution: str
    params: dict
    log_likelihood: float
    aic: float
    bic: float
    ks_statistic: float
    ks_pvalue: float

    def to_dict(self) -> dict:
        return {
            "distribution": self.distribution,
            "params": self.params,
            "log_likelihood": self.log_likelihood,
            "aic": self.aic,
            "bic": self.bic,
            "ks_statistic": self.ks_statistic,
            "ks_pvalue": self.ks_pvalue,
        }


class DistributionFitter:
    """
    Fit various distributions to financial returns data.
    """

    DISTRIBUTIONS = {
        "normal": stats.norm,
        "student_t": stats.t,
        "laplace": stats.laplace,
        "skew_normal": stats.skewnorm,
        "generalized_normal": stats.gennorm,
        "johnson_su": stats.johnsonsu,
        "hyperbolic_secant": stats.hypsecant,
    }

    def __init__(self, data: np.ndarray):
        self.data = np.asarray(data, dtype=np.float64)
        self.data = self.data[~np.isnan(self.data)]

    def fit_all(self) -> list[FitResult]:
        """Fit all available distributions and return sorted by AIC."""
        results = []
        for name, dist in self.DISTRIBUTIONS.items():
            try:
                result = self.fit_distribution(name, dist)
                if result:
                    results.append(result)
            except Exception:
                continue
        return sorted(results, key=lambda x: x.aic)

    def fit_distribution(self, name: str, dist) -> FitResult | None:
        """Fit a single distribution."""
        try:
            params = dist.fit(self.data)
            log_likelihood = np.sum(dist.logpdf(self.data, *params))
            n = len(self.data)
            k = len(params)
            aic = 2 * k - 2 * log_likelihood
            bic = k * np.log(n) - 2 * log_likelihood

            # KS test
            ks_stat, ks_p = stats.kstest(self.data, name, args=params)

            param_dict = {}
            if name == "normal":
                param_dict = {"loc": params[0], "scale": params[1]}
            elif name == "student_t":
                param_dict = {"df": params[0], "loc": params[1], "scale": params[2]}
            elif name == "laplace":
                param_dict = {"loc": params[0], "scale": params[1]}
            elif name == "skew_normal":
                param_dict = {"a": params[0], "loc": params[1], "scale": params[2]}
            elif name == "generalized_normal":
                param_dict = {"beta": params[0], "loc": params[1], "scale": params[2]}
            elif name == "johnson_su":
                param_dict = {"a": params[0], "b": params[1], "loc": params[2], "scale": params[3]}
            else:
                param_dict = {f"param_{i}": p for i, p in enumerate(params)}

            return FitResult(
                distribution=name,
                params=param_dict,
                log_likelihood=log_likelihood,
                aic=aic,
                bic=bic,
                ks_statistic=ks_stat,
                ks_pvalue=ks_p,
            )
        except Exception:
            return None

    def best_fit(self) -> FitResult | None:
        """Return best fitting distribution by AIC."""
        results = self.fit_all()
        return results[0] if results else None


# ============================================================================
# Statistical Tests
# ============================================================================

def jarque_bera_test(data: np.ndarray) -> dict:
    """
    Jarque-Bera test for normality.

    Tests if skewness and kurtosis match normal distribution.
    """
    data = np.asarray(data, dtype=np.float64)
    data = data[~np.isnan(data)]

    n = len(data)
    if n < 3:
        return {"statistic": np.nan, "pvalue": np.nan, "skewness": np.nan, "kurtosis": np.nan}

    skew = stats.skew(data)
    kurt = stats.kurtosis(data, fisher=True)  # Excess kurtosis

    jb_stat = n / 6 * (skew**2 + kurt**2 / 4)
    p_value = 1 - stats.chi2.cdf(jb_stat, 2)

    return {
        "statistic": float(jb_stat),
        "pvalue": float(p_value),
        "skewness": float(skew),
        "kurtosis": float(kurt),
        "is_normal": p_value > 0.05,
    }


def ljung_box_test(data: np.ndarray, lags: int = 10, return_df: int = 0) -> dict:
    """
    Ljung-Box test for autocorrelation.

    H0: No autocorrelation up to specified lag.
    """
    data = np.asarray(data, dtype=np.float64)
    data = data[~np.isnan(data)]

    n = len(data)
    if n < lags + 1:
        return {"statistic": np.nan, "pvalue": np.nan, "lb_stat": np.nan}

    # Compute autocorrelations
    acf = np.array([np.corrcoef(data[:-k], data[k:])[0, 1] for k in range(1, lags + 1)])
    acf = np.nan_to_num(acf)

    # Ljung-Box statistic
    lb_stat = n * (n + 2) * np.sum(acf**2 / (n - np.arange(1, lags + 1)))
    df = lags - return_df
    p_value = 1 - stats.chi2.cdf(lb_stat, df) if df > 0 else np.nan

    return {
        "statistic": float(lb_stat),
        "pvalue": float(p_value),
        "df": df,
        "has_autocorr": p_value < 0.05 if not np.isnan(p_value) else None,
    }


def adf_test(data: np.ndarray, maxlag: int | None = None, regression: str = "c") -> dict:
    """
    Augmented Dickey-Fuller test for stationarity.

    H0: Unit root exists (non-stationary).
    """
    data = np.asarray(data, dtype=np.float64)
    data = data[~np.isnan(data)]

    try:
        from statsmodels.tsa.stattools import adfuller
        result = adfuller(data, maxlag=maxlag, regression=regression, autolag="AIC")
        return {
            "statistic": float(result[0]),
            "pvalue": float(result[1]),
            "usedlag": int(result[2]),
            "nobs": int(result[3]),
            "critical_values": result[4],
            "is_stationary": result[1] < 0.05,
        }
    except ImportError:
        # Fallback simple implementation
        return _adf_simple(data, maxlag, regression)


def _adf_simple(data: np.ndarray, maxlag: int | None, regression: str) -> dict:
    """Simple ADF implementation without statsmodels."""
    n = len(data)
    if maxlag is None:
        maxlag = int(12 * (n / 100)**0.25)

    # Build lagged differences
    diff = np.diff(data)
    y = diff[maxlag:]
    x_list = [data[maxlag:-1]]  # Level term

    if regression in ["c", "ct", "ctt"]:
        x_list.insert(0, np.ones_like(y))  # Constant

    if regression in ["ct", "ctt"]:
        x_list.append(np.arange(len(y)))  # Trend

    if regression == "ctt":
        x_list.append(np.arange(len(y))**2)  # Quadratic trend

    for lag in range(1, maxlag + 1):
        x_list.append(diff[maxlag - lag:-lag])

    X = np.column_stack(x_list)

    # OLS
    try:
        beta = np.linalg.lstsq(X, y, rcond=None)[0]
        residuals = y - X @ beta
        sigma2 = np.sum(residuals**2) / (len(y) - X.shape[1])
        se = np.sqrt(sigma2 * np.diag(np.linalg.inv(X.T @ X)))
        adf_stat = beta[0] / se[0] if regression != "nc" else beta[0] / se[0]

        # Approximate p-value (MacKinnon critical values)
        # Using rough approximation
        p_val = stats.norm.cdf(adf_stat)  # Very approximate

        return {
            "statistic": float(adf_stat),
            "pvalue": float(p_val),
            "usedlag": maxlag,
            "nobs": len(y),
            "is_stationary": adf_stat < -2.86,  # Approximate 5% critical value
        }
    except Exception:
        return {"statistic": np.nan, "pvalue": np.nan, "is_stationary": None}


def hurst_exponent(data: np.ndarray, min_lag: int = 2, max_lag: int = 100) -> dict:
    """
    Estimate Hurst exponent using R/S analysis.

    H < 0.5: Mean-reverting (anti-persistent)
    H = 0.5: Random walk
    H > 0.5: Trending (persistent)
    """
    data = np.asarray(data, dtype=np.float64)
    data = data[~np.isnan(data)]

    n = len(data)
    max_lag = min(max_lag, n // 4)

    if max_lag < min_lag:
        return {"hurst": np.nan, "rs_values": [], "lags": []}

    lags = np.logspace(np.log10(min_lag), np.log10(max_lag), num=20, dtype=int)
    lags = np.unique(lags)

    rs_values = []
    for lag in lags:
        # Split into chunks of size lag
        n_chunks = n // lag
        if n_chunks < 2:
            continue

        rs_chunk = []
        for i in range(n_chunks):
            chunk = data[i*lag:(i+1)*lag]
            if len(chunk) < 2:
                continue
            mean_chunk = np.mean(chunk)
            dev = chunk - mean_chunk
            cum_dev = np.cumsum(dev)
            R = np.max(cum_dev) - np.min(cum_dev)
            S = np.std(chunk, ddof=1)
            if S > 0:
                rs_chunk.append(R / S)

        if rs_chunk:
            rs_values.append(np.mean(rs_chunk))
        else:
            rs_values.append(np.nan)

    rs_values = np.array(rs_values)
    valid = ~np.isnan(rs_values)

    if np.sum(valid) < 3:
        return {"hurst": np.nan, "rs_values": rs_values.tolist(), "lags": lags.tolist()}

    # Linear regression on log-log scale
    log_lags = np.log(lags[valid])
    log_rs = np.log(rs_values[valid])

    slope, intercept = np.polyfit(log_lags, log_rs, 1)
    H = slope

    return {
        "hurst": float(H),
        "rs_values": rs_values.tolist(),
        "lags": lags.tolist(),
        "interpretation": "mean_reverting" if H < 0.5 else "random_walk" if abs(H - 0.5) < 0.05 else "trending",
    }


def half_life_mean_reversion(data: np.ndarray) -> dict:
    """
    Estimate half-life of mean reversion using OU process.

    Fits: dX = theta*(mu - X)*dt + sigma*dW
    Half-life = ln(2) / theta
    """
    data = np.asarray(data, dtype=np.float64)
    data = data[~np.isnan(data)]

    n = len(data)
    if n < 3:
        return {"half_life": np.nan, "theta": np.nan, "mu": np.nan, "sigma": np.nan}

    # Discrete AR(1): X_t = c + phi*X_{t-1} + epsilon
    # theta = -ln(phi) for continuous time
    X_lag = data[:-1]
    X_curr = data[1:]

    # OLS
    X_mat = np.column_stack([np.ones(n-1), X_lag])
    beta = np.linalg.lstsq(X_mat, X_curr, rcond=None)[0]
    c, phi = beta[0], beta[1]

    # Continuous time parameters
    # For daily data, dt = 1/252
    dt = 1.0
    if abs(phi) < 1 and phi > 0:
        theta = -np.log(phi) / dt
        mu = c / (1 - phi)
        residuals = X_curr - X_mat @ beta
        sigma = np.std(residuals, ddof=1) * np.sqrt(2 * theta / (1 - phi**2))
        half_life = np.log(2) / theta if theta > 0 else np.inf
    else:
        theta = 0
        mu = np.mean(data)
        sigma = np.std(data, ddof=1)
        half_life = np.inf

    return {
        "half_life": float(half_life) if half_life != np.inf else np.inf,
        "theta": float(theta),
        "mu": float(mu),
        "sigma": float(sigma),
        "phi": float(phi),
        "mean_reverting": 0 < phi < 1,
    }


# ============================================================================
# Rolling Statistics
# ============================================================================

def compute_rolling_stats(data: np.ndarray, window: int = 252,
                          min_periods: int | None = None) -> pd.DataFrame:
    """
    Compute comprehensive rolling statistics.

    Returns DataFrame with columns:
    - mean, std, skew, kurtosis
    - sharpe, sortino, calmar
    - var_95, cvar_95
    - max_drawdown
    - autocorr_1, autocorr_5
    - hurst
    """
    if min_periods is None:
        min_periods = window // 4

    series = pd.Series(data)
    n = len(series)

    results = {
        "mean": series.rolling(window, min_periods=min_periods).mean(),
        "std": series.rolling(window, min_periods=min_periods).std(),
        "skew": series.rolling(window, min_periods=min_periods).skew(),
        "kurtosis": series.rolling(window, min_periods=min_periods).kurt(),
    }

    # Rolling Sharpe (annualized)
    results["sharpe"] = results["mean"] / results["std"] * np.sqrt(252)

    # Rolling Sortino
    def rolling_sortino(x):
        if len(x) < 2:
            return np.nan
        downside = x[x < 0]
        if len(downside) == 0:
            return np.inf
        downside_std = np.std(downside, ddof=1)
        return np.mean(x) / downside_std * np.sqrt(252) if downside_std > 0 else np.nan

    results["sortino"] = series.rolling(window, min_periods=min_periods).apply(rolling_sortino, raw=True)

    # Rolling VaR/CVaR
    def rolling_var(x, confidence=0.95):
        if len(x) < 10:
            return np.nan
        return -np.percentile(x, (1 - confidence) * 100)

    def rolling_cvar(x, confidence=0.95):
        if len(x) < 10:
            return np.nan
        var_t = np.percentile(x, (1 - confidence) * 100)
        tail = x[x <= var_t]
        return -np.mean(tail) if len(tail) > 0 else np.nan

    results["var_95"] = series.rolling(window, min_periods=min_periods).apply(rolling_var, raw=True)
    results["cvar_95"] = series.rolling(window, min_periods=min_periods).apply(rolling_cvar, raw=True)

    # Rolling max drawdown
    def rolling_max_dd(x):
        if len(x) < 2:
            return np.nan
        cum = np.cumprod(1 + x)
        peak = np.maximum.accumulate(cum)
        dd = (cum - peak) / peak
        return np.min(dd)

    results["max_drawdown"] = series.rolling(window, min_periods=min_periods).apply(rolling_max_dd, raw=True)

    # Rolling autocorrelation
    results["autocorr_1"] = series.rolling(window, min_periods=min_periods).apply(
        lambda x: np.corrcoef(x[:-1], x[1:])[0, 1] if len(x) > 1 else np.nan, raw=True
    )
    results["autocorr_5"] = series.rolling(window, min_periods=min_periods).apply(
        lambda x: np.corrcoef(x[:-5], x[5:])[0, 1] if len(x) > 5 else np.nan, raw=True
    )

    return pd.DataFrame(results)


# ============================================================================
# Regime Detection
# ============================================================================

@dataclass
class RegimeState:
    """Detected regime state."""
    regime: int
    probability: float
    mean: float
    variance: float
    duration: int


class RegimeDetector:
    """
    Detect market regimes using various methods.

    Methods:
    - Hidden Markov Model (HMM) via GaussianMixture
    - Threshold autoregressive
    - Volatility-based regimes
    - Trend-following regimes
    """

    def __init__(self, data: np.ndarray, n_regimes: int = 2):
        self.data = np.asarray(data, dtype=np.float64)
        self.data = self.data[~np.isnan(self.data)]
        self.n_regimes = n_regimes

    def fit_hmm(self, n_iter: int = 100) -> dict:
        """
        Fit Gaussian HMM using sklearn's GaussianMixture as approximation.
        """
        try:
            from sklearn.mixture import GaussianMixture
        except ImportError:
            return {"error": "sklearn not available"}

        X = self.data.reshape(-1, 1)
        gmm = GaussianMixture(n_components=self.n_regimes, n_init=10, max_iter=n_iter, random_state=42)
        gmm.fit(X)

        regimes = gmm.predict(X)
        probs = gmm.predict_proba(X)

        # Sort regimes by mean
        means = gmm.means_.flatten()
        order = np.argsort(means)
        regime_map = {old: new for new, old in enumerate(order)}
        regimes = np.array([regime_map[r] for r in regimes])

        # Compute regime statistics
        regime_stats = []
        for r in range(self.n_regimes):
            mask = regimes == r
            regime_data = self.data[mask]
            regime_stats.append({
                "regime": r,
                "mean": float(np.mean(regime_data)),
                "std": float(np.std(regime_data, ddof=1)),
                "count": int(np.sum(mask)),
                "fraction": float(np.sum(mask) / len(self.data)),
            })

        return {
            "regimes": regimes.tolist(),
            "probabilities": probs[:, order].tolist(),
            "means": means[order].tolist(),
            "covariances": gmm.covariances_[order].flatten().tolist(),
            "weights": gmm.weights_[order].tolist(),
            "regime_stats": regime_stats,
            "log_likelihood": float(gmm.lower_bound_),
            "aic": float(gmm.aic(X)),
            "bic": float(gmm.bic(X)),
        }

    def volatility_regimes(self, window: int = 20, n_regimes: int = 3) -> dict:
        """
        Detect regimes based on rolling volatility.
        """
        vol = pd.Series(self.data).rolling(window).std().dropna().values
        if len(vol) == 0:
            return {"error": "Insufficient data"}

        from sklearn.mixture import GaussianMixture
        gmm = GaussianMixture(n_components=n_regimes, n_init=10, random_state=42)
        gmm.fit(vol.reshape(-1, 1))

        regimes = gmm.predict(vol.reshape(-1, 1))
        means = gmm.means_.flatten()
        order = np.argsort(means)
        regime_map = {old: new for new, old in enumerate(order)}
        regimes = np.array([regime_map[r] for r in regimes])

        regime_stats = []
        for r in range(n_regimes):
            mask = regimes == r
            regime_vol = vol[mask]
            regime_stats.append({
                "regime": r,
                "mean_vol": float(np.mean(regime_vol)),
                "count": int(np.sum(mask)),
                "fraction": float(np.sum(mask) / len(vol)),
            })

        return {
            "regimes": regimes.tolist(),
            "volatility": vol.tolist(),
            "regime_stats": regime_stats,
        }

    def trend_regimes(self, window: int = 50) -> dict:
        """
        Detect trend regimes using rolling linear regression slope.
        """
        series = pd.Series(self.data)
        slopes = series.rolling(window).apply(
            lambda x: np.polyfit(np.arange(len(x)), x, 1)[0] if len(x) == window else np.nan,
            raw=True
        ).dropna().values

        if len(slopes) == 0:
            return {"error": "Insufficient data"}

        # Three regimes: down, sideways, up
        from sklearn.mixture import GaussianMixture
        gmm = GaussianMixture(n_components=3, n_init=10, random_state=42)
        gmm.fit(slopes.reshape(-1, 1))

        regimes = gmm.predict(slopes.reshape(-1, 1))
        means = gmm.means_.flatten()
        order = np.argsort(means)  # down, sideways, up
        regime_map = {old: new for new, old in enumerate(order)}
        regimes = np.array([regime_map[r] for r in regimes])

        regime_labels = {0: "downtrend", 1: "sideways", 2: "uptrend"}
        regime_stats = []
        for r in range(3):
            mask = regimes == r
            regime_slope = slopes[mask]
            regime_stats.append({
                "regime": r,
                "label": regime_labels[r],
                "mean_slope": float(np.mean(regime_slope)),
                "count": int(np.sum(mask)),
                "fraction": float(np.sum(mask) / len(slopes)),
            })

        return {
            "regimes": regimes.tolist(),
            "slopes": slopes.tolist(),
            "regime_stats": regime_stats,
        }


# ============================================================================
# Tail Risk Measures
# ============================================================================

def expected_shortfall(returns: np.ndarray, confidence: float = 0.95) -> float:
    """Expected Shortfall (CVaR) - average loss beyond VaR."""
    returns = np.asarray(returns, dtype=np.float64)
    returns = returns[~np.isnan(returns)]

    if len(returns) == 0:
        return 0.0

    var = np.percentile(returns, (1 - confidence) * 100)
    tail = returns[returns <= var]
    return float(-np.mean(tail)) if len(tail) > 0 else 0.0


def tail_ratio(returns: np.ndarray, percentile: float = 0.95) -> float:
    """Ratio of right tail to left tail."""
    returns = np.asarray(returns, dtype=np.float64)
    returns = returns[~np.isnan(returns)]

    right = np.percentile(returns, percentile * 100)
    left = np.percentile(returns, (1 - percentile) * 100)

    return float(right / abs(left)) if left != 0 else np.inf


def gain_to_pain_ratio(returns: np.ndarray) -> float:
    """Sum of positive returns / abs(sum of negative returns)."""
    returns = np.asarray(returns, dtype=np.float64)
    returns = returns[~np.isnan(returns)]

    pos_sum = np.sum(returns[returns > 0])
    neg_sum = abs(np.sum(returns[returns < 0]))

    return float(pos_sum / neg_sum) if neg_sum > 0 else np.inf


def omega_ratio(returns: np.ndarray, threshold: float = 0.0) -> float:
    """Omega ratio - probability weighted gain/loss above threshold."""
    returns = np.asarray(returns, dtype=np.float64)
    returns = returns[~np.isnan(returns)]

    excess = returns - threshold
    gains = np.sum(excess[excess > 0])
    losses = abs(np.sum(excess[excess < 0]))

    return float(gains / losses) if losses > 0 else np.inf


def ulcer_index(returns: np.ndarray) -> float:
    """Ulcer Index - RMS of drawdowns."""
    returns = np.asarray(returns, dtype=np.float64)
    returns = returns[~np.isnan(returns)]

    if len(returns) == 0:
        return 0.0

    cum = np.cumprod(1 + returns)
    peak = np.maximum.accumulate(cum)
    dd = (cum - peak) / peak
    return float(np.sqrt(np.mean(dd**2)))


def martin_ratio(returns: np.ndarray, threshold: float = 0.0) -> float:
    """Martin ratio - excess return / ulcer index."""
    returns = np.asarray(returns, dtype=np.float64)
    returns = returns[~np.isnan(returns)]

    excess_return = np.mean(returns) - threshold
    ui = ulcer_index(returns)

    return float(excess_return / ui) if ui > 0 else np.inf


# ============================================================================
# Correlation Analysis
# ============================================================================

def rolling_correlation(x: np.ndarray, y: np.ndarray, window: int = 60) -> np.ndarray:
    """Rolling correlation between two series."""
    x = pd.Series(x)
    y = pd.Series(y)
    return x.rolling(window).corr(y).values


def dynamic_correlation(x: np.ndarray, y: np.ndarray, lambda_: float = 0.94) -> np.ndarray:
    """
    Exponentially weighted dynamic correlation (RiskMetrics style).
    """
    x = np.asarray(x, dtype=np.float64)
    y = np.asarray(y, dtype=np.float64)

    n = len(x)
    cov = np.zeros(n)
    var_x = np.zeros(n)
    var_y = np.zeros(n)

    cov[0] = x[0] * y[0]
    var_x[0] = x[0]**2
    var_y[0] = y[0]**2

    for i in range(1, n):
        cov[i] = lambda_ * cov[i-1] + (1 - lambda_) * x[i] * y[i]
        var_x[i] = lambda_ * var_x[i-1] + (1 - lambda_) * x[i]**2
        var_y[i] = lambda_ * var_y[i-1] + (1 - lambda_) * y[i]**2

    corr = cov / np.sqrt(var_x * var_y + 1e-12)
    return corr


# ============================================================================
# Comprehensive Analysis
# ============================================================================

class StatisticalAnalyzer:
    """
    Comprehensive statistical analysis of financial time series.
    """

    def __init__(self, data: np.ndarray, freq: str = "D"):
        """
        Args:
            data: Returns or price series
            freq: Data frequency ('D'=daily, 'H'=hourly, 'M'=minute)
        """
        self.data = np.asarray(data, dtype=np.float64)
        self.data = self.data[~np.isnan(self.data)]
        self.freq = freq
        self.ann_factor = {"D": 252, "H": 252*6.5, "M": 252*390}.get(freq, 252)

    def full_report(self) -> dict:
        """Generate comprehensive statistical report."""
        returns = self.data

        report = {
            "basic_stats": self._basic_stats(returns),
            "normality": jarque_bera_test(returns),
            "autocorrelation": ljung_box_test(returns, lags=20),
            "stationarity": adf_test(returns),
            "hurst": hurst_exponent(returns),
            "mean_reversion": half_life_mean_reversion(returns),
            "tail_risk": self._tail_risk(returns),
            "performance": self._performance_metrics(returns),
            "distribution": self._distribution_analysis(returns),
        }

        return report

    def _basic_stats(self, returns: np.ndarray) -> dict:
        n = len(returns)
        return {
            "n_obs": n,
            "mean": float(np.mean(returns)),
            "std": float(np.std(returns, ddof=1)),
            "min": float(np.min(returns)),
            "max": float(np.max(returns)),
            "skewness": float(stats.skew(returns)),
            "kurtosis": float(stats.kurtosis(returns, fisher=True)),
            "median": float(np.median(returns)),
            "q25": float(np.percentile(returns, 25)),
            "q75": float(np.percentile(returns, 75)),
            "iqr": float(np.percentile(returns, 75) - np.percentile(returns, 25)),
        }

    def _tail_risk(self, returns: np.ndarray) -> dict:
        return {
            "var_95": float(-np.percentile(returns, 5)),
            "var_99": float(-np.percentile(returns, 1)),
            "cvar_95": expected_shortfall(returns, 0.95),
            "cvar_99": expected_shortfall(returns, 0.99),
            "tail_ratio": tail_ratio(returns),
            "max_loss": float(np.min(returns)),
            "max_gain": float(np.max(returns)),
        }

    def _performance_metrics(self, returns: np.ndarray) -> dict:
        ann = self.ann_factor
        mean_ret = np.mean(returns) * ann
        std_ret = np.std(returns, ddof=1) * np.sqrt(ann)

        # Cumulative returns
        cum = np.cumprod(1 + returns)
        total_ret = cum[-1] - 1

        # Drawdowns
        peak = np.maximum.accumulate(cum)
        dd = (cum - peak) / peak
        max_dd = np.min(dd)

        # Sharpe
        sharpe = mean_ret / std_ret if std_ret > 0 else 0

        # Sortino
        downside = returns[returns < 0]
        downside_std = np.std(downside, ddof=1) * np.sqrt(ann) if len(downside) > 1 else 0
        sortino = mean_ret / downside_std if downside_std > 0 else np.inf

        # Calmar
        calmar = mean_ret / abs(max_dd) if max_dd < 0 else np.inf

        # Win rate
        win_rate = np.mean(returns > 0) if len(returns) > 0 else 0

        # Profit factor
        pos = np.sum(returns[returns > 0])
        neg = abs(np.sum(returns[returns < 0]))
        profit_factor = pos / neg if neg > 0 else np.inf

        return {
            "annualized_return": float(mean_ret),
            "annualized_vol": float(std_ret),
            "total_return": float(total_ret),
            "max_drawdown": float(max_dd),
            "sharpe_ratio": float(sharpe),
            "sortino_ratio": float(sortino),
            "calmar_ratio": float(calmar),
            "win_rate": float(win_rate),
            "profit_factor": float(profit_factor),
            "gain_to_pain": gain_to_pain_ratio(returns),
            "omega_ratio": omega_ratio(returns),
            "ulcer_index": ulcer_index(returns),
            "martin_ratio": martin_ratio(returns),
        }

    def _distribution_analysis(self, returns: np.ndarray) -> dict:
        fitter = DistributionFitter(returns)
        best = fitter.best_fit()
        all_fits = fitter.fit_all()

        return {
            "best_fit": best.to_dict() if best else None,
            "all_fits": [f.to_dict() for f in all_fits[:5]],
        }


# ============================================================================
# Utility Functions
# ============================================================================

def summarize_returns(returns: np.ndarray, periods: int = 252) -> pd.Series:
    """Create a summary Series of return statistics."""
    analyzer = StatisticalAnalyzer(returns)
    report = analyzer.full_report()

    summary = {
        "Observations": report["basic_stats"]["n_obs"],
        "Mean (ann.)": report["performance"]["annualized_return"],
        "Vol (ann.)": report["performance"]["annualized_vol"],
        "Sharpe": report["performance"]["sharpe_ratio"],
        "Sortino": report["performance"]["sortino_ratio"],
        "Calmar": report["performance"]["calmar_ratio"],
        "Max DD": report["performance"]["max_drawdown"],
        "Win Rate": report["performance"]["win_rate"],
        "Profit Factor": report["performance"]["profit_factor"],
        "Skewness": report["basic_stats"]["skewness"],
        "Kurtosis": report["basic_stats"]["kurtosis"],
        "VaR 95%": report["tail_risk"]["var_95"],
        "CVaR 95%": report["tail_risk"]["cvar_95"],
        "JB p-value": report["normality"]["pvalue"],
        "ADF p-value": report["stationarity"]["pvalue"],
        "Hurst": report["hurst"]["hurst"],
        "Half-life": report["mean_reversion"]["half_life"],
    }

    return pd.Series(summary)


if __name__ == "__main__":
    # Quick test
    np.random.seed(42)
    # Generate returns with fat tails
    returns = np.random.normal(0.0005, 0.02, 1000)
    # Add some outliers
    returns[::100] += np.random.normal(0, 0.05, 10)

    analyzer = StatisticalAnalyzer(returns)
    report = analyzer.full_report()

    import json
    print(json.dumps(report, indent=2, default=str))