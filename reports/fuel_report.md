# Fuel Consumption Forecast Report

> **Note:** All telemetry, duty roster, and fuel log data in this report are **synthetic**.

## 1. Chronological Split
- **Train days:** `45–250` (`12,360` rows)
- **Purge gap:** `7` days (`251–257`)
- **Test days:** `258–364` (`6,420` rows)
- **Model:** `HistGradientBoostingRegressor(loss="quantile")` at `0.1`, `0.5`, `0.9` (`random_state=42`)

## 2. Test-Set Results vs Baselines
| Model / Baseline | MAE (L) | MAPE (%) | 10–90% Coverage (%) |
| :--- | ---: | ---: | ---: |
| **Quantile HGBR (p50)** | **14.20** | **4.96%** | **76.8%** |
| 7-day average litres | 35.48 | 12.75% | — |
| Planned km × fleet avg L/km (1.071) | 70.47 | 24.84% | — |

### 95% Bus-Level Bootstrap Confidence Intervals (`1000` resamples)
- **MAE (L):** `14.20` — 95% CI `[13.71, 14.73]`
- **MAPE (%):** `4.96%` — 95% CI `[4.85%, 5.09%]`
- **10–90% Interval Coverage:** `76.8%` — 95% CI `[75.5%, 78.3%]`

## 3. Anomaly Flags & Per-Bus Forecasts
- **Test bus-days flagged as `fuel_anomaly` (`actual > p90 + 10 L`):** `279`
- **Latest-day buses flagged as `fuel_anomaly`:** `2` / `60`
- **Saved forecast table:** `fuel_forecast.parquet` (`p10_litres`, `p50_litres`, `p90_litres`, `projected_tank_end_l`, `refuel_needed_by_day`, `fuel_anomaly`)
