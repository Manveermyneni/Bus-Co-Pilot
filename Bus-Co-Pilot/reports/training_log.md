# Training Log (Module 1)

> **Note:** All models in this report were trained on **synthetic** bus telemetry data (`data/features.parquet`).

## 1. Chronological Split & Purge Gap
- **Warm-up Dropped:** first `45` days per bus (all modeled rows have full 31-day baseline window `t-45..t-15`)
- **Right-censored Rows (`target_7d = NaN`):** excluded from training, calibration, threshold selection, GroupKFold, and test metrics
- **Features Used:** 75 columns
- **Train Set:** 12,277 rows (days 45–250)
- **Purge Gap (Train→Test):** 7 days (configured `PURGE_GAP=7`)
- **Test Set:** 5,962 rows (days 258–357)
- **Train-Fit Slice (pre-calibration):** 9,479 rows (days 45–203)
- **Validation Slice (calibration/threshold):** 2,380 rows (days 211–250, purge gap=7 days)

## 2. Cross-Validation Comparison (PR-AUC / `average_precision`)
Purged Time-Series CV: `4` expanding-window folds, `purge_gap=7` days. Robustness check: `5`-fold `GroupKFold` by `bus_id` (right-censored rows excluded).

| Model | Purged TS CV Mean | Purged TS CV Std | GroupKFold Mean | GroupKFold Std |
| :--- | ---: | ---: | ---: | ---: |
| RandomForest (baseline) | 0.8128 | 0.0695 | 0.8478 | 0.0292 |
| RandomForest (tuned) | 0.8273 | 0.0734 | 0.8624 | 0.0264 |
| BalancedRandomForest | 0.7957 | 0.0826 | 0.8442 | 0.0269 |
| LogisticRegression (scaled) | 0.7155 | 0.0892 | 0.7926 | 0.0198 |

## 3. Tuned RandomForest Hyperparameters
- **Best Purged TS CV PR-AUC (`RandomizedSearchCV`, n_iter=12):** `0.8283`
- **Best Params:**
  - `max_depth`: `25`
  - `max_features`: `log2`
  - `min_samples_leaf`: `5`

## 4. Calibration on Validation Slice (`method=sigmoid`, `FrozenEstimator (sklearn 1.10.0)`)
> **Note:** The validation slice contains only ~20 breakdown events, so probability calibration is approximate.
- **Validation Positive Rows:** 150 (6.303%)
- **PR-AUC (uncalibrated RF on val):** 0.8763
- **PR-AUC (sigmoid-calibrated RF on val):** 0.8763
- **Brier Score (uncalibrated RF on val):** 0.01986
- **Brier Score (sigmoid-calibrated RF on val):** 0.01702

## 5. Saved Model Artifacts
- `rf_baseline`: `C:\Users\HP\OneDrive\Documents\Public Bus Fleet Health co-pilot\Bus-Co-Pilot\models\rf_baseline.joblib`
- `rf_tuned`: `C:\Users\HP\OneDrive\Documents\Public Bus Fleet Health co-pilot\Bus-Co-Pilot\models\rf_tuned.joblib`
- `rf_tuned_fit`: `C:\Users\HP\OneDrive\Documents\Public Bus Fleet Health co-pilot\Bus-Co-Pilot\models\rf_tuned_fit.joblib`
- `rf_calibrated`: `C:\Users\HP\OneDrive\Documents\Public Bus Fleet Health co-pilot\Bus-Co-Pilot\models\rf_calibrated.joblib`
- `brf`: `C:\Users\HP\OneDrive\Documents\Public Bus Fleet Health co-pilot\Bus-Co-Pilot\models\brf.joblib`
- `logreg`: `C:\Users\HP\OneDrive\Documents\Public Bus Fleet Health co-pilot\Bus-Co-Pilot\models\logreg.joblib`
- `feature_cols`: `C:\Users\HP\OneDrive\Documents\Public Bus Fleet Health co-pilot\Bus-Co-Pilot\models\feature_cols.joblib`
