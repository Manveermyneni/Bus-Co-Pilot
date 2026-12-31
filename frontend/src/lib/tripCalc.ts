/**
 * Trip calculator formulas ported directly from web/app.js and README.md.
 *
 * - trip minutes = max(1, round(km / speed * 60))
 * - turnaround (one way + break) = ride + rest
 * - trips per bus per day = floor((hours * 60 + rest) / turnaround)
 *   (no break needed after the last trip)
 * - round trip with breaks = 2 * turnaround
 * - buses needed = ceil(2 * turnaround / every)
 */

export interface TripPlanResult {
  rideMin: number;
  turnMin: number;
  roundTripMin: number;
  tripsPerBus: number;
  busesNeeded: number;
}

export function defaultSpeedForRoute(lengthKm: number): number {
  return lengthKm > 25 ? 25 : 15;
}

export function calculateTripPlan(
  km: number,
  speedKmh: number,
  restMin: number,
  hours: number,
  everyMin: number
): TripPlanResult {
  const rideMin = Math.max(1, Math.round((km / speedKmh) * 60));
  const turnMin = rideMin + restMin;
  const roundTripMin = 2 * turnMin;
  const tripsPerBus = Math.floor((hours * 60 + restMin) / turnMin);
  const busesNeeded = Math.ceil(roundTripMin / everyMin);
  return { rideMin, turnMin, roundTripMin, tripsPerBus, busesNeeded };
}

export function formatMinutes(m: number): string {
  return m < 60 ? `${m} min` : `${Math.floor(m / 60)} h ${m % 60} min`;
}

export function formatClockHour(hour24: number): string {
  const h = ((hour24 % 24) + 24) % 24;
  return `${h % 12 || 12} ${h < 12 ? 'am' : 'pm'}`;
}
