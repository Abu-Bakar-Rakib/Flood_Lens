"""SQLite shared database for FloodLens (built-in sqlite3, zero extra dependencies).
Stores live reports, custom watched areas, blocked reporters, and announcements in floodlens.db.
Audit log is appended to data/admin_log.json.
"""
import datetime
import json
import os
import sqlite3
import uuid
from collections import Counter

BASE = os.path.dirname(os.path.abspath(__file__))
DB_FILE = os.path.join(BASE, "floodlens.db")
AREAS_JSON = os.path.join(BASE, "data", "areas.json")
LIVE_POSTS_JSON = os.path.join(BASE, "data", "live_posts.json")
ADMIN_LOG_FILE = os.path.join(BASE, "data", "admin_log.json")


def get_conn():
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    return conn


def _parse_dt(ts):
    if not ts:
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M"):
        try:
            return datetime.datetime.strptime(ts, fmt)
        except ValueError:
            continue
    return None


def _now_str():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def append_audit_log(action, report_id="", reason="", admin="admin"):
    """Append an admin action to data/admin_log.json."""
    entry = {
        "time": _now_str(),
        "admin": admin,
        "report_id": report_id,
        "action": action,
        "reason": reason,
    }
    logs = []
    if os.path.exists(ADMIN_LOG_FILE):
        try:
            with open(ADMIN_LOG_FILE, encoding="utf-8") as f:
                logs = json.load(f)
        except Exception:
            logs = []
    logs.append(entry)
    with open(ADMIN_LOG_FILE, "w", encoding="utf-8") as f:
        json.dump(logs[-200:], f, ensure_ascii=False, indent=2)
    return entry


def get_audit_log(limit=20):
    if not os.path.exists(ADMIN_LOG_FILE):
        return []
    try:
        with open(ADMIN_LOG_FILE, encoding="utf-8") as f:
            logs = json.load(f)
        return list(reversed(logs[-limit:]))
    except Exception:
        return []


def _duplicate_ids(conn):
    """Return set of report IDs that share (district, need) within 24h with >=1 other Pending/Valid report."""
    rows = conn.execute(
        "SELECT id, district, need, created_at FROM reports WHERE status IN ('Pending', 'Valid')"
    ).fetchall()
    groups = {}
    for r in rows:
        key = (r["district"].strip().lower(), r["need"].strip().lower())
        groups.setdefault(key, []).append(r)
    dups = set()
    for items in groups.values():
        if len(items) < 2:
            continue
        for i, a in enumerate(items):
            dt_a = _parse_dt(a["created_at"])
            for j, b in enumerate(items):
                if i == j:
                    continue
                dt_b = _parse_dt(b["created_at"])
                if dt_a is None or dt_b is None or abs((dt_a - dt_b).total_seconds()) <= 86400:
                    dups.add(a["id"])
                    break
    return dups


def _row_to_dict(r, include_private=False, dup_ids=None):
    ref_ts = r["last_confirmed_at"] or r["created_at"]
    dt = _parse_dt(ref_ts)
    age_hours = ((datetime.datetime.now() - dt).total_seconds() / 3600.0) if dt else 0.0
    out = {
        "id": r["id"],
        "district": r["district"],
        "upazila": r["upazila"],
        "need": r["need"],
        "urgency": r["urgency"],
        "description": r["description"],
        "text": r["description"],
        "status": r["status"],
        "verify_status": r["verify_status"] or ("Confirmed" if r["status"] == "Valid" else "Unconfirmed"),
        "invalid_reason": r["invalid_reason"] or "",
        "invalid_note": r["invalid_note"] or "",
        "source": r["source"] or "public_form",
        "report_count": r["report_count"] or 1,
        "possible_duplicate": bool(dup_ids and r["id"] in dup_ids),
        "resolved_at": r["resolved_at"] or "",
        "resolved_by": r["resolved_by"] or "",
        "created_at": r["created_at"],
        "time": r["created_at"],
        "last_confirmed_at": r["last_confirmed_at"] or r["created_at"],
        "stale_48h": r["status"] == "Valid" and age_hours >= 48.0,
        "lat": r["lat"],
        "lon": r["lon"],
        "is_live": True,
    }
    if include_private:
        out["phone_private"] = r["phone_private"] or ""
        out["reporter_ip"] = r["reporter_ip"] or ""
    return out


def init_db():
    with get_conn() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS reports (
                id TEXT PRIMARY KEY,
                district TEXT NOT NULL,
                upazila TEXT DEFAULT '',
                need TEXT NOT NULL,
                urgency TEXT NOT NULL,
                description TEXT NOT NULL,
                phone_private TEXT DEFAULT '',
                status TEXT NOT NULL DEFAULT 'Pending',
                verify_status TEXT NOT NULL DEFAULT 'Unconfirmed',
                invalid_reason TEXT DEFAULT '',
                invalid_note TEXT DEFAULT '',
                reporter_ip TEXT DEFAULT '',
                source TEXT DEFAULT 'public_form',
                report_count INTEGER NOT NULL DEFAULT 1,
                resolved_at TEXT DEFAULT '',
                resolved_by TEXT DEFAULT '',
                last_confirmed_at TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                lat REAL NOT NULL,
                lon REAL NOT NULL
            )
            """
        )
        cols = {row["name"] for row in conn.execute("PRAGMA table_info(reports)").fetchall()}
        for col, defn in [
            ("verify_status", "TEXT NOT NULL DEFAULT 'Unconfirmed'"),
            ("invalid_reason", "TEXT DEFAULT ''"),
            ("invalid_note", "TEXT DEFAULT ''"),
            ("reporter_ip", "TEXT DEFAULT ''"),
            ("source", "TEXT DEFAULT 'public_form'"),
            ("report_count", "INTEGER NOT NULL DEFAULT 1"),
            ("resolved_at", "TEXT DEFAULT ''"),
            ("resolved_by", "TEXT DEFAULT ''"),
            ("last_confirmed_at", "TEXT DEFAULT ''"),
        ]:
            if col not in cols:
                conn.execute(f"ALTER TABLE reports ADD COLUMN {col} {defn}")

        # Normalize legacy status values cleanly
        conn.execute("UPDATE reports SET status = 'Valid' WHERE status IN ('active', 'Confirmed', 'Unconfirmed')")
        conn.execute("UPDATE reports SET status = 'Resolved' WHERE status = 'resolved'")
        conn.execute("UPDATE reports SET status = 'Deleted' WHERE status = 'deleted'")
        conn.execute(
            "UPDATE reports SET last_confirmed_at = created_at WHERE last_confirmed_at IS NULL OR last_confirmed_at = ''"
        )

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS areas (
                name TEXT PRIMARY KEY,
                lat REAL NOT NULL,
                lon REAL NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS blocked_reporters (
                phone_or_ip TEXT PRIMARY KEY,
                blocked_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS announcement (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                title TEXT DEFAULT '',
                message TEXT DEFAULT '',
                until TEXT DEFAULT '',
                active INTEGER NOT NULL DEFAULT 0
            )
            """
        )

        area_count = conn.execute("SELECT COUNT(*) FROM areas").fetchone()[0]
        if area_count == 0 and os.path.exists(AREAS_JSON):
            try:
                with open(AREAS_JSON, encoding="utf-8") as f:
                    for a in json.load(f):
                        conn.execute(
                            "INSERT OR IGNORE INTO areas (name, lat, lon) VALUES (?, ?, ?)",
                            (a["name"], float(a["lat"]), float(a["lon"])),
                        )
            except Exception:
                pass

        report_count = conn.execute("SELECT COUNT(*) FROM reports").fetchone()[0]
        if report_count == 0 and os.path.exists(LIVE_POSTS_JSON):
            try:
                with open(LIVE_POSTS_JSON, encoding="utf-8") as f:
                    for p in json.load(f):
                        district = p.get("district", "")
                        need = p.get("need", "")
                        if not district or not need:
                            continue
                        created = p.get("created_at") or p.get("time") or _now_str()
                        conn.execute(
                            """
                            INSERT OR IGNORE INTO reports
                                (id, district, upazila, need, urgency, description, phone_private,
                                 status, verify_status, source, last_confirmed_at, created_at, lat, lon)
                            VALUES (?, ?, ?, ?, ?, ?, '', 'Valid', 'Confirmed', 'migrated', ?, ?, ?, ?)
                            """,
                            (
                                p.get("id") or f"rep-{uuid.uuid4().hex[:8]}",
                                district,
                                p.get("upazila", ""),
                                need,
                                p.get("urgency", "medium"),
                                p.get("description") or p.get("text", ""),
                                created,
                                created,
                                float(p.get("lat", 0)),
                                float(p.get("lon", 0)),
                            ),
                        )
            except Exception:
                pass
        conn.commit()


def expire_stale_reports():
    """Auto-resolve any Valid report older than 72 hours since last confirmation."""
    init_db()
    now = datetime.datetime.now()
    now_s = now.strftime("%Y-%m-%d %H:%M:%S")
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT id, created_at, last_confirmed_at FROM reports WHERE status = 'Valid'"
        ).fetchall()
        expired_ids = []
        for r in rows:
            dt = _parse_dt(r["last_confirmed_at"] or r["created_at"])
            if dt and (now - dt).total_seconds() >= 72 * 3600:
                expired_ids.append(r["id"])
        if expired_ids:
            placeholders = ",".join("?" for _ in expired_ids)
            conn.execute(
                f"UPDATE reports SET status = 'Resolved', resolved_at = ?, resolved_by = 'auto-expired' WHERE id IN ({placeholders})",
                [now_s, *expired_ids],
            )
            conn.commit()


def get_custom_areas():
    init_db()
    with get_conn() as conn:
        rows = conn.execute("SELECT name, lat, lon FROM areas ORDER BY rowid ASC").fetchall()
    return [{"name": r["name"], "lat": r["lat"], "lon": r["lon"]} for r in rows]


def save_area(name, lat, lon):
    init_db()
    with get_conn() as conn:
        exists = conn.execute("SELECT 1 FROM areas WHERE LOWER(name) = LOWER(?)", (name,)).fetchone()
        if not exists:
            conn.execute(
                "INSERT INTO areas (name, lat, lon) VALUES (?, ?, ?)",
                (name, float(lat), float(lon)),
            )
            conn.commit()


def delete_area(name):
    init_db()
    with get_conn() as conn:
        active_cnt = conn.execute(
            "SELECT COUNT(*) FROM reports WHERE LOWER(district) = LOWER(?) AND status IN ('Pending', 'Valid')",
            (name,),
        ).fetchone()[0]
        if active_cnt > 0:
            return False, f"Cannot remove '{name}': {active_cnt} active/pending report(s) depend on it."
        cur = conn.execute("DELETE FROM areas WHERE LOWER(name) = LOWER(?)", (name,))
        conn.commit()
        if cur.rowcount == 0:
            return False, f"'{name}' is a built-in default area or not found in custom areas."
    return True, ""


def is_blocked(phone="", ip=""):
    init_db()
    candidates = [x.strip() for x in (phone, ip) if x and x.strip()]
    if not candidates:
        return False
    with get_conn() as conn:
        placeholders = ",".join("?" for _ in candidates)
        row = conn.execute(
            f"SELECT 1 FROM blocked_reporters WHERE phone_or_ip IN ({placeholders}) LIMIT 1",
            candidates,
        ).fetchone()
    return row is not None


def get_valid_reports():
    """Return ONLY Valid live reports WITHOUT phone_private (for public map & RAG)."""
    expire_stale_reports()
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM reports WHERE status = 'Valid' ORDER BY created_at DESC, rowid DESC"
        ).fetchall()
    return [_row_to_dict(r, include_private=False) for r in rows]


def get_archived_reports():
    """Return Resolved reports, newest first (WITHOUT phone_private)."""
    expire_stale_reports()
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM reports WHERE status = 'Resolved' ORDER BY resolved_at DESC, created_at DESC"
        ).fetchall()
    return [_row_to_dict(r, include_private=False) for r in rows]


def add_report(district, upazila, need, urgency, description, phone_private, lat, lon, reporter_ip="", source="public_form"):
    init_db()
    rid = f"rep-{uuid.uuid4().hex[:8]}"
    now_s = _now_str()
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO reports
                (id, district, upazila, need, urgency, description, phone_private,
                 status, verify_status, reporter_ip, source, report_count, last_confirmed_at, created_at, lat, lon)
            VALUES (?, ?, ?, ?, ?, ?, ?, 'Pending', 'Unconfirmed', ?, ?, 1, ?, ?, ?, ?)
            """,
            (rid, district, upazila, need, urgency, description, phone_private,
             reporter_ip, source, now_s, now_s, float(lat), float(lon)),
        )
        row = conn.execute("SELECT * FROM reports WHERE id = ?", (rid,)).fetchone()
        conn.commit()
    return _row_to_dict(row, include_private=False)


def resolve_report(report_id, by="reporter"):
    init_db()
    now_s = _now_str()
    by_clean = by if by in ("reporter", "admin", "auto-expired") else "reporter"
    with get_conn() as conn:
        cur = conn.execute(
            "UPDATE reports SET status = 'Resolved', resolved_at = ?, resolved_by = ? WHERE id = ? AND status != 'Deleted'",
            (now_s, by_clean, report_id),
        )
        if cur.rowcount == 0:
            return None
        row = conn.execute("SELECT * FROM reports WHERE id = ?", (report_id,)).fetchone()
        conn.commit()
    if by_clean == "admin":
        append_audit_log("resolve", report_id)
    return _row_to_dict(row, include_private=False)


def extend_report(report_id):
    init_db()
    now_s = _now_str()
    with get_conn() as conn:
        cur = conn.execute(
            "UPDATE reports SET last_confirmed_at = ? WHERE id = ? AND status = 'Valid'",
            (now_s, report_id),
        )
        if cur.rowcount == 0:
            return None
        row = conn.execute("SELECT * FROM reports WHERE id = ?", (report_id,)).fetchone()
        conn.commit()
    return _row_to_dict(row, include_private=False)


def delete_report(report_id):
    init_db()
    now_s = _now_str()
    with get_conn() as conn:
        cur = conn.execute(
            "UPDATE reports SET status = 'Deleted', resolved_at = ?, resolved_by = 'admin' WHERE id = ?",
            (now_s, report_id),
        )
        if cur.rowcount == 0:
            return None
        row = conn.execute("SELECT * FROM reports WHERE id = ?", (report_id,)).fetchone()
        conn.commit()
    append_audit_log("delete", report_id)
    return _row_to_dict(row, include_private=True)


# --- Admin functions ---

def get_admin_stats():
    expire_stale_reports()
    now = datetime.datetime.now()
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM reports WHERE status != 'Deleted'").fetchall()
    total = len(rows)
    pending = sum(1 for r in rows if r["status"] == "Pending")
    valid = sum(1 for r in rows if r["status"] == "Valid")
    invalid = sum(1 for r in rows if r["status"] == "Invalid")
    resolved = sum(1 for r in rows if r["status"] == "Resolved")

    recent = []
    for r in rows:
        dt = _parse_dt(r["created_at"])
        if dt and (now - dt).total_seconds() <= 86400:
            recent.append(r)

    top_district = Counter(r["district"] for r in recent).most_common(1)
    top_need = Counter(r["need"] for r in recent).most_common(1)
    return {
        "total_reports": total,
        "pending_review": pending,
        "valid_confirmed": valid,
        "invalid_rejected": invalid,
        "resolved": resolved,
        "active_on_map": valid,
        "top_district_today": top_district[0][0] if top_district else "—",
        "top_need_today": top_need[0][0] if top_need else "—",
        "reports_last_24h": len(recent),
    }


def get_admin_reports(status="", district="", need="", q=""):
    expire_stale_reports()
    with get_conn() as conn:
        dup_ids = _duplicate_ids(conn)
        sql = "SELECT * FROM reports WHERE status != 'Deleted'"
        params = []
        if status and status.lower() != "all":
            sql += " AND LOWER(status) = LOWER(?)"
            params.append(status)
        if district and district.lower() != "all":
            sql += " AND LOWER(district) = LOWER(?)"
            params.append(district)
        if need and need.lower() != "all":
            sql += " AND LOWER(need) = LOWER(?)"
            params.append(need)
        if q:
            like = f"%{q.strip()}%"
            sql += " AND (district LIKE ? OR upazila LIKE ? OR description LIKE ?)"
            params.extend([like, like, like])
        sql += " ORDER BY created_at DESC, rowid DESC"
        rows = conn.execute(sql, params).fetchall()
    return [_row_to_dict(r, include_private=True, dup_ids=dup_ids) for r in rows]


def validate_report(report_id, status_val, reason="", note=""):
    init_db()
    target = "Valid" if status_val.strip().lower() == "valid" else "Invalid"
    v_status = "Confirmed" if target == "Valid" else "Rejected"
    with get_conn() as conn:
        cur = conn.execute(
            "UPDATE reports SET status = ?, verify_status = ?, invalid_reason = ?, invalid_note = ? WHERE id = ? AND status != 'Deleted'",
            (target, v_status, reason if target == "Invalid" else "", note if target == "Invalid" else "", report_id),
        )
        if cur.rowcount == 0:
            return None
        row = conn.execute("SELECT * FROM reports WHERE id = ?", (report_id,)).fetchone()
        conn.commit()
    append_audit_log("validate" if target == "Valid" else "invalidate", report_id, reason)
    return _row_to_dict(row, include_private=True)


def edit_report(report_id, district, upazila, need, urgency, lat=None, lon=None):
    init_db()
    with get_conn() as conn:
        if lat is not None and lon is not None:
            cur = conn.execute(
                "UPDATE reports SET district = ?, upazila = ?, need = ?, urgency = ?, lat = ?, lon = ? WHERE id = ?",
                (district, upazila, need, urgency, float(lat), float(lon), report_id),
            )
        else:
            cur = conn.execute(
                "UPDATE reports SET district = ?, upazila = ?, need = ?, urgency = ? WHERE id = ?",
                (district, upazila, need, urgency, report_id),
            )
        if cur.rowcount == 0:
            return None
        row = conn.execute("SELECT * FROM reports WHERE id = ?", (report_id,)).fetchone()
        conn.commit()
    append_audit_log("edit", report_id, f"{district}/{need}/{urgency}")
    return _row_to_dict(row, include_private=True)


def merge_reports(keep_id, merge_ids):
    init_db()
    merge_clean = [m for m in merge_ids if m and m != keep_id]
    if not merge_clean:
        return None
    with get_conn() as conn:
        keep_row = conn.execute("SELECT * FROM reports WHERE id = ? AND status != 'Deleted'", (keep_id,)).fetchone()
        if not keep_row:
            return None
        placeholders = ",".join("?" for _ in merge_clean)
        conn.execute(
            f"UPDATE reports SET status = 'Invalid', verify_status = 'Rejected', invalid_reason = 'Duplicate', invalid_note = ? WHERE id IN ({placeholders})",
            [f"Merged into {keep_id}", *merge_clean],
        )
        new_count = (keep_row["report_count"] or 1) + len(merge_clean)
        conn.execute(
            "UPDATE reports SET status = 'Valid', verify_status = 'Confirmed', report_count = ? WHERE id = ?",
            (new_count, keep_id),
        )
        updated = conn.execute("SELECT * FROM reports WHERE id = ?", (keep_id,)).fetchone()
        conn.commit()
    append_audit_log("merge", keep_id, f"Merged {len(merge_clean)} duplicate(s)")
    return _row_to_dict(updated, include_private=True)


def get_blocked_and_reporters():
    init_db()
    with get_conn() as conn:
        blocked_rows = conn.execute("SELECT phone_or_ip, blocked_at FROM blocked_reporters ORDER BY blocked_at DESC").fetchall()
        blocked_set = {r["phone_or_ip"] for r in blocked_rows}
        rows = conn.execute("SELECT phone_private, reporter_ip, status FROM reports").fetchall()
    stats = {}
    for r in rows:
        for ident in (r["phone_private"], r["reporter_ip"]):
            ident = (ident or "").strip()
            if not ident:
                continue
            entry = stats.setdefault(ident, {"phone_or_ip": ident, "total_reports": 0, "invalid_reports": 0, "blocked": ident in blocked_set})
            entry["total_reports"] += 1
            if r["status"] == "Invalid":
                entry["invalid_reports"] += 1
    return {
        "reporters": sorted(stats.values(), key=lambda x: x["total_reports"], reverse=True),
        "blocked": [{"phone_or_ip": r["phone_or_ip"], "blocked_at": r["blocked_at"]} for r in blocked_rows],
    }


def block_reporter(phone_or_ip):
    init_db()
    val = phone_or_ip.strip()
    if not val:
        return False
    with get_conn() as conn:
        conn.execute("INSERT OR IGNORE INTO blocked_reporters (phone_or_ip, blocked_at) VALUES (?, ?)", (val, _now_str()))
        conn.commit()
    append_audit_log("block", val, "Blocked reporter")
    return True


def unblock_reporter(phone_or_ip):
    init_db()
    val = phone_or_ip.strip()
    with get_conn() as conn:
        conn.execute("DELETE FROM blocked_reporters WHERE phone_or_ip = ?", (val,))
        conn.commit()
    append_audit_log("unblock", val, "Unblocked reporter")
    return True


def set_announcement(title, message, until, active):
    init_db()
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO announcement (id, title, message, until, active)
            VALUES (1, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET title=excluded.title, message=excluded.message, until=excluded.until, active=excluded.active
            """,
            (title.strip(), message.strip(), until.strip(), 1 if active else 0),
        )
        conn.commit()
    append_audit_log("announcement", "banner", f"{'Active' if active else 'Inactive'} until {until}")
    return get_announcement(include_inactive=True)


def get_announcement(include_inactive=False):
    init_db()
    with get_conn() as conn:
        row = conn.execute("SELECT title, message, until, active FROM announcement WHERE id = 1").fetchone()
    if not row:
        return {"title": "", "message": "", "until": "", "active": False}
    data = {"title": row["title"], "message": row["message"], "until": row["until"], "active": bool(row["active"])}
    if include_inactive:
        return data
    today = datetime.date.today().strftime("%Y-%m-%d")
    if not data["active"] or (data["until"] and data["until"] < today):
        return {"title": "", "message": "", "until": "", "active": False}
    return data


def get_reports_for_export(date_str=""):
    init_db()
    with get_conn() as conn:
        if date_str:
            rows = conn.execute(
                "SELECT * FROM reports WHERE status != 'Deleted' AND created_at LIKE ? ORDER BY created_at DESC",
                (f"{date_str.strip()}%",),
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM reports WHERE status != 'Deleted' ORDER BY created_at DESC").fetchall()
    return [_row_to_dict(r, include_private=False) for r in rows]


init_db()
