import type {
  AlertRecord,
  BackendHealth,
  FaultInjectPayload,
  MotorSnapshot,
  TelemetryHistoryPoint,
} from "../types/iiot";

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(url, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (!response.ok) {
    let detail = `HTTP ${response.status}`;
    try {
      const body = (await response.json()) as { detail?: string };
      if (body.detail) detail = body.detail;
    } catch {
      // Keep default status error string.
    }
    throw new Error(detail);
  }
  return (await response.json()) as T;
}

export function fetchBackendHealth(): Promise<BackendHealth> {
  return requestJson<BackendHealth>("/api/health");
}

export function fetchMotors(): Promise<MotorSnapshot[]> {
  return requestJson<MotorSnapshot[]>("/api/motors");
}

export function fetchMotorHistory(
  lineId: string,
  motorId: string,
  minutes = 10,
  limit = 180
): Promise<TelemetryHistoryPoint[]> {
  return requestJson<TelemetryHistoryPoint[]>(
    `/api/motors/${encodeURIComponent(lineId)}/${encodeURIComponent(motorId)}/history?minutes=${minutes}&limit=${limit}`
  );
}

export function fetchAlerts(limit = 100): Promise<AlertRecord[]> {
  return requestJson<AlertRecord[]>(`/api/alerts?limit=${limit}`);
}

export function acknowledgeAlert(alertId: number): Promise<AlertRecord> {
  return requestJson<AlertRecord>(`/api/alerts/${alertId}/acknowledge`, {
    method: "POST",
  });
}

export function injectFault(payload: FaultInjectPayload): Promise<Record<string, unknown>> {
  return requestJson<Record<string, unknown>>("/api/simulator/faults/inject", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function clearAllFaults(): Promise<Record<string, unknown>> {
  return requestJson<Record<string, unknown>>("/api/simulator/faults/clear", {
    method: "POST",
    body: JSON.stringify({ clear_all: true }),
  });
}

export function clearMotorFault(
  lineId: string,
  motorId: string
): Promise<Record<string, unknown>> {
  return requestJson<Record<string, unknown>>("/api/simulator/faults/clear", {
    method: "POST",
    body: JSON.stringify({ line_id: lineId, motor_id: motorId, clear_all: false }),
  });
}

export function buildTelemetryWsUrl(nodeId?: string): string {
  const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
  const base = `${proto}//${window.location.host}/ws/telemetry`;
  return nodeId ? `${base}?node_id=${encodeURIComponent(nodeId)}` : base;
}
