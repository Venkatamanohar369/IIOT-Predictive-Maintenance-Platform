import { useState } from "react";
import { Bell, Check, ShieldCheck } from "lucide-react";
import { cn } from "../lib/utils";
import type { AlertRecord } from "../types/iiot";
import { Button, Panel, PanelBody, PanelHeader, Skeleton, StatusBadge } from "./ui/primitives";

interface AlertsPanelProps {
  alerts: AlertRecord[];
  loading: boolean;
  onAcknowledge: (alertId: number) => Promise<void>;
  onSelectMotor: (lineId: string, motorId: string) => void;
}

export function AlertsPanel({
  alerts,
  loading,
  onAcknowledge,
  onSelectMotor,
}: AlertsPanelProps) {
  const [filterMode, setFilterMode] = useState<"active" | "all">("active");
  const [ackBusyId, setAckBusyId] = useState<number | null>(null);

  const visibleAlerts =
    filterMode === "active" ? alerts.filter((a) => !a.acknowledged) : alerts;

  const unackCount = alerts.filter((a) => !a.acknowledged).length;

  async function handleAck(id: number): Promise<void> {
    setAckBusyId(id);
    try {
      await onAcknowledge(id);
    } finally {
      setAckBusyId(null);
    }
  }

  return (
    <Panel data-testid="alerts-panel" role="region" aria-label="System alerts">
      <PanelHeader>
        <div className="flex items-center gap-2">
          <Bell className="h-4 w-4 text-[#06B6D4]" aria-hidden="true" />
          <h2 className="font-display text-xs font-semibold tracking-wide text-[#F8FAFC] sm:text-sm">
            Alerts
          </h2>
          {unackCount > 0 && (
            <StatusBadge
              tone="critical"
              role="status"
              aria-atomic="true"
              className="font-mono tabular-nums"
            >
              {unackCount} active
            </StatusBadge>
          )}
        </div>

        <div
          className="flex items-center rounded border border-[#263142] bg-[#07090D] p-0.5 text-[11px]"
          role="group"
          aria-label="Alert filter"
        >
          <button
            type="button"
            aria-pressed={filterMode === "active"}
            onClick={() => setFilterMode("active")}
            className={cn(
              "cursor-pointer rounded px-2 py-0.5 transition-colors",
              filterMode === "active"
                ? "bg-[#161D28] font-medium text-[#F8FAFC]"
                : "text-[#94A3B8] hover:text-[#F8FAFC]"
            )}
          >
            Active
          </button>
          <button
            type="button"
            aria-pressed={filterMode === "all"}
            onClick={() => setFilterMode("all")}
            className={cn(
              "cursor-pointer rounded px-2 py-0.5 transition-colors",
              filterMode === "all"
                ? "bg-[#161D28] font-medium text-[#F8FAFC]"
                : "text-[#94A3B8] hover:text-[#F8FAFC]"
            )}
          >
            History
          </button>
        </div>
      </PanelHeader>

      <PanelBody className="max-h-[440px] space-y-2 overflow-y-auto p-3">
        {loading && alerts.length === 0 ? (
          <div className="space-y-2">
            <Skeleton className="h-16 w-full" />
            <Skeleton className="h-16 w-full" />
          </div>
        ) : visibleAlerts.length === 0 ? (
          <div className="flex flex-col items-center justify-center py-8 text-center">
            <ShieldCheck className="mb-2 h-7 w-7 text-[#10B981]" aria-hidden="true" />
            <p className="text-xs font-medium text-[#F8FAFC]">
              {filterMode === "active"
                ? "No unacknowledged alerts"
                : "No alerts recorded yet"}
            </p>
            <p className="mt-1 text-[11px] text-[#94A3B8]">
              Alerts fire only after 4 consecutive anomalous windows to prevent flapping.
            </p>
          </div>
        ) : (
          visibleAlerts.map((alert) => (
            <div
              key={alert.id}
              data-testid={`alert-item-${alert.id}`}
              className={cn(
                "rounded border p-2.5 transition-colors",
                alert.acknowledged
                  ? "border-[#263142] bg-[#0B0F17] opacity-75"
                  : alert.severity === "critical"
                  ? "border-[#EF4444]/55 bg-[#EF4444]/10"
                  : "border-[#F59E0B]/50 bg-[#F59E0B]/10"
              )}
            >
              <div className="flex items-start justify-between gap-2">
                <div className="flex items-center gap-2">
                  <StatusBadge
                    tone={alert.severity === "critical" ? "critical" : "warning"}
                  >
                    {alert.severity === "critical" ? "Critical" : "Warning"}
                  </StatusBadge>
                  <button
                    type="button"
                    onClick={() => onSelectMotor(alert.line_id, alert.motor_id)}
                    className="cursor-pointer font-mono text-xs font-semibold text-[#22D3EE] hover:underline"
                  >
                    {alert.node_id}
                  </button>
                </div>

                <span className="font-mono text-[11px] text-[#94A3B8] tabular-nums">
                  {new Date(alert.created_at).toLocaleTimeString()}
                </span>
              </div>

              <p className="mt-1.5 text-xs leading-relaxed text-[#CBD5E1]">
                {alert.message}
              </p>

              <div className="mt-2 flex items-center justify-between">
                <span className="font-mono text-[11px] text-[#94A3B8] tabular-nums">
                  Score {alert.health_score.toFixed(1)}
                </span>

                {alert.acknowledged ? (
                  <span className="inline-flex items-center gap-1 text-[11px] text-[#34D399]">
                    <Check className="h-3 w-3" aria-hidden="true" />
                    Acknowledged
                  </span>
                ) : (
                  <Button
                    variant="secondary"
                    disabled={ackBusyId === alert.id}
                    onClick={() => void handleAck(alert.id)}
                    className="px-2.5 py-1 text-[11px]"
                  >
                    {ackBusyId === alert.id ? "Saving..." : "Acknowledge"}
                  </Button>
                )}
              </div>
            </div>
          ))
        )}
      </PanelBody>
    </Panel>
  );
}
