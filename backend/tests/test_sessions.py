from fastapi.testclient import TestClient

from backend.app.main import app


def test_mock_session_safety() -> None:
    client = TestClient(app)
    created = client.post("/sessions")
    assert created.status_code == 201
    session_id = created.json()["session_id"]
    assert created.json()["source"] == "simulated"
    assert created.json()["road_clear"] is False

    running = client.post(f"/sessions/{session_id}/actions", json={"action": "start"})
    assert running.json()["mode"] == "running"
    assert running.json()["road_clear"] is False

    manual = client.post(f"/sessions/{session_id}/actions", json={"action": "manual_override"})
    assert manual.json()["mode"] == "manual"

    stopped = client.post(f"/sessions/{session_id}/actions", json={"action": "emergency_stop"})
    assert stopped.json()["mode"] == "emergency_stop"
    assert stopped.json()["speed_kmh"] == 0
    assert client.post(f"/sessions/{session_id}/actions", json={"action": "start"}).json()["mode"] == "emergency_stop"


def test_unknown_session_and_action() -> None:
    client = TestClient(app)
    assert client.get("/sessions/missing").status_code == 404
    session_id = client.post("/sessions").json()["session_id"]
    assert client.post(f"/sessions/{session_id}/actions", json={"action": "accelerate"}).status_code == 422
