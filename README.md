# AutoDrive SL

Open-source, simulation-only autonomous driving research scaffold for Sri Lanka.
The platform provides a mock vehicle, SQLite session persistence, FastAPI
telemetry, and a React/MapLibre dashboard. Optional local OSRM routing uses a
Sri Lanka OpenStreetMap extract. CARLA, SUMO, and physical vehicle controls
are not connected.

## Repository

- `apps/mobile`: reserved for Expo client
- `apps/dashboard`: React, TypeScript and MapLibre dashboard
- `backend`: FastAPI API, mock simulation and SQLite store
- `agents`: reserved for high-level workflows
- `perception`: reserved for simulated perception
- `planning`: reserved for deterministic planning and safety rules
- `simulation`: CARLA 0.9.16 and mock adapters, sensor models, waypoint PID; SUMO reserved
- `maps`: optional local Sri Lankan OSM extracts (generated data ignored by Git)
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
`http://localhost:8000` unless `VITE_API_URL` is set. The default Colombo
center and zoom can be changed with `VITE_MAP_CENTER_LAT`,
`VITE_MAP_CENTER_LON`, and `VITE_MAP_ZOOM`. The default tile source is the
public OpenStreetMap service for small-scale development only. Set
`VITE_TILE_URL` and `VITE_TILE_ATTRIBUTION` to a tile service you operate or
have permission to use for deployment. See [map data and attribution](docs/maps.md).

## API

`POST /api/sessions` accepts optional `start_latitude`, `start_longitude`, and
`target_speed_kmh` (greater than 0, at most 50). Defaults start in Colombo.
The response starts in `READY`. `POST /api/sessions/{id}/start` changes READY or
PAUSED to RUNNING; `/pause` changes RUNNING to PAUSED; `/stop` ends READY,
RUNNING or PAUSED sessions. Invalid transitions return HTTP 409; missing IDs
return 404; invalid input returns 422. Stopped sessions cannot restart.

`GET /api/sessions/{id}` reads the latest state. `WS /ws/sessions/{id}` sends a
typed telemetry message every second. Without a planned route, the mock moves
east; with a planned route, it follows the route polyline and enters ARRIVED at
the end. All telemetry is marked `simulated`; perception remains
uncertain and `road_clear` remains false. No LLM outputs vehicle controls.
SQLite persists sessions across backend restarts. State names IDLE, READY,
RUNNING, PAUSED, STOPPED, ARRIVED and ERROR are defined.

## Map and navigation

`GET /api/locations/search?q=Colombo` searches the offline mock geocoder.
`POST /api/routes/plan` accepts `session_id`, `destination_latitude`, and
`destination_longitude` while a session is READY or PAUSED. The destination
must be in the Sri Lankan routing region. `GET /api/routes/{route_id}` returns
geometry in `[longitude, latitude]` order, total and remaining distance and
duration. The dashboard follows telemetry GPS updates and displays ARRIVED.

The default mock router returns a **synthetic straight line**, with
`road_validated=false`. Set `ROUTING_PROVIDER=osrm` and `OSRM_URL` for a real
road route from your own OSRM instance. When OSRM is unavailable, the API
returns 503; when no road route is found, it returns 404. There is no automatic
fallback that could label a synthetic line as a valid road route.

To build an optional small Colombo OSRM graph, install Docker and `osmium`,
then run `./scripts/prepare-osrm.ps1` in PowerShell. This downloads the full
Geofabrik Sri Lanka PBF once, crops a Colombo test region, and preprocesses it
with OSRM's car profile and driving-side index. Run
`docker compose --profile osrm up --build` with `ROUTING_PROVIDER=osrm` set in
the shell (or `.env`) to enable local routing inside Compose. For a host-run
backend, set `OSRM_URL=http://localhost:5000`. The test bounding box can be
changed with `-BoundingBox 'west,south,east,north'`. More details and source
links are in [docs/maps.md](docs/maps.md).

## CARLA simulator (optional)

The default backend remains in mock mode. To run a CARLA 0.9.16 server and
matching Python client, follow [docs/carla.md](docs/carla.md). The simulator
API supports connect, world load, spawn, manual control, waypoint PID, and
emergency stop. Simulator pose, velocity, GNSS, IMU, and camera frame IDs are
included in `WS /ws/sessions/{id}` telemetry after a vehicle is spawned.

## Test and build

```powershell
.venv\Scripts\python -m pytest backend/tests -q
cd apps/dashboard
npm test
npm run build
```

Dependency version ranges are in `backend/requirements*.txt` and the dashboard
lockfile. FastAPI, Pydantic, pytest and React use MIT licenses; Uvicorn, HTTPX,
TypeScript and Vite use permissive licenses. Review resolved versions and
transitive licenses before distributing a release.
