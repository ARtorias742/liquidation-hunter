#!/usr/bin/env python3
"""
Comprehensive Statistical Analysis Runner.

Runs:
1. Black-Scholes option pricing validation
2. Monte Carlo simulations (GBM, Heston, Jump-Diffusion)
3. Statistical analysis of returns (normality, stationarity, regimes)
4. Tail risk measures (VaR, CVaR, Expected Shortfall)
5. Distribution fitting
6. Regime detection

Generates detailed reports in analysis/reports/
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.analytics.black_scholes import (
    BlackScholesModel,
    Black76Model,
    OptionType,
    black_scholes_price,
    black_scholes_greeks,
    implied_volatility,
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
)

from loguru import logger


def setup_logging(output_dir: Path):
    """Setup logging to file and console."""
    logger.remove()
    logger.add(sys.stdout, level="INFO", format="<green>{time:HH:mm:ss}</green> | <level>{level: <8}</level> | {message}")
    logger.add(output_dir / "analysis.log", level="DEBUG", rotation="10 MB")


def generate_synthetic_returns(n: int = 10000, regime_switch: bool = True) -> np.ndarray:
    """Generate synthetic returns for testing."""
    np.random.seed(42)

    if regime_switch:
        # Two regimes: low vol and high vol
        n1 = n // 2
        n2 = n - n1
        regime1 = np.random.normal(0.0005, 0.01, n1)
        regime2 = np.random.normal(-0.0002, 0.03, n2)
        returns = np.concatenate([regime1, regime2])
        # Shuffle to make it more realistic
        np.random.shuffle(returns)
    else:
        # Single regime with fat tails
        returns = np.random.normal(0.0003, 0.015, n)
        # Add fat tails
        outlier_idx = np.random.choice(n, size=n//50, replace=False)
        returns[outlier_idx] += np.random.normal(0, 0.05, len(outlier_idx))

    return returns


def run_black_scholes_analysis(output_dir: Path) -> dict:
    """Run Black-Scholes analysis and validation."""
    logger.info("Running Black-Scholes analysis...")

    model = BlackScholesModel(risk_free_rate=0.05, dividend_yield=0.0)

    results = {
        "pricing_tests": [],
        "greeks_tests": [],
        "iv_tests": [],
        "put_call_parity": [],
        "black76_tests": [],
    }

    # Test cases: (S, K, T, sigma, description)
    test_cases = [
        (100, 100, 1.0, 0.20, "ATM 1Y"),
        (100, 110, 0.5, 0.25, "OTM Call 6M"),
        (100, 90, 0.25, 0.30, "ITM Call 3M"),
        (100, 100, 0.0833, 0.40, "ATM 1M high vol"),
        (50, 50, 2.0, 0.15, "Long-dated ATM"),
    ]

    for S, K, T, sigma, desc in test_cases:
        # Call and Put prices
        call_price = model.price(S, K, T, sigma, OptionType.CALL)
        put_price = model.price(S, K, T, sigma, OptionType.PUT)

        # Put-call parity: C - P = S*e^(-qT) - K*e^(-rT)
        parity_lhs = call_price - put_price
        parity_rhs = S * np.exp(-model.q * T) - K * np.exp(-model.r * T)
        parity_diff = abs(parity_lhs - parity_rhs)

        results["put_call_parity"].append({
            "description": desc,
            "call_price": float(call_price),
            "put_price": float(put_price),
            "parity_lhs": float(parity_lhs),
            "parity_rhs": float(parity_rhs),
            "difference": float(parity_diff),
            "parity_holds": parity_diff < 1e-10,
        })

        # Greeks
        call_greeks = model.greeks(S, K, T, sigma, OptionType.CALL)
        put_greeks = model.greeks(S, K, T, sigma, OptionType.PUT)

        results["greeks_tests"].append({
            "description": desc,
            "call_greeks": call_greeks.to_dict(),
            "put_greeks": put_greeks.to_dict(),
        })

        # Implied volatility recovery
        iv_call = model.implied_volatility(call_price, S, K, T, OptionType.CALL)
        iv_put = model.implied_volatility(put_price, S, K, T, OptionType.PUT)

        results["iv_tests"].append({
            "description": desc,
            "true_vol": sigma,
            "iv_call": float(iv_call),
            "iv_put": float(iv_put),
            "error_call": float(abs(iv_call - sigma)),
            "error_put": float(abs(iv_put - sigma)),
        })

    # Black-76 (futures options) test
    b76 = Black76Model(risk_free_rate=0.05)
    F, K, T, sigma = 100, 100, 1.0, 0.2
    call_fut = b76.price(F, K, T, sigma, OptionType.CALL)
    put_fut = b76.price(F, K, T, sigma, OptionType.PUT)
    greeks_fut = b76.greeks(F, K, T, sigma, OptionType.CALL)

    results["black76_tests"].append({
        "futures_price": F,
        "strike": K,
        "time": T,
        "vol": sigma,
        "call_price": float(call_fut),
        "put_price": float(put_fut),
        "greeks": greeks_fut.to_dict(),
    })

    logger.success(f"Black-Scholes analysis complete. {len(test_cases)} test cases.")
    return results


def run_monte_carlo_analysis(output_dir: Path) -> dict:
    """Run Monte Carlo simulations."""
    logger.info("Running Monte Carlo analysis...")

    config = SimulationConfig(n_paths=50000, n_steps=252, seed=42, antithetic=True)
    engine = MonteCarloEngine(config)

    results = {
        "european_options": {},
        "exotic_options": {},
        "model_comparison": {},
        "greeks": {},
        "convergence": {},
    }

    S0, K, T, r, sigma = 100, 100, 1.0, 0.05, 0.2

    # European options under different models
    models = {
        "GBM": GBMPathGenerator(),
        "Heston": HestonPathGenerator(kappa=2.0, theta=0.04, xi=0.3, rho=-0.7, v0=0.04),
        "JumpDiffusion": JumpDiffusionPathGenerator(lambda_jumps=1.0, mu_jump=-0.1, sigma_jump=0.15),
    }

    bs_price = black_scholes_price(S0, K, T, sigma, r, 0.0, "call")

    for name, gen in models.items():
        logger.info(f"  Pricing under {name}...")
        result = engine.price_european(S0, K, T, r, sigma, "call", generator=gen)
        results["model_comparison"][name] = {
            "mc_price": result["price"],
            "mc_std_error": result["std_error"],
            "mc_ci_95": result["ci_95"],
            "bs_price": bs_price,
            "error": abs(result["price"] - bs_price),
            "relative_error_pct": abs(result["price"] - bs_price) / bs_price * 100,
            "time_seconds": result["time_seconds"],
        }

    # Exotic options (GBM only)
    logger.info("  Pricing exotic options...")
    results["exotic_options"]["asian_arithmetic"] = engine.price_asian(S0, K, T, r, sigma, "call", "arithmetic")
    results["exotic_options"]["asian_geometric"] = engine.price_asian(S0, K, T, r, sigma, "call", "geometric")
    results["exotic_options"]["barrier_up_and_out"] = engine.price_barrier(S0, K, T, r, sigma, 120, "call", "up-and-out")
    results["exotic_options"]["barrier_down_and_out"] = engine.price_barrier(S0, K, T, r, sigma, 80, "call", "down-and-out")
    results["exotic_options"]["lookback_floating_call"] = engine.price_lookback(S0, T, r, sigma, "call")
    results["exotic_options"]["lookback_fixed_call"] = engine.price_lookback(S0, T, r, sigma, "call", fixed_strike=100)

    # Greeks via pathwise
    logger.info("  Computing Greeks...")
    greeks = engine.greeks_pathwise(S0, K, T, r, sigma, "call")
    results["greeks"] = greeks

    # Convergence test
    logger.info("  Testing convergence...")
    path_counts = [1000, 5000, 10000, 50000, 100000]
    convergence = []
    for n_paths in path_counts:
        cfg = SimulationConfig(n_paths=n_paths, n_steps=252, seed=42, antithetic=True)
        eng = MonteCarloEngine(cfg)
        res = eng.price_european(S0, K, T, r, sigma, "call")
        convergence.append({
            "n_paths": n_paths,
            "price": res["price"],
            "std_error": res["std_error"],
            "error_vs_bs": abs(res["price"] - bs_price),
        })
    results["convergence"] = convergence

    logger.success("Monte Carlo analysis complete.")
    return results


def run_statistical_analysis(output_dir: Path, returns: np.ndarray) -> dict:
    """Run comprehensive statistical analysis."""
    logger.info("Running statistical analysis...")

    analyzer = StatisticalAnalyzer(returns, freq="D")
    report = analyzer.full_report()

    # Distribution fitting details
    fitter = DistributionFitter(returns)
    all_fits = fitter.fit_all()

    # Regime detection
    detector = RegimeDetector(returns, n_regimes=3)
    hmm_result = detector.fit_hmm()
    vol_regimes = detector.volatility_regimes()
    trend_regimes = detector.trend_regimes()

    # Rolling statistics
    rolling = compute_rolling_stats(returns, window=252, min_periods=60)

    # Additional tail risk
    tail_metrics = {
        "expected_shortfall_95": expected_shortfall(returns, 0.95),
        "expected_shortfall_99": expected_shortfall(returns, 0.99),
        "tail_ratio": tail_ratio(returns),
        "gain_to_pain": gain_to_pain_ratio(returns),
        "omega_ratio": omega_ratio(returns),
        "ulcer_index": ulcer_index(returns),
        "martin_ratio": martin_ratio(returns),
    }

    results = {
        "full_report": report,
        "distribution_fits": [f.to_dict() for f in all_fits],
        "best_fit": all_fits[0].to_dict() if all_fits else None,
        "regime_detection": {
            "hmm": hmm_result,
            "volatility_regimes": vol_regimes,
            "trend_regimes": trend_regimes,
        },
        "rolling_stats_summary": {
            "mean_sharpe": float(rolling["sharpe"].mean()),
            "mean_sortino": float(rolling["sortino"].mean()),
            "mean_var_95": float(rolling["var_95"].mean()),
            "mean_max_dd": float(rolling["max_drawdown"].mean()),
            "latest": rolling.iloc[-1].to_dict() if len(rolling) > 0 else {},
        },
        "tail_metrics": tail_metrics,
    }

    # Save rolling stats to CSV
    rolling.to_csv(output_dir / "rolling_statistics.csv")
    logger.success("Statistical analysis complete.")
    return results


def run_var_analysis(output_dir: Path, returns: np.ndarray) -> dict:
    """Run VaR/CVaR analysis with multiple methods."""
    logger.info("Running VaR/CVaR analysis...")

    confidence_levels = [0.90, 0.95, 0.99, 0.995]
    n_sim = 100000

    results = {
        "historical": {},
        "parametric": {},
        "monte_carlo": {},
        "backtest": {},
    }

    for cl in confidence_levels:
        # Historical
        var_hist = -np.percentile(returns, (1 - cl) * 100)
        cvar_hist = expected_shortfall(returns, cl)

        # Parametric
        mu, sigma = np.mean(returns), np.std(returns, ddof=1)
        var_par = parametric_var(mu, sigma, cl)
        cvar_par = parametric_cvar(mu, sigma, cl)

        # Monte Carlo
        var_mc = estimate_var_monte_carlo(returns, cl, n_sim)
        cvar_mc = estimate_cvar_monte_carlo(returns, cl, n_sim)

        results["historical"][f"var_{int(cl*100)}"] = float(var_hist)
        results["historical"][f"cvar_{int(cl*100)}"] = float(cvar_hist)
        results["parametric"][f"var_{int(cl*100)}"] = float(var_par)
        results["parametric"][f"cvar_{int(cl*100)}"] = float(cvar_par)
        results["monte_carlo"][f"var_{int(cl*100)}"] = float(var_mc)
        results["monte_carlo"][f"cvar_{int(cl*100)}"] = float(cvar_mc)

    # Simple backtest: count exceedances
    var_95_hist = results["historical"]["var_95"]
    exceedances = np.sum(returns < -var_95_hist)
    exceedance_rate = exceedances / len(returns)
    expected_rate = 0.05

    results["backtest"]["var_95_exceedances"] = int(exceedances)
    results["backtest"]["var_95_exceedance_rate"] = float(exceedance_rate)
    results["backtest"]["expected_rate"] = expected_rate
    results["backtest"]["kupiec_pvalue"] = float(
        stats.binomtest(exceedances, len(returns), expected_rate, alternative="two-sided").pvalue
    )

    logger.success("VaR/CVaR analysis complete.")
    return results


def generate_report(output_dir: Path, all_results: dict, returns: np.ndarray):
    """Generate comprehensive markdown report."""
    logger.info("Generating report...")

    report_path = output_dir / "statistical_analysis_report.md"

    with open(report_path, "w") as f:
        f.write("# Comprehensive Statistical Analysis Report\n\n")
        f.write(f"**Generated**: {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write(f"**Data Points**: {len(returns)}\n")
        f.write(f"**Mean Return**: {np.mean(returns)*100:.4f}%\n")
        f.write(f"**Volatility**: {np.std(returns, ddof=1)*100:.4f}%\n\n")

        # --- Black-Scholes ---
        f.write("## 1. Black-Scholes Model Validation\n\n")
        bs = all_results["black_scholes"]
        f.write("### Put-Call Parity Tests\n\n")
        f.write("| Test Case | Call | Put | C-P (LHS) | S*e^(-qT)-K*e^(-rT) (RHS) | Diff | Pass |\n")
        f.write("|-----------|------|-----|-----------|---------------------------|------|------|\n")
        for t in bs["put_call_parity"]:
            f.write(f"| {t['description']} | {t['call_price']:.4f} | {t['put_price']:.4f} | "
                    f"{t['parity_lhs']:.6f} | {t['parity_rhs']:.6f} | {t['difference']:.2e} | "
                    f"{'✅' if t['parity_holds'] else '❌'} |\n")

        f.write("\n### Implied Volatility Recovery\n\n")
        f.write("| Test Case | True Vol | IV Call | IV Put | Error Call | Error Put |\n")
        f.write("|-----------|----------|---------|--------|------------|-----------|\n")
        for t in bs["iv_tests"]:
            f.write(f"| {t['description']} | {t['true_vol']:.4f} | {t['iv_call']:.6f} | {t['iv_put']:.6f} | "
                    f"{t['error_call']:.2e} | {t['error_put']:.2e} |\n")

        f.write("\n### Greeks Validation (ATM 1Y)\n\n")
        g = bs["greeks_tests"][0]["call_greeks"]
        f.write("| Greek | Value |\n")
        f.write("|-------|-------|\n")
        for k, v in g.items():
            f.write(f"| {k} | {v:.6f} |\n")

        # --- Monte Carlo ---
        f.write("\n## 2. Monte Carlo Simulation Results\n\n")
        mc = all_results["monte_carlo"]

        f.write("### Model Comparison (European Call ATM 1Y)\n\n")
        f.write("| Model | MC Price | Std Error | 95% CI | BS Price | Error | Rel Error % | Time (s) |\n")
        f.write("|-------|----------|-----------|--------|----------|-------|-------------|----------|\n")
        for name, res in mc["model_comparison"].items():
            ci_str = f"[{res['mc_ci_95'][0]:.4f}, {res['mc_ci_95'][1]:.4f}]"
            f.write(f"| {name} | {res['mc_price']:.4f} | {res['mc_std_error']:.6f} | "
                    f"{ci_str} | {res['bs_price']:.4f} | {res['error']:.6f} | "
                    f"{res['relative_error_pct']:.4f}% | {res['time_seconds']:.2f} |\n")

        f.write("\n### Exotic Options (GBM)\n\n")
        f.write("| Option | Price | Std Error |\n")
        f.write("|--------|-------|-----------|\n")
        for name, res in mc["exotic_options"].items():
            f.write(f"| {name} | {res['price']:.4f} | {res['std_error']:.6f} |\n")

        f.write("\n### Greeks (Pathwise)\n\n")
        f.write("| Greek | Value |\n")
        f.write("|-------|-------|\n")
        for k, v in mc["greeks"].items():
            f.write(f"| {k} | {v:.6f} |\n")

        f.write("\n### Convergence\n\n")
        f.write("| Paths | Price | Std Error | Error vs BS |\n")
        f.write("|-------|-------|-----------|-------------|\n")
        for c in mc["convergence"]:
            f.write(f"| {c['n_paths']:,} | {c['price']:.6f} | {c['std_error']:.6f} | {c['error_vs_bs']:.6f} |\n")

        # --- Statistical Analysis ---
        f.write("\n## 3. Statistical Analysis\n\n")
        stat = all_results["statistical"]
        basic = stat["full_report"]["basic_stats"]
        perf = stat["full_report"]["performance"]
        tail = stat["full_report"]["tail_risk"]
        norm = stat["full_report"]["normality"]
        stat_adf = stat["full_report"]["stationarity"]
        hurst = stat["full_report"]["hurst"]
        mr = stat["full_report"]["mean_reversion"]

        f.write("### Basic Statistics\n\n")
        f.write("| Metric | Value |\n")
        f.write("|--------|-------|\n")
        for k, v in basic.items():
            f.write(f"| {k} | {v:.6f} |\n")

        f.write("\n### Performance Metrics (Annualized)\n\n")
        f.write("| Metric | Value |\n")
        f.write("|--------|-------|\n")
        for k, v in perf.items():
            f.write(f"| {k} | {v:.4f} |\n")

        f.write("\n### Tail Risk\n\n")
        f.write("| Metric | Value |\n")
        f.write("|--------|-------|\n")
        for k, v in tail.items():
            f.write(f"| {k} | {v:.6f} |\n")

        f.write("\n### Normality Test (Jarque-Bera)\n\n")
        f.write(f"- **Statistic**: {norm['statistic']:.4f}\n")
        f.write(f"- **P-value**: {norm['pvalue']:.6f}\n")
        f.write(f"- **Skewness**: {norm['skewness']:.4f}\n")
        f.write(f"- **Excess Kurtosis**: {norm['kurtosis']:.4f}\n")
        f.write(f"- **Normal?**: {'Yes' if norm['is_normal'] else 'No'} ✅\n\n" if norm['is_normal'] else f"- **Normal?**: No ❌\n\n")

        f.write("\n### Stationarity Test (ADF)\n\n")
        f.write(f"- **Statistic**: {stat_adf['statistic']:.4f}\n")
        f.write(f"- **P-value**: {stat_adf['pvalue']:.6f}\n")
        f.write(f"- **Stationary?**: {'Yes' if stat_adf['is_stationary'] else 'No'}\n\n")

        f.write("\n### Hurst Exponent\n\n")
        f.write(f"- **H**: {hurst['hurst']:.4f}\n")
        f.write(f"- **Interpretation**: {hurst['interpretation']}\n\n")

        f.write("\n### Mean Reversion Half-Life\n\n")
        f.write(f"- **Half-life**: {mr['half_life']:.2f} periods\n")
        f.write(f"- **Theta (speed)**: {mr['theta']:.6f}\n")
        f.write(f"- **Long-term mean**: {mr['mu']:.6f}\n")
        f.write(f"- **Mean reverting?**: {'Yes' if mr['mean_reverting'] else 'No'}\n\n")

        # Distribution fitting
        f.write("\n### Distribution Fitting (Top 5 by AIC)\n\n")
        f.write("| Distribution | Log-Lik | AIC | BIC | KS Stat | KS P-value |\n")
        f.write("|--------------|---------|-----|-----|---------|------------|\n")
        for fit in stat["distribution_fits"][:5]:
            f.write(f"| {fit['distribution']} | {fit['log_likelihood']:.2f} | {fit['aic']:.2f} | "
                    f"{fit['bic']:.2f} | {fit['ks_statistic']:.4f} | {fit['ks_pvalue']:.4f} |\n")

        # Regime detection
        f.write("\n### Regime Detection (HMM)\n\n")
        hmm = stat["regime_detection"]["hmm"]
        if "regime_stats" in hmm:
            f.write("| Regime | Mean | Std | Count | Fraction |\n")
            f.write("|--------|------|-----|-------|----------|\n")
            for rs in hmm["regime_stats"]:
                f.write(f"| {rs['regime']} | {rs['mean']:.6f} | {rs['std']:.6f} | {rs['count']} | {rs['fraction']:.2%} |\n")

        f.write("\n### Volatility Regimes\n\n")
        vol = stat["regime_detection"]["volatility_regimes"]
        if "regime_stats" in vol:
            f.write("| Regime | Mean Vol | Count | Fraction |\n")
            f.write("|--------|----------|-------|----------|\n")
            for rs in vol["regime_stats"]:
                f.write(f"| {rs['regime']} | {rs['mean_vol']:.6f} | {rs['count']} | {rs['fraction']:.2%} |\n")

        # Tail metrics
        f.write("\n### Additional Tail Metrics\n\n")
        tm = stat["tail_metrics"]
        f.write("| Metric | Value |\n")
        f.write("|--------|-------|\n")
        for k, v in tm.items():
            f.write(f"| {k} | {v:.6f} |\n")

        # --- VaR Analysis ---
        f.write("\n## 4. VaR / CVaR Analysis\n\n")
        var = all_results["var"]
        f.write("### Comparison of Methods (95% Confidence)\n\n")
        f.write("| Method | VaR 95% | CVaR 95% |\n")
        f.write("|--------|---------|----------|\n")
        f.write(f"| Historical | {var['historical']['var_95']:.6f} | {var['historical']['cvar_95']:.6f} |\n")
        f.write(f"| Parametric | {var['parametric']['var_95']:.6f} | {var['parametric']['cvar_95']:.6f} |\n")
        f.write(f"| Monte Carlo | {var['monte_carlo']['var_95']:.6f} | {var['monte_carlo']['cvar_95']:.6f} |\n")

        f.write("\n### Backtest (VaR 95% Historical)\n\n")
        bt = var["backtest"]
        f.write(f"- **Exceedances**: {bt['var_95_exceedances']} / {len(returns)} = {bt['var_95_exceedance_rate']:.4%}\n")
        f.write(f"- **Expected**: 5.00%\n")
        f.write(f"- **Kupiec Test p-value**: {bt['kupiec_pvalue']:.6f}\n")
        f.write(f"- **Pass?**: {'Yes' if bt['kupiec_pvalue'] > 0.05 else 'No'}\n\n")

        # Rolling stats summary
        f.write("\n## 5. Rolling Statistics Summary\n\n")
        rs = stat["rolling_stats_summary"]
        f.write(f"- **Mean Rolling Sharpe**: {rs['mean_sharpe']:.4f}\n")
        f.write(f"- **Mean Rolling Sortino**: {rs['mean_sortino']:.4f}\n")
        f.write(f"- **Mean Rolling VaR 95%**: {rs['mean_var_95']:.6f}\n")
        f.write(f"- **Mean Rolling Max DD**: {rs['mean_max_dd']:.4%}\n")

        if rs.get("latest"):
            f.write("\n### Latest Rolling Values\n\n")
            f.write("| Metric | Value |\n")
            f.write("|--------|-------|\n")
            for k, v in rs["latest"].items():
                if not np.isnan(v):
                    f.write(f"| {k} | {v:.6f} |\n")

        f.write("\n---\n\n*Report generated by Liquidation Hunter Statistical Analysis Framework*")

    logger.success(f"Report saved to {report_path}")


def save_json_results(output_dir: Path, all_results: dict):
    """Save all results as JSON for programmatic access."""
    json_path = output_dir / "analysis_results.json"

    # Convert numpy types to Python types
    def convert(obj):
        if isinstance(obj, (np.integer, np.floating)):
            return float(obj)
        elif isinstance(obj, np.ndarray):
            return obj.tolist()
        elif isinstance(obj, dict):
            return {k: convert(v) for k, v in obj.items()}
        elif isinstance(obj, list):
            return [convert(v) for v in obj]
        elif isinstance(obj, (np.bool_, bool)):
            return bool(obj)
        elif obj is None or isinstance(obj, (str, int, float)):
            return obj
        else:
            return str(obj)

    with open(json_path, "w") as f:
        json.dump(convert(all_results), f, indent=2)

    logger.success(f"JSON results saved to {json_path}")


def main():
    parser = argparse.ArgumentParser(description="Run comprehensive statistical analysis")
    parser.add_argument("--output-dir", default="analysis/reports", help="Output directory")
    parser.add_argument("--data-file", help="CSV/NPY file with returns data (optional)")
    parser.add_argument("--n-samples", type=int, default=10000, help="Synthetic data size if no file")
    parser.add_argument("--regime-switch", action="store_true", help="Use regime-switching synthetic data")
    parser.add_argument("--skip-mc", action="store_true", help="Skip Monte Carlo (faster)")
    parser.add_argument("--skip-bs", action="store_true", help="Skip Black-Scholes (faster)")

    args = parser.parse_args()

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    setup_logging(output_dir)

    logger.info("=" * 60)
    logger.info("Starting Comprehensive Statistical Analysis")
    logger.info("=" * 60)

    # Load or generate returns data
    if args.data_file:
        data_path = Path(args.data_file)
        if data_path.suffix == ".npy":
            returns = np.load(data_path)
        elif data_path.suffix == ".csv":
            df = pd.read_csv(data_path)
            # Assume first numeric column is returns
            numeric_cols = df.select_dtypes(include=[np.number]).columns
            returns = df[numeric_cols[0]].values
        else:
            logger.error(f"Unsupported file format: {data_path.suffix}")
            sys.exit(1)
        logger.info(f"Loaded {len(returns)} returns from {data_path}")
    else:
        returns = generate_synthetic_returns(args.n_samples, args.regime_switch)
        logger.info(f"Generated {len(returns)} synthetic returns")

    # Run analyses
    all_results = {
        "metadata": {
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
            "n_samples": len(returns),
            "mean_return": float(np.mean(returns)),
            "std_return": float(np.std(returns, ddof=1)),
        }
    }

    if not args.skip_bs:
        all_results["black_scholes"] = run_black_scholes_analysis(output_dir)

    if not args.skip_mc:
        all_results["monte_carlo"] = run_monte_carlo_analysis(output_dir)

    all_results["statistical"] = run_statistical_analysis(output_dir, returns)
    all_results["var"] = run_var_analysis(output_dir, returns)

    # Generate report
    generate_report(output_dir, all_results, returns)

    # Save JSON
    save_json_results(output_dir, all_results)

    # Save returns for reference
    np.save(output_dir / "returns.npy", returns)

    logger.success("=" * 60)
    logger.success("Analysis Complete!")
    logger.success(f"Results in: {output_dir}")
    logger.success("=" * 60)


if __name__ == "__main__":
    main()