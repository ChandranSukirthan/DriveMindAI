"""Phase 1 simulation-only FastAPI application."""

import asyncio
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from .models.session import CreateSession, Session, SessionState, Telemetry
from .models.navigation import Location, Route, RoutePlanRequest
from .services.navigation import (Geocoder, MockGeocoder, MockRouter, NoRouteError,
                                  OsrmRouter, Router, RoutingUnavailable)
from .services.sessions import InvalidTransition, SessionStore
from .services.simulator_runtime import SimulatorRuntime
from simulation.adapter import SimulatorAdapter
from simulation.carla_client.adapter import CarlaUnavailable
from simulation.controllers.pid import WaypointPlan
from simulation.models import Control, SimulatorConfig, SimulatorTelemetry


def create_app(db_path: str | None = None, router: Router | None = None,
               geocoder: Geocoder | None = None, simulator_mode: str | None = None,
               simulator_adapter: SimulatorAdapter | None = None) -> FastAPI:
    store = SessionStore(db_path or os.getenv("DATABASE_PATH", "backend/data/sessions.sqlite3"))
    route_provider = router or (OsrmRouter(os.getenv("OSRM_URL", "http://localhost:5000"))
        if os.getenv("ROUTING_PROVIDER", "mock") == "osrm" else MockRouter())
    location_provider = geocoder or MockGeocoder()
    config = SimulatorConfig(
        host=os.getenv("CARLA_HOST", "localhost"), port=int(os.getenv("CARLA_PORT", "2000")),
        timeout_seconds=float(os.getenv("CARLA_TIMEOUT_SECONDS", "5")),
        fixed_delta_seconds=float(os.getenv("SIMULATION_FIXED_DELTA_SECONDS", "0.05")),
        sensor_tick_seconds=float(os.getenv("CARLA_SENSOR_TICK_SECONDS", "0.1")))
    runtime = SimulatorRuntime(store, simulator_mode or os.getenv("SIMULATOR_MODE", "mock"),
                               config, simulator_adapter)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        async def simulate() -> None:
            while True:
                await asyncio.sleep(1)
                store.advance(1, {runtime.session_id} if runtime.session_id else None)

        task = asyncio.create_task(simulate())
        try:
            yield
        finally:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
            await asyncio.to_thread(runtime.disconnect)
            store.close()

    app = FastAPI(title="AutoDrive SL", version="0.1.0", lifespan=lifespan)
    app.add_middleware(CORSMiddleware,
        allow_origins=os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(","),
        allow_credentials=False, allow_methods=["GET", "POST"], allow_headers=["Content-Type"])

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/api/locations/search", response_model=list[Location])
    def search_locations(q: str = Query(min_length=2, max_length=80)) -> list[Location]:
        return location_provider.search(q.strip())[:20]

    @app.post("/api/routes/plan", response_model=Route, status_code=201)
    def plan_route(request: RoutePlanRequest) -> Route:
        session = store.get(request.session_id)
        if session is None:
            raise HTTPException(404, "Session not found")
        if session.state not in {SessionState.READY, SessionState.PAUSED}:
            raise HTTPException(409, "Plan a route before starting or while paused")
        if not (5.7 <= session.latitude <= 10.1 and 79.5 <= session.longitude <= 82.2):
            raise HTTPException(422, "Session start is outside the Sri Lanka routing region")
        try:
            destination = (request.destination_longitude, request.destination_latitude)
            result = route_provider.plan((session.longitude, session.latitude), destination)
        except NoRouteError as exc:
            raise HTTPException(404, str(exc)) from exc
        except RoutingUnavailable as exc:
            raise HTTPException(503, str(exc)) from exc
        return store.save_route(session.id, destination, result)

    @app.get("/api/routes/{route_id}", response_model=Route)
    def get_route(route_id: str) -> Route:
        route = store.get_route(route_id)
        if route is None:
            raise HTTPException(404, "Route not found")
        return route

    @app.post("/api/sessions", response_model=Session, status_code=201)
    def create_session(request: CreateSession) -> Session:
        return store.create(request)

    @app.get("/api/sessions/{session_id}", response_model=Session)
    def get_session(session_id: str) -> Session:
        session = store.get(session_id)
        if session is None:
            raise HTTPException(404, "Session not found")
        return session

    def action(session_id: str, name: str) -> Session:
        try:
            session = store.transition(session_id, name)
        except InvalidTransition as exc:
            raise HTTPException(409, str(exc)) from exc
        if session is None:
            raise HTTPException(404, "Session not found")
        return session

    @app.post("/api/sessions/{session_id}/start", response_model=Session)
    def start(session_id: str) -> Session:
        return action(session_id, "start")

    @app.post("/api/sessions/{session_id}/pause", response_model=Session)
    def pause(session_id: str) -> Session:
        session = action(session_id, "pause")
        if runtime.session_id == session_id:
            runtime.pause()
        return session

    @app.post("/api/sessions/{session_id}/stop", response_model=Session)
    def stop(session_id: str) -> Session:
        session = action(session_id, "stop")
        if runtime.session_id == session_id:
            runtime.emergency_stop()
        return session

    class ConnectRequest(BaseModel):
        session_id: str

    class WorldRequest(BaseModel):
        name: str = Field(min_length=1, max_length=100)

    class SpawnRequest(BaseModel):
        blueprint_id: str = Field(default="vehicle.tesla.model3", min_length=1, max_length=100)
        spawn_index: int = Field(default=0, ge=0)

    def simulator_call(callback):
        try:
            return callback()
        except LookupError as exc:
            raise HTTPException(404, str(exc)) from exc
        except CarlaUnavailable as exc:
            raise HTTPException(503, str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(409, str(exc)) from exc

    @app.post("/api/simulator/connect")
    def connect_simulator(request: ConnectRequest) -> dict:
        simulator_call(lambda: runtime.connect(request.session_id))
        return {"mode": runtime.mode, "session_id": runtime.session_id}

    @app.post("/api/simulator/load-world")
    def load_simulator_world(request: WorldRequest) -> dict:
        simulator_call(lambda: runtime.load_world(request.name))
        return {"world": request.name}

    @app.post("/api/simulator/spawn")
    def spawn_simulator_vehicle(request: SpawnRequest) -> dict:
        simulator_call(lambda: runtime.spawn(request.blueprint_id, request.spawn_index))
        return {"status": "spawned"}

    @app.post("/api/simulator/control")
    def manual_control(request: Control) -> dict:
        simulator_call(lambda: runtime.manual_control(request))
        return {"control_mode": "manual"}

    @app.post("/api/simulator/follow-waypoints")
    def follow_waypoints(request: WaypointPlan) -> dict:
        simulator_call(lambda: runtime.follow_waypoints(request.waypoints))
        return {"control_mode": "waypoint_pid"}

    @app.post("/api/simulator/emergency-stop")
    def emergency_stop() -> dict:
        simulator_call(runtime.emergency_stop)
        return {"status": "emergency_stopped"}

    @app.post("/api/simulator/disconnect")
    def disconnect_simulator() -> dict:
        simulator_call(runtime.disconnect)
        return {"status": "disconnected"}

    @app.get("/api/simulator/status")
    def simulator_status() -> dict:
        return {"mode": runtime.mode, "session_id": runtime.session_id,
                "telemetry": runtime.snapshot(runtime.session_id) if runtime.session_id else None}

    @app.websocket("/ws/sessions/{session_id}")
    async def telemetry(websocket: WebSocket, session_id: str) -> None:
        if store.get(session_id) is None:
            await websocket.close(code=1008, reason="Session not found")
            return
        await websocket.accept()
        try:
            while True:
                session = store.get(session_id)
                if session is None:
                    await websocket.close(code=1008)
                    return
                await websocket.send_json(Telemetry(session=session,
                    simulator=runtime.snapshot(session_id)).model_dump(mode="json"))
                await asyncio.sleep(1)
        except WebSocketDisconnect:
            pass

    return app


app = create_app()
