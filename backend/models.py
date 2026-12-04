"""Pydantic schemas for telemetry ingestion, history queries, alerts, and WebSocket events."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

MAX_WAVEFORM_SAMPLES = 4096


class MotorHealthStatus(str, Enum):
    """Operational health classification derived from anomaly score."""

    HEALTHY = "healthy"
    WARNING = "warning"
    CRITICAL = "critical"


class AlertSeverity(str, Enum):
    """Alert severity levels stored in SQLite and surfaced on the dashboard."""

    WARNING = "warning"
    CRITICAL = "critical"


class TelemetryIn(BaseModel):
    """Incoming telemetry JSON matching the Phase 1 simulator schema."""

    timestamp: datetime
    line_id: str
    motor_id: str
    node_id: str
    rpm: float
    temperature_c: float
    current_a: float
    vibration_rms: float
    vibration_peak: float
    sample_rate_hz: int = Field(default=512, gt=0, le=100_000)
    vibration_waveform: list[float] = Field(
        default_factory=list, max_length=MAX_WAVEFORM_SAMPLES
    )

    @field_validator("timestamp")
    @classmethod
    def _assume_utc_when_naive(cls, value: datetime) -> datetime:
        # Naive timestamps would otherwise be interpreted as *local* time by
        # `astimezone()` and shift history queries / Influx points.
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value

    @model_validator(mode="after")
    def _node_id_matches_line_and_motor(self) -> "TelemetryIn":
        expected = f"{self.line_id}/{self.motor_id}"
        if self.node_id != expected:
            raise ValueError(f"node_id {self.node_id!r} must equal {expected!r}")
        return self


class TelemetryHistoryPoint(BaseModel):
    """Time-series point returned by the history REST endpoint."""

    timestamp: datetime
    line_id: str
    motor_id: str
    node_id: str
    rpm: float
    temperature_c: float
    current_a: float
    vibration_rms: float
    vibration_peak: float
    health_score: float = 100.0


class MotorStateSnapshot(BaseModel):
    """Latest motor telemetry and health state served by `/api/motors`."""

    line_id: str
    motor_id: str
    node_id: str
    last_seen: datetime | None = None
    rpm: float | None = None
    temperature_c: float | None = None
    current_a: float | None = None
    vibration_rms: float | None = None
    vibration_peak: float | None = None
    sample_rate_hz: int = 512
    vibration_waveform: list[float] = Field(default_factory=list)
    health_score: float = 100.0
    status: MotorHealthStatus = MotorHealthStatus.HEALTHY
    active_alert_id: int | None = None
    features: dict[str, float] = Field(default_factory=dict)
    spectrum_hz: list[float] = Field(default_factory=list)
    spectrum_mag: list[float] = Field(default_factory=list)


class AlertRecord(BaseModel):
    """Persisted alert record stored in SQLite."""

    id: int
    node_id: str
    line_id: str
    motor_id: str
    severity: AlertSeverity
    health_score: float
    message: str
    created_at: datetime
    acknowledged: bool = False
    acknowledged_at: datetime | None = None


class FaultInjectProxyRequest(BaseModel):
    """Request forwarded to the simulator control API."""

    line_id: str
    motor_id: str
    fault_type: Literal["bearing_wear", "overheating", "misalignment", "sudden_failure"]
    severity: float = Field(default=0.8, ge=0.1, le=1.0)
    duration_s: float | None = Field(default=None, gt=0)


class FaultClearProxyRequest(BaseModel):
    """Request forwarded to clear faults in the simulator."""

    line_id: str | None = None
    motor_id: str | None = None
    clear_all: bool = False


class LiveStreamEvent(BaseModel):
    """Envelope sent over WebSocket `/ws/telemetry` on every ingested frame."""

    event: str = "telemetry"
    telemetry: TelemetryIn
    health_score: float = 100.0
    status: MotorHealthStatus = MotorHealthStatus.HEALTHY
    features: dict[str, Any] = Field(default_factory=dict)
    spectrum_hz: list[float] = Field(default_factory=list)
    spectrum_mag: list[float] = Field(default_factory=list)
    new_alert: AlertRecord | None = None
