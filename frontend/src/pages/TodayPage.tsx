import { AlertTriangle, Bus, FileWarning, MapPin, Siren, Wrench } from 'lucide-react';
import { Link } from 'react-router-dom';
import { useFleetSummary, useIncidents } from '../api';
import { Card } from '../components/Card';
import { useSelectedDay } from '../context/DayContext';
import { useRole } from '../context/RoleContext';

export function TodayPage() {
  const { role } = useRole();
  const { selectedDay } = useSelectedDay();
  const summaryQuery = useFleetSummary(selectedDay ?? undefined);
  const incidentsQuery = useIncidents(undefined, 15_000);

  const summary = summaryQuery.data;
  const openIncidents = (incidentsQuery.data?.items ?? []).filter(
    (i) => i.status !== 'resolved'
  );

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-primary dark:text-slate-100">
          Today{selectedDay ? ` · Day ${selectedDay}` : ''}
        </h1>
        <p className="text-sm text-slate-600 dark:text-slate-400 mt-1">
          Bus Co-Pilot daily overview across Fleet Health and Routes.
        </p>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <Card className="p-4 space-y-1">
          <div className="text-xs font-semibold uppercase text-slate-500 flex items-center gap-1.5">
            <AlertTriangle className="w-3.5 h-3.5 text-risk-high" />
            <span>Buses needing attention</span>
          </div>
          <div className="text-3xl font-bold tabular-nums text-risk-high">
            {summary ? summary.band_counts.High : '—'}
          </div>
          <p className="text-xs text-slate-500">High-risk engine alerts</p>
        </Card>

        <Card className="p-4 space-y-1">
          <div className="text-xs font-semibold uppercase text-slate-500 flex items-center gap-1.5">
            <Bus className="w-3.5 h-3.5 text-risk-medium" />
            <span>Watchlist buses</span>
          </div>
          <div className="text-3xl font-bold tabular-nums text-risk-medium">
            {summary ? summary.band_counts.Medium : '—'}
          </div>
          <p className="text-xs text-slate-500">Monitor on next schedule</p>
        </Card>

        <Card className="p-4 space-y-1">
          <div className="text-xs font-semibold uppercase text-slate-500 flex items-center gap-1.5">
            <Siren className="w-3.5 h-3.5 text-primary" />
            <span>Open incidents</span>
          </div>
          <div className="text-3xl font-bold tabular-nums text-primary dark:text-indigo-300">
            {openIncidents.length}
          </div>
          <p className="text-xs text-slate-500">Reported or dispatched</p>
        </Card>

        <Card className="p-4 space-y-1">
          <div className="text-xs font-semibold uppercase text-slate-500 flex items-center gap-1.5">
            <MapPin className="w-3.5 h-3.5 text-emerald-600" />
            <span>Routes module</span>
          </div>
          <div className="text-lg font-bold text-slate-800 dark:text-slate-100">
            OpenStreetMap Plan
          </div>
          <Link
            to="/routes"
            className="text-xs font-semibold text-primary dark:text-indigo-300 underline underline-offset-2"
          >
            Open Routes
          </Link>
        </Card>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        {(role === 'driver' || role === null) && (
          <Link
            to="/report"
            className="block rounded-xl border border-slate-200 dark:border-slate-800 bg-bg dark:bg-slate-900 p-5 hover:border-primary transition-colors"
          >
            <div className="flex items-center gap-3">
              <FileWarning className="w-6 h-6 text-risk-high" />
              <div>
                <div className="font-bold">Report an incident</div>
                <div className="text-xs text-slate-600 dark:text-slate-400">
                  Log a puncture, engine trouble, or roadside issue
                </div>
              </div>
            </div>
          </Link>
        )}

        {(role === 'mechanic' || role === 'manager' || role === null) && (
          <Link
            to="/overview"
            className="block rounded-xl border border-slate-200 dark:border-slate-800 bg-bg dark:bg-slate-900 p-5 hover:border-primary transition-colors"
          >
            <div className="flex items-center gap-3">
              <Wrench className="w-6 h-6 text-primary" />
              <div>
                <div className="font-bold">Fleet Health · Buses to check</div>
                <div className="text-xs text-slate-600 dark:text-slate-400">
                  Inspect priority buses, tyres, job cards, and sandbox
                </div>
              </div>
            </div>
          </Link>
        )}

        {(role === 'route_planner' || role === 'manager' || role === null) && (
          <Link
            to="/routes"
            className="block rounded-xl border border-slate-200 dark:border-slate-800 bg-bg dark:bg-slate-900 p-5 hover:border-primary transition-colors"
          >
            <div className="flex items-center gap-3">
              <MapPin className="w-6 h-6 text-emerald-600" />
              <div>
                <div className="font-bold">Routes</div>
                <div className="text-xs text-slate-600 dark:text-slate-400">
                  View OpenStreetMap route plan and suggestions
                </div>
              </div>
            </div>
          </Link>
        )}
      </div>
    </div>
  );
}
