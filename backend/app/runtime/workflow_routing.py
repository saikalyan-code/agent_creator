"""Parse orchestrator routing decisions from LLM output (reactive / cyclic graphs)."""

from __future__ import annotations

import json
import re
from typing import Any

_ROUTE_KEYS = ("workflow_route", "next_node", "route")


def parse_workflow_route(last_output: str, allowed_targets: list[str], end_id: str) -> str:
    """Pick the next graph node id from orchestrator output.

    The model should include a **flat JSON object** with one of:
    ``workflow_route``, ``next_node``, or ``route`` whose value is the **target node id**
    (must match a canvas node id), or ``\"end\"`` / ``\"__end__\"`` to jump to the End node.

    Example: ``{\"workflow_route\": \"agent_2\"}`` or ``{\"workflow_route\": \"end\"}``.
    """
    allowed_set = set(allowed_targets)

    text = (last_output or "").strip()
    if not text:
        raise ValueError(
            "orchestrator must emit JSON routing when it has multiple outgoing edges — "
            'e.g. {"workflow_route": "<next_node_id>"} or {"workflow_route": "end"}'
        )

    blob = text
    if "```" in blob:
        chunk = blob.split("```", 1)[1] if "```" in blob else blob
        if chunk.lower().startswith("json"):
            chunk = chunk[4:]
        blob = chunk.split("```", 1)[0].strip()

    candidates: list[dict[str, Any]] = []
    try:
        obj = json.loads(blob)
        if isinstance(obj, dict):
            candidates.append(obj)
    except json.JSONDecodeError:
        pass

    for m in re.finditer(r"\{[^{}]+\}", text):
        try:
            obj = json.loads(m.group())
            if isinstance(obj, dict):
                candidates.append(obj)
        except json.JSONDecodeError:
            continue

    def resolve(val: Any) -> str | None:
        if val is None or isinstance(val, bool):
            return None
        raw = str(val).strip()
        if raw in allowed_set:
            return raw
        if raw in ("end", "__end__", "END") and end_id in allowed_set:
            return end_id
        return None

    for obj in reversed(candidates):
        for key in _ROUTE_KEYS:
            if key not in obj:
                continue
            picked = resolve(obj[key])
            if picked is not None:
                return picked

    opts = ", ".join(sorted(allowed_set))
    raise ValueError(
        "could not parse orchestrator routing from output — include a flat JSON object such as "
        f'{{"workflow_route": "<node_id>"}} with one of: {opts}'
    )
