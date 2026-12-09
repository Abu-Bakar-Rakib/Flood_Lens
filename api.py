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
import json
import os
import time
from collections import defaultdict
from typing import Optional

from fastapi import Body, FastAPI, Header, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from db import delete_report, extend_report, get_archived_reports, resolve_report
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


class ResolveRequest(BaseModel):
    by: str = "reporter"


class AdminLoginRequest(BaseModel):
    email: str = ""
    password: str = ""


class DeleteRequest(BaseModel):
    email: str = ""
    password: str = ""


def _check_admin(email: str, password: str) -> bool:
    cfg = {}
    try:
        with open(os.path.join(BASE, "config.json"), encoding="utf-8") as f:
            cfg = json.load(f)
    except Exception:
        cfg = {}
    expected_email = os.environ.get("ADMIN_EMAIL", "").strip() or cfg.get("admin_email", "").strip()
    expected_pwd = os.environ.get("ADMIN_PASSWORD", "").strip() or cfg.get("admin_password", "").strip()
    if not expected_pwd:
        return False
    if expected_email and email.strip().lower() != expected_email.lower():
        return False
    return password == expected_pwd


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


@app.post("/api/report/{report_id}/resolve")
def resolve_report_api(report_id: str, req: Optional[ResolveRequest] = Body(default=None)):
    """Mark a live report as resolved and move it to the archive."""
    by = req.by if req else "reporter"
    updated = resolve_report(report_id, by=by)
    if updated is None:
        return JSONResponse(status_code=404, content={"ok": False, "error": "Report not found."})
    return {"ok": True, "record": updated}


@app.post("/api/report/{report_id}/extend")
def extend_report_api(report_id: str):
    """Extend an active 48h+ report for another 48 hours."""
    updated = extend_report(report_id)
    if updated is None:
        return JSONResponse(status_code=404, content={"ok": False, "error": "Active report not found."})
    return {"ok": True, "record": updated}


@app.delete("/api/report/{report_id}")
def delete_report_api(
    report_id: str,
    x_admin_email: Optional[str] = Header(default=None, alias="X-Admin-Email"),
    x_admin_password: Optional[str] = Header(default=None, alias="X-Admin-Password"),
    req: Optional[DeleteRequest] = Body(default=None),
):
    """Admin-only: mark a fake/wrong report as deleted."""
    email = (x_admin_email or (req.email if req else "") or "").strip()
    pwd = (x_admin_password or (req.password if req else "") or "").strip()
    if not _check_admin(email, pwd):
        return JSONResponse(status_code=401, content={"ok": False, "error": "Unauthorized: invalid admin email or password."})
    updated = delete_report(report_id)
    if updated is None:
        return JSONResponse(status_code=404, content={"ok": False, "error": "Report not found."})
    return {"ok": True, "record": updated}


@app.get("/api/reports/archive")
def archive_reports_api():
    """Return all resolved reports, newest first."""
    return get_archived_reports()


@app.post("/api/admin/login")
def admin_login(req: AdminLoginRequest):
    """Verify admin email and password against env vars / config.json."""
    if not _check_admin(req.email.strip(), req.password.strip()):
        return JSONResponse(status_code=401, content={"ok": False, "error": "Invalid admin email or password."})
    return {"ok": True}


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
