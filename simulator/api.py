"""FastAPI HTTP control API embedded in the simulator for fault injection and status.

Interview note:
- Keeping fault injection behind a small HTTP control plane (separate from MQTT
  telemetry) mirrors real OT/IT separation and lets both the CLI, the demo UI,
  and the automated evaluation harness inject/clear faults deterministically.
"""

from __future__ import annotations

from fastapi import FastAPI, HTTPException

from simulator.factory import FactorySimulator
from simulator.models import ActiveFault, FaultClearRequest, FaultInjectRequest, NodeStatus


def create_control_app(simulator: FactorySimulator) -> FastAPI:
    """Create the FastAPI control API bound to a running FactorySimulator."""
    app = FastAPI(
        title="IIoT Factory Simulator Control API",
        version="0.1.0",
        description="Control plane for injecting/clearing simulated motor faults.",
    )

    @app.get("/health")
    def health() -> dict[str, object]:
        return {
            "status": "ok",
            "node_count": len(simulator.nodes),
            "mqtt_connected": simulator.publisher.connected,
            "publish_interval_s": simulator.settings.publish_interval_s,
        }

    @app.get("/nodes", response_model=list[NodeStatus])
    def list_nodes() -> list[NodeStatus]:
        return simulator.list_statuses()

    @app.post("/faults/inject", response_model=ActiveFault)
    def inject_fault(request: FaultInjectRequest) -> ActiveFault:
        try:
            return simulator.inject_fault(
                line_id=request.line_id,
                motor_id=request.motor_id,
                fault_type=request.fault_type,
                severity=request.severity,
                duration_s=request.duration_s,
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/faults/clear")
    def clear_faults(request: FaultClearRequest) -> dict[str, object]:
        if request.clear_all:
            cleared = simulator.clear_all_faults()
            return {"cleared_count": cleared}

        if not request.line_id or not request.motor_id:
            raise HTTPException(
                status_code=400,
                detail="Provide line_id and motor_id, or set clear_all=true.",
            )
        try:
            state = simulator.clear_fault(request.line_id, request.motor_id)
            return {"node_id": f"{request.line_id}/{request.motor_id}", "active_fault": state}
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    return app
