"""Simulation-only data contracts shared by both adapters."""

from pydantic import BaseModel, Field


class Vector3(BaseModel):
    x: float
    y: float
    z: float


class Pose(BaseModel):
    location: Vector3
    yaw_degrees: float
    pitch_degrees: float = 0
    roll_degrees: float = 0


class Control(BaseModel):
    throttle: float = Field(default=0, ge=0, le=1)
    steer: float = Field(default=0, ge=-1, le=1)
    brake: float = Field(default=0, ge=0, le=1)
    hand_brake: bool = False


class Gnss(BaseModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    altitude: float = 0


class Imu(BaseModel):
    accelerometer: Vector3
    gyroscope: Vector3
    compass_radians: float


class SimulatorTelemetry(BaseModel):
    source: str
    world: str | None = None
    frame: int = 0
    pose: Pose | None = None
    velocity_mps: Vector3 | None = None
    speed_kmh: float = 0
    gnss: Gnss | None = None
    imu: Imu | None = None
    camera_frames: dict[str, int | None] = Field(default_factory=dict)
    emergency_stopped: bool = False
    control_mode: str = "manual"


class SimulatorConfig(BaseModel):
    host: str = "localhost"
    port: int = Field(default=2000, ge=1, le=65535)
    timeout_seconds: float = Field(default=5, gt=0, le=60)
    fixed_delta_seconds: float = Field(default=0.05, ge=0.01, le=0.1)
    camera_width: int = Field(default=640, ge=64, le=1920)
    camera_height: int = Field(default=360, ge=64, le=1080)
    sensor_tick_seconds: float = Field(default=0.1, ge=0.01, le=10)
