# System Architecture & Design Specification

This document details the runtime data flow, plant topology, machine learning feature space, and relational/time-series storage schemas implemented in **PlantPulse IIoT**.

---

## 1. End-to-End Architecture Flow

```mermaid
flowchart LR
    SIM["12-Motor Simulator<br/>(512 Hz, 256-sample burst / 500 ms)"] -->|"MQTT QoS 0: factory/{line}/{motor}/telemetry"| MQTT["Eclipse Mosquitto (:1883)"]
    SIM -->|"Zero-Docker HTTP Bridge: POST /api/telemetry/ingest"| API
    MQTT -->|"paho-mqtt background thread"| API["FastAPI Ingestion & ML Backend (:8000)"]
    API -->|"Worker thread: Hann rFFT + IsolationForest + N=4 Engine"| INFLUX["InfluxDB 2.x (:8086)<br/>(Scalar time-series)"]
    API -->|"ACID alerts & local TS fallback"| SQLITE["SQLite (WAL mode)"]
    API -->|"Live JSON frames: WS /ws/telemetry"| UI["React + Three.js 3D Dashboard (:5173)"]
    UI -->|"Fault inject / clear proxy"| SIM_API["Simulator Control API (:8100)"]
    API -->|"HTTP proxy /api/simulator/faults/*"| SIM_API
```

---

## 2. Fault Detection & Alerting Sequence

```mermaid
sequenceDiagram
    participant Op as Operator / Student
    participant UI as React 3D Dashboard
    participant Sim as 12-Node Simulator
    participant BE as FastAPI + ML Backend
    participant DB as SQLite + InfluxDB

    Op->>UI: Inject fault (e.g. line-1/motor-2, misalignment)
    UI->>BE: POST /api/simulator/faults/inject
    BE->>Sim: POST /faults/inject (no label in MQTT payload)
    loop Every 500 ms
        Sim->>BE: TelemetryIn (rpm, temp, current, 256-sample waveform)
        BE->>BE: SlidingWindowFeatureExtractor (6 frames = 3.0 s)
        BE->>BE: IsolationForest -> health_score (0..100)
        BE->>DB: Write scalar point (InfluxDB / SQLite fallback)
        alt 4 consecutive windows < 70.0 (2.0 s)
            BE->>DB: INSERT INTO alerts (WARNING or CRITICAL)
        end
        BE-->>UI: Push Telemetry + Alert over /ws/telemetry
    end
    Op->>UI: Acknowledge alert & click Clear All
    UI->>BE: POST /api/alerts/{id}/acknowledge
    BE->>DB: UPDATE alerts SET acknowledged = 1
```

---

## 3. Virtual Factory Topology (`simulator/config.py`)

Three conveyor lines × four motors = **12 independent virtual nodes**, each offset deterministically around its line profile so the ML pipeline must normalize across multi-regime operating speeds:

| Line ID | Line Name | Motors | Nominal Speed | Nominal Temp | Nominal Current | Base Vibration RMS |
|---|---|---|---:|---:|---:|---:|
| `line-1` | Packaging Conveyor | `motor-1` .. `motor-4` | ~1,480 RPM | ~42.0 °C | ~11.5 A | ~0.55 mm/s |
| `line-2` | Assembly Line | `motor-1` .. `motor-4` | ~1,750 RPM | ~46.0 °C | ~14.0 A | ~0.62 mm/s |
| `line-3` | Heavy Palletizer | `motor-1` .. `motor-4` | ~1,180 RPM | ~49.0 °C | ~18.5 A | ~0.70 mm/s |

---

## 4. 14-Dimensional ML Feature Vector (`backend/ml/features.py`)

| # | Feature Name | Domain | Physical Diagnostic Significance |
|---:|---|---|---|
| 1 | `vib_rms_ratio` | Time | Overall vibration energy normalized by motor baseline RMS |
| 2 | `vib_peak_ratio` | Time | Peak shock amplitude normalized by baseline RMS |
| 3 | `kurtosis` | Time | Fourth standardized moment (~3.0 Gaussian; >4.5 impulsive bearing impacts) |
| 4 | `crest_factor` | Time | Peak-to-RMS ratio capturing early spalling impacts |
| 5 | `amp_1x_ratio` | Frequency | Shaft synchronous `1x` RPM amplitude normalized to baseline |
| 6 | `amp_2x_ratio` | Frequency | Second harmonic `2x` RPM amplitude (sensitive to shaft misalignment) |
| 7 | `ratio_2x_1x` | Frequency | Relative `2x / 1x` harmonic ratio |
| 8 | `amp_3x_ratio` | Frequency | Third harmonic `3x` RPM amplitude |
| 9 | `hf_band_ratio` | Frequency | High-frequency energy (`120–256 Hz`) normalized to baseline (bearing wear) |
| 10 | `spectral_centroid_hz` | Frequency | Energy-weighted center frequency of the `0–256 Hz` spectrum |
| 11 | `temp_delta_c` | Thermal | Deviation from motor nominal operating temperature (°C) |
| 12 | `temp_slope_c_per_s` | Thermal | Rate of temperature change across the 3.0 s sliding window (°C/s) |
| 13 | `current_ratio` | Electrical | Phase current divided by nominal baseline current |
| 14 | `rpm_deviation_ratio` | Mechanical | Relative speed drop/drift from nominal RPM |

---

## 5. Relational Database Schema (`backend/sqlite_store.py`)

```mermaid
erDiagram
    alerts {
        INTEGER id PK
        TEXT node_id
        TEXT line_id
        TEXT motor_id
        TEXT severity
        REAL health_score
        TEXT message
        TEXT created_at
        INTEGER acknowledged
        TEXT acknowledged_at
    }

    telemetry_history {
        INTEGER id PK
        TEXT timestamp
        TEXT line_id
        TEXT motor_id
        TEXT node_id
        REAL rpm
        REAL temperature_c
        REAL current_a
        REAL vibration_rms
        REAL vibration_peak
        REAL health_score
    }
```

- **WAL Mode:** SQLite runs with `PRAGMA journal_mode=WAL` and `PRAGMA synchronous=NORMAL` for concurrent read/write responsiveness.
- **InfluxDB 2.x Parity:** When InfluxDB is enabled (`INFLUXDB_ENABLED=true`), scalar metrics are indexed by low-cardinality tags (`line_id`, `motor_id`, `node_id`), keeping 256-sample waveforms out of TSDB storage to prevent write amplification.
