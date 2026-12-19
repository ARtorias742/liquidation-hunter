#!/usr/bin/env python3
"""
Performance Analysis Script for Multi-Strategy Liquidation Hunter.

Generates comprehensive analysis reports from the unified database.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent))

UNIFIED_DB = "data/unified_trades.db"
REPORT_DIR = Path("analysis/reports")
REPORT_DIR.mkdir(parents=True, exist_ok=True)


class PerformanceAnalyzer:
    """Analyzes multi-strategy performance from unified database."""

    def __init__(self, db_path: str = UNIFIED_DB):
        self.db_path = db_path
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.conn.close()

    # ---------------------------------------------------------------------
    # Data Loading
    # ---------------------------------------------------------------------

    def load_trades(self) -> pd.DataFrame:
        """Load all closed trades with strategy info."""
        query = """
            SELECT t.*, s.name as strategy_name, s.mode, s.asset_class, s.exchange,
                   r.run_id, r.start_time_ns as run_start
            FROM trades t
            JOIN strategies s ON t.strategy_id = s.id
            JOIN strategy_runs r ON t.run_id = r.run_id
            WHERE t.is_open = 0 AND t.realized_pnl IS NOT NULL
            ORDER BY t.entry_time_ns
        """
        df = pd.read_sql_query(query, self.conn)
        df['entry_time'] = pd.to_datetime(df['entry_time_ns'], unit='ns')
        df['exit_time'] = pd.to_datetime(df['exit_time_ns'], unit='ns')
        df['hold_minutes'] = df['hold_seconds'] / 60
        df['hour_utc'] = df['entry_time'].dt.hour
        df['day_of_week'] = df['entry_time'].dt.day_name()
        return df

    def load_signals(self) -> pd.DataFrame:
        """Load all signals with execution info."""
        query = """
            SELECT sig.*, s.name as strategy_name
            FROM signals sig
            JOIN strategies s ON sig.strategy_id = s.id
            ORDER BY sig.timestamp_ns
        """
        df = pd.read_sql_query(query, self.conn)
        df['timestamp'] = pd.to_datetime(df['timestamp_ns'], unit='ns')
        return df

    def load_runs(self) -> pd.DataFrame:
        """Load all completed runs."""
        query = """
            SELECT r.*, s.name as strategy_name, s.mode, s.asset_class, s.exchange,
                   s.initial_capital, s.target_profit
            FROM strategy_runs r
            JOIN strategies s ON r.strategy_id = s.id
            WHERE r.status = 'completed'
            ORDER BY r.start_time_ns
        """
        df = pd.read_sql_query(query, self.conn)
        df['start_time'] = pd.to_datetime(df['start_time_ns'], unit='ns')
        df['duration_hours'] = (df['end_time_ns'] - df['start_time_ns']) / 1e9 / 3600
        df['return_pct'] = df['total_pnl'] / df['start_equity'] * 100
        df['hit_target'] = df['total_pnl'] >= df['target_profit']
        return df

    def load_equity_curves(self) -> pd.DataFrame:
        """Load equity curve data."""
        query = """
            SELECT ec.*, s.name as strategy_name, r.run_id
            FROM equity_curve ec
            JOIN strategies s ON ec.strategy_id = s.id
            JOIN strategy_runs r ON ec.run_id = r.run_id
            ORDER BY ec.timestamp_ns
        """
        df = pd.read_sql_query(query, self.conn)
        df['timestamp'] = pd.to_datetime(df['timestamp_ns'], unit='ns')
        return df

    # ---------------------------------------------------------------------
    # Analysis Methods
    # ---------------------------------------------------------------------

    def analyze_overall(self) -> dict[str, Any]:
        """Overall performance summary."""
        trades = self.load_trades()
        runs = self.load_runs()

        if trades.empty:
            return {"error": "No trades found"}

        total_trades = len(trades)
        wins = trades[trades['realized_pnl'] > 0]
        losses = trades[trades['realized_pnl'] <= 0]

        return {
            "total_trades": total_trades,
            "wins": len(wins),
            "losses": len(losses),
            "win_rate_pct": len(wins) / total_trades * 100 if total_trades > 0 else 0,
            "total_pnl": trades['realized_pnl'].sum(),
            "total_fees": trades['fees_paid'].sum(),
            "net_pnl": trades['realized_pnl'].sum() - trades['fees_paid'].sum(),
            "avg_win": wins['realized_pnl'].mean() if len(wins) > 0 else 0,
            "avg_loss": losses['realized_pnl'].mean() if len(losses) > 0 else 0,
            "profit_factor": abs(wins['realized_pnl'].sum() / losses['realized_pnl'].sum()) if losses['realized_pnl'].sum() != 0 else float('inf'),
            "avg_hold_minutes": trades['hold_minutes'].mean(),
            "total_runs": len(runs),
            "profitable_runs": len(runs[runs['total_pnl'] > 0]),
            "target_hit_rate": runs['hit_target'].mean() * 100 if len(runs) > 0 else 0,
        }

    def analyze_by_strategy(self) -> pd.DataFrame:
        """Performance broken down by strategy."""
        trades = self.load_trades()
        if trades.empty:
            return pd.DataFrame()

        return trades.groupby('strategy_name').agg(
            trades=('trade_id', 'count'),
            wins=('realized_pnl', lambda x: (x > 0).sum()),
            losses=('realized_pnl', lambda x: (x <= 0).sum()),
            win_rate_pct=('realized_pnl', lambda x: (x > 0).mean() * 100),
            total_pnl=('realized_pnl', 'sum'),
            total_fees=('fees_paid', 'sum'),
            avg_pnl=('realized_pnl', 'mean'),
            avg_hold_min=('hold_minutes', 'mean'),
            best_trade=('realized_pnl', 'max'),
            worst_trade=('realized_pnl', 'min'),
        ).round(2).reset_index()

    def analyze_by_symbol(self) -> pd.DataFrame:
        """Performance broken down by symbol."""
        trades = self.load_trades()
        if trades.empty:
            return pd.DataFrame()

        return trades.groupby('symbol').agg(
            trades=('trade_id', 'count'),
            wins=('realized_pnl', lambda x: (x > 0).sum()),
            win_rate_pct=('realized_pnl', lambda x: (x > 0).mean() * 100),
            total_pnl=('realized_pnl', 'sum'),
            avg_pnl=('realized_pnl', 'mean'),
            avg_hold_min=('hold_minutes', 'mean'),
            total_fees=('fees_paid', 'sum'),
        ).round(2).reset_index().sort_values('total_pnl', ascending=False)

    def analyze_by_exit_reason(self) -> pd.DataFrame:
        """Performance by exit reason."""
        trades = self.load_trades()
        if trades.empty:
            return pd.DataFrame()

        return trades.groupby('exit_reason').agg(
            count=('trade_id', 'count'),
            win_rate_pct=('realized_pnl', lambda x: (x > 0).mean() * 100),
            avg_pnl=('realized_pnl', 'mean'),
            total_pnl=('realized_pnl', 'sum'),
            avg_hold_min=('hold_minutes', 'mean'),
        ).round(2).reset_index().sort_values('total_pnl', ascending=False)

    def analyze_by_hour(self) -> pd.DataFrame:
        """Performance by hour of day (UTC)."""
        trades = self.load_trades()
        if trades.empty:
            return pd.DataFrame()

        return trades.groupby('hour_utc').agg(
            trades=('trade_id', 'count'),
            win_rate_pct=('realized_pnl', lambda x: (x > 0).mean() * 100),
            avg_pnl=('realized_pnl', 'mean'),
            total_pnl=('realized_pnl', 'sum'),
        ).round(2).reset_index().sort_values('hour_utc')

    def analyze_by_hold_time(self) -> pd.DataFrame:
        """Performance by hold time buckets."""
        trades = self.load_trades()
        if trades.empty:
            return pd.DataFrame()

        bins = [0, 1, 5, 10, 30, 60, float('inf')]
        labels = ['< 1m', '1-5m', '5-10m', '10-30m', '30-60m', '> 1h']
        trades['hold_bucket'] = pd.cut(trades['hold_minutes'], bins=bins, labels=labels)

        return trades.groupby('hold_bucket', observed=True).agg(
            trades=('trade_id', 'count'),
            win_rate_pct=('realized_pnl', lambda x: (x > 0).mean() * 100),
            avg_pnl=('realized_pnl', 'mean'),
            total_pnl=('realized_pnl', 'sum'),
        ).round(2).reset_index()

    def analyze_signal_quality(self) -> dict[str, Any]:
        """Analyze signal quality (executed vs not)."""
        signals = self.load_signals()
        if signals.empty:
            return {"error": "No signals found"}

        executed = signals[signals['executed'] == 1]
        not_executed = signals[signals['executed'] == 0]

        return {
            "total_signals": len(signals),
            "executed": len(executed),
            "not_executed": len(not_executed),
            "execution_rate_pct": len(executed) / len(signals) * 100 if len(signals) > 0 else 0,
            "avg_edge_executed": executed['edge'].mean() if len(executed) > 0 else 0,
            "avg_edge_not_executed": not_executed['edge'].mean() if len(not_executed) > 0 else 0,
            "avg_cascade_executed": executed['cascade_ratio'].mean() if len(executed) > 0 else 0,
            "avg_ofi_executed": executed['ofi'].mean() if len(executed) > 0 else 0,
        }

    def analyze_runs(self) -> pd.DataFrame:
        """Detailed run analysis."""
        runs = self.load_runs()
        if runs.empty:
            return pd.DataFrame()

        return runs[['run_id', 'strategy_name', 'start_time', 'duration_hours',
                     'start_equity', 'end_equity', 'total_pnl', 'return_pct',
                     'total_trades', 'win_count', 'loss_count',
                     'max_drawdown_pct', 'kill_switch_hit', 'hit_target']].round(2)

    # ---------------------------------------------------------------------
    # Report Generation
    # ---------------------------------------------------------------------

    def generate_report(self, output_format: str = "markdown") -> str:
        """Generate comprehensive analysis report."""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

        overall = self.analyze_overall()
        by_strategy = self.analyze_by_strategy()
        by_symbol = self.analyze_by_symbol()
        by_exit = self.analyze_by_exit_reason()
        by_hour = self.analyze_by_hour()
        by_hold = self.analyze_by_hold_time()
        signal_quality = self.analyze_signal_quality()
        runs = self.analyze_runs()

        if output_format == "markdown":
            report = self._format_markdown(
                overall, by_strategy, by_symbol, by_exit,
                by_hour, by_hold, signal_quality, runs, timestamp
            )
        elif output_format == "json":
            report = json.dumps({
                "timestamp": timestamp,
                "overall": overall,
                "by_strategy": by_strategy.to_dict('records'),
                "by_symbol": by_symbol.to_dict('records'),
                "by_exit_reason": by_exit.to_dict('records'),
                "by_hour": by_hour.to_dict('records'),
                "by_hold_time": by_hold.to_dict('records'),
                "signal_quality": signal_quality,
                "runs": runs.to_dict('records'),
            }, indent=2, default=str)
        else:
            raise ValueError(f"Unknown format: {output_format}")

        # Save to file
        ext = "md" if output_format == "markdown" else "json"
        output_file = REPORT_DIR / f"performance_report_{timestamp}.{ext}"
        output_file.write_text(report)
        print(f"Report saved to: {output_file}")

        return report

    def _format_markdown(self, overall, by_strategy, by_symbol, by_exit,
                         by_hour, by_hold, signal_quality, runs, timestamp) -> str:
        """Format report as Markdown."""
        lines = [
            f"# Multi-Strategy Performance Report",
            f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            f"Report ID: {timestamp}",
            "",
            "## 📊 Overall Performance",
            "",
        ]

        if "error" not in overall:
            lines.extend([
                f"| Metric | Value |",
                f"|--------|-------|",
                f"| Total Trades | {overall['total_trades']} |",
                f"| Wins | {overall['wins']} |",
                f"| Losses | {overall['losses']} |",
                f"| **Win Rate** | **{overall['win_rate_pct']:.1f}%** |",
                f"| Total PnL | {overall['total_pnl']:.2f} INR |",
                f"| Total Fees | {overall['total_fees']:.2f} INR |",
                f"| **Net PnL** | **{overall['net_pnl']:.2f} INR** |",
                f"| Avg Win | {overall['avg_win']:.2f} INR |",
                f"| Avg Loss | {overall['avg_loss']:.2f} INR |",
                f"| Profit Factor | {overall['profit_factor']:.2f} |",
                f"| Avg Hold Time | {overall['avg_hold_minutes']:.1f} min |",
                f"| Total Runs | {overall['total_runs']} |",
                f"| Profitable Runs | {overall['profitable_runs']} |",
                f"| Target Hit Rate | {overall['target_hit_rate']:.1f}% |",
                "",
            ])
        else:
            lines.append("No trade data available.\n")

        lines.extend([
            "## 🎯 Performance by Strategy",
            "",
            by_strategy.to_markdown(index=False) if not by_strategy.empty else "No data",
            "",
            "## 💹 Performance by Symbol",
            "",
            by_symbol.to_markdown(index=False) if not by_symbol.empty else "No data",
            "",
            "## 🚪 Performance by Exit Reason",
            "",
            by_exit.to_markdown(index=False) if not by_exit.empty else "No data",
            "",
            "## 🕐 Performance by Hour (UTC)",
            "",
            by_hour.to_markdown(index=False) if not by_hour.empty else "No data",
            "",
            "## ⏱️ Performance by Hold Time",
            "",
            by_hold.to_markdown(index=False) if not by_hold.empty else "No data",
            "",
            "## 📡 Signal Quality Analysis",
            "",
        ])

        if "error" not in signal_quality:
            lines.extend([
                f"| Metric | Value |",
                f"|--------|-------|",
                f"| Total Signals | {signal_quality['total_signals']} |",
                f"| Executed | {signal_quality['executed']} |",
                f"| Not Executed | {signal_quality['not_executed']} |",
                f"| Execution Rate | {signal_quality['execution_rate_pct']:.1f}% |",
                f"| Avg Edge (Executed) | {signal_quality['avg_edge_executed']:.4f} |",
                f"| Avg Edge (Not Executed) | {signal_quality['avg_edge_not_executed']:.4f} |",
                f"| Avg Cascade (Executed) | {signal_quality['avg_cascade_executed']:.2f}x |",
                f"| Avg OFI (Executed) | {signal_quality['avg_ofi_executed']:.3f} |",
                "",
            ])

        lines.extend([
            "## 🏃 Run Details",
            "",
            runs.to_markdown(index=False) if not runs.empty else "No completed runs",
            "",
            "---",
            "*Report generated by Liquidation Hunter Multi-Strategy Analyzer*",
        ])

        return "\n".join(lines)

    def export_trades_csv(self, output_path: str | None = None) -> str:
        """Export all trades to CSV."""
        trades = self.load_trades()
        if output_path is None:
            output_path = REPORT_DIR / f"trades_export_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        trades.to_csv(output_path, index=False)
        print(f"Trades exported to: {output_path}")
        return str(output_path)

    def print_summary(self) -> None:
        """Print quick summary to console."""
        overall = self.analyze_overall()
        by_strategy = self.analyze_by_strategy()

        print("\n" + "=" * 60)
        print("PERFORMANCE SUMMARY")
        print("=" * 60)

        if "error" not in overall:
            print(f"Total Trades:     {overall['total_trades']}")
            print(f"Win Rate:         {overall['win_rate_pct']:.1f}%")
            print(f"Total PnL:        {overall['total_pnl']:.2f} INR")
            print(f"Net PnL (fees):   {overall['net_pnl']:.2f} INR")
            print(f"Profit Factor:    {overall['profit_factor']:.2f}")
            print(f"Avg Hold:         {overall['avg_hold_minutes']:.1f} min")
            print(f"Target Hit Rate:  {overall['target_hit_rate']:.1f}%")

        print("\nBy Strategy:")
        print("-" * 60)
        if not by_strategy.empty:
            for _, row in by_strategy.iterrows():
                print(f"  {row['strategy_name']:25s} | "
                      f"Trades: {row['trades']:>3d} | "
                      f"WR: {row['win_rate_pct']:>5.1f}% | "
                      f"PnL: {row['total_pnl']:>10.2f} | "
                      f"Avg: {row['avg_pnl']:>8.2f}")

        print("=" * 60 + "\n")


def main():
    parser = argparse.ArgumentParser(description="Analyze multi-strategy performance")
    parser.add_argument("--db", default=UNIFIED_DB, help="Database path")
    parser.add_argument("--format", choices=["markdown", "json"], default="markdown", help="Output format")
    parser.add_argument("--export-csv", action="store_true", help="Export trades to CSV")
    parser.add_argument("--summary", action="store_true", help="Print quick summary")
    args = parser.parse_args()

    with PerformanceAnalyzer(args.db) as analyzer:
        if args.summary:
            analyzer.print_summary()

        if args.export_csv:
            analyzer.export_trades_csv()

        report = analyzer.generate_report(args.format)
        if args.format == "markdown":
            print(report)


if __name__ == "__main__":
    main()