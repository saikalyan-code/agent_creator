from __future__ import annotations

import threading
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.staticfiles import StaticFiles

from app.api.agents import router as agents_router
from app.api.runs import router as runs_router
from app.api.tools import router as tools_router
from app.api.ws import router as ws_router
from app.api.workflows import router as workflows_router
from app.config import get_settings
from app.database import init_db
from app.seed import ensure_demo_sqlite
from app.telegram.bot import run_bot_polling


@asynccontextmanager
async def lifespan(app: FastAPI):
    Path("data").mkdir(parents=True, exist_ok=True)
    await init_db()
    ensure_demo_sqlite()

    bot_thread: threading.Thread | None = None
    settings = get_settings()
    if settings.telegram_bot_token.strip():
        bot_thread = threading.Thread(target=run_bot_polling, name="telegram-bot", daemon=True)
        bot_thread.start()

    yield


app = FastAPI(title="Agent Orchestration Platform", lifespan=lifespan)
settings = get_settings()
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(agents_router)
app.include_router(tools_router)
app.include_router(workflows_router)
app.include_router(runs_router)
app.include_router(ws_router)


@app.get("/health")
async def health():
    return {"ok": True, "ollama_base_url": settings.ollama_base_url, "ollama_model": settings.ollama_model}


_static_root = Path(__file__).resolve().parent.parent / "static"
if (_static_root / "index.html").exists():
    app.mount("/", StaticFiles(directory=str(_static_root), html=True), name="frontend")
