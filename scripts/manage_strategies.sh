#!/bin/bash
# =====================================================================
# Manage all Liquidation Hunter strategies as systemd services
# Usage: bash scripts/manage_strategies.sh [start|stop|restart|status|logs|enable|disable]
# =====================================================================

set -e

SERVICES=(
    "liquidation-hunter-user.service"
    "strategy_1_momentum_aggressive.service"
    "strategy_2_reversion_conservative.service"
    "strategy_3_hawkes_only.service"
    "strategy_4_equity_mean_reversion.service"
    "strategy_5_commodity_trend.service"
)

ACTION="${1:-status}"

case "$ACTION" in
    start)
        echo "🚀 Starting all strategies..."
        for svc in "${SERVICES[@]}"; do
            echo "  Starting $svc..."
            systemctl --user start "$svc"
        done
        sleep 2
        $0 status
        ;;
    stop)
        echo "🛑 Stopping all strategies..."
        for svc in "${SERVICES[@]}"; do
            echo "  Stopping $svc..."
            systemctl --user stop "$svc"
        done
        ;;
    restart)
        echo "🔄 Restarting all strategies..."
        for svc in "${SERVICES[@]}"; do
            echo "  Restarting $svc..."
            systemctl --user restart "$svc"
        done
        sleep 2
        $0 status
        ;;
    status)
        echo "📊 Strategy Status:"
        echo "==================="
        for svc in "${SERVICES[@]}"; do
            status=$(systemctl --user is-active "$svc" 2>/dev/null || echo "inactive")
            enabled=$(systemctl --user is-enabled "$svc" 2>/dev/null || echo "disabled")
            printf "  %-45s %-10s %-10s\n" "$svc" "$status" "$enabled"
        done
        echo ""
        echo "💾 Memory/CPU Usage:"
        systemctl --user show "${SERVICES[@]}" --property=MemoryCurrent,CPUQuotaPerSecUSec --value 2>/dev/null | paste - -
        ;;
    logs)
        SERVICE="${2:-liquidation-hunter-user.service}"
        echo "📜 Following logs for $SERVICE (Ctrl+C to exit)..."
        journalctl --user -u "$SERVICE" -f
        ;;
    enable)
        echo "✅ Enabling all strategies for auto-start..."
        for svc in "${SERVICES[@]}"; do
            systemctl --user enable "$svc"
        done
        loginctl enable-linger ubuntu 2>/dev/null || true
        ;;
    disable)
        echo "❌ Disabling all strategies..."
        for svc in "${SERVICES[@]}"; do
            systemctl --user disable "$svc"
        done
        ;;
    install)
        bash scripts/install_services.sh
        ;;
    *)
        echo "Usage: $0 [start|stop|restart|status|logs|enable|disable|install]"
        echo ""
        echo "Commands:"
        echo "  start    - Start all strategies"
        echo "  stop     - Stop all strategies"
        echo "  restart  - Restart all strategies"
        echo "  status   - Show status of all strategies (default)"
        echo "  logs     - Follow logs (add service name as 2nd arg)"
        echo "  enable   - Enable auto-start on boot"
        echo "  disable  - Disable auto-start"
        echo "  install  - Install service files"
        exit 1
        ;;
esac