<div align="center">

# 🌊 FloodLens

### *Multilingual Disaster-Response RAG & Live Crisis Map*

[![Eval](https://img.shields.io/badge/Eval-20%2F20%20(100%25)%20PASS-2ea44f?style=for-the-badge)](eval.py)
[![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)](api.py)
[![Leaflet](https://img.shields.io/badge/Leaflet-199900?style=for-the-badge&logo=leaflet&logoColor=white)](frontend/app.js)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)](requirements.txt)
[![Offline Ready](https://img.shields.io/badge/Offline-Ready-0b3d5c?style=for-the-badge)](config.json)

**Fusing live weather, satellite flood data, Bangla social posts, and official relief reports into one real-time map.**  
Ask in **Bangla, Banglish, or English** — *which area needs boats, food, medicine, shelter, or clean water right now?*

[Quick Start](#-quick-start) • [Architecture](#-architecture) • [Evaluation](#-evaluation-100-pass) • [API](#-api-reference) • [Roadmap](#-roadmap)

</div>

---

## ✨ Why FloodLens?

During floods in Bangladesh, critical needs are scattered across **Bangla/Banglish social posts**, **satellite imagery**, **weather forecasts**, and **official bulletins**. FloodLens unifies them on a lightweight **FastAPI + Leaflet** dashboard—no Gradio, no Docker, no local LLM required.

| Capability | What It Does |
| :--- | :--- |
| 🗣️ **Multilingual RAG Q&A** | Answers queries in **English, Bangla, and Banglish** with confidence scoring (`50%` / `70%` / `90%`). Works offline via templates or with **Gemini** (`gemini-2.0-flash`). |
| 🌦️ **Live Weather & Risk** | Streams real-time temp, current rain, and 24h/72h forecasts from **Open-Meteo** (auto-fallback to `api.met.no` on rate limits), cached 10 min with stale-offline safety. |
| 📍 **Dynamic Area Watching** | Starts with `Sunamganj`, `Sylhet`, `Netrokona` + **30+ built-in Bangladesh districts** offline + worldwide Open-Meteo geocoding persisted to `data/areas.json`. |
| 🚨 **Zero-Restart Live Reports** | Paste any social post in the UI (or `POST /api/report`) to extract district, need, and urgency and drop a new pin onto the map immediately. |
| 🗺️ **Interactive Crisis Map** | Color-coded urgency pins (`critical` / `high` / `medium`) with instant filters for **Boat**, **Food**, **Medicine**, **Shelter**, and **Water**. |

---

## 🏗️ Architecture

```mermaid
flowchart LR
    A[🌦️ Open-Meteo / met.no] --> D[live_data.py]
    B[🛰️ Sentinel-2 NDWI] --> E[satellite.py]
    C[📱 Bangla / Banglish Posts] --> F[social_extract.py]
    D & E & F --> G[🧠 rag_core.py]
    G --> H[⚡ FastAPI api.py]
    H --> I[🗺️ Leaflet Dashboard]
```

---

## 🚀 Quick Start

```bash
cd "flood Lens"
python -m venv .venv

# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
python api.py
```

Open **http://localhost:8000** in your browser.

> **💡 Zero-Key Mode:** Leave `gemini_api_key` empty in `config.json` to run completely offline with the built-in template engine. Add a free Gemini API key anytime for LLM-generated answers.

---

## 📊 Evaluation (`100%` PASS)

```bash
python eval.py
```

```text
20/20 passed = 100%
  en: 7/7
  bn: 7/7
  banglish: 6/6
GATE: PASS
```

| Language | Score | Gate |
| :--- | :---: | :---: |
| **English** | `7 / 7` | ✅ |
| **Bangla** | `7 / 7` | ✅ |
| **Banglish** | `6 / 6` | ✅ |
| **Total** | **`20 / 20 (100%)`** | **PASS** *(bar: 20/20)* |

---

## 🔌 API Reference

<details>
<summary><b>Click to expand all endpoints</b></summary>

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/health` | Service health check |
| `GET` | `/api/live` | Current weather, 24h/72h rain & flood risk (`?force=true` to bypass cache) |
| `POST` | `/api/refresh` | Force-refresh live weather cache |
| `GET` | `/api/areas` | List all watched areas (defaults + custom) |
| `POST` | `/api/areas` | Add any area by name (`{"name": "Kurigram"}`) |
| `GET` | `/api/map-data` | All social & live report pins for Leaflet |
| `GET` | `/api/flood-facts` | Sentinel-2 NDWI satellite flood statistics |
| `POST` | `/api/report` | Extract structured need from text & pin to map (`{"text": "..."}`) |
| `POST` | `/api/ask` | Multilingual RAG Q&A (`{"question": "..."}`) |

</details>

---

## 📁 Project Structure

<details>
<summary><b>Click to expand file tree</b></summary>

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

</details>

---

## ⚠️ Data Sources & Limitations

- **Live Weather:** Open-Meteo (primary) + `api.met.no` (fallback). Rain `>= 50 mm` (24h) or `>= 80 mm` (72h) flips a district to `high` flood risk.
- **ReliefWeb & FFWC:** ReliefWeb v1 is decommissioned and v2 requires an approved `appname`; FFWC (`ffwc.gov.bd`) has no public API, so river-level bulletins are stored in `data/flood_facts.json`.
- **Satellite Imagery:** `satellite.py` includes `compute_ndwi()` for real Sentinel-2 `.tif` bands; `data/flood_facts.json` provides verified sample facts when local `.tif` files are absent.

---

## 🧭 Roadmap

- [ ] Expand `data/sample_posts.json` with 200+ real 2024-flood social posts
- [ ] Download real Sentinel-2 tiles for Sunamganj and run `satellite.compute_ndwi()`
- [ ] Add ChromaDB in `rag_core.py` when the corpus scales past a few hundred docs
- [ ] Deploy to Hugging Face Spaces / Render for public access
