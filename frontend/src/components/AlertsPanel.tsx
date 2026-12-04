import { useState } from "react";
import { Bell, Check, CheckCheck, Download, ShieldCheck } from "lucide-react";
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
  const [bulkBusy, setBulkBusy] = useState<boolean>(false);
  const [errorText, setErrorText] = useState<string | null>(null);

  const visibleAlerts =
    filterMode === "active" ? alerts.filter((a) => !a.acknowledged) : alerts;

  const unackCount = alerts.filter((a) => !a.acknowledged).length;

  async function handleAck(id: number): Promise<void> {
    setAckBusyId(id);
    setErrorText(null);
    try {
      await onAcknowledge(id);
    } catch (err) {
      // Previously an unhandled rejection: the button just silently reset.
      setErrorText(err instanceof Error ? err.message : "Could not acknowledge alert");
    } finally {
      setAckBusyId(null);
    }
  }

  async function handleAckAll(): Promise<void> {
    const pending = alerts.filter((a) => !a.acknowledged);
    if (pending.length === 0) return;
    setBulkBusy(true);
    setErrorText(null);
    try {
      await Promise.all(pending.map((alert) => onAcknowledge(alert.id)));
    } catch (err) {
      setErrorText(err instanceof Error ? err.message : "Could not acknowledge all alerts");
    } finally {
      setBulkBusy(false);
    }
  }

  function handleExportCsv(): void {
    const esc = (v: string | number | boolean): string => `"${String(v).replace(/"/g, '""')}"`;
    const header = ["id", "created_at", "node_id", "severity", "health_score", "acknowledged", "message"];
    const rows = alerts.map((a) =>
      [a.id, a.created_at, a.node_id, a.severity, a.health_score, a.acknowledged, a.message]
        .map(esc)
        .join(",")
    );
    const blob = new Blob([[header.join(","), ...rows].join("\n")], {
      type: "text/csv;charset=utf-8",
    });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `plantpulse-alerts-${new Date().toISOString().slice(0, 19).replace(/[:T]/g, "-")}.csv`;
    link.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  return (
    <Panel data-testid="alerts-panel" role="region" aria-label="System alerts">
      <PanelHeader>
        <div className="flex items-center gap-2">
          <Bell className="h-4 w-4 text-[#06B6D4]" aria-hidden="true" />
          <h2 className="font-display text-xs font-semibold tracking-wide text-[#0A3566] sm:text-sm">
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
          className="flex items-center rounded border border-[#BBDDEA] bg-[#EAF6FB] p-0.5 text-[11px]"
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
                ? "bg-[#FFFFFF] font-medium text-[#0A3566]"
                : "text-[#4A6E92] hover:text-[#0A3566]"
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
                ? "bg-[#FFFFFF] font-medium text-[#0A3566]"
                : "text-[#4A6E92] hover:text-[#0A3566]"
            )}
          >
            History
          </button>
        </div>
      </PanelHeader>

      <div className="flex items-center justify-between gap-2 border-b border-[#BBDDEA] bg-[#F7FCFE] px-3 py-1.5">
        <span className="text-[11px] text-[#4A6E92]">
          {alerts.length} total · {unackCount} unacknowledged
        </span>
        <div className="flex items-center gap-1.5">
          <Button
            variant="ghost"
            disabled={bulkBusy || unackCount === 0}
            onClick={() => void handleAckAll()}
            className="min-h-7 px-2 py-1 text-[11px]"
            title="Acknowledge every active alert"
          >
            <CheckCheck className="h-3 w-3" aria-hidden="true" />
            {bulkBusy ? "Working..." : "Ack all"}
          </Button>
          <Button
            variant="ghost"
            disabled={alerts.length === 0}
            onClick={handleExportCsv}
            className="min-h-7 px-2 py-1 text-[11px]"
            title="Download all alerts as CSV"
          >
            <Download className="h-3 w-3" aria-hidden="true" />
            CSV
          </Button>
        </div>
      </div>

      {errorText && (
        <p
          role="alert"
          className="border-b border-[#EF4444]/40 bg-[#FEE2E2] px-3 py-1.5 text-[11px] text-[#991B1B]"
        >
          {errorText}
        </p>
      )}

      <PanelBody className="max-h-[440px] space-y-2 overflow-y-auto p-3">
        {loading && alerts.length === 0 ? (
          <div className="space-y-2">
            <Skeleton className="h-16 w-full" />
            <Skeleton className="h-16 w-full" />
          </div>
        ) : visibleAlerts.length === 0 ? (
          <div className="flex flex-col items-center justify-center py-8 text-center">
            <ShieldCheck className="mb-2 h-7 w-7 text-[#10B981]" aria-hidden="true" />
            <p className="text-xs font-medium text-[#0A3566]">
              {filterMode === "active"
                ? "No unacknowledged alerts"
                : "No alerts recorded yet"}
            </p>
            <p className="mt-1 text-[11px] text-[#4A6E92]">
              Alerts fire only after several consecutive anomalous windows to prevent flapping.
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
                  ? "border-[#BBDDEA] bg-[#F1FAFD] opacity-75"
                  : alert.severity === "critical"
                  ? "border-[#EF4444]/55 bg-[#FEF2F2]"
                  : "border-[#F59E0B]/55 bg-[#FFFAEB]"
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
                    className="cursor-pointer font-mono text-xs font-semibold text-[#0E7490] hover:underline"
                  >
                    {alert.node_id}
                  </button>
                </div>

                <span className="font-mono text-[11px] text-[#4A6E92] tabular-nums">
                  {new Date(alert.created_at).toLocaleTimeString()}
                </span>
              </div>

              <p className="mt-1.5 text-xs leading-relaxed text-[#1F4E82]">
                {alert.message}
              </p>

              <div className="mt-2 flex items-center justify-between">
                <span className="font-mono text-[11px] text-[#4A6E92] tabular-nums">
                  Score {alert.health_score.toFixed(1)}
                </span>

                {alert.acknowledged ? (
                  <span className="inline-flex items-center gap-1 text-[11px] text-[#047857]">
                    <Check className="h-3 w-3" aria-hidden="true" />
                    Acknowledged
                  </span>
                ) : (
                  <Button
                    variant="secondary"
                    disabled={ackBusyId === alert.id || bulkBusy}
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
