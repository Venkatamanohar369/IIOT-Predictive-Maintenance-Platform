export type MotorHealthStatus = "healthy" | "warning" | "critical";

export type AlertSeverity = "warning" | "critical";

export type FaultType =
  | "bearing_wear"
  | "overheating"
  | "misalignment"
  | "sudden_failure";

export interface MotorSnapshot {
  line_id: string;
  motor_id: string;
  node_id: string;
  last_seen: string | null;
  rpm: number | null;
  temperature_c: number | null;
  current_a: number | null;
  vibration_rms: number | null;
  vibration_peak: number | null;
  sample_rate_hz: number;
  vibration_waveform: number[];
  health_score: number;
  status: MotorHealthStatus;
  active_alert_id: number | null;
  features: Record<string, number>;
  spectrum_hz: number[];
  spectrum_mag: number[];
}

export interface TelemetryHistoryPoint {
  timestamp: string;
  line_id: string;
  motor_id: string;
  node_id: string;
  rpm: number;
  temperature_c: number;
  current_a: number;
  vibration_rms: number;
  vibration_peak: number;
  health_score: number;
}

export interface AlertRecord {
  id: number;
  node_id: string;
  line_id: string;
  motor_id: string;
  severity: AlertSeverity;
  health_score: number;
  message: string;
  created_at: string;
  acknowledged: boolean;
  acknowledged_at: string | null;
}

export interface TelemetryFrame {
  timestamp: string;
  line_id: string;
  motor_id: string;
  node_id: string;
  rpm: number;
  temperature_c: number;
  current_a: number;
  vibration_rms: number;
  vibration_peak: number;
  sample_rate_hz: number;
  vibration_waveform: number[];
}

export interface LiveStreamEvent {
  event: "telemetry";
  telemetry: TelemetryFrame;
  health_score: number;
  status: MotorHealthStatus;
  features: Record<string, number>;
  spectrum_hz: number[];
  spectrum_mag: number[];
  new_alert: AlertRecord | null;
}

export interface BackendHealth {
  status: string;
  timeseries_backend: string;
  mqtt_enabled: boolean;
  mqtt_connected: boolean;
  ws_clients: number;
  ingested_messages: number;
}

export interface FaultInjectPayload {
  line_id: string;
  motor_id: string;
  fault_type: FaultType;
  severity: number;
  duration_s?: number;
}

export const LINE_METADATA: Record<string, { title: string; role: string }> = {
  "line-1": { title: "Line 1", role: "Packaging Conveyor" },
  "line-2": { title: "Line 2", role: "Assembly Line" },
  "line-3": { title: "Line 3", role: "Heavy Palletizer" },
};

export const FAULT_OPTIONS: ReadonlyArray<{
  value: FaultType;
  label: string;
  description: string;
}> = [
  {
    value: "bearing_wear",
    label: "Bearing Wear",
    description: "Rising high-frequency vibration & impact kurtosis",
  },
  {
    value: "overheating",
    label: "Overheating",
    description: "Sustained winding temperature drift",
  },
  {
    value: "misalignment",
    label: "Shaft Misalignment",
    description: "Dominant 2x RPM harmonic surge",
  },
  {
    value: "sudden_failure",
    label: "Sudden Failure",
    description: "Broadband vibration spike, current surge & RPM drop",
  },
];
