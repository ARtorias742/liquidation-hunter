"""
FastAPI Dashboard Backend with WebSocket for Real-Time Updates.

Serves:
- REST API for current state, history, stats
- WebSocket for live streaming of Hawkes intensities, OFI, signals
- Static HTML dashboard
"""
from __future__ import annotations

import asyncio
import json
import time
from contextlib import asynccontextmanager
from dataclasses import dataclass

import websockets
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from loguru import logger

from src.config import get_settings
from src.execution.paper_broker import PaperBroker
from src.signals.hawkes import MultiSymbolHawkes
from src.signals.ofi import OFICalculator
from src.strategy.probability import SignalEngine


# Global state (in production, use proper dependency injection)
@dataclass
class DashboardState:
    hawkes: MultiSymbolHawkes | None = None
    ofi: OFICalculator | None = None
    signal_engine: SignalEngine | None = None
    broker: PaperBroker | None = None


state = DashboardState()
active_websockets: set[WebSocket] = set()
settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    logger.info("Dashboard starting up...")
    yield
    # Shutdown
    logger.info("Dashboard shutting down...")
    for ws in active_websockets.copy():
        await ws.close()


app = FastAPI(
    title="Liquidation Hunter Dashboard",
    version="1.0.0",
    lifespan=lifespan,
)

# Serve static files
app.mount("/static", StaticFiles(directory="src/dashboard"), name="static")


# =====================================================================
# WebSocket Manager
# =====================================================================

class ConnectionManager:
    def __init__(self):
        self.active_connections: set[WebSocket] = set()

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.add(websocket)
        logger.info(f"WebSocket connected. Total: {len(self.active_connections)}")

    def disconnect(self, websocket: WebSocket):
        self.active_connections.discard(websocket)
        logger.info(f"WebSocket disconnected. Total: {len(self.active_connections)}")

    async def broadcast(self, message: dict):
        """Broadcast message to all connected clients."""
        if not self.active_connections:
            return

        data = json.dumps(message)
        disconnected = set()

        for ws in self.active_connections:
            try:
                await ws.send_text(data)
            except websockets.exceptions.WebSocketException:
                disconnected.add(ws)

        for ws in disconnected:
            self.disconnect(ws)


manager = ConnectionManager()


async def broadcast_loop():
    """Background task to broadcast live updates."""
    while True:
        await asyncio.sleep(1.0)  # 1Hz updates

        if not manager.active_connections:
            continue

        try:
            message = build_live_update()
            await manager.broadcast(message)
        except Exception as e:  # noqa: BLE001
            logger.error(f"Broadcast error: {e}")


def build_live_update() -> dict:
    """Build live update message from current state."""
    update = {
        "type": "live_update",
        "timestamp": time.time(),
        "symbols": {},
    }

    if state.hawkes:
        for symbol, tracker in state.hawkes.trackers.items():
            lambda_long, lambda_short = tracker.get_intensities()
            update["symbols"][symbol] = {
                "lambda_long": lambda_long,
                "lambda_short": lambda_short,
                "lambda_net": tracker.get_lambda_net(),
                "cascade_ratio": tracker.get_cascade_ratio(),
                "cascade_direction": tracker.get_cascade_direction(),
                "is_cascade": tracker.is_cascade(),
            }

    if state.ofi:
        for symbol, ofi_state in state.ofi.get_all_states().items():
            if symbol in update["symbols"]:
                update["symbols"][symbol]["ofi"] = ofi_state.ofi_value
                update["symbols"][symbol]["ofi_timestamp"] = ofi_state.timestamp_local / 1e9

    if state.broker:
        broker_state = state.broker.get_state()
        update["equity"] = state.broker.get_equity()
        update["daily_pnl"] = broker_state.daily_pnl
        update["total_trades"] = broker_state.total_trades
        update["total_fees"] = broker_state.total_fees
        update["open_positions"] = {
            s: {
                "side": p.side.value,
                "entry_price": p.entry_price,
                "quantity": p.quantity,
                "unrealized_pnl": p.unrealized_pnl,
            }
            for s, p in broker_state.positions.items() if p.is_open
        }

    # Recent signals
    if state.broker:
        signals = state.broker.get_recent_signals(10)
        update["recent_signals"] = signals[:10]

    return update


# =====================================================================
# REST API Endpoints
# =====================================================================

@app.get("/")
async def root():
    """Serve the main dashboard HTML."""
    return FileResponse("src/dashboard/index.html")


@app.get("/api/health")

@app.get("/api/ready")
async def ready():
    """Readiness check for orchestration."""
    try:
        # Verify critical components
        if not state.hawkes:
            return {"status": "not ready", "reason": "Hawkes not initialized"}
        if not state.ofi:
            return {"status": "not ready", "reason": "OFI not initialized"}
        if not state.signal_engine:
            return {"status": "not ready", "reason": "Signal engine not initialized"}
        return {"status": "ready", "components": "healthy"}
    except Exception as e:
        return {"status": "not ready", "error": str(e)}
async def health():
    return {"status": "ok", "timestamp": time.time()}


@app.get("/api/state")
async def get_state():
    """Get complete current state."""
    return build_live_update()


@app.get("/api/symbols")
async def get_symbols():
    return {"symbols": settings.symbols}


@app.get("/api/hawkes/{symbol}")
async def get_hawkes(symbol: str):
    if not state.hawkes:
        return {"error": "Hawkes not initialized"}

    tracker = state.hawkes.get_tracker(symbol.upper())
    if not tracker:
        return {"error": f"Symbol {symbol} not tracked"}

    return tracker.get_stats()


@app.get("/api/ofi/{symbol}")
async def get_ofi(symbol: str):
    if not state.ofi:
        return {"error": "OFI not initialized"}

    ofi_state = state.ofi.get_state(symbol.upper())
    if not ofi_state:
        return {"error": f"No OFI data for {symbol}"}

    return ofi_state.to_dict()


@app.get("/api/signals/recent")
async def get_recent_signals(limit: int = 50):
    if not state.broker:
        return {"signals": []}
    return {"signals": state.broker.get_recent_signals(limit)}


@app.get("/api/fills/recent")
async def get_recent_fills(limit: int = 50):
    if not state.broker:
        return {"fills": []}
    return {"fills": state.broker.get_recent_fills(limit)}


@app.get("/api/equity-curve")
async def get_equity_curve(limit: int = 500):
    if not state.broker:
        return {"equity_curve": []}
    return {"equity_curve": state.broker.get_equity_curve(limit)}


@app.get("/api/stats")
async def get_stats():
    if not state.broker:
        return {}
    return state.broker.get_trade_stats()


@app.get("/api/cascade-alerts")
async def get_cascade_alerts():
    if not state.hawkes:
        return {"alerts": []}
    return {"alerts": state.hawkes.get_cascade_alerts()}


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await manager.connect(websocket)
    try:
        # Send initial state
        await websocket.send_text(json.dumps(build_live_update()))

        # Keep connection alive
        while True:
            data = await websocket.receive_text()
            # Handle client messages if needed
            try:
                msg = json.loads(data)
                if msg.get("type") == "ping":
                    await websocket.send_text(json.dumps({"type": "pong"}))
            except json.JSONDecodeError:
                pass
    except WebSocketDisconnect:
        manager.disconnect(websocket)
    except Exception as e:  # noqa: BLE001
        logger.error(f"WebSocket error: {e}")
        manager.disconnect(websocket)


# =====================================================================
# Integration Functions (called from main.py)
# =====================================================================

def init_dashboard(
    hawkes: MultiSymbolHawkes,
    ofi: OFICalculator,
    signal_engine: SignalEngine,
    broker: PaperBroker,
) -> None:
    """Initialize dashboard with core components."""
    state.hawkes = hawkes
    state.ofi = ofi
    state.signal_engine = signal_engine
    state.broker = broker
    logger.info("Dashboard initialized with core components")


async def start_dashboard() -> None:
    """Start the dashboard server."""
    import uvicorn
    config = uvicorn.Config(
        app,
        host=settings.dashboard_host,
        port=settings.dashboard_port,
        log_level=settings.log_level.lower(),
    )
    server = uvicorn.Server(config)
    await server.serve()


# Background task for broadcasting
_broadcast_task: asyncio.Task | None = None


async def start_broadcast_task():
    global _broadcast_task
    if _broadcast_task is None or _broadcast_task.done():
        _broadcast_task = asyncio.create_task(broadcast_loop())


async def stop_broadcast_task():
    global _broadcast_task  # noqa: PLW0602
    if _broadcast_task and not _broadcast_task.done():
        _broadcast_task.cancel()
        try:
            await _broadcast_task
        except asyncio.CancelledError:
            pass