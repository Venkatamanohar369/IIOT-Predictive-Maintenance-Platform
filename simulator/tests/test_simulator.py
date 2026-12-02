"""Unit and runtime verification tests for the Phase 1 12-node factory simulator."""

from __future__ import annotations

import asyncio
import unittest
from collections import defaultdict

import numpy as np
from fastapi.testclient import TestClient

from simulator.api import create_control_app
from simulator.config import SimulatorSettings, build_factory_topology
from simulator.factory import FactorySimulator
from simulator.models import ActiveFault, FaultType, TelemetryPayload
from simulator.signal_generator import SignalGenerator


class _RecordingPublisher:
    """In-memory publisher for testing 12-node async scheduling without a broker."""

    def __init__(self) -> None:
        self.messages: list[tuple[str, TelemetryPayload]] = []
        self._active = False

    @property
    def connected(self) -> bool:
        return self._active

    def start(self) -> None:
        self._active = True

    def stop(self) -> None:
        self._active = False

    def publish(self, topic: str, payload: TelemetryPayload) -> None:
        self.messages.append((topic, payload))


def _fft_band_power(waveform: list[float], sample_rate_hz: int, low_hz: float, high_hz: float) -> float:
    arr = np.asarray(waveform, dtype=np.float64)
    arr = arr - np.mean(arr)
    freqs = np.fft.rfftfreq(len(arr), d=1.0 / sample_rate_hz)
    mag = np.abs(np.fft.rfft(arr)) * (2.0 / len(arr))
    mask = (freqs >= low_hz) & (freqs <= high_hz)
    return float(np.sum(mag[mask] ** 2))


def _kurtosis(waveform: list[float]) -> float:
    arr = np.asarray(waveform, dtype=np.float64)
    centered = arr - np.mean(arr)
    var = np.mean(centered ** 2)
    if var <= 1e-12:
        return 0.0
    return float(np.mean(centered ** 4) / (var ** 2))


class TestPhase1Simulator(unittest.TestCase):
    def test_factory_topology_has_12_unique_nodes(self) -> None:
        baselines = build_factory_topology()
        self.assertEqual(len(baselines), 12)
        topics = {b.mqtt_topic for b in baselines}
        self.assertEqual(len(topics), 12)
        for b in baselines:
            self.assertRegex(b.mqtt_topic, r"^factory/line-[1-3]/motor-[1-4]/telemetry$")

    def test_healthy_baseline_fft_peak_at_1x_rpm(self) -> None:
        baseline = build_factory_topology()[0]
        gen = SignalGenerator(baseline=baseline, seed=42)
        frame = gen.generate_frame(ActiveFault())

        self.assertEqual(len(frame.vibration_waveform), 256)
        f1_hz = baseline.nominal_rpm / 60.0
        p_1x = _fft_band_power(frame.vibration_waveform, 512, f1_hz - 4.0, f1_hz + 4.0)
        p_hf = _fft_band_power(frame.vibration_waveform, 512, 130.0, 230.0)
        self.assertGreater(p_1x, p_hf * 3.0)

    def test_bearing_wear_raises_high_freq_energy_and_kurtosis(self) -> None:
        baseline = build_factory_topology()[0]
        gen = SignalGenerator(baseline=baseline, seed=7)
        healthy_frames = [gen.generate_frame(ActiveFault()) for _ in range(5)]
        healthy_hf = np.mean([_fft_band_power(f.vibration_waveform, 512, 130.0, 230.0) for f in healthy_frames])

        fault = ActiveFault(fault_type=FaultType.BEARING_WEAR, severity=0.9)
        worn_frames = [gen.generate_frame(fault, fault_elapsed_s=12.0) for _ in range(5)]
        worn_hf = np.mean([_fft_band_power(f.vibration_waveform, 512, 130.0, 230.0) for f in worn_frames])
        worn_kurt = np.mean([_kurtosis(f.vibration_waveform) for f in worn_frames])

        self.assertGreater(worn_hf, healthy_hf * 5.0)
        self.assertGreater(worn_kurt, 4.0)

    def test_misalignment_surges_2x_rpm_harmonic(self) -> None:
        baseline = build_factory_topology()[4]  # line-2/motor-1
        gen = SignalGenerator(baseline=baseline, seed=11)
        f1 = baseline.nominal_rpm / 60.0
        f2 = 2.0 * f1

        healthy = gen.generate_frame(ActiveFault())
        h_2x = _fft_band_power(healthy.vibration_waveform, 512, f2 - 4.0, f2 + 4.0)

        fault = ActiveFault(fault_type=FaultType.MISALIGNMENT, severity=0.9)
        misaligned = gen.generate_frame(fault, fault_elapsed_s=5.0)
        m_1x = _fft_band_power(misaligned.vibration_waveform, 512, f1 - 4.0, f1 + 4.0)
        m_2x = _fft_band_power(misaligned.vibration_waveform, 512, f2 - 4.0, f2 + 4.0)

        self.assertGreater(m_2x, h_2x * 10.0)
        self.assertGreater(m_2x, m_1x)

    def test_overheating_drifts_temperature_upward(self) -> None:
        baseline = build_factory_topology()[0]
        gen = SignalGenerator(baseline=baseline, seed=19)
        start_temp = gen.state.temperature_c
        fault = ActiveFault(fault_type=FaultType.OVERHEATING, severity=0.9)
        for step in range(30):
            frame = gen.generate_frame(fault, fault_elapsed_s=step * 0.5)
        self.assertGreater(frame.temperature_c, start_temp + 25.0)

    def test_sudden_failure_causes_immediate_spike_and_rpm_drop(self) -> None:
        baseline = build_factory_topology()[0]
        gen = SignalGenerator(baseline=baseline, seed=23)
        healthy = gen.generate_frame(ActiveFault())
        fault = ActiveFault(fault_type=FaultType.SUDDEN_FAILURE, severity=0.9)
        # Run a couple ticks for first-order current/RPM lag to reflect failure.
        for _ in range(4):
            failed = gen.generate_frame(fault, fault_elapsed_s=1.0)

        self.assertGreater(failed.vibration_rms, healthy.vibration_rms * 3.0)
        self.assertGreater(failed.current_a, healthy.current_a * 1.35)
        self.assertLess(failed.rpm, healthy.rpm * 0.85)

    def test_control_api_inject_and_clear_faults(self) -> None:
        settings = SimulatorSettings(random_seed=100)
        sim = FactorySimulator(settings=settings, publisher=_RecordingPublisher())
        client = TestClient(create_control_app(sim))

        health = client.get("/health")
        self.assertEqual(health.status_code, 200)
        self.assertEqual(health.json()["node_count"], 12)

        inj = client.post(
            "/faults/inject",
            json={
                "line_id": "line-2",
                "motor_id": "motor-3",
                "fault_type": "misalignment",
                "severity": 0.85,
            },
        )
        self.assertEqual(inj.status_code, 200)
        self.assertEqual(inj.json()["fault_type"], "misalignment")

        nodes = client.get("/nodes").json()
        target = next(n for n in nodes if n["node_id"] == "line-2/motor-3")
        self.assertEqual(target["active_fault"]["fault_type"], "misalignment")

        clr = client.post("/faults/clear", json={"clear_all": True})
        self.assertEqual(clr.status_code, 200)
        self.assertEqual(clr.json()["cleared_count"], 1)

    def test_12_nodes_publish_at_500ms_cadence_in_one_process(self) -> None:
        settings = SimulatorSettings(publish_interval_s=0.1, random_seed=1)
        pub = _RecordingPublisher()
        sim = FactorySimulator(settings=settings, publisher=pub)

        async def _run_briefly() -> None:
            stop = asyncio.Event()
            runner = asyncio.create_task(sim.run(stop))
            await asyncio.sleep(0.35)
            stop.set()
            await runner

        asyncio.run(_run_briefly())

        per_node: dict[str, int] = defaultdict(int)
        for topic, payload in pub.messages:
            per_node[payload.node_id] += 1
            self.assertEqual(topic, f"factory/{payload.line_id}/{payload.motor_id}/telemetry")

        self.assertEqual(len(per_node), 12)
        for node_id, count in per_node.items():
            self.assertGreaterEqual(count, 2, f"{node_id} published only {count} frames")


if __name__ == "__main__":
    unittest.main()
