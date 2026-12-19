# Thinking Patterns & Design Decisions

This document captures the reasoning behind key architectural and strategic decisions in Liquidation Hunter.

---

## Pattern 1: Dual-Sided Hawkes Process

### Problem
Liquidation cascades create self-exciting dynamics: long liquidations → sell pressure → more long liquidations. Standard Hawkes processes model aggregate intensity, but we need directional separation.

### Solution
Two independent recursive trackers per symbol:
- `λ_long(t)`: Intensity of LONG liquidations (traders with long positions getting liquidated)
- `λ_short(t)`: Intensity of SHORT liquidations

### Mathematical Foundation
```
λ_long(t) = μ + Σ α_long · size_i · exp(-β(t - t_i))  for long liquidations
λ_short(t) = μ + Σ α_short · size_j · exp(-β(t - t_j)) for short liquidations
λ_net(t) = λ_long(t) - λ_short(t)
cascade_ratio = max(λ_long, λ_short) / μ
```

### Why Recursive O(1)?
- Exact Hawkes requires O(n) history traversal per event
- With 1000s of liquidations/minute, O(n) is prohibitive
- Recursive form: `λ_new = λ_old * exp(-βΔt) + α·size`
- Matches exact within 1e-9 (validated in tests)

### Stationarity Constraint
```
α / β < 1  (enforced at config validation)
```
Prevents explosive intensity growth. Calibrated values typically α/β ≈ 0.05-0.2.

### Directional Logic
- **Momentum Mode** (Strategies 1, 3, 5): 
  - `λ_long ↑` → Sell pressure → SHORT signal
  - `λ_short ↑` → Buy pressure → LONG signal
- **Reversion Mode** (Strategies 2, 4):
  - Inverted: Extreme cascade = exhaustion → mean reversion
  - `λ_long ↑↑` → Cascade exhausted → LONG signal (fade)

---

## Pattern 2: Multi-Level OFI with Exponential Decay

### Problem
Level 1 OFI is noisy. Deeper levels add signal but with diminishing reliability. Need weighted aggregation.

### Solution
```
OFI = (Σ w_i · Q_bid_i - Σ w_i · Q_ask_i) / (Σ w_i · Q_bid_i + Σ w_i · Q_ask_i)
w_i = exp(-decay · i)  for i = 1..levels
```

### Design Choices
- **10-15 levels**: Binance provides 20, but >15 adds noise
- **Decay 0.2-0.3**: Level 1 weight ≈ 1.0, Level 10 ≈ 0.14-0.05
- **Normalization**: Denominator prevents magnitude bias
- **Event OFI option**: Cont-Kukanov-Stoikov for tick-level precision

### Why Not Volume-Weighted?
- Order book depth ≠ executed volume
- OFI measures *imbalance of intent*, not execution
- Better leading indicator for short-term direction

---

## Pattern 3: Logistic Signal Combination

### Problem
Hawkes (cascade intensity) and OFI (order flow pressure) capture different market microstructures. Need principled combination.

### Solution
```
P(Up) = σ(w₀ + w₁·λ_net + w₂·OFI + w₃·log(cascade_ratio) + w₄·implied_prob)
```

### Feature Engineering
| Feature | Source | Meaning |
|---------|--------|---------|
| λ_net | Hawkes | Net liquidation pressure |
| OFI | Order book | Limit order imbalance |
| log(cascade_ratio) | Hawkes | Cascade strength (log for stationarity) |
| implied_prob | Book microprice | Short-term price pressure |

### Calibration
- Offline MLE on historical data
- L-BFGS-B optimization with bounds
- Labels: 5-min forward returns (configurable horizon)
- Recalibrate monthly

### Thresholds (Gates)
All must pass for signal:
1. `cascade_ratio ≥ CASCADE_THRESHOLD` (cascade exists)
2. `|OFI| ≥ OFI_THRESHOLD` (order flow confirms)
3. `edge ≥ MIN_EDGE` (profit after fees)
4. `cooldown expired` (no recent signal)

---

## Pattern 4: Realistic Paper Trading

### Problem
Backtests overestimate performance. Need realistic simulation for strategy validation.

### Simulation Components

#### Latency (250ms default)
```
Signal generated at t
→ Wait latency_ms ± jitter
→ Fill against book at t+latency
```
- Configurable per strategy (100-500ms)
- Jitter prevents gaming

#### Book-Sweep Slippage
```
Market buy $10,000:
  Level 1: $50,000 @ 50,000 → take $50,000
  Level 2: $30,000 @ 50,001 → take $30,000
  Level 3: $20,000 @ 50,002 → take $20,000
  Avg fill = weighted average
```
- Uses actual L2 depth at fill time
- Not fixed bps - reflects real liquidity

#### Fee Deduction
- Applied immediately on fill
- 0.05% taker fee (Binance default)
- Reduces equity before PnL calculation

#### Risk Controls (Same as Live)
- Stop-loss / Take-profit
- Max hold time
- Daily drawdown kill-switch
- Position limits

### Why Not Event-Based Backtest?
- Replay mode uses deterministic clock
- Same code path as live
- Latency simulation makes it realistic
- No look-ahead bias possible

---

## Pattern 5: Unified Multi-Strategy Database

### Problem
Running 5 strategies produces fragmented data. Need unified schema for cross-strategy analysis.

### Schema Design Principles
1. **Normalized**: No duplicate strategy config in trades table
2. **Time-series optimized**: Nanosecond timestamps, indexed
3. **Append-only**: Trades/signals never modified after insert
4. **Audit trail**: Parameter changes tracked

### Key Tables
```sql
strategies          -- 5 rows, static config
strategy_runs       -- One per session
trades              -- Every fill (entry + exit)
signals             -- Every signal (executed or not)
equity_curve        -- Periodic equity snapshots
market_snapshots    -- Optional high-freq market data
```

### Views for Analysis
```sql
v_strategy_performance    -- Aggregate per strategy
v_symbol_performance      -- Per symbol across strategies
v_time_of_day_performance -- Hourly patterns
v_hold_time_performance   -- Hold duration buckets
```

### Why SQLite?
- Zero config, embedded
- WAL mode = concurrent reads during writes
- Portable (single file backup)
- Sufficient for < 1M trades/day
- Can migrate to PostgreSQL if needed

---

## Pattern 6: Systemd User Services for Deployment

### Problem
Need production-grade process management without root/sudo.

### Solution
User-level systemd services with resource limits:
```ini
[Service]
MemoryHigh=1G
MemoryMax=1.5G
MemorySwapMax=0
CPUQuota=30%
NoNewPrivileges=yes
PrivateTmp=yes
```

### Benefits
- Auto-restart on crash
- Resource isolation (OOM kill per strategy)
- No swap = predictable latency
- CPU quota prevents one strategy starving others
- Journal logging = centralized logs
- `loginctl enable-linger` = auto-start on boot

### Why Not Docker?
- Simpler for single-host deployment
- Direct access to host network (lower latency)
- Easier debugging (journalctl, direct file access)
- Docker adds overhead for Python processes
- Can still containerize later if needed

---

## Pattern 7: Configuration via .env Files

### Problem
5 strategies × many parameters = configuration explosion.

### Solution
- Base config: `.env.example` → `.env`
- Per-strategy overrides: `strategies/strategy_X.env`
- Pydantic Settings: type validation, computed properties
- Runtime override: `ENV_FILE=strategy_1.env python -m src.main`

### Validation
```python
@model_validator(mode="after")
def validate_stationarity(self) -> Settings:
    if self.hawkes_alpha / self.hawkes_beta >= 1.0:
        raise ValueError("Stationarity violated: alpha/beta >= 1")
```

### Live Trading Gates
```python
if self.execution_mode in ("live", "delta") and self.delta_env == "live":
    missing = []
    if not self.allow_live_trading: missing.append("ALLOW_LIVE_TRADING=true")
    if self.live_confirm != "I_UNDERSTAND_REAL_MONEY": missing.append("LIVE_CONFIRM=...")
    if self.max_live_notional_usd <= 0: missing.append("MAX_LIVE_NOTIONAL_USD>0")
    if missing: raise ValueError(f"LIVE TRADING BLOCKED: {missing}")
```

---

## Pattern 8: Clock Abstraction for Replay

### Problem
Need exact reproducibility for backtesting and unit tests.

### Solution
```python
class Clock(ABC):
    @abstractmethod
    def now_ns(self) -> int: ...
    @abstractmethod
    async def sleep(self, seconds: float): ...

class LiveClock(Clock):      # Real time
class ReplayClock(Clock):    # Deterministic, speed-controlled
```

### Usage
- PaperBroker uses `clock.sleep(latency/1000)` for latency simulation
- ReplayFeed uses `clock.now_ns()` for timestamps
- Tests use `ReplayClock` with instant `sleep` = fast deterministic tests

---

## Pattern 9: Strategy Mode Inversion

### Problem
Same Hawkes+OFI signals should support both momentum and mean reversion.

### Solution
Single `STRATEGY_MODE` parameter:
```python
if strategy_mode == "momentum":
    # λ_long ↑ → SHORT (sell pressure)
    # λ_short ↑ → LONG (buy pressure)
    direction = LONG if lambda_net < 0 else SHORT
else:  # reversion
    # Extreme λ = exhaustion → fade
    direction = LONG if lambda_net > threshold else SHORT
```

### Why Not Separate Engines?
- Code reuse: 90% identical logic
- Parameter sweep: Test both modes on same data
- A/B comparison: Same infrastructure, different config

---

## Pattern 10: Kill-Switch as Daily Reset

### Problem
Catastrophic loss protection without manual intervention.

### Implementation
```python
# Checked every main loop iteration (1s)
daily_pnl = equity - daily_start_equity
drawdown_pct = -daily_pnl / daily_start_equity

if drawdown_pct >= MAX_DAILY_DRAWDOWN:
    kill_switch_hit = True
    flatten_all_positions()  # Market orders at current price
    # Strategy stops trading until daily reset
```

### Daily Reset
- At midnight UTC (or configurable)
- `daily_start_equity = current_equity`
- `kill_switch_hit = False`
- New `strategy_run` created

### Why Not Per-Trade Stop?
- Per-trade SL handles individual risk
- Kill-switch handles *correlated* risk (regime change)
- Prevents "death by 1000 cuts" during flash crashes

---

## Anti-Patterns Avoided

| Anti-Pattern | Avoided By |
|--------------|------------|
| Look-ahead bias | ReplayClock, same code path live/paper |
| Overfitting | Walk-forward calibration, out-of-sample test |
| Survivorship bias | All signals logged (executed or not) |
| Curve-fitting | Fixed thresholds, monthly recalibration only |
| Latency arbitrage | Explicit latency simulation in paper mode |
| Configuration drift | Versioned .env files, parameter audit table |
| Single point of failure | Independent strategies, isolated processes |
| Resource contention | Systemd CPU/Memory quotas per service |

---

## Future Thinking Patterns

### 1. Regime Detection
- Add HMM to detect volatility/trend regimes
- Auto-switch strategy parameters per regime

### 2. Portfolio-Level Risk
- Current: Independent per-strategy risk
- Future: Cross-strategy correlation monitoring
- Dynamic capital allocation

### 3. Alternative Data
- Funding rates, open interest, options flow
- On-chain metrics for crypto
- News sentiment for equities

### 4. Execution Optimization
- Smart order routing (maker/taker optimization)
- TWAP/VWAP for larger sizes
- Cross-exchange arbitrage hedging

### 5. ML Enhancement
- Replace logistic with gradient boosting
- Feature engineering: microstructure features
- Online learning for parameter adaptation

---

*Document Version: 1.0*
*Author: artorais742 (gauravftj@gmail.com)*
*Project: Liquidation Hunter*
*Last Updated: 2024*