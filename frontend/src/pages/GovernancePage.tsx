import { AlertTriangle, ShieldCheck } from 'lucide-react';
import { useGovernance } from '../api';
import { Card } from '../components/Card';
import { ErrorState } from '../components/ErrorState';
import { SkeletonCard } from '../components/Skeleton';

export function GovernancePage() {
  const query = useGovernance();

  if (query.isLoading) {
    return (
      <div className="space-y-4">
        <SkeletonCard />
        <SkeletonCard />
      </div>
    );
  }

  if (query.isError || !query.data) {
    return (
      <ErrorState
        message={(query.error as Error | null)?.message ?? 'Unable to load governance details.'}
        onRetry={() => void query.refetch()}
      />
    );
  }

  const g = query.data;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold tracking-tight">{g.title}</h1>
        <p className="text-sm text-slate-600 dark:text-slate-400">Framework: {g.framework}</p>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <Card className="p-5 border-amber-300 dark:border-amber-700 bg-amber-50/70 dark:bg-amber-950/20 space-y-2">
          <div className="flex items-center gap-2 font-semibold text-sm text-amber-950 dark:text-amber-200">
            <AlertTriangle className="w-4 h-4" aria-hidden="true" />
            <span>Synthetic Data Disclosure</span>
          </div>
          <p className="text-sm text-amber-950/90 dark:text-amber-100/90">
            {g.synthetic_data_disclosure}
          </p>
        </Card>

        <Card className="p-5 border-emerald-300 dark:border-emerald-700 bg-emerald-50/70 dark:bg-emerald-950/20 space-y-2">
          <div className="flex items-center gap-2 font-semibold text-sm text-emerald-950 dark:text-emerald-200">
            <ShieldCheck className="w-4 h-4" aria-hidden="true" />
            <span>Privacy & Personal Data Statement</span>
          </div>
          <p className="text-sm text-emerald-950/90 dark:text-emerald-100/90">
            {g.personal_data_statement}
          </p>
        </Card>
      </div>

      <Card className="p-5 space-y-3">
        <h2 className="text-sm font-semibold">Principles Mapping</h2>
        <div className="divide-y divide-slate-200 dark:divide-slate-800">
          {g.principles_mapping.map((item) => (
            <div key={item.principle} className="py-3 grid grid-cols-1 md:grid-cols-3 gap-2">
              <div className="font-semibold text-sm text-primary dark:text-indigo-300">
                {item.principle}
              </div>
              <div className="md:col-span-2 text-sm text-slate-700 dark:text-slate-300">
                {item.implementation}
              </div>
            </div>
          ))}
        </div>
      </Card>

      <Card className="p-5 space-y-2">
        <h2 className="text-sm font-semibold">Known Limitations</h2>
        <ul className="list-disc list-inside space-y-1.5 text-sm text-slate-700 dark:text-slate-300">
          {g.known_limitations.map((lim, idx) => (
            <li key={idx}>{lim}</li>
          ))}
        </ul>
      </Card>
    </div>
  );
}
