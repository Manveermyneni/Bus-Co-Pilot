import { AlertTriangle } from 'lucide-react';

export function SyntheticBanner() {
  return (
    <div
      role="status"
      className="bg-amber-400/90 dark:bg-amber-500/20 text-amber-950 dark:text-amber-200 border-b border-amber-500/40 px-4 py-1.5 text-xs font-medium flex items-center justify-center gap-2"
    >
      <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
      <span>Synthetic data. Decision-support only.</span>
    </div>
  );
}
