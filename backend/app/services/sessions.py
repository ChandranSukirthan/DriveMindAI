"""SQLite persistence and guarded session transitions."""

import math
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock
from uuid import uuid4

from ..models.session import CreateSession, Session, SessionState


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
            return Session.model_validate(dict(row)) if row else None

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

    def advance(self, elapsed_seconds: float) -> None:
        """Advance running mock vehicles eastward; never infer road clearance."""
        with self._lock:
            rows = self._db.execute("SELECT * FROM sessions WHERE state = ?", (SessionState.RUNNING.value,)).fetchall()
            for row in rows:
                session = Session.model_validate(dict(row))
                session.speed_kmh = session.target_speed_kmh
                metres = session.speed_kmh / 3.6 * elapsed_seconds
                session.longitude += metres / (111_320 * math.cos(math.radians(session.latitude)))
                if session.longitude > 180:
                    session.longitude -= 360
                session.updated_at = datetime.now(timezone.utc)
                self._save(session)

    def _save(self, session: Session) -> None:
        self._db.execute("INSERT OR REPLACE INTO sessions VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                         (session.id, session.state.value, session.latitude,
                          session.longitude, session.heading_degrees,
                          session.speed_kmh, session.target_speed_kmh,
                          session.updated_at.isoformat()))
        self._db.commit()
