"""
Typed configuration for liquidation-hunter using pydantic-settings.
All settings loaded from .env with validation and defaults.
"""
from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings with validation."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ---------------------------------------------------------------------
    # Execution Mode
    # ---------------------------------------------------------------------
    execution_mode: Literal["paper", "binance_testnet", "delta", "live"] = Field(
        default="paper",
        description="Execution mode: paper (simulated), binance_testnet (Binance testnet), delta (Delta Exchange India), live (real money)",
    )
    allow_live_trading: bool = Field(
        default=False,
        description="Must be true to enable live trading mode",
    )
    live_confirm: str = Field(
        default="",
        description="Must be set to 'I_UNDERSTAND_REAL_MONEY' to enable live trading",
    )
    max_live_notional_usd: float = Field(
        default=0.0,
        ge=0,
        description="Hard cap on total live notional exposure (USD). Required for live mode.",
    )

    @model_validator(mode="after")
    def validate_live_trading(self) -> Settings:
        if self.execution_mode in ("live", "delta") and self.delta_env == "live":
            missing = []
            if not self.allow_live_trading:
                missing.append("ALLOW_LIVE_TRADING=true")
            if self.live_confirm != "I_UNDERSTAND_REAL_MONEY":
                missing.append("LIVE_CONFIRM=I_UNDERSTAND_REAL_MONEY")
            if self.max_live_notional_usd <= 0:
                missing.append("MAX_LIVE_NOTIONAL_USD>0")
            if not self.delta_api_key or not self.delta_api_secret:
                missing.append("DELTA_API_KEY and DELTA_API_SECRET")
            if missing:
                raise ValueError(
                    f"LIVE TRADING BLOCKED: Missing requirements: {', '.join(missing)}"
                )
        if self.execution_mode == "live" and (
            not self.binance_api_key or not self.binance_api_secret
        ):
            raise ValueError("Live mode requires BINANCE_API_KEY and BINANCE_API_SECRET")
        return self

    # ---------------------------------------------------------------------
    # Binance API Credentials
    # ---------------------------------------------------------------------
    binance_api_key: str = Field(default="", description="Binance API key")
    binance_api_secret: str = Field(default="", description="Binance API secret")

    # ---------------------------------------------------------------------
    # Delta Exchange India API Credentials
    # ---------------------------------------------------------------------
    delta_env: Literal["testnet", "live"] = Field(
        default="testnet",
        description="Delta Exchange India environment: testnet or live",
    )
    delta_api_key: str = Field(default="", description="Delta Exchange India API key")
    delta_api_secret: str = Field(default="", description="Delta Exchange India API secret")
    delta_passphrase: str = Field(default="", description="Delta Exchange India API passphrase (optional)")

    @model_validator(mode="after")
    def validate_delta_urls(self) -> Settings:
        if self.delta_env == "testnet" and self.delta_base_url != self.delta_testnet_base_url:
            raise ValueError("Delta testnet must use testnet base URL")
        if self.delta_env == "live" and self.delta_base_url != self.delta_live_base_url:
            raise ValueError("Delta live must use live base URL")
        return self

    # ---------------------------------------------------------------------
    # Symbols & Market Data
    # ---------------------------------------------------------------------
    symbols: str = Field(
        default="BTCUSDT,ETHUSDT,SOLUSDT",
        description="USDT-margined perpetual futures symbols to track (comma-separated)",
    )

    @property
    def symbols_list(self) -> list[str]:
        """Get symbols as a list."""
        return [s.strip().upper() for s in self.symbols.split(",") if s.strip()]

    # ---------------------------------------------------------------------
    # Hawkes Process Parameters
    # ---------------------------------------------------------------------
    hawkes_mu: float = Field(
        default=0.001,
        gt=0,
        description="Baseline intensity (events per second)",
    )
    hawkes_alpha: float = Field(
        default=0.0005,
        ge=0,
        description="Excitation magnitude per unit size",
    )
    hawkes_beta: float = Field(
        default=0.1,
        gt=0,
        description="Decay rate (per second)",
    )
    hawkes_w_ref: float = Field(
        default=100000.0,
        gt=0,
        description="Reference notional for log1p size normalization (USD)",
    )

    @model_validator(mode="after")
    def validate_stationarity(self) -> Settings:
        if self.hawkes_alpha / self.hawkes_beta >= 1.0:
            raise ValueError(
                f"Stationarity violated: alpha/beta = {self.hawkes_alpha/self.hawkes_beta:.4f} >= 1.0. "
                f"Reduce alpha or increase beta."
            )
        return self

    # ---------------------------------------------------------------------
    # Order Flow Imbalance (OFI) Parameters
    # ---------------------------------------------------------------------
    ofi_levels: int = Field(
        default=10,
        ge=1,
        le=20,
        description="Number of depth levels to use (max 20 for Binance depth20)",
    )
    ofi_depth_decay: float = Field(
        default=0.3,
        gt=0,
        description="Exponential decay weight for depth levels: w_i = exp(-decay * i)",
    )
    ofi_event_mode: bool = Field(
        default=True,
        description="Use event OFI (Cont-Kukanov-Stoikov) instead of static imbalance",
    )

    # ---------------------------------------------------------------------
    # Strategy Parameters
    # ---------------------------------------------------------------------
    strategy_mode: Literal["momentum", "reversion"] = Field(
        default="momentum",
        description="Directional logic: momentum (dominant lambda implies same direction) or reversion (inverted)",
    )

    cascade_threshold: float = Field(
        default=3.0,
        gt=1,
        description="Minimum cascade ratio (max(lambda)/mu) to consider a signal",
    )
    ofi_threshold: float = Field(
        default=0.25,
        ge=0,
        lt=1,
        description="Minimum absolute OFI value to consider a signal",
    )
    min_edge: float = Field(
        default=0.03,
        ge=0,
        description="Minimum edge over fees + implied probability to take a trade",
    )
    fee_buffer: float = Field(
        default=0.002,
        ge=0,
        description="Fee buffer (taker fee = 0.0005 = 0.05%)",
    )

    # ---------------------------------------------------------------------
    # Risk Management
    # ---------------------------------------------------------------------
    max_position_usdt: float = Field(
        default=5000.0,
        gt=0,
        description="Maximum position size per symbol (USDT notional)",
    )
    risk_per_trade_pct: float = Field(
        default=1.0,
        ge=0,
        lt=10,
        description="Risk per trade as percentage of equity (1% default)",
    )
    max_spread_bps: float = Field(
        default=0.0005,
        ge=0,
        lt=0.01,
        description="Maximum allowed spread as fraction of mid price (5 bps default = 0.0005)",
    )
    max_hold_seconds: int = Field(
        default=300,
        ge=10,
        le=3600,
        description="Maximum hold time for positions (5 minutes default)",
    )
    max_daily_drawdown: float = Field(
        default=0.03,
        gt=0,
        lt=1,
        description="Maximum daily drawdown before kill-switch (fraction of equity)",
    )
    signal_cooldown_seconds: int = Field(
        default=60,
        ge=0,
        description="Cooldown after a trade signal (seconds)",
    )
    max_open_positions: int = Field(
        default=3,
        ge=1,
        description="Maximum open positions across all symbols",
    )
    max_feed_gap_s: float = Field(
        default=30.0,
        gt=0,
        description="Maximum allowed feed gap before rejecting signals (seconds)",
    )
    book_stale_ms: int = Field(
        default=5000,
        ge=100,
        description="Book considered stale if older than this (milliseconds)",
    )

    # ---------------------------------------------------------------------
    # Paper Trading Simulation Parameters
    # ---------------------------------------------------------------------
    initial_equity: float = Field(
        default=100000.0,
        gt=0,
        description="Initial equity for paper trading (USDT)",
    )
    paper_latency_ms: int = Field(
        default=250,
        ge=0,
        description="Artificial latency in milliseconds",
    )
    paper_latency_jitter_ms: int = Field(
        default=50,
        ge=0,
        description="Random jitter added to latency (milliseconds)",
    )
    taker_fee_rate: float = Field(
        default=0.0005,
        ge=0,
        lt=0.01,
        description="Taker fee rate (Binance Futures default 0.05%)",
    )
    slippage_model: Literal["book_sweep", "fixed_bps"] = Field(
        default="book_sweep",
        description="Slippage model for paper trading",
    )
    partial_fill_handling: Literal["cancel_remainder", "leave_remainder"] = Field(
        default="cancel_remainder",
        description="How to handle partial fills",
    )

    # ---------------------------------------------------------------------
    # Delta Exchange India Execution Parameters
    # ---------------------------------------------------------------------
    delta_entry_type: Literal["ioc_limit", "market"] = Field(
        default="ioc_limit",
        description="Entry order type for Delta: ioc_limit or market",
    )
    delta_entry_limit_slippage_bps: float = Field(
        default=2.0,
        ge=0,
        lt=100,
        description="Limit price slippage in bps for IOC limit orders (from best opposite)",
    )
    delta_symbol_map: str = Field(
        default="",
        description="Optional JSON overrides for Binance->Delta symbol mapping",
    )
    delta_recv_window_s: int = Field(
        default=5,
        ge=1,
        le=60,
        description="Receive window for Delta API requests (seconds)",
    )
    orderbook_timeout_s: float = Field(
        default=2.0,
        ge=0.1,
        le=30,
        description="Timeout for orderbook fetch (seconds)",
    )
    adopt_orphans: bool = Field(
        default=False,
        description="On startup, adopt orphan positions from exchange if true",
    )
    flatten_on_shutdown: bool = Field(
        default=True,
        description="Flatten all positions on graceful shutdown",
    )

    # ---------------------------------------------------------------------
    # Data & Logging
    # ---------------------------------------------------------------------
    database_path: str = Field(
        default="data/trades.db",
        description="SQLite database path (relative to project root)",
    )
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = Field(
        default="INFO",
        description="Log level",
    )
    ws_heartbeat_interval: int = Field(
        default=30,
        ge=5,
        description="WebSocket heartbeat interval (seconds)",
    )
    heartbeat_timeout_s: float = Field(
        default=60.0,
        ge=10,
        description="Force reconnect if no message within this timeout (seconds)",
    )
    feed_ws_url: str = Field(
        default="",
        description="Custom WebSocket URL override (for testing)",
    )

    # ---------------------------------------------------------------------
    # NSE (Indian Equities) Configuration
    # ---------------------------------------------------------------------
    nse_enabled: bool = Field(
        default=False,
        description="Enable NSE equity feed",
    )
    nse_symbols: str = Field(
        default="",
        description="NSE symbols (comma-separated)",
    )
    nse_vendor: str = Field(
        default="kite",
        description="NSE data vendor: kite, angel, upstox, truedata, globaldf",
    )
    nse_api_key: str = Field(
        default="",
        description="NSE API key",
    )
    nse_api_secret: str = Field(
        default="",
        description="NSE API secret",
    )
    nse_access_token: str = Field(
        default="",
        description="NSE access token",
    )

    # ---------------------------------------------------------------------
    # MCX (Indian Commodities) Configuration
    # ---------------------------------------------------------------------
    mcx_enabled: bool = Field(
        default=False,
        description="Enable MCX commodity feed",
    )
    mcx_symbols: str = Field(
        default="",
        description="MCX commodities (comma-separated)",
    )
    mcx_vendor: str = Field(
        default="kite",
        description="MCX data vendor: kite, angel, upstox, truedata, globaldf",
    )
    mcx_api_key: str = Field(
        default="",
        description="MCX API key",
    )
    mcx_api_secret: str = Field(
        default="",
        description="MCX API secret",
    )
    mcx_access_token: str = Field(
        default="",
        description="MCX access token",
    )

    # ---------------------------------------------------------------------
    # Replay Configuration
    # ---------------------------------------------------------------------
    replay_file: str = Field(
        default="",
        description="Replay file path",
    )
    replay_speed: float = Field(
        default=1.0,
        gt=0,
        description="Replay speed factor",
    )

    # ---------------------------------------------------------------------
    # Dashboard
    # ---------------------------------------------------------------------
    dashboard_host: str = Field(
        default="127.0.0.1",
        description="Dashboard bind host",
    )
    dashboard_port: int = Field(
        default=8000,
        ge=1024,
        le=65535,
        description="Dashboard port",
    )
    dashboard_token: str = Field(
        default="",
        description="Optional Bearer token for dashboard access",
    )

    # ---------------------------------------------------------------------
    # Model Paths
    # ---------------------------------------------------------------------
    models_dir: str = Field(
        default="models",
        description="Directory for calibrated model files",
    )
    label_horizon_s: int = Field(
        default=300,
        ge=10,
        le=3600,
        description="Label horizon for logistic fitting (seconds)",
    )

    # ---------------------------------------------------------------------
    # Computed Properties
    # ---------------------------------------------------------------------
    @property
    def binance_testnet_base_url(self) -> str:
        """Binance Futures Testnet REST base URL."""
        return "https://testnet.binancefuture.com"

    @property
    def binance_live_base_url(self) -> str:
        """Binance Futures Live REST base URL."""
        return "https://fapi.binance.com"

    @property
    def binance_ws_base_url(self) -> str:
        """Binance Futures WebSocket base URL."""
        return "wss://fstream.binance.com"

    @property
    def binance_testnet_ws_base_url(self) -> str:
        """Binance Futures Testnet WebSocket base URL."""
        return "wss://stream.binancefuture.com"

    @property
    def ws_base_url(self) -> str:
        """WebSocket URL based on execution mode."""
        if self.feed_ws_url:
            return self.feed_ws_url
        if self.execution_mode == "binance_testnet":
            return self.binance_testnet_ws_base_url
        return self.binance_ws_base_url

    @property
    def rest_base_url(self) -> str:
        """REST URL based on execution mode."""
        if self.execution_mode == "binance_testnet":
            return self.binance_testnet_base_url
        return self.binance_live_base_url

    # ---------------------------------------------------------------------
    # Delta Exchange India Properties
    # ---------------------------------------------------------------------
    @property
    def delta_testnet_base_url(self) -> str:
        """Delta Exchange India Testnet REST base URL."""
        return "https://cdn-ind.testnet.deltaex.org"

    @property
    def delta_live_base_url(self) -> str:
        """Delta Exchange India Live REST base URL."""
        return "https://api.india.delta.exchange"

    @property
    def delta_base_url(self) -> str:
        """Delta REST URL based on delta_env."""
        if self.delta_env == "testnet":
            return self.delta_testnet_base_url
        return self.delta_live_base_url

    # ---------------------------------------------------------------------
    # NSE (Indian Equities) Properties
    # ---------------------------------------------------------------------
    # These are now direct fields, no property needed

    # ---------------------------------------------------------------------
    # MCX (Indian Commodities) Properties
    # ---------------------------------------------------------------------
    # These are now direct fields, no property needed

    # ---------------------------------------------------------------------
    # Binance-specific symbols (separate from NSE/MCX)
    # ---------------------------------------------------------------------
    @property
    def binance_symbols(self) -> list[str]:
        """Binance-specific symbols."""
        return self.symbols_list

    # ---------------------------------------------------------------------
    # Replay Properties (direct fields now)
    # ---------------------------------------------------------------------
    # replay_file and replay_speed are direct fields


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()


# Export for convenience
settings = get_settings()