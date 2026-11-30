"""FastAPI application entrypoint."""

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from .services.sessions import SessionStore

app = FastAPI(title="DriveMindAI Backend", version="0.1.0")
sessions = SessionStore()


class ActionRequest(BaseModel):
    action: str


@app.get("/health")
async def health_check() -> dict[str, str]:
    """Return service health status."""
    return {"status": "ok"}


@app.post("/sessions", status_code=201)
async def create_session() -> dict:
    return sessions.create().telemetry()


@app.get("/sessions/{session_id}")
async def get_session(session_id: str) -> dict:
    session = sessions.get(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found")
    return session.telemetry()


@app.post("/sessions/{session_id}/actions")
async def apply_action(session_id: str, request: ActionRequest) -> dict:
    if request.action not in {"start", "stop", "manual_override", "emergency_stop"}:
        raise HTTPException(status_code=422, detail="Unsupported action")
    session = sessions.transition(session_id, request.action)
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found")
    return session.telemetry()
