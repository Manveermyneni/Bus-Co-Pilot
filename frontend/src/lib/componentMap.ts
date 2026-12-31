import type { TyreHistoryRecord, TyrePoint } from '../types';

export type BusZoneId =
  | 'engine'
  | 'oil'
  | 'coolant'
  | 'battery'
  | 'fuel'
  | 'adblue'
  | 'tyre_fl_kpa'
  | 'tyre_fr_kpa'
  | 'tyre_rlo_kpa'
  | 'tyre_rli_kpa'
  | 'tyre_rri_kpa'
  | 'tyre_rro_kpa';

export type ZoneSeverity = 'OK' | 'Watch' | 'Critical';

export interface ZoneState {
  id: BusZoneId;
  label: string;
  severity: ZoneSeverity;
  message: string;
  matchedReasons: string[];
}

export const FEATURE_TO_COMPONENT: { match: string; zone: BusZoneId }[] = [
  { match: 'coolant_temp', zone: 'coolant' },
  { match: 'coolant', zone: 'coolant' },
  { match: 'oil_pressure', zone: 'oil' },
  { match: 'oil', zone: 'oil' },
  { match: 'battery_voltage', zone: 'battery' },
  { match: 'battery', zone: 'battery' },
  { match: 'fuel_rate', zone: 'fuel' },
  { match: 'fuel', zone: 'fuel' },
  { match: 'engine_load', zone: 'engine' },
  { match: 'engine_rpm', zone: 'engine' },
  { match: 'fault_code', zone: 'engine' },
  { match: 'adblue', zone: 'adblue' },
  { match: 'tyre_fl', zone: 'tyre_fl_kpa' },
  { match: 'tyre_fr', zone: 'tyre_fr_kpa' },
  { match: 'tyre_rlo', zone: 'tyre_rlo_kpa' },
  { match: 'tyre_rli', zone: 'tyre_rli_kpa' },
  { match: 'tyre_rri', zone: 'tyre_rri_kpa' },
  { match: 'tyre_rro', zone: 'tyre_rro_kpa' },
];

export const ZONE_LABELS: Record<BusZoneId, string> = {
  engine: 'Engine',
  oil: 'Oil / Lubr.',
  coolant: 'Coolant',
  battery: 'Battery',
  fuel: 'Fuel Tank',
  adblue: 'AdBlue',
  tyre_fl_kpa: 'FL',
  tyre_fr_kpa: 'FR',
  tyre_rlo_kpa: 'RLO',
  tyre_rli_kpa: 'RLI',
  tyre_rri_kpa: 'RRI',
  tyre_rro_kpa: 'RRO',
};

const SEVERITY_RANK: Record<ZoneSeverity, number> = { OK: 0, Watch: 1, Critical: 2 };

function maxSeverity(a: ZoneSeverity, b: ZoneSeverity): ZoneSeverity {
  return SEVERITY_RANK[a] >= SEVERITY_RANK[b] ? a : b;
}

function pressureStatusToSeverity(status?: string): ZoneSeverity {
  if (!status) return 'OK';
  if (status === 'Critical' || status === 'Sudden loss' || status === 'Leak suspected') {
    return 'Critical';
  }
  if (status === 'Watch') return 'Watch';
  return 'OK';
}

function historyFlagToSeverity(flag?: string): ZoneSeverity {
  if (!flag) return 'OK';
  if (
    flag === 'Inspect before reuse' ||
    flag === 'Repeated damage - consider replacement'
  ) {
    return 'Critical';
  }
  if (flag === 'Previously punctured - watch') return 'Watch';
  return 'OK';
}

export function mapReasonToZone(reasonText: string): BusZoneId | null {
  const lower = reasonText.toLowerCase();
  for (const entry of FEATURE_TO_COMPONENT) {
    if (lower.includes(entry.match.replace(/_/g, ' ')) || lower.includes(entry.match)) {
      return entry.zone;
    }
  }
  return null;
}

export function buildBusZoneStates(params: {
  reasons: string[];
  riskBand?: 'Low' | 'Medium' | 'High';
  tyreLatest?: Record<string, TyrePoint | undefined>;
  tyreHistory?: TyreHistoryRecord[];
  hasServiceLog?: boolean;
}): Record<BusZoneId, ZoneState> {
  const {
    reasons,
    riskBand = 'Low',
    tyreLatest = {},
    tyreHistory = [],
    hasServiceLog = false,
  } = params;

  const states = {} as Record<BusZoneId, ZoneState>;
  (Object.keys(ZONE_LABELS) as BusZoneId[]).forEach((id) => {
    states[id] = {
      id,
      label: ZONE_LABELS[id],
      severity: 'OK',
      message: `${ZONE_LABELS[id]} operating normally.`,
      matchedReasons: [],
    };
  });

  // Map top-3 SHAP engine reasons to schematic zones
  const reasonSev: ZoneSeverity =
    riskBand === 'High' ? 'Critical' : riskBand === 'Medium' ? 'Watch' : 'OK';

  for (const reason of reasons) {
    const zone = mapReasonToZone(reason);
    if (!zone) continue;
    const st = states[zone];
    st.matchedReasons.push(reason);
    if (reasonSev !== 'OK') {
      st.severity = maxSeverity(st.severity, reasonSev);
    }
    if (zone === 'oil') {
      const actionNote = hasServiceLog ? 'Oil change due' : 'Inspect lubrication system';
      st.message = `${actionNote}: ${reason}`;
    } else {
      st.message = st.matchedReasons.join(' | ');
    }
  }

  // Tyre zones: colour from the WORSE of current pressure status and tyre-history flag
  const tyreIds: BusZoneId[] = [
    'tyre_fl_kpa',
    'tyre_fr_kpa',
    'tyre_rlo_kpa',
    'tyre_rli_kpa',
    'tyre_rri_kpa',
    'tyre_rro_kpa',
  ];
  for (const tid of tyreIds) {
    const pt = tyreLatest[tid];
    const hist = tyreHistory.find((h) => h.tyre_position === tid);
    const pSev = pressureStatusToSeverity(pt?.status);
    const hSev = historyFlagToSeverity(hist?.flag);
    const combined = maxSeverity(pSev, hSev);

    const parts: string[] = [];
    if (pt) {
      parts.push(`${pt.pressure_kpa.toFixed(0)} kPa (${pt.status}): ${pt.message}`);
    }
    if (hist && hist.flag !== 'OK') {
      parts.push(`History flag: ${hist.flag} — ${hist.message}`);
    }
    states[tid] = {
      id: tid,
      label: ZONE_LABELS[tid],
      severity: combined,
      message: parts.length > 0 ? parts.join(' | ') : 'Tyre pressure normal.',
      matchedReasons: parts,
    };
  }

  return states;
}
