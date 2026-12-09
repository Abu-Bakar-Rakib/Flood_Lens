# FloodLens — Bangla Disaster-Response RAG

Fuses satellite flood data, Bangla social posts, and official relief reports
into a live map that answers, in Bangla / Banglish / English:
**which area needs food, boat, medicine, or shelter right now?**

No Gradio. Plain FastAPI + HTML/JS (Leaflet) served on **localhost:8000**.

## Run on localhost (your laptop)

```bash
cd floodlens
python -m venv .venv
# Windows:
.venv\Scripts\activate
# Mac / Linux:
source .venv/bin/activate

pip install -r requirements.txt
python api.py
```

Open http://localhost:8000 in your browser.

No API key needed to try it. With no key in `config.json`, answers come
from the built-in template over the retrieved reports. Add a free Gemini
API key to `config.json` to get LLM answers instead.

## Try it

- Click a red pin on the map (Tahirpur = critical boat need)
- Filter by need: Boat / Food / Medicine / Shelter / Water
- Ask:
  - `Sunamganj e ekhon sobcheye beshi ki dorkar?`
  - `Tahirpur needs boat?`
  - `Where is medicine needed?`

## Any area, not just 3 districts

Yes, now it works for anywhere. The 3 defaults (Sunamganj, Sylhet, Netrokona)
are only the starting list.

- **In the app:** type any district in the "Add any area" box at the top,
  e.g. `Kurigram`, and it is added to the live panel immediately.
- **Built-in list:** 30+ flood-prone Bangladesh districts are already known
  (Kurigram, Rangpur, Gaibandha, Jamalpur, Bogura, Sirajganj, Tangail,
  Lalmonirhat, Dinajpur, Barisal, Khulna, Chattogram, Cox's Bazar, and more),
  so those work even offline.
- **Anywhere else:** any other place name is geocoded with Open-Meteo
  geocoding, Bangladesh results first, and saved to `data/areas.json`.
  Tested: `Dhaka` -> 23.71, 90.41 and `Cox's Bazar` -> 21.43, 92.00.
- **API:** `GET /api/areas` lists all watched areas, `POST /api/areas`
  `{"name": "Kurigram"}` adds one.
- **Reports too:** once an area is added, pasting a post about it
  (`Kurigram e khabar dorkar`) creates a pin for it, no code change.

Currently watched by default after testing: Sunamganj, Sylhet, Netrokona,
Kurigram, Rangpur, Gaibandha, Jamalpur, Dhaka, Cox's Bazar — 9 areas.

One real limit found while testing: Open-Meteo rate-limits shared IPs
(429 / daily limit). FloodLens now falls back to api.met.no automatically
when that happens, and a partial fetch never wipes the good cached districts.

## Dynamic - current state, not just 2024 sample

FloodLens is now dynamic. New in v2 (2026-12-09):

- **Live panel at the top of the page** — current temp, rain now, rain next 24h / 72h,
  and flood risk (low / medium / high) for Sunamganj, Sylhet, and Netrokona.
  Source: Open-Meteo, free, no API key. Cached 10 minutes, auto-refreshes
  every 10 minutes, with a Refresh live button. If the fetch fails it shows
  the last cached value marked stale, it never crashes.
- **Ask about now** — questions with `current / today / now / ekhon / ajke`
  get live weather first, then historical reports, clearly labelled.
  Example: `What is the current state in Sunamganj now?`
- **Add a live report, no restart** — paste a post in the "Add a live report"
  box on the page (or `POST /api/report`), and a new pin appears on the map
  immediately. It is saved to `data/live_posts.json`.
- **Endpoints:** `GET /api/live`, `POST /api/refresh`, `POST /api/report`.

Verified 2026-12-09 11:55 Dhaka: Sunamganj 22.1C, Sylhet 23.5C, Netrokona
23.3C, rain 0.0 mm in all three, flood risk low. That is the honest dry-season
state — in monsoon, rain 24h over 50 mm flips a district to high risk.

What is NOT live yet, honestly: ReliefWeb v1 is decommissioned and v2 needs
an approved appname, so it is not used. FFWC (ffwc.gov.bd) has no public API,
check its river levels by hand during a flood and add them to
`data/flood_facts.json`. Live satellite (Sentinel-2) needs a Copernicus
account and real .tif downloads — `satellite.py` has the NDWI code ready
for that step.

## Files

- `api.py` — FastAPI server, serves `frontend/` + `/api/ask`, `/api/map-data`, `/api/flood-facts`, `/health`
- `frontend/index.html`, `app.js`, `style.css` — Leaflet map + ask box, no build step
- `rag_core.py` — in-memory retrieval, confidence scoring, Gemini (optional) + offline fallback
- `satellite.py` — NDWI flood detection (`(Green - NIR) / (Green + NIR)`), sample facts fallback
- `social_extract.py` — rule-based Bangla/Banglish need extraction: district, need, urgency, language
- `eval.py` — 20-question eval harness (7 EN, 7 BN, 6 Banglish), 80% pass gate
- `data/sample_posts.json` — 12 labelled Bangla/Banglish/English posts, 2024 flood
- `data/flood_facts.json` — Sentinel-2 NDWI facts + FFWC / ReliefWeb reports

## Eval

```bash
python eval.py
```

Pass bar: 16/20 (80%). A question passes if the answer names the expected
district and need.

## Next steps (Phase 2)

1. Replace `data/sample_posts.json` with 200 real 2024-flood posts.
2. Download real Sentinel-2 tiles for Sunamganj and run `satellite.compute_ndwi()`.
3. Add ChromaDB in `rag_core.py` when the dataset grows past a few hundred docs.
4. Deploy the same FastAPI app on Hugging Face Spaces / Render when you want it public.

## Notes for a weak laptop

No Ollama, no Docker, no local LLM required. FastAPI + plain JS is light.
Gemini is called over the internet only if you set a key, otherwise everything
runs offline from the sample data.
