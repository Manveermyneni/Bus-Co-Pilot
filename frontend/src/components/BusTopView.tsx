import { useState, type KeyboardEvent } from 'react';
import {
  buildBusZoneStates,
  type BusZoneId,
  type ZoneSeverity,
  type ZoneState,
} from '../lib/componentMap';
import type { TyreHistoryRecord, TyrePoint } from '../types';

export interface BusTopViewProps {
  enginePosition?: 'front' | 'rear';
  reasons?: string[];
  riskBand?: 'Low' | 'Medium' | 'High';
  tyreLatest?: Record<string, TyrePoint | undefined>;
  tyreHistory?: TyreHistoryRecord[];
  hasServiceLog?: boolean;
  /** Optional picker mode (e.g. /report page tyre selection) */
  selectedTyre?: string;
  tyrePickerOnly?: boolean;
  onSelectZone?: (zoneId: BusZoneId, state: ZoneState) => void;
  compact?: boolean;
}

const SEV_SYMBOL: Record<ZoneSeverity, string> = {
  OK: '✓',
  Watch: '▲',
  Critical: '!',
};

function zoneColors(sev: ZoneSeverity, isSelected: boolean): {
  fill: string;
  stroke: string;
  strokeWidth: number;
  dash?: string;
} {
  if (isSelected) {
    return { fill: '#1D0A69', stroke: '#1D0A69', strokeWidth: 3 };
  }
  if (sev === 'Critical') {
    return { fill: '#FEE2E2', stroke: '#B91C1C', strokeWidth: 3 };
  }
  if (sev === 'Watch') {
    return { fill: '#FEF3C7', stroke: '#B45309', strokeWidth: 2.5, dash: '5 3' };
  }
  return { fill: '#DCFCE7', stroke: '#15803D', strokeWidth: 1.5 };
}

interface ZoneRectProps {
  x: number;
  y: number;
  w: number;
  h: number;
  state: ZoneState;
  isSelected: boolean;
  disabled?: boolean;
  onFocus: (s: ZoneState) => void;
  onBlur: () => void;
  onSelect: (s: ZoneState) => void;
}

function ZoneRect({
  x,
  y,
  w,
  h,
  state,
  isSelected,
  disabled = false,
  onFocus,
  onBlur,
  onSelect,
}: ZoneRectProps) {
  const c = zoneColors(state.severity, isSelected);
  const textColor = isSelected ? '#FFFFFF' : '#150202';

  const onKeyDown = (e: KeyboardEvent<SVGGElement>) => {
    if (disabled) return;
    if (e.key === 'Enter' || e.key === ' ') {
      e.preventDefault();
      onSelect(state);
    }
  };

  return (
    <g
      role="button"
      tabIndex={disabled ? -1 : 0}
      aria-label={`${state.label}: ${state.severity}. ${state.message}`}
      onMouseEnter={() => onFocus(state)}
      onMouseLeave={onBlur}
      onFocus={() => onFocus(state)}
      onBlur={onBlur}
      onClick={() => !disabled && onSelect(state)}
      onKeyDown={onKeyDown}
      className={disabled ? 'opacity-60' : 'cursor-pointer focus:outline-none'}
    >
      <rect
        x={x}
        y={y}
        width={w}
        height={h}
        rx={6}
        fill={c.fill}
        stroke={c.stroke}
        strokeWidth={c.strokeWidth}
        strokeDasharray={c.dash}
      />
      <text
        x={x + w / 2}
        y={y + h / 2 - 4}
        textAnchor="middle"
        fontSize="10"
        fontWeight="700"
        fill={textColor}
      >
        {state.label}
      </text>
      <text
        x={x + w / 2}
        y={y + h / 2 + 9}
        textAnchor="middle"
        fontSize="9"
        fontWeight="600"
        fill={textColor}
      >
        {SEV_SYMBOL[state.severity]} {state.severity}
      </text>
    </g>
  );
}

/** Original 2D top-down schematic SVG of a city bus (light/dark/high-contrast safe). */
export function BusTopView({
  enginePosition = 'rear',
  reasons = [],
  riskBand = 'Low',
  tyreLatest = {},
  tyreHistory = [],
  hasServiceLog = false,
  selectedTyre,
  tyrePickerOnly = false,
  onSelectZone,
  compact = false,
}: BusTopViewProps) {
  const [hovered, setHovered] = useState<ZoneState | null>(null);
  const zones = buildBusZoneStates({
    reasons,
    riskBand,
    tyreLatest,
    tyreHistory,
    hasServiceLog,
  });

  // Front vs rear engine layout coordinates
  const engineY = enginePosition === 'front' ? 56 : 270;
  const coolantY = enginePosition === 'front' ? 28 : 308;
  const oilY = enginePosition === 'front' ? 96 : 230;

  const handleSelect = (st: ZoneState) => {
    onSelectZone?.(st.id, st);
  };

  return (
    <div className="space-y-2">
      <div className="flex justify-center">
        <svg
          viewBox="0 0 260 360"
          className={
            compact
              ? 'w-full max-w-[200px] h-auto'
              : 'w-full max-w-[280px] h-auto'
          }
          role="img"
          aria-label={`Top-down schematic of city bus with ${enginePosition} engine showing health status of engine, oil, coolant, battery, fuel, AdBlue, and six tyres`}
        >
          {/* Bus body outline */}
          <rect
            x="44"
            y="14"
            width="172"
            height="332"
            rx="22"
            className="fill-slate-100 stroke-slate-500 dark:fill-slate-800 dark:stroke-slate-400"
            strokeWidth="2.5"
          />
          {/* Front windshield arc */}
          <path
            d="M 56 26 Q 130 16 204 26"
            fill="none"
            className="stroke-slate-400 dark:stroke-slate-500"
            strokeWidth="3"
          />
          <text
            x="130"
            y="10"
            textAnchor="middle"
            fontSize="8.5"
            fontWeight="700"
            className="fill-slate-500 dark:fill-slate-400"
          >
            ▲ FRONT ▲
          </text>

          {/* Tyres: FL, FR */}
          <ZoneRect
            x={6}
            y={58}
            w={36}
            h={48}
            state={zones.tyre_fl_kpa}
            isSelected={selectedTyre === 'tyre_fl_kpa'}
            onFocus={setHovered}
            onBlur={() => setHovered(null)}
            onSelect={handleSelect}
          />
          <ZoneRect
            x={218}
            y={58}
            w={36}
            h={48}
            state={zones.tyre_fr_kpa}
            isSelected={selectedTyre === 'tyre_fr_kpa'}
            onFocus={setHovered}
            onBlur={() => setHovered(null)}
            onSelect={handleSelect}
          />

          {/* Rear Dual Tyres: RLO, RLI | RRI, RRO */}
          <ZoneRect
            x={4}
            y={236}
            w={36}
            h={52}
            state={zones.tyre_rlo_kpa}
            isSelected={selectedTyre === 'tyre_rlo_kpa'}
            onFocus={setHovered}
            onBlur={() => setHovered(null)}
            onSelect={handleSelect}
          />
          <ZoneRect
            x={48}
            y={236}
            w={34}
            h={52}
            state={zones.tyre_rli_kpa}
            isSelected={selectedTyre === 'tyre_rli_kpa'}
            onFocus={setHovered}
            onBlur={() => setHovered(null)}
            onSelect={handleSelect}
          />
          <ZoneRect
            x={178}
            y={236}
            w={34}
            h={52}
            state={zones.tyre_rri_kpa}
            isSelected={selectedTyre === 'tyre_rri_kpa'}
            onFocus={setHovered}
            onBlur={() => setHovered(null)}
            onSelect={handleSelect}
          />
          <ZoneRect
            x={220}
            y={236}
            w={36}
            h={52}
            state={zones.tyre_rro_kpa}
            isSelected={selectedTyre === 'tyre_rro_kpa'}
            onFocus={setHovered}
            onBlur={() => setHovered(null)}
            onSelect={handleSelect}
          />

          {/* Internal Engine/Support Zones */}
          <ZoneRect
            x={92}
            y={coolantY}
            w={76}
            h={26}
            state={zones.coolant}
            isSelected={false}
            disabled={tyrePickerOnly}
            onFocus={setHovered}
            onBlur={() => setHovered(null)}
            onSelect={handleSelect}
          />
          <ZoneRect
            x={92}
            y={engineY}
            w={76}
            h={34}
            state={zones.engine}
            isSelected={false}
            disabled={tyrePickerOnly}
            onFocus={setHovered}
            onBlur={() => setHovered(null)}
            onSelect={handleSelect}
          />
          <ZoneRect
            x={92}
            y={oilY}
            w={76}
            h={30}
            state={zones.oil}
            isSelected={false}
            disabled={tyrePickerOnly}
            onFocus={setHovered}
            onBlur={() => setHovered(null)}
            onSelect={handleSelect}
          />
          <ZoneRect
            x={58}
            y={142}
            w={66}
            h={34}
            state={zones.fuel}
            isSelected={false}
            disabled={tyrePickerOnly}
            onFocus={setHovered}
            onBlur={() => setHovered(null)}
            onSelect={handleSelect}
          />
          <ZoneRect
            x={136}
            y={142}
            w={66}
            h={34}
            state={zones.adblue}
            isSelected={false}
            disabled={tyrePickerOnly}
            onFocus={setHovered}
            onBlur={() => setHovered(null)}
            onSelect={handleSelect}
          />
          <ZoneRect
            x={92}
            y={186}
            w={76}
            h={30}
            state={zones.battery}
            isSelected={false}
            disabled={tyrePickerOnly}
            onFocus={setHovered}
            onBlur={() => setHovered(null)}
            onSelect={handleSelect}
          />
        </svg>
      </div>

      {/* Keyboard/hover tooltip banner */}
      {!compact && (
        <div
          role="status"
          aria-live="polite"
          className="min-h-[38px] p-2.5 rounded-lg bg-slate-100 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 text-xs text-slate-800 dark:text-slate-200"
        >
          {hovered ? (
            <>
              <strong>
                {hovered.label} ({hovered.severity}):
              </strong>{' '}
              {hovered.message}
            </>
          ) : (
            <span className="text-slate-500 dark:text-slate-400">
              {tyrePickerOnly
                ? 'Tap or focus a tyre zone to select the affected tyre.'
                : 'Hover, focus, or click any component zone to inspect its plain-English API reason.'}
            </span>
          )}
        </div>
      )}
    </div>
  );
}
