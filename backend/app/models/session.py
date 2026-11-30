"""Typed API models for simulation sessions."""

from datetime import datetime
from enum import Enum
from pydantic import BaseModel, Field
from simulation.models import SimulatorTelemetry


class SessionState(str, Enum):
    IDLE = "IDLE"
    READY = "READY"
    RUNNING = "RUNNING"
    PAUSED = "PAUSED"
    STOPPED = "STOPPED"
    ARRIVED = "ARRIVED"
    ERROR = "ERROR"


class CreateSession(BaseModel):
    start_latitude: float = Field(default=6.9271, ge=-90, le=90)
    start_longitude: float = Field(default=79.8612, ge=-180, le=180)
    target_speed_kmh: float = Field(default=20, gt=0, le=50)


class Session(BaseModel):
    id: str
    state: SessionState
    latitude: float
    longitude: float
    heading_degrees: float
    speed_kmh: float
    target_speed_kmh: float
    source: str = "simulated"
    perception_certain: bool = False
    road_clear: bool = False
    route_id: str | None = None
    remaining_distance_m: float | None = None
    remaining_duration_s: float | None = None
    updated_at: datetime


class Telemetry(BaseModel):
    type: str = "telemetry"
    session: Session
    simulator: SimulatorTelemetry | None = None
