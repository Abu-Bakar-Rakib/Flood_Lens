"""FloodLens localhost/public server - FastAPI, no Gradio.
Serves the public Leaflet dashboard at / and the separate Admin Panel at /admin.
"""
import csv
import io
import json
import os
import time
from collections import defaultdict
from typing import List, Optional

from fastapi import Body, Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from db import (
    block_reporter,
    delete_area,
    delete_report,
    edit_report,
    extend_report,
    get_admin_reports,
    get_admin_stats,
    get_announcement,
    get_archived_reports,
    get_audit_log,
    get_blocked_and_reporters,
    get_reports_for_export,
    is_blocked,
    merge_reports,
    resolve_report,
    set_announcement,
    unblock_reporter,
    validate_report,
)
from live_data import add_area, get_all_areas, get_live_status
from rag_core import add_live_post, answer, map_data
from satellite import load_sample_facts
from social_extract import _all_districts

BASE = os.path.dirname(os.path.abspath(__file__))
app = FastAPI(title="FloodLens")

VALID_NEEDS = {"boat", "food", "medicine", "shelter", "water"}
VALID_URGENCIES = {"critical", "high", "medium"}
_RATE_LIMIT = defaultdict(list)
MAX_REPORTS_PER_HOUR = 5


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


class AreaRequest(BaseModel):
    name: str


class ResolveRequest(BaseModel):
    by: str = "reporter"


class AdminLoginRequest(BaseModel):
    password: str = ""


class ValidateRequest(BaseModel):
    status: str
    reason: str = ""
    note: str = ""


class EditReportRequest(BaseModel):
    district: str
    upazila: str = ""
    need: str
    urgency: str


class MergeRequest(BaseModel):
    keep_id: str
    merge_ids: List[str]


class BulkRequest(BaseModel):
    ids: List[str]
    action: str
    reason: str = ""


class AnnouncementRequest(BaseModel):
    title: str = ""
    message: str = ""
    until: str = ""
    active: bool = False


class BlockRequest(BaseModel):
    phone_or_ip: str


def _expected_admin_password() -> str:
    env_pwd = os.environ.get("ADMIN_PASSWORD", "").strip()
    if env_pwd:
        return env_pwd
    try:
        with open(os.path.join(BASE, "config.json"), encoding="utf-8") as f:
            return json.load(f).get("admin_password", "").strip()
    except Exception:
        return ""


def require_admin(x_admin_password: Optional[str] = Header(default=None, alias="X-Admin-Password")):
    expected = _expected_admin_password()
    if not expected or not x_admin_password or x_admin_password.strip() != expected:
        raise HTTPException(status_code=401, detail="Unauthorized: invalid admin password.")
    return True


# --- Public API ---

@app.get("/health")
def health():
    return {"status": "ok", "service": "floodlens"}


@app.get("/api/areas")
def areas():
    return [{"name": n, "lat": lat, "lon": lon} for n, (lat, lon) in get_all_areas().items()]


@app.post("/api/areas")
def add_area_api(req: AreaRequest):
    added = add_area(req.name.strip())
    if added is None:
        return {"ok": False, "error": f"Could not find a place called '{req.name}'. Try the district name, e.g. Kurigram."}
    return {"ok": True, "area": added, "areas": areas()}


@app.get("/api/map-data")
def map_data_api():
    return map_data()


@app.get("/api/flood-facts")
def flood_facts():
    return load_sample_facts()


@app.get("/api/live")
def live(force: bool = False):
    return get_live_status(force=force)


@app.post("/api/refresh")
def refresh():
    return get_live_status(force=True)


@app.get("/api/announcement")
def public_announcement():
    return get_announcement(include_inactive=False)


@app.post("/api/report")
def report(req: ReportRequest, request: Request):
    ip = (request.headers.get("x-forwarded-for") or "").split(",")[0].strip()
    if not ip and request.client:
        ip = request.client.host

    if is_blocked(req.phone_private.strip(), ip):
        return JSONResponse(status_code=403, content={"ok": False, "error": "You are blocked from submitting reports."})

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
        return JSONResponse(status_code=400, content={"ok": False, "error": "Please enter a description of at least 10 characters."})

    need = req.need.strip().lower()
    if req.district.strip() and need and need not in VALID_NEEDS:
        return JSONResponse(status_code=400, content={"ok": False, "error": "Invalid need. Choose boat, food, medicine, shelter, or water."})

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
        reporter_ip=ip,
        source="public_form",
    )
    if record is None:
        return JSONResponse(
            status_code=400,
            content={"ok": False, "error": "Could not find that district or need. Please select a district and need."},
        )
    _RATE_LIMIT[ip].append(now)
    return {"ok": True, "record": record, "total_live_posts": len(map_data())}


@app.post("/api/report/{report_id}/resolve")
def resolve_report_api(report_id: str, req: Optional[ResolveRequest] = Body(default=None)):
    by = req.by if req else "reporter"
    updated = resolve_report(report_id, by=by)
    if updated is None:
        return JSONResponse(status_code=404, content={"ok": False, "error": "Report not found."})
    return {"ok": True, "record": updated}


@app.post("/api/report/{report_id}/extend")
def extend_report_api(report_id: str):
    updated = extend_report(report_id)
    if updated is None:
        return JSONResponse(status_code=404, content={"ok": False, "error": "Active report not found."})
    return {"ok": True, "record": updated}


@app.get("/api/reports/archive")
def archive_reports_api():
    return get_archived_reports()


@app.post("/api/ask")
def ask(req: AskRequest):
    return answer(req.question.strip())


# --- Admin API (all protected by X-Admin-Password) ---

@app.post("/api/admin/login")
def admin_login(
    req: Optional[AdminLoginRequest] = Body(default=None),
    x_admin_password: Optional[str] = Header(default=None, alias="X-Admin-Password"),
):
    pwd = (x_admin_password or (req.password if req else "") or "").strip()
    expected = _expected_admin_password()
    if not expected or pwd != expected:
        return JSONResponse(status_code=401, content={"ok": False, "error": "Invalid admin password."})
    return {"ok": True}


@app.get("/api/admin/stats")
def admin_stats(_: bool = Depends(require_admin)):
    return get_admin_stats()


@app.get("/api/admin/reports")
def admin_reports(status: str = "", district: str = "", need: str = "", q: str = "", _: bool = Depends(require_admin)):
    return get_admin_reports(status=status, district=district, need=need, q=q)


@app.post("/api/admin/reports/{report_id}/validate")
def admin_validate_report(report_id: str, req: ValidateRequest, _: bool = Depends(require_admin)):
    updated = validate_report(report_id, req.status, reason=req.reason, note=req.note)
    if updated is None:
        return JSONResponse(status_code=404, content={"ok": False, "error": "Report not found."})
    return {"ok": True, "record": updated}


@app.post("/api/admin/reports/{report_id}/resolve")
def admin_resolve_report(report_id: str, _: bool = Depends(require_admin)):
    updated = resolve_report(report_id, by="admin")
    if updated is None:
        return JSONResponse(status_code=404, content={"ok": False, "error": "Report not found."})
    return {"ok": True, "record": updated}


@app.post("/api/admin/reports/{report_id}/edit")
def admin_edit_report(report_id: str, req: EditReportRequest, _: bool = Depends(require_admin)):
    dist = req.district.strip()
    need = req.need.strip().lower()
    urg = req.urgency.strip().lower()
    if need not in VALID_NEEDS or urg not in VALID_URGENCIES or not dist:
        return JSONResponse(status_code=400, content={"ok": False, "error": "Invalid district, need, or urgency."})
    all_dists = _all_districts()
    lat, lon = None, None
    if dist.lower() in all_dists:
        lat, lon = all_dists[dist.lower()]
    else:
        added = add_area(dist)
        if added:
            lat, lon = added["lat"], added["lon"]
            dist = added["name"]
    updated = edit_report(report_id, dist.title(), req.upazila.strip(), need, urg, lat=lat, lon=lon)
    if updated is None:
        return JSONResponse(status_code=404, content={"ok": False, "error": "Report not found."})
    return {"ok": True, "record": updated}


@app.post("/api/admin/reports/bulk")
def admin_bulk_reports(req: BulkRequest, _: bool = Depends(require_admin)):
    count = 0
    for rid in req.ids:
        if req.action == "valid":
            if validate_report(rid, "valid"):
                count += 1
        elif req.action == "invalid":
            if validate_report(rid, "invalid", reason=req.reason or "Other"):
                count += 1
        elif req.action == "resolve":
            if resolve_report(rid, by="admin"):
                count += 1
    return {"ok": True, "updated": count}


@app.post("/api/admin/reports/merge")
def admin_merge_reports(req: MergeRequest, _: bool = Depends(require_admin)):
    updated = merge_reports(req.keep_id, req.merge_ids)
    if updated is None:
        return JSONResponse(status_code=400, content={"ok": False, "error": "Could not merge reports."})
    return {"ok": True, "record": updated}


@app.delete("/api/admin/reports/{report_id}")
def admin_delete_report(report_id: str, _: bool = Depends(require_admin)):
    updated = delete_report(report_id)
    if updated is None:
        return JSONResponse(status_code=404, content={"ok": False, "error": "Report not found."})
    return {"ok": True, "record": updated}


@app.get("/api/admin/areas")
def admin_areas(_: bool = Depends(require_admin)):
    live = {d["district"].lower(): d.get("flood_risk", "unknown") for d in get_live_status().get("districts", [])}
    reports = get_admin_reports()
    out = []
    for name, (lat, lon) in get_all_areas().items():
        active_cnt = sum(1 for r in reports if r["district"].lower() == name.lower() and r["status"] in ("Pending", "Valid"))
        out.append({
            "name": name,
            "lat": lat,
            "lon": lon,
            "flood_risk": live.get(name.lower(), "unknown"),
            "active_reports": active_cnt,
        })
    return out


@app.post("/api/admin/areas")
def admin_add_area(req: AreaRequest, _: bool = Depends(require_admin)):
    added = add_area(req.name.strip())
    if added is None:
        return JSONResponse(status_code=400, content={"ok": False, "error": f"Could not find '{req.name}'."})
    return {"ok": True, "area": added}


@app.delete("/api/admin/areas/{name}")
def admin_delete_area(name: str, _: bool = Depends(require_admin)):
    ok, err = delete_area(name)
    if not ok:
        return JSONResponse(status_code=400, content={"ok": False, "error": err})
    return {"ok": True}


@app.get("/api/admin/announcement")
def admin_get_announcement(_: bool = Depends(require_admin)):
    return get_announcement(include_inactive=True)


@app.post("/api/admin/announcement")
def admin_save_announcement(req: AnnouncementRequest, _: bool = Depends(require_admin)):
    return {"ok": True, "announcement": set_announcement(req.title, req.message, req.until, req.active)}


@app.get("/api/admin/blocked")
def admin_blocked(_: bool = Depends(require_admin)):
    return get_blocked_and_reporters()


@app.post("/api/admin/block")
def admin_block(req: BlockRequest, _: bool = Depends(require_admin)):
    ok = block_reporter(req.phone_or_ip)
    return {"ok": ok}


@app.post("/api/admin/unblock")
def admin_unblock(req: BlockRequest, _: bool = Depends(require_admin)):
    ok = unblock_reporter(req.phone_or_ip)
    return {"ok": ok}


@app.get("/api/admin/export")
def admin_export(date: str = "", _: bool = Depends(require_admin)):
    rows = get_reports_for_export(date)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["district", "upazila", "need", "urgency", "status", "description", "time", "resolved_time"])
    for r in rows:
        writer.writerow([r["district"], r["upazila"], r["need"], r["urgency"], r["status"], r["description"], r["created_at"], r["resolved_at"]])
    filename = f"floodlens-reports-{date or 'all'}.csv"
    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/api/admin/audit-log")
def admin_audit_log(_: bool = Depends(require_admin)):
    return get_audit_log(limit=20)


# --- Pages & Static ---

@app.get("/")
def index():
    return FileResponse(os.path.join(BASE, "frontend", "index.html"))


@app.get("/admin")
def admin_page():
    return FileResponse(os.path.join(BASE, "frontend", "admin.html"))


app.mount("/static", StaticFiles(directory=os.path.join(BASE, "frontend")), name="static")

if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("PORT", 8000))
    uvicorn.run(app, host="0.0.0.0", port=port)
