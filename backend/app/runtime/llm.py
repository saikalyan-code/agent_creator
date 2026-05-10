from langchain_ollama import ChatOllama

from app.config import get_settings


def get_chat_model() -> ChatOllama:
    s = get_settings()
    return ChatOllama(
        base_url=s.ollama_base_url,
        model=s.ollama_model,
        temperature=0.2,
    )


def extract_usage(ai_msg) -> tuple[int, int]:
    meta = getattr(ai_msg, "response_metadata", None) or {}
    pt = meta.get("prompt_eval_count") or meta.get("prompt_tokens") or 0
    ct = meta.get("eval_count") or meta.get("completion_tokens") or 0
    try:
        return int(pt), int(ct)
    except (TypeError, ValueError):
        return 0, 0
