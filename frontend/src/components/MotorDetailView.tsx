import { lazy, Suspense, useMemo, useState } from "react";
import { ArrowLeft, Check, RotateCcw, ShieldCheck } from "lucide-react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ReferenceArea,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  LINE_METADATA,
  type AlertRecord,
  type MotorSnapshot,
  type TelemetryHistoryPoint,
} from "../types/iiot";
import { HealthGauge } from "./HealthGauge";
import {
  Button,
  Panel,
  PanelBody,
  PanelHeader,
  Skeleton,
  StatusBadge,
} from "./ui/primitives";

const MotorTwin3D = lazy(() =>
  import("./MotorTwin3D").then((m) => ({ default: m.MotorTwin3D }))
);

interface MotorDetailViewProps {
  motor: MotorSnapshot | undefined;
  history: TelemetryHistoryPoint[];
  historyLoading: boolean;
  alerts: AlertRecord[];
  paused?: boolean;
  onBack: () => void;
  onClearFault: (lineId: string, motorId: string) => Promise<void>;
  onAcknowledgeAlert: (alertId: number) => Promise<void>;
}

interface ChartTimePoint {
  time: string;
  vibrationRms: number;
  vibrationPeak: number;
  temperatureC: number;
  rpm: number;
}

interface WaveformPoint {
  sample: number;
  amplitude: number;
}

interface SpectrumPoint {
  hz: number;
  mag: number;
}

export function MotorDetailView({
  motor,
  history,
  historyLoading,
  alerts,
  paused = false,
  onBack,
  onClearFault,
  onAcknowledgeAlert,
}: MotorDetailViewProps) {
  const [vibMode, setVibMode] = useState<"trend" | "waveform">("trend");
  const [clearing, setClearing] = useState(false);
  const [ackBusyId, setAckBusyId] = useState<number | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const timeSeriesData = useMemo<ChartTimePoint[]>(() => {
    return history.slice(-90).map((pt) => ({
      time: new Date(pt.timestamp).toLocaleTimeString([], {
        hour12: false,
        hour: "2-digit",
        minute: "2-digit",
        second: "2-digit",
      }),
      vibrationRms: Number(pt.vibration_rms.toFixed(3)),
      vibrationPeak: Number(pt.vibration_peak.toFixed(3)),
      temperatureC: Number(pt.temperature_c.toFixed(2)),
      rpm: Number(pt.rpm.toFixed(0)),
    }));
  }, [history]);

  const vibSummary = useMemo(() => {
    if (timeSeriesData.length === 0) return null;
    const vals = timeSeriesData.map((d) => d.vibrationRms);
    return {
      min: Math.min(...vals),
      max: Math.max(...vals),
      latest: vals[vals.length - 1],
    };
  }, [timeSeriesData]);

  const waveformData = useMemo<WaveformPoint[]>(() => {
    if (!motor || motor.vibration_waveform.length === 0) return [];
    return motor.vibration_waveform.map((val, idx) => ({
      sample: idx,
      amplitude: Number(val.toFixed(3)),
    }));
  }, [motor]);

  const spectrumData = useMemo<SpectrumPoint[]>(() => {
    if (!motor || motor.spectrum_hz.length === 0) return [];
    return motor.spectrum_hz.map((hz, idx) => ({
      hz: Number(hz.toFixed(1)),
      mag: Number((motor.spectrum_mag[idx] ?? 0).toFixed(4)),
    }));
  }, [motor]);

  if (!motor) {
    return (
      <Panel>
        <PanelBody className="space-y-4">
          <Button variant="secondary" onClick={onBack}>
            <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
            Back to Factory Overview
          </Button>
          <Skeleton className="h-64 w-full" />
        </PanelBody>
      </Panel>
    );
  }

  const lineMeta = LINE_METADATA[motor.line_id];
  const f1Hz = motor.rpm ? motor.rpm / 60 : 25;
  const f2Hz = f1Hz * 2;
  const motorAlerts = alerts.filter((a) => a.node_id === motor.node_id);

  async function handleClear(): Promise<void> {
    if (!motor) return;
    setClearing(true);
    setActionError(null);
    try {
      await onClearFault(motor.line_id, motor.motor_id);
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Could not clear motor fault");
    } finally {
      setClearing(false);
    }
  }

  async function handleAck(alertId: number): Promise<void> {
    setAckBusyId(alertId);
    setActionError(null);
    try {
      await onAcknowledgeAlert(alertId);
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Could not acknowledge alert");
    } finally {
      setAckBusyId(null);
    }
  }

  return (
    <div className="space-y-4" data-testid="motor-detail-view">
      {/* Header strip */}
      <Panel>
        <PanelBody className="flex flex-wrap items-center justify-between gap-3 py-3">
          <div className="flex items-center gap-3">
            <Button
              variant="secondary"
              onClick={onBack}
              data-testid="back-to-overview-btn"
            >
              <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
              Overview
            </Button>
            <div>
              <div className="flex items-center gap-2">
                <h2 className="font-mono text-base font-bold text-[#0A3566]">
                  {motor.node_id}
                </h2>
                <StatusBadge
                  tone={
                    motor.status === "critical"
                      ? "critical"
                      : motor.status === "warning"
                      ? "warning"
                      : "healthy"
                  }
                >
                  {motor.status}
                </StatusBadge>
              </div>
              <p className="text-xs text-[#4A6E92]">
                {lineMeta ? `${lineMeta.title} — ${lineMeta.role}` : motor.line_id}
              </p>
            </div>
          </div>

          <Button
            variant="secondary"
            disabled={clearing}
            onClick={() => void handleClear()}
          >
            <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
            {clearing ? "Clearing..." : "Clear Motor Fault"}
          </Button>
        </PanelBody>
      </Panel>

      {actionError && (
        <p
          role="alert"
          className="rounded border border-[#EF4444]/45 bg-[#FEE2E2] px-3 py-2 text-xs text-[#991B1B]"
        >
          {actionError}
        </p>
      )}

      {/* 3D Motor Inspector + Health Gauge + Telemetry Readouts */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        <Panel className="lg:col-span-4">
          <PanelHeader>
            <h3 className="whitespace-nowrap text-xs font-semibold text-[#0A3566]">
              3D Motor Twin
            </h3>
            <span className="whitespace-nowrap font-mono text-[11px] text-[#4A6E92]">
              Drag to orbit
            </span>
          </PanelHeader>
          <PanelBody className="p-3">
            <Suspense fallback={<Skeleton className="h-44 w-full" />}>
              <MotorTwin3D
                rpm={motor.rpm ?? 1450}
                vibrationRms={motor.vibration_rms ?? 0.5}
                temperatureC={motor.temperature_c ?? 44}
                status={motor.status}
                paused={paused}
              />
            </Suspense>
          </PanelBody>
        </Panel>

        <Panel className="lg:col-span-3">
          <PanelHeader>
            <h3 className="whitespace-nowrap text-xs font-semibold text-[#0A3566]">
              Health Score
            </h3>
            <span className="whitespace-nowrap font-mono text-[11px] text-[#4A6E92]">
              ML Score
            </span>
          </PanelHeader>
          <PanelBody>
            <HealthGauge score={motor.health_score} status={motor.status} />
          </PanelBody>
        </Panel>

        <Panel className="lg:col-span-5">
          <PanelHeader>
            <h3 className="text-xs font-semibold text-[#0A3566]">
              Live Telemetry &amp; Spectral Features
            </h3>
            <span className="font-mono text-[11px] text-[#4A6E92] tabular-nums">
              {motor.last_seen
                ? `Updated ${new Date(motor.last_seen).toLocaleTimeString()}`
                : "Waiting for frame"}
            </span>
          </PanelHeader>
          <PanelBody>
            <div className="grid grid-cols-2 gap-3">
              {[
                { label: "Shaft Speed", value: motor.rpm?.toFixed(1) ?? "-", unit: "RPM" },
                {
                  label: "Winding Temp",
                  value: motor.temperature_c?.toFixed(2) ?? "-",
                  unit: "°C",
                },
                { label: "Phase Current", value: motor.current_a?.toFixed(2) ?? "-", unit: "A" },
                {
                  label: "Vibration RMS",
                  value: motor.vibration_rms?.toFixed(3) ?? "-",
                  unit: "mm/s",
                },
                {
                  label: "Kurtosis",
                  value:
                    motor.features.kurtosis !== undefined
                      ? motor.features.kurtosis.toFixed(2)
                      : "-",
                  unit: "idx",
                },
                {
                  label: "2x / 1x Ratio",
                  value:
                    motor.features.ratio_2x_1x !== undefined
                      ? motor.features.ratio_2x_1x.toFixed(2)
                      : "-",
                  unit: "ratio",
                },
              ].map((kpi) => (
                <div key={kpi.label} className="well-3d rounded px-3 py-2">
                  <div className="text-[11px] text-[#4A6E92]">{kpi.label}</div>
                  <div className="mt-0.5 flex items-baseline gap-1 font-mono tabular-nums">
                    <span className="text-base font-bold text-[#0A3566]">
                      {kpi.value}
                    </span>
                    <span className="text-[11px] text-[#4A6E92]">{kpi.unit}</span>
                  </div>
                </div>
              ))}
            </div>
          </PanelBody>
        </Panel>
      </div>

      {/* Live Vibration + FFT Spectrum Charts */}
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
        <Panel>
          <PanelHeader>
            <div>
              <h3 className="text-xs font-semibold text-[#0A3566]">
                Live Vibration ({vibMode === "trend" ? "RMS Trend" : "256-Sample Burst"})
              </h3>
              {vibMode === "trend" && vibSummary && (
                <p className="mt-0.5 font-mono text-[10px] text-[#4A6E92] tabular-nums">
                  Min {vibSummary.min.toFixed(2)} · Max {vibSummary.max.toFixed(2)} · Now{" "}
                  {vibSummary.latest.toFixed(2)} mm/s
                </p>
              )}
            </div>
            <div
              className="flex rounded border border-[#BBDDEA] bg-[#EAF6FB] p-0.5 text-[11px]"
              role="group"
              aria-label="Vibration display mode"
            >
              <button
                type="button"
                aria-pressed={vibMode === "trend"}
                onClick={() => setVibMode("trend")}
                className={
                  vibMode === "trend"
                    ? "cursor-pointer rounded bg-[#FFFFFF] px-2 py-0.5 font-medium text-[#0A3566]"
                    : "cursor-pointer rounded px-2 py-0.5 text-[#4A6E92] hover:text-[#0A3566]"
                }
              >
                RMS Trend
              </button>
              <button
                type="button"
                aria-pressed={vibMode === "waveform"}
                onClick={() => setVibMode("waveform")}
                className={
                  vibMode === "waveform"
                    ? "cursor-pointer rounded bg-[#FFFFFF] px-2 py-0.5 font-medium text-[#0A3566]"
                    : "cursor-pointer rounded px-2 py-0.5 text-[#4A6E92] hover:text-[#0A3566]"
                }
              >
                512Hz Burst
              </button>
            </div>
          </PanelHeader>
          <PanelBody className="h-64">
            {historyLoading && timeSeriesData.length === 0 ? (
              <Skeleton className="h-full w-full" />
            ) : vibMode === "trend" ? (
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={timeSeriesData}>
                  <CartesianGrid stroke="#CFE8F2" strokeDasharray="3 3" />
                  <XAxis
                    dataKey="time"
                    stroke="#4A6E92"
                    tick={{ fontSize: 10, fontFamily: "JetBrains Mono" }}
                    minTickGap={24}
                  />
                  <YAxis
                    stroke="#4A6E92"
                    tick={{ fontSize: 10, fontFamily: "JetBrains Mono" }}
                    width={42}
                  />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "#FFFFFF",
                      borderColor: "#06B6D4",
                      fontSize: "11px",
                      fontFamily: "JetBrains Mono",
                    }}
                  />
                  <Legend wrapperStyle={{ fontSize: "11px", fontFamily: "JetBrains Mono" }} />
                  <Line
                    type="monotone"
                    dataKey="vibrationRms"
                    name="RMS (mm/s)"
                    stroke="#06B6D4"
                    strokeWidth={2}
                    dot={false}
                    isAnimationActive={false}
                  />
                  <Line
                    type="monotone"
                    dataKey="vibrationPeak"
                    name="Peak (mm/s)"
                    stroke="#F59E0B"
                    strokeWidth={1.4}
                    strokeDasharray="4 3"
                    dot={false}
                    isAnimationActive={false}
                  />
                </LineChart>
              </ResponsiveContainer>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={waveformData}>
                  <CartesianGrid stroke="#CFE8F2" strokeDasharray="3 3" />
                  <XAxis
                    dataKey="sample"
                    stroke="#4A6E92"
                    tick={{ fontSize: 10, fontFamily: "JetBrains Mono" }}
                  />
                  <YAxis
                    stroke="#4A6E92"
                    tick={{ fontSize: 10, fontFamily: "JetBrains Mono" }}
                    width={42}
                  />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "#FFFFFF",
                      borderColor: "#06B6D4",
                      fontSize: "11px",
                      fontFamily: "JetBrains Mono",
                    }}
                  />
                  <Line
                    type="monotone"
                    dataKey="amplitude"
                    name="Amplitude (mm/s)"
                    stroke="#06B6D4"
                    strokeWidth={1.5}
                    dot={false}
                    isAnimationActive={false}
                  />
                </LineChart>
              </ResponsiveContainer>
            )}
          </PanelBody>
        </Panel>

        <Panel>
          <PanelHeader>
            <div>
              <h3 className="text-xs font-semibold text-[#0A3566]">
                FFT Frequency Spectrum (0–256 Hz)
              </h3>
              <p className="mt-0.5 font-mono text-[10px] text-[#4A6E92] tabular-nums">
                1x={f1Hz.toFixed(1)}Hz · 2x={f2Hz.toFixed(1)}Hz · Bearing HF=120–256Hz
              </p>
            </div>
          </PanelHeader>
          <PanelBody className="h-64">
            {spectrumData.length === 0 ? (
              <div className="flex h-full items-center justify-center text-xs text-[#4A6E92]">
                Waiting for FFT bins
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={spectrumData}>
                  <CartesianGrid stroke="#CFE8F2" strokeDasharray="3 3" />
                  <XAxis
                    dataKey="hz"
                    stroke="#4A6E92"
                    tick={{ fontSize: 10, fontFamily: "JetBrains Mono" }}
                    unit="Hz"
                  />
                  <YAxis
                    stroke="#4A6E92"
                    tick={{ fontSize: 10, fontFamily: "JetBrains Mono" }}
                    width={42}
                  />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "#FFFFFF",
                      borderColor: "#06B6D4",
                      fontSize: "11px",
                      fontFamily: "JetBrains Mono",
                    }}
                  />
                  <ReferenceArea
                    x1={120}
                    x2={256}
                    fill="#EF4444"
                    fillOpacity={0.08}
                    label={{ value: "Bearing HF", fill: "#B91C1C", fontSize: 10, position: "insideTopRight" }}
                  />
                  <ReferenceLine
                    x={Math.round(f1Hz / 2) * 2}
                    stroke="#10B981"
                    strokeDasharray="3 3"
                    label={{ value: "1x", fill: "#047857", fontSize: 10 }}
                  />
                  <ReferenceLine
                    x={Math.round(f2Hz / 2) * 2}
                    stroke="#F59E0B"
                    strokeDasharray="3 3"
                    label={{ value: "2x", fill: "#B45309", fontSize: 10 }}
                  />
                  <Area
                    type="monotone"
                    dataKey="mag"
                    name="Amplitude (mm/s)"
                    stroke="#06B6D4"
                    fill="#06B6D4"
                    fillOpacity={0.18}
                    strokeWidth={1.6}
                    isAnimationActive={false}
                  />
                </AreaChart>
              </ResponsiveContainer>
            )}
          </PanelBody>
        </Panel>
      </div>

      {/* Temperature Trend */}
      <Panel>
        <PanelHeader>
          <h3 className="text-xs font-semibold text-[#0A3566]">
            Winding Temperature Trend (°C)
          </h3>
          <span className="font-mono text-[11px] text-[#4A6E92] tabular-nums">
            Last {timeSeriesData.length} samples · Limit 75°C
          </span>
        </PanelHeader>
        <PanelBody className="h-52">
          {historyLoading && timeSeriesData.length === 0 ? (
            <Skeleton className="h-full w-full" />
          ) : (
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={timeSeriesData}>
                <CartesianGrid stroke="#CFE8F2" strokeDasharray="3 3" />
                <XAxis
                  dataKey="time"
                  stroke="#4A6E92"
                  tick={{ fontSize: 10, fontFamily: "JetBrains Mono" }}
                  minTickGap={24}
                />
                <YAxis
                  stroke="#4A6E92"
                  domain={["auto", "auto"]}
                  tick={{ fontSize: 10, fontFamily: "JetBrains Mono" }}
                  width={42}
                />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "#FFFFFF",
                    borderColor: "#06B6D4",
                    fontSize: "11px",
                    fontFamily: "JetBrains Mono",
                  }}
                />
                <ReferenceLine
                  y={75}
                  stroke="#EF4444"
                  strokeDasharray="4 4"
                  label={{ value: "75°C Limit", fill: "#B91C1C", fontSize: 10, position: "insideTopRight" }}
                />
                <Line
                  type="monotone"
                  dataKey="temperatureC"
                  name="Temp (°C)"
                  stroke="#F59E0B"
                  strokeWidth={2}
                  dot={false}
                  isAnimationActive={false}
                />
              </LineChart>
            </ResponsiveContainer>
          )}
        </PanelBody>
      </Panel>

      {/* Motor Alert History Table */}
      <Panel>
        <PanelHeader>
          <h3 className="text-xs font-semibold text-[#0A3566]">
            Motor Alert History
          </h3>
          <span className="font-mono text-[11px] text-[#4A6E92] tabular-nums">
            {motorAlerts.length} events
          </span>
        </PanelHeader>
        <PanelBody className="p-0">
          {motorAlerts.length === 0 ? (
            <div className="flex items-center justify-center gap-2 py-8 text-xs text-[#4A6E92]">
              <ShieldCheck className="h-4 w-4 text-[#10B981]" aria-hidden="true" />
              <span>No alerts recorded for {motor.node_id}.</span>
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-[#BBDDEA] bg-[#F1FAFD] text-[11px] text-[#4A6E92]">
                    <th className="px-4 py-2 font-medium">Severity</th>
                    <th className="px-4 py-2 font-medium">Timestamp</th>
                    <th className="px-4 py-2 font-medium">Score</th>
                    <th className="px-4 py-2 font-medium">Diagnosis</th>
                    <th className="px-4 py-2 text-right font-medium">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#BBDDEA]">
                  {motorAlerts.map((a) => (
                    <tr key={a.id} className="hover:bg-[#E6F7FC]">
                      <td className="px-4 py-2.5">
                        <StatusBadge
                          tone={a.severity === "critical" ? "critical" : "warning"}
                        >
                          {a.severity}
                        </StatusBadge>
                      </td>
                      <td className="px-4 py-2.5 font-mono text-[11px] text-[#1F4E82] tabular-nums">
                        {new Date(a.created_at).toLocaleString()}
                      </td>
                      <td className="px-4 py-2.5 font-mono text-[#0A3566] tabular-nums">
                        {a.health_score.toFixed(1)}
                      </td>
                      <td className="px-4 py-2.5 text-[#1F4E82]">{a.message}</td>
                      <td className="px-4 py-2.5 text-right">
                        {a.acknowledged ? (
                          <span className="inline-flex items-center gap-1 text-[11px] text-[#047857]">
                            <Check className="h-3 w-3" aria-hidden="true" />
                            Acked
                          </span>
                        ) : (
                          <Button
                            variant="secondary"
                            disabled={ackBusyId === a.id}
                            onClick={() => void handleAck(a.id)}
                            className="px-2 py-1 text-[11px]"
                          >
                            {ackBusyId === a.id ? "Saving..." : "Acknowledge"}
                          </Button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </PanelBody>
      </Panel>
    </div>
  );
}
