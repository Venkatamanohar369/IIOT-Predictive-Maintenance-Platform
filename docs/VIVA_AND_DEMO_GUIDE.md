# Lab Demonstration & Viva Defense Guide

Use this step-by-step protocol when presenting **PlantPulse IIoT** for an academic mini-project review, lab evaluation, or viva examination.

---

## 1. Pre-Demo Environment Verification

Verify all dependencies and ports before starting the presentation:

```bash
python plantpulse.py doctor
```

Start the platform using either **Docker Compose** or **Zero-Docker Local Dev**:

```bash
# Option A: Full 5-service stack (Mosquitto + InfluxDB + Backend + Simulator + Frontend)
python plantpulse.py up --seed --open

# Option B: Single-terminal local dev without Docker
python plantpulse.py setup
python plantpulse.py dev --open
```

---

## 2. Live Fault-Injection Experiment Matrix

Open the 3D Plant Floor dashboard at **http://localhost:5173/** (or run `python plantpulse.py open`) and run through the four fault modes—either from the UI **Fault Injection Panel** or via CLI:

| Experiment | CLI Command (or UI Action) | Expected Physical & Spectral Observation | Expected ML & Alert Outcome |
|---|---|---|---|
| **Baseline Check** | Observe healthy fleet for 10 s | `1x` RPM fundamental peak dominates FFT; kurtosis ~3.0 | 12/12 motors Nominal, health scores `>= 75`, 0 false alerts |
| **1. Shaft Misalignment** | `python -m simulator inject line-1 motor-2 misalignment --severity 0.85` | Pronounced **2× RPM harmonic** spike (`amp_2x_ratio`, `ratio_2x_1x`), ~1.5% RPM drag | Health drops below 70; `WARNING`/`CRITICAL` alert raised after 4 windows (~2.0 s) |
| **2. Bearing Wear** | `python -m simulator inject line-2 motor-1 bearing_wear --severity 0.90` | High-frequency broadband energy (`120–256 Hz`) & impulsive kurtosis (>4.5) rise progressively | Health degrades over ramp (~3.8 s mean latency); reason tags cite `hf_band_ratio` / `kurtosis` |
| **3. Thermal Overheating** | `python -m simulator inject line-3 motor-4 overheating --severity 0.90` | Winding temperature drifts sharply upward (`temp_delta_c`, `temp_slope_c_per_s`) | Alert triggers once thermal drift crosses anomaly boundary (~7.5 s mean latency) |
| **4. Sudden Mechanical Failure** | `python -m simulator inject line-1 motor-4 sudden_failure --severity 0.95` | Abrupt RPM drop, high vibration RMS/peak shock, current spike | Immediate `CRITICAL` alert in 4 windows (`2.0 s`) |

Reset all motors cleanly between experiments:

```bash
python -m simulator clear --all
```

---

## 3. Exporting Data & Reproducing Benchmark Metrics

### 3.1 Export Deterministic CSV Slices for Plots (Excel / MATLAB / Jupyter)
Export a 40-tick healthy-to-fault trajectory (`10` warmup ticks + `30` fault ticks) scored through `AnomalyDetector`:

```bash
python plantpulse.py export-csv --node line-1/motor-2 --fault misalignment --severity 0.85 --output docs/sample_misalignment.csv
```

### 3.2 Reproduce 100-Trial Evaluation Metrics & Automated Tests

```bash
python plantpulse.py evaluate --trials 100
python plantpulse.py test
```

---

## 4. Common Academic Viva Questions & Answers

1. **Why use Isolation Forest instead of a supervised classifier (e.g., Random Forest or SVM)?**  
   In real industrial plants, labeled run-to-failure datasets are scarce and rarely cover every failure mechanism. Isolation Forest trains solely on healthy baseline windows and isolates out-of-distribution behavior in $O(\log n)$ path length without assuming Gaussian distributions.

2. **Why buffer 256 samples at 512 Hz instead of publishing each sample over MQTT?**  
   Streaming 12 motors × 512 Hz sample-by-sample would produce 6,144 MQTT messages/sec. Edge-burst framing sends one 500 ms packet per motor (`24 msgs/s` total) while still providing `df = 2 Hz` spectral resolution up to a `256 Hz` Nyquist frequency.

3. **How do you prevent noisy single-frame false alarms?**  
   `AntiFlappingAlertEngine` requires `N = 4` consecutive anomalous windows (`2.0 s`) below `70.0` before persisting an alert and `4` consecutive healthy windows `>= 75.0` (`+5.0` hysteresis) to clear active alert state.

4. **Why use both InfluxDB 2.x and SQLite?**  
   InfluxDB handles append-only, tag-indexed scalar time series (`line_id`, `motor_id`, `node_id`), while SQLite provides ACID transactions for mutable alert acknowledgements—and automatically acts as a zero-Docker time-series fallback.
