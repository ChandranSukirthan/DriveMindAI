"""SQLite persistence and guarded session transitions."""

import math
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock
from uuid import uuid4

from ..models.navigation import Route
from ..models.session import CreateSession, Session, SessionState
from simulation.models import SimulatorTelemetry
from .navigation import RouteResult
from .route_geometry import position_on_route


class InvalidTransition(ValueError):
    pass


class SessionStore:
    def __init__(self, path: str) -> None:
        self._lock = RLock()
        db_path = Path(path)
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(db_path, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._db.execute("""CREATE TABLE IF NOT EXISTS sessions (
            id TEXT PRIMARY KEY, state TEXT NOT NULL, latitude REAL NOT NULL,
            longitude REAL NOT NULL, heading_degrees REAL NOT NULL,
            speed_kmh REAL NOT NULL, target_speed_kmh REAL NOT NULL,
            updated_at TEXT NOT NULL)""")
        columns = {row["name"] for row in self._db.execute("PRAGMA table_info(sessions)")}
        if "source" not in columns:
            self._db.execute("ALTER TABLE sessions ADD COLUMN source TEXT NOT NULL DEFAULT 'simulated'")
        self._db.execute("""CREATE TABLE IF NOT EXISTS routes (
            id TEXT PRIMARY KEY, session_id TEXT NOT NULL UNIQUE,
            coordinates TEXT NOT NULL, distance_m REAL NOT NULL,
            duration_s REAL NOT NULL, progress_m REAL NOT NULL,
            destination_latitude REAL NOT NULL, destination_longitude REAL NOT NULL,
            provider TEXT NOT NULL, road_validated INTEGER NOT NULL,
            FOREIGN KEY(session_id) REFERENCES sessions(id))""")
        self._db.commit()

    def close(self) -> None:
        with self._lock:
            self._db.close()

    def create(self, request: CreateSession) -> Session:
        with self._lock:
            session = Session(id=str(uuid4()), state=SessionState.READY,
                latitude=request.start_latitude, longitude=request.start_longitude,
                heading_degrees=90, speed_kmh=0,
                target_speed_kmh=request.target_speed_kmh,
                updated_at=datetime.now(timezone.utc))
            self._save(session)
            return session

    def get(self, session_id: str) -> Session | None:
        with self._lock:
            row = self._db.execute("SELECT * FROM sessions WHERE id = ?", (session_id,)).fetchone()
            if row is None:
                return None
            session = Session.model_validate(dict(row))
            route_row = self._db.execute("SELECT * FROM routes WHERE session_id = ?", (session_id,)).fetchone()
            if route_row:
                session.route_id = route_row["id"]
                session.remaining_distance_m = max(0, route_row["distance_m"] - route_row["progress_m"])
                session.remaining_duration_s = (session.remaining_distance_m / route_row["distance_m"]
                    * route_row["duration_s"] if route_row["distance_m"] else 0)
            return session

    def save_route(self, session_id: str, destination: tuple[float, float], result: RouteResult) -> Route:
        with self._lock:
            route_id = str(uuid4())
            self._db.execute("""INSERT OR REPLACE INTO routes VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (route_id, session_id, json.dumps(result.coordinates), result.distance_m,
                 result.duration_s, 0, destination[1], destination[0],
                 result.provider, int(result.road_validated)))
            self._db.commit()
            return self.get_route(route_id)

    def get_route(self, route_id: str) -> Route | None:
        with self._lock:
            row = self._db.execute("SELECT * FROM routes WHERE id = ?", (route_id,)).fetchone()
            if row is None:
                return None
            remaining = max(0, row["distance_m"] - row["progress_m"])
            return Route(id=row["id"], session_id=row["session_id"],
                coordinates=json.loads(row["coordinates"]), distance_m=row["distance_m"],
                duration_s=row["duration_s"], remaining_distance_m=remaining,
                remaining_duration_s=remaining / row["distance_m"] * row["duration_s"],
                destination_latitude=row["destination_latitude"],
                destination_longitude=row["destination_longitude"],
                provider=row["provider"], road_validated=bool(row["road_validated"]))

    def transition(self, session_id: str, action: str) -> Session | None:
        with self._lock:
            session = self.get(session_id)
            if session is None:
                return None
            allowed = {"start": {SessionState.READY, SessionState.PAUSED},
                       "pause": {SessionState.RUNNING},
                       "stop": {SessionState.READY, SessionState.RUNNING, SessionState.PAUSED}}
            if session.state not in allowed[action]:
                raise InvalidTransition(f"Cannot {action} a {session.state.value} session")
            session.state = {"start": SessionState.RUNNING, "pause": SessionState.PAUSED,
                             "stop": SessionState.STOPPED}[action]
            if session.state != SessionState.RUNNING:
                session.speed_kmh = 0
            session.updated_at = datetime.now(timezone.utc)
            self._save(session)
            return session

    def emergency_stop(self, session_id: str) -> Session | None:
        with self._lock:
            session = self.get(session_id)
            if session is None:
                return None
            session.state = SessionState.STOPPED
            session.speed_kmh = 0
            session.updated_at = datetime.now(timezone.utc)
            self._save(session)
            return session

    def update_from_simulator(self, session_id: str, telemetry: SimulatorTelemetry) -> None:
        with self._lock:
            session = self.get(session_id)
            if session is None:
                return
            session.source = telemetry.source
            if telemetry.gnss is not None:
                session.latitude = telemetry.gnss.latitude
                session.longitude = telemetry.gnss.longitude
            if telemetry.pose is not None:
                session.heading_degrees = telemetry.pose.yaw_degrees % 360
            session.speed_kmh = 0 if telemetry.emergency_stopped else telemetry.speed_kmh
            if telemetry.emergency_stopped:
                session.state = SessionState.STOPPED
            session.updated_at = datetime.now(timezone.utc)
            self._save(session)

    def mark_error(self, session_id: str) -> None:
        with self._lock:
            session = self.get(session_id)
            if session is not None:
                session.state = SessionState.ERROR
                session.speed_kmh = 0
                self._save(session)

    def mark_arrived(self, session_id: str) -> None:
        with self._lock:
            session = self.get(session_id)
            if session is not None and session.state == SessionState.RUNNING:
                session.state = SessionState.ARRIVED
                session.speed_kmh = 0
                self._save(session)

    def advance(self, elapsed_seconds: float, excluded_session_ids: set[str] | None = None) -> None:
        """Advance running mock vehicles eastward; never infer road clearance."""
        with self._lock:
            rows = self._db.execute("SELECT * FROM sessions WHERE state = ?", (SessionState.RUNNING.value,)).fetchall()
            for row in rows:
                if row["id"] in (excluded_session_ids or set()):
                    continue
                session = Session.model_validate(dict(row))
                session.speed_kmh = session.target_speed_kmh
                metres = session.speed_kmh / 3.6 * elapsed_seconds
                route_row = self._db.execute("SELECT * FROM routes WHERE session_id = ?", (session.id,)).fetchone()
                if route_row:
                    progress = min(route_row["distance_m"], route_row["progress_m"] + metres)
                    points = json.loads(route_row["coordinates"])
                    lon, lat, heading = position_on_route(points, progress / route_row["distance_m"])
                    session.longitude, session.latitude, session.heading_degrees = lon, lat, heading
                    self._db.execute("UPDATE routes SET progress_m = ? WHERE id = ?", (progress, route_row["id"]))
                    if progress >= route_row["distance_m"]:
                        session.state = SessionState.ARRIVED
                        session.speed_kmh = 0
                else:
                    session.longitude += metres / (111_320 * math.cos(math.radians(session.latitude)))
                    if session.longitude > 180:
                        session.longitude -= 360
                session.updated_at = datetime.now(timezone.utc)
                self._save(session)

    def _save(self, session: Session) -> None:
        self._db.execute("""INSERT OR REPLACE INTO sessions
            (id, state, latitude, longitude, heading_degrees, speed_kmh,
             target_speed_kmh, updated_at, source) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                         (session.id, session.state.value, session.latitude,
                          session.longitude, session.heading_degrees,
                          session.speed_kmh, session.target_speed_kmh,
                          session.updated_at.isoformat(), session.source))
        self._db.commit()
