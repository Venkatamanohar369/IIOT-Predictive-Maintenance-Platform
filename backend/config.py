"""Configuration settings for the FastAPI ingestion backend.

Interview note:
- Centralizing settings with environment variables keeps 12-factor parity
  between local Windows execution and Docker Compose multi-container runs.
- InfluxDB 2.x is the primary time-series store; when InfluxDB is unreachable
  or disabled in local dev, the backend automatically falls back to a local
  SQLite time-series table so engineers can run and test without Docker.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field


def _env_bool(name: str, default: str) -> bool:
    return os.getenv(name, default).lower() == "true"


@dataclass(frozen=True)
class BackendSettings:
    """Backend runtime settings loaded from environment variables."""

    api_host: str = field(default_factory=lambda: os.getenv("BACKEND_HOST", "0.0.0.0"))
    api_port: int = field(default_factory=lambda: int(os.getenv("BACKEND_PORT", "8000")))

    mqtt_host: str = field(default_factory=lambda: os.getenv("MQTT_HOST", "localhost"))
    mqtt_port: int = field(default_factory=lambda: int(os.getenv("MQTT_PORT", "1883")))
    mqtt_topic: str = field(default_factory=lambda: os.getenv("MQTT_TOPIC", "factory/+/+/telemetry"))
    mqtt_qos: int = field(default_factory=lambda: int(os.getenv("MQTT_QOS", "0")))
    mqtt_enabled: bool = field(default_factory=lambda: _env_bool("MQTT_ENABLED", "true"))

    influx_url: str = field(default_factory=lambda: os.getenv("INFLUXDB_URL", "http://localhost:8086"))
    influx_token: str = field(default_factory=lambda: os.getenv("INFLUXDB_TOKEN", ""))
    influx_org: str = field(default_factory=lambda: os.getenv("INFLUXDB_ORG", "iiot-factory"))
    influx_bucket: str = field(default_factory=lambda: os.getenv("INFLUXDB_BUCKET", "motor_telemetry"))
    influx_enabled: bool = field(default_factory=lambda: _env_bool("INFLUXDB_ENABLED", "false"))

    sqlite_path: str = field(
        default_factory=lambda: os.getenv("SQLITE_PATH", "backend/data/iiot_platform.db")
    )
    simulator_api_url: str = field(
        default_factory=lambda: os.getenv("SIMULATOR_API_URL", "http://localhost:8100")
    )

    ml_window_frames: int = field(default_factory=lambda: int(os.getenv("ML_WINDOW_FRAMES", "6")))
    ml_warning_threshold: float = field(
        default_factory=lambda: float(os.getenv("ML_WARNING_THRESHOLD", "70.0"))
    )
    ml_critical_threshold: float = field(
        default_factory=lambda: float(os.getenv("ML_CRITICAL_THRESHOLD", "40.0"))
    )
    ml_consecutive_windows: int = field(
        default_factory=lambda: int(os.getenv("ML_CONSECUTIVE_WINDOWS", "4"))
    )
    ml_model_path: str | None = field(
        default_factory=lambda: os.getenv("ML_MODEL_PATH", "backend/data/isolation_forest.joblib") or None
    )

    cors_origins: tuple[str, ...] = field(
        default_factory=lambda: tuple(
            origin.strip()
            for origin in os.getenv(
                "CORS_ORIGINS",
                "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000",
            ).split(",")
            if origin.strip()
        )
    )
