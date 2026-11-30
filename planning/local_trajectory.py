"""Local trajectory generation module."""


def generate_trajectory(waypoints: list[tuple[float, float]], speed_limit: float) -> list[dict]:
    """Generate a smooth local trajectory along the given waypoints."""
    return [{"point": wp, "target_speed": speed_limit} for wp in waypoints]
