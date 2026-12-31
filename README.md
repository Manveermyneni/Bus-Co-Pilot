# Bus Co-Pilot

> **Synthetic data. Decision-support only.**
> **Authentication Note:** The role chooser (`Driver` / `Mechanic` / `Manager` / `Route Planner`) on `/` is a **prototype with no real login**. A production deployment needs proper authentication and role-based access control.

**Bus Co-Pilot** is a single product with two modules served together by one FastAPI server (`server.py` on port `8540`):

- **Fleet Health** — Predicts 7-day breakdown probability (`P(breakdown in next 7 days)`) per bus per day using a calibrated RandomForest (`fleet_engine/`), plus tyre monitoring, incident reporting, backup bus suggestions, job cards, and SHAP explanations (`backend/`, `frontend/`).
- **Routes** — OpenStreetMap route coverage, stop suggestions, and human decision logging (`route_engine/`, `decisions.py`, `data/osm*`, `scripts/make_osm_plan.py`).

## Folder Structure

```text
Bus-Co-Pilot/
  server.py               # Unified FastAPI server (port 8540): serves React at /, old site at /classic
  decisions.py            # Shared append-only SQLite decision log (data/decisions.db)
  run.ps1                 # One-command Windows launcher
  Start website.command   # One-command macOS launcher
  Makefile                # `make run`, `make pipeline`, `make test`, `make build`
  fleet_engine/           # Fleet Health ML pipeline & results loader (results.py, config.py, features.py, ...)
  route_engine/           # Routes module (OpenStreetMap plan, KPIs, suggestions, report)
  backend/                # Fleet Health FastAPI APIRouter mounted by server.py
  frontend/               # React + TypeScript + Vite + Tailwind CSS app
  data/                   # Synthetic telemetry CSV/parquet, OSM route data, decisions.db
  scripts/                # Route data/plan helper scripts
  tests/                  # Combined pytest suite (Routes + Fleet Health)
  web/                    # Legacy Routes web UI (still served at /classic)
  views/, app.py          # Legacy Streamlit views (kept during transition)
```

## Quick Start (One Command)

**Windows (PowerShell):**
```powershell
.\run.ps1
```

**macOS:**
Double-click `Start website.command` or run `./"Start website.command"`.

**Make:**
```bash
make run
```

This creates `.venv` and installs `requirements.txt` if missing, installs/builds `frontend/` if needed, and starts `server.py`:
- New React app: `http://localhost:8540/`
- Classic Routes site: `http://localhost:8540/classic`
- Interactive API docs: `http://localhost:8540/docs`

### Development Mode
Run the backend on port `8540` and the Vite dev server (which proxies `/api` and `/static` to `http://localhost:8540`) on port `5173`:
```powershell
# Terminal 1
.venv\Scripts\python.exe server.py

# Terminal 2
cd frontend
npm.cmd run dev
```

## Fleet Health ML Pipeline
```powershell
.venv\Scripts\python.exe -m fleet_engine.eda
.venv\Scripts\python.exe -m fleet_engine.features
.venv\Scripts\python.exe -m fleet_engine.train
.venv\Scripts\python.exe -m fleet_engine.evaluate
.venv\Scripts\python.exe -m fleet_engine.explain
.venv\Scripts\python.exe -m fleet_engine.score
```

## Shared Decision Log
When `/api/feedback` records a mechanic disposition with an `inspection_outcome` of `fault_confirmed` or `no_fault_found`, it also logs a corresponding `"True alert"` or `"False alarm"` entry in `decisions.py` (`module="bus"`, `item_id="{bus_id}:{day}"`) so both modules stay in step.

## Verification
```powershell
.venv\Scripts\python.exe -m pytest -v
cd frontend
npm.cmd run build
```

> **Limitations:** All telemetry, bus baselines, and breakdown labels are **synthetic**. Real-world depot performance will differ due to unmodeled failure modes, sensor dropouts, maintenance resets, and route/driver effects.
