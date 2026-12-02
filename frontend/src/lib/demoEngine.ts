import type {
  AlertRecord,
  AlertSeverity,
  FaultInjectPayload,
  FaultType,
  MotorHealthStatus,
  MotorSnapshot,
  TelemetryHistoryPoint,
} from "../types/iiot";

interface MotorProfile {
  lineId: string;
  motorId: string;
  nodeId: string;
  nominalRpm: number;
  nominalTemp: number;
  nominalCurrent: number;
  baseVib: number;
}

interface MotorRuntime {
  profile: MotorProfile;
  rpm: number;
  temp: number;
  current: number;
  loadWander: number;
  phase1x: number;
  phase2x: number;
  phase3x: number;
  phaseHf1: number;
  phaseHf2: number;
  fault: FaultType | "healthy";
  severity: number;
  faultStartedMs: number | null;
  consecutiveBad: number;
  consecutiveGood: number;
  activeAlertId: number | null;
  activeSeverity: AlertSeverity | null;
}

const LINE_SPECS: ReadonlyArray<{
  lineId: string;
  rpm: number;
  temp: number;
  current: number;
  vib: number;
}> = [
  { lineId: "line-1", rpm: 1480, temp: 42.0, current: 11.5, vib: 0.55 },
  { lineId: "line-2", rpm: 1750, temp: 46.0, current: 14.0, vib: 0.62 },
  { lineId: "line-3", rpm: 1180, temp: 49.0, current: 18.5, vib: 0.7 },
];

const SAMPLE_RATE = 512;
const N_SAMPLES = 256;

function gaussianNoise(std: number): number {
  const u1 = Math.max(1e-7, Math.random());
  const u2 = Math.random();
  return std * Math.sqrt(-2.0 * Math.log(u1)) * Math.cos(2.0 * Math.PI * u2);
}

/** In-place radix-2 Cooley-Tukey FFT on real length-256 burst with Hann window. */
function computeSpectrum(signal: number[]): { freqs: number[]; mags: number[] } {
  const n = signal.length;
  const re = new Float64Array(n);
  const im = new Float64Array(n);

  let mean = 0;
  for (let i = 0; i < n; i++) mean += signal[i];
  mean /= n;

  let winSum = 0;
  for (let i = 0; i < n; i++) {
    const w = 0.5 * (1 - Math.cos((2 * Math.PI * i) / (n - 1)));
    winSum += w;
    re[i] = (signal[i] - mean) * w;
  }

  // Bit-reversal permutation
  let j = 0;
  for (let i = 1; i < n; i++) {
    let bit = n >> 1;
    while (j & bit) {
      j ^= bit;
      bit >>= 1;
    }
    j ^= bit;
    if (i < j) {
      const tr = re[i];
      re[i] = re[j];
      re[j] = tr;
    }
  }

  for (let len = 2; len <= n; len <<= 1) {
    const half = len >> 1;
    const angle = (-2 * Math.PI) / len;
    const wLenR = Math.cos(angle);
    const wLenI = Math.sin(angle);
    for (let i = 0; i < n; i += len) {
      let wR = 1;
      let wI = 0;
      for (let k = 0; k < half; k++) {
        const uR = re[i + k];
        const uI = im[i + k];
        const vR = re[i + k + half] * wR - im[i + k + half] * wI;
        const vI = re[i + k + half] * wI + im[i + k + half] * wR;
        re[i + k] = uR + vR;
        im[i + k] = uI + vI;
        re[i + k + half] = uR - vR;
        im[i + k + half] = uI - vI;
        const nextWR = wR * wLenR - wI * wLenI;
        wI = wR * wLenI + wI * wLenR;
        wR = nextWR;
      }
    }
  }

  const coherentGain = winSum / n;
  const bins = n / 2 + 1;
  const freqs: number[] = new Array(bins);
  const mags: number[] = new Array(bins);
  for (let k = 0; k < bins; k++) {
    freqs[k] = Number(((k * SAMPLE_RATE) / n).toFixed(2));
    const amp = (Math.hypot(re[k], im[k]) * 2.0) / (n * coherentGain);
    mags[k] = Number((k === 0 ? amp * 0.5 : amp).toFixed(4));
  }
  return { freqs, mags };
}

function bandPeak(freqs: number[], mags: number[], lo: number, hi: number): number {
  let maxVal = 0;
  for (let i = 0; i < freqs.length; i++) {
    if (freqs[i] >= lo && freqs[i] <= hi && mags[i] > maxVal) {
      maxVal = mags[i];
    }
  }
  return maxVal;
}

function bandEnergy(freqs: number[], mags: number[], lo: number, hi: number): number {
  let sumSq = 0;
  for (let i = 0; i < freqs.length; i++) {
    if (freqs[i] >= lo && freqs[i] <= hi) {
      sumSq += mags[i] * mags[i];
    }
  }
  return Math.sqrt(sumSq);
}

export class StaticDemoEngine {
  private readonly runtimes: MotorRuntime[] = [];
  private readonly history: Record<string, TelemetryHistoryPoint[]> = {};
  private alerts: AlertRecord[] = [];
  private nextAlertId = 1;

  constructor() {
    LINE_SPECS.forEach((line, lineIdx) => {
      for (let m = 1; m <= 4; m++) {
        const offset = (m - 2.5) * 0.5 + (lineIdx - 1) * 0.2;
        const motorId = `motor-${m}`;
        const nodeId = `${line.lineId}/${motorId}`;
        const profile: MotorProfile = {
          lineId: line.lineId,
          motorId,
          nodeId,
          nominalRpm: Number((line.rpm + offset * 12).toFixed(1)),
          nominalTemp: Number((line.temp + offset * 1.1).toFixed(1)),
          nominalCurrent: Number((line.current + offset * 0.4).toFixed(2)),
          baseVib: Number((line.vib + Math.abs(offset) * 0.03).toFixed(3)),
        };
        this.runtimes.push({
          profile,
          rpm: profile.nominalRpm,
          temp: profile.nominalTemp,
          current: profile.nominalCurrent,
          loadWander: 0,
          phase1x: Math.random() * Math.PI * 2,
          phase2x: Math.random() * Math.PI * 2,
          phase3x: Math.random() * Math.PI * 2,
          phaseHf1: 0,
          phaseHf2: 0,
          fault: "healthy",
          severity: 0.85,
          faultStartedMs: null,
          consecutiveBad: 0,
          consecutiveGood: 0,
          activeAlertId: null,
          activeSeverity: null,
        });
        this.history[nodeId] = [];
      }
    });

    // Backfill 24 ticks (12s) of healthy history so charts render immediately.
    const startMs = Date.now() - 24 * 500;
    for (let i = 0; i < 24; i++) {
      this.step(startMs + i * 500, false);
    }
  }

  public injectFault(payload: FaultInjectPayload): void {
    const nodeId = `${payload.line_id}/${payload.motor_id}`;
    const rt = this.runtimes.find((r) => r.profile.nodeId === nodeId);
    if (!rt) return;
    rt.fault = payload.fault_type;
    rt.severity = payload.severity;
    rt.faultStartedMs = Date.now();
  }

  public clearMotor(lineId: string, motorId: string): void {
    const nodeId = `${lineId}/${motorId}`;
    const rt = this.runtimes.find((r) => r.profile.nodeId === nodeId);
    if (!rt) return;
    rt.fault = "healthy";
    rt.faultStartedMs = null;
  }

  public clearAll(): void {
    for (const rt of this.runtimes) {
      rt.fault = "healthy";
      rt.faultStartedMs = null;
    }
  }

  public acknowledgeAlert(alertId: number): AlertRecord | null {
    const target = this.alerts.find((a) => a.id === alertId);
    if (!target) return null;
    target.acknowledged = true;
    target.acknowledged_at = new Date().toISOString();
    return { ...target };
  }

  public getAlerts(): AlertRecord[] {
    return this.alerts.map((a) => ({ ...a }));
  }

  public getHistory(lineId: string, motorId: string): TelemetryHistoryPoint[] {
    return (this.history[`${lineId}/${motorId}`] ?? []).slice();
  }

  public step(nowMs = Date.now(), emitAlerts = true): {
    motors: MotorSnapshot[];
    newAlerts: AlertRecord[];
  } {
    const timestamp = new Date(nowMs).toISOString();
    const motors: MotorSnapshot[] = [];
    const newAlerts: AlertRecord[] = [];

    for (const rt of this.runtimes) {
      const p = rt.profile;
      const fault = rt.fault;
      const sev = rt.severity;
      const elapsedS =
        fault !== "healthy" && rt.faultStartedMs !== null
          ? Math.max(0.1, (nowMs - rt.faultStartedMs) / 1000)
          : 0;
      const ramp = fault === "healthy" ? 0 : Math.min(1, Math.max(0.1, elapsedS / 10));

      rt.loadWander = Math.max(-0.5, Math.min(0.5, 0.92 * rt.loadWander + gaussianNoise(0.08)));

      let targetRpm = p.nominalRpm * (1 - 0.004 * rt.loadWander);
      let rpmJitter = gaussianNoise(2.5);
      if (fault === "misalignment") {
        targetRpm *= 1 - 0.015 * sev;
        rpmJitter = gaussianNoise(4.5 * sev);
      } else if (fault === "sudden_failure") {
        targetRpm *= Math.max(0.45, 1 - 0.38 * sev);
        rpmJitter = gaussianNoise(35 * sev);
      }
      rt.rpm = Math.max(200, Math.min(3600, 0.75 * rt.rpm + 0.25 * (targetRpm + rpmJitter)));

      let targetTemp = p.nominalTemp + 1.2 * rt.loadWander;
      let alpha = 0.08;
      if (fault === "bearing_wear") targetTemp += 10 * sev * ramp;
      else if (fault === "misalignment") targetTemp += 7 * sev * ramp;
      else if (fault === "overheating") {
        targetTemp += 48 * sev;
        alpha = 0.14;
      } else if (fault === "sudden_failure") {
        targetTemp += 32 * sev;
        alpha = 0.18;
      }
      rt.temp = (1 - alpha) * rt.temp + alpha * targetTemp + gaussianNoise(0.08);

      let targetCurr = p.nominalCurrent * (1 + 0.04 * rt.loadWander);
      let currNoise = gaussianNoise(0.12);
      if (fault === "bearing_wear") targetCurr *= 1 + 0.1 * sev * ramp;
      else if (fault === "overheating") targetCurr *= 1 + 0.14 * sev * ramp;
      else if (fault === "misalignment") {
        targetCurr *= 1 + 0.18 * sev;
        currNoise = gaussianNoise(0.3 * sev);
      } else if (fault === "sudden_failure") {
        targetCurr *= 1 + 0.75 * sev;
        currNoise = gaussianNoise(1.1 * sev);
      }
      rt.current = Math.max(0.5, 0.65 * rt.current + 0.35 * (targetCurr + currNoise));

      const f1 = rt.rpm / 60;
      const w1 = 2 * Math.PI * f1;
      const w2 = 2 * w1;
      const w3 = 3 * w1;
      const whf1 = 2 * Math.PI * 156;
      const whf2 = 2 * Math.PI * 204;

      let amp1 = p.baseVib * (1.05 + 0.08 * rt.loadWander);
      let amp2 = p.baseVib * 0.28;
      let amp3 = p.baseVib * 0.12;
      let ampHf = 0;
      let noiseStd = p.baseVib * 0.24;

      if (fault === "bearing_wear") {
        amp1 *= 1 + 0.25 * sev * ramp;
        ampHf = p.baseVib * (2.6 * sev * ramp);
        noiseStd *= 1 + 0.9 * sev * ramp;
      } else if (fault === "overheating") {
        amp1 *= 1 + 0.35 * sev * ramp;
        noiseStd *= 1 + 0.2 * sev * ramp;
      } else if (fault === "misalignment") {
        amp1 *= 1 + 0.85 * sev;
        amp2 = p.baseVib * (4.8 * sev);
        amp3 = p.baseVib * (1.4 * sev);
        noiseStd *= 1 + 0.4 * sev;
      } else if (fault === "sudden_failure") {
        amp1 *= 1 + 2.8 * sev;
        amp2 *= 1 + 3.2 * sev;
        ampHf = p.baseVib * 2.2 * sev;
        noiseStd = p.baseVib * (4.2 * sev);
      }

      const wave = new Array<number>(N_SAMPLES);
      for (let i = 0; i < N_SAMPLES; i++) {
        const ti = i / SAMPLE_RATE;
        let v =
          amp1 * Math.sin(w1 * ti + rt.phase1x) +
          amp2 * Math.sin(w2 * ti + rt.phase2x) +
          amp3 * Math.sin(w3 * ti + rt.phase3x) +
          gaussianNoise(noiseStd);
        if (ampHf > 0) {
          v +=
            ampHf *
            (0.7 * Math.sin(whf1 * ti + rt.phaseHf1) +
              0.5 * Math.sin(whf2 * ti + rt.phaseHf2));
        }
        wave[i] = Number(v.toFixed(4));
      }

      if (fault === "bearing_wear" && ramp > 0.15) {
        const spikes = Math.max(3, Math.floor(5 * sev * ramp));
        const imp = p.baseVib * (9.5 * sev * ramp);
        for (let s = 0; s < spikes; s++) {
          const idx = 2 + Math.floor(Math.random() * (N_SAMPLES - 6));
          const sign = Math.random() < 0.5 ? -1 : 1;
          wave[idx] += sign * imp;
          wave[idx + 1] -= sign * imp * 0.55;
        }
      } else if (fault === "sudden_failure") {
        const spikes = Math.max(6, Math.floor(14 * sev));
        for (let s = 0; s < spikes; s++) {
          const idx = Math.floor(Math.random() * N_SAMPLES);
          wave[idx] += (Math.random() < 0.5 ? -1 : 1) * p.baseVib * (10 * sev);
        }
      }

      const twoPi = 2 * Math.PI;
      rt.phase1x = (rt.phase1x + w1 * 0.5) % twoPi;
      rt.phase2x = (rt.phase2x + w2 * 0.5) % twoPi;
      rt.phase3x = (rt.phase3x + w3 * 0.5) % twoPi;
      rt.phaseHf1 = (rt.phaseHf1 + whf1 * 0.5) % twoPi;
      rt.phaseHf2 = (rt.phaseHf2 + whf2 * 0.5) % twoPi;

      let sumSq = 0;
      let peak = 0;
      let meanW = 0;
      for (const v of wave) {
        sumSq += v * v;
        if (Math.abs(v) > peak) peak = Math.abs(v);
        meanW += v;
      }
      meanW /= N_SAMPLES;
      const vibRms = Math.sqrt(sumSq / N_SAMPLES);
      let m2 = 0;
      let m4 = 0;
      for (const v of wave) {
        const d = v - meanW;
        m2 += d * d;
        m4 += d * d * d * d;
      }
      m2 /= N_SAMPLES;
      m4 /= N_SAMPLES;
      const kurtosis = m2 > 1e-9 ? m4 / (m2 * m2) : 3.0;

      const { freqs, mags } = computeSpectrum(wave);
      const fNom = p.nominalRpm / 60;
      const a1 = bandPeak(freqs, mags, 0.8 * fNom, 1.2 * fNom);
      const a2 = bandPeak(freqs, mags, 1.8 * fNom, 2.2 * fNom);
      const ratio2x1x = a2 / Math.max(a1, 1e-6);
      const hfRatio = bandEnergy(freqs, mags, 120, 256) / p.baseVib;
      const rmsRatio = vibRms / p.baseVib;
      const tempDelta = rt.temp - p.nominalTemp;
      const currRatio = rt.current / p.nominalCurrent;
      const rpmDev = Math.abs(rt.rpm - p.nominalRpm) / p.nominalRpm;

      // Anomaly penalty mirroring Isolation Forest boundary calibration
      let penalty = 0;
      const reasons: string[] = [];
      if (rmsRatio > 1.45) {
        penalty += (rmsRatio - 1.45) * 28;
        reasons.push(`high overall vibration RMS (${rmsRatio.toFixed(2)})`);
      }
      if (ratio2x1x > 0.7) {
        penalty += (ratio2x1x - 0.7) * 32;
        reasons.push(`2x RPM misalignment harmonic (${ratio2x1x.toFixed(2)})`);
      }
      if (hfRatio > 0.75) {
        penalty += (hfRatio - 0.75) * 30;
        reasons.push(`elevated high-freq bearing energy (${hfRatio.toFixed(2)})`);
      }
      if (kurtosis > 4.0) {
        penalty += (kurtosis - 4.0) * 10;
        reasons.push(`impulsive vibration spikes (kurtosis) (${kurtosis.toFixed(2)})`);
      }
      if (tempDelta > 6.5) {
        penalty += (tempDelta - 6.5) * 2.1;
        reasons.push(`winding temperature rise (${tempDelta.toFixed(2)})`);
      }
      if (currRatio > 1.15) {
        penalty += (currRatio - 1.15) * 45;
        reasons.push(`abnormal motor current draw (${currRatio.toFixed(2)})`);
      }
      if (rpmDev > 0.05) {
        penalty += (rpmDev - 0.05) * 120;
        reasons.push(`shaft speed drop (${(rpmDev * 100).toFixed(1)}%)`);
      }

      const healthScore = Number(
        Math.max(0, Math.min(100, 99.2 - penalty - Math.random() * 2.5)).toFixed(1)
      );
      const status: MotorHealthStatus =
        healthScore < 40 ? "critical" : healthScore < 70 ? "warning" : "healthy";

      if (emitAlerts) {
        if (healthScore < 70) {
          rt.consecutiveBad += 1;
          rt.consecutiveGood = 0;
          const desired: AlertSeverity = healthScore < 40 ? "critical" : "warning";
          if (
            rt.consecutiveBad >= 4 &&
            (rt.activeAlertId === null ||
              (rt.activeSeverity === "warning" && desired === "critical"))
          ) {
            const alert: AlertRecord = {
              id: this.nextAlertId++,
              node_id: p.nodeId,
              line_id: p.lineId,
              motor_id: p.motorId,
              severity: desired,
              health_score: healthScore,
              message: `${desired.toUpperCase()}: ${reasons.slice(0, 3).join("; ") || "multivariate anomaly"} (health=${healthScore.toFixed(1)}/100)`,
              created_at: timestamp,
              acknowledged: false,
              acknowledged_at: null,
            };
            this.alerts = [alert, ...this.alerts].slice(0, 100);
            rt.activeAlertId = alert.id;
            rt.activeSeverity = desired;
            newAlerts.push(alert);
          }
        } else {
          rt.consecutiveBad = 0;
          if (healthScore >= 75) {
            rt.consecutiveGood += 1;
            if (rt.consecutiveGood >= 4) {
              rt.activeAlertId = null;
              rt.activeSeverity = null;
            }
          } else {
            rt.consecutiveGood = 0;
          }
        }
      }

      const histList = this.history[p.nodeId];
      histList.push({
        timestamp,
        line_id: p.lineId,
        motor_id: p.motorId,
        node_id: p.nodeId,
        rpm: Number(rt.rpm.toFixed(2)),
        temperature_c: Number(rt.temp.toFixed(2)),
        current_a: Number(rt.current.toFixed(3)),
        vibration_rms: Number(vibRms.toFixed(4)),
        vibration_peak: Number(peak.toFixed(4)),
        health_score: healthScore,
      });
      if (histList.length > 180) histList.shift();

      motors.push({
        line_id: p.lineId,
        motor_id: p.motorId,
        node_id: p.nodeId,
        last_seen: timestamp,
        rpm: Number(rt.rpm.toFixed(2)),
        temperature_c: Number(rt.temp.toFixed(2)),
        current_a: Number(rt.current.toFixed(3)),
        vibration_rms: Number(vibRms.toFixed(4)),
        vibration_peak: Number(peak.toFixed(4)),
        sample_rate_hz: SAMPLE_RATE,
        vibration_waveform: wave,
        health_score: healthScore,
        status,
        active_alert_id: rt.activeAlertId,
        features: {
          kurtosis: Number(kurtosis.toFixed(2)),
          ratio_2x_1x: Number(ratio2x1x.toFixed(2)),
          hf_band_ratio: Number(hfRatio.toFixed(2)),
          vib_rms_ratio: Number(rmsRatio.toFixed(2)),
        },
        spectrum_hz: freqs,
        spectrum_mag: mags,
      });
    }

    return { motors, newAlerts };
  }
}
