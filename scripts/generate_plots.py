#!/usr/bin/env python3
"""
Generate trading visualization plots from the database.
Run periodically to create updated charts for the dashboard.
"""
import sqlite3
import pandas as pd
import matplotlib
matplotlib.use('Agg')  # Non-interactive backend
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from datetime import datetime
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent.parent))

DB_PATH = "data/trades.db"
OUTPUT_DIR = "docs/plots"

def load_data():
    """Load all trading data from database."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    
    # Equity curve
    equity = pd.read_sql("""
        SELECT 
            datetime(timestamp_ns / 1e9, 'unixepoch') as timestamp,
            equity, daily_pnl, drawdown
        FROM equity_curve 
        ORDER BY timestamp_ns
    """, conn)
    
    # Signals
    signals = pd.read_sql("""
        SELECT 
            datetime(timestamp_ns / 1e9, 'unixepoch') as timestamp,
            symbol, direction, probability_up, cascade_ratio, ofi,
            lambda_long, lambda_short, lambda_net, edge,
            position_size_usdt, entry_price, reasons
        FROM signals 
        ORDER BY timestamp_ns
    """, conn)
    
    # Fills
    fills = pd.read_sql("""
        SELECT 
            datetime(timestamp_ns / 1e9, 'unixepoch') as timestamp,
            symbol, side, price, quantity, fee, order_id, trade_id
        FROM fills 
        ORDER BY timestamp_ns
    """, conn)
    
    # Positions
    positions = pd.read_sql("""
        SELECT 
            datetime(entry_time_ns / 1e9, 'unixepoch') as entry_time,
            datetime(exit_time_ns / 1e9, 'unixepoch') as exit_time,
            symbol, side, entry_price, quantity, stop_loss, take_profit,
            exit_price, realized_pnl, exit_reason, is_open
        FROM positions 
        ORDER BY entry_time_ns
    """, conn)
    
    conn.close()
    return equity, signals, fills, positions

def plot_equity_curve(equity: pd.DataFrame, output_dir: Path):
    """Plot equity curve with drawdown."""
    if equity.empty:
        print("No equity data to plot")
        return
    
    equity['timestamp'] = pd.to_datetime(equity['timestamp'])
    
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(14, 10), height_ratios=[3, 1], sharex=True)
    
    # Equity curve
    ax1.plot(equity['timestamp'], equity['equity'], 'b-', linewidth=1.5, label='Equity')
    ax1.axhline(y=equity['equity'].iloc[0], color='gray', linestyle='--', alpha=0.5, label='Starting Equity')
    ax1.fill_between(equity['timestamp'], equity['equity'], equity['equity'].iloc[0], 
                     where=(equity['equity'] >= equity['equity'].iloc[0]), 
                     color='green', alpha=0.1)
    ax1.fill_between(equity['timestamp'], equity['equity'], equity['equity'].iloc[0], 
                     where=(equity['equity'] < equity['equity'].iloc[0]), 
                     color='red', alpha=0.1)
    ax1.set_ylabel('Equity (USDT)', fontsize=12)
    ax1.set_title(f'Equity Curve (Start: {equity["equity"].iloc[0]:.2f} USDT, Current: {equity["equity"].iloc[-1]:.2f} USDT)', fontsize=14)
    ax1.legend(loc='upper left')
    ax1.grid(True, alpha=0.3)
    
    # Daily PnL
    ax2.bar(equity['timestamp'], equity['daily_pnl'], width=0.02, color=['green' if x >= 0 else 'red' for x in equity['daily_pnl']], alpha=0.7)
    ax2.set_ylabel('Daily PnL (USDT)', fontsize=12)
    ax2.axhline(y=0, color='black', linewidth=0.5)
    ax2.grid(True, alpha=0.3)
    
    # Format x-axis
    ax2.xaxis.set_major_formatter(mdates.DateFormatter('%m-%d %H:%M'))
    ax2.xaxis.set_major_locator(mdates.HourLocator(interval=4))
    plt.xticks(rotation=45)
    
    plt.tight_layout()
    plt.savefig(output_dir / 'equity_curve.png', dpi=150, bbox_inches='tight')
    plt.close()
    print(f"Saved: {output_dir / 'equity_curve.png'}")

def plot_drawdown(equity: pd.DataFrame, output_dir: Path):
    """Plot drawdown chart."""
    if equity.empty:
        return
    
    equity['timestamp'] = pd.to_datetime(equity['timestamp'])
    
    fig, ax = plt.subplots(figsize=(14, 5))
    ax.fill_between(equity['timestamp'], equity['drawdown'], 0, color='red', alpha=0.3)
    ax.plot(equity['timestamp'], equity['drawdown'], 'r-', linewidth=1)
    ax.axhline(y=0, color='black', linewidth=0.5)
    ax.set_ylabel('Drawdown', fontsize=12)
    ax.set_title(f'Drawdown (Max: {equity["drawdown"].max():.2%})', fontsize=14)
    ax.grid(True, alpha=0.3)
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda y, _: f'{y:.1%}'))
    
    ax.xaxis.set_major_formatter(mdates.DateFormatter('%m-%d %H:%M'))
    ax.xaxis.set_major_locator(mdates.HourLocator(interval=4))
    plt.xticks(rotation=45)
    
    plt.tight_layout()
    plt.savefig(output_dir / 'drawdown.png', dpi=150, bbox_inches='tight')
    plt.close()
    print(f"Saved: {output_dir / 'drawdown.png'}")

def plot_trades(fills: pd.DataFrame, positions: pd.DataFrame, output_dir: Path):
    """Plot trade entries/exits on price chart (if we have price data)."""
    if fills.empty:
        print("No fills to plot")
        return
    
    # For now just create a trade summary
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 5))
    
    # Trade count by symbol
    symbol_counts = fills['symbol'].value_counts()
    ax1.bar(symbol_counts.index, symbol_counts.values, color='steelblue', alpha=0.7)
    ax1.set_title('Trades by Symbol')
    ax1.set_ylabel('Number of Trades')
    ax1.grid(True, alpha=0.3, axis='y')
    
    # Trade side distribution
    side_counts = fills['side'].value_counts()
    ax2.pie(side_counts.values, labels=side_counts.index, autopct='%1.1f%%', 
            colors=['green', 'red'], startangle=90)
    ax2.set_title('Trade Side Distribution')
    
    plt.tight_layout()
    plt.savefig(output_dir / 'trade_summary.png', dpi=150, bbox_inches='tight')
    plt.close()
    print(f"Saved: {output_dir / 'trade_summary.png'}")

def plot_pnl_distribution(fills: pd.DataFrame, positions: pd.DataFrame, output_dir: Path):
    """Plot PnL distribution from closed positions."""
    closed = positions[positions['is_open'] == 0]
    if closed.empty:
        print("No closed positions for PnL distribution")
        return
    
    closed['realized_pnl'] = pd.to_numeric(closed['realized_pnl'])
    
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 5))
    
    # PnL histogram
    ax1.hist(closed['realized_pnl'], bins=20, color='steelblue', alpha=0.7, edgecolor='black')
    ax1.axvline(x=0, color='red', linestyle='--', linewidth=2)
    ax1.set_xlabel('Realized PnL (USDT)')
    ax1.set_ylabel('Frequency')
    ax1.set_title(f'PnL Distribution (Win Rate: {(closed["realized_pnl"] > 0).mean():.1%})')
    ax1.grid(True, alpha=0.3)
    
    # Cumulative PnL
    closed = closed.sort_values('exit_time')
    closed['cum_pnl'] = closed['realized_pnl'].cumsum()
    ax2.plot(range(len(closed)), closed['cum_pnl'], 'b-', linewidth=2)
    ax2.axhline(y=0, color='black', linewidth=0.5)
    ax2.fill_between(range(len(closed)), closed['cum_pnl'], 0, 
                     where=(closed['cum_pnl'] >= 0), color='green', alpha=0.1)
    ax2.fill_between(range(len(closed)), closed['cum_pnl'], 0, 
                     where=(closed['cum_pnl'] < 0), color='red', alpha=0.1)
    ax2.set_xlabel('Trade Number')
    ax2.set_ylabel('Cumulative PnL (USDT)')
    ax2.set_title('Cumulative PnL')
    ax2.grid(True, alpha=0.3)
    
    plt.tight_layout()
    plt.savefig(output_dir / 'pnl_distribution.png', dpi=150, bbox_inches='tight')
    plt.close()
    print(f"Saved: {output_dir / 'pnl_distribution.png'}")

def plot_signals(signals: pd.DataFrame, output_dir: Path):
    """Plot signal statistics."""
    if signals.empty:
        print("No signals to plot")
        return
    
    fig, axes = plt.subplots(2, 2, figsize=(14, 10))
    
    # Signal count by symbol
    if 'symbol' in signals.columns:
        sig_counts = signals['symbol'].value_counts()
        axes[0, 0].bar(sig_counts.index, sig_counts.values, color='steelblue', alpha=0.7)
        axes[0, 0].set_title('Signals by Symbol')
        axes[0, 0].grid(True, alpha=0.3, axis='y')
    
    # Signal direction
    if 'direction' in signals.columns:
        dir_counts = signals['direction'].value_counts()
        axes[0, 1].pie(dir_counts.values, labels=dir_counts.index, autopct='%1.1f%%',
                       colors=['green', 'red', 'gray'], startangle=90)
        axes[0, 1].set_title('Signal Direction')
    
    # Cascade ratio distribution
    if 'cascade_ratio' in signals.columns:
        axes[1, 0].hist(signals['cascade_ratio'], bins=30, color='orange', alpha=0.7, edgecolor='black')
        axes[1, 0].axvline(x=3.0, color='red', linestyle='--', label='Threshold (3.0)')
        axes[1, 0].set_xlabel('Cascade Ratio')
        axes[1, 0].set_ylabel('Frequency')
        axes[1, 0].set_title('Cascade Ratio Distribution')
        axes[1, 0].legend()
        axes[1, 0].grid(True, alpha=0.3)
    
    # OFI distribution
    if 'ofi' in signals.columns:
        axes[1, 1].hist(signals['ofi'], bins=30, color='purple', alpha=0.7, edgecolor='black')
        axes[1, 1].axvline(x=0, color='black', linestyle='-', linewidth=0.5)
        axes[1, 1].axvline(x=0.15, color='red', linestyle='--', label='Threshold (0.15)')
        axes[1, 1].axvline(x=-0.15, color='red', linestyle='--')
        axes[1, 1].set_xlabel('OFI')
        axes[1, 1].set_ylabel('Frequency')
        axes[1, 1].set_title('OFI Distribution')
        axes[1, 1].legend()
        axes[1, 1].grid(True, alpha=0.3)
    
    plt.tight_layout()
    plt.savefig(output_dir / 'signals.png', dpi=150, bbox_inches='tight')
    plt.close()
    print(f"Saved: {output_dir / 'signals.png'}")

def generate_summary_report(equity, signals, fills, positions, output_dir: Path):
    """Generate a text summary report."""
    report = []
    report.append("=" * 60)
    report.append("LIQUIDATION HUNTER - TRADING SUMMARY REPORT")
    report.append("=" * 60)
    report.append(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    report.append("")
    
    # Equity summary
    if not equity.empty:
        start_equity = equity['equity'].iloc[0]
        current_equity = equity['equity'].iloc[-1]
        total_return = (current_equity - start_equity) / start_equity * 100
        max_dd = equity['drawdown'].max() * 100
        report.append(f"EQUITY SUMMARY:")
        report.append(f"  Starting Equity: {start_equity:.2f} USDT")
        report.append(f"  Current Equity:  {current_equity:.2f} USDT")
        report.append(f"  Total Return:    {total_return:+.2f}%")
        report.append(f"  Max Drawdown:    {max_dd:.2f}%")
        report.append("")
    
    # Trade summary
    if not fills.empty:
        report.append(f"TRADE SUMMARY:")
        report.append(f"  Total Trades: {len(fills)}")
        report.append(f"  Symbols Traded: {', '.join(fills['symbol'].unique())}")
        report.append(f"  Total Fees: {fills['fee'].sum():.4f} USDT")
        report.append("")
    
    # Position summary
    if not positions.empty:
        closed = positions[positions['is_open'] == 0]
        open_pos = positions[positions['is_open'] == 1]
        
        report.append(f"POSITION SUMMARY:")
        report.append(f"  Closed Positions: {len(closed)}")
        report.append(f"  Open Positions:   {len(open_pos)}")
        
        if len(closed) > 0:
            wins = len(closed[closed['realized_pnl'] > 0])
            losses = len(closed[closed['realized_pnl'] <= 0])
            win_rate = wins / len(closed) * 100
            avg_win = closed[closed['realized_pnl'] > 0]['realized_pnl'].mean() if wins > 0 else 0
            avg_loss = closed[closed['realized_pnl'] <= 0]['realized_pnl'].mean() if losses > 0 else 0
            total_pnl = closed['realized_pnl'].sum()
            
            report.append(f"  Win Rate: {win_rate:.1f}% ({wins}W / {losses}L)")
            report.append(f"  Avg Win: {avg_win:.2f} USDT")
            report.append(f"  Avg Loss: {avg_loss:.2f} USDT")
            report.append(f"  Net PnL: {total_pnl:.2f} USDT")
        report.append("")
    
    # Signal summary
    if not signals.empty:
        report.append(f"SIGNAL SUMMARY:")
        report.append(f"  Total Signals: {len(signals)}")
        if 'direction' in signals.columns:
            for d, c in signals['direction'].value_counts().items():
                report.append(f"  {d}: {c}")
        report.append("")
    
    report.append("=" * 60)
    
    report_text = "\n".join(report)
    print(report_text)
    
    with open(output_dir / 'summary_report.txt', 'w') as f:
        f.write(report_text)
    print(f"Saved: {output_dir / 'summary_report.txt'}")

def main():
    output_dir = Path(OUTPUT_DIR)
    output_dir.mkdir(parents=True, exist_ok=True)
    
    print("Loading data from database...")
    equity, signals, fills, positions = load_data()
    
    print(f"Equity points: {len(equity)}")
    print(f"Signals: {len(signals)}")
    print(f"Fills: {len(fills)}")
    print(f"Positions: {len(positions)}")
    
    print("\nGenerating plots...")
    plot_equity_curve(equity, output_dir)
    plot_drawdown(equity, output_dir)
    plot_trades(fills, positions, output_dir)
    plot_pnl_distribution(fills, positions, output_dir)
    plot_signals(signals, output_dir)
    
    print("\nGenerating summary report...")
    generate_summary_report(equity, signals, fills, positions, output_dir)
    
    print(f"\nAll outputs saved to: {output_dir.absolute()}")

if __name__ == "__main__":
    main()