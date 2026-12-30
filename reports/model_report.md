# Model Evaluation Report (Module 1)

> **Note:** All results in this report are evaluated on **synthetic** bus telemetry data (`data/bus_daily_readings.csv` / `data/features.parquet`).

## 1. Test-Set Model & Baseline Comparison
Thresholds for ML models were selected on the uncensored validation slice (days 211–250, containing **20** breakdown events — calibration is approximate due to this small event count) to target ~`3.0` alerts/day. Event-level recall counts only the **36** test events whose full 7-day pre-window lies inside scored test rows. Fixed-schedule round-robin baseline inspects `K=2` buses/day.

| Model / Baseline | Thresh | PR-AUC | ROC-AUC | Precision | Recall | Event Recall | Med. Lead (d) | Alerts/day | P@Top-5/day |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| RF (calibrated) | 0.583 | 0.8667 | 0.9664 | 0.917 | 0.739 | 0.972 (35/36) | 6.0 | 2.04 | 0.446 |
| RF (tuned) | 0.763 | 0.8783 | 0.9686 | 0.993 | 0.565 | 0.972 (35/36) | 4.0 | 1.44 | 0.452 |
| BalancedRandomForest | 0.827 | 0.8593 | 0.9720 | 0.945 | 0.684 | 0.972 (35/36) | 5.0 | 1.83 | 0.442 |
| LogisticRegression (scaled) | 0.935 | 0.7567 | 0.9099 | 0.847 | 0.632 | 1.000 (36/36) | 5.0 | 1.89 | 0.398 |
| Threshold rule (coolant>95 or oil<320) | rule/sched | 0.2202 | 0.5948 | 0.980 | 0.190 | 0.417 (15/36) | 4.0 | 0.49 | 0.122 |
| Fixed-schedule (round-robin K=2/day) | rule/sched | 0.0421 | 0.4929 | 0.025 | 0.020 | 0.167 (6/36) | 3.0 | 1.99 | 0.034 |

### 95% Cluster-Bootstrap Confidence Intervals (`1000` bus resamples)
- **RF (calibrated) PR-AUC:** `0.8667` — 95% CI `[0.8332, 0.8967]`
- **RF (calibrated) Event Recall (35/36 events):** `0.972` — 95% CI `[0.9130, 1.0000]`
- **RF (calibrated) P@Top-5/day:** `0.446` — 95% CI `[0.3019, 0.5280]`
- **No-`fault_codes` ablation PR-AUC:** `0.8568` — 95% CI `[0.8104, 0.8997]`
- **No-`fault_codes` ablation Event Recall (33/36 events):** `0.917` — 95% CI `[0.8286, 1.0000]`
- **No-`fault_codes` ablation P@Top-5/day:** `0.438` — 95% CI `[0.2900, 0.5181]`

## 2. GroupKFold-by-Bus Robustness Check
Cross-validation PR-AUC (`average_precision`) from `reports/training_log.md` (5-fold `GroupKFold` grouped by `bus_id`, right-censored rows excluded):

| Model | Purged TS CV Mean | Purged TS CV Std | GroupKFold Mean | GroupKFold Std |
| :--- | ---: | ---: | ---: | ---: |
| RandomForest (baseline) | 0.8128 | 0.0695 | 0.8478 | 0.0292 |
| RandomForest (tuned) | 0.8273 | 0.0734 | 0.8624 | 0.0264 |
| BalancedRandomForest | 0.7957 | 0.0826 | 0.8442 | 0.0269 |
| LogisticRegression (scaled) | 0.7155 | 0.0892 | 0.7926 | 0.0198 |

## 3. Feature Ablation Study (Test Set, Tuned RF Params)
| Feature Set | # Features | PR-AUC | ROC-AUC | Event Recall | Med. Lead (d) | Alerts/day | P@Top-5/day |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Full feature set | 75 | 0.8811 | 0.9716 | 0.972 (35/36) | 4.0 | 1.34 | 0.450 |
| Without fault_codes features | 61 | 0.8568 | 0.9473 | 0.917 (33/36) | 5.0 | 1.50 | 0.438 |
| Without rpm & intake_air_temp | 73 | 0.8742 | 0.9708 | 0.972 (35/36) | 4.0 | 1.38 | 0.454 |
| Without baseline-deviation features | 63 | 0.8719 | 0.9697 | 0.917 (33/36) | 4.0 | 1.11 | 0.442 |

## 4. Clean Baseline Fallback Counts
- **Clean masked baselines (>=15 valid days):** `19,686`
- **Carried forward (last valid baseline):** `418`
- **Unmasked fallback (no prior valid baseline):** `1,796`

## 5. Figures
- **Precision-Recall Curve:** `reports/figures/pr_curve.png`
- **Calibration Curve:** `reports/figures/calibration_curve.png`
- **Confusion Matrix (`RF (calibrated)`):** `reports/figures/confusion_matrix.png`
- **Lead-Time Histogram (`RF (calibrated)`):** `reports/figures/lead_time_histogram.png`

## 6. Plain-Language Conclusions
- The calibrated RandomForest catches **35 of 36** eligible upcoming breakdown events (**97.2%** event-level recall) with a median warning lead time of **6.0 days** while generating **2.04 alerts/day**.
- **SHAP Note:** Local top-3 plain-English reasons are computed via `shap.TreeExplainer` on the **uncalibrated** underlying RandomForest inside `CalibratedClassifierCV`.
- Both tree-based models and logistic regression substantially outperform the static threshold rule (`coolant_temp_c > 95` or `oil_pressure_kpa < 320`) and the round-robin fixed-schedule baseline.

## 7. Limitations
- **Synthetic data:** All sensor streams, bus baselines, and breakdown labels are synthetically generated rather than collected from live depot CAN-bus telemetry.
- **Approximate calibration:** The chronological validation slice (`211–250`) contains only ~20 breakdown events, so sigmoid calibration is approximate.
- **Planted degradation rules:** Real-world performance will likely be lower due to unmodeled failure modes, sensor dropouts, maintenance interventions, and operator variance.
- **Fixed 7-day horizon:** Right-censored trailing days (`358–364`) have unknown future outcomes (`target_7d = NaN`) and are tagged `verification_status='pending_horizon'` in scored outputs.
