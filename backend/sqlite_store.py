"""SQLite persistence for alerts, motor config, and local time-series fallback.

Interview note:
- Relational operational state (alerts, acknowledgements, thresholds, motor
  registry) belongs in SQLite/PostgreSQL because it requires ACID updates (e.g.
  acknowledging an alert), whereas immutable sensor streams belong in a TSDB
  like InfluxDB. Separating relational state from time-series storage is a core
  IIoT architecture pattern.
"""

from __future__ import annotations

import sqlite3
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

from backend.models import AlertRecord, AlertSeverity, TelemetryHistoryPoint, TelemetryIn


class SqliteStore:
    """Thread-safe SQLite repository for alerts and optional local time-series fallback."""

    def __init__(self, db_path: str) -> None:
        self._db_path = db_path
        if db_path != ":memory:":
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._write_count = 0
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock:
            self._conn.executescript(
                """
                PRAGMA journal_mode=WAL;
                PRAGMA synchronous=NORMAL;

                CREATE TABLE IF NOT EXISTS alerts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    node_id TEXT NOT NULL,
                    line_id TEXT NOT NULL,
                    motor_id TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    health_score REAL NOT NULL,
                    message TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    acknowledged INTEGER NOT NULL DEFAULT 0,
                    acknowledged_at TEXT
                );

                CREATE INDEX IF NOT EXISTS idx_alerts_node_created
                    ON alerts (node_id, created_at DESC);

                CREATE TABLE IF NOT EXISTS telemetry_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    line_id TEXT NOT NULL,
                    motor_id TEXT NOT NULL,
                    node_id TEXT NOT NULL,
                    rpm REAL NOT NULL,
                    temperature_c REAL NOT NULL,
                    current_a REAL NOT NULL,
                    vibration_rms REAL NOT NULL,
                    vibration_peak REAL NOT NULL,
                    health_score REAL NOT NULL DEFAULT 100.0
                );

                CREATE INDEX IF NOT EXISTS idx_tel_node_ts
                    ON telemetry_history (node_id, timestamp DESC);
                """
            )
            self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    # --- Time-series fallback methods ---

    def write_telemetry(
        self,
        payload: TelemetryIn,
        health_score: float = 100.0,
        max_rows_per_node: int = 3600,
    ) -> None:
        ts_iso = payload.timestamp.astimezone(timezone.utc).isoformat()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO telemetry_history (
                    timestamp, line_id, motor_id, node_id,
                    rpm, temperature_c, current_a, vibration_rms, vibration_peak, health_score
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    ts_iso,
                    payload.line_id,
                    payload.motor_id,
                    payload.node_id,
                    payload.rpm,
                    payload.temperature_c,
                    payload.current_a,
                    payload.vibration_rms,
                    payload.vibration_peak,
                    health_score,
                ),
            )
            # Prune old rows periodically (every 100 writes) to keep local fallback bounded.
            self._write_count += 1
            if self._write_count % 100 == 0:
                self._conn.execute(
                    """
                    DELETE FROM telemetry_history
                    WHERE node_id = ?
                      AND id NOT IN (
                          SELECT id FROM telemetry_history
                          WHERE node_id = ?
                          ORDER BY id DESC
                          LIMIT ?
                      )
                    """,
                    (payload.node_id, payload.node_id, max_rows_per_node),
                )
            self._conn.commit()

    def query_history(
        self,
        line_id: str,
        motor_id: str,
        minutes: int = 15,
        limit: int = 300,
    ) -> list[TelemetryHistoryPoint]:
        cutoff = (datetime.now(timezone.utc) - timedelta(minutes=minutes)).isoformat()
        node_id = f"{line_id}/{motor_id}"
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT timestamp, line_id, motor_id, node_id,
                       rpm, temperature_c, current_a, vibration_rms, vibration_peak, health_score
                FROM telemetry_history
                WHERE node_id = ? AND timestamp >= ?
                ORDER BY timestamp DESC
                LIMIT ?
                """,
                (node_id, cutoff, limit),
            ).fetchall()

        points = [
            TelemetryHistoryPoint(
                timestamp=datetime.fromisoformat(r["timestamp"]),
                line_id=r["line_id"],
                motor_id=r["motor_id"],
                node_id=r["node_id"],
                rpm=float(r["rpm"]),
                temperature_c=float(r["temperature_c"]),
                current_a=float(r["current_a"]),
                vibration_rms=float(r["vibration_rms"]),
                vibration_peak=float(r["vibration_peak"]),
                health_score=float(r["health_score"]),
            )
            for r in reversed(rows)
        ]
        return points

    # --- Alert methods ---

    def create_alert(
        self,
        line_id: str,
        motor_id: str,
        severity: AlertSeverity,
        health_score: float,
        message: str,
    ) -> AlertRecord:
        now = datetime.now(timezone.utc)
        node_id = f"{line_id}/{motor_id}"
        with self._lock:
            cursor = self._conn.execute(
                """
                INSERT INTO alerts (
                    node_id, line_id, motor_id, severity, health_score, message, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    node_id,
                    line_id,
                    motor_id,
                    severity.value,
                    round(health_score, 2),
                    message,
                    now.isoformat(),
                ),
            )
            self._conn.commit()
            alert_id = int(cursor.lastrowid or 0)
        return AlertRecord(
            id=alert_id,
            node_id=node_id,
            line_id=line_id,
            motor_id=motor_id,
            severity=severity,
            health_score=round(health_score, 2),
            message=message,
            created_at=now,
            acknowledged=False,
            acknowledged_at=None,
        )

    def list_alerts(self, limit: int = 100, unacknowledged_only: bool = False) -> list[AlertRecord]:
        where = "WHERE acknowledged = 0" if unacknowledged_only else ""
        with self._lock:
            rows = self._conn.execute(
                f"""
                SELECT id, node_id, line_id, motor_id, severity, health_score,
                       message, created_at, acknowledged, acknowledged_at
                FROM alerts
                {where}
                ORDER BY id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()

        return [self._row_to_alert(r) for r in rows]

    def acknowledge_alert(self, alert_id: int) -> AlertRecord | None:
        now = datetime.now(timezone.utc).isoformat()
        with self._lock:
            self._conn.execute(
                """
                UPDATE alerts
                SET acknowledged = 1, acknowledged_at = COALESCE(acknowledged_at, ?)
                WHERE id = ?
                """,
                (now, alert_id),
            )
            self._conn.commit()
            row = self._conn.execute(
                """
                SELECT id, node_id, line_id, motor_id, severity, health_score,
                       message, created_at, acknowledged, acknowledged_at
                FROM alerts
                WHERE id = ?
                """,
                (alert_id,),
            ).fetchone()
        return self._row_to_alert(row) if row is not None else None

    @staticmethod
    def _row_to_alert(row: sqlite3.Row) -> AlertRecord:
        return AlertRecord(
            id=int(row["id"]),
            node_id=row["node_id"],
            line_id=row["line_id"],
            motor_id=row["motor_id"],
            severity=AlertSeverity(row["severity"]),
            health_score=float(row["health_score"]),
            message=row["message"],
            created_at=datetime.fromisoformat(row["created_at"]),
            acknowledged=bool(row["acknowledged"]),
            acknowledged_at=(
                datetime.fromisoformat(row["acknowledged_at"])
                if row["acknowledged_at"]
                else None
            ),
        )
