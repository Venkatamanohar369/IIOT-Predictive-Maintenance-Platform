"""Factory orchestrator managing all 12 virtual motor nodes in one process."""

from __future__ import annotations

import asyncio
import logging

from simulator.config import SimulatorSettings, build_factory_topology
from simulator.models import ActiveFault, FaultType, NodeStatus
from simulator.mqtt_publisher import TelemetryPublisher
from simulator.node import MotorNode

logger = logging.getLogger(__name__)


class FactorySimulator:
    """Coordinates 3 conveyor lines x 4 motors (12 nodes) in a single process."""

    def __init__(
        self,
        settings: SimulatorSettings,
        publisher: TelemetryPublisher,
    ) -> None:
        self.settings = settings
        self.publisher = publisher
        baselines = build_factory_topology()
        self.nodes: dict[str, MotorNode] = {}
        for idx, baseline in enumerate(baselines):
            node_seed = (
                settings.random_seed + idx if settings.random_seed is not None else None
            )
            self.nodes[baseline.node_id] = MotorNode(
                baseline=baseline,
                sample_rate_hz=settings.sample_rate_hz,
                waveform_samples=settings.waveform_samples,
                seed=node_seed,
            )

    def get_node(self, line_id: str, motor_id: str) -> MotorNode:
        node_id = f"{line_id}/{motor_id}"
        if node_id not in self.nodes:
            raise KeyError(f"Unknown motor node: {node_id}")
        return self.nodes[node_id]

    def inject_fault(
        self,
        line_id: str,
        motor_id: str,
        fault_type: FaultType,
        severity: float = 0.8,
        duration_s: float | None = None,
    ) -> ActiveFault:
        node = self.get_node(line_id, motor_id)
        active = node.inject_fault(fault_type=fault_type, severity=severity, duration_s=duration_s)
        logger.warning(
            "Fault updated on %s/%s -> %s (severity=%.2f, duration=%s)",
            line_id,
            motor_id,
            fault_type.value,
            severity,
            duration_s,
        )
        return active

    def clear_fault(self, line_id: str, motor_id: str) -> ActiveFault:
        return self.inject_fault(line_id, motor_id, FaultType.HEALTHY)

    def clear_all_faults(self) -> int:
        count = 0
        for node in self.nodes.values():
            if node.status().active_fault.fault_type != FaultType.HEALTHY:
                node.clear_fault()
                count += 1
        logger.info("Cleared faults on %d motor(s)", count)
        return count

    def list_statuses(self) -> list[NodeStatus]:
        return [node.status() for node in self.nodes.values()]

    async def run(self, stop_event: asyncio.Event) -> None:
        """Spawn 12 concurrent 500ms motor tasks inside this single process."""
        self.publisher.start()
        node_list = list(self.nodes.values())
        stagger_step = self.settings.publish_interval_s / max(1, len(node_list))

        tasks = [
            asyncio.create_task(
                node.run_loop(
                    interval_s=self.settings.publish_interval_s,
                    on_telemetry=self.publisher.publish,
                    stop_event=stop_event,
                    initial_delay_s=idx * stagger_step,
                ),
                name=f"motor-node-{node.baseline.node_id}",
            )
            for idx, node in enumerate(node_list)
        ]

        logger.info(
            "Started %d virtual motor nodes publishing every %.0fms",
            len(tasks),
            self.settings.publish_interval_s * 1000,
        )
        try:
            await stop_event.wait()
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            self.publisher.stop()
            logger.info("Factory simulator stopped cleanly")
