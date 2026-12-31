"""Bus Co-Pilot website and API. Run: python server.py, then open http://localhost:8540"""
import math
from functools import lru_cache
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import decisions
from backend.main import router as fleet_health_router
from fleet_engine.config import FIGURES_DIR
from fleet_engine.results import load_metrics, load_predictions, load_readings
from route_engine.osm_plan import load as load_plan
from route_engine.report import osm_report

WEB = Path(__file__).resolve().parent / "web"
FRONTEND_DIST = Path(__file__).resolve().parent / "frontend" / "dist"
OSM_LOG = "osm_route"  # kept apart from decisions on the old sample routes ("route")
app = FastAPI(title="Bus Co-Pilot API")
plan = lru_cache(load_plan)
readings = lru_cache(load_readings)

app.include_router(fleet_health_router)
FIGURES_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/static/figures", StaticFiles(directory=str(FIGURES_DIR)), name="figures")


def records(df):
    """Rows as plain dicts, with NaN as null so the JSON is valid."""
    return [{k: None if isinstance(v, float) and math.isnan(v) else v for k, v in row.items()}
            for row in df.to_dict("records")]


def public(done):
    """A saved decision as the page needs it; 'Reopened' means no decision."""
    if not done or done["decision"] == "Reopened":
        return None
    return {k: done[k] for k in ("decision", "note", "made_at")}


@app.middleware("http")
async def always_fresh(request, call_next):
    """Browsers must check for new files, so an update never mixes with old ones."""
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-cache"
    return response


@app.get("/api/routes")
def get_routes():
    """Everything the Routes page draws, except the suggestions. All of it is from OpenStreetMap."""
    return {k: v for k, v in plan().items() if k != "suggestions"}


@app.get("/api/suggestions")
def get_suggestions():
    log = decisions.latest(OSM_LOG)
    return [{**s, "decision": public(log.get(s["id"]))} for s in plan()["suggestions"]]


@app.get("/api/fleet")
def get_fleet():
    try:
        scores = load_predictions()
    except (FileNotFoundError, ValueError) as e:
        raise HTTPException(503, f"The model results could not be loaded. {e}")
    days = {int(d): records(g.drop(columns="day")) for d, g in scores.groupby("day")}
    return {"metrics": load_metrics(), "days": days,
            "findings": {k: public(v) for k, v in decisions.latest("bus").items()}}


@app.get("/api/bus/{bus_id}/readings")
def get_readings(bus_id: str, day: int, window: int = Query(60, ge=7, le=365)):
    df = readings()
    df = df[(df.bus_id == bus_id) & df.day.between(day - window + 1, day)]
    if df.empty:
        raise HTTPException(404, "No readings for this bus and day")
    return records(df.drop(columns="bus_id"))


class RouteDecision(BaseModel):
    id: str
    decision: Literal["Accepted", "Accepted with edits", "Rejected", "Reopened"]
    note: str = Field("", max_length=1000)


@app.post("/api/decisions/route")
def decide_route(body: RouteDecision):
    # The numbers saved come from the plan file, never from the browser.
    found = next((s for s in plan()["suggestions"] if s["id"] == body.id), None)
    if not found:
        raise HTTPException(404, "This suggestion is no longer in the plan")
    note = body.note.strip()
    if body.decision in ("Accepted with edits", "Rejected") and not note:
        raise HTTPException(422, "Write a short note first.")
    decisions.save(OSM_LOG, body.id, body.decision, note, {k: v for k, v in found.items() if k != "path"})
    return public(decisions.latest(OSM_LOG)[body.id])


class BusFinding(BaseModel):
    bus_id: str
    day: int
    decision: Literal["True alert", "False alarm"]


@app.post("/api/decisions/bus")
def decide_bus(body: BusFinding):
    scores = load_predictions()
    row = scores[(scores.bus_id == body.bus_id) & (scores.day == body.day)]
    if row.empty:
        raise HTTPException(404, "No score for this bus and day")
    item = f"{body.bus_id}:{body.day}"
    decisions.save("bus", item, body.decision, "", {
        "bus_id": body.bus_id, "day": body.day, "risk_score": float(row.risk_score.iloc[0]),
        "model_name": load_metrics().get("model_name", "")})
    return public(decisions.latest("bus")[item])


@app.get("/api/report", response_class=PlainTextResponse)
def get_report():
    accepted = [d for d in decisions.latest(OSM_LOG).values() if d["decision"].startswith("Accepted")]
    return PlainTextResponse(osm_report(accepted), media_type="text/markdown; charset=utf-8", headers={
        "Content-Disposition": 'attachment; filename="accepted_route_changes.md"'})


@app.get("/classic")
def classic_home():
    classic_index = WEB / "index.html"
    if not classic_index.exists():
        raise HTTPException(
            503,
            "Legacy web/ folder is missing. Copy web/ from your friend's clone to enable /classic.",
        )
    return FileResponse(classic_index)


if WEB.exists():
    app.mount("/classic", StaticFiles(directory=WEB, html=True), name="classic")


@app.get("/")
def home():
    dist_index = FRONTEND_DIST / "index.html"
    if not dist_index.exists():
        raise HTTPException(503, "Frontend build missing. Run `npm run build` in frontend/.")
    return FileResponse(dist_index)


if (FRONTEND_DIST / "assets").exists():
    app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="assets")


@app.get("/{full_path:path}")
def spa_fallback(full_path: str):
    if full_path.startswith(("api/", "static/", "classic", "docs", "openapi.json", "redoc")):
        raise HTTPException(404, "Not found")
    dist_index = FRONTEND_DIST / "index.html"
    if dist_index.exists():
        candidate = FRONTEND_DIST / full_path
        if full_path and candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(dist_index)
    raise HTTPException(404, "Not found")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8540)
