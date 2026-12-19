# Changes

## Bug fixes
- **Chart time axes** showed `mm:ss` with the hour dropped (wrapped every hour); now `HH:MM:SS`.
- **Static-demo deep link** (`#/motor/...` on first load) left every chart empty because the demo engine did not exist yet when history was requested.
- **Fleet KPIs** averaged never-seen motors (default 100%) and hardcoded `/12`; now only online motors count, and a stopped simulator is detected (motors go "offline" after 10 s).
- **3D hover tooltip** froze at the values from the last mouse move; it now follows live data and clears on pointer-leave.
- **Unhandled promise rejections** on Acknowledge / Clear Fault (silent failure); errors are now shown.
- **Backend proxy** turned every simulator error into 502; 404/422 are now forwarded. Invalid `fault_type` is rejected up front.
- **Naive timestamps** were interpreted as local time; now UTC. `node_id` must match `line_id/motor_id`; waveform capped at 4096 samples.
- **Crash-loop on stale model file**: corrupt/old-sklearn/changed-`ML_WINDOW_FRAMES` joblib now triggers a retrain instead of failing startup.
- **MQTT shutdown order** (loop stopped before DISCONNECT was sent) fixed in backend and simulator.
- **MQTT ingestion errors** were swallowed silently; now logged.
- **HTTP bridge** claimed to drop the oldest frame but dropped the newest; rejected posts are now logged.
- Stale "Phase 4" note removed from `GET /`.

## Improvements
- Ingestion (FFT + Isolation Forest + DB writes) runs on a single worker thread, off the asyncio loop.
- WebSocket broadcast is concurrent, so one slow tab cannot delay the others.
- Dashboard resyncs motors/alerts after a WebSocket reconnect.
- "Backend unreachable" banner with Retry when the UI falls back to the browser demo.
- Alerts: Acknowledge-all and CSV export.
- 3D scenes lazy-loaded and vendor chunks split (main bundle 1.2 MB -> 73 kB).
- Docker: backend healthcheck, frontend waits for it, restart policies; nginx gzip + asset caching.
- 7 new regression tests (`backend/tests/test_hardening.py`).

## Theme
Cyan / white / blue light theme (tokens in `frontend/src/index.css`). Status colors stay green/amber/red.

## Onboarding & Academic Mini-Project Additions
- **Unified Launcher (`plantpulse.py`, `plantpulse.bat`, `plantpulse.sh`, `scripts/`)**: Stdlib-only cross-platform CLI with interactive quick-start menu, `setup`, `config`, `build`, `up`/`down`, single-terminal `dev`, `open`, `doctor`, `test`, `seed`, `evaluate`, `export-csv`, and `status`.
- **Academic Documentation Suite**: Added [docs/PROJECT_REPORT.md](docs/PROJECT_REPORT.md), [docs/ARCHITECTURE_AND_DESIGN.md](docs/ARCHITECTURE_AND_DESIGN.md), [docs/VIVA_AND_DEMO_GUIDE.md](docs/VIVA_AND_DEMO_GUIDE.md), [CITATION.cff](CITATION.cff), [CONTRIBUTING.md](CONTRIBUTING.md), and MIT [LICENSE](LICENSE).
- **Lab Analysis CSV Exporter (`backend/scripts/export_sample_csv.py`)**: Deterministic healthy-to-fault telemetry & health-score CSV export with unit tests (`backend/tests/test_export_csv.py`).
- **GitHub Automation**: Added CI workflow (`.github/workflows/ci.yml`), issue templates, and PR checklist.
- **CI Test Isolation**: Fixed `scripts/tests/test_plantpulse_cli.py` to test `plantpulse.py test` and `build` against temporary repositories rather than assuming host `frontend/node_modules` exists.
- **Discoverability, SEO & Community Standards**: Added [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md), [SECURITY.md](SECURITY.md), [docs/ROADMAP.md](docs/ROADMAP.md), Open Graph / Twitter / SEO metadata + `robots.txt` / `sitemap.xml` for GitHub Pages (`frontend/`), and upgraded the [README.md](README.md) hero showcase with live demo CTA and industrial use cases.
