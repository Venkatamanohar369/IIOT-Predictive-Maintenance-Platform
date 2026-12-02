# PlantPulse IIoT — Predictive Maintenance Platform

Real-time Industrial IoT (IIoT) predictive maintenance platform featuring a **3D Three.js Plant Floor Digital Twin**, a 12-motor factory simulator (3 conveyor lines × 4 motors) streaming multi-sensor telemetry every 500 ms over MQTT, sliding-window FFT + Isolation Forest anomaly detection, and a dark-industrial React dashboard.

> **GitHub Pages Live Portfolio Demo**: Automated deployment via [deploy-pages.yml](.github/workflows/deploy-pages.yml) runs a built-in browser-side 12-motor physics + radix-2 FFT simulation engine (`VITE_STATIC_DEMO=true`) so visitors can orbit the 3D factory floor, inject faults, inspect live 2× harmonic FFT spikes, and acknowledge alerts directly on GitHub Pages with no backend required. When connected to the FastAPI backend (`docker compose up`), the dashboard streams real MQTT/InfluxDB/Isolation Forest telemetry over WebSockets.

---

## Architecture

```mermaid
flowchart LR
    subgraph Edge["Simulated Factory Edge (Python 3.11+ / NumPy)"]
        S1["Line 1: Packaging (4 Motors)"]
        S2["Line 2: Assembly (4 Motors)"]
        S3["Line 3: Palletizer (4 Motors)"]
        CTRL["Fault Control API (:8100)"]
    end

    MQ["Eclipse Mosquitto MQTT Broker (:1883)<br/>Topic: factory/{line}/{motor}/telemetry"]

    subgraph Backend["FastAPI Backend (:8000)"]
        SUB["MQTT Subscriber (paho-mqtt v2)"]
        FFT["Sliding-Window FFT + RMS + Kurtosis"]
        ML["Isolation Forest Scorer (0-100)"]
        AF["Anti-Flapping Alert Engine (N=4)"]
        WS["WebSocket Hub (/ws/telemetry)"]
        REST["REST API (/api/*)"]
    end

    INFLUX[("InfluxDB 2.x<br/>Time-Series History")]
    SQLITE[("SQLite<br/>Alerts & Local Fallback")]
    UI["React + TypeScript + Tailwind + Recharts (:5173)"]

    S1 & S2 & S3 -->|"500ms JSON bursts (QoS 0)"| MQ
    MQ --> SUB
    SUB --> FFT --> ML --> AF
    ML --> INFLUX
    AF --> SQLITE
    ML --> WS
    INFLUX --> REST
    SQLITE --> REST
    WS -->|"Live 500ms stream"| UI
    REST -->|"History, Spectrum & Alerts"| UI
    UI -->|"Demo Fault Injection"| REST
    REST -->|"HTTP Control Proxy"| CTRL
```

---

## Quick Start (< 3 Commands)

### Option A: Full Stack with Docker Compose (Recommended)

```bash
git clone https://github.com/<your-username>/IIOT-Predictive-Maintenance-Platform.git
cd IIOT-Predictive-Maintenance-Platform
cp .env.example .env && docker compose up --build -d
```

Optional: backfill 10 minutes of historical telemetry & sample alerts right away:

```bash
docker compose exec backend python -m backend.scripts.seed_data --minutes 10
```

Open **http://localhost:5173/** for the live dashboard (FastAPI Swagger docs at **http://localhost:8000/docs**).

### Option B: Local Dev Without Docker (Python + Node)

Run in three terminals from the repository root (`http://localhost:5173/`):

```bash
python -m backend
python -m simulator run --backend-url http://127.0.0.1:8000
cd frontend && npm install && npm run dev
```

---

## Screenshots & Demo

### Factory Overview — Healthy vs. Live Fault Alert
| Healthy Baseline (12/12 Motors Nominal) | Active Misalignment Alert (`line-1/motor-2` Pulsing) |
|---|---|
| ![Factory Overview Healthy](docs/screenshots/factory-overview-healthy.png) | ![Factory Overview Alert](docs/screenshots/factory-overview-alert.png) |

### Motor Detail — Live 512 Hz Waveform, 2× RPM FFT Spike & Thermal Trend
![Motor Detail FFT & Telemetry](docs/screenshots/motor-detail-fft.png)

### Live Demo GIF Placeholder
> **[GIF Placeholder — `docs/screenshots/demo-fault-injection.gif`]**
> Record a 15-second walkthrough showing: selecting `line-1/motor-2` → injecting `Shaft Misalignment` → observing the tile pulse red and raise a Critical alert after 4 consecutive windows → opening Motor Detail to inspect the `2x` FFT harmonic peak → acknowledging and clicking `Reset All`.

---

## Evaluation Results (100 Random Faults)

Evaluated with `python -m backend.scripts.evaluate_detector --trials 100` (results persisted in [evaluation_results.json](docs/evaluation_results.json)) across 1,440 healthy windows (12 motors × 120 ticks) and 100 randomized fault trials (`severity` 0.55–1.00, 30 s horizon, `N = 4` consecutive-window anti-flapping):

| Metric | Measured Result |
|---|---|
| **Overall Fault Detection Rate** | **100.0%** (`100 / 100`) |
| **False Positive Rate (Post `N=4` Anti-Flapping)** | **0.0%** (`0` false alerts / `1,440` healthy windows) |
| **Raw Window Score FPR** | **0.0%** (`0 / 1,440` windows `< 70.0`) |
| **Mean Alert Latency** | **3.37 s** (`P95: 8.0 s`) |

| Fault Mode | Trials | Detected | Detection Rate | Mean Alert Latency |
|---|---:|---:|---:|---:|
| `bearing_wear` | 21 | 21 | 100.0% | 3.79 s |
| `overheating` | 18 | 18 | 100.0% | 7.50 s |
| `misalignment` | 28 | 28 | 100.0% | 2.00 s |
| `sudden_failure` | 33 | 33 | 100.0% | 2.00 s |

---

## Design Decisions (Interview Reference)

### 1. Hierarchical MQTT Topic Structure (`factory/{line}/{motor}/telemetry`)
- **Pattern**: Follows ISA-95 plant hierarchy (`factory/line-1/motor-2/telemetry`).
- **Why**: Enables wildcard subscriptions at any granularity—`factory/+/+/telemetry` for the central ingestion service, `factory/line-1/#` for line-level edge displays, and straightforward broker ACL rules per production line.
- **No Label Leakage**: Telemetry payloads intentionally carry only physical sensor readings (`rpm`, `temperature_c`, `current_a`, `vibration_rms`, `vibration_peak`, `vibration_waveform`); ground-truth injected fault labels stay isolated on the simulator's `:8100` control API.

### 2. MQTT QoS 0 for Telemetry (vs. QoS 1/2)
- **Choice**: `QoS 0` (at-most-once) for 500 ms sensor streams; `QoS 1` or HTTP control plane for discrete fault commands.
- **Why**: Each motor publishes a fresh frame every 500 ms. If a packet is dropped during transient network congestion, waiting on PUBACK/PUBCOMP retransmission queues (QoS 1/2) causes head-of-line latency spikes and stale telemetry delivery. Letting the next 500 ms frame supersede a dropped one keeps dashboard and detector latency predictable.

### 3. Why Isolation Forest + Sliding-Window FFT + Anti-Flapping
- **Unsupervised Baseline Training**: In real factories, labeled failure data is rare, unbalanced, and incomplete across failure modes. Isolation Forest trains exclusively on healthy operating data and isolates novel out-of-distribution behavior in $O(\log n)$ tree depth without assuming Gaussian feature distributions.
- **Edge-Burst FFT Without Broker Flooding**: Instead of publishing 512 individual MQTT messages/sec per motor, each virtual node publishes a 500 ms burst (`256` samples @ `512 Hz`, $\Delta f = 2\text{ Hz}$, Nyquist `256 Hz`) every 500 ms. The backend applies a Hann window + `numpy.fft.rfft` to separate `1x` unbalance, `2x` shaft misalignment, and `120–256 Hz` bearing defect energy alongside RMS and kurtosis.
- **Cross-Line Baseline Normalization**: Dividing features by each motor's nominal baseline lets a single Isolation Forest generalize across lines running at `~1180`, `~1480`, and `~1750` RPM.
- **Anti-Flapping Hysteresis (`N=4`)**: Requiring 4 consecutive anomalous windows (2.0 s) before raising an alert—plus a `+5.0` recovery hysteresis margin—eliminates single-frame noise alerts while preserving a 2.0 s minimum alert latency on sudden faults.

### 4. Dual Storage Architecture (InfluxDB 2.x + SQLite)
- **Separation of Concerns**: High-frequency immutable sensor metrics are tagged (`line_id`, `motor_id`, `node_id`—low cardinality: 12 series) and written to **InfluxDB 2.x**, while mutable operational state (alerts, acknowledgements, thresholds) lives in ACID **SQLite** (with an automatic SQLite time-series fallback for zero-Docker local runs).

---

## Project Structure

```text
├── simulator/          # 12-node async factory simulator, signal physics, MQTT publisher, CLI & :8100 API
├── backend/            # FastAPI ingestion, InfluxDB/SQLite stores, FFT + Isolation Forest ML, WebSocket, scripts
├── frontend/           # React + Vite + strict TypeScript + Tailwind + Recharts dark-industrial UI
├── mosquitto/          # Eclipse Mosquitto broker configuration
├── docs/               # Evaluation metrics JSON & verified dashboard screenshots
├── docker-compose.yml  # Full 5-service stack (mosquitto, influxdb, backend, simulator, frontend)
└── .env.example        # Environment configuration template
```

## Running Tests & Benchmarks

```bash
python -m pytest -v
python -m backend.scripts.evaluate_detector --trials 100
cd frontend && npm run build
```
