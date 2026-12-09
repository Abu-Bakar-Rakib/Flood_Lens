"""FloodLens localhost server - FastAPI, no Gradio.
Serves the plain HTML/JS Leaflet dashboard from frontend/ and the RAG API.
Dynamic: /api/live fetches current weather/rainfall per district from
Open-Meteo (free, no key, cached 10 min), and /api/report adds a live
post to the map with no restart.
Run:
    python -m venv .venv
    .venv\\Scripts\\activate   (Windows)  or  source .venv/bin/activate
    pip install -r requirements.txt
    python api.py
Then open http://localhost:8000 in your browser.
"""
import os
import time
from collections import defaultdict

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from live_data import add_area, get_all_areas, get_live_status
from rag_core import add_live_post, answer, map_data
from satellite import load_sample_facts

BASE = os.path.dirname(os.path.abspath(__file__))
app = FastAPI(title="FloodLens")


class AskRequest(BaseModel):
    question: str


class ReportRequest(BaseModel):
    district: str = ""
    upazila: str = ""
    need: str = ""
    urgency: str = "medium"
    description: str = ""
    phone_private: str = ""
    text: str = ""


VALID_NEEDS = {"boat", "food", "medicine", "shelter", "water"}
VALID_URGENCIES = {"critical", "high", "medium"}
_RATE_LIMIT = defaultdict(list)  # ip -> list of epoch timestamps
MAX_REPORTS_PER_HOUR = 5


class AreaRequest(BaseModel):
    name: str


@app.get("/api/areas")
def areas():
    """Every watched area, defaults + any area added at runtime."""
    return [{"name": n, "lat": lat, "lon": lon} for n, (lat, lon) in get_all_areas().items()]


@app.post("/api/areas")
def add_area_api(req: AreaRequest):
    """Add any area by name, e.g. Kurigram, Rangpur, Gaibandha, Jamalpur.
    Works for any district in Bangladesh, or anywhere in the world."""
    added = add_area(req.name.strip())
    if added is None:
        return {"ok": False, "error": f"Could not find a place called '{req.name}'. Try the district name, e.g. Kurigram."}
    return {"ok": True, "area": added, "areas": areas()}


@app.get("/health")
def health():
    return {"status": "ok", "service": "floodlens"}


@app.get("/api/map-data")
def map_data_api():
    return map_data()


@app.get("/api/flood-facts")
def flood_facts():
    return load_sample_facts()


@app.get("/api/live")
def live(force: bool = False):
    """Current state per district: live temp, rain now, rain 24h/72h, flood risk."""
    return get_live_status(force=force)


@app.post("/api/refresh")
def refresh():
    return get_live_status(force=True)


@app.post("/api/report")
def report(req: ReportRequest, request: Request):
    """Add a live flood report from the public form (or text) to SQLite. No restart needed."""
    ip = (request.headers.get("x-forwarded-for") or "").split(",")[0].strip()
    if not ip and request.client:
        ip = request.client.host
    now = time.time()
    recent = [t for t in _RATE_LIMIT[ip] if now - t < 3600]
    _RATE_LIMIT[ip] = recent
    if len(recent) >= MAX_REPORTS_PER_HOUR:
        return JSONResponse(
            status_code=429,
            content={"ok": False, "error": "Rate limit reached (max 5 reports per hour per IP). Please try again later."},
        )

    desc = (req.description or req.text).strip()
    if len(desc) < 10:
        return JSONResponse(
            status_code=400,
            content={"ok": False, "error": "Please enter a description of at least 10 characters."},
        )

    need = req.need.strip().lower()
    if req.district.strip() and need and need not in VALID_NEEDS:
        return JSONResponse(
            status_code=400,
            content={"ok": False, "error": "Invalid need. Choose boat, food, medicine, shelter, or water."},
        )

    urgency = req.urgency.strip().lower() if req.urgency else "medium"
    if urgency not in VALID_URGENCIES:
        urgency = "medium"

    record = add_live_post(
        district=req.district.strip(),
        upazila=req.upazila.strip(),
        need=need,
        urgency=urgency,
        description=desc,
        phone_private=req.phone_private.strip(),
        text=req.text.strip(),
    )
    if record is None:
        return JSONResponse(
            status_code=400,
            content={
                "ok": False,
                "error": "Could not find that district or need. Please select a district and need (Boat/Food/Medicine/Shelter/Water).",
            },
        )
    _RATE_LIMIT[ip].append(now)
    return {"ok": True, "record": record, "total_live_posts": len(map_data())}


@app.post("/api/ask")
def ask(req: AskRequest):
    return answer(req.question.strip())


@app.get("/")
def index():
    return FileResponse(os.path.join(BASE, "frontend", "index.html"))


app.mount("/static", StaticFiles(directory=os.path.join(BASE, "frontend")), name="static")

if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("PORT", 8000))
    uvicorn.run(app, host="0.0.0.0", port=port)
