# Exploratory Data Analysis Summary (Module 1)

> **Note:** All data analyzed in this report (`data/bus_daily_readings.csv`) is **synthetic**.

## 1. Data Quality Summary
- **Shape:** 21,900 rows × 13 columns
- **Fleet & Horizon:** 60 buses, days 0 to 364
- **Missing Values (Nulls):** 0 total nulls across all columns
- **Duplicate Rows:** 0 exact duplicate rows; 0 duplicate `(bus_id, day)` pairs
- **Monotonic `engine_hours`:** PASS (0 negative daily diffs across 0 buses; daily diff range: [10.00, 16.00] hrs)

### Column Data Types
| Column | Dtype | Nulls |
| :--- | :--- | ---: |
| `bus_id` | `str` | 0 |
| `day` | `int64` | 0 |
| `engine_hours` | `float64` | 0 |
| `engine_rpm` | `float64` | 0 |
| `coolant_temp_c` | `float64` | 0 |
| `oil_pressure_kpa` | `float64` | 0 |
| `fuel_rate_lph` | `float64` | 0 |
| `engine_load_pct` | `float64` | 0 |
| `battery_voltage` | `float64` | 0 |
| `intake_air_temp_c` | `float64` | 0 |
| `adblue_level_pct` | `float64` | 0 |
| `fault_codes` | `int64` | 0 |
| `breakdown` | `int64` | 0 |

## 2. Breakdown Events & Inter-Event Spacing
- **Total Breakdowns:** 137 events across 21,900 bus-days (0.626%)
- **Events per Bus:** min=0, median=2.0, mean=2.28, max=6 (7 buses with 0 events)
- **Spacing Between Consecutive Events (n=84 intervals):** min=1 days, median=53.5 days, mean=64.3 days, max=252 days
- **Figure:** `reports/figures/breakdown_events_distribution.png`

## 3. Event Study (Days -30 to 0 Before Breakdown vs Fleet Average)
| Sensor | Fleet Avg | Day -30 | Day -7 | Day -1 | Day 0 (Breakdown) |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `coolant_temp_c` | 86.03 | 86.04 | 86.69 | 89.88 | 89.81 |
| `oil_pressure_kpa` | 380.51 | 378.51 | 373.41 | 349.79 | 344.14 |
| `fuel_rate_lph` | 21.97 | 21.95 | 22.33 | 23.15 | 23.31 |
| `engine_load_pct` | 54.83 | 55.58 | 56.33 | 58.77 | 59.13 |
| `battery_voltage` | 27.61 | 27.60 | 27.47 | 27.06 | 26.89 |
| `fault_codes` | 0.40 | 0.42 | 1.05 | 3.45 | 4.39 |
- **Figure:** `reports/figures/event_study.png`

## 4. Between-Bus vs Within-Bus Variance
| Sensor | Between-Bus Var | Within-Bus Var | Between Share | Within Share |
| :--- | ---: | ---: | ---: | ---: |
| `engine_hours` | 82270728.481 | 1882629.022 | 97.8% | 2.2% |
| `engine_load_pct` | 36.979 | 1.290 | 96.6% | 3.4% |
| `intake_air_temp_c` | 6.809 | 0.335 | 95.3% | 4.7% |
| `fuel_rate_lph` | 3.606 | 0.273 | 93.0% | 7.0% |
| `engine_rpm` | 4436.593 | 506.374 | 89.8% | 10.2% |
| `oil_pressure_kpa` | 318.437 | 127.566 | 71.4% | 28.6% |
| `coolant_temp_c` | 3.851 | 3.101 | 55.4% | 44.6% |
| `battery_voltage` | 0.079 | 0.196 | 28.6% | 71.4% |
| `fault_codes` | 0.007 | 0.669 | 1.1% | 98.9% |
| `adblue_level_pct` | 0.169 | 568.671 | 0.0% | 100.0% |
- **Figure:** `reports/figures/sensor_variance_decomposition.png`

## 5. AdBlue Behaviour (Refill Jump Detection)
- **Level Range:** 15.0% to 95.0% (mean 56.6%)
- **Daily Consumption (negative diffs):** median drop 5.50%/day (mean 5.48%/day)
- **Refill Jumps (daily diff >= +15%):** 1434 jumps detected across 60 buses (mean jump +77.1%, range [+72.1%, +80.0%])
- **Figure:** `reports/figures/adblue_behaviour.png`
