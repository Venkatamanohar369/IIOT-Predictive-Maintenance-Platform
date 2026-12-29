# System Architecture & Design Specification

This document details the runtime data flow, plant topology, machine learning feature space, and relational/time-series storage schemas implemented in **PlantPulse IIoT**.

---

## 1. End-to-End Architecture Flow

![End-to-End Architecture Flow](diagrams/architecture-flow.svg)

---

## 2. Fault Detection & Alerting Sequence

![Fault Detection & Alerting Sequence](diagrams/fault-detection-sequence.svg)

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

![SQLite Relational Schema](diagrams/database-er-schema.svg)

- **WAL Mode:** SQLite runs with `PRAGMA journal_mode=WAL` and `PRAGMA synchronous=NORMAL` for concurrent read/write responsiveness.
- **InfluxDB 2.x Parity:** When InfluxDB is enabled (`INFLUXDB_ENABLED=true`), scalar metrics are indexed by low-cardinality tags (`line_id`, `motor_id`, `node_id`), keeping 256-sample waveforms out of TSDB storage to prevent write amplification.
