"""Environment, configuration, toolchain, and service discovery helpers.

Uses only the Python standard library so `plantpulse.py` runs out of the box
on any fresh clone or GitHub ZIP download before dependencies are installed.
"""

from __future__ import annotations

import importlib.util
import json
import os
import platform
import shutil
import socket
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Sequence

REPO_ROOT = Path(__file__).resolve().parent.parent

DEFAULT_PORTS = {
    "frontend": 5173,
    "backend": 8000,
    "simulator": 8100,
    "mqtt": 1883,
    "influxdb": 8086,
}

REQUIRED_PYTHON_MODULES = (
    ("fastapi", "fastapi"),
    ("uvicorn", "uvicorn"),
    ("pydantic", "pydantic"),
    ("paho-mqtt", "paho.mqtt.client"),
    ("httpx", "httpx"),
    ("numpy", "numpy"),
    ("scipy", "scipy"),
    ("scikit-learn", "sklearn"),
    ("joblib", "joblib"),
    ("pytest", "pytest"),
)

OPTIONAL_PYTHON_MODULES = (
    ("influxdb-client", "influxdb_client"),
)


def parse_env_file(path: Path) -> dict[str, str]:
    """Parse key=value pairs from a dotenv file."""
    if not path.is_file():
        return {}
    values: dict[str, str] = {}
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in {"'", '"'}:
            val = val[1:-1]
        if key:
            values[key] = val
    return values


def ensure_env_file(repo_root: Path = REPO_ROOT, force: bool = False) -> tuple[bool, Path]:
    """Create `.env` from `.env.example` when missing (or when `force=True`)."""
    env_path = repo_root / ".env"
    example_path = repo_root / ".env.example"
    if env_path.exists() and not force:
        return False, env_path
    if not example_path.is_file():
        raise FileNotFoundError(f"Missing template file: {example_path}")
    shutil.copyfile(example_path, env_path)
    return True, env_path


def set_env_values(
    env_path: Path,
    updates: dict[str, str],
    example_path: Path | None = None,
) -> None:
    """Update or append environment variables in `.env`, preserving comments."""
    if not env_path.exists():
        if example_path is not None and example_path.is_file():
            shutil.copyfile(example_path, env_path)
        else:
            env_path.write_text("", encoding="utf-8")

    lines = env_path.read_text(encoding="utf-8").splitlines()
    remaining = dict(updates)
    new_lines: list[str] = []

    for line in lines:
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and "=" in stripped:
            key = stripped.split("=", 1)[0].strip()
            if key in remaining:
                new_lines.append(f"{key}={remaining.pop(key)}")
                continue
        new_lines.append(line)

    for key, val in remaining.items():
        new_lines.append(f"{key}={val}")

    env_path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")


def load_effective_env(repo_root: Path = REPO_ROOT) -> dict[str, str]:
    """Load defaults from `.env.example`, overlaid with `.env` and `os.environ`."""
    merged = parse_env_file(repo_root / ".env.example")
    merged.update(parse_env_file(repo_root / ".env"))
    merged.update(os.environ)
    return merged


def _run_version_cmd(cmd: Sequence[str], timeout: float = 4.0) -> str | None:
    try:
        proc = subprocess.run(
            list(cmd),
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    output = (proc.stdout or proc.stderr or "").strip()
    return output.splitlines()[0] if output else "available"


def find_npm_command() -> str | None:
    """Return the platform-appropriate npm executable name/path if installed."""
    for candidate in ("npm.cmd", "npm") if os.name == "nt" else ("npm",):
        found = shutil.which(candidate)
        if found:
            return found
    return None


def find_compose_command() -> list[str] | None:
    """Return the available Docker Compose CLI command (`docker compose` or `docker-compose`)."""
    if shutil.which("docker") and _run_version_cmd(["docker", "compose", "version"]) is not None:
        return ["docker", "compose"]
    if shutil.which("docker-compose") and _run_version_cmd(["docker-compose", "--version"]) is not None:
        return ["docker-compose"]
    return None


def check_python_modules(
    modules: Sequence[tuple[str, str]] = REQUIRED_PYTHON_MODULES,
) -> tuple[list[str], list[str]]:
    """Return `(installed_names, missing_names)` for the current Python interpreter."""
    installed: list[str] = []
    missing: list[str] = []
    for pkg_name, import_name in modules:
        try:
            found = importlib.util.find_spec(import_name) is not None
        except (ImportError, ValueError):
            found = False
        if found:
            installed.append(pkg_name)
        else:
            missing.append(pkg_name)
    return installed, missing


def probe_tcp(host: str, port: int, timeout: float = 0.5) -> bool:
    """Return True if a TCP socket accepts connections on `(host, port)`."""
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def probe_http(url: str, timeout: float = 1.0) -> tuple[bool, int | None, str | None]:
    """Probe an HTTP endpoint, returning `(ok, status_code, body_snippet)`."""
    req = urllib.request.Request(url, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status = getattr(resp, "status", 200)
            raw = resp.read(2048).decode("utf-8", errors="replace")
            return (200 <= status < 400), status, raw
    except urllib.error.HTTPError as exc:
        return (200 <= exc.code < 400), exc.code, None
    except (urllib.error.URLError, OSError, TimeoutError, ValueError):
        return False, None, None


def _port_from_env(env: dict[str, str], key: str, default: int) -> int:
    raw = env.get(key, "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def discover_services(repo_root: Path = REPO_ROOT) -> dict[str, dict[str, Any]]:
    """Check running PlantPulse services across local dev and Docker ports."""
    env = load_effective_env(repo_root)
    frontend_port = DEFAULT_PORTS["frontend"]
    backend_port = _port_from_env(env, "BACKEND_PORT", DEFAULT_PORTS["backend"])
    simulator_port = _port_from_env(env, "SIM_API_PORT", DEFAULT_PORTS["simulator"])
    mqtt_port = _port_from_env(env, "MQTT_PORT", DEFAULT_PORTS["mqtt"])
    influx_port = DEFAULT_PORTS["influxdb"]

    dashboard_url: str | None = None
    for host in ("localhost", "127.0.0.1"):
        candidate = f"http://{host}:{frontend_port}/"
        ok, _, _ = probe_http(candidate)
        if ok:
            dashboard_url = candidate
            break

    backend_url: str | None = None
    backend_health: dict[str, Any] | None = None
    for host in ("localhost", "127.0.0.1"):
        candidate = f"http://{host}:{backend_port}/api/health"
        ok, _, body = probe_http(candidate)
        if ok:
            backend_url = f"http://{host}:{backend_port}"
            if body:
                try:
                    parsed = json.loads(body)
                    if isinstance(parsed, dict):
                        backend_health = parsed
                except json.JSONDecodeError:
                    pass
            break

    simulator_url: str | None = None
    for host in ("localhost", "127.0.0.1"):
        candidate = f"http://{host}:{simulator_port}/nodes"
        ok, _, _ = probe_http(candidate)
        if ok:
            simulator_url = f"http://{host}:{simulator_port}"
            break

    mqtt_running = probe_tcp("127.0.0.1", mqtt_port)
    influx_ok, _, _ = probe_http(f"http://127.0.0.1:{influx_port}/health")

    return {
        "dashboard": {
            "running": dashboard_url is not None,
            "url": dashboard_url or f"http://localhost:{frontend_port}/",
            "port": frontend_port,
        },
        "backend": {
            "running": backend_url is not None,
            "url": backend_url or f"http://localhost:{backend_port}",
            "docs_url": f"{backend_url or f'http://localhost:{backend_port}'}/docs",
            "port": backend_port,
            "health": backend_health,
        },
        "simulator": {
            "running": simulator_url is not None,
            "url": simulator_url or f"http://localhost:{simulator_port}",
            "docs_url": f"{simulator_url or f'http://localhost:{simulator_port}'}/docs",
            "port": simulator_port,
        },
        "mqtt": {
            "running": mqtt_running,
            "port": mqtt_port,
        },
        "influxdb": {
            "running": influx_ok,
            "url": f"http://localhost:{influx_port}",
            "port": influx_port,
        },
    }


def find_open_url(
    target: str = "auto",
    repo_root: Path = REPO_ROOT,
) -> tuple[str | None, str]:
    """Resolve the best running PlantPulse web interface URL to open."""
    services = discover_services(repo_root)

    if target == "dashboard":
        info = services["dashboard"]
        return (info["url"] if info["running"] else None), "PlantPulse Dashboard"
    if target == "api":
        info = services["backend"]
        return (info["docs_url"] if info["running"] else None), "FastAPI Swagger Docs"
    if target == "simulator":
        info = services["simulator"]
        return (info["docs_url"] if info["running"] else None), "Simulator Control API Docs"

    if services["dashboard"]["running"]:
        return str(services["dashboard"]["url"]), "PlantPulse Dashboard"
    if services["backend"]["running"]:
        return str(services["backend"]["docs_url"]), "FastAPI Swagger Docs"
    if services["simulator"]["running"]:
        return str(services["simulator"]["docs_url"]), "Simulator Control API Docs"
    return None, "No running PlantPulse web interface found"


def collect_diagnostics(repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    """Gather environment, dependency, config, and live service diagnostics."""
    npm_cmd = find_npm_command()
    compose_cmd = find_compose_command()
    docker_version = _run_version_cmd(["docker", "--version"]) if shutil.which("docker") else None
    node_version = _run_version_cmd(["node", "--version"]) if shutil.which("node") else None
    npm_version = _run_version_cmd([npm_cmd, "--version"]) if npm_cmd else None
    compose_version = _run_version_cmd([*compose_cmd, "version"]) if compose_cmd else None

    installed_py, missing_py = check_python_modules()
    env_path = repo_root / ".env"
    example_path = repo_root / ".env.example"
    frontend_modules = repo_root / "frontend" / "node_modules"

    services = discover_services(repo_root)

    return {
        "platform": {
            "system": platform.system(),
            "release": platform.release(),
            "python_version": platform.python_version(),
            "python_executable": sys.executable,
            "repo_root": str(repo_root),
        },
        "tools": {
            "docker": {
                "available": docker_version is not None,
                "version": docker_version,
            },
            "docker_compose": {
                "available": compose_cmd is not None,
                "command": compose_cmd,
                "version": compose_version,
            },
            "node": {
                "available": node_version is not None,
                "version": node_version,
            },
            "npm": {
                "available": npm_version is not None,
                "command": npm_cmd,
                "version": npm_version,
            },
        },
        "config": {
            "env_exists": env_path.is_file(),
            "env_example_exists": example_path.is_file(),
            "env_path": str(env_path),
        },
        "dependencies": {
            "python_installed": installed_py,
            "python_missing": missing_py,
            "python_ready": len(missing_py) == 0,
            "frontend_node_modules": frontend_modules.is_dir(),
        },
        "services": services,
        "ready_modes": {
            "docker": compose_cmd is not None and docker_version is not None,
            "local_dev": len(missing_py) == 0 and npm_version is not None and frontend_modules.is_dir(),
        },
    }


def format_diagnostics(report: dict[str, Any]) -> str:
    """Format a `collect_diagnostics()` report into a readable terminal summary."""
    plat = report["platform"]
    tools = report["tools"]
    cfg = report["config"]
    deps = report["dependencies"]
    services = report["services"]
    modes = report["ready_modes"]

    def mark(ok: bool) -> str:
        return "[OK]" if ok else "[MISSING]"

    lines = [
        "PlantPulse IIoT — Environment & Service Doctor",
        f"  OS / Python : {plat['system']} {plat['release']} | Python {plat['python_version']} ({plat['python_executable']})",
        f"  Repository  : {plat['repo_root']}",
        "",
        "Config & Toolchains:",
        f"  {mark(cfg['env_exists']):<9} .env file ({'present' if cfg['env_exists'] else 'not created yet; run setup'})",
        f"  {mark(tools['docker']['available']):<9} Docker ({tools['docker']['version'] or 'not found'})",
        f"  {mark(tools['docker_compose']['available']):<9} Docker Compose ({tools['docker_compose']['version'] or 'not found'})",
        f"  {mark(tools['node']['available']):<9} Node.js ({tools['node']['version'] or 'not found'})",
        f"  {mark(tools['npm']['available']):<9} npm ({tools['npm']['version'] or 'not found'})",
        "",
        "Local Dev Dependencies:",
        (
            f"  {mark(deps['python_ready']):<9} Python packages ("
            + ("all installed" if deps["python_ready"] else "missing: " + ", ".join(deps["python_missing"]))
            + ")"
        ),
        f"  {mark(deps['frontend_node_modules']):<9} Frontend node_modules ({'installed' if deps['frontend_node_modules'] else 'not installed'})",
        "",
        "Running Services:",
        f"  {'[UP]' if services['dashboard']['running'] else '[DOWN]':<9} Dashboard UI   {services['dashboard']['url']}",
        f"  {'[UP]' if services['backend']['running'] else '[DOWN]':<9} Backend API    {services['backend']['docs_url']}",
        f"  {'[UP]' if services['simulator']['running'] else '[DOWN]':<9} Simulator API  {services['simulator']['docs_url']}",
        f"  {'[UP]' if services['mqtt']['running'] else '[DOWN]':<9} MQTT Broker    localhost:{services['mqtt']['port']}",
        f"  {'[UP]' if services['influxdb']['running'] else '[DOWN]':<9} InfluxDB 2.x   {services['influxdb']['url']}",
        "",
        "Launch Readiness:",
        f"  Docker Compose mode : {'READY (run: python plantpulse.py up)' if modes['docker'] else 'Not available (install Docker Desktop/Engine)'}",
        f"  Local Dev mode      : {'READY (run: python plantpulse.py dev)' if modes['local_dev'] else 'Needs setup (run: python plantpulse.py setup)'}",
    ]
    return "\n".join(lines)
