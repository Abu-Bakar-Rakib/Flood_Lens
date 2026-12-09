# FloodLens — Bangla Disaster-Response RAG

> **Fusing live weather, satellite flood data, Bangla social posts, and official relief reports into an interactive crisis-response map.**

FloodLens answers critical disaster-response questions in **Bangla, Banglish, and English**—identifying which areas need **boats, food, medicine, shelter, or clean water** right now.

Built with **FastAPI** and **Leaflet** (no Gradio, no heavy build step, no local LLM required), it runs smoothly on any laptop at `http://localhost:8000`.

---

## Key Features

- **Multilingual RAG Q&A (EN / BN / Banglish):** Ask natural questions like `"Sunamganj e ekhon sobcheye beshi ki dorkar?"`, `"Tahirpur needs boat?"`, or `"Where is medicine needed?"`. Works offline with template-based answers or with **Gemini** (`gemini-2.0-flash`) when an API key is configured.
- **Live Weather & Flood Risk Panel:** Fetches real-time temperature, current precipitation, and 24h/72h rainfall forecasts from **Open-Meteo** (with automatic `api.met.no` fallback on rate limits). Cached for 10 minutes with graceful stale-cache fallback if offline.
- **Dynamic Area Watching:** Starts with 3 default districts (`Sunamganj`, `Sylhet`, `Netrokona`), includes **30+ built-in Bangladesh districts** offline, and supports adding **any area worldwide** via the UI or `POST /api/areas` (persisted to `data/areas.json`).
- **Live Report Ingestion (Zero Restart):** Paste a social post in the UI (or `POST /api/report`) to extract district, need, and urgency automatically and drop a new pin onto the map immediately.
- **Interactive Leaflet Map & Need Filters:** Color-coded urgency pins (`critical`, `high`, `medium`) with one-click filtering by `Boat`, `Food`, `Medicine`, `Shelter`, and `Water`.

---

## Quick Start (Localhost)

```bash
cd "flood Lens"
python -m venv .venv

# Windows:
.venv\Scripts\activate
# Mac / Linux:
source .venv/bin/activate

pip install -r requirements.txt
python api.py
```

Open **http://localhost:8000** in your browser.

> **No API key required:** Leave `gemini_api_key` empty in `config.json` to use the built-in offline template engine. Add a free Gemini API key to `config.json` to enable LLM-generated responses.

---

## Evaluation

Run the 20-question multilingual evaluation harness:

```bash
python eval.py
```

**Latest Results:**

```text
20/20 passed = 100%
  en: 7/7
  bn: 7/7
  banglish: 6/6
GATE: PASS
```

*Pass bar: 16/20 (80%). A question passes when the response correctly identifies both the expected district and the expected need.*

---

## API Reference

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/health` | Health check (`{"status": "ok", "service": "floodlens"}`) |
| `GET` | `/api/live` | Current weather, 24h/72h rain, and flood risk per watched area (`?force=true` to bypass cache) |
| `POST` | `/api/refresh` | Force-refresh live weather data |
| `GET` | `/api/areas` | List all watched areas (defaults + custom) |
| `POST` | `/api/areas` | Add a new area by name (`{"name": "Kurigram"}`) |
| `GET` | `/api/map-data` | All social & live report pins for the Leaflet map |
| `GET` | `/api/flood-facts` | Sentinel-2 NDWI satellite flood statistics |
| `POST` | `/api/report` | Extract structured need from text and add a live pin (`{"text": "..."}`) |
| `POST` | `/api/ask` | Ask a question in Bangla, Banglish, or English (`{"question": "..."}`) |

---

## Project Structure

```text
flood Lens/
├── api.py                  # FastAPI server & static frontend mount
├── rag_core.py             # In-memory retrieval, confidence scoring, Gemini + offline fallback
├── live_data.py            # Open-Meteo & met.no weather fetcher, caching, geocoding
├── social_extract.py       # Rule-based Bangla/Banglish/English need & urgency extractor
├── satellite.py            # Sentinel-2 NDWI flood mask calculation + sample facts fallback
├── eval.py                 # 20-question multilingual evaluation harness
├── config.json             # Optional Gemini API key & model configuration
├── requirements.txt        # Lightweight Python dependencies
├── data/
│   ├── sample_posts.json   # 12 labelled 2024 flood posts (EN / BN / Banglish)
│   ├── flood_facts.json    # Sentinel-2 NDWI stats & FFWC / ReliefWeb reports
│   ├── areas.json          # Runtime-added watched areas
│   └── live_posts.json     # Runtime-added live social reports
└── frontend/
    ├── index.html          # Dashboard layout
    ├── app.js              # Leaflet map, live weather, filters, Q&A, report forms
    └── style.css           # Clean responsive styling
```

---

## Data Sources & Current Limitations

- **Live Weather:** Open-Meteo (primary) and `api.met.no` (fallback). Verified dry-season baseline (2026-12-09): `Sunamganj`, `Sylhet`, and `Netrokona` at `low` flood risk; 24h rainfall `>= 50 mm` or 72h rainfall `>= 80 mm` flips risk to `high`.
- **ReliefWeb & FFWC:** ReliefWeb v1 is decommissioned and v2 requires an approved `appname`; FFWC (`ffwc.gov.bd`) has no public API, so river-level bulletins are stored in `data/flood_facts.json`.
- **Satellite Imagery:** `satellite.py` includes `compute_ndwi()` for real Sentinel-2 `.tif` bands (`(Green - NIR) / (Green + NIR)`); `data/flood_facts.json` provides verified sample facts when local `.tif` files are absent.

---

## Roadmap (Phase 2)

1. Expand `data/sample_posts.json` with 200+ real 2024-flood social posts.
2. Download real Sentinel-2 tiles for Sunamganj and run `satellite.compute_ndwi()`.
3. Integrate ChromaDB in `rag_core.py` when the document corpus scales past a few hundred records.
4. Deploy the FastAPI service to Hugging Face Spaces or Render for public access.
