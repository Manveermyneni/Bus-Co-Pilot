const SENSOR_LABELS: Record<string, { label: string; unit: string }> = {
  coolant_temp_c: { label: 'Coolant Temperature', unit: '°C' },
  oil_pressure_kpa: { label: 'Oil Pressure', unit: 'kPa' },
  fuel_rate_lph: { label: 'Fuel Rate', unit: 'L/h' },
  engine_load_pct: { label: 'Engine Load', unit: '%' },
  battery_voltage: { label: 'Battery Voltage', unit: 'V' },
  fault_codes: { label: 'Fault Codes', unit: '' },
};

export function formatScore(value: number): string {
  return value.toFixed(1);
}

export function formatDelta(delta: number | null): string {
  if (delta === null || Number.isNaN(delta)) return '—';
  if (delta === 0) return '0.0';
  return `${delta > 0 ? '+' : ''}${delta.toFixed(1)}`;
}

export function formatMetric(value: number, decimals = 3): string {
  return value.toFixed(decimals);
}

export function formatLeadTime(days: number | null): string {
  if (days === null || Number.isNaN(days)) return 'N/A';
  return `${days.toFixed(1)}d`;
}

export function formatSensorLabel(sensor: string): string {
  return SENSOR_LABELS[sensor]?.label ?? sensor.replace(/_/g, ' ');
}

export function formatSensorUnit(sensor: string): string {
  return SENSOR_LABELS[sensor]?.unit ?? '';
}

export function formatTimestamp(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleString(undefined, {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}
