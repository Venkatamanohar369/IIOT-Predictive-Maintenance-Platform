import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  Activity,
  AlertTriangle,
  Factory,
  Pause,
  Play,
  Radio,
  RefreshCw,
  Thermometer,
  Waves,
  WifiOff,
} from "lucide-react";
import { AlertsPanel } from "./components/AlertsPanel";
import { FactoryOverview } from "./components/FactoryOverview";
import { FaultInjectionPanel } from "./components/FaultInjectionPanel";
import { MotorDetailView } from "./components/MotorDetailView";
import { Button, StatusBadge } from "./components/ui/primitives";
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
import { StaticDemoEngine } from "./lib/demoEngine";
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

const FORCE_STATIC_DEMO = import.meta.env.VITE_STATIC_DEMO === "true";

/** A motor counts as online if we heard from it this recently. */
const ONLINE_WINDOW_MS = 10_000;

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
  const [paused, setPaused] = useState<boolean>(false);
  const [lastUpdated, setLastUpdated] = useState<string | null>(null);
  const [demoMode, setDemoMode] = useState<boolean>(FORCE_STATIC_DEMO);
  const [tsBackend, setTsBackend] = useState<string>(
    FORCE_STATIC_DEMO ? "browser-fft" : "initializing"
  );

  const [backendUnreachable, setBackendUnreachable] = useState<boolean>(false);
  const [clockMs, setClockMs] = useState<number>(() => Date.now());

  const pausedRef = useRef<boolean>(paused);
  pausedRef.current = paused;

  // Client-side "last frame received" per node, so a stopped simulator is noticed
  // without depending on server/browser clock agreement.
  const lastRxRef = useRef<Record<string, number>>({});
  const pausedAtRef = useRef<number | null>(null);

  const reconnectTimerRef = useRef<number | null>(null);
  const demoEngineRef = useRef<StaticDemoEngine | null>(null);

  const selectMotor = useCallback((lineId: string, motorId: string) => {
    window.location.hash = `#/motor/${lineId}/${motorId}`;
    setSelectedMotor({ lineId, motorId });
  }, []);

  const clearSelection = useCallback(() => {
    window.location.hash = "#/";
    setSelectedMotor(null);
  }, []);

  useEffect(() => {
    if (paused) {
      pausedAtRef.current = Date.now();
      return;
    }
    if (pausedAtRef.current !== null) {
      const pauseDuration = Date.now() - pausedAtRef.current;
      pausedAtRef.current = null;
      for (const key of Object.keys(lastRxRef.current)) {
        lastRxRef.current[key] += pauseDuration;
      }
      setClockMs(Date.now());
    }
    const id = window.setInterval(() => setClockMs(Date.now()), 2000);
    return () => window.clearInterval(id);
  }, [paused]);

  useEffect(() => {
    const onHashChange = () => setSelectedMotor(parseMotorFromHash());
    window.addEventListener("hashchange", onHashChange);
    return () => window.removeEventListener("hashchange", onHashChange);
  }, []);

  // Initial hydration via REST (or instant fallback to StaticDemoEngine on GitHub Pages)
  useEffect(() => {
    if (FORCE_STATIC_DEMO) {
      setDemoMode(true);
      setLoading(false);
      return;
    }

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
        setLastUpdated(new Date().toLocaleTimeString());
      } catch {
        if (!cancelled) {
          setBackendUnreachable(true);
          setDemoMode(true);
          setTsBackend("browser-fft");
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    void hydrate();
    return () => {
      cancelled = true;
    };
  }, []);

  // Fetch DB history (or read from StaticDemoEngine in demo mode)
  useEffect(() => {
    if (!selectedMotor) return;
    const { lineId, motorId } = selectedMotor;
    const nodeId = `${lineId}/${motorId}`;

    if (demoMode) {
      // Create the engine here too: this effect runs before the demo loop effect, so on a
      // direct deep link the engine would otherwise be null and the charts stay empty.
      const engine = (demoEngineRef.current ??= new StaticDemoEngine());
      setHistoryByNode((prev) => ({
        ...prev,
        [nodeId]: engine.getHistory(lineId, motorId),
      }));
      setHistoryLoading(false);
      return;
    }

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
  }, [selectedMotor, demoMode]);

  // Browser-side 500ms simulation loop for static GitHub Pages demo mode
  useEffect(() => {
    if (!demoMode) return;

    const engine = demoEngineRef.current ?? new StaticDemoEngine();
    demoEngineRef.current = engine;

    const syncTick = () => {
      if (pausedRef.current || document.hidden) return;
      const { motors: nextMotors, newAlerts } = engine.step(Date.now(), true);
      const rxNow = Date.now();
      for (const m of nextMotors) lastRxRef.current[m.node_id] = rxNow;
      setMotors(nextMotors);
      setLastUpdated(new Date().toLocaleTimeString());
      if (newAlerts.length > 0) {
        setAlerts(engine.getAlerts());
      }
      setHistoryByNode((prev) => {
        const next: Record<string, TelemetryHistoryPoint[]> = { ...prev };
        for (const m of nextMotors) {
          if (next[m.node_id]) {
            next[m.node_id] = engine.getHistory(m.line_id, m.motor_id);
          }
        }
        return next;
      });
    };

    syncTick();
    setWsConnected(true);
    const intervalId = window.setInterval(syncTick, 500);
    const onVisibility = () => {
      if (!document.hidden) syncTick();
    };
    document.addEventListener("visibilitychange", onVisibility);
    return () => {
      window.clearInterval(intervalId);
      document.removeEventListener("visibilitychange", onVisibility);
    };
  }, [demoMode]);

  // Live 500ms WebSocket stream when connected to FastAPI backend
  useEffect(() => {
    if (demoMode) return;

    let active = true;
    let socket: WebSocket | null = null;
    let attempt = 0;
    let hasConnectedBefore = false;

    function connect() {
      if (!active) return;
      socket = new WebSocket(buildTelemetryWsUrl());

      socket.onopen = () => {
        attempt = 0;
        setWsConnected(true);
        if (hasConnectedBefore) {
          // Frames were missed while disconnected: resync snapshots and alerts.
          void Promise.all([fetchMotors(), fetchAlerts(100)])
            .then(([motorList, alertList]) => {
              if (!active) return;
              setMotors(motorList);
              setAlerts(alertList);
            })
            .catch(() => undefined);
        }
        hasConnectedBefore = true;
      };

      socket.onmessage = (evt: MessageEvent<string>) => {
        if (pausedRef.current) return;
        try {
          const msg = JSON.parse(evt.data) as LiveStreamEvent;
          if (msg.event !== "telemetry") return;
          const t = msg.telemetry;
          lastRxRef.current[t.node_id] = Date.now();
          setLastUpdated(new Date().toLocaleTimeString());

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
  }, [demoMode]);

  const handleAcknowledge = useCallback(
    async (alertId: number) => {
      if (demoMode && demoEngineRef.current) {
        const updated = demoEngineRef.current.acknowledgeAlert(alertId);
        if (updated) {
          setAlerts((prev) => prev.map((a) => (a.id === updated.id ? updated : a)));
        }
        return;
      }
      const updated = await acknowledgeAlert(alertId);
      setAlerts((prev) => prev.map((a) => (a.id === updated.id ? updated : a)));
    },
    [demoMode]
  );

  const handleInjectFault = useCallback(
    async (payload: FaultInjectPayload) => {
      if (demoMode && demoEngineRef.current) {
        demoEngineRef.current.injectFault(payload);
        return;
      }
      await injectFault(payload);
    },
    [demoMode]
  );

  const handleClearAll = useCallback(async () => {
    if (demoMode && demoEngineRef.current) {
      demoEngineRef.current.clearAll();
      return;
    }
    await clearAllFaults();
  }, [demoMode]);

  const handleClearMotor = useCallback(
    async (lineId: string, motorId: string) => {
      if (demoMode && demoEngineRef.current) {
        demoEngineRef.current.clearMotor(lineId, motorId);
        return;
      }
      await clearMotorFault(lineId, motorId);
    },
    [demoMode]
  );

  const onlineNodeIds = useMemo(() => {
    const ids = new Set<string>();
    for (const m of motors) {
      if (m.last_seen === null) continue;
      const rx = lastRxRef.current[m.node_id];
      const fresh =
        rx !== undefined
          ? clockMs - rx < ONLINE_WINDOW_MS
          : // Only REST data so far (no live frame yet): fall back to the server timestamp.
            clockMs - Date.parse(m.last_seen) < 3 * ONLINE_WINDOW_MS;
      if (fresh) ids.add(m.node_id);
    }
    return ids;
  }, [motors, clockMs]);

  const fleetStats = useMemo(() => {
    const online = motors.filter((m) => onlineNodeIds.has(m.node_id));
    // Average only motors that are reporting; unseen motors default to 100 and would inflate it.
    const avgHealth =
      online.length > 0
        ? online.reduce((acc, m) => acc + m.health_score, 0) / online.length
        : null;
    const peakVib =
      online.length > 0 ? Math.max(...online.map((m) => m.vibration_rms ?? 0)) : 0;
    const maxTemp =
      online.length > 0 ? Math.max(...online.map((m) => m.temperature_c ?? 0)) : 0;
    return {
      onlineCount: online.length,
      totalCount: motors.length > 0 ? motors.length : 12,
      avgHealth,
      peakVib,
      maxTemp,
    };
  }, [motors, onlineNodeIds]);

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
    <div className="min-h-screen text-[#0A3566]">
      {/* Top control bar */}
      <header className="sticky top-0 z-20 border-b border-[#06B6D4]/60 bg-[#0A4A8F] text-white shadow-[0_6px_18px_-10px_rgba(10,74,143,0.8)]">
        <div className="mx-auto flex max-w-[1440px] flex-wrap items-center justify-between gap-4 px-4 py-3 sm:px-6">
          <button
            type="button"
            onClick={clearSelection}
            className="flex cursor-pointer items-center gap-3 text-left focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#67E8F9]"
          >
            <div className="flex h-8 w-8 items-center justify-center rounded border border-[#67E8F9]/60 bg-[#06B6D4] text-white">
              <Factory className="h-4 w-4" aria-hidden="true" />
            </div>
            <div>
              <h1 className="font-display text-sm font-semibold tracking-wide text-white">
                PlantPulse IIoT
              </h1>
              <p className="text-[11px] text-[#BAE6FD]">
                Conveyor Motor Predictive Maintenance
              </p>
            </div>
          </button>

          <div className="flex flex-wrap items-center gap-2">
            <span className="hidden items-center gap-3 pr-1 font-mono text-[11px] text-[#BAE6FD] tabular-nums md:inline-flex">
              <span>{demoMode ? "Edge Sim: browser-fft" : `TSDB: ${tsBackend}`}</span>
              {lastUpdated && <span>Tick {lastUpdated}</span>}
            </span>

            <StatusBadge tone="neutral" className="font-mono tabular-nums">
              <Activity className="h-3 w-3 text-[#06B6D4]" aria-hidden="true" />
              {fleetStats.onlineCount}/{fleetStats.totalCount} online
            </StatusBadge>

            {unackAlertCount > 0 && (
              <StatusBadge
                tone="critical"
                role="status"
                aria-atomic="true"
                className="bg-white font-mono tabular-nums"
              >
                {unackAlertCount} active alert{unackAlertCount === 1 ? "" : "s"}
              </StatusBadge>
            )}

            <StatusBadge
              tone={paused ? "warning" : wsConnected ? "accent" : "warning"}
              data-testid="ws-status-badge"
              className="bg-white"
            >
              {paused ? (
                <>
                  <Pause className="h-3 w-3" aria-hidden="true" />
                  Stream paused
                </>
              ) : wsConnected ? (
                <>
                  <Radio className="h-3 w-3 animate-pulse" aria-hidden="true" />
                  {demoMode ? "Demo 500ms" : "Live 500ms"}
                </>
              ) : (
                <>
                  <WifiOff className="h-3 w-3" aria-hidden="true" />
                  Reconnecting
                </>
              )}
            </StatusBadge>

            <Button
              variant="secondary"
              onClick={() => setPaused((p) => !p)}
              aria-pressed={paused}
              aria-label={paused ? "Resume live telemetry stream" : "Pause live telemetry stream"}
              data-testid="toggle-stream-btn"
            >
              {paused ? (
                <>
                  <Play className="h-3 w-3 text-[#10B981]" aria-hidden="true" />
                  Resume
                </>
              ) : (
                <>
                  <Pause className="h-3 w-3 text-[#4A6E92]" aria-hidden="true" />
                  Pause
                </>
              )}
            </Button>
          </div>
        </div>
      </header>

      {backendUnreachable && (
        <div className="mx-auto max-w-[1440px] px-4 pt-4 sm:px-6">
          <div
            role="alert"
            className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-[#F59E0B]/60 bg-[#FFF7E6] px-4 py-2.5 text-xs text-[#7A4A06]"
          >
            <span className="flex items-center gap-2">
              <AlertTriangle className="h-4 w-4 shrink-0 text-[#D97706]" aria-hidden="true" />
              Backend unreachable — showing the built-in browser simulation instead of live data.
            </span>
            <Button variant="secondary" onClick={() => window.location.reload()}>
              <RefreshCw className="h-3 w-3" aria-hidden="true" />
              Retry connection
            </Button>
          </div>
        </div>
      )}

      {/* Fleet KPI Bento Summary Strip */}
      <div className="mx-auto max-w-[1440px] px-4 pt-4 sm:px-6">
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          <div className="panel-3d flex items-center justify-between rounded-md px-4 py-3">
            <div>
              <span className="text-[10px] font-semibold uppercase tracking-wider text-[#4A6E92]">
                Fleet Health
              </span>
              <div className="mt-0.5 font-mono text-lg font-bold text-[#0A3566] tabular-nums">
                {fleetStats.avgHealth === null ? "—" : `${fleetStats.avgHealth.toFixed(1)}%`}
              </div>
            </div>
            <Activity className="h-4 w-4 text-[#10B981]" aria-hidden="true" />
          </div>

          <div className="panel-3d flex items-center justify-between rounded-md px-4 py-3">
            <div>
              <span className="text-[10px] font-semibold uppercase tracking-wider text-[#4A6E92]">
                Peak Vibration
              </span>
              <div className="mt-0.5 font-mono text-lg font-bold text-[#0A3566] tabular-nums">
                {fleetStats.peakVib.toFixed(2)}{" "}
                <span className="text-xs font-normal text-[#4A6E92]">mm/s</span>
              </div>
            </div>
            <Waves className="h-4 w-4 text-[#06B6D4]" aria-hidden="true" />
          </div>

          <div className="panel-3d flex items-center justify-between rounded-md px-4 py-3">
            <div>
              <span className="text-[10px] font-semibold uppercase tracking-wider text-[#4A6E92]">
                Max Winding Temp
              </span>
              <div className="mt-0.5 font-mono text-lg font-bold text-[#0A3566] tabular-nums">
                {fleetStats.maxTemp.toFixed(1)}{" "}
                <span className="text-xs font-normal text-[#4A6E92]">°C</span>
              </div>
            </div>
            <Thermometer className="h-4 w-4 text-[#F59E0B]" aria-hidden="true" />
          </div>

          <div className="panel-3d flex items-center justify-between rounded-md px-4 py-3">
            <div>
              <span className="text-[10px] font-semibold uppercase tracking-wider text-[#4A6E92]">
                Active Alerts
              </span>
              <div
                className={
                  unackAlertCount > 0
                    ? "mt-0.5 font-mono text-lg font-bold text-[#B91C1C] tabular-nums"
                    : "mt-0.5 font-mono text-lg font-bold text-[#047857] tabular-nums"
                }
              >
                {unackAlertCount}
              </div>
            </div>
            <span
              className={
                unackAlertCount > 0
                  ? "h-2.5 w-2.5 rounded-full bg-[#EF4444]"
                  : "h-2.5 w-2.5 rounded-full bg-[#10B981]"
              }
              aria-hidden="true"
            />
          </div>
        </div>
      </div>

      {/* Main 2-column responsive workspace (8px grid) */}
      <main className="mx-auto grid max-w-[1440px] grid-cols-1 gap-4 p-4 sm:p-6 lg:grid-cols-12">
        <section className="lg:col-span-8">
          {selectedMotor ? (
            <MotorDetailView
              motor={selectedMotorObj}
              history={selectedHistory}
              historyLoading={historyLoading}
              alerts={alerts}
              paused={paused}
              onBack={clearSelection}
              onClearFault={handleClearMotor}
              onAcknowledgeAlert={handleAcknowledge}
            />
          ) : (
            <FactoryOverview
              motors={motors}
              onlineNodeIds={onlineNodeIds}
              loading={loading}
              paused={paused}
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
