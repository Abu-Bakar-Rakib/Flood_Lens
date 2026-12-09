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

from fastapi import FastAPI
from fastapi.responses import FileResponse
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
    text: str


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
def report(req: ReportRequest):
    """Add a live flood report by pasting a post. No restart needed."""
    record = add_live_post(req.text.strip())
    if record is None:
        return {"ok": False,
                "error": "Could not find a district and a need (boat / food / medicine / shelter / water) in that text. "
                         "Add the area first with Add area if it is a new district, then paste the post again."}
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
    uvicorn.run(app, host="127.0.0.1", port=8000)
