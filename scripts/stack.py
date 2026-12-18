"""Cross-platform stack orchestration commands for PlantPulse IIoT.

All logic here uses only the Python standard library so `plantpulse.py` can
bootstrap and manage both Docker Compose and local zero-Docker workflows.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path
from typing import IO, Sequence

from scripts.env_checks import (
    REPO_ROOT,
    check_python_modules,
    collect_diagnostics,
    discover_services,
    ensure_env_file,
    find_compose_command,
    find_npm_command,
    find_open_url,
    format_diagnostics,
    load_effective_env,
    parse_env_file,
    probe_http,
    probe_tcp,
    set_env_values,
)


def _run_step(
    cmd: Sequence[str],
    cwd: Path = REPO_ROOT,
    env: dict[str, str] | None = None,
) -> int:
    """Run a foreground command streaming output directly to the console."""
    print(f"+ {' '.join(cmd)}", flush=True)
    proc = subprocess.run(list(cmd), cwd=str(cwd), env=env, check=False)
    return proc.returncode


def _is_docker_service_running(compose_cmd: list[str], service: str, repo_root: Path) -> bool:
    try:
        proc = subprocess.run(
            [*compose_cmd, "ps", "--status", "running", "--services"],
            cwd=str(repo_root),
            capture_output=True,
            text=True,
            timeout=5.0,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    if proc.returncode != 0:
        return False
    running = {line.strip() for line in proc.stdout.splitlines() if line.strip()}
    return service in running


def cmd_setup(
    repo_root: Path = REPO_ROOT,
    *,
    env_only: bool = False,
    force: bool = False,
    skip_python: bool = False,
    skip_frontend: bool = False,
) -> int:
    """Initialize `.env` and install local Python/Node dependencies if needed."""
    created, env_path = ensure_env_file(repo_root, force=force)
    if created:
        print(f"[setup] Created {env_path} from .env.example")
    else:
        print(f"[setup] Keeping existing {env_path} (use --force to reset)")

    if env_only:
        return 0

    if not skip_python:
        _, missing = check_python_modules()
        if missing or force:
            for req_rel in ("backend/requirements.txt", "simulator/requirements.txt"):
                req_file = repo_root / req_rel
                if req_file.is_file():
                    rc = _run_step(
                        [sys.executable, "-m", "pip", "install", "-r", str(req_file)],
                        cwd=repo_root,
                    )
                    if rc != 0:
                        print(f"[setup] Failed installing {req_rel}", file=sys.stderr)
                        return rc
        else:
            print("[setup] Python dependencies already installed.")

    if not skip_frontend:
        frontend_dir = repo_root / "frontend"
        node_modules = frontend_dir / "node_modules"
        npm_cmd = find_npm_command()
        if npm_cmd is None:
            compose_cmd = find_compose_command()
            if compose_cmd is not None:
                print(
                    "[setup] npm not found; skipping frontend install "
                    "(Docker Compose mode does not require local Node.js)."
                )
            else:
                print(
                    "[setup] Node.js / npm not found. Install Node.js 20+ for local frontend dev "
                    "or install Docker for containerized mode.",
                    file=sys.stderr,
                )
                return 1
        elif not node_modules.is_dir() or force:
            use_ci = (frontend_dir / "package-lock.json").is_file() and not node_modules.is_dir()
            npm_subcmd = "ci" if use_ci else "install"
            rc = _run_step([npm_cmd, npm_subcmd], cwd=frontend_dir)
            if rc != 0:
                print("[setup] Frontend dependency installation failed.", file=sys.stderr)
                return rc
        else:
            print("[setup] Frontend node_modules already installed.")

    print("\n[setup] Done! Next steps:")
    if find_compose_command() is not None:
        print("  - Full stack (Docker): python plantpulse.py up --open")
    print("  - Local dev (No Docker): python plantpulse.py dev --open")
    print("  - Check environment:     python plantpulse.py doctor")
    return 0


def cmd_config(
    repo_root: Path = REPO_ROOT,
    *,
    init: bool = False,
    reset: bool = False,
    force: bool = False,
    sets: Sequence[str] = (),
    show: bool = False,
) -> int:
    """Inspect or update `.env` configuration."""
    env_path = repo_root / ".env"
    example_path = repo_root / ".env.example"

    if reset or init:
        created, path = ensure_env_file(repo_root, force=(reset or force))
        verb = "Reset" if reset else ("Created" if created else "Kept existing")
        print(f"[config] {verb} {path}")

    if sets:
        updates: dict[str, str] = {}
        for item in sets:
            if "=" not in item:
                print(f"[config] Invalid --set format '{item}'. Expected KEY=VALUE.", file=sys.stderr)
                return 2
            key, val = item.split("=", 1)
            key = key.strip()
            if not key:
                print(f"[config] Empty key in '{item}'.", file=sys.stderr)
                return 2
            updates[key] = val
        set_env_values(env_path, updates, example_path=example_path)
        print(f"[config] Updated {len(updates)} setting(s) in {env_path}")

    if show or (not init and not reset and not sets):
        source = env_path if env_path.is_file() else example_path
        label = ".env" if env_path.is_file() else ".env.example (no .env yet; run `setup` or `config --init`)"
        print(f"Configuration source: {label}")
        values = parse_env_file(source)
        for key, val in values.items():
            print(f"  {key}={val}")
    return 0


def cmd_build(repo_root: Path = REPO_ROOT, *, target: str = "auto") -> int:
    """Build Docker images and/or the production frontend bundle."""
    compose_cmd = find_compose_command()
    npm_cmd = find_npm_command()
    frontend_dir = repo_root / "frontend"
    frontend_ready = npm_cmd is not None and (frontend_dir / "node_modules").is_dir()

    targets: list[str]
    if target == "auto":
        targets = []
        if frontend_ready:
            targets.append("frontend")
        if compose_cmd is not None:
            targets.append("docker")
        if not targets:
            print(
                "[build] Neither Docker Compose nor installed frontend dependencies were found.\n"
                "Run `python plantpulse.py setup` first, or install Docker.",
                file=sys.stderr,
            )
            return 1
    elif target == "all":
        targets = ["frontend", "docker"]
    else:
        targets = [target]

    for item in targets:
        if item == "frontend":
            if npm_cmd is None:
                print("[build] npm is not installed.", file=sys.stderr)
                return 1
            if not (frontend_dir / "node_modules").is_dir():
                print(
                    "[build] frontend/node_modules missing. Run `python plantpulse.py setup` first.",
                    file=sys.stderr,
                )
                return 1
            rc = _run_step([npm_cmd, "run", "build"], cwd=frontend_dir)
            if rc != 0:
                return rc
        elif item == "docker":
            if compose_cmd is None:
                print("[build] Docker Compose is not available.", file=sys.stderr)
                return 1
            ensure_env_file(repo_root, force=False)
            rc = _run_step([*compose_cmd, "build"], cwd=repo_root)
            if rc != 0:
                return rc
    return 0


def _wait_for_stack(repo_root: Path, timeout_s: float = 45.0) -> bool:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        services = discover_services(repo_root)
        if services["dashboard"]["running"] and services["backend"]["running"]:
            return True
        time.sleep(1.5)
    return False


def cmd_up(
    repo_root: Path = REPO_ROOT,
    *,
    build: bool = True,
    seed: bool = False,
    open_browser: bool = False,
    wait: bool = True,
    wait_seconds: float = 45.0,
) -> int:
    """Start the 5-service PlantPulse stack via Docker Compose."""
    compose_cmd = find_compose_command()
    if compose_cmd is None:
        print(
            "[up] Docker Compose is not available on this machine.\n"
            "For zero-Docker local development, run: python plantpulse.py dev",
            file=sys.stderr,
        )
        return 1

    created, env_path = ensure_env_file(repo_root, force=False)
    if created:
        print(f"[up] Created {env_path} from .env.example")

    cmd = [*compose_cmd, "up", "-d"]
    if build:
        cmd.append("--build")
    rc = _run_step(cmd, cwd=repo_root)
    if rc != 0:
        return rc

    if wait or seed or open_browser:
        print("[up] Waiting for dashboard (:5173) and backend (:8000) readiness...", flush=True)
        ready = _wait_for_stack(repo_root, timeout_s=wait_seconds)
        if not ready:
            print(
                "[up] Containers started, though endpoints are still initializing. "
                "Check `python plantpulse.py status` shortly.",
                flush=True,
            )

    if seed:
        seed_rc = cmd_seed(repo_root, minutes=10)
        if seed_rc != 0:
            return seed_rc

    if open_browser:
        return cmd_open(repo_root, target="auto", no_browser=False)

    print("[up] Dashboard: http://localhost:5173/  |  API Docs: http://localhost:8000/docs")
    return 0


def cmd_down(repo_root: Path = REPO_ROOT, *, volumes: bool = False) -> int:
    """Stop the Docker Compose stack."""
    compose_cmd = find_compose_command()
    if compose_cmd is None:
        print("[down] Docker Compose is not available.", file=sys.stderr)
        return 1
    cmd = [*compose_cmd, "down"]
    if volumes:
        cmd.append("-v")
    return _run_step(cmd, cwd=repo_root)


def _stream_process_output(prefix: str, stream: IO[str] | None) -> None:
    if stream is None:
        return
    try:
        for line in iter(stream.readline, ""):
            print(f"[{prefix}] {line.rstrip()}", flush=True)
    except (ValueError, OSError):
        pass


def _terminate_processes(procs: Sequence[tuple[str, subprocess.Popen[str]]]) -> None:
    for _, proc in reversed(procs):
        if proc.poll() is None:
            try:
                proc.terminate()
            except OSError:
                pass
    deadline = time.monotonic() + 5.0
    for _, proc in reversed(procs):
        if proc.poll() is None:
            remaining = max(0.1, deadline - time.monotonic())
            try:
                proc.wait(timeout=remaining)
            except subprocess.TimeoutExpired:
                try:
                    proc.kill()
                except OSError:
                    pass


def cmd_dev(
    repo_root: Path = REPO_ROOT,
    *,
    open_browser: bool = False,
) -> int:
    """Run backend, 12-motor simulator, and Vite frontend together without Docker."""
    _, missing_py = check_python_modules()
    if missing_py:
        print(
            "[dev] Missing Python packages: "
            + ", ".join(missing_py)
            + "\nRun `python plantpulse.py setup` first.",
            file=sys.stderr,
        )
        return 1

    npm_cmd = find_npm_command()
    frontend_dir = repo_root / "frontend"
    if npm_cmd is None:
        print("[dev] Node.js / npm is required for the Vite dev server.", file=sys.stderr)
        return 1
    if not (frontend_dir / "node_modules").is_dir():
        print(
            "[dev] frontend/node_modules is missing. Run `python plantpulse.py setup` first.",
            file=sys.stderr,
        )
        return 1

    ensure_env_file(repo_root, force=False)
    effective_env = load_effective_env(repo_root)

    # Adapt Docker hostnames cleanly for localhost execution when running without Docker.
    mqtt_up = probe_tcp("127.0.0.1", 1883, timeout=0.3)
    influx_up, _, _ = probe_http("http://127.0.0.1:8086/health", timeout=0.5)

    child_env = os.environ.copy()
    child_env.setdefault("PYTHONUNBUFFERED", "1")
    child_env["MQTT_HOST"] = "127.0.0.1"
    child_env["MQTT_ENABLED"] = "true" if mqtt_up else "false"
    child_env["INFLUXDB_ENABLED"] = "true" if influx_up else "false"
    if influx_up:
        child_env["INFLUXDB_URL"] = "http://127.0.0.1:8086"
    child_env["SIMULATOR_API_URL"] = "http://127.0.0.1:8100"
    child_env.setdefault("SQLITE_PATH", str(repo_root / "backend" / "data" / "iiot_platform.db"))
    child_env.setdefault("ML_MODEL_PATH", str(repo_root / "backend" / "data" / "isolation_forest.joblib"))
    for k in ("INFLUXDB_ORG", "INFLUXDB_BUCKET", "INFLUXDB_TOKEN", "CORS_ORIGINS"):
        if k in effective_env and k not in child_env:
            child_env[k] = effective_env[k]

    sim_cmd = [sys.executable, "-m", "simulator", "run"]
    if not mqtt_up:
        sim_cmd.extend(["--backend-url", "http://127.0.0.1:8000"])
    else:
        sim_cmd.extend(["--mqtt-host", "127.0.0.1"])

    specs = [
        ("backend", [sys.executable, "-m", "backend"], repo_root),
        ("simulator", sim_cmd, repo_root),
        ("frontend", [npm_cmd, "run", "dev"], frontend_dir),
    ]

    print(
        "[dev] Starting PlantPulse IIoT local stack "
        f"(transport={'MQTT' if mqtt_up else 'HTTP bridge'}, "
        f"storage={'InfluxDB+SQLite' if influx_up else 'SQLite fallback'})..."
    )
    print("[dev] Press Ctrl+C to stop all services.\n", flush=True)

    procs: list[tuple[str, subprocess.Popen[str]]] = []
    threads: list[threading.Thread] = []
    opened = False

    try:
        for name, cmd, cwd in specs:
            proc = subprocess.Popen(
                cmd,
                cwd=str(cwd),
                env=child_env,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
            )
            procs.append((name, proc))
            t = threading.Thread(
                target=_stream_process_output,
                args=(name, proc.stdout),
                daemon=True,
            )
            t.start()
            threads.append(t)

        start_time = time.monotonic()
        while True:
            for name, proc in procs:
                code = proc.poll()
                if code is not None:
                    print(
                        f"\n[dev] Process '{name}' exited with code {code}; shutting down stack.",
                        file=sys.stderr,
                    )
                    _terminate_processes(procs)
                    return code if code != 0 else 1

            if not opened and (time.monotonic() - start_time) > 1.5:
                dash_ok, _, _ = probe_http("http://localhost:5173/", timeout=0.5)
                if dash_ok:
                    opened = True
                    print(
                        "\n[dev] Ready -> Dashboard: http://localhost:5173/ | "
                        "API Docs: http://localhost:8000/docs\n",
                        flush=True,
                    )
                    if open_browser:
                        webbrowser.open("http://localhost:5173/")
            time.sleep(0.5)
    except KeyboardInterrupt:
        print("\n[dev] Stopping local stack...", flush=True)
        _terminate_processes(procs)
        return 0
    finally:
        for t in threads:
            t.join(timeout=1.0)


def cmd_open(
    repo_root: Path = REPO_ROOT,
    *,
    target: str = "auto",
    no_browser: bool = False,
) -> int:
    """Find the running PlantPulse web interface and open it in the default browser."""
    url, label = find_open_url(target=target, repo_root=repo_root)
    if url is None:
        print(
            "[open] No running PlantPulse web interface detected.\n"
            "Start the platform first with one of:\n"
            "  - Docker Compose : python plantpulse.py up --open\n"
            "  - Local dev mode : python plantpulse.py dev --open",
            file=sys.stderr,
        )
        return 1

    print(f"[open] {label}: {url}")
    if not no_browser:
        launched = webbrowser.open(url)
        if not launched:
            print(f"[open] Could not auto-launch browser; open {url} manually.")
    return 0


def cmd_doctor(
    repo_root: Path = REPO_ROOT,
    *,
    json_output: bool = False,
    strict: bool = False,
) -> int:
    """Diagnose local tools, dependencies, config, and running services."""
    report = collect_diagnostics(repo_root)
    if json_output:
        print(json.dumps(report, indent=2))
    else:
        print(format_diagnostics(report))

    if strict:
        modes = report["ready_modes"]
        if not (modes["docker"] or modes["local_dev"]):
            return 1
    return 0


def cmd_test(repo_root: Path = REPO_ROOT, *, target: str = "all") -> int:
    """Run Python unit/integration tests and/or frontend TypeScript + Vite build check."""
    if target in {"all", "python"}:
        rc = _run_step([sys.executable, "-m", "pytest"], cwd=repo_root)
        if rc != 0:
            return rc

    if target in {"all", "frontend"}:
        npm_cmd = find_npm_command()
        frontend_dir = repo_root / "frontend"
        if npm_cmd is None or not (frontend_dir / "node_modules").is_dir():
            if target == "frontend":
                print(
                    "[test] Frontend dependencies missing. Run `python plantpulse.py setup` first.",
                    file=sys.stderr,
                )
                return 1
            print("[test] Skipping frontend build check (npm or node_modules not present).")
            return 0
        rc = _run_step([npm_cmd, "run", "build"], cwd=frontend_dir)
        if rc != 0:
            return rc

    return 0


def cmd_seed(
    repo_root: Path = REPO_ROOT,
    *,
    minutes: int = 10,
    step_seconds: float = 5.0,
) -> int:
    """Backfill historical telemetry and sample alerts."""
    compose_cmd = find_compose_command()
    if compose_cmd is not None and _is_docker_service_running(compose_cmd, "backend", repo_root):
        return _run_step(
            [
                *compose_cmd,
                "exec",
                "-T",
                "backend",
                "python",
                "-m",
                "backend.scripts.seed_data",
                "--minutes",
                str(minutes),
                "--step-seconds",
                str(step_seconds),
            ],
            cwd=repo_root,
        )

    return _run_step(
        [
            sys.executable,
            "-m",
            "backend.scripts.seed_data",
            "--minutes",
            str(minutes),
            "--step-seconds",
            str(step_seconds),
        ],
        cwd=repo_root,
    )


def cmd_evaluate(
    repo_root: Path = REPO_ROOT,
    *,
    trials: int = 100,
    seed: int = 2026,
    output: str = "docs/evaluation_results.json",
) -> int:
    """Run the randomized fault-detection benchmark."""
    return _run_step(
        [
            sys.executable,
            "-m",
            "backend.scripts.evaluate_detector",
            "--trials",
            str(trials),
            "--seed",
            str(seed),
            "--output",
            output,
        ],
        cwd=repo_root,
    )


def cmd_export_csv(
    repo_root: Path = REPO_ROOT,
    *,
    node: str = "line-1/motor-2",
    fault: str = "misalignment",
    severity: float = 0.85,
    warmup_ticks: int = 10,
    fault_ticks: int = 30,
    seed: int = 2026,
    output: str = "docs/sample_telemetry.csv",
) -> int:
    """Export deterministic healthy-to-fault telemetry and health scores to CSV."""
    return _run_step(
        [
            sys.executable,
            "-m",
            "backend.scripts.export_sample_csv",
            "--node",
            node,
            "--fault",
            fault,
            "--severity",
            str(severity),
            "--warmup-ticks",
            str(warmup_ticks),
            "--fault-ticks",
            str(fault_ticks),
            "--seed",
            str(seed),
            "--output",
            output,
        ],
        cwd=repo_root,
    )


def cmd_status(repo_root: Path = REPO_ROOT) -> int:
    """Display running endpoint status and Docker Compose container state."""
    services = discover_services(repo_root)
    print("PlantPulse IIoT — Service Status")
    for key, label in (
        ("dashboard", "Dashboard UI"),
        ("backend", "Backend API"),
        ("simulator", "Simulator API"),
        ("mqtt", "MQTT Broker"),
        ("influxdb", "InfluxDB 2.x"),
    ):
        info = services[key]
        state = "UP" if info["running"] else "DOWN"
        target = info.get("docs_url") or info.get("url") or f"localhost:{info['port']}"
        extra = ""
        if key == "backend" and isinstance(info.get("health"), dict):
            h = info["health"]
            extra = (
                f" (tsdb={h.get('timeseries_backend')}, "
                f"ingested={h.get('ingested_messages')}, ws={h.get('ws_clients')})"
            )
        print(f"  [{state:<4}] {label:<14} {target}{extra}")

    compose_cmd = find_compose_command()
    if compose_cmd is not None:
        print("\nDocker Compose Containers:")
        _run_step([*compose_cmd, "ps"], cwd=repo_root)
    return 0
