# Engine-Oil Remaining Life Report

> **Note:** All data in this report are **synthetic**. `OEM_OIL_INTERVAL_KM = 15000 km` is a **PLACEHOLDER** — confirm with the workshop manual before operational use.

## 1. Time-Based Split (by service day)
- **Train services:** `service_day <= 250` (`13,621` bus-day rows)
- **Test services:** `service_day > 250` (`6,836` bus-day rows)
- **Model:** `HistGradientBoostingRegressor(loss="quantile")` at `0.1`, `0.5`, `0.9` (`random_state=42`)
- **Safety rule:** **The OEM cap always wins** — both `recommended_change_day` (median) and `latest_safe_day` (p10) are capped at `oem_cap_day`.

## 2. Test-Set Results vs Fixed OEM Interval Baseline
| Model / Baseline | MAE (km) | MAE (days) | 10–90% Coverage (%) |
| :--- | ---: | ---: | ---: |
| **Quantile HGBR (`p50`, OEM-capped)** | **673.6** | **2.83** | **68.9%** |
| Fixed OEM interval (`15000` km) | 2818.4 | 11.48 | — |

## 3. Outputs
- Saved per-bus forecast: `oil_forecast.parquet` (`60` buses)
