# Hawkes Process - Technical Documentation

## Mathematical Foundation

### Univariate Hawkes Process

A Hawkes process is a self-exciting point process where each event increases the probability of future events.

**Conditional Intensity Function:**
```
λ(t) = μ + Σ α · κ(t - t_i)  for all t_i < t
```

Where:
- `μ` = baseline intensity (background rate)
- `α` = excitation magnitude 
- `κ(·)` = kernel function (decay)
- `t_i` = past event times

### Exponential Kernel (Used in This System)

```
κ(t) = β · exp(-β · t)
```

**Recursive Update (O(1) per event):**
```
λ(t_k) = μ + (λ(t_{k-1}) - μ) · exp(-β · Δt) + α · size_weight
```

Where:
- `Δt = t_k - t_{k-1}` (time since last event)
- `size_weight = log1p(notional / W_REF)` (normalized size)

### Stationarity Condition

For the process to be stationary (not explode):
```
α / β < 1  (for exponential kernel)
```

**Our defaults:** α=0.0005, β=0.1 → α/β = 0.005 ✓

### Half-Life

Time for excitation to decay by 50%:
```
t_half = ln(2) / β
```

**Our default:** β=0.1 → t_half = 6.93 seconds

---

## Dual-Sided Implementation

### Two Independent Trackers Per Symbol

| Tracker | Event Type | Market Pressure | Price Expectation |
|---------|------------|-----------------|-------------------|
| **λ_long** | Long liquidations (BUY side) | Sell pressure | DOWN |
| **λ_short** | Short liquidations (SELL side) | Buy pressure | UP |

### Key Derived Metrics

```python
# Net directional intensity
lambda_net = lambda_short - lambda_long
# Positive = net buy pressure (shorts liquidated)
# Negative = net sell pressure (longs liquidated)

# Cascade ratio (how many x baseline)
cascade_ratio = max(lambda_long, lambda_short) / mu

# Cascade direction
if lambda_long > lambda_short: direction = "DOWN"
else: direction = "UP"
```

---

## Parameter Calibration

### MLE Calibration (Offline)

**Log-Likelihood:**
```
L = Σ log(λ(t_i)) - ∫_0^T λ(t) dt
```

For exponential kernel, the integral has closed form:
```
∫ λ(t) dt = μ·T + Σ (α·size_i / β) · (1 - exp(-β·(T - t_i)))
```

**Optimization:** L-BFGS-B with bounds:
- μ ∈ (0, 1]
- α ∈ [0, 1]  
- β ∈ (0, 10]
- Constraint: α/β < 1

### Running Calibration

```bash
# Collect data first (run live for 2+ hours)
python -m src.main &

# Calibrate on last 2 hours
python -m scripts.calibrate_hawkes --all --hours 2 --save

# Results saved to database, auto-loaded on restart
```

### Parameter Sensitivity Guide

| Parameter | Increase Effect | Decrease Effect | Typical Range |
|-----------|-----------------|-----------------|---------------|
| **μ** | Fewer cascades detected | More cascades (more noise) | 0.0005 - 0.01 |
| **α** | Stronger excitation, longer cascades | Weaker cascade detection | 0.0001 - 0.002 |
| **β** | Faster decay, shorter memory | Slower decay, longer memory | 0.05 - 0.5 |
| **W_REF** | Larger liquidations needed | Smaller liquidations trigger | 50k - 500k USD |

### Regime-Adaptive Parameters

```python
# Adjust based on market volatility regime
def adjust_hawkes_params(volatility_percentile):
    if volatility_percentile > 80:      # High vol
        return {"mu": 0.002, "alpha": 0.001, "beta": 0.2}
    elif volatility_percentile < 20:    # Low vol
        return {"mu": 0.0005, "alpha": 0.0003, "beta": 0.05}
    else:                                # Normal
        return {"mu": 0.001, "alpha": 0.0005, "beta": 0.1}
```

---

## Validation: Recursive vs Exact

The O(1) recursive implementation matches the O(n) exact formula within 1e-9.

**Test Results:**
```
Recursive vs Exact Validation:
- Simple sequence: PASSED (max error: 2.3e-16)
- Random events: PASSED (max error: 8.7e-15) 
- High frequency: PASSED (max error: 1.2e-14)
- State consistency: PASSED
```

---

## Integration with Strategy

### Feature Extraction for Probability Model

```python
def extract_features(tracker, ofi_state):
    mu = tracker.params.mu
    lambda_long, lambda_short = tracker.get_intensities()
    
    # Feature 1: Normalized net intensity
    x1 = (lambda_short - lambda_long) / mu
    
    # Feature 2: OFI (already normalized [-1, 1])
    x2 = ofi_state.ofi_value if ofi_state else 0.0
    
    # Feature 3: Log cascade ratio
    cascade_ratio = max(lambda_long, lambda_short) / mu
    x3 = math.log(max(cascade_ratio, 1.0))
    
    return np.array([x1, x2, x3])
```

### Logistic Model

```
P(Up) = σ(w₀ + w₁·x₁ + w₂·x₂ + w₃·x₃)

Default weights (pre-calibrated):
w₀ = 0.0     # Intercept
w₁ = 1.0     # Net intensity weight
w₂ = 1.5     # OFI weight (strongest predictor)
w₃ = 0.5     # Cascade ratio weight
```

---

## Monitoring & Diagnostics

### Dashboard Metrics

| Metric | Healthy Range | Alert If |
|--------|---------------|----------|
| **λ_long** | 0.001 - 0.1 | > 1.0 (extreme cascade) |
| **λ_short** | 0.001 - 0.1 | > 1.0 (extreme cascade) |
| **λ_net** | -0.1 to 0.1 | > 0.5 or < -0.5 |
| **Cascade Ratio** | 1.0 - 3.0 | > 10 (major cascade) |
| **Event Rate** | 0.1 - 10/min | 0 (feed issue) |

### Debugging Commands

```python
# Check tracker state
tracker = hawkes.get_tracker("BTCUSDT")
print(tracker.get_stats())

# Output:
{
    "symbol": "BTCUSDT",
    "lambda_long": 0.0034,
    "lambda_short": 0.0012,
    "lambda_net": -0.0022,
    "cascade_ratio": 3.4,
    "cascade_direction": "DOWN",
    "long_events": 15,
    "short_events": 8,
    "params": {"mu": 0.001, "alpha": 0.0005, "beta": 0.1, "stationarity": 0.005}
}
```

---

## Research Extensions

### 1. Multi-Scale Hawkes
Track multiple timeframes simultaneously:
- Fast (β=1.0): Scalping cascades
- Medium (β=0.1): Standard cascades (default)
- Slow (β=0.01): Structural cascades

### 2. Marked Hawkes with Price Impact
```python
# Weight excitation by price impact of liquidation
size_weight = log1p(notional / W_REF) * price_impact_factor
```

### 3. Cross-Asset Hawkes
```python
# BTC cascade → ETH cascade (lead-lag)
# Model cross-excitation between symbols
```

### 4. Hawkes with Regime Switching
```python
# Different (μ, α, β) per volatility regime
# Hidden Markov Model for regime detection
```

---

## References

1. **Hawkes, A.G. (1971)** - "Spectra of some self-exciting and mutually exciting point processes"
2. **Bacry et al. (2015)** - "Hawkes processes in finance"
3. **Hardiman et al. (2013)** - "Critical reflexivity in financial markets"
4. **Filimonov & Sornette (2012)** - "Quantifying reflexivity in financial markets"