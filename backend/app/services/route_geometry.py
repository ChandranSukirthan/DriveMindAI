"""Small WGS84 geometry helpers for mock position interpolation."""

import math


def distance_m(a: tuple[float, float], b: tuple[float, float]) -> float:
    lon1, lat1 = map(math.radians, a)
    lon2, lat2 = map(math.radians, b)
    delta_lat, delta_lon = lat2 - lat1, lon2 - lon1
    h = math.sin(delta_lat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(delta_lon / 2) ** 2
    return 6_371_000 * 2 * math.asin(min(1, math.sqrt(h)))


def position_on_route(points: list[tuple[float, float]], fraction: float) -> tuple[float, float, float]:
    """Return longitude, latitude, and heading at a fraction of polyline length."""
    lengths = [distance_m(a, b) for a, b in zip(points, points[1:])]
    target = max(0, min(1, fraction)) * sum(lengths)
    for index, segment in enumerate(lengths):
        if target <= segment or index == len(lengths) - 1:
            ratio = max(0, min(1, target / segment)) if segment else 0
            a, b = points[index], points[index + 1]
            longitude = a[0] + (b[0] - a[0]) * ratio
            latitude = a[1] + (b[1] - a[1]) * ratio
            heading = math.degrees(math.atan2((b[0] - a[0]) * math.cos(math.radians(latitude)), b[1] - a[1])) % 360
            return longitude, latitude, heading
        target -= segment
    return points[-1][0], points[-1][1], 0
