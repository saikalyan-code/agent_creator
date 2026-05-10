from __future__ import annotations

import asyncio
import time

import httpx
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes, MessageHandler, filters

from app.config import get_settings


_chat_workflow_slug: dict[str, str] = {}
_workflow_id_cache: dict[str, str] = {}


def _refresh_workflow_cache() -> None:
    settings = get_settings()
    r = httpx.get(f"{settings.backend_public_url.rstrip('/')}/workflows", timeout=30)
    r.raise_for_status()
    _workflow_id_cache.clear()
    for wf in r.json():
        _workflow_id_cache[str(wf["slug"])] = str(wf["id"])


def _enqueue_http(slug: str, chat_id: str, text: str) -> str:
    settings = get_settings()
    if slug not in _workflow_id_cache:
        _refresh_workflow_cache()
    wf_id = _workflow_id_cache.get(slug)
    if wf_id is None:
        raise RuntimeError(f"unknown workflow slug `{slug}`")

    r = httpx.post(
        f"{settings.backend_public_url.rstrip('/')}/runs",
        json={
            "workflow_id": wf_id,
            "input_text": text,
            "channel": "telegram",
            "telegram_chat_id": str(chat_id),
        },
        timeout=30,
    )
    r.raise_for_status()
    return str(r.json()["id"])


async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.effective_message.reply_text(
        "Agent orchestration bot.\n"
        "Create agents + a workflow in the web UI first.\n"
        "/workflow <slug> — slug comes from your saved workflow\n"
        "Then send a message to run it."
    )


async def cmd_workflow(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.effective_chat is None:
        return
    cid = str(update.effective_chat.id)
    args = context.args or []
    if len(args) != 1:
        await update.effective_message.reply_text("Usage: /workflow <slug>")
        return
    slug = args[0].strip()
    try:
        _refresh_workflow_cache()
    except Exception:
        pass
    if slug not in _workflow_id_cache:
        await update.effective_message.reply_text(
            f"Unknown workflow slug `{slug}`. Create one in the UI, then try again."
        )
        return
    _chat_workflow_slug[cid] = slug
    await update.effective_message.reply_text(f"Active workflow: {slug}")


async def on_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.effective_chat is None or update.effective_message is None:
        return
    cid = str(update.effective_chat.id)
    slug = _chat_workflow_slug.get(cid)
    if not slug:
        await update.effective_message.reply_text("Run /workflow <slug> first (slug from the UI).")
        return
    text = update.effective_message.text or ""
    if not text.strip():
        return
    try:
        run_id = _enqueue_http(slug, cid, text)
        await update.effective_message.reply_text(f"Started run `{run_id}` — processing…")
    except Exception as e:
        await update.effective_message.reply_text(f"Failed to start run: {e}")


def build_application() -> Application:
    settings = get_settings()
    application = Application.builder().token(settings.telegram_bot_token).build()
    application.add_handler(CommandHandler("start", cmd_start))
    application.add_handler(CommandHandler("workflow", cmd_workflow))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_text))
    return application


def run_bot_polling() -> None:
    settings = get_settings()
    if not settings.telegram_bot_token.strip():
        return
    # Uvicorn installs uvloop on the main thread; PTB runs in a daemon thread — use stdlib
    # asyncio (not uvloop) and skip signal handlers (only allowed on the main thread).
    asyncio.set_event_loop_policy(asyncio.DefaultEventLoopPolicy())
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    time.sleep(1.0)
    try:
        _refresh_workflow_cache()
    except Exception:
        pass
    application = build_application()
    application.run_polling(drop_pending_updates=True, stop_signals=())
