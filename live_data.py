"""FloodLens live data - dynamic current state.
Source that actually works, verified 2026-12-09:
  Open-Meteo (free, no key): current weather + rainfall forecast per district.
Sources that do NOT work without extra approval, so they are NOT used here:
  ReliefWeb v1 is decommissioned, v2 needs an approved appname.
  FFWC (ffwc.gov.bd) is a website, not an API - check it by hand during a flood.
Live data is cached for 10 minutes so the map does not hammer the API.
If the fetch fails, the last cached value is returned and marked stale -
the app never crashes because the internet is down.
"""
import json
import os
import time

try:
    import requests
except ImportError:
    requests = None

BASE = os.path.dirname(os.path.abspath(__file__))
CACHE_FILE = os.path.join(BASE, "data", "live_cache.json")
AREAS_FILE = os.path.join(BASE, "data", "areas.json")
CACHE_SECONDS = 600  # 10 minutes

# Default watched areas. Any other area can be added at runtime, see add_area().
DISTRICTS = {
    "Sunamganj": (25.12, 91.08),
    "Sylhet": (25.08, 91.72),
    "Netrokona": (24.88, 90.95),
}

# Flood-prone Bangladesh districts, approximate district-town coords.
# Weather at district level only needs ~20 km accuracy, so these are fine.
# Anywhere else in the world falls back to Open-Meteo geocoding in add_area().
KNOWN_BD = {
    "kurigram": (25.81, 89.64), "rangpur": (25.75, 89.25),
    "gaibandha": (25.33, 89.54), "lalmonirhat": (25.99, 89.45),
    "nilphamari": (25.93, 88.85), "dinajpur": (25.63, 88.65),
    "thakurgaon": (26.03, 88.45), "panchagarh": (26.33, 88.56),
    "jamalpur": (24.92, 89.95), "sherpur": (25.02, 90.02),
    "mymensingh": (24.75, 90.41), "kishoreganj": (24.43, 90.78),
    "bogura": (24.85, 89.37), "sirajganj": (24.45, 89.70),
    "tangail": (24.25, 89.92), "manikganj": (23.86, 90.00),
    "faridpur": (23.60, 89.83), "rajbari": (23.76, 89.65),
    "kushtia": (23.90, 89.12), "habiganj": (24.38, 91.42),
    "brahmanbaria": (23.96, 91.11), "cumilla": (23.46, 91.18),
    "noakhali": (22.82, 91.10), "lakshmipur": (22.94, 90.83),
    "barisal": (22.70, 90.37), "bhola": (22.69, 90.65),
    "patuakhali": (22.36, 90.33), "khulna": (22.82, 89.55),
    "satkhira": (22.72, 89.08), "bagerhat": (22.66, 89.79),
    "chattogram": (22.36, 91.78), "cox's bazar": (21.43, 92.00),
    "feni": (23.02, 91.40), "chandpur": (23.23, 90.66),
}


def load_custom_areas():
    try:
        with open(AREAS_FILE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []


def get_all_areas():
    """name -> (lat, lon) for defaults + every area the user added."""
    areas = dict(DISTRICTS)
    for a in load_custom_areas():
        areas[a["name"]] = (a["lat"], a["lon"])
    return areas


def _clean_name(name):
    s = name.strip().replace(" District", "").replace(" Zila", "")
    # Title-case each word without mangling apostrophes (Cox's, not Cox'S).
    return " ".join(w[:1].upper() + w[1:].lower() if w else w for w in s.split())


def geocode_area(name):
    """Return (lat, lon) for any place name, or None.
    1) Known Bangladesh district list, 2) Open-Meteo geocoding, Bangladesh first."""
    clean = _clean_name(name)
    key = clean.lower()
    if key in KNOWN_BD:
        return KNOWN_BD[key]
    if requests is None:
        return None
    url = ("https://geocoding-api.open-meteo.com/v1/search"
           f"?name={clean}&count=5&language=en&format=json")
    r = requests.get(url, timeout=10)
    r.raise_for_status()
    results = r.json().get("results", [])
    bd = [x for x in results if x.get("country") == "Bangladesh"]
    pool = bd or results
    if not pool:
        return None

    def score(x):
        s = 0
        if key in (x.get("admin2") or "").lower():
            s += 10
        if x.get("feature_code") in ("PPLA", "PPLA2", "ADM2"):
            s += 5
        if x.get("name", "").lower().strip("ā") == key.lower():
            s += 3
        return s
    best = max(pool, key=score)
    return (best["latitude"], best["longitude"])


def add_area(name):
    """Add any area by name. Returns {name, lat, lon} or None if not found."""
    clean = _clean_name(name)
    if not clean:
        return None
    areas = get_all_areas()
    if clean in areas:
        lat, lon = areas[clean]
        return {"name": clean, "lat": lat, "lon": lon, "already": True}
    coords = geocode_area(clean)
    if coords is None:
        return None
    lat, lon = coords
    custom = load_custom_areas()
    custom.append({"name": clean, "lat": lat, "lon": lon})
    with open(AREAS_FILE, "w", encoding="utf-8") as f:
        json.dump(custom, f, ensure_ascii=False, indent=2)
    # Clear the live cache so the new area is fetched on the next call.
    try:
        os.remove(CACHE_FILE)
    except Exception:
        pass
    return {"name": clean, "lat": lat, "lon": lon, "already": False}


def _risk(rain_24h, rain_72h):
    if rain_24h >= 50 or rain_72h >= 80:
        return "high"
    if rain_24h >= 20 or rain_72h >= 40:
        return "medium"
    return "low"


def _fetch_one_metno(name, lat, lon):
    """Fallback when Open-Meteo is rate-limited: api.met.no, free, no key.
    Requires a User-Agent header. Returns the same shape as _fetch_one()."""
    url = (f"https://api.met.no/weatherapi/locationforecast/2.0/compact"
           f"?lat={lat}&lon={lon}")
    r = requests.get(url, timeout=10,
                     headers={"User-Agent": "FloodLens/1.0 rakibcdp@gmail.com"})
    r.raise_for_status()
    series = r.json()["properties"]["timeseries"]
    first = series[0]["data"]["instant"]["details"]
    rain_24h, rain_72h = 0.0, 0.0
    for i, entry in enumerate(series[:72]):
        amt = entry["data"].get("next_1_hours", {}).get("details", {}).get("precipitation_amount", 0.0)
        rain_72h += amt
        if i < 24:
            rain_24h += amt
    return {"district": name, "lat": lat, "lon": lon,
            "time": series[0]["time"][:16].replace("T", " "),
            "temperature_c": first["air_temperature"],
            "precipitation_mm_now": series[0]["data"].get("next_1_hours", {}).get("details", {}).get("precipitation_amount", 0.0),
            "humidity_pct": first["relative_humidity"],
            "wind_kmh": round(first["wind_speed"] * 3.6, 1),
            "rain_24h_mm": round(rain_24h, 1), "rain_72h_mm": round(rain_72h, 1),
            "flood_risk": _risk(round(rain_24h, 1), round(rain_72h, 1))}


def _fetch_one(name, lat, lon):
    url = ("https://api.open-meteo.com/v1/forecast"
           f"?latitude={lat}&longitude={lon}"
           "&current=temperature_2m,precipitation,relative_humidity_2m,wind_speed_10m"
           "&hourly=precipitation&forecast_days=3&timezone=Asia%2FDhaka")
    r = requests.get(url, timeout=10)
    r.raise_for_status()
    d = r.json()
    if d.get("error"):
        raise RuntimeError(d.get("reason", "Open-Meteo error"))
    cur = d["current"]
    hourly = d.get("hourly", {}).get("precipitation", [])
    rain_24h = round(sum(hourly[:24]), 1)
    rain_72h = round(sum(hourly[:72]), 1)
    return {"district": name, "lat": lat, "lon": lon,
            "time": cur["time"], "temperature_c": cur["temperature_2m"],
            "precipitation_mm_now": cur["precipitation"],
            "humidity_pct": cur["relative_humidity_2m"],
            "wind_kmh": cur["wind_speed_10m"],
            "rain_24h_mm": rain_24h, "rain_72h_mm": rain_72h,
            "flood_risk": _risk(rain_24h, rain_72h)}


def _fetch_one_with_fallback(name, lat, lon):
    try:
        return _fetch_one(name, lat, lon)
    except Exception as e:
        # Open-Meteo rate-limits shared IPs (429 / daily limit). Fall back to met.no.
        try:
            out = _fetch_one_metno(name, lat, lon)
            out["source_note"] = f"met.no fallback, Open-Meteo failed: {e}"
            return out
        except Exception as e2:
            raise RuntimeError(f"Open-Meteo: {e}; met.no: {e2}")


def get_live_status(force=False):
    """Return {fetched_at, stale, districts: [...]}. Uses cache unless forced."""
    now = time.time()
    if not force and os.path.exists(CACHE_FILE):
        try:
            with open(CACHE_FILE, encoding="utf-8") as f:
                cached = json.load(f)
            if now - cached.get("_fetched_epoch", 0) < CACHE_SECONDS:
                cached["stale"] = False
                return cached
        except Exception:
            pass
    if requests is None:
        return {"fetched_at": "", "stale": True, "districts": [], "error": "requests not installed"}
    # Keep the old cache so a partial failure never wipes good districts.
    old = {}
    if os.path.exists(CACHE_FILE):
        try:
            with open(CACHE_FILE, encoding="utf-8") as f:
                old = json.load(f)
        except Exception:
            old = {}
    districts, errors = [], []
    for name, (lat, lon) in get_all_areas().items():
        try:
            districts.append(_fetch_one_with_fallback(name, lat, lon))
        except Exception as e:
            errors.append(f"{name}: {e}")
    if not districts:
        if old.get("districts"):
            old["stale"] = True
            return old
        return {"fetched_at": "", "stale": True, "districts": [], "errors": errors}
    if len(districts) < len(get_all_areas()) and old.get("districts"):
        # Partial fetch (e.g. rate limit): fill the gaps from the old cache, mark stale.
        have = {d["district"] for d in districts}
        districts += [d for d in old["districts"] if d["district"] not in have]
        stale = True
    else:
        stale = False
    out = {"fetched_at": time.strftime("%Y-%m-%d %H:%M Dhaka", time.localtime(now)),
           "_fetched_epoch": now, "stale": stale, "districts": districts,
           "source": "Open-Meteo, no API key (met.no fallback if rate-limited)", "errors": errors}
    if not stale:
        try:
            with open(CACHE_FILE, "w", encoding="utf-8") as f:
                json.dump(out, f, ensure_ascii=False, indent=2)
        except Exception:
            pass
    return out


def live_docs():
    """Live current-state facts as RAG docs, for 'what is the state now?' questions."""
    status = get_live_status()
    docs = []
    for d in status.get("districts", []):
        docs.append({
            "id": "live-" + d["district"], "type": "live", "district": d["district"],
            "upazila": "", "need": "", "urgency": "", "lat": d["lat"], "lon": d["lon"],
            "text": (f"LIVE {d['time']}: {d['district']} is {d['temperature_c']}C, "
                     f"rain now {d['precipitation_mm_now']} mm, rain next 24h {d['rain_24h_mm']} mm, "
                     f"next 72h {d['rain_72h_mm']} mm. Flood risk: {d['flood_risk']}."),
            "source": "Open-Meteo live weather, fetched " + status.get("fetched_at", ""),
            "time": d["time"]})
    return docs


if __name__ == "__main__":
    s = get_live_status(force=True)
    print("fetched_at:", s["fetched_at"], "stale:", s["stale"])
    for d in s["districts"]:
        print(d["district"], d["temperature_c"], "C, rain 24h:", d["rain_24h_mm"], "mm, risk:", d["flood_risk"])
