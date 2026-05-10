from __future__ import annotations

from collections import defaultdict
from collections.abc import Awaitable, Callable
from typing import Any

from langgraph.graph import END, START, StateGraph
from typing_extensions import TypedDict

from app.models import Agent
from app.runtime.agent_invoke import invoke_agent_step

TraceSink = Callable[[list[Any]], Awaitable[None]] | None


class CustomUIState(TypedDict, total=False):
    user_input: str
    transcript: str
    last_output: str
    agg_prompt_tokens: int
    agg_completion_tokens: int


def _node_kind(node: dict) -> str:
    data = node.get("data") or {}
    return str(data.get("kind") or node.get("kind") or "").strip()


def validate_linear_custom_definition(definition: dict) -> tuple[list[tuple[str, str]], str | None]:
    nodes = definition.get("nodes") or []
    edges = definition.get("edges") or []
    if not nodes:
        return [], "definition_json.nodes is empty"

    by_id: dict[str, dict] = {str(n["id"]): n for n in nodes if "id" in n}

    starts = [nid for nid, n in by_id.items() if _node_kind(n) == "start"]
    ends = [nid for nid, n in by_id.items() if _node_kind(n) == "end"]
    if len(starts) != 1:
        return [], "custom workflows require exactly one Start node"
    if len(ends) != 1:
        return [], "custom workflows require exactly one End node"

    out_map: dict[str, list[str]] = defaultdict(list)
    in_deg = defaultdict(int)
    for e in edges:
        s, t = str(e["source"]), str(e["target"])
        out_map[s].append(t)
        in_deg[t] += 1

    start_id = starts[0]
    end_id = ends[0]

    # branching checks
    for nid, outs in out_map.items():
        kind = _node_kind(by_id[nid])
        if kind == "end":
            if outs:
                return [], "End node must not have outgoing edges"
            continue
        if len(outs) > 1:
            return [], f"node `{nid}` branches; only linear workflows are supported"

    # walk start -> ... -> end
    path: list[str] = []
    cur = start_id
    seen: set[str] = set()
    while True:
        if cur in seen:
            return [], "cycle detected"
        seen.add(cur)
        path.append(cur)
        if cur == end_id:
            break
        outs = out_map.get(cur, [])
        if not outs:
            return [], f"broken path: no outgoing edge from `{cur}` to reach End"
        cur = outs[0]

    agents_seq: list[tuple[str, str]] = []
    for nid in path:
        kind = _node_kind(by_id[nid])
        if kind == "start":
            continue
        if kind == "end":
            continue
        if kind != "agent":
            return [], f"unsupported node kind on path: `{kind}` (`{nid}`)"
        data = by_id[nid].get("data") or {}
        agent_id = str(data.get("agent_id") or "").strip()
        if not agent_id:
            return [], f"agent node `{nid}` is missing agent_id"
        agents_seq.append((nid, agent_id))

    if not agents_seq:
        return [], "path must include at least one Agent node between Start and End"

    return agents_seq, None


def _make_agent_step(agent: Agent, trace_sink: TraceSink):
    async def step(state: CustomUIState) -> CustomUIState:
        content, pt, ct, step_trace = await invoke_agent_step(
            agent, state["user_input"], state.get("transcript") or ""
        )
        if trace_sink:
            await trace_sink(step_trace)
        block = f"[{agent.name}]\n{content}"
        transcript = (state.get("transcript") or "").strip()
        transcript = f"{transcript}\n\n---\n{block}".strip()
        return {
            "transcript": transcript,
            "last_output": content,
            "agg_prompt_tokens": state.get("agg_prompt_tokens", 0) + pt,
            "agg_completion_tokens": state.get("agg_completion_tokens", 0) + ct,
        }

    return step


def build_custom_ui_graph(
    definition: dict,
    agents_by_id: dict[str, Agent],
    trace_sink: TraceSink = None,
):
    seq, err = validate_linear_custom_definition(definition)
    if err:
        raise ValueError(err)

    missing = [aid for _, aid in seq if aid not in agents_by_id]
    if missing:
        raise ValueError(f"missing agents in database: {sorted(set(missing))}")

    g = StateGraph(CustomUIState)
    first_node_id, first_agent_id = seq[0]
    first_agent = agents_by_id[first_agent_id]
    g.add_node(first_node_id, _make_agent_step(first_agent, trace_sink))
    g.add_edge(START, first_node_id)

    prev = first_node_id
    for node_id, agent_id in seq[1:]:
        ag = agents_by_id[agent_id]
        g.add_node(node_id, _make_agent_step(ag, trace_sink))
        g.add_edge(prev, node_id)
        prev = node_id

    g.add_edge(prev, END)
    return g.compile()


def initial_custom_ui_state(user_input: str) -> dict[str, Any]:
    return {
        "user_input": user_input,
        "transcript": "",
        "last_output": "",
        "agg_prompt_tokens": 0,
        "agg_completion_tokens": 0,
    }
