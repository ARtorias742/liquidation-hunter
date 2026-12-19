-- =====================================================================
-- Unified Multi-Strategy Trade Performance Database Schema
-- Version: 1.0
-- Purpose: Clean, normalized schema for tracking 5 strategies across
--          all commodities/platforms with live data tracking
-- =====================================================================

-- Enable foreign keys and WAL mode for better concurrency
PRAGMA foreign_keys = ON;
PRAGMA journal_mode = WAL;
PRAGMA synchronous = NORMAL;
PRAGMA cache_size = -32768;  -- 32MB cache
PRAGMA temp_store = MEMORY;

-- =====================================================================
-- CORE TABLES
-- =====================================================================

-- Strategies table: Each strategy configuration
CREATE TABLE IF NOT EXISTS strategies (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    name            TEXT NOT NULL UNIQUE,           -- e.g., 'Momentum_Aggressive'
    description     TEXT,
    mode            TEXT NOT NULL CHECK (mode IN ('momentum', 'reversion')),
    asset_class     TEXT NOT NULL CHECK (asset_class IN ('crypto', 'equities', 'commodities')),
    exchange        TEXT NOT NULL,                   -- 'binance', 'delta', 'nse', 'mcx'
    symbols_csv     TEXT NOT NULL,                   -- comma-separated
    config_json     TEXT NOT NULL,                   -- full config as JSON
    initial_capital REAL NOT NULL DEFAULT 2000,      -- INR
    target_profit   REAL NOT NULL DEFAULT 500,       -- INR minimum profit target
    is_active       INTEGER NOT NULL DEFAULT 1,
    created_at      INTEGER NOT NULL DEFAULT (strftime('%s', 'now')),
    updated_at      INTEGER NOT NULL DEFAULT (strftime('%s', 'now'))
);

-- Strategy runs: Each time a strategy is executed (session)
CREATE TABLE IF NOT EXISTS strategy_runs (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    strategy_id         INTEGER NOT NULL REFERENCES strategies(id) ON DELETE CASCADE,
    run_id              TEXT NOT NULL UNIQUE,        -- UUID for this run
    start_time_ns       INTEGER NOT NULL,
    end_time_ns         INTEGER,
    start_equity        REAL NOT NULL,
    end_equity          REAL,
    total_pnl           REAL,
    total_fees          REAL,
    total_trades        INTEGER DEFAULT 0,
    win_count           INTEGER DEFAULT 0,
    loss_count          INTEGER DEFAULT 0,
    max_drawdown_pct    REAL DEFAULT 0,
    max_drawdown_abs    REAL DEFAULT 0,
    status              TEXT NOT NULL DEFAULT 'running' CHECK (status IN ('running', 'completed', 'stopped', 'error')),
    kill_switch_hit     INTEGER DEFAULT 0,
    config_snapshot     TEXT NOT NULL,               -- JSON snapshot of config at start
    notes               TEXT,
    FOREIGN KEY (strategy_id) REFERENCES strategies(id)
);
CREATE INDEX IF NOT EXISTS idx_runs_strategy ON strategy_runs(strategy_id);
CREATE INDEX IF NOT EXISTS idx_runs_time ON strategy_runs(start_time_ns);

-- Trades table: Every individual trade execution
CREATE TABLE IF NOT EXISTS trades (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id              TEXT NOT NULL REFERENCES strategy_runs(run_id) ON DELETE CASCADE,
    strategy_id         INTEGER NOT NULL REFERENCES strategies(id) ON DELETE CASCADE,
    trade_id            TEXT NOT NULL UNIQUE,        -- unique per trade
    symbol              TEXT NOT NULL,
    side                TEXT NOT NULL CHECK (side IN ('LONG', 'SHORT')),
    entry_price         REAL NOT NULL,
    exit_price          REAL,
    quantity            REAL NOT NULL,
    notional            REAL NOT NULL,               -- in quote currency
    entry_time_ns       INTEGER NOT NULL,
    exit_time_ns        INTEGER,
    hold_seconds        INTEGER,
    realized_pnl        REAL,                        -- net of fees
    gross_pnl           REAL,                        -- before fees
    fees_paid           REAL DEFAULT 0,
    exit_reason         TEXT CHECK (exit_reason IN ('STOP_LOSS', 'TAKE_PROFIT', 'MAX_HOLD', 'KILL_SWITCH', 'MANUAL', 'SIGNAL_REVERSAL', 'NONE')),
    signal_id           INTEGER,                     -- link to signals table
    is_open             INTEGER NOT NULL DEFAULT 1,
    pnl_inr             REAL,                        -- PnL converted to INR for reporting
    FOREIGN KEY (run_id) REFERENCES strategy_runs(run_id)
);
CREATE INDEX IF NOT EXISTS idx_trades_run ON trades(run_id);
CREATE INDEX IF NOT EXISTS idx_trades_strategy ON trades(strategy_id);
CREATE INDEX IF NOT EXISTS idx_trades_symbol ON trades(symbol);
CREATE INDEX IF NOT EXISTS idx_trades_time ON trades(entry_time_ns);
CREATE INDEX IF NOT EXISTS idx_trades_open ON trades(is_open) WHERE is_open = 1;

-- Signals table: Every signal generated (whether executed or not)
CREATE TABLE IF NOT EXISTS signals (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id              TEXT NOT NULL REFERENCES strategy_runs(run_id) ON DELETE CASCADE,
    strategy_id         INTEGER NOT NULL REFERENCES strategies(id) ON DELETE CASCADE,
    symbol              TEXT NOT NULL,
    timestamp_ns        INTEGER NOT NULL,
    direction           TEXT NOT NULL CHECK (direction IN ('LONG', 'SHORT', 'NONE')),
    probability_up      REAL,
    cascade_ratio       REAL,
    ofi                 REAL,
    lambda_long         REAL,
    lambda_short        REAL,
    lambda_net          REAL,
    edge                REAL,
    position_size_usdt  REAL,
    implied_prob        REAL,
    reasons_json        TEXT,                        -- JSON array of signal reasons
    executed            INTEGER NOT NULL DEFAULT 0,  -- 1 if trade was opened
    trade_id            TEXT REFERENCES trades(trade_id),
    FOREIGN KEY (run_id) REFERENCES strategy_runs(run_id)
);
CREATE INDEX IF NOT EXISTS idx_signals_run ON signals(run_id);
CREATE INDEX IF NOT EXISTS idx_signals_strategy ON signals(strategy_id);
CREATE INDEX IF NOT EXISTS idx_signals_symbol ON signals(symbol);
CREATE INDEX IF NOT EXISTS idx_signals_time ON signals(timestamp_ns);
CREATE INDEX IF NOT EXISTS idx_signals_executed ON signals(executed) WHERE executed = 1;

-- Equity curve: Per-run equity tracking
CREATE TABLE IF NOT EXISTS equity_curve (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id              TEXT NOT NULL REFERENCES strategy_runs(run_id) ON DELETE CASCADE,
    strategy_id         INTEGER NOT NULL REFERENCES strategies(id) ON DELETE CASCADE,
    timestamp_ns        INTEGER NOT NULL,
    equity              REAL NOT NULL,               -- current equity
    unrealized_pnl      REAL DEFAULT 0,
    daily_pnl           REAL NOT NULL,
    drawdown_pct        REAL NOT NULL,
    drawdown_abs        REAL NOT NULL,
    open_positions      INTEGER DEFAULT 0,
    FOREIGN KEY (run_id) REFERENCES strategy_runs(run_id)
);
CREATE INDEX IF NOT EXISTS idx_equity_run ON equity_curve(run_id);
CREATE INDEX IF NOT EXISTS idx_equity_time ON equity_curve(timestamp_ns);

-- Market data snapshots: For replay/analysis (optional, high volume)
CREATE TABLE IF NOT EXISTS market_snapshots (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id              TEXT NOT NULL REFERENCES strategy_runs(run_id) ON DELETE CASCADE,
    symbol              TEXT NOT NULL,
    timestamp_ns        INTEGER NOT NULL,
    mid_price           REAL NOT NULL,
    spread_bps          REAL,
    bid_volume_10       REAL,                        -- top 10 levels bid volume
    ask_volume_10       REAL,
    ofi_value           REAL,
    lambda_long         REAL,
    lambda_short        REAL,
    lambda_net          REAL,
    cascade_ratio       REAL,
    FOREIGN KEY (run_id) REFERENCES strategy_runs(run_id)
);
CREATE INDEX IF NOT EXISTS idx_market_run_symbol ON market_snapshots(run_id, symbol);
CREATE INDEX IF NOT EXISTS idx_market_time ON market_snapshots(timestamp_ns);

-- Strategy parameters audit: Track parameter changes over time
CREATE TABLE IF NOT EXISTS strategy_parameters (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    strategy_id         INTEGER NOT NULL REFERENCES strategies(id) ON DELETE CASCADE,
    run_id              TEXT REFERENCES strategy_runs(run_id) ON DELETE SET NULL,
    param_name          TEXT NOT NULL,
    old_value           TEXT,
    new_value           TEXT,
    changed_at_ns       INTEGER NOT NULL DEFAULT (strftime('%s', 'now') * 1000000000),
    change_reason       TEXT,
    changed_by          TEXT DEFAULT 'auto',
    FOREIGN KEY (strategy_id) REFERENCES strategies(id)
);
CREATE INDEX IF NOT EXISTS idx_params_strategy ON strategy_parameters(strategy_id);

-- =====================================================================
-- ANALYTICS VIEWS
-- =====================================================================

-- Per-strategy performance summary
CREATE VIEW IF NOT EXISTS v_strategy_performance AS
SELECT
    s.id as strategy_id,
    s.name as strategy_name,
    s.mode,
    s.asset_class,
    s.exchange,
    s.initial_capital,
    s.target_profit,
    COUNT(DISTINCT r.run_id) as total_runs,
    SUM(r.total_trades) as total_trades,
    SUM(r.win_count) as total_wins,
    SUM(r.loss_count) as total_losses,
    CASE WHEN SUM(r.total_trades) > 0
         THEN CAST(SUM(r.win_count) AS REAL) / SUM(r.total_trades) * 100
         ELSE 0 END as win_rate_pct,
    SUM(r.total_pnl) as total_pnl_inr,
    AVG(r.total_pnl) as avg_pnl_per_run,
    MAX(r.total_pnl) as best_run_pnl,
    MIN(r.total_pnl) as worst_run_pnl,
    SUM(r.total_fees) as total_fees,
    MAX(r.max_drawdown_pct) as max_drawdown_pct,
    SUM(CASE WHEN r.total_pnl >= s.target_profit THEN 1 ELSE 0 END) as runs_hit_target,
    SUM(CASE WHEN r.kill_switch_hit = 1 THEN 1 ELSE 0 END) as kill_switch_hits
FROM strategies s
LEFT JOIN strategy_runs r ON s.id = r.strategy_id AND r.status = 'completed'
GROUP BY s.id;

-- Per-symbol performance across all strategies
CREATE VIEW IF NOT EXISTS v_symbol_performance AS
SELECT
    t.symbol,
    COUNT(*) as total_trades,
    SUM(CASE WHEN t.realized_pnl > 0 THEN 1 ELSE 0 END) as wins,
    SUM(CASE WHEN t.realized_pnl <= 0 THEN 1 ELSE 0 END) as losses,
    CAST(SUM(CASE WHEN t.realized_pnl > 0 THEN 1 ELSE 0 END) AS REAL) / COUNT(*) * 100 as win_rate_pct,
    SUM(t.realized_pnl) as total_pnl,
    AVG(t.realized_pnl) as avg_pnl_per_trade,
    AVG(t.hold_seconds) as avg_hold_seconds,
    SUM(t.fees_paid) as total_fees,
    MIN(t.realized_pnl) as worst_trade,
    MAX(t.realized_pnl) as best_trade
FROM trades t
WHERE t.is_open = 0 AND t.realized_pnl IS NOT NULL
GROUP BY t.symbol
ORDER BY total_pnl DESC;

-- Per-run detailed stats
CREATE VIEW IF NOT EXISTS v_run_details AS
SELECT
    r.run_id,
    s.name as strategy_name,
    s.mode,
    s.asset_class,
    s.exchange,
    r.start_time_ns,
    r.end_time_ns,
    (r.end_time_ns - r.start_time_ns) / 1e9 / 3600 as duration_hours,
    r.start_equity,
    r.end_equity,
    r.total_pnl,
    r.total_pnl / r.start_equity * 100 as return_pct,
    r.total_trades,
    r.win_count,
    r.loss_count,
    CASE WHEN r.total_trades > 0 THEN CAST(r.win_count AS REAL) / r.total_trades * 100 ELSE 0 END as win_rate_pct,
    r.total_fees,
    r.max_drawdown_pct,
    r.max_drawdown_abs,
    r.kill_switch_hit,
    r.status,
    s.target_profit,
    CASE WHEN r.total_pnl >= s.target_profit THEN 1 ELSE 0 END as hit_target
FROM strategy_runs r
JOIN strategies s ON r.strategy_id = s.id
WHERE r.status = 'completed'
ORDER BY r.start_time_ns DESC;

-- Time-of-day performance analysis
CREATE VIEW IF NOT EXISTS v_time_of_day_performance AS
SELECT
    strftime('%H', datetime(t.entry_time_ns / 1e9, 'unixepoch')) as hour_utc,
    COUNT(*) as trade_count,
    SUM(CASE WHEN t.realized_pnl > 0 THEN 1 ELSE 0 END) as wins,
    CAST(SUM(CASE WHEN t.realized_pnl > 0 THEN 1 ELSE 0 END) AS REAL) / COUNT(*) * 100 as win_rate_pct,
    AVG(t.realized_pnl) as avg_pnl,
    SUM(t.realized_pnl) as total_pnl
FROM trades t
WHERE t.is_open = 0 AND t.realized_pnl IS NOT NULL
GROUP BY hour_utc
ORDER BY hour_utc;

-- Hold time performance analysis
CREATE VIEW IF NOT EXISTS v_hold_time_performance AS
SELECT
    CASE
        WHEN t.hold_seconds < 60 THEN '< 1m'
        WHEN t.hold_seconds < 300 THEN '1-5m'
        WHEN t.hold_seconds < 600 THEN '5-10m'
        WHEN t.hold_seconds < 1800 THEN '10-30m'
        WHEN t.hold_seconds < 3600 THEN '30-60m'
        ELSE '> 1h'
    END as hold_bucket,
    COUNT(*) as trade_count,
    CAST(SUM(CASE WHEN t.realized_pnl > 0 THEN 1 ELSE 0 END) AS REAL) / COUNT(*) * 100 as win_rate_pct,
    AVG(t.realized_pnl) as avg_pnl,
    SUM(t.realized_pnl) as total_pnl
FROM trades t
WHERE t.is_open = 0 AND t.realized_pnl IS NOT NULL
GROUP BY hold_bucket
ORDER BY
    CASE hold_bucket
        WHEN '< 1m' THEN 1
        WHEN '1-5m' THEN 2
        WHEN '5-10m' THEN 3
        WHEN '10-30m' THEN 4
        WHEN '30-60m' THEN 5
        ELSE 6
    END;

-- =====================================================================
-- INITIAL DATA: Insert 5 Strategies
-- =====================================================================

INSERT OR IGNORE INTO strategies (name, description, mode, asset_class, exchange, symbols_csv, config_json, initial_capital, target_profit)
VALUES
-- Strategy 1: Momentum Aggressive
('Momentum_Aggressive',
 'High sensitivity cascade detection with aggressive position sizing and quick exits',
 'momentum', 'crypto', 'binance',
 'BTCUSDT,ETHUSDT',
 '{"hawkes_mu":0.001,"hawkes_alpha":0.0010,"hawkes_beta":0.2,"ofi_levels":15,"ofi_depth_decay":0.2,"cascade_threshold":2.0,"ofi_threshold":0.10,"min_edge":0.003,"fee_buffer":0.0005,"max_position_usdt":5000,"risk_per_trade_pct":0.02,"max_spread_bps":0.0005,"max_hold_seconds":180,"max_daily_drawdown":0.10,"signal_cooldown_seconds":15,"max_open_positions":3,"paper_latency_ms":100,"paper_latency_jitter_ms":20,"taker_fee_rate":0.0005,"slippage_model":"book_sweep"}',
 2000, 500),

-- Strategy 2: Reversion Conservative
('Reversion_Conservative',
 'Mean reversion after liquidation cascade exhaustion with strict confirmation',
 'reversion', 'crypto', 'binance',
 'SOLUSDT,BNBUSDT',
 '{"hawkes_mu":0.001,"hawkes_alpha":0.0005,"hawkes_beta":0.15,"ofi_levels":10,"ofi_depth_decay":0.3,"cascade_threshold":5.0,"ofi_threshold":0.30,"min_edge":0.008,"fee_buffer":0.0005,"max_position_usdt":5000,"risk_per_trade_pct":0.01,"max_spread_bps":0.0005,"max_hold_seconds":600,"max_daily_drawdown":0.05,"signal_cooldown_seconds":60,"max_open_positions":2,"paper_latency_ms":250,"paper_latency_jitter_ms":50,"taker_fee_rate":0.0005,"slippage_model":"book_sweep"}',
 2000, 500),

-- Strategy 3: Hawkes Only Pure
('Hawkes_Only_Pure',
 'Pure Hawkes intensity cascade detection without OFI confirmation',
 'momentum', 'crypto', 'binance',
 'BTCUSDT,ETHUSDT,SOLUSDT',
 '{"hawkes_mu":0.001,"hawkes_alpha":0.0008,"hawkes_beta":0.12,"ofi_levels":10,"ofi_depth_decay":0.3,"cascade_threshold":2.5,"ofi_threshold":0.0,"min_edge":0.002,"fee_buffer":0.0005,"max_position_usdt":3000,"risk_per_trade_pct":0.015,"max_spread_bps":0.0005,"max_hold_seconds":120,"max_daily_drawdown":0.08,"signal_cooldown_seconds":10,"max_open_positions":3,"paper_latency_ms":150,"paper_latency_jitter_ms":30,"taker_fee_rate":0.0005,"slippage_model":"book_sweep"}',
 2000, 500),

-- Strategy 4: Equity Mean Reversion
('Equity_Mean_Reversion',
 'NSE equity liquidation cascade mean reversion (requires NSE feed)',
 'reversion', 'equities', 'nse',
 'RELIANCE,TCS,HDFCBANK,INFY,ICICIBANK,SBIN,BHARTIARTL',
 '{"hawkes_mu":0.0005,"hawkes_alpha":0.0003,"hawkes_beta":0.08,"ofi_levels":10,"ofi_depth_decay":0.25,"cascade_threshold":4.0,"ofi_threshold":0.25,"min_edge":0.005,"fee_buffer":0.001,"max_position_usdt":10000,"risk_per_trade_pct":0.005,"max_spread_bps":0.001,"max_hold_seconds":900,"max_daily_drawdown":0.03,"signal_cooldown_seconds":120,"max_open_positions":4,"paper_latency_ms":500,"paper_latency_jitter_ms":100,"taker_fee_rate":0.001,"slippage_model":"book_sweep"}',
 2000, 500),

-- Strategy 5: Commodity Trend Follower
('Commodity_Trend_Follower',
 'MCX commodity futures trend following on liquidation cascades',
 'momentum', 'commodities', 'mcx',
 'GOLD,SILVER,CRUDEOIL,COPPER,ZINC,NATURALGAS',
 '{"hawkes_mu":0.0008,"hawkes_alpha":0.0006,"hawkes_beta":0.1,"ofi_levels":15,"ofi_depth_decay":0.2,"cascade_threshold":3.5,"ofi_threshold":0.20,"min_edge":0.004,"fee_buffer":0.0008,"max_position_usdt":20000,"risk_per_trade_pct":0.01,"max_spread_bps":0.0008,"max_hold_seconds":1800,"max_daily_drawdown":0.05,"signal_cooldown_seconds":60,"max_open_positions":3,"paper_latency_ms":400,"paper_latency_jitter_ms":80,"taker_fee_rate":0.0008,"slippage_model":"book_sweep"}',
 2000, 500);

-- =====================================================================
-- TRIGGERS FOR UPDATED_AT
-- =====================================================================

CREATE TRIGGER IF NOT EXISTS trg_strategies_updated
AFTER UPDATE ON strategies
BEGIN
    UPDATE strategies SET updated_at = strftime('%s', 'now') WHERE id = NEW.id;
END;