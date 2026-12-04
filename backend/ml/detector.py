"""Isolation Forest anomaly detector calibrated to a 0-100 motor health score.

Interview note:
- Why Isolation Forest? In industrial predictive maintenance, labeled failure
  data is scarce or incomplete (you rarely run 100 real motors to destruction),
  and novel faults appear over time. Isolation Forest is unsupervised—trained
  exclusively on healthy operating baselines—and isolates anomalies in O(log n)
  tree depth per window without assuming Gaussian distributions.
- Combining `StandardScaler` with normalized cross-line features lets a single
  model score all 12 motors accurately despite differing nominal speeds.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

import joblib
import numpy as np
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import StandardScaler

from backend.ml.features import (
    DEFAULT_MOTOR_PROFILES,
    FEATURE_NAMES,
    ExtractedFeatures,
    SlidingWindowFeatureExtractor,
)
from backend.models import MotorHealthStatus, TelemetryIn

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class DetectionResult:
    """Output of scoring a single sliding-window telemetry update."""

    health_score: float
    status: MotorHealthStatus
    raw_decision_score: float
    top_reasons: list[str]
    features: ExtractedFeatures


class AnomalyDetector:
    """Unsupervised Isolation Forest detector trained on healthy motor windows."""

    def __init__(
        self,
        warning_threshold: float = 70.0,
        critical_threshold: float = 40.0,
        window_frames: int = 6,
        model_path: str | None = None,
    ) -> None:
        self.warning_threshold = warning_threshold
        self.critical_threshold = critical_threshold
        self.extractor = SlidingWindowFeatureExtractor(window_frames=window_frames)
        self.scaler = StandardScaler()
        self.model = IsolationForest(
            n_estimators=150,
            contamination=0.002,
            max_samples="auto",
            random_state=42,
        )
        self.is_fitted = False
        self.training_samples = 0

        loaded = False
        if model_path and Path(model_path).exists():
            try:
                self.load(model_path)
                loaded = True
            except Exception as exc:  # corrupt file, sklearn upgrade, changed ML_WINDOW_FRAMES...
                logger.warning("Ignoring unusable model at %s (%s); retraining", model_path, exc)
                self.is_fitted = False
        if not loaded:
            self.fit_synthetic_healthy()
            if model_path:
                self.save(model_path)

    def fit(self, feature_matrix: np.ndarray) -> None:
        """Fit scaler and Isolation Forest on healthy feature vectors."""
        if feature_matrix.ndim != 2 or feature_matrix.shape[0] < 20:
            raise ValueError("Need at least 20 healthy feature vectors to fit detector")
        scaled = self.scaler.fit_transform(feature_matrix)
        self.model.fit(scaled)
        self.is_fitted = True
        self.training_samples = int(feature_matrix.shape[0])
        logger.info("Isolation Forest trained on %d healthy windows", self.training_samples)

    def fit_synthetic_healthy(self, windows_per_motor: int = 200, seed: int = 42) -> None:
        """Generate realistic multi-regime healthy baseline windows and fit model."""
        rng = np.random.default_rng(seed)
        temp_extractor = SlidingWindowFeatureExtractor(window_frames=self.extractor.window_frames)
        samples: list[np.ndarray] = []
        base_time = datetime(2026, 1, 1, tzinfo=timezone.utc)

        for motor_idx, (node_id, profile) in enumerate(DEFAULT_MOTOR_PROFILES.items()):
            line_id, motor_id = node_id.split("/")
            sample_rate = 512
            n_samples = 256
            t = np.arange(n_samples, dtype=np.float64) / sample_rate
            phase_1x = 0.0
            phase_2x = 0.0
            phase_3x = 0.0
            load_wander = 0.0
            temp_c = profile.nominal_temp_c
            rpm = profile.nominal_rpm
            curr = profile.nominal_current_a

            # Include warmup + steady-state healthy ticks with realistic load wander.
            total_ticks = windows_per_motor + self.extractor.window_frames
            for tick in range(total_ticks):
                load_wander = float(np.clip(0.92 * load_wander + rng.normal(0.0, 0.08), -0.5, 0.5))
                target_rpm = profile.nominal_rpm * (1.0 - 0.004 * load_wander) + rng.normal(0.0, 2.5)
                rpm = float(0.75 * rpm + 0.25 * target_rpm)

                target_temp = profile.nominal_temp_c + 1.2 * load_wander
                temp_c = float(0.92 * temp_c + 0.08 * target_temp + rng.normal(0.0, 0.08))

                target_curr = profile.nominal_current_a * (1.0 + 0.04 * load_wander) + rng.normal(0.0, 0.12)
                curr = float(0.65 * curr + 0.35 * target_curr)

                f1 = rpm / 60.0
                w1 = 2.0 * math.pi * f1
                w2 = 2.0 * w1
                w3 = 3.0 * w1
                base_amp = profile.nominal_vib_rms
                wave = (
                    base_amp * (1.05 + 0.08 * load_wander) * np.sin(w1 * t + phase_1x)
                    + base_amp * 0.28 * np.sin(w2 * t + phase_2x)
                    + base_amp * 0.12 * np.sin(w3 * t + phase_3x)
                    + rng.normal(0.0, base_amp * 0.24, size=n_samples)
                )
                two_pi = 2.0 * math.pi
                phase_1x = (phase_1x + w1 * 0.5) % two_pi
                phase_2x = (phase_2x + w2 * 0.5) % two_pi
                phase_3x = (phase_3x + w3 * 0.5) % two_pi

                rms = float(np.sqrt(np.mean(wave * wave)))
                peak = float(np.max(np.abs(wave)))
                frame = TelemetryIn(
                    timestamp=base_time + timedelta(milliseconds=500 * (tick + motor_idx)),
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
                extracted = temp_extractor.push_and_extract(frame)
                # Include startup partial windows (1..window_frames-1) as well as full windows
                # so initial ticks at boot don't get flagged as false positives.
                samples.append(extracted.vector)

        self.fit(np.vstack(samples))

    def score_frame(self, frame: TelemetryIn) -> DetectionResult:
        """Update sliding window for this motor and return calibrated health score."""
        extracted = self.extractor.push_and_extract(frame)
        return self.score_features(extracted)

    def score_features(self, extracted: ExtractedFeatures) -> DetectionResult:
        """Score an already-extracted feature vector (useful for offline eval/tests)."""
        if not self.is_fitted:
            raise RuntimeError("AnomalyDetector must be fitted before scoring")

        scaled = self.scaler.transform(extracted.vector.reshape(1, -1))
        raw_decision = float(self.model.decision_function(scaled)[0])

        # Calibrate Isolation Forest decision score to 0..100 health score.
        if raw_decision >= 0.02:
            health = 85.0 + min(15.0, ((raw_decision - 0.02) / 0.14) * 15.0)
        elif raw_decision >= 0.0:
            health = 74.0 + (raw_decision / 0.02) * 11.0
        else:
            health = max(0.0, 74.0 * (1.0 + raw_decision / 0.14))

        health = round(float(np.clip(health, 0.0, 100.0)), 1)

        if health < self.critical_threshold:
            status = MotorHealthStatus.CRITICAL
        elif health < self.warning_threshold:
            status = MotorHealthStatus.WARNING
        else:
            status = MotorHealthStatus.HEALTHY

        reasons = self._explain_drivers(extracted.feature_map, scaled[0])
        return DetectionResult(
            health_score=health,
            status=status,
            raw_decision_score=round(raw_decision, 4),
            top_reasons=reasons,
            features=extracted,
        )

    @staticmethod
    def _explain_drivers(feature_map: dict[str, float], z_vec: np.ndarray) -> list[str]:
        """Translate top z-score deviations into concise operator-readable causes."""
        labels = {
            "hf_band_ratio": "elevated high-freq bearing energy",
            "kurtosis": "impulsive vibration spikes (kurtosis)",
            "amp_2x_ratio": "2x RPM misalignment harmonic",
            "ratio_2x_1x": "2x/1x harmonic imbalance",
            "vib_rms_ratio": "high overall vibration RMS",
            "vib_peak_ratio": "high peak impact vibration",
            "temp_delta_c": "winding temperature rise",
            "temp_slope_c_per_s": "rapid thermal drift",
            "current_ratio": "abnormal motor current draw",
            "rpm_deviation_ratio": "shaft speed instability/drop",
            "spectral_centroid_hz": "upward spectral frequency shift",
            "amp_1x_ratio": "1x RPM unbalance amplitude",
            "amp_3x_ratio": "3x structural harmonic",
            "crest_factor": "high crest factor",
        }
        ranked = sorted(
            zip(FEATURE_NAMES, np.abs(z_vec)),
            key=lambda pair: pair[1],
            reverse=True,
        )
        reasons: list[str] = []
        for name, z_val in ranked[:3]:
            if z_val >= 2.5:
                reasons.append(f"{labels.get(name, name)} ({feature_map[name]:.2f})")
        return reasons

    def save(self, path: str) -> None:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(
            {
                "scaler": self.scaler,
                "model": self.model,
                "training_samples": self.training_samples,
                "warning_threshold": self.warning_threshold,
                "critical_threshold": self.critical_threshold,
                "window_frames": self.extractor.window_frames,
            },
            target,
        )

    def load(self, path: str) -> None:
        bundle = joblib.load(path)
        saved_window = int(bundle.get("window_frames", self.extractor.window_frames))
        if saved_window != self.extractor.window_frames:
            raise ValueError(
                f"model trained with window_frames={saved_window}, "
                f"configured {self.extractor.window_frames}"
            )
        self.scaler = bundle["scaler"]
        self.model = bundle["model"]
        self.training_samples = int(bundle.get("training_samples", 0))
        self.is_fitted = True
        logger.info("Loaded Isolation Forest model from %s", path)
