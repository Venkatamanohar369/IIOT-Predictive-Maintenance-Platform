"""Unit and integration tests for Phase 3 ML feature extraction, detector, and anti-flapping."""

from __future__ import annotations

import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

import numpy as np
from fastapi.testclient import TestClient

from backend.config import BackendSettings
from backend.main import create_app
from backend.ml.alert_engine import AntiFlappingAlertEngine
from backend.ml.detector import AnomalyDetector, DetectionResult
from backend.ml.features import (
    ExtractedFeatures,
    SlidingWindowFeatureExtractor,
    compute_fft_spectrum,
    compute_kurtosis,
)
from backend.models import MotorHealthStatus, TelemetryIn
from backend.scripts.seed_data import seed_history
from backend.sqlite_store import SqliteStore
from simulator.config import build_factory_topology
from simulator.models import ActiveFault, FaultType
from simulator.signal_generator import SignalGenerator


def _sim_frame_to_telemetry(
    gen: SignalGenerator,
    fault: ActiveFault,
    ts: datetime,
    elapsed_s: float = 0.0,
) -> TelemetryIn:
    frame = gen.generate_frame(fault, fault_elapsed_s=elapsed_s)
    return TelemetryIn(
        timestamp=ts,
        line_id=gen.baseline.line_id,
        motor_id=gen.baseline.motor_id,
        node_id=gen.baseline.node_id,
        rpm=frame.rpm,
        temperature_c=frame.temperature_c,
        current_a=frame.current_a,
        vibration_rms=frame.vibration_rms,
        vibration_peak=frame.vibration_peak,
        sample_rate_hz=gen.sample_rate_hz,
        vibration_waveform=frame.vibration_waveform,
    )


class TestPhase3MlDetector(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.detector = AnomalyDetector(
            warning_threshold=70.0,
            critical_threshold=40.0,
            window_frames=6,
            model_path=None,
        )

    def test_healthy_motors_across_all_3_lines_score_healthy(self) -> None:
        baselines = build_factory_topology()
        # Test one motor from each of the 3 speed regimes.
        sample_baselines = [baselines[0], baselines[4], baselines[8]]
        now = datetime.now(timezone.utc)

        for b_idx, baseline in enumerate(sample_baselines):
            gen = SignalGenerator(baseline=baseline, seed=100 + b_idx)
            scores: list[float] = []
            for step in range(15):
                t_in = _sim_frame_to_telemetry(
                    gen, ActiveFault(), now + timedelta(milliseconds=500 * step)
                )
                res = self.detector.score_frame(t_in)
                if step >= 5:
                    scores.append(res.health_score)
            self.assertGreater(min(scores), 70.0, f"{baseline.node_id} false-flagged: {scores}")

    def test_all_four_fault_modes_detected_decisively(self) -> None:
        baselines = build_factory_topology()
        now = datetime.now(timezone.utc)

        fault_cases = [
            (FaultType.BEARING_WEAR, 30, 12.0),
            (FaultType.MISALIGNMENT, 12, 6.0),
            (FaultType.OVERHEATING, 36, 18.0),
            (FaultType.SUDDEN_FAILURE, 10, 2.0),
        ]

        for idx, (fault_type, ticks, _) in enumerate(fault_cases):
            # Use a fresh node key per fault test by instantiating a clean extractor state
            detector = AnomalyDetector(model_path=None)
            gen = SignalGenerator(baseline=baselines[idx], seed=200 + idx)
            # Warmup healthy window first
            for step in range(6):
                detector.score_frame(
                    _sim_frame_to_telemetry(
                        gen, ActiveFault(), now + timedelta(milliseconds=500 * step)
                    )
                )
            # Inject fault
            fault = ActiveFault(fault_type=fault_type, severity=0.85)
            fault_scores: list[float] = []
            for step in range(ticks):
                t_in = _sim_frame_to_telemetry(
                    gen,
                    fault,
                    now + timedelta(milliseconds=500 * (6 + step)),
                    elapsed_s=step * 0.5,
                )
                res = detector.score_frame(t_in)
                fault_scores.append(res.health_score)

            self.assertLess(
                min(fault_scores),
                60.0,
                f"Fault {fault_type.value} not detected cleanly: min={min(fault_scores)}",
            )

    def test_fft_extractor_captures_2x_harmonic_on_misalignment(self) -> None:
        baseline = build_factory_topology()[4]  # line-2/motor-1
        gen = SignalGenerator(baseline=baseline, seed=55)
        extractor = SlidingWindowFeatureExtractor(window_frames=4)
        now = datetime.now(timezone.utc)

        for step in range(4):
            healthy_feat = extractor.push_and_extract(
                _sim_frame_to_telemetry(gen, ActiveFault(), now + timedelta(milliseconds=500 * step))
            )

        fault = ActiveFault(fault_type=FaultType.MISALIGNMENT, severity=0.9)
        for step in range(4):
            fault_feat = extractor.push_and_extract(
                _sim_frame_to_telemetry(
                    gen, fault, now + timedelta(milliseconds=500 * (4 + step)), elapsed_s=5.0
                )
            )

        self.assertGreater(
            fault_feat.feature_map["ratio_2x_1x"],
            healthy_feat.feature_map["ratio_2x_1x"] * 2.0,
        )
        self.assertGreater(len(fault_feat.spectrum_hz), 64)

    def test_anti_flapping_requires_n_consecutive_windows_and_hysteresis(self) -> None:
        store = SqliteStore(":memory:")
        try:
            engine = AntiFlappingAlertEngine(
                sqlite_store=store,
                consecutive_windows=4,
                recovery_windows=3,
                warning_threshold=70.0,
                critical_threshold=40.0,
            )
            dummy_feat = ExtractedFeatures(
                node_id="line-1/motor-1",
                vector=None,  # type: ignore[arg-type]
                feature_map={},
                spectrum_hz=[],
                spectrum_mag=[],
            )

            def _res(score: float) -> DetectionResult:
                status = (
                    MotorHealthStatus.CRITICAL
                    if score < 40
                    else MotorHealthStatus.WARNING
                    if score < 70
                    else MotorHealthStatus.HEALTHY
                )
                return DetectionResult(
                    health_score=score,
                    status=status,
                    raw_decision_score=-0.05,
                    top_reasons=["test reason"],
                    features=dummy_feat,
                )

            # 3 transient dips followed by recovery -> 0 alerts (no flapping).
            for s in [55.0, 52.0, 50.0, 88.0]:
                _, new_alert = engine.process("line-1", "motor-1", _res(s))
                self.assertIsNone(new_alert)
            self.assertEqual(len(store.list_alerts()), 0)

            # 4 consecutive dips -> triggers exactly 1 alert on the 4th window.
            alerts_created = []
            for s in [58.0, 56.0, 54.0, 51.0]:
                _, new_alert = engine.process("line-1", "motor-1", _res(s))
                if new_alert is not None:
                    alerts_created.append(new_alert)
            self.assertEqual(len(alerts_created), 1)
            self.assertEqual(alerts_created[0].severity.value, "warning")

            # Brief blip to 71 (inside hysteresis band 70..75) then back to 55 -> no duplicate alert.
            _, a_blip = engine.process("line-1", "motor-1", _res(71.0))
            _, a_back = engine.process("line-1", "motor-1", _res(55.0))
            self.assertIsNone(a_blip)
            self.assertIsNone(a_back)
            self.assertEqual(len(store.list_alerts()), 1)
        finally:
            store.close()

    def test_ml_status_and_spectrum_endpoints_live_scoring(self) -> None:
        cfg = BackendSettings(
            mqtt_enabled=False,
            influx_enabled=False,
            sqlite_path=":memory:",
            ml_model_path=None,
            ml_consecutive_windows=2,
        )
        baseline = build_factory_topology()[1]  # line-1/motor-2
        gen = SignalGenerator(baseline=baseline, seed=77)
        now = datetime.now(timezone.utc)

        with TestClient(create_app(cfg)) as client:
            ml_info = client.get("/api/ml/status")
            self.assertEqual(ml_info.status_code, 200)
            self.assertTrue(ml_info.json()["is_fitted"])

            # Feed 4 sudden_failure frames -> should drop health_score and emit alert.
            fault = ActiveFault(fault_type=FaultType.SUDDEN_FAILURE, severity=0.95)
            for step in range(4):
                frame = _sim_frame_to_telemetry(gen, fault, now + timedelta(milliseconds=500 * step))
                resp = client.post("/api/telemetry/ingest", json=frame.model_dump(mode="json"))
                self.assertEqual(resp.status_code, 200)

            spec = client.get("/api/motors/line-1/motor-2/spectrum")
            self.assertEqual(spec.status_code, 200)
            spec_body = spec.json()
            self.assertLess(spec_body["health_score"], 50.0)
            self.assertGreater(len(spec_body["freqs_hz"]), 32)

            alerts = client.get("/api/alerts").json()
            self.assertGreaterEqual(len(alerts), 1)

    def test_fft_and_kurtosis_math_primitives(self) -> None:
        fs = 512
        n = 256
        t = np.arange(n, dtype=np.float64) / fs
        sine_50hz = 2.0 * np.sin(2.0 * np.pi * 50.0 * t)
        freqs, mags = compute_fft_spectrum(sine_50hz, fs)
        peak_hz = float(freqs[int(np.argmax(mags))])
        self.assertAlmostEqual(peak_hz, 50.0, delta=2.0)
        self.assertAlmostEqual(float(np.max(mags)), 2.0, delta=0.25)

        self.assertEqual(compute_kurtosis(np.zeros(10)), 3.0)
        impulsive = np.zeros(256)
        impulsive[50] = 10.0
        self.assertGreater(compute_kurtosis(impulsive), 20.0)

    def test_seed_script_populates_12_motors_and_alerts(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = os.path.join(tmpdir, "seed_test.db")
            cfg = BackendSettings(
                influx_enabled=False,
                sqlite_path=db_path,
                ml_model_path=None,
            )
            summary = seed_history(minutes=1, step_seconds=10.0, seed=11, settings=cfg)
            self.assertEqual(summary["points_written"], 12 * 6)
            self.assertEqual(summary["alerts_seeded"], 2)

            store = SqliteStore(db_path)
            try:
                hist = store.query_history("line-1", "motor-1", minutes=10, limit=50)
                self.assertEqual(len(hist), 6)
                self.assertEqual(len(store.list_alerts()), 2)
            finally:
                store.close()


if __name__ == "__main__":
    unittest.main()
