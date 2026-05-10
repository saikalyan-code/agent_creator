from __future__ import annotations

from typing import Any

from langchain_core.tools import BaseTool

from app.runtime.tools.builtins import (
    calculator_tool,
    demo_sql_tool,
    sha256_hash_tool,
    web_search_tool,
    word_count_tool,
)

TOOL_REGISTRY: dict[str, BaseTool] = {
    "calculator": calculator_tool,
    "demo_sql": demo_sql_tool,
    "sha256_hash": sha256_hash_tool,
    "web_search": web_search_tool,
    "word_count": word_count_tool,
}


def list_tool_defs() -> list[dict[str, str]]:
    return [{"id": tid, "description": str(tool.description or "")} for tid, tool in sorted(TOOL_REGISTRY.items())]


def tools_for_agent(tools_json: list | dict | Any) -> list[BaseTool]:
    if isinstance(tools_json, dict):
        keys = list(tools_json.keys())
    elif isinstance(tools_json, list):
        keys = tools_json
    else:
        keys = []
    out: list[BaseTool] = []
    for k in keys:
        tid = str(k).strip()
        if tid and tid in TOOL_REGISTRY:
            out.append(TOOL_REGISTRY[tid])
    return out


def normalize_tool_ids(tools_json: list | dict | Any) -> list[str]:
    if isinstance(tools_json, dict):
        keys = list(tools_json.keys())
    elif isinstance(tools_json, list):
        keys = tools_json
    else:
        keys = []
    seen: set[str] = set()
    out: list[str] = []
    for k in keys:
        tid = str(k).strip()
        if tid and tid in TOOL_REGISTRY and tid not in seen:
            seen.add(tid)
            out.append(tid)
    return out
