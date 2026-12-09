"""SQLite shared database for FloodLens (built-in sqlite3, zero extra dependencies).
Stores live reports and custom watched areas in floodlens.db.
Supports active / resolved / deleted lifecycle, 48h/72h auto-expiry, and archive.
"""
import datetime
import json
import os
import sqlite3
import uuid

BASE = os.path.dirname(os.path.abspath(__file__))
DB_FILE = os.path.join(BASE, "floodlens.db")
AREAS_JSON = os.path.join(BASE, "data", "areas.json")
LIVE_POSTS_JSON = os.path.join(BASE, "data", "live_posts.json")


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


def _recompute_verify_status(conn, district, need):
    """Mark 2+ active reports for the same district + need within 24h as Confirmed, else Unconfirmed."""
    rows = conn.execute(
        "SELECT id, created_at FROM reports WHERE status = 'active' AND LOWER(district) = LOWER(?) AND LOWER(need) = LOWER(?)",
        (district, need),
    ).fetchall()
    now = datetime.datetime.now()
    recent_ids = []
    for r in rows:
        dt = _parse_dt(r["created_at"])
        if dt is None or abs((now - dt).total_seconds()) <= 86400:
            recent_ids.append(r["id"])
    v_status = "Confirmed" if len(recent_ids) >= 2 else "Unconfirmed"
    if recent_ids:
        placeholders = ",".join("?" for _ in recent_ids)
        conn.execute(f"UPDATE reports SET verify_status = ? WHERE id IN ({placeholders})", [v_status, *recent_ids])
    return v_status


def _row_to_public(r):
    ref_ts = r["last_confirmed_at"] or r["created_at"]
    dt = _parse_dt(ref_ts)
    age_hours = ((datetime.datetime.now() - dt).total_seconds() / 3600.0) if dt else 0.0
    return {
        "id": r["id"],
        "district": r["district"],
        "upazila": r["upazila"],
        "need": r["need"],
        "urgency": r["urgency"],
        "description": r["description"],
        "text": r["description"],
        "status": r["status"],
        "verify_status": r["verify_status"] or "Unconfirmed",
        "resolved_at": r["resolved_at"] or "",
        "resolved_by": r["resolved_by"] or "",
        "created_at": r["created_at"],
        "time": r["created_at"],
        "last_confirmed_at": r["last_confirmed_at"] or r["created_at"],
        "stale_48h": r["status"] == "active" and age_hours >= 48.0,
        "lat": r["lat"],
        "lon": r["lon"],
        "is_live": True,
    }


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
                status TEXT NOT NULL DEFAULT 'active',
                verify_status TEXT NOT NULL DEFAULT 'Unconfirmed',
                resolved_at TEXT DEFAULT '',
                resolved_by TEXT DEFAULT '',
                last_confirmed_at TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                lat REAL NOT NULL,
                lon REAL NOT NULL
            )
            """
        )
        # Safe schema migration for existing floodlens.db
        cols = {row["name"] for row in conn.execute("PRAGMA table_info(reports)").fetchall()}
        for col, defn in [
            ("verify_status", "TEXT NOT NULL DEFAULT 'Unconfirmed'"),
            ("resolved_at", "TEXT DEFAULT ''"),
            ("resolved_by", "TEXT DEFAULT ''"),
            ("last_confirmed_at", "TEXT DEFAULT ''"),
        ]:
            if col not in cols:
                conn.execute(f"ALTER TABLE reports ADD COLUMN {col} {defn}")

        # Normalize any legacy rows where status held Unconfirmed/Confirmed
        conn.execute(
            "UPDATE reports SET verify_status = status, status = 'active' WHERE status IN ('Unconfirmed', 'Confirmed')"
        )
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

        # Migrate data/areas.json if areas table is empty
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

        # Migrate data/live_posts.json if reports table is empty
        report_count = conn.execute("SELECT COUNT(*) FROM reports").fetchone()[0]
        if report_count == 0 and os.path.exists(LIVE_POSTS_JSON):
            try:
                with open(LIVE_POSTS_JSON, encoding="utf-8") as f:
                    posts = json.load(f)
                pairs = set()
                for p in posts:
                    district = p.get("district", "")
                    need = p.get("need", "")
                    if not district or not need:
                        continue
                    created = p.get("created_at") or p.get("time") or _now_str()
                    conn.execute(
                        """
                        INSERT OR IGNORE INTO reports
                            (id, district, upazila, need, urgency, description, phone_private,
                             status, verify_status, resolved_at, resolved_by, last_confirmed_at, created_at, lat, lon)
                        VALUES (?, ?, ?, ?, ?, ?, ?, 'active', 'Unconfirmed', '', '', ?, ?, ?, ?)
                        """,
                        (
                            p.get("id") or f"rep-{uuid.uuid4().hex[:8]}",
                            district,
                            p.get("upazila", ""),
                            need,
                            p.get("urgency", "medium"),
                            p.get("description") or p.get("text", ""),
                            "",
                            created,
                            created,
                            float(p.get("lat", 0)),
                            float(p.get("lon", 0)),
                        ),
                    )
                    pairs.add((district, need))
                for d, n in pairs:
                    _recompute_verify_status(conn, d, n)
            except Exception:
                pass
        conn.commit()


def expire_stale_reports():
    """Auto-resolve any active report older than 72 hours since last confirmation."""
    init_db()
    now = datetime.datetime.now()
    now_s = now.strftime("%Y-%m-%d %H:%M:%S")
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT id, created_at, last_confirmed_at FROM reports WHERE status = 'active'"
        ).fetchall()
        expired_ids = []
        for r in rows:
            dt = _parse_dt(r["last_confirmed_at"] or r["created_at"])
            if dt and (now - dt).total_seconds() >= 72 * 3600:
                expired_ids.append(r["id"])
        if expired_ids:
            placeholders = ",".join("?" for _ in expired_ids)
            conn.execute(
                f"UPDATE reports SET status = 'resolved', resolved_at = ?, resolved_by = 'auto-expired' WHERE id IN ({placeholders})",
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
        conn.execute(
            "INSERT OR IGNORE INTO areas (name, lat, lon) VALUES (?, ?, ?)",
            (name, float(lat), float(lon)),
        )
        conn.commit()


def get_active_reports():
    """Return all active live reports WITHOUT phone_private (runs 72h auto-expire check)."""
    expire_stale_reports()
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT id, district, upazila, need, urgency, description, status, verify_status,
                   resolved_at, resolved_by, last_confirmed_at, created_at, lat, lon
            FROM reports
            WHERE status = 'active'
            ORDER BY created_at DESC, rowid DESC
            """
        ).fetchall()
    return [_row_to_public(r) for r in rows]


def get_archived_reports():
    """Return all resolved reports, newest first (WITHOUT phone_private)."""
    expire_stale_reports()
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT id, district, upazila, need, urgency, description, status, verify_status,
                   resolved_at, resolved_by, last_confirmed_at, created_at, lat, lon
            FROM reports
            WHERE status = 'resolved'
            ORDER BY resolved_at DESC, created_at DESC, rowid DESC
            """
        ).fetchall()
    return [_row_to_public(r) for r in rows]


def add_report(district, upazila, need, urgency, description, phone_private, lat, lon):
    init_db()
    rid = f"rep-{uuid.uuid4().hex[:8]}"
    now_s = _now_str()
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO reports
                (id, district, upazila, need, urgency, description, phone_private,
                 status, verify_status, resolved_at, resolved_by, last_confirmed_at, created_at, lat, lon)
            VALUES (?, ?, ?, ?, ?, ?, ?, 'active', 'Unconfirmed', '', '', ?, ?, ?, ?)
            """,
            (rid, district, upazila, need, urgency, description, phone_private, now_s, now_s, float(lat), float(lon)),
        )
        _recompute_verify_status(conn, district, need)
        row = conn.execute(
            """
            SELECT id, district, upazila, need, urgency, description, status, verify_status,
                   resolved_at, resolved_by, last_confirmed_at, created_at, lat, lon
            FROM reports WHERE id = ?
            """,
            (rid,),
        ).fetchone()
        conn.commit()
    return _row_to_public(row)


def resolve_report(report_id, by="reporter"):
    init_db()
    now_s = _now_str()
    by_clean = by if by in ("reporter", "admin", "auto-expired") else "reporter"
    with get_conn() as conn:
        row = conn.execute("SELECT district, need FROM reports WHERE id = ?", (report_id,)).fetchone()
        if not row:
            return None
        conn.execute(
            "UPDATE reports SET status = 'resolved', resolved_at = ?, resolved_by = ? WHERE id = ?",
            (now_s, by_clean, report_id),
        )
        _recompute_verify_status(conn, row["district"], row["need"])
        updated = conn.execute(
            """
            SELECT id, district, upazila, need, urgency, description, status, verify_status,
                   resolved_at, resolved_by, last_confirmed_at, created_at, lat, lon
            FROM reports WHERE id = ?
            """,
            (report_id,),
        ).fetchone()
        conn.commit()
    return _row_to_public(updated)


def extend_report(report_id):
    """Extend an active 48h+ report for another 48 hours."""
    init_db()
    now_s = _now_str()
    with get_conn() as conn:
        cur = conn.execute(
            "UPDATE reports SET last_confirmed_at = ? WHERE id = ? AND status = 'active'",
            (now_s, report_id),
        )
        if cur.rowcount == 0:
            return None
        updated = conn.execute(
            """
            SELECT id, district, upazila, need, urgency, description, status, verify_status,
                   resolved_at, resolved_by, last_confirmed_at, created_at, lat, lon
            FROM reports WHERE id = ?
            """,
            (report_id,),
        ).fetchone()
        conn.commit()
    return _row_to_public(updated)


def delete_report(report_id):
    """Admin-only soft delete: marks status = 'deleted'."""
    init_db()
    now_s = _now_str()
    with get_conn() as conn:
        row = conn.execute("SELECT district, need FROM reports WHERE id = ?", (report_id,)).fetchone()
        if not row:
            return None
        conn.execute(
            "UPDATE reports SET status = 'deleted', resolved_at = ?, resolved_by = 'admin' WHERE id = ?",
            (now_s, report_id),
        )
        _recompute_verify_status(conn, row["district"], row["need"])
        updated = conn.execute(
            """
            SELECT id, district, upazila, need, urgency, description, status, verify_status,
                   resolved_at, resolved_by, last_confirmed_at, created_at, lat, lon
            FROM reports WHERE id = ?
            """,
            (report_id,),
        ).fetchone()
        conn.commit()
    return _row_to_public(updated)


init_db()
