# Project Roadmap & Contribution Ideas

**PlantPulse IIoT** is actively maintained as an open-source academic and industrial reference platform for conveyor motor predictive maintenance. Contributions, experiments, and forks are welcome!

## Implemented Core (`v0.1.0`)

- [x] 12-motor physics simulator (`line-1` Packaging, `line-2` Assembly, `line-3` Heavy Palletizer) with 512 Hz edge-burst waveforms
- [x] Four injectable industrial fault modes (`bearing_wear`, `overheating`, `misalignment`, `sudden_failure`)
- [x] FastAPI ingestion over MQTT (`QoS 0`) and HTTP fallback, dual InfluxDB 2.x + SQLite storage, and live WebSocket streaming
- [x] Sliding-window Hann `rfft` + 14-feature `IsolationForest` scoring + `N=4` anti-flapping hysteresis (`100%` detection, `0%` FPR across 100 trials)
- [x] Interactive 3D Three.js Plant Floor Digital Twin + browser-only GitHub Pages static demo
- [x] Single cross-platform stdlib CLI launcher (`plantpulse.py`, `plantpulse.bat`, `plantpulse.sh`) & deterministic lab CSV exporter

## Upcoming Milestones & Open Contribution Ideas

### Edge & Industrial Protocol Adapters
- [ ] **OPC-UA & Modbus TCP Bridge:** Sample PLC/VFD telemetry adapter feeding the existing `factory/{line}/{motor}/telemetry` MQTT contract
- [ ] **Hardware Microcontroller Node (ESP32 + MPU6050/ADXL345):** Reference firmware streaming real 512 Hz accelerometer bursts over Wi-Fi/MQTT

### Machine Learning & Prognostics
- [ ] **Remaining Useful Life (RUL) Estimation:** Survival or sequence regression overlay predicting hours-to-threshold once degradation begins
- [ ] **Fault-Type Classifier Layer:** Optional semi-supervised classification head distinguishing bearing spalling vs. shaft misalignment vs. thermal overload
- [ ] **Jupyter / Colab Analysis Notebook:** End-to-end plotting template consuming `python plantpulse.py export-csv` output

### Security & Multi-Plant Operations
- [ ] **Mosquitto TLS + Per-Line ACLs:** Production broker config templates with username/password and client certificates
- [ ] **Alert Webhooks:** Slack, Microsoft Teams, email, and PagerDuty dispatch hooks on `CRITICAL` state transitions

Interested in tackling one of these? Open an [Experiment Proposal](https://github.com/Venkatamanohar369/IIOT-Predictive-Maintenance-Platform/issues/new?template=experiment_proposal.md) or check [CONTRIBUTING.md](../CONTRIBUTING.md).
