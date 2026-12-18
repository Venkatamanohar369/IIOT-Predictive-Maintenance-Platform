#!/usr/bin/env python3
"""PlantPulse IIoT — Cross-platform CLI and interactive quick-start launcher.

Run without arguments (or double-click `plantpulse.bat` on Windows) for an
interactive quick-start menu, or pass a subcommand directly:

    python plantpulse.py setup
    python plantpulse.py up --open
    python plantpulse.py dev --open
    python plantpulse.py open
    python plantpulse.py doctor
    python plantpulse.py test
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Callable, Sequence

from scripts.env_checks import REPO_ROOT, collect_diagnostics, find_open_url
from scripts.stack import (
    cmd_build,
    cmd_config,
    cmd_dev,
    cmd_doctor,
    cmd_down,
    cmd_evaluate,
    cmd_export_csv,
    cmd_open,
    cmd_seed,
    cmd_setup,
    cmd_status,
    cmd_test,
    cmd_up,
)

__version__ = "0.1.0"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="plantpulse.py",
        description="PlantPulse IIoT — cross-platform setup, launcher, and diagnostics CLI",
    )
    parser.add_argument(
        "-V",
        "--version",
        action="version",
        version=f"PlantPulse IIoT CLI {__version__}",
    )

    sub = parser.add_subparsers(dest="command", metavar="<command>")

    setup_p = sub.add_parser("setup", help="Create .env and install Python/frontend dependencies")
    setup_p.add_argument("--env-only", action="store_true", help="Only initialize .env from .env.example")
    setup_p.add_argument("--force", action="store_true", help="Overwrite .env and reinstall dependencies")
    setup_p.add_argument("--skip-python", action="store_true", help="Skip Python pip install")
    setup_p.add_argument("--skip-frontend", action="store_true", help="Skip frontend npm install")

    cfg_p = sub.add_parser("config", help="Inspect or update .env configuration")
    cfg_p.add_argument("--show", action="store_true", help="Print active configuration values")
    cfg_p.add_argument("--init", action="store_true", help="Create .env from .env.example if missing")
    cfg_p.add_argument("--reset", action="store_true", help="Reset .env back to .env.example")
    cfg_p.add_argument("--force", action="store_true", help="Overwrite existing .env when using --init")
    cfg_p.add_argument(
        "--set",
        dest="sets",
        action="append",
        default=[],
        metavar="KEY=VALUE",
        help="Update or add a setting in .env (repeatable)",
    )

    build_p = sub.add_parser("build", help="Build Docker images and/or production frontend bundle")
    build_p.add_argument(
        "--target",
        choices=("auto", "all", "docker", "frontend"),
        default="auto",
        help="What to build (default: auto-detect available toolchains)",
    )

    up_p = sub.add_parser("up", aliases=["start"], help="Start full 5-service stack with Docker Compose")
    up_p.add_argument("--no-build", action="store_true", help="Skip image rebuild")
    up_p.add_argument("--seed", action="store_true", help="Backfill 10 min of historical telemetry after start")
    up_p.add_argument("--open", action="store_true", help="Open the dashboard in your browser once ready")
    up_p.add_argument("--no-wait", action="store_true", help="Return immediately after starting containers")

    down_p = sub.add_parser("down", aliases=["stop"], help="Stop the Docker Compose stack")
    down_p.add_argument("--volumes", action="store_true", help="Also remove persistent Docker volumes")

    dev_p = sub.add_parser("dev", help="Run backend + simulator + frontend locally without Docker")
    dev_p.add_argument("--open", action="store_true", help="Open the dashboard in your browser once ready")

    open_p = sub.add_parser("open", help="Detect running web interface and open it in your browser")
    open_p.add_argument(
        "--target",
        choices=("auto", "dashboard", "api", "simulator"),
        default="auto",
        help="Which web interface to open (default: auto-detect dashboard -> API -> simulator)",
    )
    open_p.add_argument("--no-browser", action="store_true", help="Print URL without launching a browser")

    doc_p = sub.add_parser("doctor", help="Check Python, Node, Docker, dependencies, and running services")
    doc_p.add_argument("--json", action="store_true", help="Output diagnostics as JSON")
    doc_p.add_argument("--strict", action="store_true", help="Exit non-zero if neither run mode is ready")

    test_p = sub.add_parser("test", help="Run pytest suite and frontend build check")
    test_p.add_argument(
        "--target",
        choices=("all", "python", "frontend"),
        default="all",
        help="Which tests to run (default: all)",
    )

    seed_p = sub.add_parser("seed", help="Backfill historical telemetry and sample alerts")
    seed_p.add_argument("--minutes", type=int, default=10, help="Minutes of telemetry history to generate")
    seed_p.add_argument("--step-seconds", type=float, default=5.0, help="Seconds between seeded frames")

    eval_p = sub.add_parser("evaluate", help="Run randomized fault-detection benchmark")
    eval_p.add_argument("--trials", type=int, default=100, help="Number of randomized fault trials")
    eval_p.add_argument("--seed", type=int, default=2026, help="Random seed")
    eval_p.add_argument("--output", default="docs/evaluation_results.json", help="Output JSON report path")

    exp_p = sub.add_parser("export-csv", help="Export deterministic healthy-to-fault telemetry CSV for lab plots")
    exp_p.add_argument("--node", default="line-1/motor-2", help="Motor node (e.g. line-1/motor-2)")
    exp_p.add_argument(
        "--fault",
        default="misalignment",
        choices=("healthy", "bearing_wear", "overheating", "misalignment", "sudden_failure"),
        help="Fault mode to inject after warmup",
    )
    exp_p.add_argument("--severity", type=float, default=0.85, help="Fault severity (0.0-1.0)")
    exp_p.add_argument("--warmup-ticks", type=int, default=10, help="Healthy warmup ticks")
    exp_p.add_argument("--fault-ticks", type=int, default=30, help="Fault progression ticks")
    exp_p.add_argument("--seed", type=int, default=2026, help="Random seed")
    exp_p.add_argument("--output", default="docs/sample_telemetry.csv", help="Output CSV path")

    sub.add_parser("status", help="Show live endpoint status and Docker containers")

    return parser


def dispatch(args: argparse.Namespace, repo_root: Path = REPO_ROOT) -> int:
    """Dispatch parsed CLI arguments to the matching command handler."""
    cmd = args.command
    if cmd == "setup":
        return cmd_setup(
            repo_root,
            env_only=args.env_only,
            force=args.force,
            skip_python=args.skip_python,
            skip_frontend=args.skip_frontend,
        )
    if cmd == "config":
        return cmd_config(
            repo_root,
            init=args.init,
            reset=args.reset,
            force=args.force,
            sets=args.sets,
            show=args.show,
        )
    if cmd == "build":
        return cmd_build(repo_root, target=args.target)
    if cmd in {"up", "start"}:
        return cmd_up(
            repo_root,
            build=not args.no_build,
            seed=args.seed,
            open_browser=args.open,
            wait=not args.no_wait,
        )
    if cmd in {"down", "stop"}:
        return cmd_down(repo_root, volumes=args.volumes)
    if cmd == "dev":
        return cmd_dev(repo_root, open_browser=args.open)
    if cmd == "open":
        return cmd_open(repo_root, target=args.target, no_browser=args.no_browser)
    if cmd == "doctor":
        return cmd_doctor(repo_root, json_output=args.json, strict=args.strict)
    if cmd == "test":
        return cmd_test(repo_root, target=args.target)
    if cmd == "seed":
        return cmd_seed(repo_root, minutes=args.minutes, step_seconds=args.step_seconds)
    if cmd == "evaluate":
        return cmd_evaluate(repo_root, trials=args.trials, seed=args.seed, output=args.output)
    if cmd == "export-csv":
        return cmd_export_csv(
            repo_root,
            node=args.node,
            fault=args.fault,
            severity=args.severity,
            warmup_ticks=args.warmup_ticks,
            fault_ticks=args.fault_ticks,
            seed=args.seed,
            output=args.output,
        )
    if cmd == "status":
        return cmd_status(repo_root)
    raise ValueError(f"Unhandled command: {cmd}")


def _print_menu_header(repo_root: Path) -> None:
    report = collect_diagnostics(repo_root)
    env_ok = report["config"]["env_exists"]
    docker_ok = report["ready_modes"]["docker"]
    local_ok = report["ready_modes"]["local_dev"]
    running_url, running_label = find_open_url(target="auto", repo_root=repo_root)

    print("\n============================================================")
    print("  PlantPulse IIoT — Quick-Start Launcher")
    print("============================================================")
    print(f"  .env config : {'present' if env_ok else 'missing (auto-created on setup/up/dev)'}")
    print(f"  Docker mode : {'ready' if docker_ok else 'docker compose not detected'}")
    print(f"  Local mode  : {'ready' if local_ok else 'needs setup (option 3)'}")
    if running_url:
        print(f"  Live UI     : {running_url} ({running_label})")
    else:
        print("  Live UI     : not running")
    print("------------------------------------------------------------")
    print("  1) Quick Start with Docker Compose (up + open browser)")
    print("  2) Local Dev Mode without Docker (backend + sim + UI)")
    print("  3) Setup environment & dependencies")
    print("  4) Doctor (check tools, deps, and ports)")
    print("  5) Open running dashboard in browser")
    print("  6) Build Docker images / frontend bundle")
    print("  7) Run tests (pytest + frontend build)")
    print("  8) Seed 10 min historical telemetry")
    print("  9) Stop Docker stack (down)")
    print("  0) Exit")
    print("============================================================")


def run_interactive_menu(
    repo_root: Path = REPO_ROOT,
    input_fn: Callable[[str], str] | None = None,
    pause_after_action: bool | None = None,
) -> int:
    """Display the interactive quick-start menu when invoked with no arguments."""
    read_input = input if input_fn is None else input_fn
    should_pause = sys.stdin.isatty() if pause_after_action is None else pause_after_action

    actions: dict[str, tuple[str, Callable[[], int]]] = {
        "1": ("Docker Quick Start", lambda: cmd_up(repo_root, build=True, open_browser=True)),
        "2": ("Local Dev Mode", lambda: cmd_dev(repo_root, open_browser=True)),
        "3": ("Setup", lambda: cmd_setup(repo_root)),
        "4": ("Doctor", lambda: cmd_doctor(repo_root)),
        "5": ("Open Dashboard", lambda: cmd_open(repo_root)),
        "6": ("Build", lambda: cmd_build(repo_root, target="auto")),
        "7": ("Run Tests", lambda: cmd_test(repo_root, target="all")),
        "8": ("Seed Telemetry", lambda: cmd_seed(repo_root, minutes=10)),
        "9": ("Stop Docker Stack", lambda: cmd_down(repo_root)),
    }

    while True:
        _print_menu_header(repo_root)
        try:
            choice = read_input("Select an option [0-9]: ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            print("\nExiting PlantPulse launcher.")
            return 0

        if choice in {"0", "q", "quit", "exit"}:
            print("Goodbye.")
            return 0

        entry = actions.get(choice)
        if entry is None:
            print(f"Unknown option '{choice}'. Enter 0-9.")
            continue

        label, fn = entry
        print(f"\n--- {label} ---", flush=True)
        try:
            rc = fn()
        except KeyboardInterrupt:
            rc = 0
        print(f"--- {label} finished (exit code {rc}) ---", flush=True)

        if should_pause:
            try:
                read_input("\nPress Enter to return to the menu...")
            except (EOFError, KeyboardInterrupt):
                return rc


def main(argv: Sequence[str] | None = None, repo_root: Path = REPO_ROOT) -> int:
    args_list = list(sys.argv[1:] if argv is None else argv)
    if not args_list:
        return run_interactive_menu(repo_root=repo_root)

    parser = build_parser()
    parsed = parser.parse_args(args_list)
    return dispatch(parsed, repo_root=repo_root)


if __name__ == "__main__":
    sys.exit(main())
