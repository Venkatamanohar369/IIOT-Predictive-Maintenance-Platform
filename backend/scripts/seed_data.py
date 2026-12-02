"""Seed script populating historical telemetry and sample alerts for immediate UI review.

Self-contained inside `backend` so it runs cleanly inside the `backend` Docker
container (`docker compose exec backend python -m backend.scripts.seed_data`)
without requiring `/simulator` to be mounted.

Usage:
    python -m backend.scripts.seed_data --minutes 10
"""

from __future__ import annotations

import argparse
import math
from datetime import datetime, timedelta, timezone

import numpy as np

from backend.config import BackendSettings
from backend.influx_store import create_timeseries_store
from backend.ml.detector import AnomalyDetector
from backend.ml.features import DEFAULT_MOTOR_PROFILES
from backend.models import AlertSeverity, TelemetryIn
from backend.sqlite_store import SqliteStore


def seed_history(
    minutes: int = 10,
    step_seconds: float = 5.0,
    seed: int = 42,
    settings: BackendSettings | None = None,
) -> dict[str, int]:
    """Backfill historical telemetry across all 12 motors + 2 acknowledged alerts."""
    cfg = settings or BackendSettings()
    sqlite_store = SqliteStore(cfg.sqlite_path)
    ts_store = create_timeseries_store(
        influx_enabled=cfg.influx_enabled,
        influx_url=cfg.influx_url,
        influx_token=cfg.influx_token,
        influx_org=cfg.influx_org,
        influx_bucket=cfg.influx_bucket,
        sqlite_store=sqlite_store,
    )
    detector = AnomalyDetector(
        warning_threshold=cfg.ml_warning_threshold,
        critical_threshold=cfg.ml_critical_threshold,
        window_frames=cfg.ml_window_frames,
        model_path=cfg.ml_model_path,
    )

    rng = np.random.default_rng(seed)
    steps = max(1, int((minutes * 60) / step_seconds))
    now = datetime.now(timezone.utc)
    start_time = now - timedelta(seconds=steps * step_seconds)
    points_written = 0

    sample_rate = 512
    n_samples = 256
    t = np.arange(n_samples, dtype=np.float64) / sample_rate

    try:
        for node_id, profile in DEFAULT_MOTOR_PROFILES.items():
            line_id, motor_id = node_id.split("/")
            load_wander = 0.0
            temp_c = profile.nominal_temp_c
            rpm = profile.nominal_rpm
            curr = profile.nominal_current_a
            phase = 0.0

            for s in range(steps):
                ts = start_time + timedelta(seconds=s * step_seconds)
                load_wander = float(np.clip(0.92 * load_wander + rng.normal(0.0, 0.08), -0.5, 0.5))
                rpm = float(0.75 * rpm + 0.25 * (profile.nominal_rpm * (1.0 - 0.004 * load_wander) + rng.normal(0.0, 2.5)))
                temp_c = float(0.92 * temp_c + 0.08 * (profile.nominal_temp_c + 1.2 * load_wander) + rng.normal(0.0, 0.08))
                curr = float(0.65 * curr + 0.35 * (profile.nominal_current_a * (1.0 + 0.04 * load_wander) + rng.normal(0.0, 0.12)))

                f1 = rpm / 60.0
                w1 = 2.0 * math.pi * f1
                base_amp = profile.nominal_vib_rms
                wave = (
                    base_amp * (1.05 + 0.08 * load_wander) * np.sin(w1 * t + phase)
                    + base_amp * 0.28 * np.sin(2.0 * w1 * t)
                    + base_amp * 0.12 * np.sin(3.0 * w1 * t)
                    + rng.normal(0.0, base_amp * 0.24, size=n_samples)
                )
                phase = (phase + w1 * step_seconds) % (2.0 * math.pi)
                rms = float(np.sqrt(np.mean(wave * wave)))
                peak = float(np.max(np.abs(wave)))

                t_in = TelemetryIn(
                    timestamp=ts,
                    line_id=line_id,
                    motor_id=motor_id,
                    node_id=node_id,
                    rpm=round(rpm, 2),
                    temperature_c=round(temp_c, 2),
                    current_a=round(curr, 3),
                    vibration_rms=round(rms, 4),
                    vibration_peak=round(peak, 4),
                    sample_rate_hz=sample_rate,
                    vibration_waveform=[round(float(v), 4) for v in wave],
                )
                result = detector.score_frame(t_in)
                ts_store.write_point(t_in, health_score=result.health_score)
                points_written += 1

        existing_alerts = sqlite_store.list_alerts(limit=5)
        alerts_seeded = 0
        if not existing_alerts:
            a1 = sqlite_store.create_alert(
                line_id="line-2",
                motor_id="motor-3",
                severity=AlertSeverity.WARNING,
                health_score=58.4,
                message="SEED: historical 2x RPM harmonic drift resolved after coupling check",
            )
            sqlite_store.acknowledge_alert(a1.id)
            a2 = sqlite_store.create_alert(
                line_id="line-3",
                motor_id="motor-1",
                severity=AlertSeverity.WARNING,
                health_score=62.1,
                message="SEED: transient ambient temperature rise resolved",
            )
            sqlite_store.acknowledge_alert(a2.id)
            alerts_seeded = 2

        return {"points_written": points_written, "alerts_seeded": alerts_seeded}
    finally:
        ts_store.close()
        sqlite_store.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed historical telemetry and alerts")
    parser.add_argument("--minutes", type=int, default=10)
    parser.add_argument("--step-seconds", type=float, default=5.0)
    args = parser.parse_args()

    summary = seed_history(minutes=args.minutes, step_seconds=args.step_seconds)
    print(
        f"Seeded {summary['points_written']} telemetry points and "
        f"{summary['alerts_seeded']} acknowledged historical alerts."
    )


if __name__ == "__main__":
    main()
