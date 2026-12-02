"""Virtual motor node state machine and 500ms telemetry generation."""

from __future__ import annotations

import asyncio
import logging
import threading
from collections.abc import Callable
from datetime import datetime, timezone

from simulator.config import MotorBaseline
from simulator.models import ActiveFault, FaultType, NodeStatus, TelemetryPayload
from simulator.signal_generator import SignalGenerator

logger = logging.getLogger(__name__)


class MotorNode:
    """Represents one virtual motor node on a factory conveyor line."""

    def __init__(
        self,
        baseline: MotorBaseline,
        sample_rate_hz: int = 512,
        waveform_samples: int = 256,
        seed: int | None = None,
    ) -> None:
        self.baseline = baseline
        self.sample_rate_hz = sample_rate_hz
        self.generator = SignalGenerator(
            baseline=baseline,
            sample_rate_hz=sample_rate_hz,
            waveform_samples=waveform_samples,
            seed=seed,
        )
        self._lock = threading.Lock()
        self._active_fault = ActiveFault()
        self._latest_summary: dict[str, float | str] | None = None
        self._messages_published = 0

    def inject_fault(
        self,
        fault_type: FaultType,
        severity: float = 0.8,
        duration_s: float | None = None,
    ) -> ActiveFault:
        """Activate a simulated fault (or reset to healthy)."""
        with self._lock:
            if fault_type == FaultType.HEALTHY:
                self._active_fault = ActiveFault()
            else:
                self._active_fault = ActiveFault(
                    fault_type=fault_type,
                    severity=severity,
                    started_at=datetime.now(timezone.utc),
                    duration_s=duration_s,
                )
            return self._active_fault.model_copy()

    def clear_fault(self) -> ActiveFault:
        """Restore this motor node to healthy operation."""
        return self.inject_fault(FaultType.HEALTHY)

    def tick(self) -> TelemetryPayload:
        """Advance physics by one 500ms step and return a TelemetryPayload."""
        now = datetime.now(timezone.utc)
        with self._lock:
            fault = self._active_fault
            elapsed_s = 0.0
            if fault.fault_type != FaultType.HEALTHY and fault.started_at is not None:
                elapsed_s = max(0.0, (now - fault.started_at).total_seconds())
                if fault.duration_s is not None and elapsed_s >= fault.duration_s:
                    self._active_fault = ActiveFault()
                    fault = self._active_fault
                    elapsed_s = 0.0

            frame = self.generator.generate_frame(fault, fault_elapsed_s=elapsed_s)
            self._messages_published += 1
            self._latest_summary = {
                "timestamp": now.isoformat(),
                "rpm": frame.rpm,
                "temperature_c": frame.temperature_c,
                "current_a": frame.current_a,
                "vibration_rms": frame.vibration_rms,
                "vibration_peak": frame.vibration_peak,
            }

        return TelemetryPayload(
            timestamp=now,
            line_id=self.baseline.line_id,
            motor_id=self.baseline.motor_id,
            node_id=self.baseline.node_id,
            rpm=frame.rpm,
            temperature_c=frame.temperature_c,
            current_a=frame.current_a,
            vibration_rms=frame.vibration_rms,
            vibration_peak=frame.vibration_peak,
            sample_rate_hz=self.sample_rate_hz,
            vibration_waveform=frame.vibration_waveform,
        )

    def status(self) -> NodeStatus:
        """Return a thread-safe snapshot of this motor's current status."""
        with self._lock:
            return NodeStatus(
                line_id=self.baseline.line_id,
                motor_id=self.baseline.motor_id,
                node_id=self.baseline.node_id,
                line_name=self.baseline.line_name,
                mqtt_topic=self.baseline.mqtt_topic,
                active_fault=self._active_fault.model_copy(),
                latest_telemetry=dict(self._latest_summary)
                if self._latest_summary is not None
                else None,
                messages_published=self._messages_published,
            )

    async def run_loop(
        self,
        interval_s: float,
        on_telemetry: Callable[[str, TelemetryPayload], None],
        stop_event: asyncio.Event,
        initial_delay_s: float = 0.0,
    ) -> None:
        """Run an independent 500ms publish loop for this virtual node.

        Interview note:
        - Each node schedules against a monotonic deadline (`next_tick += interval_s`)
          rather than `sleep(interval_s)`, preventing clock drift over long runs.
        - Staggering `initial_delay_s` across the 12 nodes smooths CPU and MQTT
          socket bursts instead of all 12 firing on the exact same millisecond.
        """
        if initial_delay_s > 0:
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=initial_delay_s)
                return
            except asyncio.TimeoutError:
                pass

        loop = asyncio.get_running_loop()
        next_tick = loop.time()

        while not stop_event.is_set():
            payload = self.tick()
            try:
                on_telemetry(self.baseline.mqtt_topic, payload)
            except Exception:
                logger.exception("Failed publishing telemetry for %s", self.baseline.node_id)

            next_tick += interval_s
            delay = max(0.0, next_tick - loop.time())
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=delay)
                break
            except asyncio.TimeoutError:
                continue
