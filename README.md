<div align="center">

# PlantPulse IIoT — Predictive Maintenance Platform

**Real-Time 3D Digital Twin, 512 Hz FFT Vibration Analytics & Unsupervised Isolation Forest Anomaly Detection for Industrial Conveyor Motors**

[![Live 3D Demo](https://img.shields.io/badge/▶_Try_Live_3D_Demo-GitHub_Pages-06B6D4?style=for-the-badge)](https://venkatamanohar369.github.io/IIOT-Predictive-Maintenance-Platform/)
[![Quick Start](https://img.shields.io/badge/Quick_Start-Get_%26_Run-0A4A8F?style=for-the-badge)](#-get--run)
[![Project Report](https://img.shields.io/badge/Academic-Project_Report-1E293B?style=for-the-badge)](docs/PROJECT_REPORT.md)

[![CI Verification](https://github.com/Venkatamanohar369/IIOT-Predictive-Maintenance-Platform/actions/workflows/ci.yml/badge.svg)](https://github.com/Venkatamanohar369/IIOT-Predictive-Maintenance-Platform/actions/workflows/ci.yml)
[![Deploy Pages](https://github.com/Venkatamanohar369/IIOT-Predictive-Maintenance-Platform/actions/workflows/deploy-pages.yml/badge.svg)](https://github.com/Venkatamanohar369/IIOT-Predictive-Maintenance-Platform/actions/workflows/deploy-pages.yml)
[![GitHub Stars](https://img.shields.io/github/stars/Venkatamanohar369/IIOT-Predictive-Maintenance-Platform?style=flat&color=06B6D4)](https://github.com/Venkatamanohar369/IIOT-Predictive-Maintenance-Platform/stargazers)
[![GitHub Forks](https://img.shields.io/github/forks/Venkatamanohar369/IIOT-Predictive-Maintenance-Platform?style=flat)](https://github.com/Venkatamanohar369/IIOT-Predictive-Maintenance-Platform/network/members)
[![GitHub Issues](https://img.shields.io/github/issues/Venkatamanohar369/IIOT-Predictive-Maintenance-Platform?style=flat)](https://github.com/Venkatamanohar369/IIOT-Predictive-Maintenance-Platform/issues)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB.svg)](https://www.python.org/)
[![React + Three.js](https://img.shields.io/badge/Frontend-React%20%2B%20Three.js-06B6D4.svg)](frontend/package.json)
[![Docker Compose](https://img.shields.io/badge/Docker-5--Service%20Stack-2496ED.svg)](docker-compose.yml)

[Live 3D Demo](https://venkatamanohar369.github.io/IIOT-Predictive-Maintenance-Platform/) · [Get & Run](#-get--run) · [Architecture](#-architecture) · [Benchmarks](#-evaluation-results-100-random-faults) · [Academic Report](docs/PROJECT_REPORT.md) · [Roadmap](docs/ROADMAP.md)

</div>

---

## Why PlantPulse IIoT?

**PlantPulse IIoT** is an end-to-end **Industrial Internet of Things (IIoT)** and **Industry 4.0 condition monitoring** platform designed for heavy-duty conveyor motor fleets (iron & steel mills, mineral mining conveyors, automated packaging, and assembly lines). It combines a **3D Three.js Plant Floor Digital Twin**, a 12-motor edge-burst physics simulator (3 conveyor lines × 4 motors @ 500 ms), **Hann-windowed 512 Hz FFT spectral analysis**, unsupervised **`IsolationForest`** anomaly scoring, and an **`N=4` anti-flapping alert engine**.

| Highlight | Measured / Implemented |
|---|---|
| **Fault Detection Rate** | **100.0%** (`100 / 100` randomized trials across 4 fault modes) |
| **False Positive Rate** | **0.0%** (`0` false alerts across `1,440` healthy windows) |
| **Mean Alert Latency** | **3.37 s** (`P95 = 8.0 s`, `2.00 s` on misalignment & sudden failure) |
| **Live Browser Demo** | Zero-install 3D digital twin + radix-2 FFT running directly on [GitHub Pages](https://venkatamanohar369.github.io/IIOT-Predictive-Maintenance-Platform/) |
| **Zero-Friction CLI** | Single stdlib `plantpulse.py` launcher (Docker Compose or zero-Docker local dev) |

## Industrial Use Cases

- **Iron, Steel & Mineral Mining Conveyors:** Early detection of bearing spalling (`120–256 Hz` high-frequency energy), shaft misalignment (`2×` RPM harmonics), and thermal overload before unscheduled belt stoppages.
- **Discrete Manufacturing & Packaging Lines:** Multi-regime baseline normalization (`~1,180`, `~1,480`, and `~1,750` RPM) lets one unsupervised model monitor heterogeneous drive trains.
- **Academic IIoT & Industry 4.0 Labs:** Ready-to-present mini-project complete with reproducible benchmarks, deterministic CSV export for MATLAB/Excel/Jupyter plotting, and viva documentation.

---

## Documentation & Academic Suite

| Document | Contents |
|---|---|
| [Project Report](docs/PROJECT_REPORT.md) | Abstract, problem statement, objectives, methodology, experimental results, limitations, and references |
| [Architecture & Design](docs/ARCHITECTURE_AND_DESIGN.md) | End-to-end Mermaid data-flow/sequence diagrams, 12-motor topology, 14-feature table, and SQLite ER schema |
| [Lab Demo & Viva Guide](docs/VIVA_AND_DEMO_GUIDE.md) | Step-by-step demonstration protocol, fault-injection experiment matrix, CSV export, and viva Q&A |
| [API & Interview Guide](docs/interview-and-api-guide.md) | MQTT payload contract, REST/WebSocket endpoints, and engineering trade-off notes |
| [Roadmap](docs/ROADMAP.md) | Upcoming OPC-UA/Modbus adapters, RUL forecasting, and open contributor ideas |
| [Citation Metadata](CITATION.cff) | Standard `CITATION.cff` bibliographic entry for academic referencing |

---

## Architecture

![PlantPulse IIoT Architecture Diagram](docs/architecture.png)

---

## Get & Run

Start with one cross-platform Python entrypoint (`plantpulse.py`, standard-library only) or its tiny OS wrappers (`plantpulse.bat` on Windows, `plantpulse.sh` on Linux/macOS).

### Method 1: Git / GitHub CLI

```bash
# Using Git
git clone https://github.com/Venkatamanohar369/IIOT-Predictive-Maintenance-Platform.git
cd IIOT-Predictive-Maintenance-Platform

# Or using GitHub CLI
gh repo clone Venkatamanohar369/IIOT-Predictive-Maintenance-Platform
cd IIOT-Predictive-Maintenance-Platform
```

### Method 2: GitHub ZIP Download

1. On GitHub, click **`<> Code` → `Download ZIP`** and extract the folder.
2. Launch the interactive quick-start menu (no arguments needed):
   - **Windows**: Double-click **`plantpulse.bat`**, or run `.\plantpulse.bat` / `python plantpulse.py` in a terminal.
   - **Linux / macOS**: Run `./plantpulse.sh`. If ZIP extraction drops executable bits, run **`bash plantpulse.sh`** or **`python3 plantpulse.py`** (or run `chmod +x plantpulse.sh` first).

### Run Immediately (Docker or Local Dev)

**Option A: Full Stack with Docker Compose (Recommended)**

```bash
python plantpulse.py up --seed --open
```

This creates `.env` from `.env.example`, builds and starts Mosquitto, InfluxDB 2.x, FastAPI backend, 12-motor simulator, and Nginx frontend, seeds 10 minutes of historical telemetry, and opens **http://localhost:5173/** in your browser (Swagger API docs at **http://localhost:8000/docs**).

**Option B: Local Dev Without Docker (Python + Node.js 20+)**

```bash
python plantpulse.py setup       # creates .env + installs Python & frontend dependencies
python plantpulse.py dev --open  # runs backend, 12-motor simulator & Vite UI in one terminal
```

<details>
<summary>CLI Command Reference (<code>python plantpulse.py &lt;command&gt;</code>)</summary>

| Command | Purpose |
|---|---|
| *(no arguments)* | Launch the interactive quick-start menu |
| `setup` | Initialize `.env` and install Python & frontend dependencies |
| `config` | View or update `.env` settings (`--show`, `--init`, `--set KEY=VALUE`, `--reset`) |
| `up` / `start` | Build and start the 5-service Docker Compose stack (`--seed`, `--open`, `--no-build`) |
| `down` / `stop` | Stop the Docker Compose stack (`--volumes` to reset data) |
| `dev` | Run backend + simulator + Vite frontend together locally without Docker |
| `build` | Build Docker images and/or production frontend bundle (`--target auto\|all\|docker\|frontend`) |
| `open` | Detect the running dashboard/API (`:5173` / `:8000` / `:8100`) and open it in your browser |
| `doctor` | Check Python, Node, Docker, `.env`, dependencies, and live service ports |
| `test` | Run `pytest` and the frontend TypeScript + Vite build check |
| `seed` | Backfill historical telemetry & sample alerts (`--minutes 10`) |
| `evaluate` | Run the 100-trial randomized fault-detection benchmark |
| `export-csv` | Export deterministic healthy-to-fault telemetry CSV for Excel/MATLAB/Jupyter plots |
| `status` | Show live endpoint health and Docker container status |

</details>

---

## Screenshots & Demo

### Factory Overview — Healthy vs. Live Fault Alert
| Healthy Baseline (12/12 Motors Nominal) | Active Misalignment Alert (`line-1/motor-2` Pulsing) |
|---|---|
| ![Factory Overview Healthy](docs/screenshots/factory-overview-healthy.png) | ![Factory Overview Alert](docs/screenshots/factory-overview-alert.png) |

### Motor Detail — Live 512 Hz Waveform, 2× RPM FFT Spike & Thermal Trend
![Motor Detail FFT & Telemetry](docs/screenshots/motor-detail-fft.png)

### Try the Live 3D Demo in 60 Seconds
Open the **[Live Interactive Demo](https://venkatamanohar369.github.io/IIOT-Predictive-Maintenance-Platform/)** (runs a built-in browser physics + radix-2 FFT engine with no backend required):
1. Orbit and zoom the **3D Factory Floor Digital Twin** across all 3 conveyor lines (`12/12` motors Nominal).
2. Select **`line-1/motor-2`** and inject **`Shaft Misalignment`** in the Fault Injection Panel.
3. Watch the motor tile pulse red, raise a **Critical** alert after 4 consecutive windows (`2.0 s`), and spike at the **`2×` RPM harmonic** inside Motor Detail.
4. Acknowledge the alert, export alert history to CSV, and click **`Reset All`** to restore nominal operation.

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

## Project Layout

```text
├── plantpulse.py       # Cross-platform stdlib CLI & interactive quick-start launcher
├── plantpulse.bat      # Windows one-line launcher wrapper (double-clickable)
├── plantpulse.sh       # Linux/macOS one-line launcher wrapper
├── scripts/            # Launcher helpers (environment doctor, stack orchestration) & CLI tests
├── simulator/          # 12-node async factory simulator, signal physics, MQTT publisher, CLI & :8100 API
├── backend/            # FastAPI ingestion, InfluxDB/SQLite stores, FFT + Isolation Forest ML, WebSocket
├── frontend/           # React + Vite + strict TypeScript + Tailwind + Recharts light-theme UI & 3D twin
├── mosquitto/          # Eclipse Mosquitto broker configuration
├── docs/               # Academic report, design diagrams, viva guide, evaluation JSON & screenshots
├── docker-compose.yml  # Full 5-service stack (mosquitto, influxdb, backend, simulator, frontend)
├── .env.example        # Environment configuration template
├── pytest.ini          # Pytest discovery configuration
├── LICENSE             # MIT License
├── CITATION.cff        # Academic citation metadata
├── CONTRIBUTING.md     # Student/contributor workflow and verification checklist
├── CODE_OF_CONDUCT.md  # Contributor Covenant community guidelines
├── SECURITY.md         # Security policy and production hardening notes
├── CHANGES.md          # Changelog of fixes and improvements
└── README.md           # Project overview & onboarding guide
```

## Running Tests & Benchmarks

```bash
python plantpulse.py test        # runs pytest + frontend TypeScript & Vite build
python plantpulse.py evaluate    # runs 100 randomized fault trials -> docs/evaluation_results.json
```

Direct component commands also remain supported (`python -m pytest`, `python -m backend.scripts.evaluate_detector --trials 100`, `cd frontend && npm run build`).

---

## Community, Contributing & Support

- **Explore & Contribute:** Check [docs/ROADMAP.md](docs/ROADMAP.md) and [CONTRIBUTING.md](CONTRIBUTING.md) for open feature ideas (OPC-UA/Modbus adapters, ESP32 sensor nodes, RUL forecasting, Jupyter notebooks).
- **Found a bug or have an experiment idea?** Open an [Issue](https://github.com/Venkatamanohar369/IIOT-Predictive-Maintenance-Platform/issues/new/choose).
- **Like this project?** Give the repository a **Star** so other IIoT, Industry 4.0, and predictive maintenance builders can discover it!
