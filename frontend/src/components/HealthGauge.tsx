import type { MotorHealthStatus } from "../types/iiot";

interface HealthGaugeProps {
  score: number;
  status: MotorHealthStatus;
}

const STATUS_COLORS: Record<MotorHealthStatus, string> = {
  healthy: "#10B981",
  warning: "#F59E0B",
  critical: "#EF4444",
};

// Darker text tones keep the status label readable on a white card.
const STATUS_TEXT_COLORS: Record<MotorHealthStatus, string> = {
  healthy: "#047857",
  warning: "#B45309",
  critical: "#B91C1C",
};

const STATUS_LABELS: Record<MotorHealthStatus, string> = {
  healthy: "Nominal",
  warning: "Warning",
  critical: "Critical",
};

export function HealthGauge({ score, status }: HealthGaugeProps) {
  const clamped = Math.max(0, Math.min(100, score));
  const strokeColor = STATUS_COLORS[status];

  const radius = 56;
  const strokeWidth = 10;
  const circumference = Math.PI * radius;
  const filled = (clamped / 100) * circumference;

  return (
    <div className="well-3d flex flex-col items-center justify-center rounded-md px-3 py-3">
      <svg
        viewBox="0 0 140 86"
        className="w-44 overflow-visible"
        role="img"
        aria-label={`Motor health score ${clamped.toFixed(1)} out of 100 (${STATUS_LABELS[status]})`}
      >
        <defs>
          <filter id="gauge-bevel" x="-10%" y="-10%" width="120%" height="120%">
            <feDropShadow dx="0" dy="1" stdDeviation="1.2" floodColor="#0A4A8F" floodOpacity="0.28" />
          </filter>
        </defs>
        <path
          d="M 14 74 A 56 56 0 0 1 126 74"
          fill="none"
          stroke="#D3EBF4"
          strokeWidth={strokeWidth + 2}
          strokeLinecap="round"
        />
        <path
          d="M 14 74 A 56 56 0 0 1 126 74"
          fill="none"
          stroke={strokeColor}
          strokeWidth={strokeWidth}
          strokeLinecap="round"
          strokeDasharray={`${filled} ${circumference}`}
          filter="url(#gauge-bevel)"
          style={{ transition: "stroke-dasharray 250ms ease, stroke 250ms ease" }}
        />
        <text
          x="70"
          y="58"
          textAnchor="middle"
          fill="#0A3566"
          className="font-mono text-[24px] font-bold tabular-nums"
        >
          {clamped.toFixed(1)}
        </text>
        <text
          x="70"
          y="74"
          textAnchor="middle"
          fill={STATUS_TEXT_COLORS[status]}
          className="text-[11px] font-semibold"
        >
          {STATUS_LABELS[status]}
        </text>
      </svg>
      <div className="mt-1 flex w-40 justify-between font-mono text-[10px] text-[#4A6E92] tabular-nums">
        <span>0</span>
        <span>Warn 70 · Crit 40</span>
        <span>100</span>
      </div>
    </div>
  );
}
