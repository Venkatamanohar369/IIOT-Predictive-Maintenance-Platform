"""Typed domain models and API schemas for telemetry and fault injection."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class FaultType(str, Enum):
    """Supported simulated mechanical and electrical motor fault modes."""

    HEALTHY = "healthy"
    BEARING_WEAR = "bearing_wear"
    OVERHEATING = "overheating"
    MISALIGNMENT = "misalignment"
    SUDDEN_FAILURE = "sudden_failure"


class ActiveFault(BaseModel):
    """Currently injected fault state on a virtual motor."""

    fault_type: FaultType = FaultType.HEALTHY
    severity: float = Field(default=0.8, ge=0.1, le=1.0)
    started_at: datetime | None = None
    duration_s: float | None = Field(
        default=None,
        gt=0,
        description="Optional auto-clear duration in seconds; None means persistent.",
    )


class TelemetryPayload(BaseModel):
    """JSON payload published every 500ms to `factory/{line}/{motor}/telemetry`.

    Interview note:
    - Intentionally excludes ground-truth fault labels so downstream ML models
      cannot leak labels. Ground-truth fault state is exposed only on the
      simulator's control API for evaluation and demo UI overlays.
    """

    timestamp: datetime
    line_id: str
    motor_id: str
    node_id: str
    rpm: float
    temperature_c: float
    current_a: float
    vibration_rms: float
    vibration_peak: float
    sample_rate_hz: int
    vibration_waveform: list[float]

    def to_mqtt_dict(self) -> dict[str, Any]:
        return self.model_dump(mode="json")


class FaultInjectRequest(BaseModel):
    """REST payload to inject a fault on a specific virtual motor."""

    line_id: str = Field(..., examples=["line-1"])
    motor_id: str = Field(..., examples=["motor-2"])
    fault_type: FaultType = Field(..., examples=[FaultType.BEARING_WEAR])
    severity: float = Field(default=0.8, ge=0.1, le=1.0)
    duration_s: float | None = Field(default=None, gt=0)


class FaultClearRequest(BaseModel):
    """REST payload to clear faults on one motor or the entire factory."""

    line_id: str | None = None
    motor_id: str | None = None
    clear_all: bool = False


class NodeStatus(BaseModel):
    """Snapshot of a virtual motor node exposed by the simulator control API."""

    line_id: str
    motor_id: str
    node_id: str
    line_name: str
    mqtt_topic: str
    active_fault: ActiveFault
    latest_telemetry: dict[str, float | str] | None = None
    messages_published: int = 0
