"""Unit and integration tests for Phase 2 ingestion, history API, and WebSocket stream."""

from __future__ import annotations

import asyncio
import json
import unittest
from datetime import datetime, timezone
from types import SimpleNamespace

from fastapi.testclient import TestClient

from backend.config import BackendSettings
from backend.main import create_app
from backend.models import AlertSeverity, TelemetryIn
from backend.mqtt_subscriber import MqttTelemetrySubscriber


def _sample_payload(line_id: str = "line-1", motor_id: str = "motor-2", rpm: float = 1480.0) -> dict[str, object]:
    return {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "line_id": line_id,
        "motor_id": motor_id,
        "node_id": f"{line_id}/{motor_id}",
        "rpm": rpm,
        "temperature_c": 42.8,
        "current_a": 11.45,
        "vibration_rms": 0.56,
        "vibration_peak": 1.12,
        "sample_rate_hz": 512,
        "vibration_waveform": [0.1, -0.2, 0.3, -0.1],
    }


class TestPhase2Ingestion(unittest.TestCase):
    def _make_client(self) -> TestClient:
        cfg = BackendSettings(
            mqtt_enabled=False,
            influx_enabled=False,
            sqlite_path=":memory:",
            ml_model_path=None,
        )
        return TestClient(create_app(cfg))

    def test_health_and_initial_12_motors(self) -> None:
        with self._make_client() as client:
            health = client.get("/api/health")
            self.assertEqual(health.status_code, 200)
            body = health.json()
            self.assertEqual(body["status"], "ok")
            self.assertEqual(body["timeseries_backend"], "sqlite-fallback")

            motors = client.get("/api/motors")
            self.assertEqual(motors.status_code, 200)
            self.assertEqual(len(motors.json()), 12)

    def test_ingest_persists_history_and_updates_latest(self) -> None:
        with self._make_client() as client:
            for idx in range(3):
                resp = client.post(
                    "/api/telemetry/ingest",
                    json=_sample_payload(rpm=1480.0 + idx),
                )
                self.assertEqual(resp.status_code, 200)
                self.assertTrue(resp.json()["accepted"])

            latest = client.get("/api/motors/line-1/motor-2/latest")
            self.assertEqual(latest.status_code, 200)
            self.assertEqual(latest.json()["rpm"], 1482.0)
            self.assertEqual(latest.json()["vibration_waveform"], [0.1, -0.2, 0.3, -0.1])

            hist = client.get("/api/motors/line-1/motor-2/history?minutes=15&limit=10")
            self.assertEqual(hist.status_code, 200)
            points = hist.json()
            self.assertEqual(len(points), 3)
            self.assertEqual([p["rpm"] for p in points], [1480.0, 1481.0, 1482.0])

    def test_websocket_streams_live_telemetry_with_optional_filter(self) -> None:
        with self._make_client() as client:
            with client.websocket_connect("/ws/telemetry?node_id=line-1/motor-2") as ws:
                # Non-matching motor should be filtered out.
                client.post("/api/telemetry/ingest", json=_sample_payload(line_id="line-2", motor_id="motor-1"))
                # Matching motor should be delivered immediately.
                client.post("/api/telemetry/ingest", json=_sample_payload(line_id="line-1", motor_id="motor-2", rpm=1499.5))

                msg = json.loads(ws.receive_text())
                self.assertEqual(msg["event"], "telemetry")
                self.assertEqual(msg["telemetry"]["node_id"], "line-1/motor-2")
                self.assertEqual(msg["telemetry"]["rpm"], 1499.5)

    def test_alerts_create_list_and_acknowledge(self) -> None:
        with self._make_client() as client:
            store = client.app.state.sqlite_store
            created = store.create_alert(
                line_id="line-3",
                motor_id="motor-4",
                severity=AlertSeverity.CRITICAL,
                health_score=22.5,
                message="Sustained anomaly detected",
            )
            self.assertFalse(created.acknowledged)

            alerts = client.get("/api/alerts?unacknowledged_only=true").json()
            self.assertEqual(len(alerts), 1)
            self.assertEqual(alerts[0]["id"], created.id)

            ack = client.post(f"/api/alerts/{created.id}/acknowledge")
            self.assertEqual(ack.status_code, 200)
            self.assertTrue(ack.json()["acknowledged"])

            remaining = client.get("/api/alerts?unacknowledged_only=true").json()
            self.assertEqual(len(remaining), 0)

    def test_mqtt_subscriber_parses_valid_message(self) -> None:
        received: list[TelemetryIn] = []

        async def _capture(item: TelemetryIn) -> None:
            received.append(item)

        async def _run() -> None:
            loop = asyncio.get_running_loop()
            sub = MqttTelemetrySubscriber(
                host="localhost",
                port=1883,
                topic="factory/+/+/telemetry",
                qos=0,
                loop=loop,
                on_telemetry=_capture,
            )
            fake_msg = SimpleNamespace(
                topic="factory/line-1/motor-2/telemetry",
                payload=json.dumps(_sample_payload()).encode("utf-8"),
            )
            sub._on_message(None, None, fake_msg)  # type: ignore[arg-type]
            await asyncio.sleep(0.05)

        asyncio.run(_run())
        self.assertEqual(len(received), 1)
        self.assertEqual(received[0].node_id, "line-1/motor-2")


if __name__ == "__main__":
    unittest.main()
