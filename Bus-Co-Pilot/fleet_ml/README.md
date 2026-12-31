# `fleet_ml` — Bus Engine-Health Pipeline (Module 1)

> **Note:** All telemetry data (`data/bus_daily_readings.csv`) and tyre readings in this pipeline are **synthetic** and for decision-support / research only.

This package runs independently from the repo root using the existing `data/bus_daily_readings.csv`. It does not modify `route_engine/`, `fleet_engine/`, `web/`, `server.py`, `app.py`, or `views/`.

## Run Order

Run from the `Bus-Co-Pilot/` repository root:

```bash
python -m fleet_ml.features
python -m fleet_ml.train
python -m fleet_ml.evaluate
python -m fleet_ml.score
```

### Optional Additional Steps
```bash
python -m fleet_ml.eda          # Exploratory data analysis -> reports/eda_summary.md & reports/figures/
python -m fleet_ml.explain      # Global test permutation importance -> reports/figures/global_importance.png
python -m fleet_ml.add_tyre_data && python -m fleet_ml.tyre_monitor && python -m fleet_ml.tyre_history
```

## Outputs
- `data/features.parquet` — causal feature table (`WARMUP_DAYS=45`, right-censored rows tagged `target_7d=NaN`)
- `models/` — saved `joblib` models (`rf_baseline`, `rf_tuned`, `rf_tuned_fit`, `rf_calibrated`, `brf`, `logreg`, `feature_cols`)
- `outputs/bus_risk_table.parquet` — calibrated 0–100 risk scores, risk bands, `verification_status`, and top-3 SHAP reasons
- `outputs/model_metadata.json` — model version, split boundaries, thresholds, and 95% cluster-bootstrap CIs
- `reports/training_log.md`, `reports/model_report.md`, and `reports/figures/`

## Tests
```bash
pytest tests/test_fleet_ml_*.py -v
```
