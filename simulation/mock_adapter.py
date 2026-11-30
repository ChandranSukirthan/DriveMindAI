"""Deterministic mock vehicle for development without CARLA."""

import math

from .models import Control, Gnss, Imu, Pose, SimulatorConfig, SimulatorTelemetry, Vector3


class MockSimulatorAdapter:
    def __init__(self, config: SimulatorConfig) -> None:
        self.config = config
        self.connected = False
        self.spawned = False
        self.world = "MockColombo"
        self.frame = 0
        self.x = self.y = self.speed_mps = 0.0
        self.yaw = 0.0
        self.control = Control()
        self.stopped = False
        self.sensors = False
        self.origin_latitude = 6.9271
        self.origin_longitude = 79.8612

    def set_origin(self, latitude: float, longitude: float) -> None:
        self.origin_latitude = latitude
        self.origin_longitude = longitude

    def connect(self) -> None:
        self.connected = True

    def load_world(self, name: str) -> None:
        self._require_connected()
        self.cleanup()
        self.world = name

    def spawn_vehicle(self, blueprint_id: str = "vehicle.mock", spawn_index: int = 0) -> None:
        self._require_connected()
        if spawn_index < 0:
            raise ValueError("spawn_index must be nonnegative")
        self.cleanup()
        self.spawned = True
        self.x = self.y = self.speed_mps = self.yaw = 0.0
        self.frame = 0
        self.stopped = False

    def attach_sensors(self) -> None:
        self._require_vehicle()
        self.sensors = True

    def get_transform(self) -> Pose:
        self._require_vehicle()
        return Pose(location=Vector3(x=self.x, y=self.y, z=0), yaw_degrees=self.yaw)

    def get_velocity(self) -> Vector3:
        self._require_vehicle()
        heading = math.radians(self.yaw)
        return Vector3(x=self.speed_mps * math.cos(heading),
                       y=self.speed_mps * math.sin(heading), z=0)

    def apply_control(self, control: Control) -> None:
        self._require_vehicle()
        if self.stopped:
            raise RuntimeError("Emergency stop is latched; respawn to reset")
        self.control = control

    def emergency_stop(self) -> None:
        self.stopped = True
        self.control = Control(brake=1, hand_brake=True)
        self.speed_mps = 0

    def tick(self) -> SimulatorTelemetry:
        self._require_vehicle()
        dt = self.config.fixed_delta_seconds
        if not self.stopped:
            acceleration = self.control.throttle * 3 - self.control.brake * 8
            self.speed_mps = max(0, self.speed_mps + acceleration * dt)
            if self.control.hand_brake:
                self.speed_mps = 0
            self.yaw = (self.yaw + self.control.steer * 30 * dt) % 360
            heading = math.radians(self.yaw)
            self.x += self.speed_mps * math.cos(heading) * dt
            self.y += self.speed_mps * math.sin(heading) * dt
        self.frame += 1
        return self.telemetry()

    def telemetry(self) -> SimulatorTelemetry:
        return SimulatorTelemetry(source="mock", world=self.world, frame=self.frame,
            pose=self.get_transform(), velocity_mps=self.get_velocity(),
            speed_kmh=self.speed_mps * 3.6,
            gnss=Gnss(latitude=self.origin_latitude + self.y / 111_320,
                      longitude=self.origin_longitude + self.x / 110_500) if self.sensors else None,
            imu=Imu(
                accelerometer=Vector3(x=0.0, y=0.0, z=9.81),
                gyroscope=Vector3(x=0.0, y=0.0, z=math.radians(self.control.steer * 30.0)),
                compass_radians=math.radians((90.0 - self.yaw) % 360.0),
            ) if self.sensors else None,
            camera_frames={side: self.frame if self.sensors else None
                           for side in ("front", "rear", "left", "right")},
            emergency_stopped=self.stopped)

    def cleanup(self) -> None:
        self.spawned = False
        self.sensors = False
        self.control = Control()
        self.speed_mps = 0

    def disconnect(self) -> None:
        self.cleanup()
        self.connected = False

    def _require_connected(self) -> None:
        if not self.connected:
            raise RuntimeError("Simulator is not connected")

    def _require_vehicle(self) -> None:
        self._require_connected()
        if not self.spawned:
            raise RuntimeError("No simulated vehicle is spawned")
