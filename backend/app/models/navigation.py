"""Route, progress, and location API contracts."""

from pydantic import BaseModel, Field


class RoutePlanRequest(BaseModel):
    session_id: str = Field(min_length=1)
    destination_latitude: float = Field(ge=5.7, le=10.1)
    destination_longitude: float = Field(ge=79.5, le=82.2)


class Route(BaseModel):
    id: str
    session_id: str
    coordinates: list[tuple[float, float]]  # GeoJSON order: longitude, latitude
    distance_m: float = Field(ge=0)
    duration_s: float = Field(ge=0)
    remaining_distance_m: float = Field(ge=0)
    remaining_duration_s: float = Field(ge=0)
    destination_latitude: float
    destination_longitude: float
    provider: str
    road_validated: bool
    traffic_side: str = "left"


class Location(BaseModel):
    name: str
    latitude: float
    longitude: float
    source: str
