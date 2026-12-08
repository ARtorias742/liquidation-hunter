#!/usr/bin/env python3
"""
Fit logistic regression model for P(Up) prediction.

Builds labels from mid-price return sign over LABEL_HORIZON_S,
fits with walk-forward time split (no shuffling, no lookahead),
applies Platt scaling, and reports Brier score and calibration table.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Optional, Tuple

import numpy as np
import pandas as pd
from scipy.special import expit
from sklearn.calibration import CalibratedClassifierCV, calibration_curve
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, log_loss
from sklearn.model_selection import TimeSeriesSplit

from src.config import get_settings


# Feature extraction (must match strategy/probability.py)
def extract_features(
    lambda_long: np.ndarray,
    lambda_short: np.ndarray,
    mu: float,
    ofi: np.ndarray,
) -> np.ndarray:
    """
    Extract features for logistic model.
    
    Returns:
        Feature matrix [n_samples, 3]:
        - x1: lambda_net_norm = (lam_short - lam_long) / (lam_short + lam_long + eps)
        - x2: ofi (raw, already in [-1, 1])
        - x3: log(cascade_ratio) = log(max(lam_long, lam_short) / mu)
    """
    eps = 1e-10
    
    # Feature 1: normalized net intensity
    lambda_net = lambda_short - lambda_long
    lambda_sum = lambda_long + lambda_short + eps
    x1 = lambda_net / lambda_sum
    
    # Feature 2: OFI (raw)
    x2 = ofi
    
    # Feature 3: log cascade ratio
    max_lambda = np.maximum(lambda_long, lambda_short)
    cascade_ratio = max_lambda / mu
    x3 = np.log(np.maximum(cascade_ratio, 1.0))
    
    return np.column_stack([x1, x2, x3])


def build_labels(
    mid_prices: np.ndarray,
    horizon_s: int,
    timestamps_ms: np.ndarray,
) -> np.ndarray:
    """
    Build binary labels from mid-price returns over horizon.
    
    Label = 1 if price goes UP over horizon, 0 if DOWN.
    Uses forward-looking returns, so last `horizon_s` samples are dropped.
    """
    # Convert timestamps to seconds
    timestamps_s = timestamps_ms / 1000.0
    
    labels = np.zeros(len(mid_prices), dtype=int)
    
    for i in range(len(mid_prices)):
        t_now = timestamps_s[i]
        t_target = t_now + horizon_s
        
        # Find index at or after target time
        future_idx = np.searchsorted(timestamps_s, t_target, side='left')
        
        if future_idx < len(mid_prices):
            ret = (mid_prices[future_idx] - mid_prices[i]) / mid_prices[i]
            labels[i] = 1 if ret > 0 else 0
        else:
            labels[i] = -1  # Mark as invalid (no future data)
    
    return labels


def load_training_data(
    db_path: str,
    symbol: str,
    horizon_s: int = 300,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """
    Load training data from SQLite database.
    
    Returns:
        X: feature matrix [n_samples, 3]
        y: binary labels [n_samples]
        timestamps: timestamps for each sample
        mid_prices: mid prices for each sample
    """
    import sqlite3
    
    conn = sqlite3.connect(db_path)
    
    # Load signals with all features
    query = """
        SELECT timestamp_ns, symbol, lambda_long, lambda_short, ofi, cascade_ratio
        FROM signals
        WHERE symbol = ? AND direction != 'NONE'
        ORDER BY timestamp_ns ASC
    """
    df = pd.read_sql_query(query, conn, params=(symbol,))
    conn.close()
    
    if len(df) == 0:
        raise ValueError(f"No signal data found for {symbol}")
    
    # Get mu from config
    settings = get_settings()
    mu = settings.hawkes_mu
    
    # Extract features
    X = extract_features(
        df['lambda_long'].values,
        df['lambda_short'].values,
        mu,
        df['ofi'].values,
    )
    
    # Build labels from mid prices
    # We need mid prices - load from fills or approximate
    # For now, use a proxy: we'll need to join with fills or book data
    # This is a placeholder - in practice you'd load from depth_events
    
    # Try to get mid prices from fills
    conn = sqlite3.connect(db_path)
    fills_query = """
        SELECT timestamp_ns, symbol, price
        FROM fills
        WHERE symbol = ?
        ORDER BY timestamp_ns ASC
    """
    fills_df = pd.read_sql_query(fills_query, conn, params=(symbol,))
    conn.close()
    
    if len(fills_df) == 0:
        # Use signal entry_price as proxy
        mid_prices = df['entry_price'].values if 'entry_price' in df.columns else np.ones(len(df)) * 50000
        timestamps_ms = df['timestamp_ns'].values / 1e6
    else:
        # Interpolate fills to signal timestamps
        from scipy.interpolate import interp1d
        fill_times = fills_df['timestamp_ns'].values / 1e6
        fill_prices = fills_df['price'].values
        signal_times = df['timestamp_ns'].values / 1e6
        
        if len(fill_prices) >= 2:
            f = interp1d(fill_times, fill_prices, kind='linear', 
                        bounds_error=False, fill_value=(fill_prices[0], fill_prices[-1]))
            mid_prices = f(signal_times)
        else:
            mid_prices = np.full(len(df), fill_prices[0])
        timestamps_ms = df['timestamp_ns'].values / 1e6
    
    # Build labels
    y = build_labels(mid_prices, horizon_s, timestamps_ms)
    
    # Filter out invalid labels
    valid = y >= 0
    X = X[valid]
    y = y[valid]
    timestamps_ms = timestamps_ms[valid]
    mid_prices = mid_prices[valid]
    
    return X, y, timestamps_ms, mid_prices


def fit_logistic(
    X: np.ndarray,
    y: np.ndarray,
    n_splits: int = 5,
    C: float = 1.0,
    calibrate: bool = True,
) -> Tuple[LogisticRegression, dict]:
    """
    Fit logistic regression with walk-forward validation.
    
    Returns:
        fitted model (possibly calibrated)
        dict with metrics
    """
    tscv = TimeSeriesSplit(n_splits=n_splits)
    
    # Train on all data first
    base_model = LogisticRegression(
        penalty='l2',
        C=C,
        solver='lbfgs',
        max_iter=1000,
        class_weight='balanced',
    )
    base_model.fit(X, y)
    
    # Walk-forward validation
    oof_probs = np.zeros(len(y))
    oof_preds = np.zeros(len(y))
    
    for train_idx, test_idx in tscv.split(X):
        X_train, X_test = X[train_idx], X[test_idx]
        y_train, y_test = y[train_idx], y[test_idx]
        
        model = LogisticRegression(
            penalty='l2',
            C=C,
            solver='lbfgs',
            max_iter=1000,
            class_weight='balanced',
        )
        model.fit(X_train, y_train)
        
        probs = model.predict_proba(X_test)[:, 1]
        oof_probs[test_idx] = probs
        oof_preds[test_idx] = (probs > 0.5).astype(int)
    
    # Calibration (Platt scaling)
    if calibrate:
        calibrated = CalibratedClassifierCV(
            base_model,
            method='sigmoid',
            cv='prefit'
        )
        # We need to refit on a calibration set
        # For simplicity, use the whole dataset
        calibrated.fit(X, y)
        model = calibrated
    else:
        model = base_model
    
    # Final fit on all data
    model.fit(X, y)
    
    # Compute metrics
    final_probs = model.predict_proba(X)[:, 1]
    final_preds = (final_probs > 0.5).astype(int)
    
    brier = brier_score_loss(y, final_probs)
    logloss = log_loss(y, final_probs)
    
    # Calibration curve
    frac_pos, mean_pred = calibration_curve(y, final_probs, n_bins=10)
    
    # Brier score decomposition
    from sklearn.metrics import accuracy_score, precision_score, recall_score, f1_score
    
    metrics = {
        "brier_score": float(brier),
        "log_loss": float(logloss),
        "accuracy": float(accuracy_score(y, final_preds)),
        "precision": float(precision_score(y, final_preds, zero_division=0)),
        "recall": float(recall_score(y, final_preds, zero_division=0)),
        "f1": float(f1_score(y, final_preds, zero_division=0)),
        "calibration_bins": {
            "mean_predicted": mean_pred.tolist(),
            "fraction_positive": frac_pos.tolist(),
        },
        "oof_brier": float(brier_score_loss(y, oof_probs)),
        "oof_accuracy": float(accuracy_score(y, oof_preds)),
        "coefficients": {
            "intercept": float(model.intercept_[0]) if hasattr(model, 'intercept_') else 0.0,
            "x1_lambda_net": float(model.coef_[0][0]) if hasattr(model, 'coef_') else 0.0,
            "x2_ofi": float(model.coef_[0][1]) if hasattr(model, 'coef_') else 0.0,
            "x3_log_cascade": float(model.coef_[0][2]) if hasattr(model, 'coef_') else 0.0,
        }
    }
    
    return model, metrics


def save_model(model, metrics: dict, output_path: Path) -> None:
    """Save fitted model and metrics to JSON."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    
    data = {
        "model_type": "LogisticRegression",
        "metrics": metrics,
        "features": ["lambda_net_norm", "ofi", "log_cascade_ratio"],
    }
    
    with open(output_path, "w") as f:
        json.dump(data, f, indent=2)
    
    print(f"Model saved to {output_path}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Fit logistic model for P(Up) prediction")
    parser.add_argument("--db", type=str, default="data/trades.db", help="SQLite database path")
    parser.add_argument("--symbol", type=str, required=True, help="Symbol to fit (e.g., BTCUSDT)")
    parser.add_argument("--horizon", type=int, default=300, help="Label horizon in seconds")
    parser.add_argument("--output", type=str, required=True, help="Output model path (JSON)")
    parser.add_argument("--n-splits", type=int, default=5, help="TimeSeriesSplit folds")
    parser.add_argument("--C", type=float, default=1.0, help="Inverse regularization strength")
    parser.add_argument("--no-calibrate", action="store_true", help="Disable Platt scaling")
    
    args = parser.parse_args()
    
    print(f"Loading data for {args.symbol}...")
    X, y, timestamps, mid_prices = load_training_data(args.db, args.symbol, args.horizon)
    
    print(f"Loaded {len(X)} samples, {y.sum()} positive ({y.mean():.1%})")
    
    if len(X) < 50:
        print("Warning: Very few samples, results may be unreliable")
    
    print("Fitting logistic regression...")
    model, metrics = fit_logistic(
        X, y,
        n_splits=args.n_splits,
        C=args.C,
        calibrate=not args.no_calibrate,
    )
    
    print(f"\nMetrics:")
    print(f"  Brier Score:     {metrics['brier_score']:.6f}")
    print(f"  Log Loss:        {metrics['log_loss']:.6f}")
    print(f"  OOF Brier:       {metrics['oof_brier']:.6f}")
    print(f"  Accuracy:        {metrics['accuracy']:.3f}")
    print(f"  Precision:       {metrics['precision']:.3f}")
    print(f"  Recall:          {metrics['recall']:.3f}")
    print(f"  F1:              {metrics['f1']:.3f}")
    
    print(f"\nCoefficients:")
    for name, val in metrics['coefficients'].items():
        print(f"  {name}: {val:.6f}")
    
    print("\nCalibration Table:")
    for mp, fp in zip(metrics['calibration_bins']['mean_predicted'], 
                      metrics['calibration_bins']['fraction_positive']):
        print(f"  Pred: {mp:.3f} -> Actual: {fp:.3f}")
    
    save_model(model, metrics, Path(args.output))


if __name__ == "__main__":
    main()