import time

from fastapi.testclient import TestClient

from backend.app.main import create_app
from backend.app.services.sessions import SessionStore


def test_lifecycle_and_persistence(tmp_path):
    path = str(tmp_path / "sessions.sqlite3")
    with TestClient(create_app(path)) as client:
        assert client.get("/health").json() == {"status": "ok"}
        created = client.post("/api/sessions", json={"target_speed_kmh": 30})
        assert created.status_code == 201
        session_id = created.json()["id"]
        assert created.json()["state"] == "READY"
        assert created.json()["source"] == "simulated"
        assert created.json()["road_clear"] is False
        assert client.post(f"/api/sessions/{session_id}/pause").status_code == 409
        assert client.post(f"/api/sessions/{session_id}/start").json()["state"] == "RUNNING"
        with client.websocket_connect(f"/ws/sessions/{session_id}") as ws:
            message = ws.receive_json()
            assert message["type"] == "telemetry"
            assert message["session"]["id"] == session_id
            assert message["session"]["road_clear"] is False
        time.sleep(1.1)
        moving = client.get(f"/api/sessions/{session_id}").json()
        assert moving["longitude"] > created.json()["longitude"]
        assert moving["speed_kmh"] == 30
        assert client.post(f"/api/sessions/{session_id}/pause").json()["state"] == "PAUSED"
        assert client.post(f"/api/sessions/{session_id}/start").json()["state"] == "RUNNING"
        stopped = client.post(f"/api/sessions/{session_id}/stop").json()
        assert stopped["state"] == "STOPPED"
        assert stopped["speed_kmh"] == 0
        assert client.post(f"/api/sessions/{session_id}/start").status_code == 409
    store = SessionStore(path)
    assert store.get(session_id).state.value == "STOPPED"
    store.close()


def test_validation_missing_and_cors(tmp_path):
    with TestClient(create_app(str(tmp_path / "db.sqlite3"))) as client:
        assert client.post("/api/sessions", json={"start_latitude": 91}).status_code == 422
        assert client.post("/api/sessions", json={"target_speed_kmh": -1}).status_code == 422
        assert client.get("/api/sessions/missing").status_code == 404
        assert client.post("/api/sessions/missing/start").status_code == 404
        response = client.options("/api/sessions", headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "POST"})
        assert response.headers["access-control-allow-origin"] == "http://localhost:5173"
