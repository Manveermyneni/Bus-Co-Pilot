# Project Rules

Project: Bus engine-health model (Module 1 only). Predict P(breakdown in next 7 days) per bus per day using RandomForest.

## Rules

- Python 3.11, pandas, numpy, scikit-learn, imbalanced-learn, shap, pyarrow, fastapi, uvicorn, joblib, pytest.
- Structure: `data/`, `src/` (`config.py`, `features.py`, `split.py`, `train.py`, `evaluate.py`, `explain.py`, `score.py`), `backend/` (FastAPI + uvicorn + SQLite), `frontend/` (React + TypeScript + Vite + Tailwind CSS), `models/`, `outputs/`, `reports/`, `tests/`.
- Dashboard stack override: NO Streamlit. Backend = FastAPI + uvicorn in `backend/` (reads parquet/json outputs, SQLite for mechanic feedback). Frontend = React + TypeScript + Vite + Tailwind CSS in `frontend/` (React Router, TanStack Query, Recharts, lucide-react). Frontend talks to backend only via REST JSON. Never hardcode data in the UI. Show the banner `"Synthetic data. Decision-support only."` on every page.
- All settings (`horizon=7`, `purge_gap=7`, seeds, paths, thresholds) live in `src/config.py`.
- NEVER use random train/test splits. Always chronological with a purge gap, plus `GroupKFold` by `bus_id` as a robustness check.
- Every feature must use only data up to and including day `t` (no future leakage). Write a unit test that proves this.
- Never report accuracy as a headline metric. Use PR-AUC, event-level recall, lead time, alerts/day.
- Set `random_state` everywhere. Save every figure to `reports/figures/`.
- Note in all reports that the data is synthetic.
- Add docstrings and keep functions small. Run `pytest` and fix failures before finishing any task.
