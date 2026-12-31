# Tyre-Pressure Monitoring Report (Rule-Based)

> **Note:** All tyre readings and events in this report are **synthetic** and completely independent of the engine RandomForest pipeline.

## 1. Daily Status Summary
- **Total Bus-Tyre-Days Evaluated:** 131,400
- **Dual-Tyre Mismatch Flags (> 35 kPa):** 142

| Status | Count |
| :--- | ---: |
| OK | 131,347 |
| Sudden loss | 22 |
| Watch | 31 |

## 2. Slow-Leak Events (Predictable)
- **Events Evaluated:** 12
- **Warned Before Flat (< 300 kPa):** 6/12
- **Median Warning Lead Time:** 1.5 days (max 8 days)

## 3. External Puncture Events (NOT Predictable by Design)
External punctures (e.g. nails/road debris) cause sudden pressure drops with no prior trend, so they are **not predictable in advance** by design.
- **Events Evaluated:** 10
- **Median Detection Delay:** 0.0 days (same-day alert = `0.0` days)
