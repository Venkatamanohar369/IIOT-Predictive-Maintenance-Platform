# Security Policy

## Supported Scope

**PlantPulse IIoT** is designed as an academic and portfolio Industrial IoT (IIoT) predictive maintenance platform running locally via Docker Compose or standalone Python/Node dev mode.

| Component | Status |
|---|---|
| `backend/` (FastAPI, SQLite, ML) | Active (`main`) |
| `simulator/` (12-node physics & `:8100` API) | Active (`main`) |
| `frontend/` (React + Vite + Three.js) | Active (`main`) |
| `plantpulse.py` / `scripts/` | Active (`main`) |

## Default Development Credentials & Production Hardening

`.env.example` includes non-production defaults (such as `INFLUXDB_ADMIN_PASSWORD` and `INFLUXDB_TOKEN`) strictly for local evaluation and Docker Compose demos. Before exposing any deployment beyond localhost:

1. Replace all secrets in `.env` with strong, unique tokens and passwords.
2. Restrict `CORS_ORIGINS` to trusted frontend origins.
3. Enable TLS and authentication/ACL rules on Eclipse Mosquitto (`mosquitto/mosquitto.conf`) instead of anonymous access.
4. Place the FastAPI backend and `:8100` simulator control plane behind an authenticated reverse proxy.

## Reporting a Vulnerability

If you discover a security issue in this repository:

1. **Do not** disclose sensitive exploit details in a public issue before maintainers can review it.
2. Open a [GitHub Security Advisory](https://github.com/Venkatamanohar369/IIOT-Predictive-Maintenance-Platform/security/advisories/new) (preferred) or file a concise summary issue requesting private contact if advisories are unavailable.
3. Include reproduction steps, affected files/endpoints, and potential impact.
