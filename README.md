# AutoDrive SL

Open-source, simulation-only autonomous driving research scaffold for Sri Lanka.
Phase 1 provides a mock vehicle, SQLite session persistence, FastAPI telemetry,
and a React dashboard. It does not use CARLA, SUMO, OSM, external APIs, or a
physical vehicle.

## Repository

- `apps/mobile`: reserved for Expo client
- `apps/dashboard`: React and TypeScript telemetry dashboard
- `backend`: FastAPI API, mock simulation and SQLite store
- `agents`: reserved for high-level workflows
- `perception`: reserved for simulated perception
- `planning`: reserved for deterministic planning and safety rules
- `simulation`: reserved for CARLA and SUMO adapters
- `maps`: reserved for Sri Lankan map data
- `docs`: documentation

## Requirements

Python 3.11+, Node.js 20.19+ or 22.12+, and npm. Python dependencies are
FastAPI, Uvicorn, Pydantic, pytest and HTTPX. React, React DOM, TypeScript and
Vite power the dashboard. All are free/open-source; no API key is needed.

## Start the backend

From the repository root on Windows PowerShell:

```powershell
py -3.11 -m venv .venv
.venv\Scripts\python -m pip install -r backend/requirements-dev.txt
.venv\Scripts\python -m uvicorn backend.app.main:app --reload
```

The API and interactive documentation are at `http://localhost:8000` and
`http://localhost:8000/docs`. SQLite defaults to `backend/data/sessions.sqlite3`.
Set `DATABASE_PATH` to choose another location. Copy `.env.example` values into
your shell environment if you need custom settings; the backend does not
automatically load the file.

Alternatively, run the backend with `docker compose up --build`. Compose stores
SQLite data in a named volume and still serves port 8000.

## Start the dashboard

In a second terminal:

```powershell
cd apps/dashboard
npm install
npm run dev
```

Open `http://localhost:5173`. The dashboard connects to the backend at
`http://localhost:8000` unless `VITE_API_URL` is set.

## API

`POST /api/sessions` accepts optional `start_latitude`, `start_longitude`, and
`target_speed_kmh` (greater than 0, at most 50). Defaults start in Colombo.
The response starts in `READY`. `POST /api/sessions/{id}/start` changes READY or
PAUSED to RUNNING; `/pause` changes RUNNING to PAUSED; `/stop` ends READY,
RUNNING or PAUSED sessions. Invalid transitions return HTTP 409; missing IDs
return 404; invalid input returns 422. Stopped sessions cannot restart.

`GET /api/sessions/{id}` reads the latest state. `WS /ws/sessions/{id}` sends a
typed telemetry message every second. The mock moves east at the requested
speed while RUNNING. All telemetry is marked `simulated`; perception remains
uncertain and `road_clear` remains false. No LLM outputs vehicle controls.
SQLite persists sessions across backend restarts. State names IDLE, READY,
RUNNING, PAUSED, STOPPED, ARRIVED and ERROR are defined; Phase 1 uses READY,
RUNNING, PAUSED and STOPPED.

## Test and build

```powershell
.venv\Scripts\python -m pytest backend/tests -q
cd apps/dashboard
npm run build
```

Dependency version ranges are in `backend/requirements*.txt` and the dashboard
lockfile. FastAPI, Pydantic, pytest and React use MIT licenses; Uvicorn, HTTPX,
TypeScript and Vite use permissive licenses. Review resolved versions and
transitive licenses before distributing a release.
