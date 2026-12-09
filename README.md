<div align="center">

# 🌊 FloodLens

### *Public Multilingual Disaster-Response RAG & Live Crisis Map*

[![Eval](https://img.shields.io/badge/Eval-20%2F20%20(100%25)%20PASS-2ea44f?style=for-the-badge)](eval.py)
[![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)](api.py)
[![SQLite](https://img.shields.io/badge/SQLite-003B57?style=for-the-badge&logo=sqlite&logoColor=white)](db.py)
[![Leaflet](https://img.shields.io/badge/Leaflet-199900?style=for-the-badge&logo=leaflet&logoColor=white)](frontend/app.js)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)](requirements.txt)

**Fusing live weather, satellite flood data, public relief reports, and official bulletins into one real-time crisis map.**  
Anyone can report a need from their phone in **Bangla or English**, and everyone sees it on the map within seconds.

[How Anyone Uses It](#-how-anyone-uses-the-public-version) • [Quick Start](#-quick-start-localhost) • [Deploy](#-deploy-render--hugging-face-spaces) • [Evaluation](#-evaluation-100-pass) • [API](#-api-reference)

</div>

---
<img width="1356" height="645" alt="image" src="https://github.com/user-attachments/assets/b241cd10-24e5-4ec0-a2f7-ffeef134d6d5" />
<img width="237" height="422" alt="image" src="https://github.com/user-attachments/assets/c180a3c1-0d64-4ff9-875f-547633a8f8d2" />
<img width="468" height="214" alt="image" src="https://github.com/user-attachments/assets/9c8ac2f0-7762-422c-a9a0-96ac553abb4e" />

## 📱 How the New UI Works

1. **Mobile-First & Desktop Two-Column Layout:** On phones, sections stack cleanly top-to-bottom (**Header → Live Weather Cards → Map → Filter Pills → Ask Box → Report Form**). On desktop (`>= 900px`), the map and filters take the left 65% while live weather cards, Q&A, and the report form sit in the right 35%.
2. **Header & Live Pulse:** Displays `"FloodLens"` with the Bangla subtitle *"বন্যায় কোথায় কি দরকার, এখনই দেখুন"*, a pulsing green **Live** badge with `Last updated: HH:MM`, and a compact **Admin login** box.
3. **Visual Live Weather Cards:** Each watched district appears as a card with large temperature, 24-hour rainfall (`mm`), and a colour-coded risk badge (**Low** green, **Medium** amber, **High** red) — horizontally scrollable on mobile and a grid on desktop.
4. **Hero Map & Live Counts:** Shows an active summary (`"12 active needs — 4 critical"`) above the map, urgency-coloured pins with a clear legend (**Red = Critical**, **Orange = High**, **Green = Medium**), and large `44px+` pill filters with live counts (`All (12)`, `Boat (4)`, etc.).
5. **Ask FloodLens & Quick Chips:** Tap any example chip (`"Where is food needed?"`, `"Tahirpur e nouka dorkar?"`, `"What is the current state now?"`) to fill the input, then view the answer, confidence badge, and sources.
6. **Friendly Report Form:** Includes a 64-district dropdown (+ custom place input), large selectable **Need** cards, 3 large **Urgency** buttons, description, optional private phone field, and a friendly confirmation (`"Thank you! Your report is now on the map."`).

---

## 📱 How Anyone Uses the Public Version

1. **Open the public link on your phone or laptop.**
2. **See live flood status & pins:**
   - Top panel shows current temperature, rainfall (now / 24h / 72h), and flood risk (`low` / `medium` / `high`) per district.
   - Map pins are color-coded by urgency: **Red = Critical**, **Orange = High**, **Green = Medium**.
   - Map auto-refreshes every **60 seconds** (`Last updated: HH:MM`) so new reports appear for everyone without reloading.
3. **Report a need (`সাহায্য চান / Report a Need`):**
   - Pick your **District** (all 64 Bangladesh districts included) or type any place name.
   - Enter **Upazila / Village**, tap what is needed (**Boat / Food / Medicine / Shelter / Clean Water**), choose **Urgency**, and write a short **Description** (min 10 characters).
   - Optionally add your **Phone number** — it is stored privately in the database and **never shown on the public map**.
   - Tap **Submit Report / রিপোর্ট পাঠান**. Your pin appears on the map immediately for all users.
4. **Verification badges & filters:**
   - **Unconfirmed** (yellow badge): 1 report for that district + need.
   - **Confirmed** (green badge): 2 or more independent reports for the same district + need within 24 hours.
   - Filter pins by **Need** (`Boat`, `Food`, `Medicine`, `Shelter`, `Clean Water`) and **Status** (`All`, `Confirmed`, `Unconfirmed`).
5. **Resolve, Archive, or Delete reports:**
   - **Mark as Delivered / Resolved:** Click any live pin on the map and click **Mark as Delivered / Resolved** (after confirming). The pin disappears from the active map immediately and moves to the **Resolved / Archive** tab. Resolved reports are also excluded from `/api/ask` current-need answers.
   - **48h / 72h Auto-Expiry:** Active reports older than 48 hours fade on the map and ask *"Still needed?"* (**Yes, still needed** extends 48h; **No, resolved** archives it). Reports unconfirmed after 72 hours auto-archive on the next map refresh.
   - **Admin Delete (fake/wrong reports):** Enter `admin_password` from `config.json` (default `"change-me"` — change it before deploying) in the **Admin login** box in the header. **Delete** buttons will appear in popups (stored in memory only, never `localStorage`).
6. **Ask questions in Bangla, Banglish, or English:**
   - Example: `"Sunamganj e ekhon sobcheye beshi ki dorkar?"`, `"Tahirpur needs boat?"`, `"What is the current state in Sunamganj now?"`.

---

## 🏗️ Architecture

```mermaid
flowchart LR
    A[🌦️ Open-Meteo / met.no] --> D[live_data.py]
    B[🛰️ Sentinel-2 NDWI] --> E[satellite.py]
    C[📱 Public Report Form] --> F[(SQLite floodlens.db)]
    D & E & F --> G[🧠 rag_core.py]
    G --> H[⚡ FastAPI api.py]
    H --> I[🗺️ Leaflet Dashboard]
```

- **Shared Database (`floodlens.db`):** Built-in Python `sqlite3` stores `reports` and custom `areas` (auto-migrating `data/live_posts.json` and `data/areas.json` on first startup without deleting them). `data/sample_posts.json` and `data/flood_facts.json` remain read-only historical baselines.
- **Spam & Privacy Guard:** Max 5 reports per IP per hour, minimum 10-character descriptions, and `phone_private` is stripped from all public API responses.

---

## 🚀 Quick Start (Localhost)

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

## 🛡️ Admin Panel (`/admin`)

A separate moderation dashboard is available at **`http://localhost:8000/admin`** (normal users on `/` never see admin controls):

1. **Login:** Enter `admin_password` from `config.json` (or `ADMIN_PASSWORD` env var) and click **Login as Admin**. The token is kept in memory only and sent via `X-Admin-Password`.
2. **Validate / Reject Reports:** New public reports start as **Pending** and stay hidden from the public map until an admin marks them **Valid**. Click **Invalid** to reject with a reason (`Duplicate`, `Fake`, `Wrong location`, `Not a flood need`, `Other`) and optional note.
3. **Resolve, Edit, Delete & Merge Duplicates:**
   - **Resolve** moves fulfilled reports to the archive and removes them from the public map.
   - **Edit** corrects district, upazila, need, or urgency.
   - **Merge duplicates** combines 2+ reports for the same district + need within 24h into one primary report.
   - **Bulk actions** let you approve, reject, or resolve multiple checked rows at once.
4. **Areas, Announcements, Spam Control & CSV Export:**
   - Add or remove watched areas, publish a public alert banner (`POST /api/admin/announcement`), block/unblock abusive phones or IPs, export **Today's** or **All** reports as CSV (`/api/admin/export`), and review the last 20 actions in the **Audit Log** (`data/admin_log.json`).

---

## 🌐 Deploy (Render & Hugging Face Spaces)

### Option A: Render (Free Tier)
1. Push this repository to GitHub.
2. Go to [Render](https://render.com) → **New +** → **Web Service** → connect your repo.
3. Configure:
   - **Runtime:** `Python 3`
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `uvicorn api:app --host 0.0.0.0 --port $PORT` (or leave default, `Procfile` is included).
4. Click **Create Web Service**. Render injects `PORT` automatically and serves your public URL.

### Option B: Hugging Face Spaces
1. Create a new Space on [Hugging Face Spaces](https://huggingface.co/spaces) and push all project files (`api.py`, `db.py`, `rag_core.py`, `live_data.py`, `satellite.py`, `social_extract.py`, `requirements.txt`, `config.json`, `Procfile`, `data/`, `frontend/`).
2. In your Space **Settings → Variables**, set `PORT=7860` (Hugging Face Spaces exposes port `7860` by default).
3. Use the start command from `Procfile`:
   ```bash
   uvicorn api:app --host 0.0.0.0 --port 7860
   ```
   `api.py` automatically reads `PORT` from the environment and binds to `0.0.0.0`.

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

---

## 🔌 API Reference

<details>
<summary><b>Click to expand all endpoints</b></summary>

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/health` | Service health check |
| `GET` | `/api/live` | Current weather, 24h/72h rain & flood risk (`?force=true` to bypass cache) |
| `POST` | `/api/refresh` | Force-refresh live weather cache |
| `GET` | `/api/areas` | List all watched areas (defaults + SQLite custom areas) |
| `POST` | `/api/areas` | Add any area by name (`{"name": "Kurigram"}`) |
| `GET` | `/api/map-data` | Public pins with status (`Confirmed`/`Unconfirmed`), never includes phone numbers |
| `GET` | `/api/flood-facts` | Sentinel-2 NDWI satellite flood statistics |
| `POST` | `/api/report` | Submit structured public report (`district`, `upazila`, `need`, `urgency`, `description`, `phone_private`) |
| `POST` | `/api/report/{id}/resolve` | Mark a report as resolved (`{"by": "reporter"}`) and move to archive |
| `POST` | `/api/report/{id}/extend` | Extend a 48h+ active report for another 48 hours |
| `DELETE` | `/api/report/{id}` | Admin-only soft delete (`X-Admin-Password` header or body `password`) |
| `GET` | `/api/reports/archive` | List all resolved reports, newest first |
| `POST` | `/api/admin/login` | Verify admin password against `config.json` |
| `POST` | `/api/ask` | Multilingual RAG Q&A (`{"question": "..."}`) |

</details>

---

## 🤝 Contributing

Anyone is welcome to contribute to **FloodLens**!  
Fork the repo, make your changes, and open a **Pull Request (PR)** — all improvements, bug fixes, Bangla translations, and ideas are appreciated.

