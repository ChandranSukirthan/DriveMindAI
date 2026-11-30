import json

from fastapi.testclient import TestClient

from backend.app.main import create_app
from backend.app.services.navigation import MockRouter, NoRouteError, OsrmRouter, RoutingUnavailable


def test_mock_geocoder_route_progress_and_websocket(tmp_path):
    with TestClient(create_app(str(tmp_path / "routes.sqlite3"))) as client:
        places = client.get("/api/locations/search", params={"q": "Colombo"}).json()
        assert places and all(place["source"] == "mock" for place in places)
        assert client.get("/api/locations/search", params={"q": "x"}).status_code == 422
        session = client.post("/api/sessions", json={"target_speed_kmh": 50}).json()
        planned = client.post("/api/routes/plan", json={
            "session_id": session["id"], "destination_latitude": 6.9271,
            "destination_longitude": 79.8622})
        assert planned.status_code == 201
        route = planned.json()
        assert route["provider"] == "mock" and route["road_validated"] is False
        assert route["traffic_side"] == "left"
        assert route["distance_m"] > 0 and route["duration_s"] > 0
        assert len(route["coordinates"]) == 2
        assert client.post(f"/api/sessions/{session['id']}/start").status_code == 200
        with client.websocket_connect(f"/ws/sessions/{session['id']}") as ws:
            first = ws.receive_json()["session"]
            second = ws.receive_json()["session"]
        assert second["longitude"] > first["longitude"]
        assert second["route_id"] == route["id"]
        assert second["remaining_distance_m"] < route["distance_m"]
        progress = client.get(f"/api/routes/{route['id']}").json()
        assert progress["remaining_distance_m"] < route["distance_m"]
        assert client.post("/api/routes/plan", json={
            "session_id": session["id"], "destination_latitude": 7.0,
            "destination_longitude": 80.0}).status_code == 409


def test_invalid_coordinates_and_no_route(tmp_path):
    class UnreachableRouter:
        def plan(self, start, end):
            raise NoRouteError("No drivable route")

    with TestClient(create_app(str(tmp_path / "unreachable.sqlite3"), router=UnreachableRouter())) as client:
        session_id = client.post("/api/sessions", json={}).json()["id"]
        base = {"session_id": session_id, "destination_latitude": 7.0,
                "destination_longitude": 80.0}
        assert client.post("/api/routes/plan", json={**base, "destination_latitude": 91}).status_code == 422
        assert client.post("/api/routes/plan", json={**base, "destination_longitude": 0}).status_code == 422
        assert client.post("/api/routes/plan", json=base).status_code == 404
        assert client.get("/api/routes/missing").status_code == 404
        assert client.post("/api/routes/plan", json={**base, "session_id": "missing"}).status_code == 404


def test_osrm_road_geometry_and_left_hand_configuration(monkeypatch):
    class Response:
        def __enter__(self): return self
        def __exit__(self, *args): return None
        def read(self):
            return json.dumps({"code": "Ok", "routes": [{"distance": 1000,
                "duration": 120, "geometry": {"coordinates": [[79.8612, 6.9271],
                [79.87, 6.93]]}, "legs": [{"steps": [{"driving_side": "left"}]}]}]}).encode()

    captured = []
    def fake_open(url, timeout):
        captured.append(url)
        return Response()

    monkeypatch.setattr("backend.app.services.navigation.urlopen", fake_open)
    result = OsrmRouter("http://localhost:5000").plan((79.8612, 6.9271), (79.87, 6.93))
    assert result.road_validated is True
    assert result.provider == "osrm"
    assert "geometries=geojson" in captured[0]
    assert "steps=true" in captured[0]
    assert "route/v1/driving/79.861200,6.927100;79.870000,6.930000" in captured[0]
    # A routing result never claims to configure the driving side itself;
    # the API advertises Sri Lanka's left-hand setting separately.


def test_arrival_on_short_mock_route(tmp_path):
    from backend.app.services.sessions import SessionStore
    from backend.app.models.session import CreateSession
    store = SessionStore(str(tmp_path / "arrival.sqlite3"))
    session = store.create(CreateSession(target_speed_kmh=30))
    result = MockRouter().plan((session.longitude, session.latitude), (session.longitude + 0.0001, session.latitude))
    route = store.save_route(session.id, (session.longitude + 0.0001, session.latitude), result)
    store.transition(session.id, "start")
    store.advance(10)
    arrived = store.get(session.id)
    assert arrived.state.value == "ARRIVED"
    assert arrived.remaining_distance_m == 0
    assert arrived.speed_kmh == 0
    assert store.get_route(route.id).remaining_duration_s == 0
    store.close()


def test_osrm_rejects_wrong_driving_side_and_unavailable(monkeypatch):
    import pytest
    from urllib.error import URLError

    class Response:
        def __enter__(self): return self
        def __exit__(self, *args): return None
        def read(self):
            return json.dumps({"code": "Ok", "routes": [{"distance": 100,
                "duration": 20, "geometry": {"coordinates": [[79.8, 6.9], [79.81, 6.9]]},
                "legs": [{"steps": [{"driving_side": "right"}]}]}]}).encode()

    router = OsrmRouter("http://localhost:5000")
    monkeypatch.setattr("backend.app.services.navigation.urlopen", lambda *args, **kwargs: Response())
    with pytest.raises(NoRouteError):
        router.plan((79.8, 6.9), (79.81, 6.9))

    def offline(*args, **kwargs): raise URLError("offline")
    monkeypatch.setattr("backend.app.services.navigation.urlopen", offline)
    with pytest.raises(RoutingUnavailable):
        router.plan((79.8, 6.9), (79.81, 6.9))


def test_osrm_no_segment_http_error(monkeypatch):
    import io
    import pytest
    from urllib.error import HTTPError

    def no_segment(*args, **kwargs):
        raise HTTPError("http://localhost:5000", 400, "Bad Request", {},
                        io.BytesIO(b'{"code":"NoSegment"}'))

    monkeypatch.setattr("backend.app.services.navigation.urlopen", no_segment)
    with pytest.raises(NoRouteError):
        OsrmRouter("http://localhost:5000").plan((79.8, 6.9), (79.81, 6.9))
