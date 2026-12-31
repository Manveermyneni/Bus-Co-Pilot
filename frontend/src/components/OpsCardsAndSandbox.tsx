import { useEffect, useState } from 'react';
import {
  AlertTriangle,
  Droplet,
  Fuel,
  Route as RouteIcon,
  Sliders,
  Wrench,
} from 'lucide-react';
import { Link } from 'react-router-dom';
import {
  useBusOil,
  useBusOps,
  useFleetOpsSummary,
  useLogOilChange,
  useOpsWhatIf,
} from '../api';
import { Card } from './Card';

/**
 * Plain-word Duty, Diesel, and Engine Oil cards for BusDetailPage.
 * Graphs stay under Technical details only.
 */
export function BusOpsCards({ busId }: { busId: string }) {
  const opsQuery = useBusOps(busId);
  const oilQuery = useBusOil(busId);
  const logOil = useLogOilChange(busId);
  const [logMsg, setLogMsg] = useState('');

  if (opsQuery.isLoading || oilQuery.isLoading) {
    return null;
  }

  const ops = opsQuery.data;
  const oil = oilQuery.data;
  if (!ops && !oil) return null;

  const handleLogOilChange = async () => {
    setLogMsg('');
    const day = oil?.as_of_day ?? ops?.day ?? 364;
    try {
      await logOil.mutateAsync({
        day,
        officer_code: 'MF-01',
        note: 'Logged from Bus Co-Pilot detail page',
      });
      setLogMsg(`Logged engine oil change on day ${day}.`);
    } catch (err) {
      setLogMsg(err instanceof Error ? err.message : 'Could not log oil change.');
    }
  };

  return (
    <div className="grid grid-cols-1 md:grid-cols-3 gap-4 no-print">
      {/* Today's duty */}
      {ops && (
        <Card className="p-4 space-y-2">
          <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wide text-slate-500">
            <RouteIcon className="w-4 h-4 text-primary" aria-hidden="true" />
            <span>Today&apos;s duty</span>
          </div>
          <div className="text-base font-bold text-primary dark:text-slate-100">
            {ops.duty.route_id} — {ops.duty.route_name}
          </div>
          <dl className="grid grid-cols-2 gap-2 text-xs">
            <div>
              <dt className="text-slate-500">Planned km</dt>
              <dd className="font-bold tabular-nums">{ops.duty.planned_km.toFixed(1)} km</dd>
            </div>
            <div>
              <dt className="text-slate-500">Round trips</dt>
              <dd className="font-bold tabular-nums">{ops.duty.round_trips.toFixed(1)}</dd>
            </div>
            <div>
              <dt className="text-slate-500">Running hours</dt>
              <dd className="font-semibold tabular-nums">{ops.duty.running_hours.toFixed(1)} h</dd>
            </div>
            <div>
              <dt className="text-slate-500">Status</dt>
              <dd className="font-semibold capitalize">{ops.duty.status.replace('_', ' ')}</dd>
            </div>
            {ops.duty.trip_timings.length > 0 && (
              <div className="col-span-2">
                <dt className="text-slate-500">
                  Trip timings (day {ops.duty.trips_day ?? ops.day})
                </dt>
                <dd className="font-semibold tabular-nums">
                  {ops.duty.trip_timings.slice(0, 8).join(', ')}
                  {ops.duty.trip_timings.length > 8
                    ? ` +${ops.duty.trip_timings.length - 8} more`
                    : ''}
                </dd>
              </div>
            )}
          </dl>
          <p className="text-[11px] text-slate-500">Synthetic data.</p>
        </Card>
      )}

      {/* Diesel */}
      {ops && (
        <Card className="p-4 space-y-2">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wide text-slate-500">
              <Fuel className="w-4 h-4 text-amber-600" aria-hidden="true" />
              <span>Diesel</span>
            </div>
            {ops.diesel.fuel_anomaly && (
              <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-red-100 text-red-800 dark:bg-red-900/40 dark:text-red-200 text-[10px] font-bold">
                <AlertTriangle className="w-3 h-3" aria-hidden="true" />
                Fuel use anomaly
              </span>
            )}
          </div>
          <div className="text-base font-bold text-primary dark:text-slate-100 tabular-nums">
            Tomorrow: {ops.diesel.p50_litres.toFixed(0)} L{' '}
            <span className="text-xs font-normal text-slate-500">
              (range {ops.diesel.p10_litres.toFixed(0)}–{ops.diesel.p90_litres.toFixed(0)} L)
            </span>
          </div>
          <dl className="grid grid-cols-2 gap-2 text-xs">
            <div>
              <dt className="text-slate-500">Tank capacity</dt>
              <dd className="font-bold tabular-nums">{ops.diesel.tank_capacity_l.toFixed(0)} L</dd>
            </div>
            <div>
              <dt className="text-slate-500">Projected tank end</dt>
              <dd className="font-bold tabular-nums">
                {ops.diesel.projected_tank_end_l.toFixed(0)} L
              </dd>
            </div>
            <div className="col-span-2">
              <dt className="text-slate-500">Refuel needed by</dt>
              <dd className="font-semibold">Day {ops.diesel.refuel_needed_by_day}</dd>
            </div>
          </dl>
          <p className="text-[11px] text-slate-500">
            Synthetic data. Tank capacity placeholder — confirm with APSRTC.
          </p>
        </Card>
      )}

      {/* Engine oil */}
      {oil && (
        <Card className="p-4 space-y-2">
          <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wide text-slate-500">
            <Droplet className="w-4 h-4 text-sky-600" aria-hidden="true" />
            <span>Engine oil</span>
          </div>
          <div className="text-base font-bold text-primary dark:text-slate-100">
            Last changed {oil.last_changed_days_ago} days ago
          </div>
          <dl className="grid grid-cols-2 gap-2 text-xs">
            <div>
              <dt className="text-slate-500">Recommended</dt>
              <dd className="font-bold">Day {oil.recommended_change_day}</dd>
            </div>
            <div>
              <dt className="text-slate-500">Latest safe</dt>
              <dd className="font-bold text-risk-medium">Day {oil.latest_safe_day}</dd>
            </div>
            <div className="col-span-2">
              <dt className="text-slate-500">Remaining km (median)</dt>
              <dd className="font-semibold tabular-nums">
                {oil.remaining_km_p50.toFixed(0)} km (OEM limit: {oil.oem_remaining_km.toFixed(0)}{' '}
                km)
              </dd>
            </div>
          </dl>
          <p className="text-xs text-slate-600 dark:text-slate-400">{oil.reason}</p>
          <div className="pt-1 flex flex-wrap items-center gap-2">
            <button
              type="button"
              disabled={logOil.isPending}
              onClick={() => void handleLogOilChange()}
              className="px-3 py-1.5 rounded-lg bg-primary text-white text-xs font-bold hover:opacity-90 disabled:opacity-50"
            >
              Log oil change
            </button>
            {logMsg && <span className="text-[11px] font-medium text-emerald-700 dark:text-emerald-300">{logMsg}</span>}
          </div>
        </Card>
      )}
    </div>
  );
}

/**
 * In-memory Fuel & Oil scenario sandbox (never saves anything).
 */
export function OpsWhatIfSandbox({ busId }: { busId: string }) {
  const opsQuery = useBusOps(busId);
  const oilQuery = useBusOil(busId);
  const sim = useOpsWhatIf(busId);

  const [plannedKm, setPlannedKm] = useState(200);
  const [tankLevel, setTankLevel] = useState(250);
  const [oilDaysAgo, setOilDaysAgo] = useState(20);

  useEffect(() => {
    if (opsQuery.data) {
      setPlannedKm(Math.round(opsQuery.data.duty.planned_km));
      setTankLevel(Math.round(opsQuery.data.diesel.current_tank_level_l));
    }
  }, [opsQuery.data]);

  useEffect(() => {
    if (oilQuery.data) {
      setOilDaysAgo(oilQuery.data.last_changed_days_ago);
    }
  }, [oilQuery.data]);

  const maxTank = Math.round(opsQuery.data?.diesel.tank_capacity_l ?? 400);

  return (
    <Card className="p-5 space-y-4 no-print">
      <div className="flex items-center gap-2">
        <Sliders className="w-4 h-4 text-primary" aria-hidden="true" />
        <h2 className="text-base font-bold">Fuel &amp; Oil What-If Sandbox</h2>
      </div>
      <p className="text-xs text-slate-600 dark:text-slate-400">
        Try different values for tomorrow&apos;s plan. Nothing is saved to disk or the database.
        Synthetic data.
      </p>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <label className="block space-y-1 text-xs">
          <div className="flex justify-between">
            <span className="font-semibold">Planned km tomorrow</span>
            <span className="font-bold tabular-nums">{plannedKm} km</span>
          </div>
          <input
            type="range"
            min={20}
            max={600}
            step={10}
            value={plannedKm}
            onChange={(e) => setPlannedKm(Number(e.target.value))}
            className="w-full accent-primary"
          />
        </label>

        <label className="block space-y-1 text-xs">
          <div className="flex justify-between">
            <span className="font-semibold">Tank level</span>
            <span className="font-bold tabular-nums">
              {tankLevel} / {maxTank} L
            </span>
          </div>
          <input
            type="range"
            min={0}
            max={maxTank}
            step={5}
            value={tankLevel}
            onChange={(e) => setTankLevel(Number(e.target.value))}
            className="w-full accent-primary"
          />
        </label>

        <label className="block space-y-1 text-xs">
          <div className="flex justify-between">
            <span className="font-semibold">Oil changed days ago</span>
            <span className="font-bold tabular-nums">{oilDaysAgo} days</span>
          </div>
          <input
            type="range"
            min={0}
            max={90}
            step={1}
            value={oilDaysAgo}
            onChange={(e) => setOilDaysAgo(Number(e.target.value))}
            className="w-full accent-primary"
          />
        </label>
      </div>

      <button
        type="button"
        disabled={sim.isPending}
        onClick={() =>
          sim.mutate({
            planned_km_tomorrow: plannedKm,
            tank_level_l: tankLevel,
            oil_changed_days_ago: oilDaysAgo,
          })
        }
        className="px-4 py-2 rounded-lg bg-primary text-white text-xs font-bold hover:opacity-90 disabled:opacity-50"
      >
        {sim.isPending ? 'Computing…' : 'Preview fuel & oil forecast'}
      </button>

      {sim.data && (
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs pt-1">
          <div className="rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800/60 p-3 space-y-1">
            <div className="font-bold">Simulated Diesel Forecast</div>
            <div>
              Litres tomorrow: <strong>{sim.data.p50_litres.toFixed(0)} L</strong> (range{' '}
              {sim.data.p10_litres.toFixed(0)}–{sim.data.p90_litres.toFixed(0)} L)
            </div>
            <div>
              Projected tank end: <strong>{sim.data.projected_tank_end_l.toFixed(0)} L</strong> ·
              Refuel by <strong>Day {sim.data.refuel_needed_by_day}</strong>
            </div>
          </div>
          <div className="rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800/60 p-3 space-y-1">
            <div className="font-bold">Simulated Engine-Oil Forecast</div>
            <div>
              Remaining km: <strong>{sim.data.remaining_km_p50.toFixed(0)} km</strong> (p10:{' '}
              {sim.data.remaining_km_p10.toFixed(0)} km)
            </div>
            <div>
              Recommended: <strong>Day {sim.data.recommended_change_day}</strong> · Latest safe:{' '}
              <strong>Day {sim.data.latest_safe_day}</strong> (OEM cap Day {sim.data.oem_cap_day})
            </div>
          </div>
        </div>
      )}
    </Card>
  );
}

/**
 * Refuel today & Oil change due soon lists for Mechanic and Manager fleet pages.
 */
export function FleetOpsWatchlists() {
  const opsQuery = useFleetOpsSummary();
  const data = opsQuery.data;
  if (!data) return null;

  return (
    <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
      <Card className="p-4 space-y-3">
        <div className="flex items-center gap-2">
          <Fuel className="w-4 h-4 text-amber-600" aria-hidden="true" />
          <h2 className="text-sm font-bold">Refuel today ({data.refuel_today.length})</h2>
        </div>
        {data.refuel_today.length === 0 ? (
          <p className="text-xs text-slate-500">No buses urgently need refuelling.</p>
        ) : (
          <ul className="space-y-1.5 max-h-56 overflow-y-auto text-xs">
            {data.refuel_today.map((b) => (
              <li
                key={b.bus_id}
                className="flex items-center justify-between gap-2 px-2.5 py-1.5 rounded border border-slate-200 dark:border-slate-800"
              >
                <Link
                  to={`/buses/${encodeURIComponent(b.bus_id)}`}
                  className="font-bold text-primary dark:text-indigo-300 hover:underline"
                >
                  {b.bus_id}
                </Link>
                <span className="text-slate-600 dark:text-slate-400">{b.route_id}</span>
                <span className="text-right text-slate-700 dark:text-slate-300">{b.detail}</span>
              </li>
            ))}
          </ul>
        )}
      </Card>

      <Card className="p-4 space-y-3">
        <div className="flex items-center gap-2">
          <Wrench className="w-4 h-4 text-sky-600" aria-hidden="true" />
          <h2 className="text-sm font-bold">
            Oil change due soon ({data.oil_due_soon.length})
          </h2>
        </div>
        {data.oil_due_soon.length === 0 ? (
          <p className="text-xs text-slate-500">No buses due for oil change soon.</p>
        ) : (
          <ul className="space-y-1.5 max-h-56 overflow-y-auto text-xs">
            {data.oil_due_soon.map((b) => (
              <li
                key={b.bus_id}
                className="flex items-center justify-between gap-2 px-2.5 py-1.5 rounded border border-slate-200 dark:border-slate-800"
              >
                <Link
                  to={`/buses/${encodeURIComponent(b.bus_id)}`}
                  className="font-bold text-primary dark:text-indigo-300 hover:underline"
                >
                  {b.bus_id}
                </Link>
                <span className="text-slate-600 dark:text-slate-400">{b.route_id}</span>
                <span className="text-right text-slate-700 dark:text-slate-300">{b.detail}</span>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}
