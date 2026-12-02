"""Time-series storage abstraction with InfluxDB 2.x primary + SQLite fallback.

Interview note:
- In InfluxDB 2.x, `line_id`, `motor_id`, and `node_id` are stored as indexed
  **tags** (low cardinality: 12 motors), while `rpm`, `temperature_c`,
  `current_a`, `vibration_rms`, `vibration_peak`, and `health_score` are
  **fields**. Keeping raw 256-float waveforms out of InfluxDB avoids massive
  write amplification while preserving sub-second scalar history for trend plots.
"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Protocol

from backend.models import TelemetryHistoryPoint, TelemetryIn
from backend.sqlite_store import SqliteStore

logger = logging.getLogger(__name__)


class TelemetryTimeSeriesStore(Protocol):
    """Protocol for writing and querying historical motor telemetry."""

    @property
    def backend_name(self) -> str: ...

    def write_point(self, payload: TelemetryIn, health_score: float = 100.0) -> None: ...

    def query_history(
        self,
        line_id: str,
        motor_id: str,
        minutes: int = 15,
        limit: int = 300,
    ) -> list[TelemetryHistoryPoint]: ...

    def close(self) -> None: ...


class SqliteTelemetryFallbackStore:
    """Wraps SqliteStore to satisfy TelemetryTimeSeriesStore when InfluxDB is off."""

    def __init__(self, sqlite_store: SqliteStore) -> None:
        self._sqlite = sqlite_store

    @property
    def backend_name(self) -> str:
        return "sqlite-fallback"

    def write_point(self, payload: TelemetryIn, health_score: float = 100.0) -> None:
        self._sqlite.write_telemetry(payload, health_score=health_score)

    def query_history(
        self,
        line_id: str,
        motor_id: str,
        minutes: int = 15,
        limit: int = 300,
    ) -> list[TelemetryHistoryPoint]:
        return self._sqlite.query_history(line_id=line_id, motor_id=motor_id, minutes=minutes, limit=limit)

    def close(self) -> None:
        pass


class InfluxTelemetryStore:
    """InfluxDB 2.x writer and Flux history reader with automatic fallback support."""

    def __init__(
        self,
        url: str,
        token: str,
        org: str,
        bucket: str,
        fallback: SqliteTelemetryFallbackStore,
    ) -> None:
        from influxdb_client import InfluxDBClient
        from influxdb_client.client.write_api import ASYNCHRONOUS

        self._org = org
        self._bucket = bucket
        self._fallback = fallback
        self._client = InfluxDBClient(url=url, token=token, org=org, timeout=5_000)
        self._write_api = self._client.write_api(write_options=ASYNCHRONOUS)
        self._query_api = self._client.query_api()
        self._healthy = self._probe_health()

    def _probe_health(self) -> bool:
        try:
            health = self._client.health()
            ok = getattr(health, "status", "") == "pass"
            if ok:
                logger.info("Connected to InfluxDB 2.x bucket '%s'", self._bucket)
            else:
                logger.warning("InfluxDB health check returned status=%s", getattr(health, "status", "unknown"))
            return ok
        except Exception as exc:
            logger.warning("InfluxDB unreachable (%s); using SQLite fallback for history", exc)
            return False

    @property
    def backend_name(self) -> str:
        return "influxdb" if self._healthy else "sqlite-fallback"

    def write_point(self, payload: TelemetryIn, health_score: float = 100.0) -> None:
        if not self._healthy:
            self._fallback.write_point(payload, health_score=health_score)
            return

        try:
            from influxdb_client import Point, WritePrecision

            point = (
                Point("motor_telemetry")
                .tag("line_id", payload.line_id)
                .tag("motor_id", payload.motor_id)
                .tag("node_id", payload.node_id)
                .field("rpm", float(payload.rpm))
                .field("temperature_c", float(payload.temperature_c))
                .field("current_a", float(payload.current_a))
                .field("vibration_rms", float(payload.vibration_rms))
                .field("vibration_peak", float(payload.vibration_peak))
                .field("health_score", float(health_score))
                .time(payload.timestamp, WritePrecision.MS)
            )
            self._write_api.write(bucket=self._bucket, org=self._org, record=point)
        except Exception as exc:
            logger.warning("InfluxDB write failed (%s); falling back to SQLite", exc)
            self._healthy = False
            self._fallback.write_point(payload, health_score=health_score)

    def query_history(
        self,
        line_id: str,
        motor_id: str,
        minutes: int = 15,
        limit: int = 300,
    ) -> list[TelemetryHistoryPoint]:
        if not self._healthy:
            return self._fallback.query_history(line_id=line_id, motor_id=motor_id, minutes=minutes, limit=limit)

        flux = f"""
from(bucket: "{self._bucket}")
  |> range(start: -{int(minutes)}m)
  |> filter(fn: (r) => r._measurement == "motor_telemetry")
  |> filter(fn: (r) => r.line_id == "{line_id}" and r.motor_id == "{motor_id}")
  |> pivot(rowKey:["_time"], columnKey: ["_field"], valueColumn: "_value")
  |> sort(columns: ["_time"], desc: false)
  |> tail(n: {int(limit)})
"""
        try:
            tables = self._query_api.query(flux, org=self._org)
            results: list[TelemetryHistoryPoint] = []
            for table in tables:
                for record in table.records:
                    vals = record.values
                    ts = record.get_time()
                    if not isinstance(ts, datetime):
                        continue
                    results.append(
                        TelemetryHistoryPoint(
                            timestamp=ts,
                            line_id=line_id,
                            motor_id=motor_id,
                            node_id=f"{line_id}/{motor_id}",
                            rpm=float(vals.get("rpm", 0.0)),
                            temperature_c=float(vals.get("temperature_c", 0.0)),
                            current_a=float(vals.get("current_a", 0.0)),
                            vibration_rms=float(vals.get("vibration_rms", 0.0)),
                            vibration_peak=float(vals.get("vibration_peak", 0.0)),
                            health_score=float(vals.get("health_score", 100.0)),
                        )
                    )
            return results
        except Exception as exc:
            logger.warning("InfluxDB query failed (%s); reading SQLite fallback", exc)
            return self._fallback.query_history(line_id=line_id, motor_id=motor_id, minutes=minutes, limit=limit)

    def close(self) -> None:
        try:
            self._write_api.close()
        finally:
            self._client.close()


def create_timeseries_store(
    influx_enabled: bool,
    influx_url: str,
    influx_token: str,
    influx_org: str,
    influx_bucket: str,
    sqlite_store: SqliteStore,
) -> TelemetryTimeSeriesStore:
    """Instantiate InfluxDB 2.x store when enabled & installed, else SQLite fallback."""
    fallback = SqliteTelemetryFallbackStore(sqlite_store)
    if not influx_enabled or not influx_token:
        logger.info("InfluxDB disabled or token empty; using SQLite time-series store")
        return fallback
    try:
        return InfluxTelemetryStore(
            url=influx_url,
            token=influx_token,
            org=influx_org,
            bucket=influx_bucket,
            fallback=fallback,
        )
    except ImportError:
        logger.warning("influxdb-client package not installed; using SQLite fallback")
        return fallback
