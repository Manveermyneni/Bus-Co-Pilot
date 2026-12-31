import { ExternalLink, MapPin } from 'lucide-react';
import { Card } from '../components/Card';

export function RoutesPlaceholderPage() {
  return (
    <div className="max-w-3xl space-y-6">
      <div className="flex items-center gap-3">
        <div className="w-11 h-11 rounded-xl bg-emerald-600/15 text-emerald-700 dark:text-emerald-300 flex items-center justify-center">
          <MapPin className="w-6 h-6" />
        </div>
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-primary dark:text-slate-100">
            Routes
          </h1>
          <p className="text-sm text-slate-600 dark:text-slate-400">
            OpenStreetMap route planning &amp; stop suggestions module
          </p>
        </div>
      </div>

      <Card className="p-6 space-y-4">
        <h2 className="text-lg font-bold">React Routes view coming soon</h2>
        <p className="text-sm text-slate-600 dark:text-slate-400 leading-relaxed">
          The Routes backend API (<code>/api/routes</code>, <code>/api/suggestions</code>,{' '}
          <code>/api/decisions/route</code>, and <code>/api/report</code>) is already live on
          this unified server. This page is a placeholder while the React map UI is migrated.
        </p>
        <div className="pt-1">
          <a
            href="/classic"
            className="inline-flex items-center gap-2 px-4 py-2.5 rounded-lg bg-primary text-white text-sm font-semibold hover:opacity-90 transition-opacity"
          >
            <span>Open Classic Routes Site (/classic)</span>
            <ExternalLink className="w-4 h-4" />
          </a>
        </div>
      </Card>
    </div>
  );
}
