import { useState } from "react";
import { Flame, RotateCcw } from "lucide-react";
import {
  FAULT_OPTIONS,
  type FaultInjectPayload,
  type FaultType,
  type MotorSnapshot,
} from "../types/iiot";
import { Button, Panel, PanelBody, PanelHeader, SelectControl } from "./ui/primitives";

interface FaultInjectionPanelProps {
  motors: MotorSnapshot[];
  onInjectFault: (payload: FaultInjectPayload) => Promise<void>;
  onClearAll: () => Promise<void>;
}

export function FaultInjectionPanel({
  motors,
  onInjectFault,
  onClearAll,
}: FaultInjectionPanelProps) {
  const [selectedNode, setSelectedNode] = useState<string>("line-1/motor-2");
  const [faultType, setFaultType] = useState<FaultType>("bearing_wear");
  const [severity, setSeverity] = useState<number>(0.85);
  const [busy, setBusy] = useState<boolean>(false);
  const [feedback, setFeedback] = useState<{ kind: "ok" | "err"; text: string } | null>(
    null
  );

  const selectedFaultInfo = FAULT_OPTIONS.find((f) => f.value === faultType);

  async function handleInject(): Promise<void> {
    const [lineId, motorId] = selectedNode.split("/");
    if (!lineId || !motorId) return;
    setBusy(true);
    setFeedback(null);
    try {
      await onInjectFault({
        line_id: lineId,
        motor_id: motorId,
        fault_type: faultType,
        severity,
      });
      setFeedback({
        kind: "ok",
        text: `Injected ${selectedFaultInfo?.label ?? faultType} on ${selectedNode}`,
      });
    } catch (err) {
      setFeedback({
        kind: "err",
        text: err instanceof Error ? err.message : "Failed to inject fault",
      });
    } finally {
      setBusy(false);
    }
  }

  async function handleClearAll(): Promise<void> {
    setBusy(true);
    setFeedback(null);
    try {
      await onClearAll();
      setFeedback({ kind: "ok", text: "Restored all 12 motors to nominal baseline" });
    } catch (err) {
      setFeedback({
        kind: "err",
        text: err instanceof Error ? err.message : "Failed to clear faults",
      });
    } finally {
      setBusy(false);
    }
  }

  return (
    <Panel data-testid="fault-injection-panel" role="region" aria-label="Demo fault injection">
      <PanelHeader>
        <div className="flex items-center gap-2">
          <Flame className="h-4 w-4 text-[#F59E0B]" aria-hidden="true" />
          <h2 className="font-display text-xs font-semibold tracking-wide text-[#F8FAFC] sm:text-sm">
            Fault Injection
          </h2>
        </div>
        <span className="text-[11px] text-[#94A3B8]">Demo Controls</span>
      </PanelHeader>

      <PanelBody className="space-y-3">
        <div>
          <label
            htmlFor="fault-motor-select"
            className="mb-1 block text-xs font-medium text-[#CBD5E1]"
          >
            Target Motor
          </label>
          <SelectControl
            id="fault-motor-select"
            value={selectedNode}
            onChange={(e) => setSelectedNode(e.target.value)}
          >
            {(motors.length > 0
              ? motors.map((m) => m.node_id)
              : [
                  "line-1/motor-1",
                  "line-1/motor-2",
                  "line-1/motor-3",
                  "line-1/motor-4",
                ]
            ).map((nodeId) => (
              <option key={nodeId} value={nodeId}>
                {nodeId}
              </option>
            ))}
          </SelectControl>
        </div>

        <div>
          <label
            htmlFor="fault-type-select"
            className="mb-1 block text-xs font-medium text-[#CBD5E1]"
          >
            Fault Mode
          </label>
          <SelectControl
            id="fault-type-select"
            value={faultType}
            onChange={(e) => setFaultType(e.target.value as FaultType)}
          >
            {FAULT_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </SelectControl>
          {selectedFaultInfo && (
            <p className="mt-1 text-[11px] text-[#94A3B8]">
              {selectedFaultInfo.description}
            </p>
          )}
        </div>

        <div>
          <div className="mb-1 flex items-center justify-between text-xs">
            <label htmlFor="fault-severity-range" className="font-medium text-[#CBD5E1]">
              Severity
            </label>
            <span className="font-mono text-[#22D3EE] tabular-nums">
              {Math.round(severity * 100)}%
            </span>
          </div>
          <input
            id="fault-severity-range"
            type="range"
            min={0.3}
            max={1.0}
            step={0.05}
            value={severity}
            onChange={(e) => setSeverity(Number(e.target.value))}
            className="w-full cursor-pointer accent-[#06B6D4]"
          />
        </div>

        <div className="flex gap-2 pt-1">
          <Button
            variant="danger"
            disabled={busy}
            onClick={() => void handleInject()}
            className="min-h-9 flex-1"
            data-testid="inject-fault-btn"
          >
            {busy ? "Applying..." : "Inject Fault"}
          </Button>
          <Button
            variant="secondary"
            disabled={busy}
            onClick={() => void handleClearAll()}
            title="Clear all active faults"
            className="min-h-9"
            data-testid="clear-faults-btn"
          >
            <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
            Reset All
          </Button>
        </div>

        {feedback && (
          <p
            role="status"
            aria-live="polite"
            className={
              feedback.kind === "ok"
                ? "rounded border border-[#10B981]/35 bg-[#10B981]/12 px-2.5 py-1.5 text-[11px] text-[#34D399]"
                : "rounded border border-[#EF4444]/45 bg-[#EF4444]/12 px-2.5 py-1.5 text-[11px] text-[#FCA5A5]"
            }
          >
            {feedback.text}
          </p>
        )}
      </PanelBody>
    </Panel>
  );
}
