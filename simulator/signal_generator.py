"""Physics-inspired synthetic signal generator for AC induction conveyor motors.

Generates a 256-sample vibration waveform burst (@ 512 Hz over each 500ms window)
plus correlated RPM, winding temperature, and phase current readings.

Interview note:
- Real industrial edge gateways rarely stream raw 512 Hz samples as separate MQTT
  messages (12 motors x 512 Hz = 6,144 msgs/sec). Instead, edge nodes buffer a
  500ms burst and ship summary scalars + the waveform array in one frame every
  500ms. With N=256 at fs=512 Hz, frequency resolution is df = 2 Hz and Nyquist
  is 256 Hz—plenty to resolve 1x/2x/3x RPM harmonics (~20-90 Hz) and high-
  frequency bearing defect resonances (140-220 Hz).
- Phase continuity is preserved across 500ms ticks so consecutive frames stitch
  cleanly without artificial step discontinuities.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from simulator.config import MotorBaseline
from simulator.models import ActiveFault, FaultType


@dataclass
class MotorPhysicsState:
    """Mutable physical state carried across 500ms ticks for one motor."""

    temperature_c: float
    rpm: float
    current_a: float
    phase_1x: float = 0.0
    phase_2x: float = 0.0
    phase_3x: float = 0.0
    phase_hf1: float = 0.0
    phase_hf2: float = 0.0
    load_wander: float = 0.0
    rng: np.random.Generator = field(default_factory=np.random.default_rng)


@dataclass(frozen=True)
class GeneratedFrame:
    """Single 500ms physical measurement frame for one virtual motor."""

    rpm: float
    temperature_c: float
    current_a: float
    vibration_rms: float
    vibration_peak: float
    vibration_waveform: list[float]


class SignalGenerator:
    """Synthesizes healthy and faulty motor telemetry using numpy."""

    def __init__(
        self,
        baseline: MotorBaseline,
        sample_rate_hz: int = 512,
        waveform_samples: int = 256,
        seed: int | None = None,
    ) -> None:
        self.baseline = baseline
        self.sample_rate_hz = sample_rate_hz
        self.waveform_samples = waveform_samples
        self.dt_frame = waveform_samples / sample_rate_hz
        self.state = MotorPhysicsState(
            temperature_c=baseline.nominal_temp_c,
            rpm=baseline.nominal_rpm,
            current_a=baseline.nominal_current_a,
            rng=np.random.default_rng(seed),
        )

    def generate_frame(
        self,
        active_fault: ActiveFault,
        fault_elapsed_s: float = 0.0,
    ) -> GeneratedFrame:
        """Advance motor physics by one 500ms tick and synthesize all channels."""
        rng = self.state.rng
        fault = active_fault.fault_type
        sev = active_fault.severity

        # Progressive ramp (0 -> 1 over ~10s) for gradual degradation faults.
        ramp = min(1.0, max(0.05, fault_elapsed_s / 10.0)) if fault != FaultType.HEALTHY else 0.0

        # Smooth bounded load wander (simulates varying conveyor belt product load).
        self.state.load_wander = float(
            np.clip(
                0.92 * self.state.load_wander + rng.normal(0.0, 0.08),
                -0.5,
                0.5,
            )
        )

        # --- 1. RPM dynamics ---
        target_rpm = self.baseline.nominal_rpm * (1.0 - 0.004 * self.state.load_wander)
        rpm_jitter = float(rng.normal(0.0, 2.5))

        if fault == FaultType.MISALIGNMENT:
            target_rpm *= 1.0 - 0.015 * sev
            rpm_jitter = float(rng.normal(0.0, 4.5 * sev))
        elif fault == FaultType.SUDDEN_FAILURE:
            # Severe mechanical drag/jam causes abrupt speed drop and erratic hunting.
            target_rpm *= max(0.45, 1.0 - 0.38 * sev)
            rpm_jitter = float(rng.normal(0.0, 35.0 * sev))

        self.state.rpm = float(np.clip(0.75 * self.state.rpm + 0.25 * (target_rpm + rpm_jitter), 200.0, 3600.0))

        # --- 2. Temperature dynamics (first-order thermal lag) ---
        ambient_load_delta = 1.2 * self.state.load_wander
        target_temp = self.baseline.nominal_temp_c + ambient_load_delta
        thermal_alpha = 0.08  # Normal slow thermal inertia

        if fault == FaultType.BEARING_WEAR:
            target_temp += 10.0 * sev * ramp
        elif fault == FaultType.MISALIGNMENT:
            target_temp += 7.0 * sev * ramp
        elif fault == FaultType.OVERHEATING:
            # Coolant loss / blocked airflow -> steep sustained thermal drift.
            target_temp += 48.0 * sev
            thermal_alpha = 0.12
        elif fault == FaultType.SUDDEN_FAILURE:
            target_temp += 32.0 * sev
            thermal_alpha = 0.18

        self.state.temperature_c = float(
            (1.0 - thermal_alpha) * self.state.temperature_c
            + thermal_alpha * target_temp
            + rng.normal(0.0, 0.08)
        )

        # --- 3. Current dynamics (load + friction + electrical stress) ---
        target_current = self.baseline.nominal_current_a * (1.0 + 0.04 * self.state.load_wander)
        current_noise = float(rng.normal(0.0, 0.12))

        if fault == FaultType.BEARING_WEAR:
            target_current *= 1.0 + 0.10 * sev * ramp
        elif fault == FaultType.OVERHEATING:
            # Higher winding resistance increases draw slightly.
            target_current *= 1.0 + 0.14 * sev * ramp
        elif fault == FaultType.MISALIGNMENT:
            target_current *= 1.0 + 0.18 * sev
            current_noise = float(rng.normal(0.0, 0.30 * sev))
        elif fault == FaultType.SUDDEN_FAILURE:
            # Mechanical jam / overload spike.
            target_current *= 1.0 + 0.75 * sev
            current_noise = float(rng.normal(0.0, 1.10 * sev))

        self.state.current_a = float(max(0.5, 0.65 * self.state.current_a + 0.35 * (target_current + current_noise)))

        # --- 4. Vibration waveform synthesis (512 Hz burst, 256 samples) ---
        t = np.arange(self.waveform_samples, dtype=np.float64) / self.sample_rate_hz
        f1 = self.state.rpm / 60.0  # Fundamental shaft rotation frequency (~20-30 Hz)
        f2 = 2.0 * f1               # 2x harmonic (misalignment signature)
        f3 = 3.0 * f1               # 3x harmonic (looseness / higher-order)
        # Bearing defect frequencies chosen in 140-220 Hz band (inside 256 Hz Nyquist).
        f_hf1 = 156.0
        f_hf2 = 204.0

        base_amp = self.baseline.base_vibration_mm_s
        amp_1x = base_amp * (1.05 + 0.08 * self.state.load_wander)
        amp_2x = base_amp * 0.28
        amp_3x = base_amp * 0.12
        amp_hf = 0.0
        noise_std = base_amp * 0.24

        if fault == FaultType.BEARING_WEAR:
            # Rising high-frequency resonance + periodic bearing raceway impacts.
            amp_1x *= 1.0 + 0.25 * sev * ramp
            amp_hf = base_amp * (2.6 * sev * ramp)
            noise_std *= 1.0 + 0.9 * sev * ramp
        elif fault == FaultType.OVERHEATING:
            # Thermal shaft growth causes mild 1x unbalance increase.
            amp_1x *= 1.0 + 0.35 * sev * ramp
            noise_std *= 1.0 + 0.2 * sev * ramp
        elif fault == FaultType.MISALIGNMENT:
            # Textbook misalignment: 2x RPM harmonic dominates 1x.
            amp_1x *= 1.0 + 0.85 * sev
            amp_2x = base_amp * (4.8 * sev)
            amp_3x = base_amp * (1.4 * sev)
            noise_std *= 1.0 + 0.4 * sev
        elif fault == FaultType.SUDDEN_FAILURE:
            # Catastrophic broadband noise + severe unbalance + impacts.
            amp_1x *= 1.0 + 2.8 * sev
            amp_2x *= 1.0 + 3.2 * sev
            amp_hf = base_amp * 2.2 * sev
            noise_std = base_amp * (4.2 * sev)

        # Continuous-phase sinusoids across ticks.
        w1 = 2.0 * math.pi * f1
        w2 = 2.0 * math.pi * f2
        w3 = 2.0 * math.pi * f3
        whf1 = 2.0 * math.pi * f_hf1
        whf2 = 2.0 * math.pi * f_hf2

        signal = (
            amp_1x * np.sin(w1 * t + self.state.phase_1x)
            + amp_2x * np.sin(w2 * t + self.state.phase_2x)
            + amp_3x * np.sin(w3 * t + self.state.phase_3x)
            + rng.normal(0.0, noise_std, size=self.waveform_samples)
        )

        if amp_hf > 0.0:
            hf_wave = amp_hf * (
                0.7 * np.sin(whf1 * t + self.state.phase_hf1)
                + 0.5 * np.sin(whf2 * t + self.state.phase_hf2)
            )
            signal = signal + hf_wave

        # Inject impulsive spalling spikes for bearing wear and sudden failure;
        # real rolling-element defects excite short high-frequency ringing bursts
        # at ball-pass impacts, pushing kurtosis > 4.5 even before RMS triples.
        if fault == FaultType.BEARING_WEAR and ramp > 0.15:
            spike_count = max(3, int(5 * sev * ramp))
            spike_idx = rng.integers(2, self.waveform_samples - 4, size=spike_count)
            spike_signs = rng.choice([-1.0, 1.0], size=spike_count)
            amp_impulse = base_amp * (9.5 * sev * ramp)
            for idx, sign in zip(spike_idx, spike_signs):
                signal[idx] += sign * amp_impulse
                signal[idx + 1] -= sign * amp_impulse * 0.55
                signal[idx + 2] += sign * amp_impulse * 0.25
        elif fault == FaultType.SUDDEN_FAILURE:
            spike_count = max(6, int(14 * sev))
            spike_idx = rng.integers(0, self.waveform_samples, size=spike_count)
            spike_signs = rng.choice([-1.0, 1.0], size=spike_count)
            signal[spike_idx] += spike_signs * base_amp * (10.0 * sev)

        # Advance continuous phases mod 2*pi for the next 500ms frame.
        two_pi = 2.0 * math.pi
        self.state.phase_1x = (self.state.phase_1x + w1 * self.dt_frame) % two_pi
        self.state.phase_2x = (self.state.phase_2x + w2 * self.dt_frame) % two_pi
        self.state.phase_3x = (self.state.phase_3x + w3 * self.dt_frame) % two_pi
        self.state.phase_hf1 = (self.state.phase_hf1 + whf1 * self.dt_frame) % two_pi
        self.state.phase_hf2 = (self.state.phase_hf2 + whf2 * self.dt_frame) % two_pi

        vib_rms = float(np.sqrt(np.mean(signal * signal)))
        vib_peak = float(np.max(np.abs(signal)))

        return GeneratedFrame(
            rpm=round(self.state.rpm, 2),
            temperature_c=round(self.state.temperature_c, 2),
            current_a=round(self.state.current_a, 3),
            vibration_rms=round(vib_rms, 4),
            vibration_peak=round(vib_peak, 4),
            vibration_waveform=[round(float(v), 4) for v in signal],
        )
