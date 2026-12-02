"""CLI entrypoint for running the 12-node simulator and injecting faults.

Examples:
    python -m simulator run --dry-run
    python -m simulator run --mqtt-host localhost --mqtt-port 1883 --interactive
    python -m simulator inject line-1 motor-2 bearing_wear --severity 0.9
    python -m simulator clear line-1 motor-2
    python -m simulator status
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import signal
import sys
from typing import Sequence

import httpx
import uvicorn

from simulator.api import create_control_app
from simulator.config import SimulatorSettings
from simulator.factory import FactorySimulator
from simulator.models import FaultType
from simulator.mqtt_publisher import (
    ConsoleDryRunPublisher,
    HttpBridgePublisher,
    MqttTelemetryPublisher,
    TelemetryPublisher,
)

logger = logging.getLogger("simulator")


def _configure_logging(verbose: bool) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
        datefmt="%H:%M:%S",
    )


async def _interactive_repl(simulator: FactorySimulator, stop_event: asyncio.Event) -> None:
    """Optional stdin command loop for live fault injection during a local run."""
    help_text = (
        "\nInteractive commands:\n"
        "  inject <line-id> <motor-id> <fault_type> [severity]\n"
        "  clear <line-id> <motor-id> | clear all\n"
        "  status\n"
        "  quit\n"
        f"  Fault types: {', '.join(f.value for f in FaultType)}\n"
    )
    print(help_text, flush=True)
    loop = asyncio.get_running_loop()

    while not stop_event.is_set():
        try:
            line = await loop.run_in_executor(None, sys.stdin.readline)
        except Exception:
            break
        if not line:
            break
        parts = line.strip().split()
        if not parts:
            continue

        cmd = parts[0].lower()
        if cmd in {"quit", "exit"}:
            stop_event.set()
            break
        if cmd == "help":
            print(help_text, flush=True)
        elif cmd == "status":
            for node in simulator.list_statuses():
                fault = node.active_fault.fault_type.value
                tel = node.latest_telemetry or {}
                print(
                    f"  {node.node_id:<16} fault={fault:<15} "
                    f"rpm={tel.get('rpm', '-')} temp={tel.get('temperature_c', '-')}C "
                    f"curr={tel.get('current_a', '-')}A vib={tel.get('vibration_rms', '-')} "
                    f"msgs={node.messages_published}",
                    flush=True,
                )
        elif cmd == "inject" and len(parts) >= 4:
            line_id, motor_id, raw_fault = parts[1], parts[2], parts[3]
            sev = float(parts[4]) if len(parts) >= 5 else 0.8
            try:
                fault = FaultType(raw_fault)
                simulator.inject_fault(line_id, motor_id, fault, severity=sev)
                print(f"Injected {fault.value} on {line_id}/{motor_id} (severity={sev})", flush=True)
            except (ValueError, KeyError) as exc:
                print(f"Error: {exc}", flush=True)
        elif cmd == "clear" and len(parts) >= 2:
            if parts[1].lower() == "all":
                cleared = simulator.clear_all_faults()
                print(f"Cleared {cleared} active fault(s)", flush=True)
            elif len(parts) >= 3:
                try:
                    simulator.clear_fault(parts[1], parts[2])
                    print(f"Cleared fault on {parts[1]}/{parts[2]}", flush=True)
                except KeyError as exc:
                    print(f"Error: {exc}", flush=True)
            else:
                print("Usage: clear <line-id> <motor-id> | clear all", flush=True)
        else:
            print("Unknown command. Type 'help' for usage.", flush=True)


async def _run_simulator_async(args: argparse.Namespace) -> int:
    settings = SimulatorSettings(
        mqtt_host=args.mqtt_host,
        mqtt_port=args.mqtt_port,
        mqtt_qos=args.qos,
        publish_interval_s=args.interval,
        api_host=args.api_host,
        api_port=args.api_port,
    )

    publisher: TelemetryPublisher
    if args.dry_run:
        publisher = ConsoleDryRunPublisher()
    elif args.backend_url:
        publisher = HttpBridgePublisher(args.backend_url)
    else:
        publisher = MqttTelemetryPublisher(
            host=settings.mqtt_host,
            port=settings.mqtt_port,
            qos=settings.mqtt_qos,
        )

    simulator = FactorySimulator(settings=settings, publisher=publisher)
    app = create_control_app(simulator)

    stop_event = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop_event.set)
        except NotImplementedError:
            # Windows ProactorEventLoop may not support add_signal_handler.
            pass

    uv_config = uvicorn.Config(
        app=app,
        host=settings.api_host,
        port=settings.api_port,
        log_level="warning",
    )
    server = uvicorn.Server(uv_config)

    logger.info(
        "Simulator control API listening on http://%s:%s",
        settings.api_host,
        settings.api_port,
    )

    async def _watch_stop() -> None:
        await stop_event.wait()
        server.should_exit = True

    tasks: list[asyncio.Task[object]] = [
        asyncio.create_task(simulator.run(stop_event), name="factory-sim"),
        asyncio.create_task(server.serve(), name="control-api"),
        asyncio.create_task(_watch_stop(), name="stop-watcher"),
    ]
    if args.interactive:
        tasks.append(asyncio.create_task(_interactive_repl(simulator, stop_event), name="repl"))

    try:
        await asyncio.gather(*tasks)
    except (KeyboardInterrupt, asyncio.CancelledError):
        stop_event.set()
    return 0


def _handle_remote_command(args: argparse.Namespace) -> int:
    base_url = args.api_url.rstrip("/")
    try:
        with httpx.Client(base_url=base_url, timeout=5.0) as client:
            if args.command == "status":
                resp = client.get("/nodes")
                resp.raise_for_status()
                nodes = resp.json()
                for n in nodes:
                    fault = n["active_fault"]["fault_type"]
                    tel = n.get("latest_telemetry") or {}
                    print(
                        f"{n['node_id']:<16} fault={fault:<15} "
                        f"rpm={tel.get('rpm', '-'):<8} "
                        f"temp={tel.get('temperature_c', '-'):<7} "
                        f"curr={tel.get('current_a', '-'):<7} "
                        f"vib_rms={tel.get('vibration_rms', '-'):<8} "
                        f"msgs={n['messages_published']}"
                    )
                return 0

            if args.command == "inject":
                payload = {
                    "line_id": args.line_id,
                    "motor_id": args.motor_id,
                    "fault_type": args.fault_type,
                    "severity": args.severity,
                    "duration_s": args.duration,
                }
                resp = client.post("/faults/inject", json=payload)
                resp.raise_for_status()
                print(json.dumps(resp.json(), indent=2))
                return 0

            if args.command == "clear":
                if args.all:
                    payload = {"clear_all": True}
                else:
                    payload = {
                        "line_id": args.line_id,
                        "motor_id": args.motor_id,
                        "clear_all": False,
                    }
                resp = client.post("/faults/clear", json=payload)
                resp.raise_for_status()
                print(json.dumps(resp.json(), indent=2))
                return 0
    except httpx.HTTPError as exc:
        print(f"Control API request failed ({base_url}): {exc}", file=sys.stderr)
        return 1
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m simulator",
        description="IIoT 12-node factory simulator & fault injection CLI",
    )
    parser.add_argument("-v", "--verbose", action="store_true", help="Enable debug logging")
    sub = parser.add_subparsers(dest="command", required=True)

    run_p = sub.add_parser("run", help="Start the 12-node factory simulator")
    run_p.add_argument("--mqtt-host", default=SimulatorSettings.mqtt_host)
    run_p.add_argument("--mqtt-port", type=int, default=SimulatorSettings.mqtt_port)
    run_p.add_argument("--qos", type=int, choices=[0, 1], default=SimulatorSettings.mqtt_qos)
    run_p.add_argument("--interval", type=float, default=SimulatorSettings.publish_interval_s)
    run_p.add_argument("--api-host", default=SimulatorSettings.api_host)
    run_p.add_argument("--api-port", type=int, default=SimulatorSettings.api_port)
    run_p.add_argument("--dry-run", action="store_true", help="Log telemetry instead of MQTT")
    run_p.add_argument(
        "--backend-url",
        default=None,
        help="Optional HTTP ingest URL (e.g. http://localhost:8000) when no MQTT broker is running",
    )
    run_p.add_argument("--interactive", action="store_true", help="Enable stdin fault REPL")

    api_default = f"http://localhost:{SimulatorSettings.api_port}"

    status_p = sub.add_parser("status", help="List all 12 virtual motor nodes")
    status_p.add_argument("--api-url", default=api_default)

    inj_p = sub.add_parser("inject", help="Inject a fault on a running simulator")
    inj_p.add_argument("line_id", help="e.g. line-1")
    inj_p.add_argument("motor_id", help="e.g. motor-2")
    inj_p.add_argument(
        "fault_type",
        choices=[f.value for f in FaultType if f != FaultType.HEALTHY],
    )
    inj_p.add_argument("--severity", type=float, default=0.8)
    inj_p.add_argument("--duration", type=float, default=None, help="Auto-clear after N seconds")
    inj_p.add_argument("--api-url", default=api_default)

    clr_p = sub.add_parser("clear", help="Clear fault(s) on a running simulator")
    clr_p.add_argument("line_id", nargs="?", help="e.g. line-1")
    clr_p.add_argument("motor_id", nargs="?", help="e.g. motor-2")
    clr_p.add_argument("--all", action="store_true", help="Clear all active faults")
    clr_p.add_argument("--api-url", default=api_default)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    _configure_logging(args.verbose)

    if args.command == "run":
        try:
            return asyncio.run(_run_simulator_async(args))
        except KeyboardInterrupt:
            return 0
    return _handle_remote_command(args)
