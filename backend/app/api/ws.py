from __future__ import annotations

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.runtime.events_hub import hub

router = APIRouter(tags=["ws"])


@router.websocket("/ws/runs/{run_id}")
async def run_ws(run_id: str, websocket: WebSocket):
    await hub.connect(run_id, websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        await hub.disconnect(run_id, websocket)
