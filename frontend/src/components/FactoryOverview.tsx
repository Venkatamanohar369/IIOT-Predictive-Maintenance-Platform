import { Activity, AlertTriangle, CheckCircle2, Cpu } from "lucide-react";
import { cn } from "../lib/utils";
import { LINE_METADATA, type MotorHealthStatus, type MotorSnapshot } from "../types/iiot";
import { FactoryDigitalTwin3D } from "./FactoryDigitalTwin3D";
import { Panel, PanelBody, PanelHeader, Skeleton, StatusBadge } from "./ui/primitives";

interface FactoryOverviewProps {
  motors: MotorSnapshot[];
  loading: boolean;
  paused?: boolean;
  onSelectMotor: (lineId: string, motorId: string) => void;
}

const TILE_BORDER_BY_STATUS: Record<MotorHealthStatus, string> = {
  healthy: "border-[#263142] hover:border-[#10B981]/65",
  warning: "border-[#F59E0B]/75 pulse-warning hover:border-[#F59E0B]",
  critical: "border-[#EF4444]/85 pulse-critical hover:border-[#EF4444]",
};

const SCORE_TEXT_BY_STATUS: Record<MotorHealthStatus, string> = {
  healthy: "text-[#34D399]",
  warning: "text-[#FBBF24]",
  critical: "text-[#F87171]",
};

const BAR_BY_STATUS: Record<MotorHealthStatus, string> = {
  healthy: "bg-[#10B981]",
  warning: "bg-[#F59E0B]",
  critical: "bg-[#EF4444]",
};

export function FactoryOverview({
  motors,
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
          <Cpu className="mb-3 h-8 w-8 text-[#94A3B8]" aria-hidden="true" />
          <p className="text-sm font-medium text-[#F8FAFC]">
            No factory nodes discovered
          </p>
          <p className="mt-1 text-xs text-[#94A3B8]">
            Start the backend and 12-node simulator to stream conveyor motor telemetry.
          </p>
        </PanelBody>
      </Panel>
    );
  }

  const lineIds = ["line-1", "line-2", "line-3"];

  return (
    <div className="space-y-4" data-testid="factory-overview">
      <FactoryDigitalTwin3D
        motors={motors}
        paused={paused}
        onSelectMotor={onSelectMotor}
      />

      {lineIds.map((lineId) => {
        const lineMotors = motors.filter((m) => m.line_id === lineId);
        const meta = LINE_METADATA[lineId] ?? { title: lineId, role: "Conveyor" };
        const alertCount = lineMotors.filter((m) => m.status !== "healthy").length;
        const avgHealth =
          lineMotors.length > 0
            ? lineMotors.reduce((acc, m) => acc + m.health_score, 0) / lineMotors.length
            : 100;

        return (
          <Panel key={lineId} data-testid={`line-card-${lineId}`}>
            <PanelHeader>
              <div className="flex items-center gap-3">
                <h2 className="font-display text-xs font-semibold tracking-wide text-[#F8FAFC] sm:text-sm">
                  {meta.title}
                </h2>
                <span className="text-xs text-[#94A3B8]">{meta.role}</span>
              </div>
              <div className="flex items-center gap-3">
                <span className="font-mono text-xs text-[#CBD5E1] tabular-nums">
                  Avg {avgHealth.toFixed(1)}%
                </span>
                {alertCount > 0 ? (
                  <StatusBadge
                    tone={
                      lineMotors.some((m) => m.status === "critical")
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
                  const pulsing =
                    motor.status !== "healthy" || motor.active_alert_id !== null;

                  return (
                    <button
                      key={motor.node_id}
                      type="button"
                      data-testid={`motor-tile-${motor.line_id}-${motor.motor_id}`}
                      onClick={() => onSelectMotor(motor.line_id, motor.motor_id)}
                      aria-label={`Inspect ${motor.node_id}, health ${motor.health_score.toFixed(0)} percent, status ${motor.status}`}
                      className={cn(
                        "tile-3d group flex cursor-pointer flex-col justify-between rounded-md border p-3 text-left focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#06B6D4]",
                        TILE_BORDER_BY_STATUS[motor.status],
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
                                hasTelemetry
                                  ? BAR_BY_STATUS[motor.status]
                                  : "bg-[#64748B]"
                              )}
                              aria-hidden="true"
                            />
                            <span className="text-xs font-semibold text-[#F8FAFC] group-hover:text-[#22D3EE]">
                              {motor.motor_id}
                            </span>
                          </div>
                          <span className="mt-0.5 block font-mono text-[11px] text-[#94A3B8]">
                            {motor.node_id}
                          </span>
                        </div>

                        <div className="text-right">
                          <span
                            className={cn(
                              "font-mono text-lg font-bold leading-none tabular-nums",
                              SCORE_TEXT_BY_STATUS[motor.status]
                            )}
                          >
                            {motor.health_score.toFixed(0)}
                          </span>
                          <span className="block text-[10px] text-[#94A3B8]">
                            {motor.status}
                          </span>
                        </div>
                      </div>

                      <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-[#07090D]">
                        <div
                          className={cn(
                            "h-full transition-all duration-300",
                            BAR_BY_STATUS[motor.status]
                          )}
                          style={{
                            width: `${Math.max(4, Math.min(100, motor.health_score))}%`,
                          }}
                        />
                      </div>

                      {hasTelemetry ? (
                        <div className="mt-3 grid grid-cols-2 gap-x-3 gap-y-1.5 border-t border-[#263142] pt-2.5 font-mono text-[11px] tabular-nums">
                          <div className="flex justify-between">
                            <span className="text-[#94A3B8]">RPM</span>
                            <span className="text-[#F8FAFC]">
                              {motor.rpm?.toFixed(0) ?? "-"}
                            </span>
                          </div>
                          <div className="flex justify-between">
                            <span className="text-[#94A3B8]">Temp</span>
                            <span className="text-[#F8FAFC]">
                              {motor.temperature_c?.toFixed(1) ?? "-"}°C
                            </span>
                          </div>
                          <div className="flex justify-between">
                            <span className="text-[#94A3B8]">Vib</span>
                            <span className="text-[#F8FAFC]">
                              {motor.vibration_rms?.toFixed(2) ?? "-"}
                            </span>
                          </div>
                          <div className="flex justify-between">
                            <span className="text-[#94A3B8]">Curr</span>
                            <span className="text-[#F8FAFC]">
                              {motor.current_a?.toFixed(1) ?? "-"}A
                            </span>
                          </div>
                        </div>
                      ) : (
                        <div className="mt-3 flex items-center gap-1.5 border-t border-[#263142] pt-2.5 text-[11px] text-[#94A3B8]">
                          <Activity className="h-3 w-3" aria-hidden="true" />
                          <span>Awaiting telemetry frame</span>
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
