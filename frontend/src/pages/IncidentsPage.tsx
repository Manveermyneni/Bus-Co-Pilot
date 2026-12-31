import { useEffect, useRef, useState } from 'react';
import L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  RefreshCw,
  Truck,
  X,
} from 'lucide-react';
import {
  useBackupOptions,
  useIncidentDetail,
  useIncidents,
  useUpdateIncidentStatus,
} from '../api';
import { Card } from '../components/Card';
import { EmptyState } from '../components/EmptyState';
import { ErrorState } from '../components/ErrorState';
import { RiskBadge } from '../components/RiskBadge';
import { Skeleton } from '../components/Skeleton';
import { formatTimestamp } from '../lib/format';
import type { IncidentItem, IncidentStatus, TyreInspectionStatus } from '../types';

const STATUS_BADGE: Record<IncidentStatus, { label: string; cls: string; Icon: typeof Clock }> = {
  reported: {
    label: 'Reported',
    cls: 'border-2 border-solid border-risk-high bg-red-50 text-risk-high dark:bg-red-500/20 dark:text-red-200',
    Icon: AlertTriangle,
  },
  acknowledged: {
    label: 'Acknowledged',
    cls: 'border-2 border-dashed border-risk-medium bg-amber-50 text-risk-medium dark:bg-amber-500/15 dark:text-amber-300',
    Icon: Clock,
  },
  backup_dispatched: {
    label: 'Backup Dispatched',
    cls: 'border-2 border-solid border-primary bg-primary-tint text-primary dark:bg-indigo-500/20 dark:text-indigo-200',
    Icon: Truck,
  },
  resolved: {
    label: 'Resolved',
    cls: 'border border-solid border-risk-low bg-emerald-50 text-risk-low dark:bg-emerald-500/15 dark:text-emerald-300',
    Icon: CheckCircle2,
  },
};

function IncidentLeafletMap({
  incidents,
  onSelect,
}: {
  incidents: IncidentItem[];
  onSelect: (id: number) => void;
}) {
  const containerRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<L.Map | null>(null);
  const layerRef = useRef<L.LayerGroup | null>(null);

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;
    const map = L.map(containerRef.current).setView([17.385, 78.4867], 11);
    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
      attribution: '&copy; OpenStreetMap contributors',
    }).addTo(map);
    layerRef.current = L.layerGroup().addTo(map);
    mapRef.current = map;
    return () => {
      map.remove();
      mapRef.current = null;
      layerRef.current = null;
    };
  }, []);

  useEffect(() => {
    const group = layerRef.current;
    const map = mapRef.current;
    if (!group || !map) return;
    group.clearLayers();

    const bounds: [number, number][] = [];
    for (const inc of incidents) {
      const color =
        inc.status === 'resolved'
          ? '#15803D'
          : inc.status === 'backup_dispatched'
          ? '#1D0A69'
          : '#B91C1C';
      const marker = L.circleMarker([inc.lat, inc.lon], {
        radius: 9,
        color,
        fillColor: color,
        fillOpacity: 0.85,
        weight: 2,
      }).addTo(group);
      marker.bindTooltip(`#${inc.incident_id} ${inc.bus_id} (${inc.incident_type})`);
      marker.on('click', () => onSelect(inc.incident_id));
      bounds.push([inc.lat, inc.lon]);
    }
    if (bounds.length > 0) {
      map.fitBounds(bounds, { padding: [30, 30], maxZoom: 13 });
    }
  }, [incidents, onSelect]);

  return (
    <div
      ref={containerRef}
      className="h-80 w-full rounded-xl border border-slate-200 dark:border-slate-700 z-0"
      role="region"
      aria-label="Map of reported bus incidents using OpenStreetMap tiles"
    />
  );
}

export function IncidentsPage() {
  const [statusFilter, setStatusFilter] = useState<string>('all');
  const [selectedId, setSelectedId] = useState<number | undefined>(undefined);
  const [officerRole, setOfficerRole] = useState('Depot Manager');
  const [officerCode, setOfficerCode] = useState('DM-01');
  const [inspStatus, setInspStatus] = useState<TyreInspectionStatus>('repaired');
  const [dispatchNote, setDispatchNote] = useState('');

  const listQuery = useIncidents(statusFilter, 15_000);
  const detailQuery = useIncidentDetail(selectedId);
  const backupQuery = useBackupOptions(selectedId);
  const updateMutation = useUpdateIncidentStatus();

  const items = listQuery.data?.items ?? [];
  const activeInc = detailQuery.data;

  const handleDispatch = (backupBusId: string) => {
    if (!selectedId) return;
    updateMutation.mutate({
      id: selectedId,
      payload: {
        status: 'backup_dispatched',
        backup_bus_id: backupBusId,
        officer_code: `${officerRole}:${officerCode}`.slice(0, 32),
        note: dispatchNote.trim() || `Dispatched spare ${backupBusId}`,
      },
    });
  };

  const handleResolve = () => {
    if (!selectedId || !activeInc) return;
    updateMutation.mutate({
      id: selectedId,
      payload: {
        status: 'resolved',
        officer_code: `${officerRole}:${officerCode}`.slice(0, 32),
        inspection_status: activeInc.incident_type === 'puncture' ? inspStatus : null,
        note: dispatchNote.trim() || 'Resolved by depot team',
      },
    });
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold tracking-tight">Depot Incidents &amp; Dispatch</h1>
          <p className="text-xs text-slate-600 dark:text-slate-400 flex items-center gap-1.5">
            <RefreshCw className="w-3.5 h-3.5" aria-hidden="true" />
            Auto-refreshes every 15s · Decision support only (humans dispatch)
          </p>
        </div>

        <div className="flex flex-wrap gap-1.5" role="group" aria-label="Filter incidents by status">
          {['all', 'reported', 'acknowledged', 'backup_dispatched', 'resolved'].map((st) => (
            <button
              key={st}
              type="button"
              onClick={() => setStatusFilter(st)}
              aria-pressed={statusFilter === st}
              className={`px-2.5 py-1 rounded-lg text-xs font-medium border ${
                statusFilter === st
                  ? 'bg-primary text-white border-primary'
                  : 'bg-bg dark:bg-slate-800 border-slate-300 dark:border-slate-700'
              }`}
            >
              {st.replace('_', ' ')}
            </button>
          ))}
        </div>
      </div>

      {/* Live Map */}
      <Card className="p-4 space-y-2">
        <h2 className="text-sm font-bold">Live Incident Map (OpenStreetMap)</h2>
        <IncidentLeafletMap incidents={items} onSelect={setSelectedId} />
      </Card>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Incident List */}
        <Card className="lg:col-span-2 p-4 space-y-3">
          <h2 className="text-sm font-bold">Incidents ({items.length})</h2>
          {listQuery.isLoading ? (
            <Skeleton className="h-32 w-full" />
          ) : listQuery.isError ? (
            <ErrorState
              message={(listQuery.error as Error).message}
              onRetry={() => void listQuery.refetch()}
            />
          ) : items.length === 0 ? (
            <EmptyState
              title="No incidents found"
              description="Submit a new report from the Driver Report page (/report)."
            />
          ) : (
            <div className="divide-y divide-slate-200 dark:divide-slate-800">
              {items.map((inc) => {
                const badge = STATUS_BADGE[inc.status];
                const Icon = badge.Icon;
                const isSelected = selectedId === inc.incident_id;
                return (
                  <button
                    key={inc.incident_id}
                    type="button"
                    onClick={() => setSelectedId(inc.incident_id)}
                    className={`w-full text-left py-3 px-2 rounded-lg flex flex-wrap items-center justify-between gap-2 transition-colors ${
                      isSelected
                        ? 'bg-primary-tint dark:bg-slate-800'
                        : 'hover:bg-slate-50 dark:hover:bg-slate-800/50'
                    }`}
                  >
                    <div className="space-y-0.5">
                      <div className="text-sm font-bold">
                        #{inc.incident_id} · {inc.bus_id} · {inc.incident_type.replace('_', ' ')}
                      </div>
                      <div className="text-xs text-slate-600 dark:text-slate-400">
                        Cause: {inc.cause_hint} · Loc: {inc.location_source} ·{' '}
                        {formatTimestamp(inc.created_at_utc)}
                      </div>
                    </div>
                    <span
                      className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-semibold ${badge.cls}`}
                    >
                      <Icon className="w-3.5 h-3.5" aria-hidden="true" />
                      <span>{badge.label}</span>
                    </span>
                  </button>
                );
              })}
            </div>
          )}
        </Card>

        {/* Detail & Backup Dispatch Drawer */}
        <Card className="p-4 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-bold">Incident Detail &amp; Dispatch</h2>
            {selectedId && (
              <button
                type="button"
                onClick={() => setSelectedId(undefined)}
                aria-label="Close detail panel"
                className="p-1 rounded hover:bg-slate-100 dark:hover:bg-slate-800"
              >
                <X className="w-4 h-4" />
              </button>
            )}
          </div>

          {!selectedId ? (
            <p className="text-xs text-slate-500">Select an incident pin or row to inspect.</p>
          ) : detailQuery.isLoading || !activeInc ? (
            <Skeleton className="h-40 w-full" />
          ) : (
            <div className="space-y-4 text-xs">
              <div className="space-y-1">
                <p className="font-bold text-sm">
                  #{activeInc.incident_id} — {activeInc.bus_id}
                </p>
                <p className="text-slate-600 dark:text-slate-400">
                  Type: <strong>{activeInc.incident_type}</strong>
                  {activeInc.tyre_position ? ` (${activeInc.tyre_position})` : ''} · Cause:{' '}
                  <strong>{activeInc.cause_hint}</strong>
                </p>
                {activeInc.note && <p className="italic">&ldquo;{activeInc.note}&rdquo;</p>}
              </div>

              {/* Officer info */}
              <div className="grid grid-cols-2 gap-2">
                <select
                  value={officerRole}
                  onChange={(e) => setOfficerRole(e.target.value)}
                  aria-label="Officer role"
                  className="rounded-lg border border-slate-300 dark:border-slate-700 bg-bg dark:bg-slate-800 px-2 py-1.5"
                >
                  <option>Depot Manager</option>
                  <option>Asst. Works Superintendent</option>
                  <option>Mechanical Foreman</option>
                </select>
                <input
                  type="text"
                  value={officerCode}
                  onChange={(e) => setOfficerCode(e.target.value)}
                  aria-label="Officer code"
                  placeholder="DM-01"
                  className="rounded-lg border border-slate-300 dark:border-slate-700 bg-bg dark:bg-slate-800 px-2 py-1.5"
                />
              </div>

              <input
                type="text"
                value={dispatchNote}
                onChange={(e) => setDispatchNote(e.target.value)}
                placeholder="Dispatch / resolution note..."
                className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-bg dark:bg-slate-800 px-2.5 py-1.5"
              />

              {/* Backup options */}
              <div className="space-y-2 border-t border-slate-200 dark:border-slate-800 pt-3">
                <h3 className="font-bold">Recommended Backup Options (approximate)</h3>
                {(backupQuery.data?.options ?? []).length === 0 ? (
                  <p className="text-slate-500">No eligible spare buses found.</p>
                ) : (
                  <div className="space-y-2">
                    {(backupQuery.data?.options ?? []).map((opt) => (
                      <div
                        key={opt.bus_id}
                        className="p-2.5 rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800/60 flex items-center justify-between gap-2"
                      >
                        <div>
                          <div className="font-bold flex items-center gap-1.5">
                            <span>{opt.bus_id}</span>
                            <RiskBadge band={opt.risk_band} />
                          </div>
                          <div className="text-[11px] text-slate-600 dark:text-slate-400 tabular-nums">
                            {opt.distance_km.toFixed(1)} km · ~{opt.eta_minutes} min ({opt.eta_label})
                          </div>
                        </div>
                        <button
                          type="button"
                          onClick={() => handleDispatch(opt.bus_id)}
                          disabled={updateMutation.isPending}
                          className="px-2.5 py-1.5 rounded-lg bg-primary text-white text-[11px] font-semibold hover:opacity-90 shrink-0"
                        >
                          Dispatch backup
                        </button>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              {/* Resolve */}
              {activeInc.status !== 'resolved' && (
                <div className="space-y-2 border-t border-slate-200 dark:border-slate-800 pt-3">
                  {activeInc.incident_type === 'puncture' && (
                    <label className="block space-y-1">
                      <span className="font-semibold">Tyre inspection status</span>
                      <select
                        value={inspStatus}
                        onChange={(e) => setInspStatus(e.target.value as TyreInspectionStatus)}
                        className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-bg dark:bg-slate-800 px-2 py-1.5"
                      >
                        <option value="repaired">Repaired</option>
                        <option value="replaced">Replaced</option>
                        <option value="inspected_ok">Inspected OK</option>
                        <option value="pending">Pending</option>
                      </select>
                    </label>
                  )}
                  <button
                    type="button"
                    onClick={handleResolve}
                    disabled={updateMutation.isPending}
                    className="w-full py-2 rounded-lg bg-risk-low text-white font-semibold hover:opacity-90"
                  >
                    Mark Resolved
                  </button>
                </div>
              )}

              {/* Append-only status log */}
              <div className="space-y-1.5 border-t border-slate-200 dark:border-slate-800 pt-3">
                <h3 className="font-bold">Status Audit Log</h3>
                <ol className="space-y-1 text-[11px] text-slate-600 dark:text-slate-400">
                  {activeInc.status_log.map((lg) => (
                    <li key={lg.log_id}>
                      <strong>{lg.status}</strong> by {lg.officer_code}{' '}
                      {lg.backup_bus_id ? `(backup ${lg.backup_bus_id})` : ''} ·{' '}
                      {formatTimestamp(lg.created_at_utc)}
                    </li>
                  ))}
                </ol>
              </div>
            </div>
          )}
        </Card>
      </div>
    </div>
  );
}
