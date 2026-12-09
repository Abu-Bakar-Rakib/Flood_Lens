"""Extract structured needs from Bangla / Banglish / English social posts.
Rule-based first (works offline, no model needed). Swap in Gemma later
for posts the rules miss; keep the same output shape either way.
Output: {district, upazila, need, urgency, lang}
"""
import json
import os
import re

BASE = os.path.dirname(os.path.abspath(__file__))

NEED_KEYWORDS = {
    "boat": ["boat", "nouka", "nauka", "noka", "rescue boat"],
    "food": ["food", "khabar", "khaabar", "chal", "dal", "khawa", "na kheye"],
    "medicine": ["medicine", "oshudh", "osudh", "saline", "diarrhoea", "jor", "fever"],
    "shelter": ["shelter", "ashroy", "ashroy kendra", "ghor venge", "ghorer chad"],
    "water": ["clean water", "khawar pani", "drinking water", "tube-well"],
}
DISTRICTS = {
    "sunamganj": (25.12, 91.08), "sylhet": (25.08, 91.72), "netrokona": (24.88, 90.95),
    "tahirpur": (25.12, 91.08), "dharmapasha": (24.98, 91.02),
    "companiganj": (25.08, 91.72), "gowainghat": (25.12, 91.85),
    "jamalganj": (24.95, 91.22), "mohanganj": (24.88, 90.95),
    "kanaighat": (25.05, 92.15), "sullah": (24.85, 91.15),
}


def _all_districts():
    """Upazilas above + every area added at runtime (any district in Bangladesh, or anywhere)."""
    out = dict(DISTRICTS)
    try:
        from live_data import KNOWN_BD, get_all_areas
        for name, coords in KNOWN_BD.items():
            out.setdefault(name, coords)
        for name, coords in get_all_areas().items():
            out.setdefault(name.lower(), coords)
    except Exception:
        pass
    return out
URGENT_WORDS = ["urgent", "urgently", "emergency", "critical", "dorkar urgent", "atka", "stranded", "please help"]


def detect_lang(text):
    if re.search(r"[\u0980-\u09ff]", text):
        return "bn"
    if any(w in text.lower() for w in ["dorkar", "lagbe", "khobor", "e", "te"]):
        return "banglish"
    return "en"


def extract(text):
    low = text.lower()
    need = ""
    for name, words in NEED_KEYWORDS.items():
        if any(w in low for w in words):
            need = name
            break
    district = ""
    for name in _all_districts():
        if name in low:
            district = name
            break
    urgency = "medium"
    if any(w in low for w in URGENT_WORDS):
        urgency = "critical"
    elif need in ("medicine", "boat"):
        urgency = "high"
    return {"district": district, "need": need, "urgency": urgency, "lang": detect_lang(text)}


if __name__ == "__main__":
    with open(os.path.join(BASE, "data", "sample_posts.json"), encoding="utf-8") as f:
        posts = json.load(f)
    for p in posts:
        print(p["id"], extract(p["text"]), "| actual:", p["district"], p["need"], p["urgency"])
