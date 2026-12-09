"""SQLite shared database for FloodLens (built-in sqlite3, zero extra dependencies).
Stores live reports and custom watched areas in floodlens.db.
Migrates existing data/live_posts.json and data/areas.json on first startup if tables are empty.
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
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M"):
        try:
            return datetime.datetime.strptime(ts, fmt)
        except ValueError:
            continue
    return None


def _recompute_status(conn, district, need):
    """Mark 2+ reports for the same district + need within 24 hours as Confirmed, else Unconfirmed."""
    rows = conn.execute(
        "SELECT id, created_at FROM reports WHERE LOWER(district) = LOWER(?) AND LOWER(need) = LOWER(?)",
        (district, need),
    ).fetchall()
    now = datetime.datetime.now()
    recent_ids = []
    for r in rows:
        dt = _parse_dt(r["created_at"])
        if dt is None or abs((now - dt).total_seconds()) <= 86400:
            recent_ids.append(r["id"])
    new_status = "Confirmed" if len(recent_ids) >= 2 else "Unconfirmed"
    if recent_ids:
        placeholders = ",".join("?" for _ in recent_ids)
        conn.execute(f"UPDATE reports SET status = ? WHERE id IN ({placeholders})", [new_status, *recent_ids])
    return new_status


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
                status TEXT NOT NULL DEFAULT 'Unconfirmed',
                created_at TEXT NOT NULL,
                lat REAL NOT NULL,
                lon REAL NOT NULL
            )
            """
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
                    conn.execute(
                        """
                        INSERT OR IGNORE INTO reports
                            (id, district, upazila, need, urgency, description, phone_private, status, created_at, lat, lon)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            p.get("id") or f"live-{uuid.uuid4().hex[:8]}",
                            district,
                            p.get("upazila", ""),
                            need,
                            p.get("urgency", "medium"),
                            p.get("description") or p.get("text", ""),
                            "",
                            p.get("status", "Unconfirmed"),
                            p.get("created_at") or p.get("time", datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
                            float(p.get("lat", 0)),
                            float(p.get("lon", 0)),
                        ),
                    )
                    pairs.add((district, need))
                for d, n in pairs:
                    _recompute_status(conn, d, n)
            except Exception:
                pass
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


def get_public_reports():
    """Return all live reports WITHOUT phone_private."""
    init_db()
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT id, district, upazila, need, urgency, description, status, created_at, lat, lon
            FROM reports
            ORDER BY created_at DESC, rowid DESC
            """
        ).fetchall()
    return [
        {
            "id": r["id"],
            "district": r["district"],
            "upazila": r["upazila"],
            "need": r["need"],
            "urgency": r["urgency"],
            "description": r["description"],
            "text": r["description"],
            "status": r["status"],
            "created_at": r["created_at"],
            "time": r["created_at"],
            "lat": r["lat"],
            "lon": r["lon"],
        }
        for r in rows
    ]


def add_report(district, upazila, need, urgency, description, phone_private, lat, lon):
    init_db()
    rid = f"live-{uuid.uuid4().hex[:8]}"
    created_at = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO reports
                (id, district, upazila, need, urgency, description, phone_private, status, created_at, lat, lon)
            VALUES (?, ?, ?, ?, ?, ?, ?, 'Unconfirmed', ?, ?, ?)
            """,
            (rid, district, upazila, need, urgency, description, phone_private, created_at, float(lat), float(lon)),
        )
        status = _recompute_status(conn, district, need)
        conn.commit()
    return {
        "id": rid,
        "district": district,
        "upazila": upazila,
        "need": need,
        "urgency": urgency,
        "description": description,
        "text": description,
        "status": status,
        "created_at": created_at,
        "time": created_at,
        "lat": float(lat),
        "lon": float(lon),
    }


init_db()
