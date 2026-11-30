"""CARLA 0.9.16 client adapter. Never imports CARLA in mock mode."""

import importlib
import math
from threading import Lock
from typing import Any

from simulation.models import Control, Gnss, Imu, Pose, SimulatorConfig, SimulatorTelemetry, Vector3


class CarlaUnavailable(RuntimeError):
    pass


class CarlaAdapter:
    SUPPORTED_VERSION = "0.9.16"

    def __init__(self, config: SimulatorConfig, carla_module: Any = None) -> None:
        self.config = config
        self._carla = carla_module
        self.client: Any = None
        self.world: Any = None
        self.vehicle: Any = None
        self.sensors: list[Any] = []
        self._original_settings: Any = None
        self._sensor_lock = Lock()
        self._sensor_values: dict[str, Any] = {}
        self.stopped = False
        self.frame = 0

    def connect(self) -> None:
        if self.client is not None:
            return
        if self._carla is None:
            try:
                self._carla = importlib.import_module("carla")
            except ImportError as exc:
                raise CarlaUnavailable("CARLA 0.9.16 Python client is not installed") from exc
        client = self._carla.Client(self.config.host, self.config.port)
        client.set_timeout(self.config.timeout_seconds)
        client_version = client.get_client_version()
        server_version = client.get_server_version()
        if not (client_version.startswith(self.SUPPORTED_VERSION)
                and server_version.startswith(self.SUPPORTED_VERSION)):
            raise CarlaUnavailable(f"CARLA client/server must both be {self.SUPPORTED_VERSION}; "
                                   f"found {client_version}/{server_version}")
        world = client.get_world()
        self.client = client
        self.world = world
        try:
            self._enable_synchronous_world()
        except Exception:
            self.client = self.world = None
            raise

    def _enable_synchronous_world(self) -> None:
        settings = self.world.get_settings()
        if settings.synchronous_mode:
            raise CarlaUnavailable("World is already synchronous; another client may own ticking")
        self._original_settings = settings
        new_settings = self.world.get_settings()
        new_settings.synchronous_mode = True
        new_settings.fixed_delta_seconds = self.config.fixed_delta_seconds
        self.world.apply_settings(new_settings)

    def load_world(self, name: str) -> None:
        self._require_connected()
        if not name or len(name) > 100:
            raise ValueError("Invalid CARLA world name")
        self.cleanup()
        self.world.apply_settings(self._original_settings)
        self.world = self.client.load_world(name)
        self._original_settings = None
        self._enable_synchronous_world()

    def spawn_vehicle(self, blueprint_id: str = "vehicle.tesla.model3", spawn_index: int = 0) -> None:
        self._require_connected()
        if self.vehicle is not None:
            raise RuntimeError("Destroy the current vehicle before spawning another")
        if spawn_index < 0:
            raise ValueError("spawn_index must be nonnegative")
        blueprints = self.world.get_blueprint_library()
        blueprint = blueprints.find(blueprint_id)
        points = self.world.get_map().get_spawn_points()
        if spawn_index >= len(points):
            raise ValueError("Spawn index is outside the available spawn points")
        vehicle = self.world.try_spawn_actor(blueprint, points[spawn_index])
        if vehicle is None:
            raise RuntimeError("CARLA vehicle spawn point is occupied")
        self.vehicle = vehicle
        self.stopped = False

    def attach_sensors(self) -> None:
        self._require_vehicle()
        if self.sensors:
            return
        camera_positions = {
            "front": (1.8, 0, 1.6, 0), "rear": (-1.8, 0, 1.6, 180),
            "left": (0, -0.8, 1.6, -90), "right": (0, 0.8, 1.6, 90),
        }
        try:
            for side, (x, y, z, yaw) in camera_positions.items():
                blueprint = self.world.get_blueprint_library().find("sensor.camera.rgb")
                blueprint.set_attribute("image_size_x", str(self.config.camera_width))
                blueprint.set_attribute("image_size_y", str(self.config.camera_height))
                blueprint.set_attribute("sensor_tick", str(self.config.sensor_tick_seconds))
                transform = self._carla.Transform(self._carla.Location(x=x, y=y, z=z),
                                                  self._carla.Rotation(yaw=yaw))
                sensor = self.world.spawn_actor(blueprint, transform, attach_to=self.vehicle)
                self.sensors.append(sensor)
                sensor.listen(lambda image, name=side: self._record_camera(name, image))
            for kind in ("gnss", "imu"):
                blueprint = self.world.get_blueprint_library().find(f"sensor.other.{kind}")
                blueprint.set_attribute("sensor_tick", str(self.config.sensor_tick_seconds))
                transform = self._carla.Transform(self._carla.Location(x=0, y=0, z=1.6))
                sensor = self.world.spawn_actor(blueprint, transform, attach_to=self.vehicle)
                self.sensors.append(sensor)
                sensor.listen(self._record_gnss if kind == "gnss" else self._record_imu)
        except Exception:
            self._destroy_sensors()
            raise

    def _record_camera(self, side: str, image: Any) -> None:
        with self._sensor_lock:
            self._sensor_values[side] = int(image.frame)

    def _record_gnss(self, data: Any) -> None:
        with self._sensor_lock:
            self._sensor_values["gnss"] = Gnss(latitude=data.latitude,
                longitude=data.longitude, altitude=data.altitude)

    def _record_imu(self, data: Any) -> None:
        with self._sensor_lock:
            self._sensor_values["imu"] = Imu(
                accelerometer=Vector3(x=data.accelerometer.x, y=data.accelerometer.y, z=data.accelerometer.z),
                gyroscope=Vector3(x=data.gyroscope.x, y=data.gyroscope.y, z=data.gyroscope.z),
                compass_radians=data.compass)

    def get_transform(self) -> Pose:
        self._require_vehicle()
        transform = self.vehicle.get_transform()
        return Pose(location=Vector3(x=transform.location.x, y=transform.location.y,
            z=transform.location.z), yaw_degrees=transform.rotation.yaw,
            pitch_degrees=transform.rotation.pitch, roll_degrees=transform.rotation.roll)

    def get_velocity(self) -> Vector3:
        self._require_vehicle()
        velocity = self.vehicle.get_velocity()
        return Vector3(x=velocity.x, y=velocity.y, z=velocity.z)

    def apply_control(self, control: Control) -> None:
        self._require_vehicle()
        if self.stopped:
            raise RuntimeError("Emergency stop is latched; respawn to reset")
        self.vehicle.apply_control(self._carla.VehicleControl(
            throttle=control.throttle, steer=control.steer,
            brake=control.brake, hand_brake=control.hand_brake))

    def emergency_stop(self) -> None:
        self.stopped = True
        if self.vehicle is not None:
            self.vehicle.apply_control(self._carla.VehicleControl(
                throttle=0, steer=0, brake=1, hand_brake=True))

    def tick(self) -> SimulatorTelemetry:
        self._require_vehicle()
        self.frame = self.world.tick(self.config.timeout_seconds)
        return self.telemetry()

    def telemetry(self) -> SimulatorTelemetry:
        velocity = self.get_velocity()
        with self._sensor_lock:
            values = dict(self._sensor_values)
        return SimulatorTelemetry(source="carla", world=self.world.get_map().name,
            frame=self.frame, pose=self.get_transform(), velocity_mps=velocity,
            speed_kmh=math.sqrt(velocity.x ** 2 + velocity.y ** 2 + velocity.z ** 2) * 3.6,
            gnss=values.get("gnss"), imu=values.get("imu"),
            camera_frames={side: values.get(side) for side in ("front", "rear", "left", "right")},
            emergency_stopped=self.stopped)

    def _destroy_sensors(self) -> None:
        errors: list[Exception] = []
        for sensor in reversed(self.sensors):
            try:
                sensor.stop()
            except Exception as exc:
                errors.append(exc)
            try:
                sensor.destroy()
            except Exception as exc:
                errors.append(exc)
        self.sensors.clear()
        with self._sensor_lock:
            self._sensor_values.clear()
        if errors:
            raise RuntimeError("Failed to clean up one or more sensors") from errors[0]

    def cleanup(self) -> None:
        try:
            self._destroy_sensors()
        finally:
            if self.vehicle is not None:
                try:
                    self.emergency_stop()
                finally:
                    self.vehicle.destroy()
                    self.vehicle = None

    def disconnect(self) -> None:
        try:
            self.cleanup()
        finally:
            if self.world is not None and self._original_settings is not None:
                self.world.apply_settings(self._original_settings)
            self.client = self.world = self._original_settings = None
            self.stopped = False

    def _require_connected(self) -> None:
        if self.client is None or self.world is None:
            raise RuntimeError("CARLA is not connected")

    def _require_vehicle(self) -> None:
        self._require_connected()
        if self.vehicle is None:
            raise RuntimeError("No CARLA vehicle is spawned")
