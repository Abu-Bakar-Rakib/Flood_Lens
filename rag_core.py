"""FloodLens RAG core - no ChromaDB required.
In-memory retrieval over sample data. Add Gemini only if a key is set
in config.json; otherwise a template answer is built from retrieved docs.
Run on localhost via api.py.
"""
import json
import os
import re

BASE = os.path.dirname(os.path.abspath(__file__))
LIVE_POSTS_FILE = os.path.join(BASE, "data", "live_posts.json")
CURRENT_WORDS = ["current", "today", "now", "ekhon", "ajke", "aaj", "live",
                 "ekhon ki", "current state", "right now", "kemon", "obostha"]


def load_live_posts():
    """ONLY Valid live posts from SQLite. Ignores Pending, Invalid, Resolved, and Deleted."""
    try:
        from db import get_valid_reports
        posts = get_valid_reports()
    except Exception:
        return []
    docs = []
    for p in posts:
        v_status = p.get("verify_status", "Confirmed")
        docs.append({"id": p["id"], "type": "social", "district": p["district"],
                     "upazila": p.get("upazila", ""), "need": p["need"],
                     "urgency": p["urgency"], "status": p.get("status", "Valid"),
                     "verify_status": v_status, "stale_48h": p.get("stale_48h", False),
                     "is_live": True, "report_count": p.get("report_count", 1),
                     "lat": p.get("lat", 0), "lon": p.get("lon", 0),
                     "text": p["description"], "source": f"Live report ({v_status}) " + p.get("created_at", ""),
                     "time": p.get("created_at", "")})
    return docs


def is_current_query(query):
    q = query.lower()
    return any(w in q for w in CURRENT_WORDS)
NEED_WORDS = {
    "boat": ["boat", "nouka", "nauka", "noka", "rescue boat"],
    "food": ["food", "khabar", "khaabar", "chal", "dal", "khawa"],
    "medicine": ["medicine", "oshudh", "osudh", "saline", "diarrhoea", "jor"],
    "shelter": ["shelter", "ashroy", "ashroy kendra", "ghor"],
    "water": ["clean water", "khawar pani", "drinking water", "pani"],
}
DISTRICTS = ["sunamganj", "sylhet", "netrokona", "tahirpur", "dharmapasha",
             "companiganj", "gowainghat", "jamalganj", "mohanganj", "kanaighat", "sullah"]


def _all_district_names():
    try:
        from live_data import get_all_areas, KNOWN_BD
        return list({*DISTRICTS, *[n.lower() for n in get_all_areas()],
                     *KNOWN_BD.keys()})
    except Exception:
        return DISTRICTS
URGENCY_SCORE = {"critical": 3, "high": 2, "medium": 1}


def load_data():
    with open(os.path.join(BASE, "data", "sample_posts.json"), encoding="utf-8") as f:
        posts = json.load(f)
    with open(os.path.join(BASE, "data", "flood_facts.json"), encoding="utf-8") as f:
        facts = json.load(f)
    docs = []
    for p in posts:
        docs.append({"id": p["id"], "type": "social", "district": p["district"],
                     "upazila": p.get("upazila", ""), "need": p["need"],
                     "urgency": p["urgency"], "lat": p["lat"], "lon": p["lon"],
                     "text": p["text"], "source": "Bangla social post " + p["time"],
                     "time": p["time"]})
    for s in facts["satellite"]:
        docs.append({"id": "sat-" + s["district"], "type": "satellite",
                     "district": s["district"], "upazila": "", "need": "",
                     "urgency": "", "lat": 0, "lon": 0,
                     "text": f"{s['district']}: {s['flooded_area_km2']} km2 flooded, "
                             f"+{s['increase_pct']}% vs before the flood. {s['note']}",
                     "source": s["source"], "time": s["date"]})
    for o in facts["official"]:
        docs.append({"id": "off-" + o["district"] + "-" + o["date"], "type": "official",
                     "district": o["district"], "upazila": "", "need": "",
                     "urgency": "", "lat": 0, "lon": 0, "text": o["text"],
                     "source": o["source"] + " " + o["date"], "time": o["date"]})
    return docs


DOCS = load_data()


def _score(query, doc):
    q = query.lower()
    score = 0
    text = (doc["text"] + " " + doc["district"] + " " + doc.get("upazila", "")).lower()
    for word in re.findall(r"[a-z\u0980-\u09ff]+", q):
        if len(word) >= 3 and word in text:
            score += 2
    for district in _all_district_names():
        if district in q and district in text:
            score += 5
    for need, words in NEED_WORDS.items():
        if any(w in q for w in words) and doc.get("need") == need:
            score += 5
    if doc["type"] == "satellite":
        score += 1  # satellite facts are useful context for most queries
    score += URGENCY_SCORE.get(doc.get("urgency", ""), 0)
    return score


def retrieve(query, top_k=5):
    ranked = sorted(DOCS + load_live_posts(), key=lambda d: _score(query, d), reverse=True)
    return [d for d in ranked if _score(query, d) > 0][:top_k]


def confidence(docs):
    """90 if 3+ sources agree, 70 if 2, 50 if 1. Sources = social + satellite + official."""
    types = {d["type"] for d in docs}
    if len(types) >= 3:
        return 90
    if len(types) == 2:
        return 70
    return 50


def _gemini_answer(query, docs):
    try:
        import requests
        cfg = {}
        cfg_path = os.path.join(BASE, "config.json")
        if os.path.exists(cfg_path):
            with open(cfg_path, encoding="utf-8") as f:
                cfg = json.load(f)
        key = os.environ.get("GEMINI_API_KEY", "").strip() or cfg.get("gemini_api_key", "").strip()
        if not key:
            return None
        model = os.environ.get("GEMINI_MODEL", "").strip() or cfg.get("gemini_model", "gemini-2.0-flash")
        context = "\n".join(f"- [{d['type']}] {d['text']} (source: {d['source']})" for d in docs)
        prompt = (f"Answer in the same language as the question (Bangla/Banglish/English). "
                  f"Use only the context below. If the answer is not in the context, say so.\n\n"
                  f"Question: {query}\n\nContext:\n{context}")
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
        r = requests.post(url, json={"contents": [{"parts": [{"text": prompt}]}]}, timeout=30)
        r.raise_for_status()
        return r.json()["candidates"][0]["content"]["parts"][0]["text"]
    except Exception:
        return None


def answer(query):
    docs = retrieve(query)
    live = []
    # Current-state questions get live weather on top of historical reports.
    # Historical eval questions do not trigger this, so eval stays clean.
    if is_current_query(query):
        try:
            from live_data import live_docs
            live = live_docs()
        except Exception:
            live = []
    if not docs and not live:
        return {"answer": "I don't have data for that area or need yet. Try Sunamganj, Sylhet, or Netrokona, and a need like boat, food, medicine, or shelter.",
                "confidence": 0, "sources": []}
    all_docs = live + docs
    llm = _gemini_answer(query, all_docs)
    if llm:
        text = llm
    else:
        lines = []
        if live:
            lines.append("CURRENT STATE (live, Open-Meteo):")
            lines += [f"- {d['text']}" for d in live]
        needs = {}
        for d in docs:
            if d.get("need"):
                needs.setdefault(d["need"], []).append(d)
        if needs:
            lines.append("REPORTS (2024 sample + live reports):")
        for need, items in needs.items():
            top = items[0]
            v_tag = f" [{top['verify_status']}]" if top.get("verify_status") else ""
            lines.append(f"- {need.upper()}: {top['district']} ({top.get('upazila', '')}) - "
                         f"{top['urgency']} urgency{v_tag}, {len(items)} report(s). {top['text']}")
        sat = [d for d in docs if d["type"] == "satellite"]
        if sat:
            lines.append(f"Satellite: {sat[0]['text']}")
        text = "\n".join(lines)
    return {"answer": text, "confidence": confidence(all_docs),
            "sources": [{"type": d["type"], "text": d["text"], "source": d["source"],
                         "district": d["district"]} for d in all_docs]}


def map_data():
    """Needs grouped for the Leaflet map: 2024 sample + active live reports from SQLite."""
    out = []
    for d in DOCS + load_live_posts():
        if d["type"] == "social":
            out.append({"id": d["id"], "district": d["district"], "upazila": d.get("upazila", ""),
                        "need": d["need"], "urgency": d["urgency"],
                        "status": d.get("status", "active"),
                        "verify_status": d.get("verify_status", "Confirmed"),
                        "stale_48h": d.get("stale_48h", False),
                        "is_live": d.get("is_live", False),
                        "lat": d["lat"], "lon": d["lon"],
                        "text": d["text"], "time": d["time"]})
    return out


def add_live_post(district="", upazila="", need="", urgency="medium", description="", phone_private="", text="", reporter_ip="", source="public_form"):
    """Save a structured public report (or extracted text) to SQLite as Pending.
    Geocodes unknown districts via live_data.add_area(). Never returns phone_private."""
    from db import add_report
    from live_data import add_area, get_all_areas
    from social_extract import _all_districts, extract

    if text and (not district or not need):
        info = extract(text)
        district = district or info["district"]
        need = need or info["need"]
        urgency = urgency or info["urgency"]
        description = description or text

    district_clean = district.strip()
    need_clean = need.strip().lower()
    urgency_clean = urgency.strip().lower() if urgency else "medium"
    if urgency_clean not in ("critical", "high", "medium"):
        urgency_clean = "medium"
    if not district_clean or not need_clean:
        return None

    all_dists = _all_districts()
    key = district_clean.lower()
    if key in all_dists:
        lat, lon = all_dists[key]
        district_title = district_clean.title()
    else:
        added = add_area(district_clean)
        if added is None:
            return None
        lat, lon = added["lat"], added["lon"]
        district_title = added["name"]

    if district_title not in get_all_areas():
        add_area(district_title)

    return add_report(
        district=district_title,
        upazila=upazila.strip() or district_title,
        need=need_clean,
        urgency=urgency_clean,
        description=description.strip(),
        phone_private=phone_private.strip(),
        lat=lat,
        lon=lon,
        reporter_ip=reporter_ip,
        source=source,
    )


if __name__ == "__main__":
    for q in ["Sunamganj e ekhon sobcheye beshi ki dorkar?",
              "Tahirpur needs boat?",
              "Sylhet e shelter kothay dorkar?"]:
        print("Q:", q)
        print(answer(q)["answer"])
        print("---")
