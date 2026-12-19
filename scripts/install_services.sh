#!/bin/bash
# =====================================================================
# Install all Liquidation Hunter systemd user services
# Run as: bash scripts/install_services.sh
# =====================================================================

set -e

PROJECT_DIR="/home/ubuntu/repos/liquidation-hunter"
SERVICE_DIR="$HOME/.config/systemd/user"

echo "📦 Installing Liquidation Hunter systemd user services..."

# Create user systemd directory
mkdir -p "$SERVICE_DIR"

# Copy all service files
cp "$PROJECT_DIR/deploy/liquidation-hunter-user.service" "$SERVICE_DIR/"
cp "$PROJECT_DIR/deploy/strategy_1_momentum_aggressive.service" "$SERVICE_DIR/"
cp "$PROJECT_DIR/deploy/strategy_2_reversion_conservative.service" "$SERVICE_DIR/"
cp "$PROJECT_DIR/deploy/strategy_3_hawkes_only.service" "$SERVICE_DIR/"
cp "$PROJECT_DIR/deploy/strategy_4_equity_mean_reversion.service" "$SERVICE_DIR/"
cp "$PROJECT_DIR/deploy/strategy_5_commodity_trend.service" "$SERVICE_DIR/"

# Reload systemd
systemctl --user daemon-reload

echo "✅ Services installed:"
systemctl --user list-unit-files | grep liquidation-hunter

echo ""
echo "🚀 To enable and start all services:"
echo "   systemctl --user enable --now liquidation-hunter-user.service"
echo "   systemctl --user enable --now strategy_1_momentum_aggressive.service"
echo "   systemctl --user enable --now strategy_2_reversion_conservative.service"
echo "   systemctl --user enable --now strategy_3_hawkes_only.service"
echo "   systemctl --user enable --now strategy_4_equity_mean_reversion.service"
echo "   systemctl --user enable --now strategy_5_commodity_trend.service"
echo ""
echo "📊 Or use the master script:"
echo "   bash scripts/manage_strategies.sh start"
echo ""
echo "📝 View logs:"
echo "   journalctl --user -u liquidation-hunter-user -f"
echo "   journalctl --user -u strategy_1_momentum_aggressive -f"
echo ""
echo "🔧 Enable auto-start on boot (requires lingering):"
echo "   loginctl enable-linger ubuntu"