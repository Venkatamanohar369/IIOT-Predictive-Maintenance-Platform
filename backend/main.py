"""FastAPI application for IIoT telemetry ingestion, history queries, and live WebSockets.

Interview note:
- Uses FastAPI `lifespan` to cleanly start/stop the SQLite store, InfluxDB 2.x
  client, and paho-mqtt subscriber.
- Exposes both MQTT ingestion (`factory/+/+/telemetry`) and an HTTP ingest
  fallback (`POST /api/telemetry/ingest`) routing through the exact same
  `IngestionService.ingest()` pipeline.
"""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from typing import AsyncIterator

import httpx
from fastapi import FastAPI, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from backend.config import BackendSettings
from backend.influx_store import create_timeseries_store
from backend.ingestion import IngestionService
from backend.ml.alert_engine import AntiFlappingAlertEngine
from backend.ml.detector import AnomalyDetector
from backend.models import (
    AlertRecord,
    FaultClearProxyRequest,
    FaultInjectProxyRequest,
    MotorStateSnapshot,
    TelemetryHistoryPoint,
    TelemetryIn,
)
from backend.mqtt_subscriber import MqttTelemetrySubscriber
from backend.sqlite_store import SqliteStore
from backend.ws_manager import WebSocketManager

logger = logging.getLogger(__name__)


def create_app(settings: BackendSettings | None = None) -> FastAPI:
    """Application factory so tests can inject isolated SQLite/settings."""
    cfg = settings or BackendSettings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        sqlite_store = SqliteStore(cfg.sqlite_path)
        ts_store = create_timeseries_store(
            influx_enabled=cfg.influx_enabled,
            influx_url=cfg.influx_url,
            influx_token=cfg.influx_token,
            influx_org=cfg.influx_org,
            influx_bucket=cfg.influx_bucket,
            sqlite_store=sqlite_store,
        )
        ws_manager = WebSocketManager()
        detector = AnomalyDetector(
            warning_threshold=cfg.ml_warning_threshold,
            critical_threshold=cfg.ml_critical_threshold,
            window_frames=cfg.ml_window_frames,
            model_path=cfg.ml_model_path,
        )
        alert_engine = AntiFlappingAlertEngine(
            sqlite_store=sqlite_store,
            consecutive_windows=cfg.ml_consecutive_windows,
            warning_threshold=cfg.ml_warning_threshold,
            critical_threshold=cfg.ml_critical_threshold,
        )
        ingestion = IngestionService(
            ts_store=ts_store,
            sqlite_store=sqlite_store,
            ws_manager=ws_manager,
            detector=detector,
            alert_engine=alert_engine,
        )

        mqtt_sub: MqttTelemetrySubscriber | None = None
        if cfg.mqtt_enabled:
            mqtt_sub = MqttTelemetrySubscriber(
                host=cfg.mqtt_host,
                port=cfg.mqtt_port,
                topic=cfg.mqtt_topic,
                qos=cfg.mqtt_qos,
                loop=asyncio.get_running_loop(),
                on_telemetry=ingestion.ingest,
            )
            mqtt_sub.start()

        app.state.settings = cfg
        app.state.sqlite_store = sqlite_store
        app.state.ts_store = ts_store
        app.state.ws_manager = ws_manager
        app.state.detector = detector
        app.state.alert_engine = alert_engine
        app.state.ingestion = ingestion
        app.state.mqtt_sub = mqtt_sub

        try:
            yield
        finally:
            if mqtt_sub is not None:
                mqtt_sub.stop()
            ingestion.close()
            ts_store.close()
            sqlite_store.close()

    app = FastAPI(
        title="IIoT Predictive Maintenance Backend",
        version="0.1.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(cfg.cors_origins),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/")
    def root() -> dict[str, object]:
        return {
            "service": "IIoT Predictive Maintenance Backend",
            "docs_url": "/docs",
            "health_url": "/api/health",
            "motors_url": "/api/motors",
            "ws_url": "/ws/telemetry",
            "dashboard": "Served on :5173 (run `python plantpulse.py open` or `npm run dev`).",
        }

    @app.get("/api/health")
    def health() -> dict[str, object]:
        mqtt_sub: MqttTelemetrySubscriber | None = app.state.mqtt_sub
        return {
            "status": "ok",
            "timeseries_backend": app.state.ts_store.backend_name,
            "mqtt_enabled": cfg.mqtt_enabled,
            "mqtt_connected": mqtt_sub.connected if mqtt_sub else False,
            "ws_clients": app.state.ws_manager.client_count,
            "ingested_messages": app.state.ingestion.ingested_count,
        }

    @app.get("/api/motors", response_model=list[MotorStateSnapshot])
    def list_motors() -> list[MotorStateSnapshot]:
        return app.state.ingestion.list_motors()

    @app.get("/api/motors/{line_id}/{motor_id}/latest", response_model=MotorStateSnapshot)
    def get_motor_latest(line_id: str, motor_id: str) -> MotorStateSnapshot:
        motor = app.state.ingestion.get_motor(line_id, motor_id)
        if motor is None:
            raise HTTPException(status_code=404, detail=f"Unknown motor {line_id}/{motor_id}")
        return motor

    @app.get("/api/ml/status")
    def ml_status() -> dict[str, object]:
        detector: AnomalyDetector = app.state.detector
        alert_engine: AntiFlappingAlertEngine = app.state.alert_engine
        return {
            "model": "IsolationForest",
            "is_fitted": detector.is_fitted,
            "training_samples": detector.training_samples,
            "window_frames": detector.extractor.window_frames,
            "warning_threshold": detector.warning_threshold,
            "critical_threshold": detector.critical_threshold,
            "consecutive_windows_required": alert_engine.consecutive_windows,
        }

    @app.get("/api/motors/{line_id}/{motor_id}/spectrum")
    def get_motor_spectrum(line_id: str, motor_id: str) -> dict[str, object]:
        motor = app.state.ingestion.get_motor(line_id, motor_id)
        if motor is None:
            raise HTTPException(status_code=404, detail=f"Unknown motor {line_id}/{motor_id}")
        return {
            "node_id": motor.node_id,
            "freqs_hz": motor.spectrum_hz,
            "magnitudes": motor.spectrum_mag,
            "features": motor.features,
            "health_score": motor.health_score,
            "status": motor.status.value,
        }

    @app.get(
        "/api/motors/{line_id}/{motor_id}/history",
        response_model=list[TelemetryHistoryPoint],
    )
    def get_motor_history(
        line_id: str,
        motor_id: str,
        minutes: int = Query(default=15, ge=1, le=1440),
        limit: int = Query(default=300, ge=1, le=2000),
    ) -> list[TelemetryHistoryPoint]:
        motor = app.state.ingestion.get_motor(line_id, motor_id)
        if motor is None:
            raise HTTPException(status_code=404, detail=f"Unknown motor {line_id}/{motor_id}")
        return app.state.ts_store.query_history(
            line_id=line_id,
            motor_id=motor_id,
            minutes=minutes,
            limit=limit,
        )

    @app.post("/api/telemetry/ingest")
    async def ingest_telemetry_http(payload: TelemetryIn) -> dict[str, object]:
        event = await app.state.ingestion.ingest(payload)
        return {
            "accepted": True,
            "node_id": payload.node_id,
            "health_score": event.health_score,
            "status": event.status.value,
        }

    @app.get("/api/alerts", response_model=list[AlertRecord])
    def list_alerts(
        limit: int = Query(default=100, ge=1, le=500),
        unacknowledged_only: bool = Query(default=False),
    ) -> list[AlertRecord]:
        return app.state.sqlite_store.list_alerts(
            limit=limit,
            unacknowledged_only=unacknowledged_only,
        )

    @app.post("/api/alerts/{alert_id}/acknowledge", response_model=AlertRecord)
    def acknowledge_alert(alert_id: int) -> AlertRecord:
        alert = app.state.sqlite_store.acknowledge_alert(alert_id)
        if alert is None:
            raise HTTPException(status_code=404, detail=f"Alert {alert_id} not found")
        return alert

    async def _proxy_to_simulator(path: str, body: dict[str, object]) -> dict[str, object]:
        """Forward a control call; surface simulator 4xx errors instead of masking them as 502."""
        try:
            async with httpx.AsyncClient(base_url=cfg.simulator_api_url, timeout=5.0) as client:
                resp = await client.post(path, json=body)
        except httpx.HTTPError as exc:
            raise HTTPException(
                status_code=502,
                detail=f"Simulator control API unavailable at {cfg.simulator_api_url}: {exc!r}",
            ) from exc

        if 400 <= resp.status_code < 500:
            try:
                err_body = resp.json()
                detail = err_body.get("detail", resp.text) if isinstance(err_body, dict) else resp.text
            except ValueError:
                detail = resp.text
            raise HTTPException(status_code=resp.status_code, detail=detail)
        if resp.status_code >= 500:
            raise HTTPException(
                status_code=502,
                detail=f"Simulator control API error ({resp.status_code})",
            )
        return resp.json()

    @app.post("/api/simulator/faults/inject")
    async def proxy_inject_fault(request: FaultInjectProxyRequest) -> dict[str, object]:
        return await _proxy_to_simulator("/faults/inject", request.model_dump())

    @app.post("/api/simulator/faults/clear")
    async def proxy_clear_faults(request: FaultClearProxyRequest) -> dict[str, object]:
        return await _proxy_to_simulator("/faults/clear", request.model_dump())

    @app.websocket("/ws/telemetry")
    async def websocket_telemetry(
        websocket: WebSocket,
        node_id: str | None = Query(default=None),
    ) -> None:
        ws_manager: WebSocketManager = app.state.ws_manager
        client = await ws_manager.connect(websocket, node_filter=node_id)
        try:
            # Keep connection alive; accept optional client pings/commands.
            while True:
                await websocket.receive_text()
        except WebSocketDisconnect:
            await ws_manager.disconnect(client)
        except Exception:
            await ws_manager.disconnect(client)

    return app


app = create_app()
