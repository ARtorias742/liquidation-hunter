"""
Unit tests for Analytics module (Black-Scholes, Monte Carlo, Statistics).
"""
from __future__ import annotations

import math

import numpy as np
import pytest
from scipy import stats

from src.analytics.black_scholes import (
    BlackScholesModel,
    Black76Model,
    OptionType,
    black_scholes_price,
    black_scholes_greeks,
    implied_volatility,
    Greeks,
)
from src.analytics.monte_carlo import (
    MonteCarloEngine,
    SimulationConfig,
    GBMPathGenerator,
    HestonPathGenerator,
    JumpDiffusionPathGenerator,
    estimate_var_monte_carlo,
    estimate_cvar_monte_carlo,
    parametric_var,
    parametric_cvar,
)
from src.analytics.statistics import (
    StatisticalAnalyzer,
    DistributionFitter,
    RegimeDetector,
    compute_rolling_stats,
    jarque_bera_test,
    ljung_box_test,
    adf_test,
    hurst_exponent,
    half_life_mean_reversion,
    expected_shortfall,
    tail_ratio,
    gain_to_pain_ratio,
    omega_ratio,
    ulcer_index,
    martin_ratio,
    summarize_returns,
    FitResult,
)


class TestBlackScholesModel:
    """Tests for Black-Scholes model."""

    def setup_method(self):
        self.model = BlackScholesModel(risk_free_rate=0.05, dividend_yield=0.0)

    def test_call_price_atm(self):
        """ATM call price should be positive."""
        price = self.model.price(100, 100, 1.0, 0.2, OptionType.CALL)
        assert price > 0
        assert price < 100

    def test_put_price_atm(self):
        """ATM put price should be positive."""
        price = self.model.price(100, 100, 1.0, 0.2, OptionType.PUT)
        assert price > 0
        assert price < 100

    def test_put_call_parity(self):
        """Put-call parity: C - P = S*e^(-qT) - K*e^(-rT)"""
        S, K, T, sigma = 100, 100, 1.0, 0.2
        call = self.model.price(S, K, T, sigma, OptionType.CALL)
        put = self.model.price(S, K, T, sigma, OptionType.PUT)

        lhs = call - put
        rhs = S * math.exp(-self.model.q * T) - K * math.exp(-self.model.r * T)

        assert abs(lhs - rhs) < 1e-10

    def test_intrinsic_value_at_expiry(self):
        """At expiry, price should equal intrinsic value."""
        call = self.model.price(110, 100, 0.0, 0.2, OptionType.CALL)
        assert abs(call - 10.0) < 1e-10

        put = self.model.price(90, 100, 0.0, 0.2, OptionType.PUT)
        assert abs(put - 10.0) < 1e-10

    def test_zero_volatility(self):
        """Zero volatility should give discounted intrinsic value."""
        # For call: max(S - K*e^(-rT), 0)
        call = self.model.price(110, 100, 1.0, 0.0, OptionType.CALL)
        expected = max(110 - 100 * math.exp(-0.05), 0)  # S - K*e^(-rT)
        assert abs(call - expected) < 1e-6

    def test_greeks_structure(self):
        """Greeks should return Greeks dataclass with all fields."""
        greeks = self.model.greeks(100, 100, 1.0, 0.2, OptionType.CALL)
        assert isinstance(greeks, Greeks)
        assert hasattr(greeks, 'delta')
        assert hasattr(greeks, 'gamma')
        assert hasattr(greeks, 'theta')
        assert hasattr(greeks, 'vega')
        assert hasattr(greeks, 'rho')

    def test_greeks_call_put_relationship(self):
        """Call and put Greeks relationships."""
        S, K, T, sigma = 100, 100, 1.0, 0.2
        call_g = self.model.greeks(S, K, T, sigma, OptionType.CALL)
        put_g = self.model.greeks(S, K, T, sigma, OptionType.PUT)

        # Delta: delta_call - delta_put = e^(-qT)
        assert abs(call_g.delta - put_g.delta - math.exp(-self.model.q * T)) < 1e-6

        # Gamma and Vega should be same
        assert abs(call_g.gamma - put_g.gamma) < 1e-10
        assert abs(call_g.vega - put_g.vega) < 1e-10

    def test_implied_volatility_recovery(self):
        """IV should recover the input volatility."""
        S, K, T, sigma = 100, 100, 1.0, 0.2
        call_price = self.model.price(S, K, T, sigma, OptionType.CALL)

        iv = self.model.implied_volatility(call_price, S, K, T, OptionType.CALL)
        assert abs(iv - sigma) < 1e-6

    def test_implied_volatility_put(self):
        """IV should recover for puts too."""
        S, K, T, sigma = 100, 100, 1.0, 0.2
        put_price = self.model.price(S, K, T, sigma, OptionType.PUT)

        iv = self.model.implied_volatility(put_price, S, K, T, OptionType.PUT)
        assert abs(iv - sigma) < 1e-6

    def test_vectorized_pricing(self):
        """Vectorized pricing should work."""
        S = np.array([100, 100, 100])
        K = np.array([90, 100, 110])
        T = np.array([1.0, 1.0, 1.0])
        sigma = np.array([0.2, 0.2, 0.2])

        prices = self.model.price(S, K, T, sigma, OptionType.CALL)
        assert len(prices) == 3
        assert all(p > 0 for p in prices)

    def test_vectorized_iv(self):
        """Vectorized IV should work."""
        prices = np.array([15.0, 10.0, 6.0])
        S = np.array([100, 100, 100])
        K = np.array([90, 100, 110])
        T = np.array([1.0, 1.0, 1.0])

        ivs = self.model.implied_volatility(prices, S, K, T, OptionType.CALL)
        assert len(ivs) == 3
        assert all(iv > 0 for iv in ivs)


class TestBlack76Model:
    """Tests for Black-76 (futures options) model."""

    def test_futures_option_price(self):
        """Futures option pricing."""
        model = Black76Model(risk_free_rate=0.05)
        price = model.price(100, 100, 1.0, 0.2, OptionType.CALL)
        assert price > 0

    def test_futures_greeks(self):
        """Futures option Greeks."""
        model = Black76Model(risk_free_rate=0.05)
        greeks = model.greeks(100, 100, 1.0, 0.2, OptionType.CALL)
        assert isinstance(greeks, Greeks)
        assert greeks.delta > 0


class TestConvenienceFunctions:
    """Tests for convenience functions."""

    def test_black_scholes_price_func(self):
        price = black_scholes_price(100, 100, 1.0, 0.2, 0.05, 0.0, "call")
        assert price > 0

    def test_black_scholes_greeks_func(self):
        greeks = black_scholes_greeks(100, 100, 1.0, 0.2, 0.05, 0.0, "call")
        assert isinstance(greeks, Greeks)

    def test_implied_volatility_func(self):
        iv = implied_volatility(10.45, 100, 100, 1.0, 0.05, 0.0, "call")
        assert abs(iv - 0.2) < 0.01


class TestMonteCarlo:
    """Tests for Monte Carlo engine."""

    def setup_method(self):
        self.config = SimulationConfig(n_paths=10000, n_steps=50, seed=42, antithetic=True)
        self.engine = MonteCarloEngine(self.config)

    def test_gbm_pricing(self):
        """GBM pricing should be close to Black-Scholes."""
        result = self.engine.price_european(100, 100, 1.0, 0.05, 0.2, "call")
        bs_price = black_scholes_price(100, 100, 1.0, 0.2, 0.05, 0.0, "call")

        assert "price" in result
        assert "std_error" in result
        assert "ci_95" in result
        # MC price should be within 2 std errors of BS
        assert abs(result["price"] - bs_price) < 2 * result["std_error"]

    def test_heston_pricing(self):
        """Heston pricing should run without error."""
        heston = HestonPathGenerator(kappa=2.0, theta=0.04, xi=0.3, rho=-0.7, v0=0.04)
        result = self.engine.price_european(100, 100, 1.0, 0.05, 0.2, "call", generator=heston)

        assert "price" in result
        assert result["price"] > 0

    def test_jump_diffusion_pricing(self):
        """Jump-diffusion pricing should run without error."""
        jd = JumpDiffusionPathGenerator(lambda_jumps=1.0, mu_jump=-0.1, sigma_jump=0.15)
        result = self.engine.price_european(100, 100, 1.0, 0.05, 0.2, "call", generator=jd)

        assert "price" in result
        assert result["price"] > 0

    def test_asian_option(self):
        """Asian option pricing."""
        result = self.engine.price_asian(100, 100, 1.0, 0.05, 0.2, "call", "arithmetic")
        assert result["price"] > 0
        # Asian should be cheaper than European
        euro = self.engine.price_european(100, 100, 1.0, 0.05, 0.2, "call")
        assert result["price"] < euro["price"]

    def test_barrier_option(self):
        """Barrier option pricing."""
        result = self.engine.price_barrier(100, 100, 1.0, 0.05, 0.2, 120, "call", "up-and-out")
        assert result["price"] >= 0
        # Up-and-out should be cheaper than vanilla
        euro = self.engine.price_european(100, 100, 1.0, 0.05, 0.2, "call")
        assert result["price"] <= euro["price"] + 1e-6

    def test_lookback_option(self):
        """Lookback option pricing."""
        result = self.engine.price_lookback(100, 1.0, 0.05, 0.2, "call")
        assert result["price"] > 0

    def test_greeks_pathwise(self):
        """Pathwise Greeks calculation."""
        greeks = self.engine.greeks_pathwise(100, 100, 1.0, 0.05, 0.2, "call")
        assert "delta" in greeks
        assert "gamma" in greeks
        assert "vega" in greeks
        assert "theta" in greeks
        assert "rho" in greeks


class TestVaR:
    """Tests for VaR/CVaR estimation."""

    def test_parametric_var(self):
        """Parametric VaR for normal distribution."""
        mu, sigma = 0.0, 0.01
        var = parametric_var(mu, sigma, 0.95)
        # 95% VaR for N(0, 0.01) = 1.645 * 0.01 = 0.01645
        assert abs(var - 0.01645) < 0.001

    def test_parametric_cvar(self):
        """Parametric CVaR for normal distribution."""
        mu, sigma = 0.0, 0.01
        cvar = parametric_cvar(mu, sigma, 0.95)
        # CVaR = sigma * phi(z) / (1-alpha) where z = -1.645
        expected = 0.01 * stats.norm.pdf(-1.645) / 0.05
        assert abs(cvar - expected) < 0.001

    def test_monte_carlo_var(self):
        """MC VaR estimation."""
        returns = np.random.normal(0, 0.01, 1000)
        var = estimate_var_monte_carlo(returns, 0.95, 10000)
        assert var > 0

    def test_monte_carlo_cvar(self):
        """MC CVaR estimation."""
        returns = np.random.normal(0, 0.01, 1000)
        cvar = estimate_cvar_monte_carlo(returns, 0.95, 10000)
        assert cvar > 0
        assert cvar >= estimate_var_monte_carlo(returns, 0.95, 10000)


class TestStatistics:
    """Tests for statistical analysis functions."""

    def setup_method(self):
        np.random.seed(42)
        self.returns = np.random.normal(0.0005, 0.02, 1000)
        # Add some fat tails
        self.returns[::100] += np.random.normal(0, 0.05, 10)

    def test_jarque_bera(self):
        """JB test should detect non-normality."""
        result = jarque_bera_test(self.returns)
        assert "statistic" in result
        assert "pvalue" in result
        assert "skewness" in result
        assert "kurtosis" in result
        assert "is_normal" in result

    def test_ljung_box(self):
        """Ljung-Box test for autocorrelation."""
        result = ljung_box_test(self.returns, lags=10)
        assert "statistic" in result
        assert "pvalue" in result
        assert "df" in result

    def test_adf_test(self):
        """ADF test for stationarity."""
        result = adf_test(self.returns)
        assert "statistic" in result
        assert "pvalue" in result
        assert "is_stationary" in result

    def test_hurst_exponent(self):
        """Hurst exponent estimation."""
        result = hurst_exponent(self.returns)
        assert "hurst" in result
        assert "interpretation" in result
        assert 0 <= result["hurst"] <= 1

    def test_half_life(self):
        """Half-life of mean reversion."""
        # Create mean-reverting series
        mr_series = np.zeros(500)
        mr_series[0] = 0.01
        for i in range(1, 500):
            mr_series[i] = 0.99 * mr_series[i-1] + np.random.normal(0, 0.001)

        result = half_life_mean_reversion(mr_series)
        assert "half_life" in result
        assert "theta" in result
        assert "mean_reverting" in result

    def test_expected_shortfall(self):
        """Expected shortfall calculation."""
        es = expected_shortfall(self.returns, 0.95)
        assert es > 0
        var = -np.percentile(self.returns, 5)
        assert es >= var  # ES >= VaR

    def test_tail_ratio(self):
        """Tail ratio."""
        tr = tail_ratio(self.returns)
        assert tr > 0

    def test_gain_to_pain(self):
        """Gain to pain ratio."""
        gtp = gain_to_pain_ratio(self.returns)
        assert gtp > 0

    def test_omega_ratio(self):
        """Omega ratio."""
        omega = omega_ratio(self.returns)
        assert omega > 0

    def test_ulcer_index(self):
        """Ulcer index."""
        ui = ulcer_index(self.returns)
        assert ui >= 0

    def test_martin_ratio(self):
        """Martin ratio."""
        mr = martin_ratio(self.returns)
        assert not np.isnan(mr)

    def test_distribution_fitter(self):
        """Distribution fitting."""
        fitter = DistributionFitter(self.returns)
        results = fitter.fit_all()
        assert len(results) > 0
        best = fitter.best_fit()
        assert best is not None
        assert isinstance(best, FitResult)
        assert best.aic < np.inf

    def test_regime_detector(self):
        """Regime detection."""
        detector = RegimeDetector(self.returns, n_regimes=3)
        hmm = detector.fit_hmm()
        assert "regimes" in hmm
        assert "regime_stats" in hmm
        assert len(hmm["regime_stats"]) == 3

    def test_compute_rolling_stats(self):
        """Rolling statistics computation."""
        rolling = compute_rolling_stats(self.returns, window=100, min_periods=20)
        assert len(rolling) == len(self.returns)
        assert "sharpe" in rolling.columns
        assert "var_95" in rolling.columns

    def test_statistical_analyzer(self):
        """Full statistical analyzer."""
        analyzer = StatisticalAnalyzer(self.returns, freq="D")
        report = analyzer.full_report()

        assert "basic_stats" in report
        assert "normality" in report
        assert "performance" in report
        assert "tail_risk" in report
        assert "distribution" in report

    def test_summarize_returns(self):
        """Return summary."""
        summary = summarize_returns(self.returns)
        assert "Sharpe" in summary.index
        assert "Max DD" in summary.index
        assert "VaR 95%" in summary.index


if __name__ == "__main__":
    pytest.main([__file__, "-v"])