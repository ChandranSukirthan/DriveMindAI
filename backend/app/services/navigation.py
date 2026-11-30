"""Pluggable geocoding and OSRM routing adapters."""

import json
from dataclasses import dataclass
from typing import Protocol
from urllib.error import HTTPError, URLError
from urllib.request import urlopen

from ..models.navigation import Location


class NoRouteError(Exception):
    pass


class RoutingUnavailable(Exception):
    pass


@dataclass(frozen=True)
class RouteResult:
    coordinates: list[tuple[float, float]]
    distance_m: float
    duration_s: float
    provider: str
    road_validated: bool


class Geocoder(Protocol):
    def search(self, query: str) -> list[Location]: ...


class Router(Protocol):
    def plan(self, start: tuple[float, float], end: tuple[float, float]) -> RouteResult: ...


class MockGeocoder:
    """Small, fixed Sri Lankan place list for offline development."""

    _places = (
        ("Colombo Fort", 6.9344, 79.8428),
        ("Galle Face Green, Colombo", 6.9271, 79.8458),
        ("Kandy", 7.2906, 80.6337),
        ("Galle", 6.0535, 80.2210),
        ("Negombo", 7.2083, 79.8358),
    )

    def search(self, query: str) -> list[Location]:
        return [Location(name=name, latitude=lat, longitude=lon, source="mock")
                for name, lat, lon in self._places if query.casefold() in name.casefold()]


class MockRouter:
    """Synthetic straight line; never describe this as a road-valid route."""

    def plan(self, start: tuple[float, float], end: tuple[float, float]) -> RouteResult:
        from .route_geometry import distance_m
        length = distance_m(start, end)
        if length < 1:
            raise NoRouteError("Destination is too close to the start")
        return RouteResult([start, end], length, length / (20 / 3.6), "mock", False)


class OsrmRouter:
    def __init__(self, base_url: str) -> None:
        self.base_url = base_url.rstrip("/")

    def plan(self, start: tuple[float, float], end: tuple[float, float]) -> RouteResult:
        url = (f"{self.base_url}/route/v1/driving/"
               f"{start[0]:.6f},{start[1]:.6f};{end[0]:.6f},{end[1]:.6f}"
               "?overview=full&geometries=geojson&steps=true&radiuses=500;500")
        try:
            with urlopen(url, timeout=8) as response:
                payload = json.load(response)
        except HTTPError as exc:
            try:
                error_payload = json.load(exc)
            except (ValueError, TypeError):
                raise RoutingUnavailable("Local OSRM returned an invalid response") from exc
            if error_payload.get("code") in {"NoRoute", "NoSegment"}:
                raise NoRouteError("OSRM found no drivable route") from exc
            raise RoutingUnavailable("Local OSRM returned an error") from exc
        except (URLError, TimeoutError, ValueError) as exc:
            raise RoutingUnavailable("Local OSRM is unavailable") from exc
        if payload.get("code") != "Ok" or not payload.get("routes"):
            raise NoRouteError("OSRM found no drivable route")
        route = payload["routes"][0]
        driving_sides = [step["driving_side"] for leg in route.get("legs", [])
                         for step in leg.get("steps", []) if "driving_side" in step]
        if any(side != "left" for side in driving_sides):
            raise NoRouteError("OSRM route has a non-left driving side")
        try:
            coordinates = [tuple(point) for point in route["geometry"]["coordinates"]]
            distance = float(route["distance"])
            duration = float(route["duration"])
            if len(coordinates) < 2 or len(coordinates) > 20_000 or distance <= 0 or duration <= 0:
                raise ValueError("Invalid geometry or route metrics")
            if any(len(point) != 2 or not (-180 <= point[0] <= 180 and -90 <= point[1] <= 90)
                   for point in coordinates):
                raise ValueError("Invalid route coordinate")
        except (KeyError, TypeError, ValueError) as exc:
            raise RoutingUnavailable("OSRM returned invalid route data") from exc
        return RouteResult(coordinates, distance, duration, "osrm", True)
