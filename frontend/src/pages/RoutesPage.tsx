import 'leaflet/dist/leaflet.css';
import L from 'leaflet';
import { useEffect, useMemo, useRef, useState } from 'react';
import { AlertTriangle, Check, Download, MapPin, X } from 'lucide-react';
import { apiClient, useDecideRoute, useFleetOpsSummary, useRoutes, useSuggestions } from '../api';
import { Card } from '../components/Card';
import { ErrorState } from '../components/ErrorState';
import { Skeleton } from '../components/Skeleton';
import {
  calculateTripPlan,
  defaultSpeedForRoute,
  formatClockHour,
  formatMinutes,
} from '../lib/tripCalc';
import type {
  RouteDecisionValue,
  RoutePlace,
  RouteRoad,
  RouteSuggestion,
} from '../types';

const INK = '#14171c';
const ROUTE_BLUE = '#257de0';
const SUG_ORANGE = '#f47230';
const GREY_STOP = '#7d8694';
const RED_NONE = '#d23334';

type RoutesTab = 'with' | 'without';
type WithoutList = 'new' | 'places' | 'roads';
type FormKind = 'Accepted with edits' | 'Rejected' | null;

const isInTab = (s: RouteSuggestion, tab: RoutesTab) =>
  (s.kind === 'New route') === (tab === 'without');

function escapeHtml(raw: string): string {
  return String(raw).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
}

export function RoutesPage() {
  const routesQuery = useRoutes();
  const suggestionsQuery = useSuggestions();
  const opsSummaryQuery = useFleetOpsSummary();
  const decideMutation = useDecideRoute();
  const healthySpareCount = opsSummaryQuery.data?.healthy_spare_buses.length ?? 0;
  const fleetAvgLPerKm = opsSummaryQuery.data?.fleet_avg_l_per_km ?? 1.07;

  const [tab, setTab] = useState<RoutesTab>('with');
  const [withoutList, setWithoutList] = useState<WithoutList>('new');
  const [selectedRouteId, setSelectedRouteId] = useState<string | null>(null);
  const [openSugId, setOpenSugId] = useState<{ with: string | null; without: string | null }>({
    with: null,
    without: null,
  });
  const [formKind, setFormKind] = useState<FormKind>(null);
  const [noteText, setNoteText] = useState('');
  const [formError, setFormError] = useState('');
  const [selectedSpot, setSelectedSpot] = useState<RoutePlace | RouteRoad | null>(null);

  // Trip calculator state
  const [calcId, setCalcId] = useState<string>('5G');
  const [speedKmh, setSpeedKmh] = useState<number>(15);
  const [restMin, setRestMin] = useState<number>(10);
  const [hours, setHours] = useState<number>(16);
  const [everyMin, setEveryMin] = useState<number>(15);

  const mapContainerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const baseLayerRef = useRef<L.LayerGroup | null>(null);
  const overlayLayerRef = useRef<L.LayerGroup | null>(null);

  const net = routesQuery.data;
  const sugs = suggestionsQuery.data ?? [];

  const freshSuggestions = useMemo(
    () => sugs.filter((s) => s.kind === 'New route'),
    [sugs]
  );
  const withSuggestions = useMemo(() => sugs.filter((s) => isInTab(s, 'with')), [sugs]);
  const nonePlaces = useMemo(
    () => (net ? net.places.filter((p) => p.group === 'none') : []),
    [net]
  );
  const activeSugId = openSugId[tab];
  const activeSug = useMemo(
    () => sugs.find((s) => s.id === activeSugId) ?? null,
    [sugs, activeSugId]
  );

  const calcItem = useMemo(() => {
    if (!net) return null;
    return (
      net.routes.find((r) => r.route_id === calcId) ??
      freshSuggestions.find((s) => s.id === calcId) ??
      net.routes[0] ??
      null
    );
  }, [net, freshSuggestions, calcId]);

  const calcKm = calcItem?.length_km ?? 7.7;
  const calc = useMemo(
    () => calculateTripPlan(calcKm, speedKmh, restMin, hours, everyMin),
    [calcKm, speedKmh, restMin, hours, everyMin]
  );

  // Sync default speed when calcItem changes
  useEffect(() => {
    if (calcItem?.length_km != null) {
      setSpeedKmh(defaultSpeedForRoute(calcItem.length_km));
    }
  }, [calcItem?.length_km, calcId]);

  // Initialise Leaflet map once container mounts and data arrives
  useEffect(() => {
    if (!mapContainerRef.current || mapRef.current || !net) return;
    const map = L.map(mapContainerRef.current, {
      zoomSnap: 0.25,
      scrollWheelZoom: false,
      preferCanvas: true,
    });
    map.attributionControl.setPrefix('Leaflet');
    L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxZoom: 18,
      attribution: '© OpenStreetMap contributors',
    }).addTo(map);
    map.setView([16.51, 80.64], 12);
    baseLayerRef.current = L.layerGroup().addTo(map);
    overlayLayerRef.current = L.layerGroup().addTo(map);
    mapRef.current = map;

    return () => {
      map.remove();
      mapRef.current = null;
      baseLayerRef.current = null;
      overlayLayerRef.current = null;
    };
  }, [net]);

  // Redraw map layers whenever state changes
  useEffect(() => {
    const map = mapRef.current;
    const base = baseLayerRef.current;
    const overlay = overlayLayerRef.current;
    if (!map || !base || !overlay || !net) return;

    base.clearLayers();
    overlay.clearLayers();

    const dot = (at: L.LatLngExpression, radius: number, fill: string, line = '#fff') =>
      L.circleMarker(at, { radius, weight: 2, color: line, fillColor: fill, fillOpacity: 1 });
    const tip = (m: L.CircleMarker, text: string, permanent = false) =>
      m.bindTooltip(escapeHtml(text), {
        className: 'text-xs font-medium',
        direction: 'top',
        offset: [0, -6],
        permanent,
      });

    const chosen = net.routes.filter(
      (r) =>
        tab === 'with' &&
        (r.route_id === selectedRouteId || activeSug?.routes.includes(r.route_id))
    );
    const look: L.LatLngExpression[] = [];

    if (tab === 'without') {
      if (net.road_lines.stop?.length) {
        L.polyline(net.road_lines.stop as L.LatLngExpression[][], {
          color: GREY_STOP,
          weight: 1.5,
          opacity: 0.8,
          interactive: false,
        }).addTo(base);
      }
      if (net.road_lines.none?.length) {
        L.polyline(net.road_lines.none as L.LatLngExpression[][], {
          color: RED_NONE,
          weight: 2,
          opacity: activeSug || selectedSpot ? 0.45 : 0.9,
          interactive: false,
        }).addTo(base);
      }
    }

    for (const r of net.routes) {
      L.polyline(r.lines as L.LatLngExpression[][], {
        color: ROUTE_BLUE,
        weight: chosen.includes(r) ? 6 : 3,
        opacity: chosen.length && !chosen.includes(r) ? 0.35 : 1,
        interactive: false,
      }).addTo(base);
    }

    if (tab === 'with') {
      for (const r of chosen.length ? chosen : net.routes) {
        for (const [name, lat, lon] of r.stops) {
          tip(dot([lat, lon], 5, '#fff', ROUTE_BLUE), name).addTo(overlay);
        }
      }
      if (chosen.length) {
        look.push(...(chosen.flatMap((r) => r.lines.flat()) as L.LatLngExpression[]));
      } else {
        look.push(
          ...(net.routes
            .filter((r) => r.length_km < 25)
            .flatMap((r) => r.lines.flat()) as L.LatLngExpression[])
        );
      }
    } else {
      for (const at of net.stops) {
        L.circleMarker(at as L.LatLngExpression, {
          radius: 2,
          stroke: false,
          fillColor: INK,
          fillOpacity: 1,
          interactive: false,
        }).addTo(base);
      }
      for (const p of nonePlaces) {
        tip(
          dot([p.lat, p.lon], 5.5, RED_NONE),
          `${p.name}: ${p.stop_km.toFixed(1)} km to a stop`
        ).addTo(overlay);
      }
      if (!activeSug && !selectedSpot) {
        look.push(...net.places.map((p) => [p.lat, p.lon] as L.LatLngExpression));
      }
    }

    if (activeSug) {
      if (activeSug.path && activeSug.path.length > 0) {
        L.polyline(activeSug.path as L.LatLngExpression[], {
          color: '#fff',
          weight: 11,
          interactive: false,
        }).addTo(overlay);
        L.polyline(activeSug.path as L.LatLngExpression[], {
          color: SUG_ORANGE,
          weight: 6,
          interactive: false,
        }).addTo(overlay);
        tip(
          dot(activeSug.path[0] as L.LatLngExpression, 7, INK),
          activeSug.kind === 'Extend' ? `${activeSug.routes[0]} ends here` : 'Start',
          true
        ).addTo(overlay);
        look.splice(
          0,
          look.length,
          ...(activeSug.path as L.LatLngExpression[]),
          ...activeSug.places.map((p) => [p[1], p[2]] as L.LatLngExpression)
        );
      } else {
        look.splice(
          0,
          look.length,
          ...activeSug.places.map((p) => [p[1], p[2]] as L.LatLngExpression)
        );
      }
      activeSug.places.forEach(([name, lat, lon]) => {
        tip(
          dot([lat, lon], 7, SUG_ORANGE, INK),
          name,
          activeSug.places.length < 5
        ).addTo(overlay);
      });
    }

    if (selectedSpot) {
      if ('lines' in selectedSpot && selectedSpot.lines?.length) {
        L.polyline(selectedSpot.lines as L.LatLngExpression[][], {
          color: INK,
          weight: 6,
          interactive: false,
        }).addTo(overlay);
        look.push(...(selectedSpot.lines.flat() as L.LatLngExpression[]));
      } else if ('lat' in selectedSpot) {
        tip(
          dot([selectedSpot.lat, selectedSpot.lon], 9, RED_NONE, INK),
          `${selectedSpot.name}: ${selectedSpot.stop_km.toFixed(1)} km to a stop`,
          true
        ).addTo(overlay);
        look.push([selectedSpot.lat, selectedSpot.lon]);
      }
    }

    map.invalidateSize();
    if (look.length > 0) {
      map.fitBounds(L.latLngBounds(look), { padding: [40, 40], maxZoom: 14, animate: false });
    }
  }, [net, tab, selectedRouteId, activeSug, selectedSpot, nonePlaces]);

  const handleDecision = async (
    id: string,
    decision: RouteDecisionValue,
    note = ''
  ) => {
    setFormError('');
    if ((decision === 'Accepted with edits' || decision === 'Rejected') && !note.trim()) {
      setFormError('Write a short note first.');
      return;
    }
    try {
      await decideMutation.mutateAsync({ id, decision, note: note.trim() });
      setFormKind(null);
      setNoteText('');
    } catch (err) {
      setFormError(err instanceof Error ? err.message : 'Could not save decision.');
    }
  };

  if (routesQuery.isLoading || suggestionsQuery.isLoading) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-10 w-48" />
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          <Skeleton className="h-[520px] lg:col-span-5" />
          <Skeleton className="h-[520px] lg:col-span-7" />
        </div>
      </div>
    );
  }

  if (routesQuery.isError || !net) {
    return (
      <ErrorState
        message="Could not load Routes data from /api/routes."
        onRetry={() => void routesQuery.refetch()}
      />
    );
  }

  const topPair = net.pairs[0];
  const withReviewed = withSuggestions.filter((s) => s.decision).length;
  const tabSuggestions = tab === 'with' ? withSuggestions : freshSuggestions;

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-primary dark:text-slate-100">
            Routes
          </h1>
          <p className="text-sm text-slate-600 dark:text-slate-400">
            Real OpenStreetMap routes, stops, and coverage gaps. People make every decision.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <a
            href={apiClient.getRouteReportUrl()}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-bg dark:bg-slate-900 text-sm font-semibold hover:bg-primary-tint dark:hover:bg-slate-800"
          >
            <Download className="w-4 h-4" aria-hidden="true" />
            <span>Export accepted</span>
          </a>
        </div>
      </div>

      {/* Section tabs */}
      <div
        role="tablist"
        aria-label="Routes sections"
        className="inline-flex rounded-lg border border-slate-300 dark:border-slate-700 overflow-hidden bg-bg dark:bg-slate-900"
      >
        {(
          [
            ['with', 'Routes with buses'],
            ['without', 'Routes without buses'],
          ] as [RoutesTab, string][]
        ).map(([value, label]) => (
          <button
            key={value}
            type="button"
            role="tab"
            aria-selected={tab === value}
            onClick={() => {
              setTab(value);
              setFormKind(null);
              setFormError('');
              setSelectedSpot(null);
            }}
            className={`px-4 py-2 text-sm font-semibold transition-colors ${
              tab === value
                ? 'bg-primary text-white'
                : 'text-slate-700 dark:text-slate-300 hover:bg-primary-tint dark:hover:bg-slate-800'
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {/* Main split: Left panel + Leaflet map */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        <div className="lg:col-span-5 space-y-4">
          {tab === 'with' ? (
            <>
              <Card className="p-4 space-y-3">
                <h2 className="text-base font-bold">{net.routes.length} bus routes on the map</h2>
                <div className="space-y-2">
                  {net.routes.map((r) => {
                    const isSelected = r.route_id === selectedRouteId;
                    return (
                      <button
                        key={r.route_id}
                        type="button"
                        aria-pressed={isSelected}
                        onClick={() => {
                          const next = isSelected ? null : r.route_id;
                          setSelectedRouteId(next);
                          setOpenSugId((prev) => ({ ...prev, with: null }));
                          setFormKind(null);
                          setFormError('');
                          if (next) setCalcId(next);
                        }}
                        className={`w-full text-left px-3 py-2.5 rounded-lg border transition-colors ${
                          isSelected
                            ? 'border-primary bg-primary-tint/70 dark:bg-indigo-500/20'
                            : 'border-slate-200 dark:border-slate-800 hover:border-primary/60'
                        }`}
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-bold text-sm">
                            {r.route_id}, {r.route_name}
                          </span>
                          <span className="text-xs font-semibold tabular-nums text-slate-600 dark:text-slate-300">
                            {r.length_km} km
                          </span>
                        </div>
                        <div className="text-xs text-slate-500 dark:text-slate-400">
                          {r.stops.length} stops on the map
                        </div>
                      </button>
                    );
                  })}
                </div>

                {topPair && (
                  <p className="text-xs rounded-lg bg-slate-50 dark:bg-slate-800/70 border border-slate-200 dark:border-slate-700 p-3">
                    {topPair.shared_pct >= 70 ? (
                      <>
                        <strong>
                          {topPair.routes[0]} and {topPair.routes[1]} share {topPair.shared_pct}% of
                          their road.
                        </strong>{' '}
                        See the merge suggestion.
                      </>
                    ) : (
                      <>
                        <strong>No routes to merge.</strong> The most road any two share is{' '}
                        {topPair.shared_pct}%, for {topPair.routes[0]} and {topPair.routes[1]}. We
                        look for at least 70%.
                      </>
                    )}
                  </p>
                )}
              </Card>

              <div className="space-y-3">
                <h2 className="text-base font-bold">
                  {withSuggestions.length} suggested changes
                  {withReviewed > 0 ? `, ${withReviewed} reviewed` : ''}
                </h2>
                {withSuggestions.map((s) => (
                  <SuggestionCard
                    key={s.id}
                    suggestion={s}
                    isOpen={activeSugId === s.id}
                    formKind={activeSugId === s.id ? formKind : null}
                    noteText={noteText}
                    formError={activeSugId === s.id ? formError : ''}
                    saving={decideMutation.isPending}
                    healthySpareCount={healthySpareCount}
                    fleetAvgLPerKm={fleetAvgLPerKm}
                    onToggle={() => {
                      const next = activeSugId === s.id ? null : s.id;
                      setOpenSugId((prev) => ({ ...prev, with: next }));
                      setSelectedRouteId(null);
                      setFormKind(null);
                      setFormError('');
                      setNoteText('');
                    }}
                    onOpenForm={(k) => {
                      setFormKind(k);
                      setFormError('');
                    }}
                    onNoteChange={setNoteText}
                    onDecide={(d, n) => void handleDecision(s.id, d, n)}
                  />
                ))}
              </div>
            </>
          ) : (
            <Card className="p-4 space-y-4">
              <div>
                <h2 className="text-base font-bold">Places where no bus was found</h2>
                <div className="flex items-baseline gap-2 mt-1">
                  <span className="text-3xl font-bold tabular-nums text-risk-high">
                    {nonePlaces.length}
                  </span>
                  <span className="text-xs text-slate-600 dark:text-slate-400">
                    of {net.places.length} places have no bus stop within 1 km and no route passing
                    by
                  </span>
                </div>
              </div>

              <p className="text-xs rounded-lg bg-amber-50 dark:bg-amber-950/40 border border-amber-300 dark:border-amber-700/60 p-3 flex items-start gap-2">
                <AlertTriangle className="w-4 h-4 text-amber-700 dark:text-amber-400 shrink-0 mt-0.5" />
                <span>
                  <strong>Check before deciding.</strong> OpenStreetMap has only {net.routes.length}{' '}
                  of the city&apos;s bus routes, so a bus may already run to some of these places.
                </span>
              </p>

              <div
                role="group"
                aria-label="Gap list view"
                className="inline-flex rounded-lg border border-slate-300 dark:border-slate-700 overflow-hidden"
              >
                {(
                  [
                    ['new', 'New routes'],
                    ['places', 'Places'],
                    ['roads', 'Roads'],
                  ] as [WithoutList, string][]
                ).map(([v, label]) => (
                  <button
                    key={v}
                    type="button"
                    aria-pressed={withoutList === v}
                    onClick={() => {
                      setWithoutList(v);
                      setSelectedSpot(null);
                      setOpenSugId((prev) => ({ ...prev, without: null }));
                      setFormKind(null);
                      setFormError('');
                    }}
                    className={`px-3 py-1.5 text-xs font-semibold ${
                      withoutList === v
                        ? 'bg-primary text-white'
                        : 'hover:bg-primary-tint dark:hover:bg-slate-800'
                    }`}
                  >
                    {label}
                  </button>
                ))}
              </div>

              {withoutList === 'new' && (
                <div className="space-y-3">
                  <p className="text-xs text-slate-600 dark:text-slate-400">
                    {freshSuggestions.length} new routes would reach{' '}
                    {freshSuggestions.reduce((n, s) => n + s.places.length, 0)} of these places. Each
                    one starts at a bus stand and follows real roads.
                  </p>
                  {tabSuggestions.map((s) => (
                    <SuggestionCard
                      key={s.id}
                      suggestion={s}
                      isOpen={activeSugId === s.id}
                      formKind={activeSugId === s.id ? formKind : null}
                      noteText={noteText}
                      formError={activeSugId === s.id ? formError : ''}
                      saving={decideMutation.isPending}
                      healthySpareCount={healthySpareCount}
                      fleetAvgLPerKm={fleetAvgLPerKm}
                      onToggle={() => {
                        const next = activeSugId === s.id ? null : s.id;
                        setOpenSugId((prev) => ({ ...prev, without: next }));
                        setSelectedSpot(null);
                        setFormKind(null);
                        setFormError('');
                        setNoteText('');
                      }}
                      onOpenForm={(k) => {
                        setFormKind(k);
                        setFormError('');
                      }}
                      onNoteChange={setNoteText}
                      onDecide={(d, n) => void handleDecision(s.id, d, n)}
                    />
                  ))}
                </div>
              )}

              {withoutList === 'places' && (
                <ol className="space-y-2 max-h-[420px] overflow-y-auto pr-1">
                  {nonePlaces.map((p) => {
                    const active = selectedSpot && 'lat' in selectedSpot && selectedSpot.name === p.name;
                    return (
                      <li key={`${p.name}-${p.lat}-${p.lon}`}>
                        <button
                          type="button"
                          onClick={() => setSelectedSpot(active ? null : p)}
                          className={`w-full text-left px-3 py-2 rounded-lg border text-sm transition-colors ${
                            active
                              ? 'border-risk-high bg-red-50 dark:bg-red-950/30'
                              : 'border-slate-200 dark:border-slate-800 hover:border-primary/60'
                          }`}
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-semibold">{p.name}</span>
                            <span className="text-xs font-bold tabular-nums text-risk-high">
                              {p.stop_km.toFixed(1)} km
                            </span>
                          </div>
                          <div className="text-xs text-slate-500">
                            {p.kind.charAt(0).toUpperCase() + p.kind.slice(1)}. Distance to the
                            nearest mapped stop.
                          </div>
                        </button>
                      </li>
                    );
                  })}
                </ol>
              )}

              {withoutList === 'roads' && (
                <ol className="space-y-2 max-h-[420px] overflow-y-auto pr-1">
                  {net.roads.map((r, i) => {
                    const active = selectedSpot && 'none_km' in selectedSpot && selectedSpot.name === r.name;
                    return (
                      <li key={`${r.name}-${i}`}>
                        <button
                          type="button"
                          onClick={() => setSelectedSpot(active ? null : r)}
                          className={`w-full text-left px-3 py-2 rounded-lg border text-sm transition-colors ${
                            active
                              ? 'border-slate-900 bg-slate-100 dark:bg-slate-800'
                              : 'border-slate-200 dark:border-slate-800 hover:border-primary/60'
                          }`}
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-semibold">{r.name}</span>
                            <span className="text-xs font-bold tabular-nums">
                              {r.none_km.toFixed(1)} km
                            </span>
                          </div>
                          <div className="text-xs text-slate-500">
                            {r.kind}. {r.none_km.toFixed(1)} of {r.km.toFixed(1)} km has no bus found.
                          </div>
                        </button>
                      </li>
                    );
                  })}
                </ol>
              )}
            </Card>
          )}
        </div>

        {/* Right: Leaflet Map */}
        <Card className="lg:col-span-7 p-3 space-y-3 lg:sticky lg:top-4">
          <div
            ref={mapContainerRef}
            className="w-full h-[460px] rounded-lg overflow-hidden border border-slate-200 dark:border-slate-700 z-0"
            aria-label="OpenStreetMap bus routes and coverage map"
          />
          <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5 text-xs text-slate-700 dark:text-slate-300">
            <LegendLine color={ROUTE_BLUE} label="Has a bus route" />
            {tab === 'with' ? (
              <LegendDot color="#fff" border={ROUTE_BLUE} label="Bus stop" />
            ) : (
              <>
                <LegendLine color={GREY_STOP} label="Probably has a bus (stop within 1 km)" />
                <LegendLine color={RED_NONE} label="No bus found" />
                <LegendDot color={RED_NONE} border="#fff" label="Place with no bus found" />
                <LegendDot color={INK} border={INK} label="Bus stop" />
              </>
            )}
            {activeSug && (
              <>
                {activeSug.path && (
                  <LegendLine
                    color={SUG_ORANGE}
                    label={tab === 'with' ? 'Suggested extension' : 'Suggested route'}
                  />
                )}
                <LegendDot color={SUG_ORANGE} border={INK} label="Place to serve" />
              </>
            )}
          </div>
          <p className="text-[11px] text-slate-500 flex items-center gap-1">
            <MapPin className="w-3 h-3 shrink-0" aria-hidden="true" />
            <span>Map data © OpenStreetMap contributors</span>
          </p>
        </Card>
      </div>

      {/* Trip Calculator */}
      <Card className="p-5 space-y-5">
        <div>
          <h2 className="text-lg font-bold">
            How long is a trip, and how many buses are needed?
          </h2>
          <p className="text-xs text-slate-500 mt-0.5">
            An estimate. The speed, break and working day are assumptions. Time a real ride, then
            move the speed until the trip time matches.
          </p>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          <div className="lg:col-span-5 space-y-4">
            <label className="block space-y-1 text-sm">
              <span className="font-semibold">Route</span>
              <select
                value={calcId}
                onChange={(e) => setCalcId(e.target.value)}
                className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-bg dark:bg-slate-800 px-3 py-2 text-sm"
              >
                <optgroup label="Routes with buses">
                  {net.routes.map((r) => (
                    <option key={r.route_id} value={r.route_id}>
                      {r.route_id}, {r.route_name} ({r.length_km} km)
                    </option>
                  ))}
                </optgroup>
                {freshSuggestions.length > 0 && (
                  <optgroup label="Suggested new routes">
                    {freshSuggestions.map((s) => (
                      <option key={s.id} value={s.id}>
                        {s.title} ({s.length_km ?? 0} km)
                      </option>
                    ))}
                  </optgroup>
                )}
              </select>
            </label>

            <SliderField
              label="Average speed, with stops"
              value={speedKmh}
              min={8}
              max={45}
              output={`${speedKmh} km/h`}
              onChange={setSpeedKmh}
            />
            <SliderField
              label="Break after each trip"
              value={restMin}
              min={0}
              max={30}
              output={`${restMin} min`}
              onChange={setRestMin}
            />
            <SliderField
              label="Working day, from 5 am"
              value={hours}
              min={6}
              max={18}
              output={`${hours} hours`}
              onChange={setHours}
            />
            <SliderField
              label="A bus every"
              value={everyMin}
              min={5}
              max={120}
              step={5}
              output={`${everyMin} min`}
              onChange={setEveryMin}
            />
          </div>

          <div className="lg:col-span-7 space-y-4">
            <div
              className="grid grid-cols-2 sm:grid-cols-4 gap-3"
              aria-live="polite"
            >
              <CalcTile value={formatMinutes(calc.rideMin)} label="for one trip, one way" />
              <CalcTile value={String(calc.tripsPerBus)} label="trips a day for one bus" />
              <CalcTile
                value={formatMinutes(calc.roundTripMin)}
                label="to go and come back, with breaks"
              />
              <CalcTile
                value={calc.tripsPerBus > 1 ? String(calc.busesNeeded) : '–'}
                label={`${calc.busesNeeded === 1 ? 'bus' : 'buses'} needed for one every ${everyMin} min`}
              />
            </div>

            <div className="space-y-1.5">
              <h3 className="text-sm font-bold">One bus, one day</h3>
              <div
                className="flex h-6 w-full rounded overflow-hidden bg-slate-200 dark:bg-slate-800"
                role="img"
                aria-label={`${calc.tripsPerBus} trips in ${hours} hours`}
              >
                {Array.from({ length: calc.tripsPerBus }, (_, i) => (
                  <div key={i} className="contents">
                    <span
                      style={{
                        width: `${(calc.rideMin / (hours * 60)) * 100}%`,
                        background: i % 2 ? SUG_ORANGE : ROUTE_BLUE,
                      }}
                    />
                    {i < calc.tripsPerBus - 1 && (
                      <span
                        style={{ width: `${(restMin / (hours * 60)) * 100}%` }}
                        className="bg-slate-300 dark:bg-slate-700"
                      />
                    )}
                  </div>
                ))}
              </div>
              <div className="flex items-center justify-between text-[11px] text-slate-600 dark:text-slate-400">
                <span>5 am</span>
                <span className="flex items-center gap-3">
                  <LegendLine color={ROUTE_BLUE} label="Going" />
                  <LegendLine color={SUG_ORANGE} label="Coming back" />
                </span>
                <span>{formatClockHour((5 + hours) % 24)}</span>
              </div>
            </div>

            <p className="text-sm text-slate-700 dark:text-slate-300">
              {calc.tripsPerBus > 0 ? (
                <>
                  <strong>
                    {calcKm} km at {speedKmh} km/h is {calc.rideMin} minutes.
                  </strong>{' '}
                  Going and coming back takes {calc.roundTripMin} minutes with breaks.{' '}
                  {calc.roundTripMin} ÷ {everyMin} means {calc.busesNeeded}{' '}
                  {calc.busesNeeded === 1 ? 'bus' : 'buses'}.
                </>
              ) : (
                'One trip does not fit in this working day.'
              )}
            </p>
          </div>
        </div>
      </Card>
    </div>
  );
}

function SuggestionCard({
  suggestion: s,
  isOpen,
  formKind,
  noteText,
  formError,
  saving,
  healthySpareCount,
  fleetAvgLPerKm,
  onToggle,
  onOpenForm,
  onNoteChange,
  onDecide,
}: {
  suggestion: RouteSuggestion;
  isOpen: boolean;
  formKind: FormKind;
  noteText: string;
  formError: string;
  saving: boolean;
  healthySpareCount: number;
  fleetAvgLPerKm: number;
  onToggle: () => void;
  onOpenForm: (kind: FormKind) => void;
  onNoteChange: (val: string) => void;
  onDecide: (decision: RouteDecisionValue, note?: string) => void;
}) {
  const sub = Object.entries(s.evidence)
    .slice(0, 2)
    .map(([k, v]) => `${k}: ${v}`)
    .join('. ');
  const d = s.decision;
  const routeKm = s.length_km ?? 0;
  const plan = routeKm > 0 ? calculateTripPlan(routeKm, defaultSpeedForRoute(routeKm), 10, 16, 15) : null;
  const estDieselPerDay = plan ? Math.round(routeKm * 2 * plan.tripsPerBus * fleetAvgLPerKm) : 0;
  const shortBuses = plan ? healthySpareCount < plan.busesNeeded : false;

  return (
    <Card
      className={`overflow-hidden transition-colors ${
        isOpen ? 'border-primary ring-1 ring-primary/30' : ''
      }`}
    >
      <button
        type="button"
        aria-expanded={isOpen}
        onClick={onToggle}
        className="w-full text-left p-4 flex items-start justify-between gap-3 hover:bg-slate-50 dark:hover:bg-slate-800/60"
      >
        <div className="space-y-0.5 min-w-0">
          <div className="font-bold text-sm text-primary dark:text-slate-100">{s.title}</div>
          <div className="text-xs text-slate-600 dark:text-slate-400">{sub}</div>
        </div>
        {d && (
          <span
            className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-bold shrink-0 ${
              d.decision === 'Rejected'
                ? 'bg-red-100 text-red-800 dark:bg-red-900/40 dark:text-red-200'
                : 'bg-emerald-100 text-emerald-800 dark:bg-emerald-900/40 dark:text-emerald-200'
            }`}
          >
            {d.decision === 'Rejected' ? (
              <X className="w-3 h-3" aria-hidden="true" />
            ) : (
              <Check className="w-3 h-3" aria-hidden="true" />
            )}
            <span>{d.decision}</span>
          </span>
        )}
      </button>

      {isOpen && (
        <div className="px-4 pb-4 space-y-3 border-t border-slate-100 dark:border-slate-800 pt-3 text-sm">
          <p className="text-slate-700 dark:text-slate-300">{s.reason}</p>

          <dl className="grid grid-cols-2 gap-2 text-xs bg-slate-50 dark:bg-slate-800/60 rounded-lg p-3">
            {Object.entries(s.evidence).map(([k, v]) => (
              <div key={k}>
                <dt className="text-slate-500">{k}</dt>
                <dd className="font-semibold">{String(v)}</dd>
              </div>
            ))}
          </dl>

          {plan && (
            <div className="rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800/40 p-3 space-y-2 text-xs">
              <div className="grid grid-cols-3 gap-2">
                <div>
                  <div className="text-slate-500">Buses needed</div>
                  <div className="font-bold text-sm tabular-nums">{plan.busesNeeded}</div>
                </div>
                <div>
                  <div className="text-slate-500">Healthy &amp; free</div>
                  <div className="font-bold text-sm tabular-nums">{healthySpareCount}</div>
                </div>
                <div>
                  <div className="text-slate-500">Est. diesel/day</div>
                  <div className="font-bold text-sm tabular-nums">~{estDieselPerDay} L</div>
                </div>
              </div>
              {shortBuses && (
                <p className="font-semibold text-risk-high">
                  Not enough healthy spare buses today ({healthySpareCount} free, {plan.busesNeeded}{' '}
                  needed).
                </p>
              )}
              <p className="text-[10px] text-slate-500">
                Synthetic fleet &amp; fuel estimates ({fleetAvgLPerKm.toFixed(2)} L/km).
              </p>
            </div>
          )}

          <p className="text-xs rounded-lg bg-amber-50/70 dark:bg-amber-950/30 border border-amber-200 dark:border-amber-800 p-2.5">
            <strong>Check first.</strong> {s.check}
          </p>

          {d ? (
            <div className="space-y-2">
              {d.note && (
                <p className="text-xs">
                  <strong>Note:</strong> {d.note}
                </p>
              )}
              <button
                type="button"
                disabled={saving}
                onClick={() => onDecide('Reopened')}
                className="px-3 py-1.5 rounded-lg border border-slate-300 dark:border-slate-600 text-xs font-semibold hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-50"
              >
                Reopen
              </button>
            </div>
          ) : formKind ? (
            <form
              className="space-y-2"
              onSubmit={(e) => {
                e.preventDefault();
                onDecide(formKind, noteText);
              }}
            >
              <label htmlFor={`note-${s.id}`} className="block text-xs font-semibold">
                {formKind === 'Rejected' ? 'Why not?' : 'What should change?'}
              </label>
              <textarea
                id={`note-${s.id}`}
                maxLength={1000}
                rows={3}
                value={noteText}
                onChange={(e) => onNoteChange(e.target.value)}
                className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-bg dark:bg-slate-900 p-2 text-xs"
              />
              {formError && (
                <p role="alert" className="text-xs font-semibold text-risk-high">
                  {formError}
                </p>
              )}
              <div className="flex items-center gap-2">
                <button
                  type="submit"
                  disabled={saving}
                  className="px-3 py-1.5 rounded-lg bg-primary text-white text-xs font-bold hover:opacity-90 disabled:opacity-50"
                >
                  Save
                </button>
                <button
                  type="button"
                  onClick={() => onOpenForm(null)}
                  className="px-3 py-1.5 rounded-lg border border-slate-300 dark:border-slate-600 text-xs font-semibold hover:bg-slate-100 dark:hover:bg-slate-800"
                >
                  Cancel
                </button>
              </div>
            </form>
          ) : (
            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                disabled={saving}
                onClick={() => onDecide('Accepted')}
                className="px-3 py-1.5 rounded-lg bg-primary text-white text-xs font-bold hover:opacity-90 disabled:opacity-50"
              >
                Accept
              </button>
              <button
                type="button"
                onClick={() => onOpenForm('Accepted with edits')}
                className="px-3 py-1.5 rounded-lg border border-slate-300 dark:border-slate-600 text-xs font-semibold hover:bg-slate-100 dark:hover:bg-slate-800"
              >
                Edit
              </button>
              <button
                type="button"
                onClick={() => onOpenForm('Rejected')}
                className="px-3 py-1.5 rounded-lg border border-slate-300 dark:border-slate-600 text-xs font-semibold hover:bg-slate-100 dark:hover:bg-slate-800"
              >
                Reject
              </button>
            </div>
          )}
        </div>
      )}
    </Card>
  );
}

function SliderField({
  label,
  value,
  min,
  max,
  step = 1,
  output,
  onChange,
}: {
  label: string;
  value: number;
  min: number;
  max: number;
  step?: number;
  output: string;
  onChange: (val: number) => void;
}) {
  return (
    <label className="block space-y-1 text-sm">
      <div className="flex items-center justify-between gap-2">
        <span className="font-medium text-slate-700 dark:text-slate-300">{label}</span>
        <output className="text-xs font-bold tabular-nums text-primary dark:text-indigo-300">
          {output}
        </output>
      </div>
      <input
        type="range"
        min={min}
        max={max}
        step={step}
        value={value}
        onChange={(e) => onChange(Number(e.target.value))}
        className="w-full accent-primary"
      />
    </label>
  );
}

function CalcTile({ value, label }: { value: string; label: string }) {
  return (
    <div className="rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800/60 p-3">
      <div className="text-xl font-bold tabular-nums text-primary dark:text-slate-100">
        {value}
      </div>
      <div className="text-[11px] text-slate-600 dark:text-slate-400 leading-snug mt-0.5">
        {label}
      </div>
    </div>
  );
}

function LegendLine({ color, label }: { color: string; label: string }) {
  return (
    <span className="inline-flex items-center gap-1.5">
      <i className="inline-block w-4 h-1 rounded-full" style={{ background: color }} />
      <span>{label}</span>
    </span>
  );
}

function LegendDot({
  color,
  border,
  label,
}: {
  color: string;
  border: string;
  label: string;
}) {
  return (
    <span className="inline-flex items-center gap-1.5">
      <i
        className="inline-block w-2.5 h-2.5 rounded-full border-2"
        style={{ background: color, borderColor: border }}
      />
      <span>{label}</span>
    </span>
  );
}
