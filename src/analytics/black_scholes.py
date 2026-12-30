"""
Black-Scholes Option Pricing Model with Greeks and Implied Volatility.

Implements:
- European call/put pricing
- Greeks: Delta, Gamma, Theta, Vega, Rho
- Implied volatility solver (Newton-Raphson + Brent's method)
- Dividend yield support
- Vectorized operations for batch pricing
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from enum import Enum
from typing import Literal

import numpy as np
from scipy import stats
from scipy.optimize import brentq


class OptionType(Enum):
    CALL = "call"
    PUT = "put"


@dataclass
class Greeks:
    """Option Greeks container."""
    delta: float
    gamma: float
    theta: float  # Per day
    vega: float   # Per 1% vol change
    rho: float    # Per 1% rate change
    # Second-order greeks
    vomma: float = 0.0      # dVega/dVol
    charm: float = 0.0      # dDelta/dTime
    vanna: float = 0.0      # dDelta/dVol
    speed: float = 0.0      # dGamma/dSpot
    zomma: float = 0.0      # dGamma/dVol
    color: float = 0.0      # dGamma/dTime

    def to_dict(self) -> dict:
        return {
            "delta": self.delta,
            "gamma": self.gamma,
            "theta": self.theta,
            "vega": self.vega,
            "rho": self.rho,
            "vomma": self.vomma,
            "charm": self.charm,
            "vanna": self.vanna,
            "speed": self.speed,
            "zomma": self.zomma,
            "color": self.color,
        }


class BlackScholesModel:
    """
    Black-Scholes-Merton model for European options.

    Supports:
    - Continuous dividend yield (q)
    - Vectorized batch pricing
    - Analytical Greeks
    - Implied volatility calculation
    """

    def __init__(self, risk_free_rate: float = 0.05, dividend_yield: float = 0.0):
        """
        Initialize model.

        Args:
            risk_free_rate: Annual risk-free rate (e.g., 0.05 for 5%)
            dividend_yield: Continuous dividend yield (e.g., 0.02 for 2%)
        """
        self.r = risk_free_rate
        self.q = dividend_yield

    def _d1_d2(self, S: float | np.ndarray, K: float | np.ndarray,
               T: float | np.ndarray, sigma: float | np.ndarray) -> tuple:
        """Calculate d1 and d2 for Black-Scholes formula."""
        sqrt_T = np.sqrt(T)
        d1 = (np.log(S / K) + (self.r - self.q + 0.5 * sigma**2) * T) / (sigma * sqrt_T)
        d2 = d1 - sigma * sqrt_T
        return d1, d2

    def price(self, S: float | np.ndarray, K: float | np.ndarray,
              T: float | np.ndarray, sigma: float | np.ndarray,
              option_type: OptionType | str = OptionType.CALL) -> float | np.ndarray:
        """
        Calculate European option price.

        Args:
            S: Spot price(s)
            K: Strike price(s)
            T: Time to expiry in years
            sigma: Volatility (annualized)
            option_type: CALL or PUT

        Returns:
            Option price(s)
        """
        S = np.asarray(S, dtype=np.float64)
        K = np.asarray(K, dtype=np.float64)
        T = np.asarray(T, dtype=np.float64)
        sigma = np.asarray(sigma, dtype=np.float64)

        if isinstance(option_type, str):
            option_type = OptionType(option_type.lower())

        d1, d2 = self._d1_d2(S, K, T, sigma)

        if option_type == OptionType.CALL:
            price = S * np.exp(-self.q * T) * stats.norm.cdf(d1) - \
                    K * np.exp(-self.r * T) * stats.norm.cdf(d2)
        else:
            price = K * np.exp(-self.r * T) * stats.norm.cdf(-d2) - \
                    S * np.exp(-self.q * T) * stats.norm.cdf(-d1)

        # Handle edge cases
        price = np.where(T <= 0, self._intrinsic_value(S, K, option_type), price)
        # For sigma=0, price = discounted intrinsic of forward
        if option_type == OptionType.CALL:
            forward_intrinsic = np.maximum(S * np.exp(-self.q * T) - K * np.exp(-self.r * T), 0)
        else:
            forward_intrinsic = np.maximum(K * np.exp(-self.r * T) - S * np.exp(-self.q * T), 0)
        price = np.where(sigma <= 0, forward_intrinsic, price)

        if np.isscalar(S):
            return float(price)
        return price

    def _intrinsic_value(self, S: np.ndarray, K: np.ndarray,
                          option_type: OptionType) -> np.ndarray:
        """Calculate intrinsic value at expiry."""
        if option_type == OptionType.CALL:
            return np.maximum(S - K, 0)
        return np.maximum(K - S, 0)

    def greeks(self, S: float | np.ndarray, K: float | np.ndarray,
               T: float | np.ndarray, sigma: float | np.ndarray,
               option_type: OptionType | str = OptionType.CALL,
               include_second_order: bool = True) -> Greeks:
        """
        Calculate all Greeks analytically.

        Args:
            S: Spot price
            K: Strike price
            T: Time to expiry (years)
            sigma: Volatility
            option_type: CALL or PUT
            include_second_order: Include second-order Greeks

        Returns:
            Greeks dataclass
        """
        S = np.asarray(S, dtype=np.float64)
        K = np.asarray(K, dtype=np.float64)
        T = np.asarray(T, dtype=np.float64)
        sigma = np.asarray(sigma, dtype=np.float64)

        if isinstance(option_type, str):
            option_type = OptionType(option_type.lower())

        # Handle edge cases
        if np.any(T <= 0) or np.any(sigma <= 0):
            return self._greeks_at_expiry(S, K, option_type)

        d1, d2 = self._d1_d2(S, K, T, sigma)
        sqrt_T = np.sqrt(T)
        pdf_d1 = stats.norm.pdf(d1)
        cdf_d1 = stats.norm.cdf(d1)
        cdf_d2 = stats.norm.cdf(d2)
        cdf_neg_d1 = stats.norm.cdf(-d1)
        cdf_neg_d2 = stats.norm.cdf(-d2)

        disc_q = np.exp(-self.q * T)
        disc_r = np.exp(-self.r * T)

        # First-order Greeks
        if option_type == OptionType.CALL:
            delta = disc_q * cdf_d1
            theta = (-S * disc_q * pdf_d1 * sigma / (2 * sqrt_T)
                     - self.r * K * disc_r * cdf_d2
                     + self.q * S * disc_q * cdf_d1)
            rho = K * T * disc_r * cdf_d2
        else:
            delta = -disc_q * cdf_neg_d1
            theta = (-S * disc_q * pdf_d1 * sigma / (2 * sqrt_T)
                     + self.r * K * disc_r * cdf_neg_d2
                     - self.q * S * disc_q * cdf_neg_d1)
            rho = -K * T * disc_r * cdf_neg_d2

        gamma = disc_q * pdf_d1 / (S * sigma * sqrt_T)
        vega = S * disc_q * sqrt_T * pdf_d1 / 100  # Per 1% vol change
        theta = theta / 365  # Per day

        greeks = Greeks(
            delta=delta,
            gamma=gamma,
            theta=theta,
            vega=vega,
            rho=rho / 100,  # Per 1% rate change
        )

        if include_second_order:
            # Second-order Greeks
            greeks.vomma = vega * d1 * d2 / sigma
            greeks.charm = -self.q * disc_q * cdf_d1 - disc_q * pdf_d1 * (2 * (self.r - self.q) * T - d2 * sigma * sqrt_T) / (2 * T * sigma * sqrt_T)
            greeks.vanna = -disc_q * pdf_d1 * d2 / sigma
            greeks.speed = -gamma / S * (d1 / (sigma * sqrt_T) + 1)
            greeks.zomma = gamma * (d1 * d2 - 1) / sigma
            greeks.color = -gamma * (self.r - self.q + sigma**2 / 2 + (d1 * d2 - 1) / (2 * T))

        # Return scalar if inputs were scalar
        if np.isscalar(S):
            return Greeks(
                delta=float(greeks.delta),
                gamma=float(greeks.gamma),
                theta=float(greeks.theta),
                vega=float(greeks.vega),
                rho=float(greeks.rho),
                vomma=float(greeks.vomma),
                charm=float(greeks.charm),
                vanna=float(greeks.vanna),
                speed=float(greeks.speed),
                zomma=float(greeks.zomma),
                color=float(greeks.color),
            )
        return greeks

    def _greeks_at_expiry(self, S: np.ndarray, K: np.ndarray,
                           option_type: OptionType) -> Greeks:
        """Greeks at expiry (T=0)."""
        intrinsic = self._intrinsic_value(S, K, option_type)
        if option_type == OptionType.CALL:
            delta = np.where(S > K, 1.0, 0.0)
        else:
            delta = np.where(S < K, -1.0, 0.0)

        return Greeks(
            delta=delta,
            gamma=0.0,
            theta=0.0,
            vega=0.0,
            rho=0.0,
        )

    def implied_volatility(self, price: float | np.ndarray, S: float | np.ndarray,
                           K: float | np.ndarray, T: float | np.ndarray,
                           option_type: OptionType | str = OptionType.CALL,
                           max_iter: int = 100, tol: float = 1e-8) -> float | np.ndarray:
        """
        Calculate implied volatility using Brent's method (robust) with Newton-Raphson fallback.

        Args:
            price: Market price of option
            S: Spot price
            K: Strike price
            T: Time to expiry (years)
            option_type: CALL or PUT
            max_iter: Maximum iterations
            tol: Convergence tolerance

        Returns:
            Implied volatility (annualized)
        """
        # Check if inputs are scalars before converting
        scalar_input = np.isscalar(price)

        price = np.asarray(price, dtype=np.float64)
        S = np.asarray(S, dtype=np.float64)
        K = np.asarray(K, dtype=np.float64)
        T = np.asarray(T, dtype=np.float64)

        # Handle 0-dimensional arrays
        if price.ndim == 0:
            scalar_input = True

        if isinstance(option_type, str):
            option_type = OptionType(option_type.lower())

        # Vectorized implementation using Brent's method
        def iv_scalar(p, s, k, t, opt_type):
            # Check intrinsic value bounds
            intrinsic = max(s - k, 0) if opt_type == OptionType.CALL else max(k - s, 0)
            if p <= intrinsic + 1e-10:
                return 0.0

            # Upper bound check
            max_price = s if opt_type == OptionType.CALL else k
            if p >= max_price - 1e-10:
                return 5.0  # Cap at 500% vol

            def objective(sig):
                return self.price(s, k, t, sig, opt_type) - p

            try:
                return brentq(objective, 1e-6, 5.0, xtol=tol, maxiter=max_iter)
            except ValueError:
                # Fallback to Newton-Raphson
                sig = 0.3  # Initial guess
                for _ in range(max_iter):
                    model_price = self.price(s, k, t, sig, opt_type)
                    greeks = self.greeks(s, k, t, sig, opt_type, include_second_order=False)
                    vega = greeks.vega * 100  # Convert back from per-1%
                    if vega < 1e-10:
                        break
                    diff = model_price - p
                    sig = sig - diff / vega
                    if sig <= 0:
                        sig = 1e-6
                    if abs(diff) < tol:
                        return sig
                return sig

        if scalar_input:
            return iv_scalar(price.item(), S.item(), K.item(), T.item(), option_type)

        # Vectorized
        result = np.zeros_like(price)
        for i in range(len(price)):
            result[i] = iv_scalar(price[i], S[i], K[i], T[i], option_type)
        return result


# Convenience functions
def black_scholes_price(S: float, K: float, T: float, sigma: float,
                         r: float = 0.05, q: float = 0.0,
                         option_type: str = "call") -> float:
    """Convenience function for single option price."""
    model = BlackScholesModel(r, q)
    return float(model.price(S, K, T, sigma, OptionType(option_type)))


def black_scholes_greeks(S: float, K: float, T: float, sigma: float,
                          r: float = 0.05, q: float = 0.0,
                          option_type: str = "call") -> Greeks:
    """Convenience function for single option Greeks."""
    model = BlackScholesModel(r, q)
    return model.greeks(S, K, T, sigma, OptionType(option_type))


def implied_volatility(price: float, S: float, K: float, T: float,
                        r: float = 0.05, q: float = 0.0,
                        option_type: str = "call") -> float:
    """Convenience function for single implied volatility."""
    model = BlackScholesModel(r, q)
    return float(model.implied_volatility(price, S, K, T, OptionType(option_type)))


# Futures option pricing (Black-76 model)
class Black76Model:
    """
    Black-76 model for options on futures.

    Formula: C = e^(-rT)[F*N(d1) - K*N(d2)]
    where d1 = (ln(F/K) + 0.5*sigma^2*T) / (sigma*sqrt(T))
    """

    def __init__(self, risk_free_rate: float = 0.05):
        self.r = risk_free_rate

    def price(self, F: float, K: float, T: float, sigma: float,
              option_type: OptionType | str = OptionType.CALL) -> float:
        """Price option on futures."""
        if isinstance(option_type, str):
            option_type = OptionType(option_type.lower())

        d1 = (np.log(F / K) + 0.5 * sigma**2 * T) / (sigma * np.sqrt(T))
        d2 = d1 - sigma * np.sqrt(T)
        disc = np.exp(-self.r * T)

        if option_type == OptionType.CALL:
            return disc * (F * stats.norm.cdf(d1) - K * stats.norm.cdf(d2))
        return disc * (K * stats.norm.cdf(-d2) - F * stats.norm.cdf(-d1))

    def greeks(self, F: float, K: float, T: float, sigma: float,
               option_type: OptionType | str = OptionType.CALL) -> Greeks:
        """Calculate Greeks for futures options."""
        if isinstance(option_type, str):
            option_type = OptionType(option_type.lower())

        d1 = (np.log(F / K) + 0.5 * sigma**2 * T) / (sigma * np.sqrt(T))
        d2 = d1 - sigma * np.sqrt(T)
        sqrt_T = np.sqrt(T)
        pdf_d1 = stats.norm.pdf(d1)
        disc = np.exp(-self.r * T)

        if option_type == OptionType.CALL:
            delta = disc * stats.norm.cdf(d1) / F  # Delta wrt futures price
        else:
            delta = -disc * stats.norm.cdf(-d1) / F

        gamma = disc * pdf_d1 / (F * sigma * sqrt_T)
        vega = F * disc * sqrt_T * pdf_d1 / 100
        theta = (-F * disc * pdf_d1 * sigma / (2 * sqrt_T)
                 - self.r * disc * (F * stats.norm.cdf(d1) - K * stats.norm.cdf(d2))
                 if option_type == OptionType.CALL else
                 -F * disc * pdf_d1 * sigma / (2 * sqrt_T)
                 + self.r * disc * (K * stats.norm.cdf(-d2) - F * stats.norm.cdf(-d1))) / 365
        rho = -T * disc * (F * stats.norm.cdf(d1) - K * stats.norm.cdf(d2)
                           if option_type == OptionType.CALL else
                           K * stats.norm.cdf(-d2) - F * stats.norm.cdf(-d1)) / 100

        return Greeks(delta=delta, gamma=gamma, theta=theta, vega=vega, rho=rho)


if __name__ == "__main__":
    # Quick test
    model = BlackScholesModel(r=0.05, q=0.0)

    S, K, T, sigma = 100, 100, 1.0, 0.2

    call_price = model.price(S, K, T, sigma, OptionType.CALL)
    put_price = model.price(S, K, T, sigma, OptionType.PUT)

    print(f"Call: {call_price:.4f}, Put: {put_price:.4f}")

    greeks = model.greeks(S, K, T, sigma, OptionType.CALL)
    print(f"Greeks: {greeks.to_dict()}")

    # Test IV
    iv = model.implied_volatility(call_price, S, K, T, OptionType.CALL)
    print(f"Implied Vol: {iv:.4f} (target: {sigma:.4f})")