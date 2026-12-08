#!/usr/bin/env python3
"""
Hawkes Process MLE Calibration Script.

Reads liquidation events from SQLite database and calibrates
(mu, alpha, beta) parameters for each symbol using L-BFGS-B optimization.

Usage:
    python -m scripts.calibrate_hawkes --symbol BTCUSDT --hours 2
    python -m scripts.calibrate_hawkes --all --hours 24
"""
from __future__ import annotations

import argparse
import sqlite3
import sys
import time
from pathlib import Path
from typing import List, Tuple

import numpy as np
from scipy.optimize import minimize

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.config import get_settings
from src.signals.hawkes import (
    HawkesParams,
    calibrate_hawkes_mle,
    exact_hawkes_intensity,
    negative_log_likelihood,
    simulate_hawkes,
    validate_recursive_vs_exact,
)


def load_liquidation_events(
    db_path: str,
    symbol: str,
    hours: int = 2,
) -> Tuple[List[float], List[float], float]:
    """
    Load liquidation events from database.
    Returns (event_times, event_sizes, observation_window_seconds).
    """
    cutoff_ns = time.perf_counter_ns() - (hours * 3600 * 1_000_000_000)

    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute("""
            SELECT timestamp_exchange, price, quantity, side
            FROM liquidations
            WHERE symbol = ? AND timestamp_exchange > ?
            ORDER BY timestamp_exchange ASC
        """, (symbol, cutoff_ns // 1_000_000)).fetchall()  # DB stores ms

    if not rows:
        return [], [], hours * 3600

    # Convert to seconds from first event
    first_ts = rows[0]["timestamp_exchange"] / 1000.0
    event_times = []
    event_sizes = []

    for row in rows:
        ts = row["timestamp_exchange"] / 1000.0 - first_ts
        notional = row["price"] * row["quantity"]
        # Normalize size weight (same as in hawkes.py)
        size_weight = notional / 100_000.0
        event_times.append(ts)
        event_sizes.append(size_weight)

    observation_window = (rows[-1]["timestamp_exchange"] / 1000.0) - first_ts
    return event_times, event_sizes, observation_window


def calibrate_symbol(
    db_path: str,
    symbol: str,
    hours: int = 2,
    initial_params: Optional[HawkesParams] = None,
) -> HawkesParams:
    """Calibrate Hawkes parameters for a single symbol."""
    print(f"\n{'='*60}")
    print(f"Calibrating {symbol} (last {hours}h)")
    print(f"{'='*60}")

    event_times, event_sizes, obs_window = load_liquidation_events(db_path, symbol, hours)

    if len(event_times) < 10:
        print(f"Insufficient data: only {len(event_times)} events")
        return initial_params or HawkesParams()

    print(f"Events: {len(event_times)}")
    print(f"Observation window: {obs_window:.0f}s ({obs_window/3600:.2f}h)")
    print(f"Event rate: {len(event_times)/obs_window:.4f} events/sec")

    # Initial params from config or defaults
    if initial_params is None:
        initial_params = HawkesParams(
            mu=get_settings().hawkes_mu,
            alpha=get_settings().hawkes_alpha,
            beta=get_settings().hawkes_beta,
        )

    print(f"Initial params: mu={initial_params.mu:.6f}, "
          f"alpha={initial_params.alpha:.6f}, beta={initial_params.beta:.6f}")
    print(f"Stationarity (alpha/beta): {initial_params.stationary_ratio:.4f}")

    # Calibrate
    try:
        calibrated = calibrate_hawkes_mle(
            event_times=event_times,
            event_sizes=event_sizes,
            observation_window=obs_window,
            initial_params=initial_params,
        )

        print(f"\nCalibrated params:")
        print(f"  mu    = {calibrated.mu:.6f}")
        print(f"  alpha = {calibrated.alpha:.6f}")
        print(f"  beta  = {calibrated.beta:.6f}")
        print(f"  alpha/beta = {calibrated.stationary_ratio:.4f}")
        print(f"  half-life = {calibrated.half_life:.2f}s")

        # Validate
        passed, max_error = validate_recursive_vs_exact(
            calibrated, event_times, event_sizes
        )
        print(f"\nRecursive vs Exact validation: {'PASSED' if passed else 'FAILED'}")
        print(f"Max error: {max_error:.2e}")

        # Compute log-likelihood
        nll = negative_log_likelihood(
            calibrated.to_tuple(), event_times, event_sizes, obs_window
        )
        print(f"Negative log-likelihood: {nll:.4f}")

        return calibrated

    except Exception as e:
        print(f"Calibration failed: {e}")
        return initial_params


def save_calibrated_params(
    db_path: str,
    symbol: str,
    params: HawkesParams,
) -> None:
    """Save calibrated parameters to database."""
    with sqlite3.connect(db_path) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS hawkes_calibration (
                symbol TEXT PRIMARY KEY,
                mu REAL NOT NULL,
                alpha REAL NOT NULL,
                beta REAL NOT NULL,
                calibrated_at INTEGER NOT NULL,
                n_events INTEGER,
                log_likelihood REAL
            )
        """)
        conn.execute("""
            INSERT OR REPLACE INTO hawkes_calibration
            (symbol, mu, alpha, beta, calibrated_at, n_events, log_likelihood)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            symbol,
            params.mu,
            params.alpha,
            params.beta,
            int(time.time()),
            0,  # Could track this
            0.0,
        ))


def load_calibrated_params(db_path: str, symbol: str) -> Optional[HawkesParams]:
    """Load previously calibrated parameters."""
    with sqlite3.connect(db_path) as conn:
        row = conn.execute("""
            SELECT mu, alpha, beta FROM hawkes_calibration WHERE symbol = ?
        """, (symbol,)).fetchone()
        if row:
            return HawkesParams(mu=row[0], alpha=row[1], beta=row[2])
    return None


def run_validation_test() -> None:
    """Run synthetic validation of recursive vs exact implementation."""
    print("\n" + "="*60)
    print("SYNTHETIC VALIDATION TEST")
    print("="*60)

    # Test with known parameters
    params = HawkesParams(mu=0.01, alpha=0.005, beta=0.2)
    print(f"True params: mu={params.mu}, alpha={params.alpha}, beta={params.beta}")

    # Simulate events
    event_times, event_sizes = simulate_hawkes(params, duration=3600, seed=42)
    print(f"Simulated {len(event_times)} events over 1 hour")

    # Validate
    passed, max_error = validate_recursive_vs_exact(params, event_times, event_sizes)
    print(f"Validation: {'PASSED' if passed else 'FAILED'} (max error: {max_error:.2e})")

    # Calibrate on simulated data
    calibrated = calibrate_hawkes_mle(
        event_times, event_sizes, 3600, HawkesParams(mu=0.005, alpha=0.002, beta=0.1)
    )
    print(f"\nRecovered params:")
    print(f"  mu    = {calibrated.mu:.6f} (true: {params.mu:.6f})")
    print(f"  alpha = {calibrated.alpha:.6f} (true: {params.alpha:.6f})")
    print(f"  beta  = {calibrated.beta:.6f} (true: {params.beta:.6f})")


def main():
    parser = argparse.ArgumentParser(description="Hawkes Process MLE Calibration")
    parser.add_argument("--symbol", type=str, help="Symbol to calibrate (e.g., BTCUSDT)")
    parser.add_argument("--all", action="store_true", help="Calibrate all symbols in DB")
    parser.add_argument("--hours", type=int, default=2, help="Hours of data to use")
    parser.add_argument("--db", type=str, default="data/trades.db", help="Database path")
    parser.add_argument("--validate", action="store_true", help="Run synthetic validation test")
    parser.add_argument("--save", action="store_true", help="Save calibrated params to DB")

    args = parser.parse_args()

    db_path = Path(args.db)
    if not db_path.exists():
        print(f"Database not found: {db_path}")
        print("Run the main system first to collect data.")
        sys.exit(1)

    if args.validate:
        run_validation_test()
        return

    symbols = []
    if args.all:
        # Get all symbols from database
        with sqlite3.connect(db_path) as conn:
            symbols = [row[0] for row in conn.execute(
                "SELECT DISTINCT symbol FROM liquidations"
            ).fetchall()]
    elif args.symbol:
        symbols = [args.symbol.upper()]
    else:
        print("Specify --symbol or --all")
        sys.exit(1)

    print(f"Calibrating {len(symbols)} symbol(s) using {args.hours}h of data")

    for symbol in symbols:
        # Try to load previous calibration as initial guess
        initial = load_calibrated_params(str(db_path), symbol)
        calibrated = calibrate_symbol(str(db_path), symbol, args.hours, initial)

        if args.save:
            save_calibrated_params(str(db_path), symbol, calibrated)
            print(f"Saved to database")


if __name__ == "__main__":
    main()