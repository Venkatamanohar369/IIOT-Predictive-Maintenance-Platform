import { useMemo, useState } from "react";
import { ArrowLeft, Check, RotateCcw, ShieldCheck } from "lucide-react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  Line,
  LineChart,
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
import { MotorTwin3D } from "./MotorTwin3D";
import {
  Button,
  Panel,
  PanelBody,
  PanelHeader,
  Skeleton,
  StatusBadge,
} from "./ui/primitives";

interface MotorDetailViewProps {
  motor: MotorSnapshot | undefined;
  history: TelemetryHistoryPoint[];
  historyLoading: boolean;
  alerts: AlertRecord[];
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
  onBack,
  onClearFault,
  onAcknowledgeAlert,
}: MotorDetailViewProps) {
  const [vibMode, setVibMode] = useState<"trend" | "waveform">("trend");
  const [clearing, setClearing] = useState(false);

  const timeSeriesData = useMemo<ChartTimePoint[]>(() => {
    return history.slice(-90).map((pt) => ({
      time: new Date(pt.timestamp).toLocaleTimeString([], {
        hour12: false,
        minute: "2-digit",
        second: "2-digit",
      }),
      vibrationRms: Number(pt.vibration_rms.toFixed(3)),
      vibrationPeak: Number(pt.vibration_peak.toFixed(3)),
      temperatureC: Number(pt.temperature_c.toFixed(2)),
      rpm: Number(pt.rpm.toFixed(0)),
    }));
  }, [history]);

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
            <ArrowLeft className="h-3.5 w-3.5" />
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
    try {
      await onClearFault(motor.line_id, motor.motor_id);
    } finally {
      setClearing(false);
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
              <ArrowLeft className="h-3.5 w-3.5" />
              Overview
            </Button>
            <div>
              <div className="flex items-center gap-2">
                <h2 className="font-mono text-base font-bold text-[#F1F5F9]">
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
              <p className="text-xs text-[#8B95A5]">
                {lineMeta ? `${lineMeta.title} — ${lineMeta.role}` : motor.line_id}
              </p>
            </div>
          </div>

          <Button
            variant="secondary"
            disabled={clearing}
            onClick={() => void handleClear()}
          >
            <RotateCcw className="h-3.5 w-3.5" />
            {clearing ? "Clearing..." : "Clear Motor Fault"}
          </Button>
        </PanelBody>
      </Panel>

      {/* 3D Motor Inspector + Health Gauge + Telemetry Readouts */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        <Panel className="lg:col-span-4">
          <PanelHeader>
            <h3 className="text-xs font-semibold text-[#F1F5F9]">3D Motor Twin</h3>
            <span className="font-mono text-[11px] text-[#8B95A5]">
              Drag to orbit
            </span>
          </PanelHeader>
          <PanelBody className="p-3">
            <MotorTwin3D
              rpm={motor.rpm ?? 1450}
              vibrationRms={motor.vibration_rms ?? 0.5}
              temperatureC={motor.temperature_c ?? 44}
              status={motor.status}
            />
          </PanelBody>
        </Panel>

        <Panel className="lg:col-span-3">
          <PanelHeader>
            <h3 className="whitespace-nowrap text-xs font-semibold text-[#F1F5F9]">
              Health Score
            </h3>
            <span className="whitespace-nowrap font-mono text-[11px] text-[#8B95A5]">
              ML Score
            </span>
          </PanelHeader>
          <PanelBody>
            <HealthGauge score={motor.health_score} status={motor.status} />
          </PanelBody>
        </Panel>

        <Panel className="lg:col-span-5">
          <PanelHeader>
            <h3 className="text-xs font-semibold text-[#F1F5F9]">
              Live Telemetry &amp; Spectral Features
            </h3>
            <span className="font-mono text-[11px] text-[#8B95A5] tabular-nums">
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
                <div
                  key={kpi.label}
                  className="well-3d rounded px-3 py-2"
                >
                  <div className="text-[11px] text-[#8B95A5]">{kpi.label}</div>
                  <div className="mt-0.5 flex items-baseline gap-1 font-mono tabular-nums">
                    <span className="text-base font-bold text-[#F1F5F9]">
                      {kpi.value}
                    </span>
                    <span className="text-[11px] text-[#64748B]">{kpi.unit}</span>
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
              <h3 className="text-xs font-semibold text-[#F1F5F9]">
                Live Vibration ({vibMode === "trend" ? "RMS Trend" : "256-Sample Burst"})
              </h3>
            </div>
            <div className="flex rounded border border-[#262D38] bg-[#090B0E] p-0.5 text-[11px]">
              <button
                type="button"
                onClick={() => setVibMode("trend")}
                className={
                  vibMode === "trend"
                    ? "cursor-pointer rounded bg-[#181D26] px-2 py-0.5 font-medium text-[#F1F5F9]"
                    : "cursor-pointer rounded px-2 py-0.5 text-[#8B95A5]"
                }
              >
                RMS Trend
              </button>
              <button
                type="button"
                onClick={() => setVibMode("waveform")}
                className={
                  vibMode === "waveform"
                    ? "cursor-pointer rounded bg-[#181D26] px-2 py-0.5 font-medium text-[#F1F5F9]"
                    : "cursor-pointer rounded px-2 py-0.5 text-[#8B95A5]"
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
                  <CartesianGrid stroke="#1E2530" strokeDasharray="3 3" />
                  <XAxis
                    dataKey="time"
                    stroke="#64748B"
                    tick={{ fontSize: 10, fontFamily: "JetBrains Mono" }}
                    minTickGap={24}
                  />
                  <YAxis
                    stroke="#64748B"
                    tick={{ fontSize: 10, fontFamily: "JetBrains Mono" }}
                    width={42}
                  />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "#11151B",
                      borderColor: "#262D38",
                      fontSize: "11px",
                      fontFamily: "JetBrains Mono",
                    }}
                  />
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
                    strokeWidth={1.25}
                    dot={false}
                    isAnimationActive={false}
                  />
                </LineChart>
              </ResponsiveContainer>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={waveformData}>
                  <CartesianGrid stroke="#1E2530" strokeDasharray="3 3" />
                  <XAxis
                    dataKey="sample"
                    stroke="#64748B"
                    tick={{ fontSize: 10, fontFamily: "JetBrains Mono" }}
                  />
                  <YAxis
                    stroke="#64748B"
                    tick={{ fontSize: 10, fontFamily: "JetBrains Mono" }}
                    width={42}
                  />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "#11151B",
                      borderColor: "#262D38",
                      fontSize: "11px",
                      fontFamily: "JetBrains Mono",
                    }}
                  />
                  <Line
                    type="monotone"
                    dataKey="amplitude"
                    name="mm/s"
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
            <h3 className="text-xs font-semibold text-[#F1F5F9]">
              FFT Frequency Spectrum (0–256 Hz)
            </h3>
            <span className="font-mono text-[11px] text-[#8B95A5] tabular-nums">
              1x={f1Hz.toFixed(1)}Hz · 2x={f2Hz.toFixed(1)}Hz
            </span>
          </PanelHeader>
          <PanelBody className="h-64">
            {spectrumData.length === 0 ? (
              <div className="flex h-full items-center justify-center text-xs text-[#64748B]">
                Waiting for FFT bins
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={spectrumData}>
                  <CartesianGrid stroke="#1E2530" strokeDasharray="3 3" />
                  <XAxis
                    dataKey="hz"
                    stroke="#64748B"
                    tick={{ fontSize: 10, fontFamily: "JetBrains Mono" }}
                    unit="Hz"
                  />
                  <YAxis
                    stroke="#64748B"
                    tick={{ fontSize: 10, fontFamily: "JetBrains Mono" }}
                    width={42}
                  />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "#11151B",
                      borderColor: "#262D38",
                      fontSize: "11px",
                      fontFamily: "JetBrains Mono",
                    }}
                  />
                  <ReferenceLine
                    x={Math.round(f1Hz / 2) * 2}
                    stroke="#10B981"
                    strokeDasharray="3 3"
                    label={{ value: "1x", fill: "#34D399", fontSize: 10 }}
                  />
                  <ReferenceLine
                    x={Math.round(f2Hz / 2) * 2}
                    stroke="#F59E0B"
                    strokeDasharray="3 3"
                    label={{ value: "2x", fill: "#FBBF24", fontSize: 10 }}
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
          <h3 className="text-xs font-semibold text-[#F1F5F9]">
            Winding Temperature Trend (°C)
          </h3>
          <span className="font-mono text-[11px] text-[#8B95A5] tabular-nums">
            Last {timeSeriesData.length} samples
          </span>
        </PanelHeader>
        <PanelBody className="h-52">
          {historyLoading && timeSeriesData.length === 0 ? (
            <Skeleton className="h-full w-full" />
          ) : (
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={timeSeriesData}>
                <CartesianGrid stroke="#1E2530" strokeDasharray="3 3" />
                <XAxis
                  dataKey="time"
                  stroke="#64748B"
                  tick={{ fontSize: 10, fontFamily: "JetBrains Mono" }}
                  minTickGap={24}
                />
                <YAxis
                  stroke="#64748B"
                  domain={["auto", "auto"]}
                  tick={{ fontSize: 10, fontFamily: "JetBrains Mono" }}
                  width={42}
                />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "#11151B",
                    borderColor: "#262D38",
                    fontSize: "11px",
                    fontFamily: "JetBrains Mono",
                  }}
                />
                <ReferenceLine y={75} stroke="#EF4444" strokeDasharray="4 4" />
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
          <h3 className="text-xs font-semibold text-[#F1F5F9]">
            Motor Alert History
          </h3>
          <span className="font-mono text-[11px] text-[#8B95A5] tabular-nums">
            {motorAlerts.length} events
          </span>
        </PanelHeader>
        <PanelBody className="p-0">
          {motorAlerts.length === 0 ? (
            <div className="flex items-center justify-center gap-2 py-8 text-xs text-[#8B95A5]">
              <ShieldCheck className="h-4 w-4 text-[#10B981]" />
              <span>No alerts recorded for {motor.node_id}.</span>
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-[#262D38] bg-[#0D1015] text-[11px] text-[#8B95A5]">
                    <th className="px-4 py-2 font-medium">Severity</th>
                    <th className="px-4 py-2 font-medium">Timestamp</th>
                    <th className="px-4 py-2 font-medium">Score</th>
                    <th className="px-4 py-2 font-medium">Diagnosis</th>
                    <th className="px-4 py-2 font-medium text-right">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#262D38]">
                  {motorAlerts.map((a) => (
                    <tr key={a.id} className="hover:bg-[#181D26]/60">
                      <td className="px-4 py-2.5">
                        <StatusBadge
                          tone={a.severity === "critical" ? "critical" : "warning"}
                        >
                          {a.severity}
                        </StatusBadge>
                      </td>
                      <td className="px-4 py-2.5 font-mono text-[11px] text-[#94A3B8] tabular-nums">
                        {new Date(a.created_at).toLocaleString()}
                      </td>
                      <td className="px-4 py-2.5 font-mono text-[#F1F5F9] tabular-nums">
                        {a.health_score.toFixed(1)}
                      </td>
                      <td className="px-4 py-2.5 text-[#CBD5E1]">{a.message}</td>
                      <td className="px-4 py-2.5 text-right">
                        {a.acknowledged ? (
                          <span className="inline-flex items-center gap-1 text-[11px] text-[#34D399]">
                            <Check className="h-3 w-3" />
                            Acked
                          </span>
                        ) : (
                          <Button
                            variant="secondary"
                            onClick={() => void onAcknowledgeAlert(a.id)}
                            className="px-2 py-1 text-[11px]"
                          >
                            Acknowledge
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
