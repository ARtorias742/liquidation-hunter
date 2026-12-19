# Order Flow Imbalance (OFI) - Technical Documentation

## Mathematical Definition

### Static OFI (Multi-Level)

```
OFI = (Σ w_i · Q_bid_i - Σ w_i · Q_ask_i) / (Σ w_i · Q_bid_i + Σ w_i · Q_ask_i)
```

Where:
- `Q_bid_i`, `Q_ask_i` = quantities at level i (0 = best bid/ask)
- `w_i = exp(-depth_decay · i)` = exponential depth weight
- `i = 0, 1, ..., N-1` (top N levels)

**Range:** [-1, 1]
- OFI = +1: Pure bid pressure (buying)
- OFI = -1: Pure ask pressure (selling)
- OFI = 0: Balanced book

### Depth Weights (Default: depth_decay=0.3, N=10)

| Level i | Weight (raw) | Weight (normalized) |
|---------|--------------|---------------------|
| 0 (best) | 1.000 | 0.259 |
| 1 | 0.741 | 0.191 |
| 2 | 0.549 | 0.141 |
| 3 | 0.407 | 0.104 |
| 4 | 0.301 | 0.077 |
| 5 | 0.223 | 0.057 |
| 6 | 0.165 | 0.042 |
| 7 | 0.122 | 0.031 |
| 8 | 0.091 | 0.023 |
| 9 | 0.067 | 0.017 |
| **Sum** | **3.866** | **1.000** |

---

## Event OFI (Cont-Kukanov-Stoikov)

Alternative definition using **changes** in quantities:

```
OFI_Δ = (Σ w_i · ΔQ_bid_i - Σ w_i · ΔQ_ask_i) / (Σ w_i · |ΔQ_bid_i| + Σ w_i · |ΔQ_ask_i|)
```

Where `ΔQ = Q_current - Q_previous` (change since last update).

**Advantages:**
- Captures active order flow (not just static snapshot)
- Less sensitive to stale quotes
- Better for high-frequency signals

**Our Implementation:** Both available via `OFIConfig.event_mode`

---

## Implementation Details

### OFICalculator Class

```python
from src.signals.ofi import OFICalculator, OFIConfig, compute_ofi_from_snapshot

# Initialize with custom config
config = OFIConfig(levels=10, depth_decay=0.3)
ofi_calc = OFICalculator(config)

# Update on each depth event
depth_event = DepthEvent(
    symbol="BTCUSDT",
    bids=[[50000, 1.5], [49999, 2.0], ...],
    asks=[[50001, 1.2], [50002, 1.8], ...],
    timestamp_exchange=1234567890,
    timestamp_local=time.perf_counter_ns()
)

state = ofi_calc.update(depth_event)
print(state.ofi_value)  # Current OFI [-1, 1]
print(state.bid_quantities)  # Top N bid quantities
print(state.ask_quantities)  # Top N ask quantities
```

### Standalone Functions

```python
# From order book snapshot
ofi, weighted_bid, weighted_ask = compute_ofi_from_snapshot(
    bids=[[50000, 1.5], [49999, 2.0], ...],
    asks=[[50001, 1.2], [50002, 1.8], ...],
    levels=10,
    depth_decay=0.3
)

# Delta OFI (change-based)
ofi_delta = compute_ofi_delta(
    prev_bids=[[50000, 1.5], ...],
    prev_asks=[[50001, 1.2], ...],
    curr_bids=[[50000, 1.3], ...],  # Bid qty decreased
    curr_asks=[[50001, 1.5], ...],  # Ask qty increased
    levels=10,
    depth_decay=0.3
)
# Negative = net selling pressure
```

---

## Normalization

### Z-Score Normalization (Rolling)

```python
from src.signals.ofi import normalize_ofi

# Maintain rolling window of OFI values
ofi_history = []  # Last 100+ values

# Normalize current OFI
normalized = normalize_ofi(current_ofi, ofi_history, min_periods=50)
# Returns z-score clipped to [-5, 5]
```

**Why normalize?**
- OFI distribution changes with volatility
- Z-score makes thresholds consistent across regimes
- Enables fixed OFI_THRESHOLD across all market conditions

### OFI to Probability

```python
from src.signals.ofi import ofi_to_probability

# Convert OFI to P(Up) using sigmoid
p_up = ofi_to_probability(ofi, temperature=1.0)

# Temperature controls sensitivity
# temp=0.5: sharper (more confident)
# temp=2.0: softer (less confident)
```

---

## Parameter Tuning

### Depth Decay (`depth_decay`)

| Value | Characteristic | Best For |
|-------|----------------|----------|
| **0.1** | Slow decay, deep levels matter | Large cap, thick books |
| **0.3** | **Default** - balanced | General use |
| **0.5** | Fast decay, top 2-3 levels dominate | Thin books, scalping |
| **1.0** | Very aggressive, mostly level 0 | HFT, very liquid |

### Number of Levels (`levels`)

| Exchange | Max Levels | Recommended |
|----------|------------|-------------|
| **Binance Futures** | 20 | 10-15 |
| **Delta Exchange** | 20 | 10-15 |
| **NSE (via vendor)** | 5-20 | 5-10 |
| **MCX** | 5-10 | 5 |

**Trade-off:** More levels = more info but more noise. 10 is sweet spot for Binance.

---

## Signal Interpretation

### OFI + Cascade Alignment

| Cascade Direction | Required OFI | Signal |
|-------------------|--------------|--------|
| **DOWN** (λ_long > λ_short) | OFI < -threshold | **SHORT** |
| **UP** (λ_short > λ_long) | OFI > +threshold | **LONG** |
| Any | |OFI| < threshold | **NONE** |
| DOWN | OFI > 0 | **NONE** (divergence) |
| UP | OFI < 0 | **NONE** (divergence) |

### OFI Threshold Guidelines

| Market | Threshold | Rationale |
|--------|-----------|-----------|
| **BTCUSDT** (liquid) | 0.10-0.15 | Tight books, small OFI meaningful |
| **ETHUSDT** (liquid) | 0.10-0.15 | Similar to BTC |
| **SOLUSDT** (less liquid) | 0.15-0.25 | Wider spreads, need stronger signal |
| **Altcoins** | 0.20-0.30 | Noisy books, higher threshold |
| **Equities (NSE)** | 0.15-0.20 | Different microstructure |

---

## Integration with Hawkes

### Joint Signal Logic

```
1. Hawkes detects cascade (λ_long or λ_short spikes)
   ↓
2. Determine cascade direction (UP/DOWN)
   ↓
3. Check OFI magnitude (|OFI| > threshold)
   ↓
4. Check OFI direction agreement
   ↓
5. Compute model probability P(Up)
   ↓
6. Compare with implied probability (book pressure)
   ↓
7. Edge = |P(model) - P(implied)| - fees
   ↓
8. If edge > min_edge: EMIT SIGNAL
```

### Why Both Are Needed

| Signal Alone | Problem | Solution |
|--------------|---------|----------|
| **Hawkes only** | Detects cascades but not all cascades lead to continuation | OFI confirms active flow in cascade direction |
| **OFI only** | High OFI can be market making, not directional | Hawkes confirms forced liquidation (real pressure) |

**Together:** Hawkes = "WHY" (forced liquidation), OFI = "NOW" (current flow)

---

## Monitoring & Diagnostics

### Dashboard Metrics

| Metric | Healthy Range | Alert If |
|--------|---------------|----------|
| **OFI** | -0.5 to +0.5 | Stuck at ±1 (stale book) |
| **Weighted Bid Sum** | > 0 | = 0 (no bids) |
| **Weighted Ask Sum** | > 0 | = 0 (no asks) |
| **Update Frequency** | 10-100/sec | < 1/sec (feed issue) |

### Debugging

```python
# Get current OFI state
state = ofi_calc.get_state("BTCUSDT")
print(state.to_dict())

# Output:
{
    "symbol": "BTCUSDT",
    "ofi": -0.234,
    "bid_quantities": [1.5, 2.0, 1.8, ...],
    "ask_quantities": [1.2, 1.8, 2.1, ...],
    "timestamp_exchange": 1234567890,
    "timestamp_local": 71234567890123,
    "weight_sum_bid": 4.2,
    "weight_sum_ask": 6.8
}
```

---

## Research Extensions

### 1. Volume-Weighted OFI
```python
# Weight by recent volume at each price level
w_i = volume_at_level_i * exp(-depth_decay * i)
```

### 2. OFI with Trade Flow
```python
# Combine book OFI with aggressive trade flow
ofi_combined = 0.7 * ofi_book + 0.3 * ofi_trades
```

### 3. Cross-Asset OFI
```python
# BTC OFI leads ETH OFI
# Model lead-lag relationships
```

### 4. Toxic OFI (Adverse Selection)
```python
# Detect informed trading via OFI patterns
# High OFI + low volume = potential toxicity
```

---

## References

1. **Cont, Kukanov, Stoikov (2014)** - "The price impact of order flow imbalance"
2. **Gould et al. (2013)** - "Limit order books"
3. **Biais et al. (1995)** - "Market microstructure"
4. **Cartea, Jaimungal, Penalva (2015)** - "Algorithmic and high-frequency trading"