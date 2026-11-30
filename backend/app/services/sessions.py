"""In-memory, simulation-only journey sessions."""

from dataclasses import dataclass
from enum import Enum
from threading import Lock
from uuid import uuid4


class Mode(str, Enum):
    STOPPED = "stopped"
    RUNNING = "running"
    MANUAL = "manual"
    EMERGENCY_STOP = "emergency_stop"


@dataclass
class Session:
    id: str
    mode: Mode = Mode.STOPPED
    perception_certain: bool = False
    speed_kmh: float = 0.0
    source: str = "simulated"

    def telemetry(self) -> dict:
        return {
            "session_id": self.id,
            "mode": self.mode.value,
            "speed_kmh": self.speed_kmh,
            "perception_certain": self.perception_certain,
            "road_clear": self.perception_certain and self.mode == Mode.RUNNING,
            "source": self.source,
        }


class SessionStore:
    def __init__(self) -> None:
        self._sessions: dict[str, Session] = {}
        self._lock = Lock()

    def create(self) -> Session:
        with self._lock:
            session = Session(id=str(uuid4()))
            self._sessions[session.id] = session
            return session

    def get(self, session_id: str) -> Session | None:
        with self._lock:
            return self._sessions.get(session_id)

    def transition(self, session_id: str, action: str) -> Session | None:
        with self._lock:
            session = self._sessions.get(session_id)
            if session is None:
                return None
            if action == "emergency_stop":
                session.mode = Mode.EMERGENCY_STOP
                session.speed_kmh = 0.0
            elif session.mode != Mode.EMERGENCY_STOP:
                if action == "manual_override":
                    session.mode = Mode.MANUAL
                elif action == "stop":
                    session.mode = Mode.STOPPED
                    session.speed_kmh = 0.0
                elif action == "start" and session.mode == Mode.STOPPED:
                    session.mode = Mode.RUNNING
            return session
