import { AlertTriangle, Cpu, Info, Radio, ShieldCheck } from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {
  useGovernance,
  useModelImportance,
  useModelPerformance,
  useOpsModelReports,
} from '../api';
import { Card } from '../components/Card';
import { EmptyState } from '../components/EmptyState';
import { ErrorState } from '../components/ErrorState';
import { Skeleton, SkeletonCard } from '../components/Skeleton';
import { StatCard } from '../components/StatCard';
import { formatLeadTime, formatMetric } from '../lib/format';

const PLOT_LABELS: { key: string; title: string }[] = [
  { key: 'pr_curve', title: 'Precision–Recall Curve' },
  { key: 'calibration_curve', title: 'Calibration Curve' },
  { key: 'lead_time_histogram', title: 'Lead-Time Histogram' },
  { key: 'confusion_matrix', title: 'Confusion Matrix' },
];

interface HeadlineCI {
  pr_auc_95_ci?: [number, number];
  event_recall_95_ci?: [number, number];
  precision_at_top5_95_ci?: [number, number];
  events_total?: number;
  events_detected?: number;
  bootstrap_resamples?: number;
}

function fmtCi(ci?: [number, number]): string {
  if (!ci || ci.length !== 2) return '';
  return `95% CI [${ci[0].toFixed(3)}, ${ci[1].toFixed(3)}]`;
}

export function ModelPerformancePage() {
  const perfQuery = useModelPerformance();
  const impQuery = useModelImportance();
  const govQuery = useGovernance();
  const opsReportsQuery = useOpsModelReports();

  if (perfQuery.isLoading) {
    return (
      <div className="space-y-6">
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
          {Array.from({ length: 4 }).map((_, i) => (
            <SkeletonCard key={i} />
          ))}
        </div>
        <Card className="p-5">
          <Skeleton className="h-64 w-full" />
        </Card>
      </div>
    );
  }

  if (perfQuery.isError || !perfQuery.data) {
    return (
      <ErrorState
        message={(perfQuery.error as Error | null)?.message ?? 'Failed to load model performance.'}
        onRetry={() => void perfQuery.refetch()}
      />
    );
  }

  const m = perfQuery.data;
  const randomRow = m.comparison_table.find((r) =>
    r.model.toLowerCase().includes('fixed-schedule')
  );
  const topImp = [...(impQuery.data?.items ?? [])].slice(0, 15).reverse();

  const meta = (govQuery.data?.metadata ?? {}) as {
    headline_metrics_with_ci?: HeadlineCI;
  };
  const hci = meta.headline_metrics_with_ci;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold tracking-tight">Model Performance</h1>
        <p className="text-sm text-slate-600 dark:text-slate-400">
          Chronological holdout evaluation on <strong>synthetic data</strong> · Headline model:{' '}
          <span className="font-semibold">{m.headline_model}</span>
          {hci?.events_total
            ? ` · ${hci.events_total} eligible test breakdown events (${hci.bootstrap_resamples ?? 1000} bus-cluster bootstrap resamples)`
            : ''}
        </p>
      </div>

      {/* Headline Metric StatCards with 95% CIs */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard
          label="PR-AUC"
          value={formatMetric(m.pr_auc, 4)}
          subtitle={
            [
              fmtCi(hci?.pr_auc_95_ci),
              randomRow ? `vs ${formatMetric(randomRow.pr_auc, 3)} fixed` : '',
            ]
              .filter(Boolean)
              .join(' · ')
          }
          accent="indigo"
        />
        <StatCard
          label="Event-Level Recall"
          value={m.event_recall}
          subtitle={fmtCi(hci?.event_recall_95_ci) || 'Eligible test events'}
          accent="green"
        />
        <StatCard
          label="Median Lead Time"
          value={formatLeadTime(m.median_lead_time_days)}
          subtitle="Warning before breakdown"
        />
        <StatCard
          label="Alerts / Day"
          value={formatMetric(m.alerts_per_day, 2)}
          subtitle={`P@Top-5: ${formatMetric(m.precision_at_top5, 3)} ${fmtCi(hci?.precision_at_top5_95_ci)}`}
          accent="amber"
        />
      </div>

      {/* How scores are calculated + Real Telemetry Mapping */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <Card className="p-5 bg-primary-tint/70 dark:bg-indigo-950/20 border-primary/20 dark:border-indigo-900/50">
          <div className="flex items-start gap-2.5">
            <Cpu className="w-5 h-5 text-primary dark:text-indigo-300 shrink-0 mt-0.5" aria-hidden="true" />
            <div className="space-y-1.5">
              <h2 className="text-sm font-bold text-primary dark:text-indigo-200">
                How scores are calculated
              </h2>
              <p className="text-xs leading-relaxed text-slate-800 dark:text-slate-200">
                Each bus-day score (0–100) estimates the probability of an engine breakdown in the
                next 7 days using a tuned, sigmoid-calibrated RandomForest trained on causal 3/7/14-day
                rolling trends and each bus&apos;s own normal baseline (days t-45..t-15, excluding
                pre-breakdown days). Local top-3 explanations come from SHAP on the uncalibrated
                underlying forest.
              </p>
            </div>
          </div>
        </Card>

        <Card className="p-5 bg-slate-50 dark:bg-slate-900 border-slate-300 dark:border-slate-700">
          <div className="flex items-start gap-2.5">
            <Radio className="w-5 h-5 text-primary dark:text-indigo-300 shrink-0 mt-0.5" aria-hidden="true" />
            <div className="space-y-1.5">
              <h2 className="text-sm font-bold">Mapping CSV Readings to Real Telemetry</h2>
              <p className="text-xs leading-relaxed text-slate-700 dark:text-slate-300">
                In a live depot deployment, daily aggregated rows map to{' '}
                <strong>AIS-140 location devices</strong> (operating hours, duty cycle, ignition
                events) paired with <strong>engine diagnostic port (J1939 CAN / OBD-II)</strong>{' '}
                streams (coolant temp, oil pressure, fuel rate, engine load, battery voltage,
                AdBlue level, and active fault codes).
              </p>
            </div>
          </div>
        </Card>
      </div>

      {/* What this means + Limitations */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <Card className="p-5">
          <div className="flex items-start gap-2.5">
            <Info className="w-5 h-5 text-primary dark:text-indigo-300 shrink-0 mt-0.5" aria-hidden="true" />
            <div className="space-y-1">
              <h2 className="text-sm font-bold">What this means</h2>
              <p className="text-xs leading-relaxed text-slate-700 dark:text-slate-300">
                On the synthetic chronological test split, {m.headline_model} catches{' '}
                <strong>{m.event_recall}</strong> eligible breakdowns at{' '}
                <strong>{formatMetric(m.alerts_per_day, 2)} alerts/day</strong> with a median lead
                time of <strong>{formatLeadTime(m.median_lead_time_days)}</strong>.
              </p>
            </div>
          </div>
        </Card>

        <Card className="p-5 bg-amber-50/70 dark:bg-amber-950/20 border-amber-300 dark:border-amber-700">
          <div className="flex items-start gap-2.5">
            <AlertTriangle className="w-5 h-5 text-risk-medium shrink-0 mt-0.5" aria-hidden="true" />
            <div className="space-y-1">
              <h2 className="text-sm font-bold text-amber-950 dark:text-amber-200">
                Limitations (Synthetic Data)
              </h2>
              <p className="text-xs leading-relaxed text-amber-950/90 dark:text-amber-100/80">
                All results are evaluated on <strong>synthetic data</strong> with planted
                degradation rules. Probability calibration uses ~20 validation events and is
                approximate. Live depot performance requires retraining on real verified failures.
              </p>
            </div>
          </div>
        </Card>
      </div>

      {/* Comparison Table */}
      <Card className="overflow-hidden">
        <div className="p-4 border-b border-slate-200 dark:border-slate-800">
          <h2 className="text-sm font-bold">Test-Set Comparison vs Baselines (Synthetic Data)</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-slate-200 dark:divide-slate-800 text-xs">
            <thead className="bg-slate-50 dark:bg-slate-800/50 text-center font-semibold text-slate-600 dark:text-slate-300 uppercase">
              <tr>
                <th className="px-3 py-2.5">Model / Baseline</th>
                <th className="px-3 py-2.5">Thresh</th>
                <th className="px-3 py-2.5">PR-AUC</th>
                <th className="px-3 py-2.5">ROC-AUC</th>
                <th className="px-3 py-2.5">Precision</th>
                <th className="px-3 py-2.5">Recall</th>
                <th className="px-3 py-2.5">Event Recall</th>
                <th className="px-3 py-2.5">Med. Lead</th>
                <th className="px-3 py-2.5">Alerts/d</th>
                <th className="px-3 py-2.5">P@Top-5</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {m.comparison_table.map((row) => (
                <tr key={row.model}>
                  <td className="px-3 py-2.5 text-left font-medium whitespace-nowrap">{row.model}</td>
                  <td className="px-3 py-2.5 text-right tabular-nums text-slate-500">{row.threshold}</td>
                  <td className="px-3 py-2.5 text-right tabular-nums font-semibold">{formatMetric(row.pr_auc, 4)}</td>
                  <td className="px-3 py-2.5 text-right tabular-nums">{formatMetric(row.roc_auc, 4)}</td>
                  <td className="px-3 py-2.5 text-right tabular-nums">{formatMetric(row.precision, 3)}</td>
                  <td className="px-3 py-2.5 text-right tabular-nums">{formatMetric(row.recall, 3)}</td>
                  <td className="px-3 py-2.5 text-right tabular-nums">{row.event_recall}</td>
                  <td className="px-3 py-2.5 text-right tabular-nums">{formatLeadTime(row.median_lead_time_days)}</td>
                  <td className="px-3 py-2.5 text-right tabular-nums">{formatMetric(row.alerts_per_day, 2)}</td>
                  <td className="px-3 py-2.5 text-right tabular-nums">{formatMetric(row.precision_at_top5, 3)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      {/* Global Permutation Importance */}
      <Card className="p-5">
        <h2 className="text-sm font-bold mb-1">Global Permutation Importance (Top 15)</h2>
        <p className="text-xs text-slate-600 dark:text-slate-400 mb-3">
          Mean decrease in test-set PR-AUC when each feature is shuffled
        </p>
        {impQuery.isLoading ? (
          <Skeleton className="h-80 w-full" />
        ) : topImp.length === 0 ? (
          <EmptyState title="No importance data available" />
        ) : (
          <div
            className="h-80 w-full"
            role="img"
            aria-label="Horizontal bar chart showing top 15 features by test permutation importance"
          >
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={topImp} layout="vertical" margin={{ left: 170, right: 16 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#94a3b8" opacity={0.2} />
                <XAxis type="number" tick={{ fontSize: 11 }} />
                <YAxis type="category" dataKey="feature" width={165} tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="importance_mean" name="PR-AUC drop" fill="#1D0A69" radius={[0, 4, 4, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}
      </Card>

      {/* Ablation Table */}
      <Card className="overflow-hidden">
        <div className="p-4 border-b border-slate-200 dark:border-slate-800">
          <h2 className="text-sm font-bold">Feature Ablation Study</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-slate-200 dark:divide-slate-800 text-xs">
            <thead className="bg-slate-50 dark:bg-slate-800/50 text-center font-semibold text-slate-600 dark:text-slate-300 uppercase">
              <tr>
                <th className="px-3 py-2.5">Feature Set</th>
                <th className="px-3 py-2.5"># Features</th>
                <th className="px-3 py-2.5">PR-AUC</th>
                <th className="px-3 py-2.5">ROC-AUC</th>
                <th className="px-3 py-2.5">Event Recall</th>
                <th className="px-3 py-2.5">Med. Lead</th>
                <th className="px-3 py-2.5">Alerts/d</th>
                <th className="px-3 py-2.5">P@Top-5</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {m.ablation_results.map((row) => (
                <tr key={row.feature_set}>
                  <td className="px-3 py-2.5 text-left font-medium">{row.feature_set}</td>
                  <td className="px-3 py-2.5 text-right tabular-nums">{row.n_features}</td>
                  <td className="px-3 py-2.5 text-right tabular-nums font-semibold">{formatMetric(row.pr_auc, 4)}</td>
                  <td className="px-3 py-2.5 text-right tabular-nums">{formatMetric(row.roc_auc, 4)}</td>
                  <td className="px-3 py-2.5 text-right tabular-nums">{row.event_recall}</td>
                  <td className="px-3 py-2.5 text-right tabular-nums">{formatLeadTime(row.median_lead_time_days)}</td>
                  <td className="px-3 py-2.5 text-right tabular-nums">{formatMetric(row.alerts_per_day, 2)}</td>
                  <td className="px-3 py-2.5 text-right tabular-nums">{formatMetric(row.precision_at_top5, 3)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      {/* AI Governance Panel (from /api/governance) */}
      {govQuery.data && (
        <Card className="p-5 space-y-3">
          <div className="flex items-center gap-2">
            <ShieldCheck className="w-5 h-5 text-risk-low" aria-hidden="true" />
            <h2 className="text-sm font-bold">
              AI Governance Panel ({govQuery.data.framework})
            </h2>
          </div>
          <p className="text-xs text-slate-700 dark:text-slate-300">
            {govQuery.data.personal_data_statement}
          </p>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {govQuery.data.principles_mapping.map((p) => (
              <div
                key={p.principle}
                className="p-3 rounded-lg bg-slate-50 dark:bg-slate-800/60 border border-slate-200 dark:border-slate-700 text-xs space-y-1"
              >
                <div className="font-semibold text-primary dark:text-indigo-300">{p.principle}</div>
                <p className="text-slate-700 dark:text-slate-300">{p.implementation}</p>
              </div>
            ))}
          </div>
        </Card>
      )}

      {/* Diagnostic Plots */}
      <div className="space-y-3">
        <h2 className="text-sm font-bold">Evaluation Plots</h2>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {PLOT_LABELS.filter(({ key }) => Boolean(m.plot_paths[key])).map(({ key, title }) => (
            <Card key={key} className="p-3 space-y-2">
              <h3 className="text-xs font-semibold">{title}</h3>
              <img
                src={m.plot_paths[key]}
                alt={title}
                className="w-full h-auto rounded-lg border border-slate-100 dark:border-slate-800 bg-white"
              />
            </Card>
          ))}
        </div>
      </div>

      {/* Fuel & Oil Model Results */}
      {opsReportsQuery.data && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <Card className="p-4 space-y-2">
            <h2 className="text-sm font-bold">Fuel Consumption Forecast (Synthetic data)</h2>
            <pre className="text-[11px] whitespace-pre-wrap font-mono text-slate-700 dark:text-slate-300 bg-slate-50 dark:bg-slate-800/60 p-3 rounded-lg border border-slate-200 dark:border-slate-700 overflow-x-auto">
              {opsReportsQuery.data.fuel_report_md}
            </pre>
          </Card>
          <Card className="p-4 space-y-2">
            <h2 className="text-sm font-bold">Engine-Oil Remaining Life (Synthetic data)</h2>
            <pre className="text-[11px] whitespace-pre-wrap font-mono text-slate-700 dark:text-slate-300 bg-slate-50 dark:bg-slate-800/60 p-3 rounded-lg border border-slate-200 dark:border-slate-700 overflow-x-auto">
              {opsReportsQuery.data.oil_report_md}
            </pre>
          </Card>
        </div>
      )}
    </div>
  );
}
