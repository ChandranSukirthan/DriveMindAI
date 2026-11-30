from fastapi.testclient import TestClient
import time

from backend.app.main import create_app


def test_mock_simulator_api_websocket_manual_control_and_stop(tmp_path):
    with TestClient(create_app(str(tmp_path / "sim.sqlite3"), simulator_mode="mock")) as client:
        session = client.post("/api/sessions", json={}).json()
        session_id = session["id"]
        assert client.post("/api/simulator/connect", json={"session_id": session_id}).status_code == 200
        assert client.post("/api/simulator/load-world", json={"name": "MockColombo"}).status_code == 200
        assert client.post("/api/simulator/spawn", json={}).status_code == 200
        assert client.post("/api/sessions/" + session_id + "/start").status_code == 200
        assert client.post("/api/simulator/control", json={"throttle": 1, "steer": 0}).status_code == 200
        with client.websocket_connect(f"/ws/sessions/{session_id}") as ws:
            first = ws.receive_json()
            second = ws.receive_json()
        assert second["simulator"]["source"] == "mock"
        assert second["simulator"]["frame"] > first["simulator"]["frame"]
        assert second["session"]["source"] == "mock"
        assert second["session"]["longitude"] > session["longitude"]
        assert client.post("/api/simulator/emergency-stop").status_code == 200
        stopped = client.get(f"/api/sessions/{session_id}").json()
        assert stopped["state"] == "STOPPED" and stopped["speed_kmh"] == 0
        assert client.post("/api/simulator/control", json={"throttle": 1}).status_code == 409
        assert client.post("/api/simulator/disconnect").status_code == 200


def test_simulator_api_input_and_missing_session(tmp_path):
    with TestClient(create_app(str(tmp_path / "sim2.sqlite3"))) as client:
        assert client.post("/api/simulator/connect", json={"session_id": "missing"}).status_code == 404
        assert client.post("/api/simulator/control", json={"throttle": 2}).status_code == 422
        assert client.post("/api/simulator/spawn", json={"spawn_index": -1}).status_code == 422
        assert client.post("/api/simulator/follow-waypoints", json={"waypoints": []}).status_code == 422


def test_mock_waypoint_controller_arrival(tmp_path):
    with TestClient(create_app(str(tmp_path / "pid.sqlite3"), simulator_mode="mock")) as client:
        session_id = client.post("/api/sessions", json={}).json()["id"]
        client.post("/api/simulator/connect", json={"session_id": session_id})
        client.post("/api/simulator/spawn", json={})
        client.post(f"/api/sessions/{session_id}/start")
        response = client.post("/api/simulator/follow-waypoints", json={
            "waypoints": [{"x": 0.5, "y": 0, "target_speed_kmh": 10}]})
        assert response.status_code == 200
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline:
            if client.get(f"/api/sessions/{session_id}").json()["state"] == "ARRIVED":
                break
            time.sleep(0.05)
        assert client.get(f"/api/sessions/{session_id}").json()["state"] == "ARRIVED"
