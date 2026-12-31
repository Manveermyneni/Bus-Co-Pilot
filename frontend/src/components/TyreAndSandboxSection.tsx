import { useState, type FormEvent } from 'react';
import {
  AlertCircle,
  AlertTriangle,
  CheckCircle2,
  FlaskConical,
  History,
  Play,
  RotateCcw,
  ShieldAlert,
} from 'lucide-react';
import {
  Area,
  CartesianGrid,
  ComposedChart,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { useBusTyreHistory, useBusTyres, useWhatIf } from '../api';
import { Card } from './Card';
import { EmptyState } from './EmptyState';
import { ErrorState } from './ErrorState';
import { RiskBadge } from './RiskBadge';
import { Skeleton } from './Skeleton';
import { formatScore } from '../lib/format';

const TYRE_LABELS: Record<string, string> = {
  tyre_fl_kpa: 'FL',
  tyre_fr_kpa: 'FR',
  tyre_rlo_kpa: 'RL-Outer',
  tyre_rli_kpa: 'RL-Inner',
  tyre_rri_kpa: 'RR-Inner',
  tyre_rro_kpa: 'RR-Outer',
};

const TYRE_ORDER = [
  'tyre_fl_kpa',
  'tyre_fr_kpa',
  'tyre_rlo_kpa',
  'tyre_rli_kpa',
  'tyre_rri_kpa',
  'tyre_rro_kpa',
];

function getTyreBadgeStyle(status: string) {
  if (status === 'Critical' || status === 'Sudden loss' || status === 'Leak suspected') {
    return {
      cls: 'border-2 border-solid border-risk-high bg-red-50 text-risk-high dark:bg-red-500/20 dark:text-red-200',
      Icon: ShieldAlert,
    };
  }
  if (status === 'Watch') {
    return {
      cls: 'border-2 border-dashed border-risk-medium bg-amber-50 text-risk-medium dark:bg-amber-500/15 dark:text-amber-300',
      Icon: AlertTriangle,
    };
  }
  return {
    cls: 'border border-solid border-risk-low bg-emerald-50 text-risk-low dark:bg-emerald-500/15 dark:text-emerald-300',
    Icon: CheckCircle2,
  };
}

function getFlagBadgeStyle(flag: string) {
  if (flag === 'Inspect before reuse' || flag === 'Repeated damage - consider replacement') {
    return {
      cls: 'border-2 border-solid border-risk-high bg-red-50 text-risk-high dark:bg-red-500/20 dark:text-red-200',
      Icon: ShieldAlert,
    };
  }
  if (flag === 'Previously punctured - watch') {
    return {
      cls: 'border-2 border-dashed border-risk-medium bg-amber-50 text-risk-medium dark:bg-amber-500/15 dark:text-amber-300',
      Icon: AlertCircle,
    };
  }
  return {
    cls: 'border border-solid border-risk-low bg-emerald-50 text-risk-low dark:bg-emerald-500/15 dark:text-emerald-300',
    Icon: CheckCircle2,
  };
}

interface TyreAndSandboxSectionProps {
  busId: string;
  activeDay: number;
}

export function TyreAndSandboxSection({ busId, activeDay }: TyreAndSandboxSectionProps) {
  const tyresQuery = useBusTyres(busId, 60);
  const historyQuery = useBusTyreHistory(busId);
  const whatIfMutation = useWhatIf();

  const [selectedTyre, setSelectedTyre] = useState<string>('tyre_fl_kpa');
  const [daysToApply, setDaysToApply] = useState<number>(5);
  const [overrides, setOverrides] = useState<Record<string, string>>({});

  const seriesList = tyresQuery.data?.series ?? [];
  const activeSeries = seriesList.find((s) => s.tyre_position === selectedTyre) ?? seriesList[0];

  const chartData = (activeSeries?.points ?? []).map((pt) => ({
    day: pt.day,
    pressure_kpa: pt.pressure_kpa,
    baseline_kpa: pt.baseline_kpa,
    band: [Math.round(pt.baseline_kpa * 0.9), pt.baseline_kpa] as [number, number],
  }));

  const handleOverrideChange = (key: string, val: string) => {
    setOverrides((prev) => ({ ...prev, [key]: val }));
  };

  const handleRunTest = (e: FormEvent) => {
    e.preventDefault();
    const numericOverrides: Record<string, number> = {};
    for (const [k, v] of Object.entries(overrides)) {
      if (v.trim() !== '') {
        const parsed = Number(v);
        if (!Number.isNaN(parsed)) {
          numericOverrides[k] = parsed;
        }
      }
    }
    whatIfMutation.mutate({
      bus_id: busId,
      day: activeDay,
      overrides: numericOverrides,
      apply_to_last_n_days: daysToApply,
    });
  };

  const handleReset = () => {
    setOverrides({});
    whatIfMutation.reset();
  };

  return (
    <div className="space-y-6">
      {/* (1) Tyre Health Card (2x3 grid of tyre chips) */}
      <Card className="p-5 space-y-4">
        <div>
          <h2 className="text-sm font-bold">Tyre Health (Rule-Based Monitor)</h2>
          <p className="text-xs text-slate-600 dark:text-slate-400">
            Select any tyre position to view its 60-day pressure trend vs bus baseline
          </p>
        </div>

        {tyresQuery.isLoading ? (
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
            {Array.from({ length: 6 }).map((_, i) => (
              <Skeleton key={i} className="h-16 w-full" />
            ))}
          </div>
        ) : tyresQuery.isError ? (
          <ErrorState
            message={(tyresQuery.error as Error).message}
            onRetry={() => void tyresQuery.refetch()}
          />
        ) : (
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
            {TYRE_ORDER.map((pos) => {
              const s = seriesList.find((item) => item.tyre_position === pos);
              const latestPt = s?.points[s.points.length - 1];
              const status = latestPt?.status ?? 'OK';
              const { cls, Icon } = getTyreBadgeStyle(status);
              const isSelected = selectedTyre === pos;
              return (
                <button
                  key={pos}
                  type="button"
                  onClick={() => setSelectedTyre(pos)}
                  aria-pressed={isSelected}
                  className={`p-3 rounded-xl text-left transition-all flex flex-col gap-1 ${cls} ${
                    isSelected ? 'ring-2 ring-primary ring-offset-1' : ''
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-bold">{TYRE_LABELS[pos]}</span>
                    <Icon className="w-4 h-4 shrink-0" aria-hidden="true" />
                  </div>
                  <div className="text-sm font-bold tabular-nums">
                    {latestPt ? `${latestPt.pressure_kpa.toFixed(0)} kPa` : '—'}
                  </div>
                  <div className="text-[11px] font-medium">{status}</div>
                </button>
              );
            })}
          </div>
        )}
      </Card>

      {/* (1b) Tyre History Timeline directly under Tyre Health card */}
      <Card className="p-5 space-y-4">
        <div className="flex items-center gap-2">
          <History className="w-4 h-4 text-primary dark:text-indigo-300" aria-hidden="true" />
          <h2 className="text-sm font-bold">Tyre History &amp; Condition Flags</h2>
        </div>

        {historyQuery.isLoading ? (
          <Skeleton className="h-28 w-full" />
        ) : historyQuery.isError ? (
          <ErrorState
            message={(historyQuery.error as Error).message}
            onRetry={() => void historyQuery.refetch()}
          />
        ) : (
          <div className="space-y-4">
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
              {(historyQuery.data?.history ?? []).map((rec) => {
                const { cls, Icon } = getFlagBadgeStyle(rec.flag);
                return (
                  <div
                    key={rec.tyre_position}
                    className="p-3 rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50/70 dark:bg-slate-800/50 space-y-1.5 text-xs"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-bold">{TYRE_LABELS[rec.tyre_position] ?? rec.tyre_position}</span>
                      <span
                        className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-semibold ${cls}`}
                      >
                        <Icon className="w-3 h-3 shrink-0" aria-hidden="true" />
                        <span>{rec.flag}</span>
                      </span>
                    </div>
                    <p className="text-slate-600 dark:text-slate-400">
                      {rec.last_event_day !== null
                        ? `Last event: Day ${rec.last_event_day} · ${rec.cause} · ${rec.inspection_status}`
                        : 'No recorded damage events'}
                    </p>
                    <p className="text-[11px] text-slate-700 dark:text-slate-300">{rec.message}</p>
                  </div>
                );
              })}
            </div>

            {(historyQuery.data?.events ?? []).length > 0 ? (
              <div className="border-t border-slate-200 dark:border-slate-800 pt-3">
                <h3 className="text-xs font-semibold mb-2">Event Timeline</h3>
                <ol className="space-y-1.5 text-xs">
                  {(historyQuery.data?.events ?? []).map((ev, idx) => (
                    <li
                      key={`${ev.tyre_position}-${ev.day}-${idx}`}
                      className="flex flex-wrap items-center gap-2 text-slate-700 dark:text-slate-300"
                    >
                      <span className="font-mono font-semibold text-primary dark:text-indigo-300 tabular-nums">
                        Day {ev.day}
                      </span>
                      <span className="font-semibold">
                        {TYRE_LABELS[ev.tyre_position] ?? ev.tyre_position}
                      </span>
                      <span>· {ev.cause}</span>
                      <span className="px-1.5 py-0.5 rounded bg-slate-200 dark:bg-slate-700 text-[10px] font-medium">
                        {ev.inspection_status}
                      </span>
                      {ev.resolution_day !== null && (
                        <span className="text-slate-500 tabular-nums">
                          (resolved Day {ev.resolution_day})
                        </span>
                      )}
                    </li>
                  ))}
                </ol>
              </div>
            ) : (
              <EmptyState title="No tyre damage events on timeline" />
            )}
          </div>
        )}
      </Card>

      {/* (2) Per-tyre 60-day pressure chart with baseline band */}
      <Card className="p-5 space-y-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-sm font-bold">
              {TYRE_LABELS[selectedTyre] ?? selectedTyre} — 60-Day Pressure vs Baseline Band
            </h2>
            <p className="text-xs text-slate-600 dark:text-slate-400">
              Shaded band shows Watch zone boundary (90%–100% of causal baseline median)
            </p>
          </div>
        </div>
        <div
          className="h-56 w-full"
          role="img"
          aria-label={`${TYRE_LABELS[selectedTyre]} tyre pressure over last 60 days with baseline band`}
        >
          <ResponsiveContainer width="100%" height="100%">
            <ComposedChart data={chartData}>
              <CartesianGrid strokeDasharray="3 3" stroke="#94a3b8" opacity={0.2} />
              <XAxis dataKey="day" tick={{ fontSize: 11 }} />
              <YAxis domain={['auto', 'auto']} tick={{ fontSize: 11 }} width={46} />
              <Tooltip />
              <Area
                type="monotone"
                dataKey="band"
                name="Normal band (90-100%)"
                stroke="none"
                fill="#15803D"
                fillOpacity={0.14}
                isAnimationActive={false}
              />
              <Line
                type="monotone"
                dataKey="baseline_kpa"
                name="Baseline (kPa)"
                stroke="#15803D"
                strokeDasharray="4 3"
                strokeWidth={1.3}
                dot={false}
                isAnimationActive={false}
              />
              <Line
                type="monotone"
                dataKey="pressure_kpa"
                name="Pressure (kPa)"
                stroke="#1D0A69"
                strokeWidth={2}
                dot={false}
                isAnimationActive={false}
              />
            </ComposedChart>
          </ResponsiveContainer>
        </div>
      </Card>

      {/* (3) Scenario Test (sandbox) panel */}
      <Card className="overflow-hidden">
        <div className="bg-amber-200 dark:bg-amber-500/25 text-amber-950 dark:text-amber-100 px-4 py-2 text-xs font-bold flex items-center gap-2 border-b border-amber-400/50">
          <FlaskConical className="w-4 h-4 shrink-0" aria-hidden="true" />
          <span>Sandbox - nothing is saved</span>
        </div>

        <div className="p-5 space-y-4">
          <div>
            <h2 className="text-sm font-bold">Scenario Test (sandbox)</h2>
            <p className="text-xs text-slate-600 dark:text-slate-400">
              Override engine sensors or tyre pressures in memory for {busId} (Day {activeDay}) to
              test how the model and rules respond.
            </p>
          </div>

          <form onSubmit={handleRunTest} className="space-y-4">
            <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3 text-xs">
              <label className="space-y-1">
                <span className="font-medium">Coolant (°C)</span>
                <input
                  type="number"
                  step="0.1"
                  value={overrides.coolant_temp_c ?? ''}
                  onChange={(e) => handleOverrideChange('coolant_temp_c', e.target.value)}
                  placeholder="e.g. 96"
                  className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-bg dark:bg-slate-800 px-2.5 py-1.5"
                />
              </label>
              <label className="space-y-1">
                <span className="font-medium">Oil Pressure (kPa)</span>
                <input
                  type="number"
                  step="1"
                  value={overrides.oil_pressure_kpa ?? ''}
                  onChange={(e) => handleOverrideChange('oil_pressure_kpa', e.target.value)}
                  placeholder="e.g. 320"
                  className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-bg dark:bg-slate-800 px-2.5 py-1.5"
                />
              </label>
              <label className="space-y-1">
                <span className="font-medium">Battery (V)</span>
                <input
                  type="number"
                  step="0.1"
                  value={overrides.battery_voltage ?? ''}
                  onChange={(e) => handleOverrideChange('battery_voltage', e.target.value)}
                  placeholder="e.g. 26.2"
                  className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-bg dark:bg-slate-800 px-2.5 py-1.5"
                />
              </label>
              <label className="space-y-1">
                <span className="font-medium">Days to apply</span>
                <select
                  value={daysToApply}
                  onChange={(e) => setDaysToApply(Number(e.target.value))}
                  className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-bg dark:bg-slate-800 px-2.5 py-1.5"
                >
                  {[1, 3, 5, 7, 10, 14].map((n) => (
                    <option key={n} value={n}>
                      Last {n} day{n > 1 ? 's' : ''}
                    </option>
                  ))}
                </select>
              </label>
            </div>

            <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3 text-xs">
              {TYRE_ORDER.map((pos) => (
                <label key={pos} className="space-y-1">
                  <span className="font-medium">{TYRE_LABELS[pos]} (kPa)</span>
                  <input
                    type="number"
                    step="1"
                    value={overrides[pos] ?? ''}
                    onChange={(e) => handleOverrideChange(pos, e.target.value)}
                    placeholder="e.g. 500"
                    className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-bg dark:bg-slate-800 px-2.5 py-1.5"
                  />
                </label>
              ))}
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <button
                type="submit"
                disabled={whatIfMutation.isPending}
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-primary text-white text-xs font-semibold hover:opacity-90 disabled:opacity-50"
              >
                <Play className="w-3.5 h-3.5" aria-hidden="true" />
                {whatIfMutation.isPending ? 'Running...' : 'Run Test'}
              </button>
              <button
                type="button"
                onClick={handleReset}
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-slate-300 dark:border-slate-700 text-xs font-semibold hover:bg-slate-100 dark:hover:bg-slate-800"
              >
                <RotateCcw className="w-3.5 h-3.5" aria-hidden="true" />
                Reset
              </button>
            </div>
          </form>

          {whatIfMutation.isError && (
            <ErrorState message={(whatIfMutation.error as Error).message} />
          )}

          {whatIfMutation.data && (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4 pt-2 border-t border-slate-200 dark:border-slate-800">
              {(
                [
                  ['Before', whatIfMutation.data.before],
                  ['After (Sandbox)', whatIfMutation.data.after],
                ] as const
              ).map(([title, snap]) => (
                <div
                  key={title}
                  className="p-4 rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50/70 dark:bg-slate-800/50 space-y-2 text-xs"
                >
                  <div className="flex items-center justify-between">
                    <h3 className="font-bold text-sm">{title}</h3>
                    <RiskBadge band={snap.risk_band} />
                  </div>
                  <p className="text-lg font-bold tabular-nums">
                    {formatScore(snap.risk_score)} / 100
                  </p>
                  <ul className="list-disc list-inside space-y-0.5 text-slate-700 dark:text-slate-300">
                    {snap.top_reasons.map((r, i) => (
                      <li key={i}>{r}</li>
                    ))}
                  </ul>
                  <div className="pt-2 border-t border-slate-200 dark:border-slate-700 grid grid-cols-2 gap-1">
                    {snap.tyre_statuses.map((ts) => (
                      <div key={ts.tyre_position} className="text-[11px] tabular-nums">
                        <strong>{TYRE_LABELS[ts.tyre_position] ?? ts.tyre_position}:</strong>{' '}
                        {ts.pressure_kpa.toFixed(0)} kPa ({ts.status})
                      </div>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </Card>
    </div>
  );
}
