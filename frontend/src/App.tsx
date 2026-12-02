import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Activity, Factory, Radio, WifiOff } from "lucide-react";
import { AlertsPanel } from "./components/AlertsPanel";
import { FactoryOverview } from "./components/FactoryOverview";
import { FaultInjectionPanel } from "./components/FaultInjectionPanel";
import { MotorDetailView } from "./components/MotorDetailView";
import { StatusBadge } from "./components/ui/primitives";
import {
  acknowledgeAlert,
  buildTelemetryWsUrl,
  clearAllFaults,
  clearMotorFault,
  fetchAlerts,
  fetchBackendHealth,
  fetchMotorHistory,
  fetchMotors,
  injectFault,
} from "./lib/api";
import type {
  AlertRecord,
  FaultInjectPayload,
  LiveStreamEvent,
  MotorSnapshot,
  TelemetryHistoryPoint,
} from "./types/iiot";

interface SelectedMotor {
  lineId: string;
  motorId: string;
}

function parseMotorFromHash(): SelectedMotor | null {
  const match = /^#\/motor\/([^/]+)\/([^/]+)$/.exec(window.location.hash);
  if (!match) return null;
  return { lineId: match[1], motorId: match[2] };
}

export function App() {
  const [motors, setMotors] = useState<MotorSnapshot[]>([]);
  const [alerts, setAlerts] = useState<AlertRecord[]>([]);
  const [selectedMotor, setSelectedMotor] = useState<SelectedMotor | null>(() =>
    parseMotorFromHash()
  );
  const [historyByNode, setHistoryByNode] = useState<
    Record<string, TelemetryHistoryPoint[]>
  >({});
  const [loading, setLoading] = useState<boolean>(true);
  const [historyLoading, setHistoryLoading] = useState<boolean>(false);
  const [wsConnected, setWsConnected] = useState<boolean>(false);
  const [tsBackend, setTsBackend] = useState<string>("initializing");

  const reconnectTimerRef = useRef<number | null>(null);

  const selectMotor = useCallback((lineId: string, motorId: string) => {
    window.location.hash = `#/motor/${lineId}/${motorId}`;
    setSelectedMotor({ lineId, motorId });
  }, []);

  const clearSelection = useCallback(() => {
    window.location.hash = "#/";
    setSelectedMotor(null);
  }, []);

  useEffect(() => {
    const onHashChange = () => setSelectedMotor(parseMotorFromHash());
    window.addEventListener("hashchange", onHashChange);
    return () => window.removeEventListener("hashchange", onHashChange);
  }, []);

  // Initial hydration via REST
  useEffect(() => {
    let cancelled = false;
    async function hydrate() {
      try {
        const [motorList, alertList, healthInfo] = await Promise.all([
          fetchMotors(),
          fetchAlerts(100),
          fetchBackendHealth(),
        ]);
        if (cancelled) return;
        setMotors(motorList);
        setAlerts(alertList);
        setTsBackend(healthInfo.timeseries_backend);
      } catch {
        // WebSocket reconnect or polling will retry on backend start.
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    void hydrate();
    return () => {
      cancelled = true;
    };
  }, []);

  // Fetch DB history whenever user opens a Motor Detail page
  useEffect(() => {
    if (!selectedMotor) return;
    const { lineId, motorId } = selectedMotor;
    const nodeId = `${lineId}/${motorId}`;
    let cancelled = false;
    setHistoryLoading(true);

    fetchMotorHistory(lineId, motorId, 15, 180)
      .then((points) => {
        if (!cancelled) {
          setHistoryByNode((prev) => ({ ...prev, [nodeId]: points }));
        }
      })
      .catch(() => undefined)
      .finally(() => {
        if (!cancelled) setHistoryLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [selectedMotor]);

  // Live 500ms WebSocket stream with automatic exponential backoff reconnect
  useEffect(() => {
    let active = true;
    let socket: WebSocket | null = null;
    let attempt = 0;

    function connect() {
      if (!active) return;
      socket = new WebSocket(buildTelemetryWsUrl());

      socket.onopen = () => {
        attempt = 0;
        setWsConnected(true);
      };

      socket.onmessage = (evt: MessageEvent<string>) => {
        try {
          const msg = JSON.parse(evt.data) as LiveStreamEvent;
          if (msg.event !== "telemetry") return;
          const t = msg.telemetry;

          setMotors((prev) => {
            const idx = prev.findIndex((m) => m.node_id === t.node_id);
            const updated: MotorSnapshot = {
              line_id: t.line_id,
              motor_id: t.motor_id,
              node_id: t.node_id,
              last_seen: t.timestamp,
              rpm: t.rpm,
              temperature_c: t.temperature_c,
              current_a: t.current_a,
              vibration_rms: t.vibration_rms,
              vibration_peak: t.vibration_peak,
              sample_rate_hz: t.sample_rate_hz,
              vibration_waveform: t.vibration_waveform,
              health_score: msg.health_score,
              status: msg.status,
              active_alert_id:
                msg.new_alert?.id ?? (idx >= 0 ? prev[idx].active_alert_id : null),
              features: msg.features,
              spectrum_hz: msg.spectrum_hz,
              spectrum_mag: msg.spectrum_mag,
            };
            if (idx === -1) return [...prev, updated];
            const copy = prev.slice();
            copy[idx] = updated;
            return copy;
          });

          setHistoryByNode((prev) => {
            const existing = prev[t.node_id];
            if (!existing) return prev;
            const nextPoint: TelemetryHistoryPoint = {
              timestamp: t.timestamp,
              line_id: t.line_id,
              motor_id: t.motor_id,
              node_id: t.node_id,
              rpm: t.rpm,
              temperature_c: t.temperature_c,
              current_a: t.current_a,
              vibration_rms: t.vibration_rms,
              vibration_peak: t.vibration_peak,
              health_score: msg.health_score,
            };
            return {
              ...prev,
              [t.node_id]: [...existing.slice(-179), nextPoint],
            };
          });

          if (msg.new_alert) {
            const incoming = msg.new_alert;
            setAlerts((prev) => [
              incoming,
              ...prev.filter((a) => a.id !== incoming.id),
            ]);
          }
        } catch {
          // Ignore malformed non-telemetry messages.
        }
      };

      socket.onclose = () => {
        setWsConnected(false);
        if (!active) return;
        const waitMs = Math.min(5000, 500 * 2 ** attempt);
        attempt += 1;
        reconnectTimerRef.current = window.setTimeout(connect, waitMs);
      };

      socket.onerror = () => {
        socket?.close();
      };
    }

    connect();

    return () => {
      active = false;
      if (reconnectTimerRef.current !== null) {
        window.clearTimeout(reconnectTimerRef.current);
      }
      socket?.close();
    };
  }, []);

  const handleAcknowledge = useCallback(async (alertId: number) => {
    const updated = await acknowledgeAlert(alertId);
    setAlerts((prev) => prev.map((a) => (a.id === updated.id ? updated : a)));
  }, []);

  const handleInjectFault = useCallback(async (payload: FaultInjectPayload) => {
    await injectFault(payload);
  }, []);

  const handleClearAll = useCallback(async () => {
    await clearAllFaults();
  }, []);

  const handleClearMotor = useCallback(async (lineId: string, motorId: string) => {
    await clearMotorFault(lineId, motorId);
  }, []);

  const onlineCount = useMemo(
    () => motors.filter((m) => m.last_seen !== null).length,
    [motors]
  );

  const unackAlertCount = useMemo(
    () => alerts.filter((a) => !a.acknowledged).length,
    [alerts]
  );

  const selectedMotorObj = useMemo(() => {
    if (!selectedMotor) return undefined;
    const nodeId = `${selectedMotor.lineId}/${selectedMotor.motorId}`;
    return motors.find((m) => m.node_id === nodeId);
  }, [motors, selectedMotor]);

  const selectedHistory = selectedMotor
    ? historyByNode[`${selectedMotor.lineId}/${selectedMotor.motorId}`] ?? []
    : [];

  return (
    <div className="min-h-screen bg-[#090B0E] text-[#F1F5F9]">
      {/* Top control bar */}
      <header className="sticky top-0 z-20 border-b border-[#262D38] bg-[#090B0E]/95 backdrop-blur-sm">
        <div className="mx-auto flex max-w-[1440px] flex-wrap items-center justify-between gap-4 px-4 py-3 sm:px-6">
          <button
            type="button"
            onClick={clearSelection}
            className="flex cursor-pointer items-center gap-3 text-left"
          >
            <div className="flex h-8 w-8 items-center justify-center rounded border border-[#06B6D4]/40 bg-[#06B6D4]/10 text-[#22D3EE]">
              <Factory className="h-4 w-4" />
            </div>
            <div>
              <h1 className="text-sm font-semibold tracking-tight text-[#F1F5F9]">
                PlantPulse IIoT
              </h1>
              <p className="text-[11px] text-[#8B95A5]">
                Conveyor Motor Predictive Maintenance
              </p>
            </div>
          </button>

          <div className="flex flex-wrap items-center gap-2">
            <StatusBadge tone="neutral" className="font-mono tabular-nums">
              <Activity className="h-3 w-3 text-[#06B6D4]" />
              {onlineCount}/12 online
            </StatusBadge>

            <StatusBadge tone="neutral" className="hidden font-mono sm:inline-flex">
              TSDB: {tsBackend}
            </StatusBadge>

            {unackAlertCount > 0 && (
              <StatusBadge tone="critical" className="font-mono tabular-nums">
                {unackAlertCount} active alert{unackAlertCount === 1 ? "" : "s"}
              </StatusBadge>
            )}

            <StatusBadge
              tone={wsConnected ? "accent" : "warning"}
              data-testid="ws-status-badge"
            >
              {wsConnected ? (
                <>
                  <Radio className="h-3 w-3 animate-pulse" />
                  Live 500ms
                </>
              ) : (
                <>
                  <WifiOff className="h-3 w-3" />
                  Reconnecting
                </>
              )}
            </StatusBadge>
          </div>
        </div>
      </header>

      {/* Main 2-column responsive workspace (8px grid) */}
      <main className="mx-auto grid max-w-[1440px] grid-cols-1 gap-4 p-4 sm:p-6 lg:grid-cols-12">
        <section className="lg:col-span-8">
          {selectedMotor ? (
            <MotorDetailView
              motor={selectedMotorObj}
              history={selectedHistory}
              historyLoading={historyLoading}
              alerts={alerts}
              onBack={clearSelection}
              onClearFault={handleClearMotor}
              onAcknowledgeAlert={handleAcknowledge}
            />
          ) : (
            <FactoryOverview
              motors={motors}
              loading={loading}
              onSelectMotor={selectMotor}
            />
          )}
        </section>

        <aside className="space-y-4 lg:col-span-4">
          <FaultInjectionPanel
            motors={motors}
            onInjectFault={handleInjectFault}
            onClearAll={handleClearAll}
          />
          <AlertsPanel
            alerts={alerts}
            loading={loading}
            onAcknowledge={handleAcknowledge}
            onSelectMotor={selectMotor}
          />
        </aside>
      </main>
    </div>
  );
}

export default App;
