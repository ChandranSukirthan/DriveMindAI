"""Deterministic waypoint follower in CARLA local world coordinates."""

import math

from pydantic import BaseModel, Field

from simulation.models import Control, Pose


class Waypoint(BaseModel):
    x: float
    y: float
    target_speed_kmh: float = Field(default=20, gt=0, le=50)


class WaypointPlan(BaseModel):
    waypoints: list[Waypoint] = Field(min_length=1, max_length=500)


class WaypointPID:
    def __init__(self, waypoints: list[Waypoint]) -> None:
        if not waypoints:
            raise ValueError("At least one waypoint is required")
        self.waypoints = waypoints
        self.index = 0
        self.speed_integral = 0.0
        self.previous_speed_error = 0.0
        self.heading_integral = 0.0
        self.previous_heading_error = 0.0
        self.arrived = False

    def step(self, pose: Pose, speed_kmh: float, dt: float) -> Control:
        if dt <= 0:
            raise ValueError("dt must be positive")
        while self.index < len(self.waypoints):
            target = self.waypoints[self.index]
            dx = target.x - pose.location.x
            dy = target.y - pose.location.y
            if math.hypot(dx, dy) >= 2:
                break
            if self.index == len(self.waypoints) - 1 and speed_kmh > 1:
                return Control(brake=1)
            self.index += 1
        if self.index == len(self.waypoints):
            self.arrived = True
            return Control(brake=1, hand_brake=True)

        target = self.waypoints[self.index]
        desired_yaw = math.degrees(math.atan2(target.y - pose.location.y,
                                              target.x - pose.location.x))
        heading_error = (desired_yaw - pose.yaw_degrees + 180) % 360 - 180
        normalized_error = heading_error / 90
        self.heading_integral = max(-1, min(1, self.heading_integral + normalized_error * dt))
        heading_derivative = (normalized_error - self.previous_heading_error) / dt
        self.previous_heading_error = normalized_error
        steer = max(-1, min(1, 0.9 * normalized_error + 0.04 * self.heading_integral
                             + 0.05 * heading_derivative))

        speed_error = target.target_speed_kmh - speed_kmh
        self.speed_integral = max(-20, min(20, self.speed_integral + speed_error * dt))
        speed_derivative = (speed_error - self.previous_speed_error) / dt
        self.previous_speed_error = speed_error
        effort = 0.08 * speed_error + 0.005 * self.speed_integral + 0.002 * speed_derivative
        # Slow for sharp turns. No perception or road-clearance claim is made.
        if abs(heading_error) > 45:
            effort = min(effort, 0.25)
        return Control(throttle=max(0, min(1, effort)),
                       brake=max(0, min(1, -effort)), steer=steer)
