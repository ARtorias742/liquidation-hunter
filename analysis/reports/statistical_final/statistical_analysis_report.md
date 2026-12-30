# Comprehensive Statistical Analysis Report

**Generated**: 2026-12-30 14:26:49
**Data Points**: 10000
**Mean Return**: 0.0030%
**Volatility**: 2.2568%

## 1. Black-Scholes Model Validation

### Put-Call Parity Tests

| Test Case | Call | Put | C-P (LHS) | S*e^(-qT)-K*e^(-rT) (RHS) | Diff | Pass |
|-----------|------|-----|-----------|---------------------------|------|------|
| ATM 1Y | 10.4506 | 5.5735 | 4.877058 | 4.877058 | 0.00e+00 | ✅ |
| OTM Call 6M | 4.2258 | 11.5099 | -7.284090 | -7.284090 | 0.00e+00 | ✅ |
| ITM Call 3M | 12.8582 | 1.7402 | 11.117998 | 11.117998 | 1.07e-14 | ✅ |
| ATM 1M high vol | 4.8043 | 4.3887 | 0.415634 | 0.415634 | 0.00e+00 | ✅ |
| Long-dated ATM | 6.8384 | 2.0802 | 4.758129 | 4.758129 | 3.55e-15 | ✅ |

### Implied Volatility Recovery

| Test Case | True Vol | IV Call | IV Put | Error Call | Error Put |
|-----------|----------|---------|--------|------------|-----------|
| ATM 1Y | 0.2000 | 0.200000 | 0.200000 | 5.47e-12 | 5.47e-12 |
| OTM Call 6M | 0.2500 | 0.250000 | 0.250000 | 4.86e-13 | 4.86e-13 |
| ITM Call 3M | 0.3000 | 0.300000 | 0.300000 | 1.48e-11 | 1.48e-11 |
| ATM 1M high vol | 0.4000 | 0.400000 | 0.400000 | 6.03e-14 | 6.05e-14 |
| Long-dated ATM | 0.1500 | 0.150000 | 0.150000 | 2.21e-13 | 2.21e-13 |

### Greeks Validation (ATM 1Y)

| Greek | Value |
|-------|-------|
| delta | 0.636831 |
| gamma | 0.018762 |
| theta | -0.017573 |
| vega | 0.375240 |
| rho | 0.532325 |
| vomma | 0.098501 |
| charm | -0.065667 |
| vanna | -0.281430 |
| speed | -0.000516 |
| zomma | -0.088885 |
| color | 0.007575 |

## 2. Monte Carlo Simulation Results

### Model Comparison (European Call ATM 1Y)

| Model | MC Price | Std Error | 95% CI | BS Price | Error | Rel Error % | Time (s) |
|-------|----------|-----------|--------|----------|-------|-------------|----------|
| GBM | 10.3601 | 0.065545 | [10.2316, 10.4885] | 10.4506 | 0.090533 | 0.8663% | 0.54 |
| Heston | 10.3786 | 0.054575 | [10.2716, 10.4856] | 10.4506 | 0.071991 | 0.6889% | 1.15 |
| JumpDiffusion | 13.2208 | 0.083362 | [13.0574, 13.3842] | 10.4506 | 2.770189 | 26.5075% | 1.21 |

### Exotic Options (GBM)

| Option | Price | Std Error |
|--------|-------|-----------|
| asian_arithmetic | 5.7786 | 0.035908 |
| asian_geometric | 5.5640 | 0.034680 |
| barrier_up_and_out | 1.3493 | 0.015267 |
| barrier_down_and_out | 10.2817 | 0.065624 |
| lookback_floating_call | 13.4027 | 0.043728 |
| lookback_fixed_call | 18.2809 | 0.068538 |

### Greeks (Pathwise)

| Greek | Value |
|-------|-------|
| delta | 0.639011 |
| gamma | 0.014303 |
| vega | 0.369077 |
| theta | 0.017454 |
| rho | 0.535408 |

### Convergence

| Paths | Price | Std Error | Error vs BS |
|-------|-------|-----------|-------------|
| 1,000 | 10.241765 | 0.458745 | 0.208818 |
| 5,000 | 10.422247 | 0.208108 | 0.028336 |
| 10,000 | 10.352771 | 0.147158 | 0.097812 |
| 50,000 | 10.360051 | 0.065545 | 0.090533 |
| 100,000 | 10.387316 | 0.046417 | 0.063268 |

## 3. Statistical Analysis

### Basic Statistics

| Metric | Value |
|--------|-------|
| n_obs | 10000.000000 |
| mean | 0.000030 |
| std | 0.022568 |
| min | -0.117872 |
| max | 0.105672 |
| skewness | -0.037497 |
| kurtosis | 1.962069 |
| median | 0.000267 |
| q25 | -0.010549 |
| q75 | 0.010861 |
| iqr | 0.021410 |

### Performance Metrics (Annualized)

| Metric | Value |
|--------|-------|
| annualized_return | 0.0075 |
| annualized_vol | 0.3583 |
| total_return | -0.8948 |
| max_drawdown | -0.9754 |
| sharpe_ratio | 0.0210 |
| sortino_ratio | 0.0296 |
| calmar_ratio | 0.0077 |
| win_rate | 0.5079 |
| profit_factor | 1.0037 |
| gain_to_pain | 1.0037 |
| omega_ratio | 1.0037 |
| ulcer_index | 0.6645 |
| martin_ratio | 0.0000 |

### Tail Risk

| Metric | Value |
|--------|-------|
| var_95 | 0.039669 |
| var_99 | 0.061977 |
| cvar_95 | 0.053473 |
| cvar_99 | 0.073145 |
| tail_ratio | 0.977494 |
| max_loss | -0.117872 |
| max_gain | 0.105672 |

### Normality Test (Jarque-Bera)

- **Statistic**: 1606.3911
- **P-value**: 0.000000
- **Skewness**: -0.0375
- **Excess Kurtosis**: 1.9621
- **Normal?**: No ❌


### Stationarity Test (ADF)

- **Statistic**: 0.1462
- **P-value**: 0.558137
- **Stationary?**: No


### Hurst Exponent

- **H**: 0.6788
- **Interpretation**: trending


### Mean Reversion Half-Life

- **Half-life**: 0.12 periods
- **Theta (speed)**: 5.550120
- **Long-term mean**: 0.000029
- **Mean reverting?**: Yes


### Distribution Fitting (Top 5 by AIC)

| Distribution | Log-Lik | AIC | BIC | KS Stat | KS P-value |
|--------------|---------|-----|-----|---------|------------|
| laplace | 24391.04 | -48778.08 | -48763.66 | 0.0143 | 0.0335 |

### Regime Detection (HMM)

| Regime | Mean | Std | Count | Fraction |
|--------|------|-----|-------|----------|
| 0 | -0.039317 | 0.014593 | 1235 | 12.35% |
| 1 | 0.000438 | 0.010570 | 7635 | 76.35% |
| 2 | 0.040273 | 0.014383 | 1130 | 11.30% |

### Volatility Regimes

| Regime | Mean Vol | Count | Fraction |
|--------|----------|-------|----------|
| 0 | 0.016343 | 2936 | 29.42% |
| 1 | 0.022483 | 5212 | 52.22% |
| 2 | 0.029627 | 1833 | 18.36% |

### Additional Tail Metrics

| Metric | Value |
|--------|-------|
| expected_shortfall_95 | 0.053473 |
| expected_shortfall_99 | 0.073145 |
| tail_ratio | 0.977494 |
| gain_to_pain | 1.003733 |
| omega_ratio | 1.003733 |
| ulcer_index | 0.664489 |
| martin_ratio | 0.000045 |

## 4. VaR / CVaR Analysis

### Comparison of Methods (95% Confidence)

| Method | VaR 95% | CVaR 95% |
|--------|---------|----------|
| Historical | 0.039669 | 0.053473 |
| Parametric | 0.037091 | 0.046522 |
| Monte Carlo | 0.037060 | 0.046569 |

### Backtest (VaR 95% Historical)

- **Exceedances**: 500 / 10000 = 5.0000%
- **Expected**: 5.00%
- **Kupiec Test p-value**: 1.000000
- **Pass?**: Yes


## 5. Rolling Statistics Summary

- **Mean Rolling Sharpe**: 0.0348
- **Mean Rolling Sortino**: 0.0892
- **Mean Rolling VaR 95%**: 0.038495
- **Mean Rolling Max DD**: -34.0798%

### Latest Rolling Values

| Metric | Value |
|--------|-------|
| mean | -0.000606 |
| std | 0.022453 |
| skew | 0.082961 |
| kurtosis | 1.540209 |
| sharpe | -0.428656 |
| sortino | -0.621712 |
| var_95 | 0.037280 |
| cvar_95 | 0.052385 |
| max_drawdown | -0.434934 |
| autocorr_1 | 0.064149 |
| autocorr_5 | -0.011983 |

---

*Report generated by Liquidation Hunter Statistical Analysis Framework*