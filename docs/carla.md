# CARLA 0.9.16 integration

This module controls **only simulated CARLA actors**. No physical vehicle
interface exists. The CARLA Python module is absent from the base requirements;
the backend starts in mock mode without it. On this development machine, neither
Python 3.11 nor 3.14 had CARLA installed when the integration was written.

## Installation and launch

Use the [CARLA 0.9.16 package and installation guide](https://carla.readthedocs.io/en/0.9.16/start_quickstart/).
Install the matching 0.9.16 Python wheel in the backend environment, then
start the packaged CARLA server:

```powershell
.venv\Scripts\python -m pip install -r backend/requirements-carla.txt
# In the extracted CARLA 0.9.16 package directory:
.\CarlaUE4.exe
```

In another PowerShell terminal at the repository root:

```powershell
$env:SIMULATOR_MODE = 'carla'
$env:CARLA_HOST = 'localhost'
$env:CARLA_PORT = '2000'
$env:SIMULATION_FIXED_DELTA_SECONDS = '0.05'
.venv\Scripts\python -m uvicorn backend.app.main:app --reload
```

The client and server versions are checked at connect; both must begin with
`0.9.16`. CARLA 1.0 is a different Unreal Engine generation, so the optional
dependency is pinned. See the [CARLA API](https://carla.readthedocs.io/en/0.9.16/python_api/)
for the client, world, actor, sensor and control methods used here. CARLA code
is MIT licensed; CARLA assets have separate CC-BY terms, as listed in the
[project license information](https://github.com/carla-simulator/carla#licenses).

## API sequence

Create a normal session with `POST /api/sessions`, then use its ID:

```text
POST /api/simulator/connect             {"session_id":"..."}
POST /api/simulator/load-world          {"name":"Town01"}  # optional
POST /api/simulator/spawn               {"blueprint_id":"vehicle.tesla.model3","spawn_index":0}
POST /api/sessions/{id}/start
POST /api/simulator/control             {"throttle":0.3,"steer":0,"brake":0}
POST /api/simulator/follow-waypoints    {"waypoints":[{"x":20,"y":0,"target_speed_kmh":20}]}
POST /api/simulator/emergency-stop
POST /api/simulator/disconnect
```

Only one session owns a simulator vehicle at a time. Manual control replaces
waypoint PID. The waypoint coordinates are **CARLA world metres**; OSRM
longitude/latitude routes are not automatically converted into CARLA waypoints.
The packaged CARLA Town maps are not Sri Lankan maps; their GNSS values should
not be treated as Colombo GPS. A georeferenced Sri Lankan CARLA world and an
explicit OSRM-to-CARLA coordinate transform are required before combining
those routes and simulator positions.
Controls are validated and deterministic. An LLM never emits steering,
throttle or braking. Emergency stop latches until a vehicle is respawned.
Pausing applies full brake and handbrake; stopping invokes emergency stop.

Use `GET /api/simulator/status` for the current snapshot. The normal
`WS /ws/sessions/{id}` payload adds a `simulator` object containing source,
world, frame, transform, velocity, speed, GNSS, IMU, camera frame IDs, and
control mode. Cameras are attached and their latest frame IDs are retained;
image bytes are not sent through this WebSocket. Missing GNSS or IMU remains
null. Perception remains uncertain and `road_clear` remains false.

## Timing and cleanup

The adapter enables synchronous mode and `fixed_delta_seconds` while connected.
The tick loop runs in its own thread, so the FastAPI event loop never waits for
`world.tick()`. The configured delta must be between 0.01 and 0.1 seconds,
consistent with CARLA's [synchrony and physics timestep guidance](https://carla.readthedocs.io/en/0.9.16/adv_synchrony_timestep/).
Only one client should tick a synchronous world. On disconnect or backend
shutdown, sensors stop and are destroyed before the vehicle; original world
settings are restored. Loading a CARLA world destroys actors in the previous
world, so use a dedicated simulation instance.

Mock mode uses the same control and telemetry contracts. Leave
`SIMULATOR_MODE=mock`, then connect and spawn through the same endpoints. The
mock provides synthetic pose, velocity, GNSS and camera frame IDs. It does not
represent validated road or perception data.
