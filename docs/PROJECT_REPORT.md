# Academic Industrial Mini-Project Report

**Project Title:** PlantPulse IIoT — Real-Time Predictive Maintenance Platform with 3D Digital Twin and Unsupervised Spectral Anomaly Detection  
**Domain:** Industrial Internet of Things (IIoT), Digital Signal Processing, Unsupervised Machine Learning, Full-Stack Telemetry Visualization  

---

## 1. Abstract

Unplanned downtime of rotating machinery such as AC induction motors drives substantial maintenance costs and production losses across manufacturing lines. Traditional preventive maintenance replaces parts on fixed calendars regardless of actual wear, whereas reactive maintenance intervenes only after catastrophic breakdown. **PlantPulse IIoT** demonstrates an end-to-end, containerized predictive maintenance platform for a simulated 12-motor factory floor organized across three conveyor lines (`line-1` Packaging at ~1,480 RPM, `line-2` Assembly at ~1,750 RPM, and `line-3` Heavy Palletizer at ~1,180 RPM).

Each virtual sensor node synthesizes continuous-phase 512 Hz vibration bursts (256 samples every 500 ms) alongside motor RPM, winding temperature, and phase current, publishing telemetry over hierarchical ISA-95 MQTT topics (`factory/{line}/{motor}/telemetry`). A FastAPI backend applies a Hann-windowed Fast Fourier Transform (`numpy.fft.rfft`) across a 6-frame (3.0 s) sliding window to extract 14 baseline-normalized time-domain, spectral, and thermal features, scoring motor health on a 0–100 scale using an unsupervised `IsolationForest` trained exclusively on healthy operating data. An `N = 4` consecutive-window anti-flapping state machine with a `+5.0` recovery hysteresis margin eliminates transient false alarms. Evaluated across 1,440 healthy windows and 100 randomized fault trials (`bearing_wear`, `overheating`, `misalignment`, `sudden_failure`), the system achieved **100.0% fault detection rate (100/100)**, **0.0% false positive rate (0/1,440)**, and a **3.37 s mean alert latency** (`P95 = 8.0 s`), surfaced live through a React + Three.js 3D plant floor digital twin.

---

## 2. Problem Statement

Small and mid-sized industrial facilities face three practical barriers when adopting predictive maintenance:

1. **Multi-Regime Equipment Baselines:** Motors on different production lines operate at distinct nominal speeds, currents, and temperatures; a single fixed threshold triggers false alarms on high-load lines or misses early faults on lighter lines.
2. **Scarcity of Labeled Failure Data:** Supervised classifiers require large labeled datasets of run-to-failure events across every fault mode, which are rarely available in real plants.
3. **Broker Flooding vs. Spectral Resolution & Alert Flapping:** Streaming raw 512 Hz waveforms sample-by-sample over MQTT saturates brokers (`12 × 512 = 6,144 msgs/s`), while scoring single noisy 500 ms frames without temporal debouncing produces operator fatigue from flapping alerts.

---

## 3. Objectives

- Simulate a realistic 12-motor industrial plant (`3 lines × 4 motors`) with four injectable mechanical and thermal fault modes (`bearing_wear`, `overheating`, `misalignment`, `sudden_failure`) without label leakage in telemetry payloads.
- Streamline telemetry transport using edge-burst framing (`256` samples @ `512 Hz` every `500 ms`, `QoS 0`) over Eclipse Mosquitto MQTT with an automatic HTTP ingest bridge for zero-Docker local execution.
- Implement baseline-normalized sliding-window DSP (`Hann` window + `rfft` with `2 Hz` resolution and `256 Hz` Nyquist) and unsupervised `StandardScaler` + `IsolationForest` health scoring (`0–100`).
- Prevent transient false alarms via `N = 4` consecutive-window debouncing and `+5.0` recovery hysteresis, persisting alerts in ACID SQLite and scalar telemetry in InfluxDB 2.x (with SQLite fallback).
- Deliver an interactive web dashboard featuring a 3D Three.js plant floor digital twin, live FFT spectra, trend charts, fault injection controls, and CSV export.

---

## 4. System Requirements

### 4.1 Software Stack

| Layer | Technology | Purpose |
|---|---|---|
| Launcher & Tooling | Python 3.10+ (`plantpulse.py`, stdlib only) | Cross-platform setup, doctor checks, Docker/local dev orchestration |
| Simulator | Python, `numpy`, `fastapi`, `uvicorn`, `paho-mqtt`, `httpx` | 12-node motor physics, MQTT publisher, `:8100` fault control API |
| Ingestion & ML Backend | Python, `FastAPI`, `scikit-learn`, `scipy`, `joblib`, `influxdb-client`, `sqlite3` | FFT feature extraction, `IsolationForest`, anti-flapping alerts, WebSocket |
| Message Broker & TSDB | Eclipse Mosquitto 2.0, InfluxDB 2.7 | MQTT `QoS 0` telemetry pub/sub and time-series metric persistence |
| Frontend Digital Twin | React 18, TypeScript 5.7, Vite 6, Tailwind CSS 4, Three.js, Recharts | 3D factory overview, motor FFT/waveform inspector, alert management |
| Containerization | Docker & Docker Compose | Reproducible 5-service deployment (`mosquitto`, `influxdb`, `backend`, `simulator`, `frontend`) |

---

## 5. Methodology & Implementation

### 5.1 Edge-Burst Signal Physics (`simulator/signal_generator.py`)
Each motor maintains continuous-phase state across 500 ms ticks (`dt_frame = 256 / 512 = 0.5 s`), combining fundamental `1x` RPM vibration, `2x`/`3x` harmonics, bounded conveyor load wander, first-order thermal inertia (`alpha = 0.08` nominal), and additive Gaussian noise. Fault models perturb distinct physical signatures:
- **`bearing_wear`:** Progressive ramp (`min(1.0, max(0.05, elapsed / 10.0))`) injecting high-frequency resonances (`~148 Hz` and `~204 Hz`), impulsive spikes (`kurtosis` rise), and `+10.0 * severity * ramp` °C thermal rise.
- **`overheating`:** Steep sustained thermal drift (`+48.0 * severity` °C, `alpha = 0.12`) with moderate phase current increase.
- **`misalignment`:** Dominant `2x` RPM harmonic surge, mild RPM drag (`-1.5% * severity`), and `+7.0 * severity * ramp` °C rise.
- **`sudden_failure`:** Immediate RPM drop (down to `1 - 0.38 * severity`), high vibration amplitude/impulsiveness, and current surge.

### 5.2 Sliding-Window Spectral Features & Unsupervised Scoring (`backend/ml/`)
1. **Windowing:** `SlidingWindowFeatureExtractor` buffers `6` frames (`3.0 s` history per motor).
2. **FFT Analysis:** Each frame undergoes mean removal, Hann windowing with coherent gain compensation, and `numpy.fft.rfft` (`df = 2 Hz`, `0–256 Hz`).
3. **Normalization:** All 14 features (`vib_rms_ratio`, `vib_peak_ratio`, `kurtosis`, `crest_factor`, `amp_1x_ratio`, `amp_2x_ratio`, `ratio_2x_1x`, `amp_3x_ratio`, `hf_band_ratio`, `spectral_centroid_hz`, `temp_delta_c`, `temp_slope_c_per_s`, `current_ratio`, `rpm_deviation_ratio`) are normalized against each motor's `MotorNominalProfile`.
4. **Anomaly Model:** `StandardScaler` + `IsolationForest(n_estimators=150, contamination=0.002, random_state=42)` trained on 200 healthy windows per motor (plus startup partial windows). Raw decision scores map to a `0–100` health index (`Warning < 70.0`, `Critical < 40.0`).
5. **Anti-Flapping State Machine:** `AntiFlappingAlertEngine` raises a SQLite alert only after `4` consecutive windows (`2.0 s`) below `70.0`, escalates `WARNING -> CRITICAL` if score drops below `40.0`, and clears active tracking only after `4` consecutive windows `>= 75.0` (`+5.0` hysteresis margin).

---

## 6. Experimental Setup & Results

Benchmarked reproducibly using `python plantpulse.py evaluate --trials 100` (results persisted in [evaluation_results.json](evaluation_results.json)):

- **Healthy Sweep:** 1,440 windows (`12 motors × 120 ticks` @ 500 ms)
- **Fault Sweep:** 100 randomized trials across all 12 motors and all 4 fault modes (`severity` uniformly sampled in `[0.55, 1.00]`, 10-tick healthy warmup, 60-tick / 30 s fault horizon, `N = 4` anti-flapping)

### 6.1 Aggregate Metrics

| Metric | Measured Result |
|---|---|
| Overall Fault Detection Rate | **100.0%** (`100 / 100` trials) |
| Post-`N=4` Alert False Positive Rate | **0.0%** (`0` false alerts / `1,440` healthy windows) |
| Raw Window Score FPR (`< 70.0`) | **0.0%** (`0 / 1,440` windows) |
| Mean Alert Latency | **3.37 s** |
| P95 Alert Latency | **8.00 s** |

### 6.2 Per-Fault Breakdown

| Fault Mode | Trials | Detected | Detection Rate | Mean Alert Latency |
|---|---:|---:|---:|---:|
| `bearing_wear` | 21 | 21 | 100.0% | 3.79 s |
| `overheating` | 18 | 18 | 100.0% | 7.50 s |
| `misalignment` | 28 | 28 | 100.0% | 2.00 s |
| `sudden_failure` | 33 | 33 | 100.0% | 2.00 s |

*(Note: `2.00 s` reflects the theoretical lower bound under `N = 4` consecutive 500 ms windows; `overheating` exhibits longer latency due to realistic first-order thermal inertia.)*

---

## 7. Limitations & Future Scope

- **Simulated Sensors:** Current telemetry uses physics-based synthetic waveforms; integrating real Modbus/OPC-UA or ESP32 accelerometer hardware requires replacing only the MQTT publisher node.
- **Remaining Useful Life (RUL) Forecasting:** Adding survival analysis or sequence regression (e.g., LSTM/TCN on degradation trajectories) can complement instantaneous health scoring with time-to-failure estimates.
- **Multi-User Auth & Role Policies:** Adding JWT/RBAC and TLS/username ACLs on Mosquitto would harden the platform for production plant networks.

---

## 8. References

1. Liu, F. T., Ting, K. M., & Zhou, Z.-H. (2008). *Isolation Forest*. IEEE International Conference on Data Mining (ICDM), pp. 413–422.
2. ISA-95 / ANSI/ISA-95.00.01 Enterprise-Control System Integration standard (hierarchical plant/line/asset modeling).
3. OASIS MQTT Version 3.1.1 / 5.0 Specification — QoS 0 vs. QoS 1 delivery semantics for IoT telemetry.
4. Randall, R. B. (2011). *Vibration-based Condition Monitoring: Industrial, Aerospace and Automotive Applications*. Wiley.
