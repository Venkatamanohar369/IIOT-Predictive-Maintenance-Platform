# PlantPulse IIoT — API Contract & Interview Defense Guide

## 1. MQTT Telemetry Contract

- **Topic Pattern**: `factory/{line_id}/{motor_id}/telemetry`
  - Lines: `line-1` (Packaging, ~1480 RPM), `line-2` (Assembly, ~1750 RPM), `line-3` (Heavy Palletizer, ~1180 RPM)
  - Motors per line: `motor-1` through `motor-4` (12 nodes total)
- **Cadence**: Every `500 ms` per motor (24 messages/sec factory-wide)
- **QoS**: `0` (at-most-once) for ephemeral periodic telemetry; control commands use HTTP `:8100` (or QoS 1).

Example payload:
```json
{
  "timestamp": "2026-12-02T04:10:00.123456+00:00",
  "line_id": "line-1",
  "motor_id": "motor-2",
  "node_id": "line-1/motor-2",
  "rpm": 1471.8,
  "temperature_c": 41.4,
  "current_a": 11.24,
  "vibration_rms": 0.4712,
  "vibration_peak": 0.9841,
  "sample_rate_hz": 512,
  "vibration_waveform": [0.12, -0.34, "... 256 samples total ..."]
}
```

---

## 2. Backend REST & WebSocket API (`:8000`)

| Endpoint | Method | Purpose |
|---|---|---|
| `/api/health` | `GET` | Service health, TSDB backend (`influxdb` or `sqlite-fallback`), MQTT & WS counts |
| `/api/ml/status` | `GET` | Isolation Forest training state, thresholds (`70` warn / `40` crit), `N=4` debounce |
| `/api/motors` | `GET` | Latest snapshots, health scores, and spectral features for all 12 motors |
| `/api/motors/{line}/{motor}/latest` | `GET` | Latest full frame (including 256-sample waveform) for one motor |
| `/api/motors/{line}/{motor}/spectrum` | `GET` | Latest Hann-windowed FFT bins (`0–256 Hz`, 2 Hz resolution) & features |
| `/api/motors/{line}/{motor}/history` | `GET` | Time-series history (`minutes`, `limit`) from InfluxDB 2.x or SQLite fallback |
| `/api/alerts` | `GET` | Alert feed (`limit`, `unacknowledged_only`) |
| `/api/alerts/{id}/acknowledge` | `POST` | Acknowledge an active alert in SQLite |
| `/api/simulator/faults/inject` | `POST` | Proxy fault injection to simulator `:8100` |
| `/api/simulator/faults/clear` | `POST` | Proxy fault reset (`clear_all` or single motor) |
| `/ws/telemetry` | `WS` | Live 500 ms JSON event stream (supports `?node_id=line-1/motor-2`) |

---

## 3. Phase-by-Phase Interview Talking Points

1. **Simulator (Edge Burst Pattern)**: Rather than flooding MQTT with 12 × 512 = 6,144 scalar messages/sec, each virtual motor buffers a 500 ms burst (256 samples @ 512 Hz) with phase continuity across ticks. Telemetry excludes ground-truth fault labels to prevent ML label leakage.
2. **Ingestion (IT/OT Separation & Resilience)**: `paho-mqtt` v2 network callbacks run on a background thread and bridge cleanly into FastAPI's asyncio loop (`run_coroutine_threadsafe`). Slow WebSocket clients are dropped on timeout so UI stalls never backpressure ingestion.
3. **Storage (TSDB + ACID Relational Split)**: High-volume immutable metrics go to InfluxDB 2.x with low-cardinality tags (`line_id`, `motor_id`, `node_id`), while mutable operational state (alert acknowledgements) lives in SQLite—with an automatic SQLite time-series fallback for zero-Docker runs.
4. **ML Anomaly Detection**: Sliding-window (`6 × 0.5 s = 3.0 s`) Hann-windowed `rfft` + RMS + kurtosis + thermal slope, normalized per motor baseline so one `StandardScaler` + `IsolationForest` generalizes across 1,180 / 1,480 / 1,750 RPM lines. `N=4` consecutive windows + `+5.0` hysteresis eliminates flapping while detecting faults in `3.37 s` mean latency (`100%` detection, `0%` FPR across 100 random trials).
5. **Frontend**: Cyan/white/blue light-theme HMI (`frontend/src/index.css`) with status colors in green/amber/red, tabular monospace numbers, strict TypeScript (`noImplicitAny`, zero `any`), and a 3D Three.js plant floor digital twin.
6. **Unified Onboarding CLI**: Cross-platform standard-library entrypoint (`plantpulse.py` + `plantpulse.bat` / `plantpulse.sh`) supporting interactive quick-start menus as well as direct `setup`, `config`, `up`, `dev`, `build`, `open`, `doctor`, `test`, `seed`, and `evaluate` subcommands.
