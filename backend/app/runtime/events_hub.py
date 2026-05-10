from __future__ import annotations

import asyncio
import json
from typing import Any

from fastapi import WebSocket


class RunEventHub:
    def __init__(self) -> None:
        self._subscribers: dict[str, list[WebSocket]] = {}
        self._lock = asyncio.Lock()

    async def connect(self, run_id: str, ws: WebSocket) -> None:
        await ws.accept()
        async with self._lock:
            self._subscribers.setdefault(run_id, []).append(ws)

    async def disconnect(self, run_id: str, ws: WebSocket) -> None:
        async with self._lock:
            subs = self._subscribers.get(run_id, [])
            if ws in subs:
                subs.remove(ws)
            if not subs:
                self._subscribers.pop(run_id, None)

    async def broadcast(self, run_id: str, payload: dict[str, Any]) -> None:
        async with self._lock:
            subs = list(self._subscribers.get(run_id, []))
        dead: list[WebSocket] = []
        text = json.dumps(payload, default=str)
        for ws in subs:
            try:
                await ws.send_text(text)
            except Exception:
                dead.append(ws)
        if dead:
            async with self._lock:
                for ws in dead:
                    subs2 = self._subscribers.get(run_id, [])
                    if ws in subs2:
                        subs2.remove(ws)


hub = RunEventHub()
