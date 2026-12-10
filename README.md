<div align="center">

# 🌊 FloodLens

### Public, Multilingual Disaster-Response RAG & Live Crisis Map

[![Evaluation](https://img.shields.io/badge/Evaluation-20%2F20%20PASS-2ea44f?style=for-the-badge)](eval.py)
[![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)](api.py)
[![SQLite](https://img.shields.io/badge/SQLite-003B57?style=for-the-badge&logo=sqlite&logoColor=white)](db.py)
[![Leaflet](https://img.shields.io/badge/Leaflet-199900?style=for-the-badge&logo=leaflet&logoColor=white)](frontend/app.js)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)](requirements.txt)

**Fusing live weather, satellite flood data, public relief reports, and official bulletins into one real-time crisis map.**

Anyone can report a need from a phone in **Bangla or English**, and everyone sees it on the map within seconds.

<sub>“বন্যায় কোথায় কি দরকার, এখনই দেখুন”</sub>

[Overview](#-overview) · [Interface](#-interface) · [Getting Started](#-quick-start) · [Deployment](#-deployment) · [API](#-api-reference)

---

<img width="1356" height="645" alt="FloodLens Desktop Dashboard" src="https://github.com/user-attachments/assets/b241cd10-24e5-4ec0-a2f7-ffeef134d6d5">

</div>

## 🌍 Overview

**FloodLens** is a public crisis-management platform designed for fast, accessible flood reporting and verified disaster information across Bangladesh.

It combines:

- Real-time weather and rainfall observations
- Sentinel-2 satellite flood indicators
- Public community reports
- Official flood bulletins
- Multilingual retrieval-augmented question answering

> 📱 Reports can be submitted from mobile or desktop in English, Bangla, or Banglish.

---

## ✨ Interface

<table>
<tr>
<td width="50%" valign="top">

### Live Situation Dashboard

- District-level weather cards
- Temperature and 24/72-hour rainfall
- Low, medium, and high flood-risk levels
- Live community report counts
- 60-second automatic map refresh

</td>
<td width="50%" valign="top">

### Interactive Crisis Map

- Urgency-coloured map pins
- Need and status filtering
- Confirmed and unconfirmed report labels
- One-click report resolution
- Public archive for delivered assistance

</td>
</tr>
<tr>
<td width="50%" valign="top">

### Multilingual Assistant

- Ask in English
- Ask in Bangla
- Ask in Banglish
- Quick-question suggestions
- Context-based answers

</td>
<td width="50%" valign="top">

### Accessible Reporting

- All 64 Bangladesh districts
- Boat, food, medicine, shelter, and clean-water options
- Three urgency levels
- Minimum description length validation
- Optional private contact number

</td>
</tr>
</table>

<div align="center">

<img width="237" alt="FloodLens Mobile Interface" src="https://github.com/user-attachments/assets/c180a3c1-0d64-4ff9-875f-547633a8f8d2">
<img width="468" alt="FloodLens Interface Details" src="https://github.com/user-attachments/assets/9c8ac2f0-7762-422c-a9a0-96ac553abb4e">

</div>

---

## 📱 Public Usage

### 1. Open the application

Open the public link from a phone or laptop.

### 2. Review the live situation

The dashboard displays:

- Current temperature
- Rainfall for the present, 24-hour, and 72-hour periods
- Flood risk: **low**, **medium**, or **high**
- The latest community reports
- The timestamp of the latest refresh

| Indicator | Meaning |
|:---:|---|
| 🔴 | Critical |
| 🟠 | High |
| 🟢 | Medium |

### 3. Submit a need

Choose **সাহায্য চান / Report a Need**, then:

1. Select a district or enter a custom place name.
2. Enter the upazila or village.
3. Select the required assistance.
4. Choose the urgency level.
5. Provide a description with at least 10 characters.
6. Optionally enter a private phone number.

The report becomes available to public map users immediately after submission.

### 4. Understand report verification

| Badge | Meaning |
|---|---|
| 🟡 Unconfirmed | One report for the district and need |
| 🟢 Confirmed | Two or more independent reports for the same district and need within 24 hours |

### 5. Filter live reports

Reports can be filtered by:

- **Need:** Boat, Food, Medicine, Shelter, Clean Water
- **Status:** All, Confirmed, Unconfirmed

### 6. Resolve or archive an assistance request

- Open a map pin.
- Select **Mark as Delivered / Resolved**.
- Confirm the action.
- The request disappears from the active map and appears in the archive.

Reports older than 48 hours ask for confirmation:

- **Yes, still needed** extends the report for another 48 hours.
- **No, resolved** archives the report.
- Unconfirmed reports expire after 72 hours.
- Admins can permanently delete duplicate or invalid reports.

### 7. Ask in your preferred language

Examples:

- “Sunamganj e ekhon sobcheye beshi ki dorkar?”
- “Tahirpur needs boat?”
- “What is the current state in Sunamganj now?”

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

| Component | Responsibility |
|---|---|
| `live_data.py` | Retrieves and caches live weather and rainfall data |
| `satellite.py` | Processes Sentinel-2 NDWI flood indicators |
| `db.py` | Stores reports and custom areas in SQLite |
| `rag_core.py` | Builds multilingual retrieval-augmented responses |
| `api.py` | Provides the FastAPI application and public/admin endpoints |
| `frontend/app.js` | Runs the interactive dashboard and live map |

### Data and privacy

- **Shared database:** `floodlens.db` stores reports and custom areas.
- **Automatic migration:** Existing JSON data is imported at first startup without deleting the original files.
- **Spam protection:** Maximum of five reports per IP per hour.
- **Validation:** Descriptions must contain at least 10 characters.
- **Privacy:** `phone_private` is excluded from all public API responses.

---

## 🚀 Quick Start

### Localhost

```bash
cd "flood Lens"
python -m venv .venv
```

#### Windows

```bash
.venv\Scripts\activate
```

#### macOS / Linux

```bash
source .venv/bin/activate
```

#### Install and run

```bash
pip install -r requirements.txt
python api.py
```

Open:

```text
http://localhost:8000
```

> **Zero-Key Mode:** Leave `gemini_api_key` empty in `config.json` to use the built-in template engine completely offline. A Gemini API key can be added later for LLM-generated answers.

---

## 🛡️ Admin Panel

A separate moderation dashboard is available at:

```text
http://localhost:8000/admin
```

Normal users never see administrative controls on `/`.

### Authentication

1. Enter the password from `config.json`.
2. Alternatively, set the `ADMIN_PASSWORD` environment variable.
3. The token remains in memory and is sent using the `X-Admin-Password` header.

### Moderation tools

- Validate or reject submitted reports
- Resolve fulfilled requests
- Edit district, upazila, need, or urgency
- Merge duplicate reports
- Perform bulk approval, rejection, and resolution
- Add or remove watched areas
- Publish public announcements
- Block or unblock abusive phones and IP addresses
- Export today’s reports or all reports as CSV
- Review archived reports

> ⚠️ Change the default `"change-me"` administrator password before deploying publicly.

---

## 🌐 Deployment

### Option A — Render

1. Push the repository to GitHub.
2. Open **Render** and select **New + → Web Service**.
3. Connect the FloodLens repository.
4. Configure:

```text
Runtime:        Python 3
Build Command:  pip install -r requirements.txt
Start Command:  uvicorn api:app --host 0.0.0.0 --port $PORT
```

Render injects `PORT` automatically and publishes a public service URL.

### Option B — Hugging Face Spaces

1. Create a new Hugging Face Space.
2. Push the project files:
   - `api.py`
   - `db.py`
   - `rag_core.py`
   - `live_data.py`
   - `satellite.py`
   - `social_extract.py`
   - `requirements.txt`
3. Set:

```text
PORT=7860
```

4. Start the service with:

```bash
uvicorn api:app --host 0.0.0.0 --port 7860
```

`api.py` automatically reads `PORT` from the environment and binds to `0.0.0.0`.

---

## 🧪 Evaluation

Run the complete test suite:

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
<summary><b>View all endpoints</b></summary>

| Method | Endpoint | Description |
|:---|:---|:---|
| `GET` | `/health` | Service health check |
| `GET` | `/api/live` | Live weather, rainfall, and flood risk |
| `POST` | `/api/refresh` | Force-refresh live weather cache |
| `GET` | `/api/areas` | List watched and custom areas |
| `POST` | `/api/areas` | Add a watched area |
| `GET` | `/api/map-data` | Public map reports without phone numbers |
| `GET` | `/api/flood-facts` | Satellite flood statistics |
| `POST` | `/api/report` | Submit a structured public report |
| `POST` | `/api/report/{id}/resolve` | Resolve and archive a report |
| `POST` | `/api/report/{id}/extend` | Extend a report for another 48 hours |
| `DELETE` | `/api/report/{id}` | Admin-only soft deletion |
| `GET` | `/api/reports/archive` | List resolved reports |
| `POST` | `/api/admin/login` | Verify the administrator password |
| `POST` | `/api/ask` | Submit a multilingual RAG question |

</details>

---

## 🤝 Contributing

Anyone is welcome to contribute to **FloodLens**.

Fork the repository, make improvements, and open a pull request. Contributions may include:

- Bug fixes
- Feature improvements
- Documentation updates
- Bangla translations
- Accessibility enhancements
- Disaster-response integrations
-whatever it is , i am open to get Pr
