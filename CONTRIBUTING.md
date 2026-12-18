# Contributing to PlantPulse IIoT

Thank you for collaborating on **PlantPulse IIoT**, an academic industrial predictive maintenance platform. Whether you are extending fault models, tuning anomaly detection experiments, or improving the 3D digital twin dashboard, please follow the workflow below.

## 1. Local Development Setup

```bash
python plantpulse.py doctor   # check Python, Node.js, Docker, and ports
python plantpulse.py setup    # initialize .env and install Python/Node dependencies
python plantpulse.py dev      # run backend + 12-motor simulator + Vite UI together
```

## 2. Verification Before Opening a Pull Request

Every change must pass both the Python test suite (`simulator/tests`, `backend/tests`, `scripts/tests`) and the TypeScript + Vite frontend build:

```bash
python plantpulse.py test
```

If your changes modify signal physics, feature extraction, or Isolation Forest parameters, re-run the 100-trial randomized evaluation benchmark and inspect `docs/evaluation_results.json`:

```bash
python plantpulse.py evaluate --trials 100
```

## 3. Code & Documentation Standards

- **Backend & Simulator (`Python`)**: Use type annotations, keep `BackendSettings` / `SimulatorSettings` configurable via environment variables, and preserve docstrings explaining IIoT design rationale.
- **Root Launcher (`plantpulse.py`, `scripts/`)**: Keep imports strictly limited to the Python standard library so onboarding works prior to dependency installation.
- **Frontend (`TypeScript + React`)**: Keep `tsc -b` strict type checking clean with zero `any` types and preserve dark/light design tokens in `frontend/src/index.css`.
- **Academic Documentation**: Update `docs/PROJECT_REPORT.md` or `docs/VIVA_AND_DEMO_GUIDE.md` whenever fault modes, metrics, or API contracts change.

## 4. Commit Convention

Use small, focused Conventional Commits so lab milestones and reviews remain easy to trace:

- `feat(...)`: new simulator faults, ML features, API endpoints, or UI views
- `fix(...)`: bug fixes in ingestion, ML scoring, or frontend state
- `docs(...)`: academic report, architecture diagrams, viva guide, or README updates
- `test(...)`: unit or integration test additions
- `ci(...)` / `chore(...)`: workflows, templates, and repository hygiene
