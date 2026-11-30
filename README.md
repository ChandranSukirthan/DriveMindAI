# DriveMindAI

## Mock journey API

This first slice runs in memory. Telemetry is labeled `simulated`; CARLA,
SUMO, maps, weather, and physical vehicle controls are not connected.
Perception starts uncertain, so the API does not report a clear road.
Emergency stop latches until a new session is created.

With Python 3.11 or newer:

```powershell
py -3.11 -m venv .venv
.venv\Scripts\python -m pip install -r backend/requirements-dev.txt
.venv\Scripts\python -m uvicorn backend.app.main:app --reload
```

Open `http://127.0.0.1:8000/docs`. Create a session with `POST /sessions`,
read it with `GET /sessions/{session_id}`, and send `start`, `stop`,
`manual_override`, or `emergency_stop` to
`POST /sessions/{session_id}/actions` as `{"action": "start"}`.
Sessions are lost when the server restarts. Run tests with:

```powershell
.venv\Scripts\python -m pytest backend/tests -q
```

FastAPI uses the MIT license; Uvicorn and HTTPX use BSD-3-Clause; pytest
uses MIT. The requirement ranges exclude new major versions. Lock exact
versions before packaging a release.

Autonomous driving & intelligent mobility platform.

## Structure

- `apps/` — Mobile (Expo + TypeScript) and Dashboard (React + MapLibre + Three.js)
- `backend/` — FastAPI server and WebSocket services
- `agents/` — LangGraph agent orchestration
- `perception/` — Object detection, tracking, lane detection, and evaluation
- `planning/` — Global routing, behavior planning, local trajectory, and safety rules
- `simulation/` — CARLA, sensors, controllers, scenarios, and SUMO
- `maps/` — OSM, OpenDRIVE, and configuration files
- `data/` — Traffic, weather, and training data
- `scripts/` — Utility and automation scripts
- `docs/` — Project documentation
