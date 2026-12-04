"""Core ingestion service coordinating ML scoring, storage, and live streaming."""

from __future__ import annotations

import asyncio
import logging
import threading
from concurrent.futures import ThreadPoolExecutor

from backend.influx_store import TelemetryTimeSeriesStore
from backend.ml.alert_engine import AntiFlappingAlertEngine
from backend.ml.detector import AnomalyDetector
from backend.models import (
    LiveStreamEvent,
    MotorStateSnapshot,
    TelemetryIn,
)
from backend.sqlite_store import SqliteStore
from backend.ws_manager import WebSocketManager

logger = logging.getLogger(__name__)


def _default_factory_snapshots() -> dict[str, MotorStateSnapshot]:
    """Pre-populate the 12 known factory motors so `/api/motors` is structured at boot."""
    snapshots: dict[str, MotorStateSnapshot] = {}
    for line_num in range(1, 4):
        line_id = f"line-{line_num}"
        for motor_num in range(1, 5):
            motor_id = f"motor-{motor_num}"
            node_id = f"{line_id}/{motor_id}"
            snapshots[node_id] = MotorStateSnapshot(
                line_id=line_id,
                motor_id=motor_id,
                node_id=node_id,
            )
    return snapshots


class IngestionService:
    """Processes incoming telemetry frames through ML anomaly detection and storage."""

    def __init__(
        self,
        ts_store: TelemetryTimeSeriesStore,
        sqlite_store: SqliteStore,
        ws_manager: WebSocketManager,
        detector: AnomalyDetector,
        alert_engine: AntiFlappingAlertEngine,
    ) -> None:
        self.ts_store = ts_store
        self.sqlite_store = sqlite_store
        self.ws_manager = ws_manager
        self.detector = detector
        self.alert_engine = alert_engine
        self._motors: dict[str, MotorStateSnapshot] = _default_factory_snapshots()
        self._motors_lock = threading.Lock()
        self.ingested_count: int = 0
        # FFT + Isolation Forest + SQLite/Influx writes are blocking. A *single* worker
        # keeps them off the asyncio loop (so WebSockets/REST stay responsive) while
        # preserving frame order and avoiding races on per-motor sliding windows.
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="ingest")

    def close(self) -> None:
        self._executor.shutdown(wait=True, cancel_futures=True)

    async def ingest(self, payload: TelemetryIn) -> LiveStreamEvent:
        """Run sliding-window FFT + Isolation Forest scoring, persist, and stream."""
        loop = asyncio.get_running_loop()
        event = await loop.run_in_executor(self._executor, self._process, payload)
        await self.ws_manager.broadcast(event)
        return event

    def _process(self, payload: TelemetryIn) -> LiveStreamEvent:
        detection = self.detector.score_frame(payload)
        active_alert_id, new_alert = self.alert_engine.process(
            line_id=payload.line_id,
            motor_id=payload.motor_id,
            result=detection,
        )

        self.ts_store.write_point(payload, health_score=detection.health_score)

        snapshot = MotorStateSnapshot(
            line_id=payload.line_id,
            motor_id=payload.motor_id,
            node_id=payload.node_id,
            last_seen=payload.timestamp,
            rpm=payload.rpm,
            temperature_c=payload.temperature_c,
            current_a=payload.current_a,
            vibration_rms=payload.vibration_rms,
            vibration_peak=payload.vibration_peak,
            sample_rate_hz=payload.sample_rate_hz,
            vibration_waveform=payload.vibration_waveform,
            health_score=detection.health_score,
            status=detection.status,
            active_alert_id=active_alert_id,
            features=detection.features.feature_map,
            spectrum_hz=detection.features.spectrum_hz,
            spectrum_mag=detection.features.spectrum_mag,
        )
        with self._motors_lock:
            self._motors[payload.node_id] = snapshot
            self.ingested_count += 1

        event = LiveStreamEvent(
            event="telemetry",
            telemetry=payload,
            health_score=detection.health_score,
            status=detection.status,
            features=detection.features.feature_map,
            spectrum_hz=detection.features.spectrum_hz,
            spectrum_mag=detection.features.spectrum_mag,
            new_alert=new_alert,
        )
        return event

    def list_motors(self) -> list[MotorStateSnapshot]:
        with self._motors_lock:
            return [self._motors[key] for key in sorted(self._motors)]

    def get_motor(self, line_id: str, motor_id: str) -> MotorStateSnapshot | None:
        with self._motors_lock:
            return self._motors.get(f"{line_id}/{motor_id}")
