import { lazy, Suspense } from "react";
import { Activity, AlertTriangle, CheckCircle2, Cpu } from "lucide-react";
import { cn } from "../lib/utils";
import { LINE_METADATA, type MotorHealthStatus, type MotorSnapshot } from "../types/iiot";
import { Panel, PanelBody, PanelHeader, Skeleton, StatusBadge } from "./ui/primitives";

interface FactoryOverviewProps {
  motors: MotorSnapshot[];
  /** Nodes that have reported recently; others render as offline. */
  onlineNodeIds: ReadonlySet<string>;
  loading: boolean;
  paused?: boolean;
  onSelectMotor: (lineId: string, motorId: string) => void;
}

const FactoryDigitalTwin3D = lazy(() =>
  import("./FactoryDigitalTwin3D").then((m) => ({ default: m.FactoryDigitalTwin3D }))
);

const TILE_BORDER_BY_STATUS: Record<MotorHealthStatus, string> = {
  healthy: "border-[#BBDDEA] hover:border-[#06B6D4]",
  warning: "border-[#F59E0B]/75 hover:border-[#F59E0B]",
  critical: "border-[#EF4444]/85 hover:border-[#EF4444]",
};

const SCORE_TEXT_BY_STATUS: Record<MotorHealthStatus, string> = {
  healthy: "text-[#047857]",
  warning: "text-[#B45309]",
  critical: "text-[#DC2626]",
};

const BAR_BY_STATUS: Record<MotorHealthStatus, string> = {
  healthy: "bg-[#10B981]",
  warning: "bg-[#F59E0B]",
  critical: "bg-[#EF4444]",
};

export function FactoryOverview({
  motors,
  onlineNodeIds,
  loading,
  paused = false,
  onSelectMotor,
}: FactoryOverviewProps) {
  if (loading && motors.length === 0) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-80 w-full rounded-md" />
        {[1, 2, 3].map((lineIdx) => (
          <Panel key={lineIdx}>
            <PanelHeader>
              <Skeleton className="h-4 w-40" />
              <Skeleton className="h-4 w-20" />
            </PanelHeader>
            <PanelBody>
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
                {[1, 2, 3, 4].map((mIdx) => (
                  <Skeleton key={mIdx} className="h-36 w-full" />
                ))}
              </div>
            </PanelBody>
          </Panel>
        ))}
      </div>
    );
  }

  if (motors.length === 0) {
    return (
      <Panel>
        <PanelBody className="flex flex-col items-center justify-center py-12 text-center">
          <Cpu className="mb-3 h-8 w-8 text-[#4A6E92]" aria-hidden="true" />
          <p className="text-sm font-medium text-[#0A3566]">
            No factory nodes discovered
          </p>
          <p className="mt-1 text-xs text-[#4A6E92]">
            Start the backend and 12-node simulator to stream conveyor motor telemetry.
          </p>
        </PanelBody>
      </Panel>
    );
  }

  const lineIds = ["line-1", "line-2", "line-3"];

  return (
    <div className="space-y-4" data-testid="factory-overview">
      <Suspense fallback={<Skeleton className="h-[360px] w-full rounded-md" />}>
        <FactoryDigitalTwin3D
          motors={motors}
          paused={paused}
          onSelectMotor={onSelectMotor}
        />
      </Suspense>

      {lineIds.map((lineId) => {
        const lineMotors = motors.filter((m) => m.line_id === lineId);
        const meta = LINE_METADATA[lineId] ?? { title: lineId, role: "Conveyor" };
        const alertCount = lineMotors.filter(
          (m) => onlineNodeIds.has(m.node_id) && m.status !== "healthy"
        ).length;
        const onlineLineMotors = lineMotors.filter((m) => onlineNodeIds.has(m.node_id));
        const avgHealth =
          onlineLineMotors.length > 0
            ? onlineLineMotors.reduce((acc, m) => acc + m.health_score, 0) /
              onlineLineMotors.length
            : null;

        return (
          <Panel key={lineId} data-testid={`line-card-${lineId}`}>
            <PanelHeader>
              <div className="flex items-center gap-3">
                <h2 className="font-display text-xs font-semibold tracking-wide text-[#0A3566] sm:text-sm">
                  {meta.title}
                </h2>
                <span className="text-xs text-[#4A6E92]">{meta.role}</span>
              </div>
              <div className="flex items-center gap-3">
                <span className="font-mono text-xs text-[#1F4E82] tabular-nums">
                  Avg {avgHealth === null ? "—" : `${avgHealth.toFixed(1)}%`}
                </span>
                {alertCount > 0 ? (
                  <StatusBadge
                    tone={
                      onlineLineMotors.some((m) => m.status === "critical")
                        ? "critical"
                        : "warning"
                    }
                  >
                    <AlertTriangle className="h-3 w-3" aria-hidden="true" />
                    {alertCount} flagged
                  </StatusBadge>
                ) : (
                  <StatusBadge tone="healthy">
                    <CheckCircle2 className="h-3 w-3" aria-hidden="true" />
                    All nominal
                  </StatusBadge>
                )}
              </div>
            </PanelHeader>

            <PanelBody>
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
                {lineMotors.map((motor) => {
                  const hasTelemetry = motor.last_seen !== null;
                  const isOnline = onlineNodeIds.has(motor.node_id);
                  // A motor that has gone quiet must not keep pulsing or showing a stale "healthy".
                  const pulsing =
                    isOnline &&
                    (motor.status !== "healthy" || motor.active_alert_id !== null);

                  return (
                    <button
                      key={motor.node_id}
                      type="button"
                      data-testid={`motor-tile-${motor.line_id}-${motor.motor_id}`}
                      onClick={() => onSelectMotor(motor.line_id, motor.motor_id)}
                      aria-label={
                        isOnline
                          ? `Inspect ${motor.node_id}, health ${motor.health_score.toFixed(0)} percent, status ${motor.status}`
                          : `Inspect ${motor.node_id}, offline`
                      }
                      className={cn(
                        "tile-3d group flex cursor-pointer flex-col justify-between rounded-md border p-3 text-left focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#06B6D4]",
                        isOnline
                          ? TILE_BORDER_BY_STATUS[motor.status]
                          : "border-dashed border-[#9CCBDD] opacity-80",
                        pulsing &&
                          (motor.status === "critical"
                            ? "pulse-critical"
                            : "pulse-warning")
                      )}
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div>
                          <div className="flex items-center gap-1.5">
                            <span
                              className={cn(
                                "h-2 w-2 rounded-full",
                                isOnline
                                  ? BAR_BY_STATUS[motor.status]
                                  : "bg-[#7C9BB8]"
                              )}
                              aria-hidden="true"
                            />
                            <span className="text-xs font-semibold text-[#0A3566] group-hover:text-[#0E7490]">
                              {motor.motor_id}
                            </span>
                          </div>
                          <span className="mt-0.5 block font-mono text-[11px] text-[#4A6E92]">
                            {motor.node_id}
                          </span>
                        </div>

                        <div className="text-right">
                          <span
                            className={cn(
                              "font-mono text-lg font-bold leading-none tabular-nums",
                              isOnline ? SCORE_TEXT_BY_STATUS[motor.status] : "text-[#7C9BB8]"
                            )}
                          >
                            {isOnline ? motor.health_score.toFixed(0) : "—"}
                          </span>
                          <span className="block text-[10px] text-[#4A6E92]">
                            {isOnline ? motor.status : hasTelemetry ? "offline" : "waiting"}
                          </span>
                        </div>
                      </div>

                      <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-[#D3EBF4]">
                        <div
                          className={cn(
                            "h-full transition-all duration-300",
                            BAR_BY_STATUS[motor.status]
                          )}
                          style={{
                            width: `${isOnline ? Math.max(4, Math.min(100, motor.health_score)) : 0}%`,
                          }}
                        />
                      </div>

                      {isOnline ? (
                        <div className="mt-3 grid grid-cols-2 gap-x-3 gap-y-1.5 border-t border-[#BBDDEA] pt-2.5 font-mono text-[11px] tabular-nums">
                          <div className="flex justify-between">
                            <span className="text-[#4A6E92]">RPM</span>
                            <span className="text-[#0A3566]">
                              {motor.rpm?.toFixed(0) ?? "-"}
                            </span>
                          </div>
                          <div className="flex justify-between">
                            <span className="text-[#4A6E92]">Temp</span>
                            <span className="text-[#0A3566]">
                              {motor.temperature_c?.toFixed(1) ?? "-"}°C
                            </span>
                          </div>
                          <div className="flex justify-between">
                            <span className="text-[#4A6E92]">Vib</span>
                            <span className="text-[#0A3566]">
                              {motor.vibration_rms?.toFixed(2) ?? "-"}
                            </span>
                          </div>
                          <div className="flex justify-between">
                            <span className="text-[#4A6E92]">Curr</span>
                            <span className="text-[#0A3566]">
                              {motor.current_a?.toFixed(1) ?? "-"}A
                            </span>
                          </div>
                        </div>
                      ) : (
                        <div className="mt-3 flex items-center gap-1.5 border-t border-[#BBDDEA] pt-2.5 text-[11px] text-[#4A6E92]">
                          <Activity className="h-3 w-3" aria-hidden="true" />
                          <span>
                            {hasTelemetry ? "No frames — check simulator/MQTT" : "Awaiting telemetry frame"}
                          </span>
                        </div>
                      )}
                    </button>
                  );
                })}
              </div>
            </PanelBody>
          </Panel>
        );
      })}
    </div>
  );
}
