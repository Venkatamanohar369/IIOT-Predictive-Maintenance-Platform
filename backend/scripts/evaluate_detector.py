"""100-fault evaluation benchmark measuring detection rate, FPR, and mean latency.

Runs 100 randomized fault-injection trials across all 12 virtual motors and
all 4 fault modes (`bearing_wear`, `overheating`, `misalignment`, `sudden_failure`),
plus a healthy steady-state sweep to measure false positive rate (FPR).

Usage:
    python -m backend.scripts.evaluate_detector --trials 100
"""

from __future__ import annotations

import argparse
import json
import random
import statistics
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from backend.ml.alert_engine import AntiFlappingAlertEngine
from backend.ml.detector import AnomalyDetector
from backend.ml.features import SlidingWindowFeatureExtractor
from backend.models import TelemetryIn
from backend.sqlite_store import SqliteStore
from simulator.config import build_factory_topology
from simulator.models import ActiveFault, FaultType
from simulator.signal_generator import SignalGenerator

FAULT_MODES: tuple[FaultType, ...] = (
    FaultType.BEARING_WEAR,
    FaultType.OVERHEATING,
    FaultType.MISALIGNMENT,
    FaultType.SUDDEN_FAILURE,
)


@dataclass(frozen=True)
class TrialOutcome:
    node_id: str
    fault_type: str
    severity: float
    detected: bool
    latency_s: float | None


def _to_telemetry(gen: SignalGenerator, fault: ActiveFault, ts: datetime, elapsed_s: float) -> TelemetryIn:
    frame = gen.generate_frame(fault, fault_elapsed_s=elapsed_s)
    return TelemetryIn(
        timestamp=ts,
        line_id=gen.baseline.line_id,
        motor_id=gen.baseline.motor_id,
        node_id=gen.baseline.node_id,
        rpm=frame.rpm,
        temperature_c=frame.temperature_c,
        current_a=frame.current_a,
        vibration_rms=frame.vibration_rms,
        vibration_peak=frame.vibration_peak,
        sample_rate_hz=gen.sample_rate_hz,
        vibration_waveform=frame.vibration_waveform,
    )


def run_evaluation(
    trials: int = 100,
    healthy_ticks_per_motor: int = 120,
    fault_horizon_ticks: int = 60,
    seed: int = 2026,
    output_json: str | None = "docs/evaluation_results.json",
) -> dict[str, object]:
    """Run healthy FPR sweep + N random fault trials and return aggregate metrics."""
    rng = random.Random(seed)
    baselines = build_factory_topology()

    # Train one Isolation Forest once using production defaults.
    base_detector = AnomalyDetector(
        warning_threshold=70.0,
        critical_threshold=40.0,
        window_frames=6,
        model_path=None,
    )

    # --- Part 1: Healthy False Positive Rate (FPR) across all 12 motors ---
    healthy_store = SqliteStore(":memory:")
    healthy_engine = AntiFlappingAlertEngine(
        sqlite_store=healthy_store,
        consecutive_windows=4,
        warning_threshold=70.0,
        critical_threshold=40.0,
    )
    base_detector.extractor = SlidingWindowFeatureExtractor(window_frames=6)

    total_healthy_windows = 0
    false_positive_windows = 0
    false_positive_alerts = 0
    now = datetime(2026, 6, 1, tzinfo=timezone.utc)

    for b_idx, baseline in enumerate(baselines):
        gen = SignalGenerator(baseline=baseline, seed=seed + b_idx)
        for tick in range(healthy_ticks_per_motor):
            ts = now + timedelta(milliseconds=500 * tick)
            t_in = _to_telemetry(gen, ActiveFault(), ts, 0.0)
            res = base_detector.score_frame(t_in)
            _, alert = healthy_engine.process(baseline.line_id, baseline.motor_id, res)
            total_healthy_windows += 1
            if res.health_score < 70.0:
                false_positive_windows += 1
            if alert is not None:
                false_positive_alerts += 1

    healthy_store.close()

    # --- Part 2: 100 Random Fault Injection Trials ---
    outcomes: list[TrialOutcome] = []

    for trial_idx in range(trials):
        baseline = rng.choice(baselines)
        fault_type = rng.choice(FAULT_MODES)
        severity = round(rng.uniform(0.55, 1.0), 2)

        store = SqliteStore(":memory:")
        engine = AntiFlappingAlertEngine(
            sqlite_store=store,
            consecutive_windows=4,
            warning_threshold=70.0,
            critical_threshold=40.0,
        )
        base_detector.extractor = SlidingWindowFeatureExtractor(window_frames=6)

        gen = SignalGenerator(baseline=baseline, seed=seed + 1000 + trial_idx)

        # Warmup 10 healthy ticks (5.0s)
        for w_tick in range(10):
            ts = now + timedelta(milliseconds=500 * w_tick)
            t_in = _to_telemetry(gen, ActiveFault(), ts, 0.0)
            res = base_detector.score_frame(t_in)
            engine.process(baseline.line_id, baseline.motor_id, res)

        # Inject fault and step up to `fault_horizon_ticks` (30.0s @ 500ms)
        fault = ActiveFault(fault_type=fault_type, severity=severity)
        detected_latency: float | None = None
        for f_tick in range(fault_horizon_ticks):
            elapsed_s = (f_tick + 1) * 0.5
            ts = now + timedelta(milliseconds=500 * (10 + f_tick))
            t_in = _to_telemetry(gen, fault, ts, elapsed_s=elapsed_s)
            res = base_detector.score_frame(t_in)
            _, alert = engine.process(baseline.line_id, baseline.motor_id, res)
            if alert is not None and detected_latency is None:
                detected_latency = round(elapsed_s, 2)
                break

        store.close()
        outcomes.append(
            TrialOutcome(
                node_id=baseline.node_id,
                fault_type=fault_type.value,
                severity=severity,
                detected=detected_latency is not None,
                latency_s=detected_latency,
            )
        )

    detected_trials = [o for o in outcomes if o.detected]
    latencies = [o.latency_s for o in detected_trials if o.latency_s is not None]

    by_fault: dict[str, dict[str, object]] = {}
    for ft in FAULT_MODES:
        subset = [o for o in outcomes if o.fault_type == ft.value]
        sub_det = [o for o in subset if o.detected]
        sub_lat = [o.latency_s for o in sub_det if o.latency_s is not None]
        by_fault[ft.value] = {
            "trials": len(subset),
            "detected": len(sub_det),
            "detection_rate_pct": round((len(sub_det) / len(subset)) * 100.0, 2) if subset else 0.0,
            "mean_latency_s": round(statistics.mean(sub_lat), 2) if sub_lat else None,
        }

    sorted_lat = sorted(latencies)
    p95_idx = min(len(sorted_lat) - 1, int(0.95 * len(sorted_lat))) if sorted_lat else 0

    report: dict[str, object] = {
        "trials": trials,
        "healthy_windows_evaluated": total_healthy_windows,
        "false_positive_windows": false_positive_windows,
        "false_positive_alerts": false_positive_alerts,
        "window_fpr_pct": round((false_positive_windows / total_healthy_windows) * 100.0, 3),
        "alert_fpr_pct": round((false_positive_alerts / total_healthy_windows) * 100.0, 3),
        "detected_count": len(detected_trials),
        "detection_rate_pct": round((len(detected_trials) / trials) * 100.0, 2),
        "mean_alert_latency_s": round(statistics.mean(latencies), 2) if latencies else None,
        "p95_alert_latency_s": round(sorted_lat[p95_idx], 2) if sorted_lat else None,
        "by_fault_type": by_fault,
    }

    if output_json:
        target = Path(output_json)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(report, indent=2), encoding="utf-8")

    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate Isolation Forest + anti-flapping detector")
    parser.add_argument("--trials", type=int, default=100)
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--output", default="docs/evaluation_results.json")
    args = parser.parse_args()

    report = run_evaluation(trials=args.trials, seed=args.seed, output_json=args.output)
    print("\n=== Predictive Maintenance Evaluation Report ===")
    print(f"Trials injected       : {report['trials']}")
    print(f"Detection rate        : {report['detection_rate_pct']}% ({report['detected_count']}/{report['trials']})")
    print(f"Healthy windows tested: {report['healthy_windows_evaluated']}")
    print(f"Alert FPR (post-N=4)  : {report['alert_fpr_pct']}% ({report['false_positive_alerts']} false alerts)")
    print(f"Window score FPR      : {report['window_fpr_pct']}%")
    print(f"Mean alert latency    : {report['mean_alert_latency_s']}s (P95: {report['p95_alert_latency_s']}s)")
    print("\nBreakdown by fault type:")
    by_fault = report["by_fault_type"]
    if isinstance(by_fault, dict):
        for name, stats in by_fault.items():
            print(
                f"  {name:<15} | {stats['detected']}/{stats['trials']} "
                f"({stats['detection_rate_pct']}%) | mean latency={stats['mean_latency_s']}s"
            )


if __name__ == "__main__":
    main()
