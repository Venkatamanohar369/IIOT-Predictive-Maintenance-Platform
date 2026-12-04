"""Regression tests for validation, proxy error mapping, and model-load resilience."""

from __future__ import annotations

import unittest
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi.testclient import TestClient

from backend.config import BackendSettings
from backend.main import create_app
from backend.ml.detector import AnomalyDetector
from backend.models import TelemetryIn


def _payload(**overrides: object) -> dict[str, object]:
    body: dict[str, object] = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "line_id": "line-1",
        "motor_id": "motor-1",
        "node_id": "line-1/motor-1",
        "rpm": 1480.0,
        "temperature_c": 42.0,
        "current_a": 11.5,
        "vibration_rms": 0.55,
        "vibration_peak": 1.1,
        "sample_rate_hz": 512,
        "vibration_waveform": [0.1, -0.1, 0.2, -0.2],
    }
    body.update(overrides)
    return body


def _client() -> TestClient:
    cfg = BackendSettings(
        mqtt_enabled=False, influx_enabled=False, sqlite_path=":memory:", ml_model_path=None
    )
    return TestClient(create_app(cfg))


class TestTelemetryValidation(unittest.TestCase):
    def test_naive_timestamp_is_treated_as_utc(self) -> None:
        model = TelemetryIn.model_validate(_payload(timestamp="2026-01-01T12:00:00"))
        self.assertEqual(model.timestamp.tzinfo, timezone.utc)

    def test_node_id_must_match_line_and_motor(self) -> None:
        with _client() as client:
            resp = client.post("/api/telemetry/ingest", json=_payload(node_id="line-2/motor-9"))
            self.assertEqual(resp.status_code, 422)

    def test_oversized_waveform_rejected(self) -> None:
        with _client() as client:
            resp = client.post(
                "/api/telemetry/ingest", json=_payload(vibration_waveform=[0.0] * 5000)
            )
            self.assertEqual(resp.status_code, 422)


class TestSimulatorProxy(unittest.TestCase):
    def test_unknown_fault_type_is_422_not_502(self) -> None:
        with _client() as client:
            resp = client.post(
                "/api/simulator/faults/inject",
                json={"line_id": "line-1", "motor_id": "motor-1", "fault_type": "gremlins"},
            )
            self.assertEqual(resp.status_code, 422)

    def test_simulator_404_is_forwarded(self) -> None:
        fake_resp = MagicMock(status_code=404, text="nope")
        fake_resp.json.return_value = {"detail": "Unknown motor node: line-9/motor-9"}
        fake_client = MagicMock()
        fake_client.post = AsyncMock(return_value=fake_resp)
        fake_client.__aenter__ = AsyncMock(return_value=fake_client)
        fake_client.__aexit__ = AsyncMock(return_value=False)

        with _client() as client, patch("backend.main.httpx.AsyncClient", return_value=fake_client):
            resp = client.post(
                "/api/simulator/faults/inject",
                json={"line_id": "line-9", "motor_id": "motor-9", "fault_type": "bearing_wear"},
            )
        self.assertEqual(resp.status_code, 404)
        self.assertIn("Unknown motor", resp.json()["detail"])


class TestDetectorModelLoading(unittest.TestCase):
    def test_corrupt_model_file_triggers_retrain_instead_of_crash(self) -> None:
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "model.joblib"
            path.write_bytes(b"not a real joblib file")
            detector = AnomalyDetector(model_path=str(path))
            self.assertTrue(detector.is_fitted)

    def test_window_frames_mismatch_triggers_retrain(self) -> None:
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as tmp:
            path = str(Path(tmp) / "model.joblib")
            AnomalyDetector(window_frames=6, model_path=path)
            retrained = AnomalyDetector(window_frames=4, model_path=path)
            self.assertTrue(retrained.is_fitted)
            self.assertEqual(retrained.extractor.window_frames, 4)


if __name__ == "__main__":
    unittest.main()
