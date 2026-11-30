from copy import copy
from types import SimpleNamespace as NS

import pytest
from pydantic import ValidationError

from simulation.carla_client.adapter import CarlaAdapter, CarlaUnavailable
from simulation.controllers.pid import Waypoint, WaypointPID
from simulation.mock_adapter import MockSimulatorAdapter
from simulation.models import Control, Pose, SimulatorConfig, Vector3


def test_control_validation_and_mock_stop():
    with pytest.raises(ValidationError):
        Control(throttle=1.1)
    with pytest.raises(ValidationError):
        Control(steer=-1.1)
    adapter = MockSimulatorAdapter(SimulatorConfig(fixed_delta_seconds=0.05))
    adapter.connect()
    adapter.load_world("MockColombo")
    adapter.spawn_vehicle()
    adapter.attach_sensors()
    adapter.apply_control(Control(throttle=1))
    snapshots = [adapter.tick() for _ in range(10)]
    assert snapshots[-1].speed_kmh > 0
    assert snapshots[-1].pose.location.x > 0
    assert snapshots[-1].gnss is not None
    assert set(snapshots[-1].camera_frames) == {"front", "rear", "left", "right"}
    adapter.emergency_stop()
    assert adapter.tick().speed_kmh == 0
    assert adapter.telemetry().emergency_stopped
    with pytest.raises(RuntimeError, match="latched"):
        adapter.apply_control(Control(throttle=1))
    adapter.cleanup()
    adapter.disconnect()
    assert not adapter.connected


def test_waypoint_pid_tracks_and_stops():
    controller = WaypointPID([Waypoint(x=10, y=10, target_speed_kmh=20)])
    pose = Pose(location=Vector3(x=0, y=0, z=0), yaw_degrees=0)
    command = controller.step(pose, speed_kmh=0, dt=0.05)
    assert command.throttle > 0
    assert command.steer > 0
    slowing = controller.step(Pose(location=Vector3(x=10, y=10, z=0), yaw_degrees=45),
                              speed_kmh=5, dt=0.05)
    assert slowing.brake == 1 and not controller.arrived
    arrived = controller.step(Pose(location=Vector3(x=10, y=10, z=0), yaw_degrees=45),
                              speed_kmh=0, dt=0.05)
    assert controller.arrived
    assert arrived.brake == 1 and arrived.hand_brake


class FakeBlueprint:
    def __init__(self, name):
        self.name = name
        self.attributes = {}

    def set_attribute(self, key, value):
        self.attributes[key] = value


class FakeSensor:
    def __init__(self, blueprint):
        self.blueprint = blueprint
        self.callback = None
        self.stopped = False
        self.destroyed = False

    def listen(self, callback): self.callback = callback
    def stop(self): self.stopped = True
    def destroy(self): self.destroyed = True


class FakeVehicle:
    def __init__(self):
        self.controls = []
        self.destroyed = False

    def get_transform(self):
        return NS(location=NS(x=1, y=2, z=3), rotation=NS(yaw=90, pitch=0, roll=0))

    def get_velocity(self): return NS(x=3, y=4, z=0)
    def apply_control(self, control): self.controls.append(control)
    def destroy(self): self.destroyed = True


class FakeWorld:
    def __init__(self):
        self.settings = NS(synchronous_mode=False, fixed_delta_seconds=None)
        self.applied = []
        self.vehicle = FakeVehicle()
        self.sensors = []
        self.frame = 0
        self.map = NS(name="Town01", get_spawn_points=lambda: [NS()])
        self.blueprints = NS(find=lambda name: FakeBlueprint(name))

    def get_settings(self): return copy(self.settings)
    def apply_settings(self, settings):
        self.settings = copy(settings)
        self.applied.append(copy(settings))
    def get_blueprint_library(self): return self.blueprints
    def get_map(self): return self.map
    def try_spawn_actor(self, blueprint, transform): return self.vehicle
    def spawn_actor(self, blueprint, transform, attach_to):
        sensor = FakeSensor(blueprint)
        self.sensors.append(sensor)
        return sensor
    def tick(self, seconds):
        self.frame += 1
        return self.frame


class FakeClient:
    def __init__(self, server_version="0.9.16"):
        self.server_version = server_version
        self.world = FakeWorld()
        self.timeout = None

    def set_timeout(self, timeout): self.timeout = timeout
    def get_client_version(self): return "0.9.16"
    def get_server_version(self): return self.server_version
    def get_world(self): return self.world
    def load_world(self, name):
        self.world = FakeWorld()
        self.world.map.name = name
        return self.world


def fake_carla(client):
    return NS(Client=lambda host, port: client,
              Location=lambda **kwargs: NS(**kwargs),
              Rotation=lambda **kwargs: NS(**kwargs),
              Transform=lambda location, rotation=None: NS(location=location, rotation=rotation),
              VehicleControl=lambda **kwargs: NS(**kwargs))


def test_carla_adapter_sensors_stop_cleanup_and_settings():
    client = FakeClient()
    adapter = CarlaAdapter(SimulatorConfig(), fake_carla(client))
    adapter.connect()
    assert client.world.settings.synchronous_mode
    assert client.world.settings.fixed_delta_seconds == 0.05
    adapter.load_world("Town02")
    assert client.world.map.name == "Town02"
    adapter.spawn_vehicle(spawn_index=0)
    adapter.attach_sensors()
    assert len(client.world.sensors) == 6
    assert [s.blueprint.name for s in client.world.sensors[:4]] == ["sensor.camera.rgb"] * 4
    assert [s.blueprint.name for s in client.world.sensors[4:]] == ["sensor.other.gnss", "sensor.other.imu"]
    client.world.sensors[0].callback(NS(frame=5))
    client.world.sensors[4].callback(NS(latitude=6.9, longitude=79.8, altitude=1))
    client.world.sensors[5].callback(NS(accelerometer=NS(x=1, y=2, z=3),
        gyroscope=NS(x=0, y=0, z=0), compass=1.5))
    telemetry = adapter.tick()
    assert telemetry.speed_kmh == 18
    assert telemetry.camera_frames["front"] == 5
    assert telemetry.gnss.latitude == 6.9
    assert telemetry.imu.compass_radians == 1.5
    adapter.apply_control(Control(throttle=0.4, steer=0.2))
    assert client.world.vehicle.controls[-1].throttle == 0.4
    adapter.emergency_stop()
    assert client.world.vehicle.controls[-1].brake == 1
    assert client.world.vehicle.controls[-1].hand_brake
    with pytest.raises(RuntimeError, match="latched"):
        adapter.apply_control(Control(throttle=1))
    adapter.disconnect()
    assert client.world.vehicle.destroyed
    assert all(s.stopped and s.destroyed for s in client.world.sensors)
    assert not client.world.settings.synchronous_mode


def test_carla_version_mismatch_rejected_before_world_change():
    client = FakeClient(server_version="1.0.0")
    adapter = CarlaAdapter(SimulatorConfig(), fake_carla(client))
    with pytest.raises(CarlaUnavailable, match="0.9.16"):
        adapter.connect()
    assert not client.world.settings.synchronous_mode
