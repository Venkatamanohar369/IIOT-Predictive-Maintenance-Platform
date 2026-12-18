"""Export deterministic healthy-to-fault motor telemetry slices to CSV.

Designed for academic reports, MATLAB/Excel plotting, and offline notebooks
without requiring a running MQTT broker or Docker stack.

Usage:
    python -m backend.scripts.export_sample_csv --node line-1/motor-2 --fault misalignment
"""

from __future__ import annotations

import argparse
import csv
from datetime import datetime, timedelta, timezone
from pathlib import Path

from backend.ml.detector import AnomalyDetector
from backend.models import TelemetryIn
from simulator.config import build_factory_topology
from simulator.models import ActiveFault, FaultType
from simulator.signal_generator import SignalGenerator


def export_telemetry_csv(
    output_path: str | Path = "docs/sample_telemetry.csv",
    *,
    node_id: str = "line-1/motor-2",
    fault_type: FaultType = FaultType.MISALIGNMENT,
    severity: float = 0.85,
    warmup_ticks: int = 10,
    fault_ticks: int = 30,
    seed: int = 2026,
) -> int:
    """Simulate warmup + fault progression for one motor and write CSV rows."""
    baselines = {b.node_id: b for b in build_factory_topology()}
    baseline = baselines.get(node_id)
    if baseline is None:
        valid = ", ".join(sorted(baselines))
        raise ValueError(f"Unknown node_id '{node_id}'. Choose one of: {valid}")

    detector = AnomalyDetector(
        warning_threshold=70.0,
        critical_threshold=40.0,
        window_frames=6,
        model_path=None,
    )
    gen = SignalGenerator(baseline=baseline, seed=seed)
    start_ts = datetime(2026, 6, 1, tzinfo=timezone.utc)

    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)

    rows_written = 0
    total_ticks = max(0, warmup_ticks) + max(0, fault_ticks)

    with target.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(
            fh,
            fieldnames=[
                "tick",
                "elapsed_s",
                "timestamp",
                "node_id",
                "fault_mode",
                "severity",
                "rpm",
                "temperature_c",
                "current_a",
                "vibration_rms",
                "vibration_peak",
                "health_score",
                "status",
                "top_reasons",
            ],
        )
        writer.writeheader()

        for tick in range(total_ticks):
            in_fault = tick >= max(0, warmup_ticks) and fault_type != FaultType.HEALTHY
            active = ActiveFault(fault_type=fault_type, severity=severity) if in_fault else ActiveFault()
            fault_elapsed = ((tick - warmup_ticks + 1) * 0.5) if in_fault else 0.0
            ts = start_ts + timedelta(milliseconds=500 * tick)

            frame = gen.generate_frame(active, fault_elapsed_s=fault_elapsed)
            t_in = TelemetryIn(
                timestamp=ts,
                line_id=baseline.line_id,
                motor_id=baseline.motor_id,
                node_id=baseline.node_id,
                rpm=frame.rpm,
                temperature_c=frame.temperature_c,
                current_a=frame.current_a,
                vibration_rms=frame.vibration_rms,
                vibration_peak=frame.vibration_peak,
                sample_rate_hz=gen.sample_rate_hz,
                vibration_waveform=frame.vibration_waveform,
            )
            result = detector.score_frame(t_in)
            writer.writerow(
                {
                    "tick": tick,
                    "elapsed_s": round(tick * 0.5, 2),
                    "timestamp": ts.isoformat(),
                    "node_id": baseline.node_id,
                    "fault_mode": active.fault_type.value,
                    "severity": active.severity if in_fault else 0.0,
                    "rpm": t_in.rpm,
                    "temperature_c": t_in.temperature_c,
                    "current_a": t_in.current_a,
                    "vibration_rms": t_in.vibration_rms,
                    "vibration_peak": t_in.vibration_peak,
                    "health_score": round(result.health_score, 2),
                    "status": result.status.value,
                    "top_reasons": "; ".join(result.top_reasons),
                }
            )
            rows_written += 1

    return rows_written


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Export deterministic motor telemetry and health scores to CSV"
    )
    parser.add_argument("--node", default="line-1/motor-2", help="Target motor node (e.g. line-1/motor-2)")
    parser.add_argument(
        "--fault",
        default=FaultType.MISALIGNMENT.value,
        choices=[f.value for f in FaultType],
        help="Fault mode to inject after warmup",
    )
    parser.add_argument("--severity", type=float, default=0.85, help="Fault severity (0.0-1.0)")
    parser.add_argument("--warmup-ticks", type=int, default=10, help="Healthy warmup ticks (0.5s each)")
    parser.add_argument("--fault-ticks", type=int, default=30, help="Fault progression ticks (0.5s each)")
    parser.add_argument("--seed", type=int, default=2026, help="Deterministic RNG seed")
    parser.add_argument("--output", default="docs/sample_telemetry.csv", help="Output CSV path")
    args = parser.parse_args()

    count = export_telemetry_csv(
        output_path=args.output,
        node_id=args.node,
        fault_type=FaultType(args.fault),
        severity=args.severity,
        warmup_ticks=args.warmup_ticks,
        fault_ticks=args.fault_ticks,
        seed=args.seed,
    )
    print(f"Exported {count} telemetry rows for {args.node} ({args.fault}) -> {args.output}")


if __name__ == "__main__":
    main()
