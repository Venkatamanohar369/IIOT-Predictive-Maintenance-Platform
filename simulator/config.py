"""Configuration and factory topology for the 12-node IIoT simulator.

Interview note:
- Defining explicit per-line operating baselines (Packaging, Assembly, Palletizing)
  gives each motor realistic nominal RPM, load current, and operating temperature
  instead of 12 identical clones. This forces Phase 3's anomaly detector to learn
  multi-regime or normalized baselines rather than a single hardcoded threshold.
"""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class MotorBaseline:
    """Nominal healthy operating parameters for a single virtual motor."""

    line_id: str
    motor_id: str
    line_name: str
    nominal_rpm: float
    nominal_temp_c: float
    nominal_current_a: float
    base_vibration_mm_s: float

    @property
    def node_id(self) -> str:
        return f"{self.line_id}/{self.motor_id}"

    @property
    def mqtt_topic(self) -> str:
        # Hierarchical MQTT topic: factory/{line}/{motor}/telemetry enables wildcard
        # subscriptions like `factory/+/+/telemetry` or line-scoped `factory/line-1/#`.
        return f"factory/{self.line_id}/{self.motor_id}/telemetry"


@dataclass(frozen=True)
class SimulatorSettings:
    """Runtime settings loaded from environment variables with sensible defaults."""

    mqtt_host: str = os.getenv("MQTT_HOST", "localhost")
    mqtt_port: int = int(os.getenv("MQTT_PORT", "1883"))
    # QoS 0 (at-most-once) is standard for high-frequency 500ms sensor telemetry:
    # if one 500ms frame is dropped on a congested link, the next arrives in 500ms,
    # avoiding TCP-like head-of-line retransmission stalls.
    mqtt_qos: int = int(os.getenv("MQTT_QOS", "0"))
    publish_interval_s: float = float(os.getenv("SIM_PUBLISH_INTERVAL_S", "0.5"))
    sample_rate_hz: int = int(os.getenv("SIM_SAMPLE_RATE_HZ", "512"))
    waveform_samples: int = int(os.getenv("SIM_WAVEFORM_SAMPLES", "256"))
    api_host: str = os.getenv("SIM_API_HOST", "0.0.0.0")
    api_port: int = int(os.getenv("SIM_API_PORT", "8100"))
    random_seed: int | None = (
        int(os.environ["SIM_SEED"]) if os.getenv("SIM_SEED") else None
    )


LINE_PROFILES: dict[str, tuple[str, float, float, float, float]] = {
    # line_id: (human_name, nominal_rpm, nominal_temp_c, nominal_current_a, base_vib_mm_s)
    "line-1": ("Packaging Conveyor", 1480.0, 42.0, 11.5, 0.55),
    "line-2": ("Assembly Line", 1750.0, 46.0, 14.0, 0.62),
    "line-3": ("Heavy Palletizer", 1180.0, 49.0, 18.5, 0.70),
}

MOTORS_PER_LINE: int = 4


def build_factory_topology() -> list[MotorBaseline]:
    """Generate the 3 conveyor lines x 4 motors = 12 virtual motor baselines."""
    baselines: list[MotorBaseline] = []
    for line_idx, (line_id, profile) in enumerate(LINE_PROFILES.items()):
        line_name, base_rpm, base_temp, base_curr, base_vib = profile
        for motor_num in range(1, MOTORS_PER_LINE + 1):
            motor_id = f"motor-{motor_num}"
            # Small deterministic offset per motor so each node has its own fingerprint.
            offset = (motor_num - 2.5) * 0.5 + (line_idx - 1) * 0.2
            baselines.append(
                MotorBaseline(
                    line_id=line_id,
                    motor_id=motor_id,
                    line_name=line_name,
                    nominal_rpm=round(base_rpm + offset * 12.0, 1),
                    nominal_temp_c=round(base_temp + offset * 1.1, 1),
                    nominal_current_a=round(base_curr + offset * 0.4, 2),
                    base_vibration_mm_s=round(base_vib + abs(offset) * 0.03, 3),
                )
            )
    return baselines
