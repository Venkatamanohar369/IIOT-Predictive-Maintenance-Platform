"""Sliding-window time-domain and FFT spectral feature extraction for motor telemetry.

Interview note:
- Raw vibration waveforms arrive as 256-sample bursts (@ 512 Hz, 0.5s each).
- A Hann window is applied before `numpy.fft.rfft` to suppress spectral leakage
  from non-integer cycles inside the finite 0.5s window.
- Features are normalized against each motor's nominal baseline (RPM, temp,
  current, base RMS) so a single Isolation Forest generalizes cleanly across
  conveyor lines running at different nominal speeds (1180, 1480, 1750 RPM).
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass

import numpy as np

from backend.models import TelemetryIn

FEATURE_NAMES: tuple[str, ...] = (
    "vib_rms_ratio",
    "vib_peak_ratio",
    "kurtosis",
    "crest_factor",
    "amp_1x_ratio",
    "amp_2x_ratio",
    "ratio_2x_1x",
    "amp_3x_ratio",
    "hf_band_ratio",
    "spectral_centroid_hz",
    "temp_delta_c",
    "temp_slope_c_per_s",
    "current_ratio",
    "rpm_deviation_ratio",
)


@dataclass(frozen=True)
class MotorNominalProfile:
    """Reference healthy baseline for normalizing cross-line motor differences."""

    nominal_rpm: float
    nominal_temp_c: float
    nominal_current_a: float
    nominal_vib_rms: float


def _build_default_profiles() -> dict[str, MotorNominalProfile]:
    """Compute nominal operating baselines for all 3 lines x 4 motors."""
    line_specs = (
        ("line-1", 1480.0, 42.0, 11.5, 0.55),
        ("line-2", 1750.0, 46.0, 14.0, 0.62),
        ("line-3", 1180.0, 49.0, 18.5, 0.70),
    )
    profiles: dict[str, MotorNominalProfile] = {}
    for line_idx, (line_id, base_rpm, base_temp, base_curr, base_vib) in enumerate(line_specs):
        for motor_num in range(1, 5):
            offset = (motor_num - 2.5) * 0.5 + (line_idx - 1) * 0.2
            node_id = f"{line_id}/motor-{motor_num}"
            profiles[node_id] = MotorNominalProfile(
                nominal_rpm=round(base_rpm + offset * 12.0, 1),
                nominal_temp_c=round(base_temp + offset * 1.1, 1),
                nominal_current_a=round(base_curr + offset * 0.4, 2),
                nominal_vib_rms=round(base_vib + abs(offset) * 0.03, 3),
            )
    return profiles


DEFAULT_MOTOR_PROFILES: dict[str, MotorNominalProfile] = _build_default_profiles()

FALLBACK_PROFILE = MotorNominalProfile(1480.0, 45.0, 14.0, 0.62)


@dataclass(frozen=True)
class ExtractedFeatures:
    """Computed sliding-window feature vector and FFT spectrum for one motor tick."""

    node_id: str
    vector: np.ndarray
    feature_map: dict[str, float]
    spectrum_hz: list[float]
    spectrum_mag: list[float]


def compute_kurtosis(signal: np.ndarray) -> float:
    """Compute Fisher/Pearson kurtosis (normal Gaussian ~3.0; impulsive >4.5)."""
    if signal.size < 4:
        return 3.0
    centered = signal - np.mean(signal)
    var = float(np.mean(centered * centered))
    if var <= 1e-12:
        return 3.0
    return float(np.mean(centered ** 4) / (var * var))


def compute_fft_spectrum(
    signal: np.ndarray,
    sample_rate_hz: int,
) -> tuple[np.ndarray, np.ndarray]:
    """Compute single-sided amplitude spectrum using a Hann window."""
    n = signal.size
    if n == 0:
        return np.array([0.0]), np.array([0.0])

    centered = signal - np.mean(signal)
    window = np.hanning(n)
    # Coherent gain compensation (sum(window)/n ~= 0.5) restores true sinusoid amplitude.
    coherent_gain = float(np.sum(window)) / n
    fft_vals = np.fft.rfft(centered * window)
    mags = np.abs(fft_vals) * (2.0 / (n * max(coherent_gain, 1e-9)))
    mags[0] *= 0.5
    freqs = np.fft.rfftfreq(n, d=1.0 / sample_rate_hz)
    return freqs, mags


class SlidingWindowFeatureExtractor:
    """Maintains per-motor sliding windows and computes spectral + statistical features."""

    def __init__(self, window_frames: int = 6) -> None:
        self.window_frames = max(1, window_frames)
        self._buffers: dict[str, deque[TelemetryIn]] = {}

    def push_and_extract(self, frame: TelemetryIn) -> ExtractedFeatures:
        """Append the latest 500ms frame and extract sliding-window features."""
        buf = self._buffers.get(frame.node_id)
        if buf is None:
            buf = deque(maxlen=self.window_frames)
            self._buffers[frame.node_id] = buf
        buf.append(frame)

        profile = DEFAULT_MOTOR_PROFILES.get(frame.node_id, FALLBACK_PROFILE)

        # Concatenate waveforms across the sliding window for statistical stability,
        # while computing the latest-frame FFT for responsive harmonic tracking and
        # averaging spectral magnitudes across the window to suppress single-frame noise.
        waveforms = [
            np.asarray(item.vibration_waveform, dtype=np.float64)
            for item in buf
            if item.vibration_waveform
        ]
        if waveforms:
            concat_wave = np.concatenate(waveforms)
            sample_rate = frame.sample_rate_hz
        else:
            concat_wave = np.array([frame.vibration_rms], dtype=np.float64)
            sample_rate = frame.sample_rate_hz

        win_rms = float(np.sqrt(np.mean(concat_wave * concat_wave)))
        win_peak = float(np.max(np.abs(concat_wave)))
        kurt = compute_kurtosis(concat_wave)
        crest_factor = win_peak / max(win_rms, 1e-6)

        # Average rFFT magnitude across available frames in the sliding window.
        spectra: list[np.ndarray] = []
        freqs = np.array([0.0])
        for wf in waveforms or [concat_wave]:
            if wf.size >= 16:
                freqs, mag = compute_fft_spectrum(wf, sample_rate)
                spectra.append(mag)

        if spectra:
            min_len = min(len(s) for s in spectra)
            avg_mag = np.mean([s[:min_len] for s in spectra], axis=0)
            freqs = freqs[:min_len]
        else:
            avg_mag = np.array([0.0])

        f1 = profile.nominal_rpm / 60.0
        amp_1x = _band_peak(freqs, avg_mag, 0.80 * f1, 1.20 * f1)
        amp_2x = _band_peak(freqs, avg_mag, 1.80 * f1, 2.20 * f1)
        amp_3x = _band_peak(freqs, avg_mag, 2.80 * f1, 3.20 * f1)
        hf_energy = _band_rms_energy(freqs, avg_mag, 120.0, float(sample_rate) * 0.5)

        total_mag = float(np.sum(avg_mag))
        spectral_centroid = (
            float(np.sum(freqs * avg_mag) / total_mag) if total_mag > 1e-9 else f1
        )

        # Normalize amplitudes relative to each motor's healthy base vibration RMS.
        base_vib = max(profile.nominal_vib_rms, 1e-6)
        vib_rms_ratio = win_rms / base_vib
        vib_peak_ratio = win_peak / base_vib
        amp_1x_ratio = amp_1x / base_vib
        amp_2x_ratio = amp_2x / base_vib
        amp_3x_ratio = amp_3x / base_vib
        ratio_2x_1x = amp_2x / max(amp_1x, 1e-6)
        hf_band_ratio = hf_energy / base_vib

        # Thermal & electrical deviations.
        temps = [item.temperature_c for item in buf]
        avg_temp = float(np.mean(temps))
        temp_delta = avg_temp - profile.nominal_temp_c
        if len(buf) >= 2:
            dt = max(0.5, (buf[-1].timestamp - buf[0].timestamp).total_seconds())
            temp_slope = (temps[-1] - temps[0]) / dt
        else:
            temp_slope = 0.0

        avg_curr = float(np.mean([item.current_a for item in buf]))
        current_ratio = avg_curr / max(profile.nominal_current_a, 1e-6)

        avg_rpm = float(np.mean([item.rpm for item in buf]))
        rpm_dev_ratio = abs(avg_rpm - profile.nominal_rpm) / max(profile.nominal_rpm, 1e-6)

        feature_map = {
            "vib_rms_ratio": round(vib_rms_ratio, 4),
            "vib_peak_ratio": round(vib_peak_ratio, 4),
            "kurtosis": round(kurt, 4),
            "crest_factor": round(crest_factor, 4),
            "amp_1x_ratio": round(amp_1x_ratio, 4),
            "amp_2x_ratio": round(amp_2x_ratio, 4),
            "ratio_2x_1x": round(ratio_2x_1x, 4),
            "amp_3x_ratio": round(amp_3x_ratio, 4),
            "hf_band_ratio": round(hf_band_ratio, 4),
            "spectral_centroid_hz": round(spectral_centroid, 2),
            "temp_delta_c": round(temp_delta, 3),
            "temp_slope_c_per_s": round(temp_slope, 4),
            "current_ratio": round(current_ratio, 4),
            "rpm_deviation_ratio": round(rpm_dev_ratio, 4),
        }
        vector = np.array([feature_map[name] for name in FEATURE_NAMES], dtype=np.float64)

        return ExtractedFeatures(
            node_id=frame.node_id,
            vector=vector,
            feature_map=feature_map,
            spectrum_hz=[round(float(f), 2) for f in freqs],
            spectrum_mag=[round(float(m), 4) for m in avg_mag],
        )


def _band_peak(freqs: np.ndarray, mags: np.ndarray, low_hz: float, high_hz: float) -> float:
    mask = (freqs >= low_hz) & (freqs <= high_hz)
    if not np.any(mask):
        return 0.0
    return float(np.max(mags[mask]))


def _band_rms_energy(freqs: np.ndarray, mags: np.ndarray, low_hz: float, high_hz: float) -> float:
    mask = (freqs >= low_hz) & (freqs <= high_hz)
    if not np.any(mask):
        return 0.0
    return float(np.sqrt(np.sum(mags[mask] ** 2)))
