from __future__ import annotations

import json
from typing import Any

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage

from app.models import Agent
from app.runtime.llm import extract_usage, get_chat_model
from app.runtime.tools.registry import tools_for_agent

_TRACE_CONTENT_LIMIT = 12_000
_TRACE_TOOL_OUT_LIMIT = 8_000


def _truncate(text: str, limit: int) -> str:
    s = text or ""
    if len(s) <= limit:
        return s
    return f"{s[:limit]}\n… [truncated, {len(s)} chars total]"


def _json_safe_payload(obj: Any) -> Any:
    try:
        return json.loads(json.dumps(obj, default=str))
    except Exception:
        return {"repr": str(obj)}


def _coerce_tool_args(raw: Any) -> dict[str, Any]:
    if raw is None:
        return {}
    if isinstance(raw, dict):
        return dict(raw)
    md = getattr(raw, "model_dump", None)
    if callable(md):
        try:
            return dict(md())
        except Exception:
            pass
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
            return parsed if isinstance(parsed, dict) else {"value": parsed}
        except Exception:
            return {"raw": raw}
    return {"value": str(raw)}


async def invoke_agent_step(agent: Agent, user_input: str, transcript: str) -> tuple[str, int, int, list[dict[str, Any]]]:
    """Run one agent turn with optional tool calling (Ollama + LangChain).

    Returns final assistant text, token counts, and a serializable trace for UI / RunEvent rows.
    """
    trace: list[dict[str, Any]] = []
    tool_objs = tools_for_agent(agent.tools_json)
    llm = get_chat_model()
    sys = agent.system_prompt or "You are a helpful assistant."
    human = (
        f"User request:\n{user_input}\n\n"
        f"Workflow transcript so far:\n{(transcript or '').strip() or '(empty)'}\n\n"
        "Continue this workflow step. Use tools only when they clearly help."
    )
    messages = [SystemMessage(content=sys), HumanMessage(content=human)]
    pt_total = 0
    ct_total = 0
    bound = llm.bind_tools(tool_objs) if tool_objs else llm

    for _ in range(8):
        ai = await bound.ainvoke(messages)
        pt, ct = extract_usage(ai)
        pt_total += pt
        ct_total += ct

        tcalls = getattr(ai, "tool_calls", None) or []
        text_out = (getattr(ai, "content", None) or "").strip()

        if text_out or not tcalls:
            trace.append(
                {
                    "kind": "agent_llm",
                    "agent_name": agent.name,
                    "payload": _json_safe_payload(
                        {
                            "content": _truncate(text_out, _TRACE_CONTENT_LIMIT) if text_out else "(no assistant text)",
                            "tool_round": bool(tcalls),
                        }
                    ),
                }
            )

        if isinstance(ai, AIMessage) and not tcalls:
            return text_out, pt_total, ct_total, trace

        if not tcalls:
            return text_out, pt_total, ct_total, trace

        messages.append(ai)
        for tc in tcalls:
            name = tc.get("name")
            tid = str(tc.get("id") or name or "call")
            args = tc.get("args")
            if args is None:
                args = tc.get("arguments")
            args_d = _coerce_tool_args(args)

            trace.append(
                {
                    "kind": "agent_tool_call",
                    "agent_name": agent.name,
                    "payload": _json_safe_payload({"tool": name, "arguments": args_d}),
                }
            )

            fn = next((t for t in tool_objs if t.name == name), None)
            if fn is None:
                out = f"unknown tool: {name}"
            else:
                try:
                    out = fn.invoke(args_d if args_d else args)
                except Exception as e:
                    out = f"tool error: {e}"
            trace.append(
                {
                    "kind": "agent_tool_result",
                    "agent_name": agent.name,
                    "payload": _json_safe_payload(
                        {"tool": name, "output": _truncate(str(out), _TRACE_TOOL_OUT_LIMIT)}
                    ),
                }
            )
            messages.append(ToolMessage(content=str(out), tool_call_id=tid))

    trace.append(
        {
            "kind": "agent_llm",
            "agent_name": agent.name,
            "payload": {"content": "Stopped after tool-call limit.", "tool_round": False},
        }
    )
    return "Stopped after tool-call limit.", pt_total, ct_total, trace
