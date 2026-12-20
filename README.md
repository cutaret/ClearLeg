# ClearLeg — North India Winter Fog Travel & Connection Advisor

ClearLeg helps travelers across **29 Indian cities** decide **whether to wait, switch, or rebook** during winter radiation fog—up to **7 days ahead**—across **Flights, Trains (IRCTC), Cars/Cabs, and 2-Wheeler** trips (both direct 1-stop journeys and 2-stop multi-modal connections).

- **Live Web App:** [https://clearleg.vercel.app](https://clearleg.vercel.app/)
- **Live API Health:** [https://clearleg.onrender.com/fog-status](https://clearleg.onrender.com/fog-status) _(free tier may take ~30–50s to wake on first request)_
- **Demo Video (< 3 min):** https://youtu.be/<your-video-id>
- **Repository:** [github.com/cutaret/ClearLeg](https://github.com/cutaret/ClearLeg)

---

## Why ClearLeg?

During North India's December–January fog waves (such as the Dec 17–18, 2026 event with `100 m` visibility in Lucknow and Amritsar), travelers rarely know whether an incoming delay will break an onward Shatabdi/Vande Bharat train or connecting flight—or whether an early-morning highway ride is safe. Standard weather apps show raw visibility numbers without translating them into arrival-time odds, rebooking economics, or verified backup plans.

---

## Key Features

- **Consumer-First Split-Screen Advisor:** Natural-language trip parsing, 1-stop direct vs. 2-stop connection builder, multi-modal support (Flight, Train, Car/Cab, 2-Wheeler), and plain-English verdicts (`Clear / Looking Safe`, `Monitor Closely`, `Rebook Now`).
- **Interactive 3D India Fog Map:** Built with **MapLibre GL JS**, showing raised 3D visibility pillars across 29 Indian airports, curved flight/ground corridors, instant city jump search, and collision-free labeling.
- **7-Day Fog Forecast Scrubber:** Combines live **NOAA AviationWeather METARs** (today) with batched **Open-Meteo 7-day hourly visibility, dew-point spread, and wind forecasts** (days 0–6) plus transparent forecast confidence badges.
- **Archived Dec 17–18, 2026 Fog Wave Replay:** One-click replay of real severe fog telemetry so anyone can test extreme `100 m` visibility disruptions any day of the year.
- **Correlated Monte Carlo Solver (5,000 trials):** Models coupled mesoscale hub fog shocks (`Z_fog`) across Leg 1 delay, ground transfer friction, and Leg 2 departure delay, paired with an expected-regret switching rule and counterfactual backup ranker.
- **Verifiable AWS Guardrails (`Engine (AWS)` tab):**
  - **AWS Strands Agents:** Tool-grounded natural-language itinerary parsing and contingency brief generation with live `@tool` execution traces.
  - **AWS Cedar Policy Engine (`policies/clearleg.cedar`):** Deterministic authorization gate blocking alerts on stale telemetry or duplicate dispatches, with live red-team toggles (`Test Stale METAR`, `Test Duplicate Alert`).
  - **Durable Watchdog State Machine (`statemachine/watchdog.asl.json` & `template.yaml`):** 3-step idempotency proof mirroring AWS Step Functions + DynamoDB single-alert locking.

---

## Architecture

```text
[React + Vite + MapLibre 3D + Lenis]  (Vercel)
                 │ HTTPS JSON
                 ▼
[FastAPI Backend / AWS SAM Parity]    (Render Docker)
  ├── Live Weather: NOAA AviationWeather METAR API (29 Indian ICAO hubs)
  ├── 7-Day Hourly: Open-Meteo Forecast API (visibility, temp, dew point, wind, WMO)
  ├── Historical Replay: Archived Dec 17–18, 2026 NOAA fog wave dataset
  ├── Correlated Monte Carlo Engine + Counterfactual Backup Ranker (5,000 trials)
  ├── AWS Strands Agents (@tool-grounded parser & contingency briefs)
  └── AWS Cedar Authorization Gate (clearleg.cedar) + 3-Step Watchdog Idempotency
```

---

## Local Development Setup

### Prerequisites

- Python 3.11+
- Node.js 18+

### 1. Backend (FastAPI)

```bash
python -m venv .venv
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate

pip install -r requirements.txt
pytest -v
uvicorn backend.local_server:app --host 127.0.0.1 --port 8001
```

_(Optional: set AWS Bedrock credentials in your local environment to run live Bedrock-backed Strands briefs; without credentials, deterministic grounded fallbacks remain active.)_

### 2. Frontend (React + Vite)

```bash
cd frontend
npm install
# Optional: create frontend/.env.local with VITE_API_BASE=[http://127.0.0.1:8001](http://127.0.0.1:8001)
npm run dev
```

Open `http://localhost:5173`.

---

## AI Tools & Third-Party Credits / Licenses

### AI Coding & Development Assistance

- **Google Gemini** was used as an AI coding and architecture collaborator for UI/UX redesign, MapLibre GL JS 3D integration, Open-Meteo 7-day forecast wiring, and debugging.
- **AWS Strands Agents** (with Amazon Bedrock / grounded tool execution) powers runtime natural-language itinerary parsing and contingency summaries inside the application.

### Third-Party Data Sources & Open-Source Libraries

- **NOAA AviationWeather Center (METAR/TAF API):** U.S. Government public-domain aviation weather observations (`aviationweather.gov`).
- **Open-Meteo Weather Forecast API:** Licensed under **CC BY 4.0** (`open-meteo.com`) for 7-day hourly visibility, temperature, dew point, and wind forecasts.
- **MapLibre GL JS:** **BSD-3-Clause** open-source WebGL map rendering engine.
- **CARTO Positron Basemap & OpenStreetMap:** Map tiles by **CARTO** (CC BY 3.0) with map data © **OpenStreetMap contributors** (ODbL).
- **AWS Cedar (`cedarpy`):** **Apache-2.0** authorization policy language and evaluation engine.
- **AWS Strands Agents SDK:** **Apache-2.0**.
- **Lenis Smooth Scroll:** **MIT** license.
- **FastAPI, React, Vite:** **MIT** licenses.
