"""Phase 1 simulation-only FastAPI application."""

import asyncio
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from .models.session import CreateSession, Session, Telemetry
from .services.sessions import InvalidTransition, SessionStore


def create_app(db_path: str | None = None) -> FastAPI:
    store = SessionStore(db_path or os.getenv("DATABASE_PATH", "backend/data/sessions.sqlite3"))

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        async def simulate() -> None:
            while True:
                await asyncio.sleep(1)
                store.advance(1)

        task = asyncio.create_task(simulate())
        try:
            yield
        finally:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
            store.close()

    app = FastAPI(title="AutoDrive SL", version="0.1.0", lifespan=lifespan)
    app.add_middleware(CORSMiddleware,
        allow_origins=os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(","),
        allow_credentials=False, allow_methods=["GET", "POST"], allow_headers=["Content-Type"])

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/api/sessions", response_model=Session, status_code=201)
    def create_session(request: CreateSession) -> Session:
        return store.create(request)

    @app.get("/api/sessions/{session_id}", response_model=Session)
    def get_session(session_id: str) -> Session:
        session = store.get(session_id)
        if session is None:
            raise HTTPException(404, "Session not found")
        return session

    def action(session_id: str, name: str) -> Session:
        try:
            session = store.transition(session_id, name)
        except InvalidTransition as exc:
            raise HTTPException(409, str(exc)) from exc
        if session is None:
            raise HTTPException(404, "Session not found")
        return session

    @app.post("/api/sessions/{session_id}/start", response_model=Session)
    def start(session_id: str) -> Session:
        return action(session_id, "start")

    @app.post("/api/sessions/{session_id}/pause", response_model=Session)
    def pause(session_id: str) -> Session:
        return action(session_id, "pause")

    @app.post("/api/sessions/{session_id}/stop", response_model=Session)
    def stop(session_id: str) -> Session:
        return action(session_id, "stop")

    @app.websocket("/ws/sessions/{session_id}")
    async def telemetry(websocket: WebSocket, session_id: str) -> None:
        if store.get(session_id) is None:
            await websocket.close(code=1008, reason="Session not found")
            return
        await websocket.accept()
        try:
            while True:
                session = store.get(session_id)
                if session is None:
                    await websocket.close(code=1008)
                    return
                await websocket.send_json(Telemetry(session=session).model_dump(mode="json"))
                await asyncio.sleep(1)
        except WebSocketDisconnect:
            pass

    return app


app = create_app()
