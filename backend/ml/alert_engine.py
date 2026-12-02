"""Anti-flapping alert state machine with consecutive-window hysteresis.

Interview note:
- Raw ML scores on 500ms windows can momentarily dip due to benign sensor
  noise. Requiring `N` consecutive anomalous windows (e.g. 4 x 500ms = 2.0s)
  before raising an alert eliminates transient false alarms ("flapping").
- Similarly, hysteresis (`recovery_windows` above `warning_threshold + 5`)
  prevents rapid alert/clear oscillation when a motor hovers near threshold.
"""

from __future__ import annotations

from dataclasses import dataclass

from backend.ml.detector import DetectionResult
from backend.models import AlertRecord, AlertSeverity, MotorHealthStatus
from backend.sqlite_store import SqliteStore


@dataclass
class _MotorAlertTracker:
    consecutive_anomalous: int = 0
    consecutive_healthy: int = 0
    active_alert_id: int | None = None
    active_severity: AlertSeverity | None = None


class AntiFlappingAlertEngine:
    """Raises and tracks SQLite alerts only after N consecutive anomalous windows."""

    def __init__(
        self,
        sqlite_store: SqliteStore,
        consecutive_windows: int = 4,
        recovery_windows: int = 4,
        warning_threshold: float = 70.0,
        critical_threshold: float = 40.0,
        hysteresis_margin: float = 5.0,
    ) -> None:
        self._store = sqlite_store
        self.consecutive_windows = max(1, consecutive_windows)
        self.recovery_windows = max(1, recovery_windows)
        self.warning_threshold = warning_threshold
        self.critical_threshold = critical_threshold
        self.hysteresis_margin = hysteresis_margin
        self._trackers: dict[str, _MotorAlertTracker] = {}

    def process(
        self,
        line_id: str,
        motor_id: str,
        result: DetectionResult,
    ) -> tuple[int | None, AlertRecord | None]:
        """Update per-motor streak counters and return `(active_alert_id, new_alert)`."""
        node_id = f"{line_id}/{motor_id}"
        tracker = self._trackers.setdefault(node_id, _MotorAlertTracker())
        score = result.health_score

        if score < self.warning_threshold:
            tracker.consecutive_anomalous += 1
            tracker.consecutive_healthy = 0

            desired_severity = (
                AlertSeverity.CRITICAL
                if score < self.critical_threshold
                else AlertSeverity.WARNING
            )

            if tracker.consecutive_anomalous >= self.consecutive_windows:
                should_emit = tracker.active_alert_id is None or (
                    tracker.active_severity == AlertSeverity.WARNING
                    and desired_severity == AlertSeverity.CRITICAL
                )
                if should_emit:
                    reason_text = (
                        "; ".join(result.top_reasons)
                        if result.top_reasons
                        else "multivariate anomaly detected"
                    )
                    message = (
                        f"{desired_severity.value.upper()}: {reason_text} "
                        f"(health={score:.1f}/100)"
                    )
                    alert = self._store.create_alert(
                        line_id=line_id,
                        motor_id=motor_id,
                        severity=desired_severity,
                        health_score=score,
                        message=message,
                    )
                    tracker.active_alert_id = alert.id
                    tracker.active_severity = desired_severity
                    return tracker.active_alert_id, alert
        else:
            tracker.consecutive_anomalous = 0
            if score >= self.warning_threshold + self.hysteresis_margin:
                tracker.consecutive_healthy += 1
                if tracker.consecutive_healthy >= self.recovery_windows:
                    tracker.active_alert_id = None
                    tracker.active_severity = None
            else:
                tracker.consecutive_healthy = 0

        return tracker.active_alert_id, None

    def active_alert_for(self, node_id: str) -> int | None:
        tracker = self._trackers.get(node_id)
        return tracker.active_alert_id if tracker else None
