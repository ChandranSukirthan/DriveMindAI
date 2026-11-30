"""Session-bound simulator ticks run on a dedicated thread, never in the API loop."""

import math
import threading
import time

from simulation.adapter import SimulatorAdapter
from simulation.carla_client.adapter import CarlaAdapter
from simulation.controllers.pid import Waypoint, WaypointPID
from simulation.mock_adapter import MockSimulatorAdapter
from simulation.models import Control, SimulatorConfig, SimulatorTelemetry

from .sessions import SessionStore


class SimulatorRuntime:
    def __init__(self, store: SessionStore, mode: str, config: SimulatorConfig,
                 adapter: SimulatorAdapter | None = None) -> None:
        if mode not in {"mock", "carla"}:
            raise ValueError("SIMULATOR_MODE must be mock or carla")
        self.store = store
        self.mode = mode
        self.config = config
        self.adapter = adapter or (CarlaAdapter(config) if mode == "carla" else MockSimulatorAdapter(config))
        self.session_id: str | None = None
        self._lock = threading.RLock()
        self._latest_lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._latest: SimulatorTelemetry | None = None
        self._controller: WaypointPID | None = None
        self.control_mode = "manual"

    def connect(self, session_id: str) -> None:
        with self._lock:
            if self.session_id is not None:
                raise RuntimeError("A simulator session is already connected")
            session = self.store.get(session_id)
            if session is None:
                raise LookupError("Session not found")
            self.adapter.connect()
            if isinstance(self.adapter, MockSimulatorAdapter):
                self.adapter.set_origin(session.latitude, session.longitude)
            self.session_id = session_id

    def load_world(self, name: str) -> None:
        with self._lock:
            if self._thread and self._thread.is_alive():
                raise RuntimeError("Disconnect before loading another world")
            self.adapter.load_world(name)

    def spawn(self, blueprint_id: str, spawn_index: int) -> None:
        with self._lock:
            if self.session_id is None:
                raise RuntimeError("Connect a session first")
            if self._thread and self._thread.is_alive():
                raise RuntimeError("Vehicle is already running")
            self.adapter.spawn_vehicle(blueprint_id, spawn_index)
            try:
                self.adapter.attach_sensors()
            except Exception:
                self.adapter.cleanup()
                raise
            self._stop_event.clear()
            self._thread = threading.Thread(target=self._run, name="simulator-ticks", daemon=True)
            self._thread.start()

    def manual_control(self, control: Control) -> None:
        with self._lock:
            self._require_running_session()
            self._controller = None
            self.control_mode = "manual"
            self.adapter.apply_control(control)

    def follow_waypoints(self, waypoints: list[Waypoint]) -> None:
        with self._lock:
            self._require_running_session()
            if self._latest and self._latest.emergency_stopped:
                raise RuntimeError("Emergency stop is latched")
            self._controller = WaypointPID(waypoints)
            self.control_mode = "waypoint_pid"

    def pause(self) -> None:
        with self._lock:
            if self._thread and self._thread.is_alive():
                self._controller = None
                self.control_mode = "manual"
                self.adapter.apply_control(Control(brake=1, hand_brake=True))

    def emergency_stop(self) -> None:
        with self._lock:
            self._controller = None
            self.control_mode = "emergency_stop"
            self.adapter.emergency_stop()
            if self.session_id is not None:
                self.store.emergency_stop(self.session_id)
            with self._latest_lock:
                if self._latest is not None:
                    self._latest.emergency_stopped = True
                    self._latest.speed_kmh = 0
                    self._latest.control_mode = "emergency_stop"

    def snapshot(self, session_id: str) -> SimulatorTelemetry | None:
        with self._latest_lock:
            return (self._latest.model_copy(deep=True)
                    if session_id == self.session_id and self._latest else None)

    def disconnect(self) -> None:
        self._stop_event.set()
        thread = self._thread
        if thread and thread.is_alive():
            thread.join(timeout=self.config.timeout_seconds + 1)
            if thread.is_alive():
                raise RuntimeError("Simulator tick did not stop; cannot safely disconnect")
        with self._lock:
            if self.session_id is not None:
                session = self.store.get(self.session_id)
                if session is not None and session.state.value == "RUNNING":
                    self.store.emergency_stop(self.session_id)
            self.adapter.disconnect()
            self.session_id = None
            with self._latest_lock:
                self._latest = None
            self._controller = None
            self._thread = None
            self.control_mode = "manual"

    def _require_running_session(self) -> None:
        if self.session_id is None:
            raise RuntimeError("Connect a session first")
        session = self.store.get(self.session_id)
        if session is None or session.state.value != "RUNNING":
            raise RuntimeError("Session must be RUNNING for control")

    def _run(self) -> None:
        dt = self.config.fixed_delta_seconds
        while not self._stop_event.is_set():
            started = time.monotonic()
            try:
                with self._lock:
                    if self.session_id is None:
                        break
                    session = self.store.get(self.session_id)
                    if session and session.state.value == "RUNNING" and self._controller:
                        pose = self.adapter.get_transform()
                        velocity = self.adapter.get_velocity()
                        speed = math.sqrt(velocity.x ** 2 + velocity.y ** 2 + velocity.z ** 2) * 3.6
                        control = self._controller.step(pose, speed, dt)
                        if self._controller.arrived:
                            self.adapter.apply_control(Control(brake=1, hand_brake=True))
                            self.control_mode = "arrived"
                            self._controller = None
                        else:
                            self.adapter.apply_control(control)
                    telemetry = self.adapter.tick()
                    telemetry.control_mode = self.control_mode
                    with self._latest_lock:
                        self._latest = telemetry
                    self.store.update_from_simulator(self.session_id, telemetry)
                    if self.control_mode == "arrived":
                        self.store.mark_arrived(self.session_id)
            except Exception:
                with self._lock:
                    try:
                        self.adapter.emergency_stop()
                    finally:
                        if self.session_id:
                            self.store.mark_error(self.session_id)
                break
            self._stop_event.wait(max(0, dt - (time.monotonic() - started)))
