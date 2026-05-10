from __future__ import annotations

import logging

import httpx

from app.config import get_settings

logger = logging.getLogger(__name__)

# https://core.telegram.org/bots/api#sendmessage
TG_MAX_MESSAGE_LEN = 4096


async def notify_run_finished(chat_id: str | None, run_id: str, status: str, output_text: str) -> None:
    """Best-effort Telegram reply when a workflow run ends (started from Telegram)."""
    cid = (chat_id or "").strip()
    if not cid:
        return
    settings = get_settings()
    token = settings.telegram_bot_token.strip()
    if not token:
        return

    prefix = f"Run {run_id[:8]}… — {status}\n\n"
    body = (output_text or "").strip() or "(no output)"
    room = TG_MAX_MESSAGE_LEN - len(prefix)
    if room < 80:
        room = 80
    if len(body) > room:
        body = body[: room].rstrip() + "\n\n(truncated)"

    text = prefix + body
    if len(text) > TG_MAX_MESSAGE_LEN:
        text = text[: TG_MAX_MESSAGE_LEN - 12] + "\n\n(truncated)"

    url = f"https://api.telegram.org/bot{token}/sendMessage"
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            r = await client.post(url, json={"chat_id": cid, "text": text})
            r.raise_for_status()
    except Exception:
        logger.exception("telegram send_run_finished failed for run_id=%s", run_id)
