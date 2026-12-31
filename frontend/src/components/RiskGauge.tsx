import type { RiskBand } from '../types';
import { formatScore } from '../lib/format';

interface RiskGaugeProps {
  score: number;
  band: RiskBand;
  size?: number;
}

const STROKE_COLORS: Record<RiskBand, string> = {
  Low: '#10b981',
  Medium: '#f59e0b',
  High: '#ef4444',
};

export function RiskGauge({ score, band, size = 180 }: RiskGaugeProps) {
  const clamped = Math.max(0, Math.min(100, score));
  const radius = 70;
  const circumference = Math.PI * radius;
  const dashOffset = circumference * (1 - clamped / 100);

  return (
    <div className="flex flex-col items-center">
      <svg
        width={size}
        height={size * 0.62}
        viewBox="0 0 180 112"
        role="img"
        aria-label={`Risk score ${formatScore(clamped)} out of 100 (${band} Risk)`}
      >
        {/* Background arc */}
        <path
          d="M 20 96 A 70 70 0 0 1 160 96"
          fill="none"
          stroke="currentColor"
          strokeWidth="14"
          strokeLinecap="round"
          className="text-slate-200 dark:text-slate-800"
        />
        {/* Active arc */}
        <path
          d="M 20 96 A 70 70 0 0 1 160 96"
          fill="none"
          stroke={STROKE_COLORS[band]}
          strokeWidth="14"
          strokeLinecap="round"
          strokeDasharray={circumference}
          strokeDashoffset={dashOffset}
          style={{ transition: 'stroke-dashoffset 350ms ease' }}
        />
        <text
          x="90"
          y="78"
          textAnchor="middle"
          className="fill-slate-900 dark:fill-slate-100 text-3xl font-bold"
        >
          {formatScore(clamped)}
        </text>
        <text
          x="90"
          y="98"
          textAnchor="middle"
          className="fill-slate-500 dark:fill-slate-400 text-xs font-medium"
        >
          {band} Risk · / 100
        </text>
      </svg>
    </div>
  );
}
