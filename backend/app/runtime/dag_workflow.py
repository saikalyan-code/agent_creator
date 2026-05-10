"""Workflow graphs: DAG execution (parallel layers) or reactive sequential execution (cycles allowed)."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import Literal

from app.runtime.custom_ui_workflow import _node_kind


@dataclass(frozen=True)
class WorkflowStructure:
    by_id: dict[str, dict]
    start_id: str
    end_id: str
    preds: dict[str, set[str]]
    succs: dict[str, list[str]]


@dataclass(frozen=True)
class WorkflowExecutionPlan:
    mode: Literal["dag", "reactive"]
    layers: list[list[str]]
    structure: WorkflowStructure


def _reachable_forward(start: str, succs: dict[str, list[str]]) -> set[str]:
    seen: set[str] = {start}
    stack = [start]
    while stack:
        u = stack.pop()
        for v in succs.get(u, []):
            if v not in seen:
                seen.add(v)
                stack.append(v)
    return seen


def _reachable_backward(end: str, preds: dict[str, set[str]]) -> set[str]:
    seen: set[str] = {end}
    stack = [end]
    while stack:
        u = stack.pop()
        for v in preds.get(u, set()):
            if v not in seen:
                seen.add(v)
                stack.append(v)
    return seen


def parse_workflow_structure(definition: dict) -> tuple[WorkflowStructure | None, str | None]:
    nodes = definition.get("nodes") or []
    edges = definition.get("edges") or []
    if not nodes:
        return None, "definition_json.nodes is empty"

    by_id: dict[str, dict] = {str(n["id"]): n for n in nodes if "id" in n}

    starts = [nid for nid, n in by_id.items() if _node_kind(n) == "start"]
    ends = [nid for nid, n in by_id.items() if _node_kind(n) == "end"]
    if len(starts) != 1:
        return None, "workflow requires exactly one Start node"
    if len(ends) != 1:
        return None, "workflow requires exactly one End node"

    start_id, end_id = starts[0], ends[0]

    preds: dict[str, set[str]] = {nid: set() for nid in by_id}
    succs: dict[str, list[str]] = defaultdict(list)
    for e in edges:
        s, t = str(e.get("source", "")), str(e.get("target", ""))
        if s not in by_id or t not in by_id:
            return None, f"edge references unknown node: {s!r} -> {t!r}"
        preds[t].add(s)
        succs[s].append(t)

    if preds[start_id]:
        return None, "Start node must have no incoming edges"
    if succs[end_id]:
        return None, "End node must have no outgoing edges"

    all_ids = set(by_id.keys())
    fwd = _reachable_forward(start_id, dict(succs))
    if fwd != all_ids:
        return None, f"nodes not reachable from Start: {sorted(all_ids - fwd)}"

    back = _reachable_backward(end_id, preds)
    if back != all_ids:
        return None, f"nodes cannot reach End: {sorted(all_ids - back)}"

    executable = 0
    for nid, n in by_id.items():
        kind = _node_kind(n)
        if kind in ("agent", "orchestrator"):
            executable += 1
            aid = str((n.get("data") or {}).get("agent_id") or "").strip()
            if not aid:
                return None, f"node `{nid}` (kind {kind}) is missing agent_id"
        elif kind not in ("start", "end"):
            return None, f"unsupported node kind `{kind}` on node `{nid}`"

    if executable == 0:
        return None, "workflow must include at least one Agent or Orchestrator node"

    st = WorkflowStructure(
        by_id=by_id,
        start_id=start_id,
        end_id=end_id,
        preds={k: set(v) for k, v in preds.items()},
        succs=dict(succs),
    )
    return st, None


def compute_topological_layers(st: WorkflowStructure) -> list[list[str]] | None:
    preds_mut = {nid: set(ps) for nid, ps in st.preds.items()}
    layers: list[list[str]] = []
    completed: set[str] = set()
    remaining = set(st.by_id.keys())
    while remaining:
        ready = sorted([n for n in remaining if preds_mut[n].issubset(completed)])
        if not ready:
            return None
        layers.append(ready)
        completed.update(ready)
        remaining -= set(ready)
    return layers


def validate_reactive_sequential_constraints(st: WorkflowStructure) -> str | None:
    """Rules for reactive mode when the graph contains cycles (single-threaded simulator)."""
    outs_from_start = st.succs.get(st.start_id, [])
    if len(outs_from_start) != 1:
        return (
            "reactive graphs (with cycles) require Start to have exactly one outgoing edge — "
            "route everything through one entry node; acyclic DAGs may fan out from Start"
        )

    for nid, outs in st.succs.items():
        if nid == st.end_id:
            continue
        if not outs:
            return f"node `{nid}` has no outgoing edge — cannot reach End"
        kind = _node_kind(st.by_id[nid])
        if len(outs) > 1 and kind != "orchestrator":
            return (
                f"node `{nid}` has multiple outgoing edges — only Orchestrator nodes may branch "
                "when the workflow has cycles (emit JSON routing)"
            )
    return None


def plan_workflow(definition: dict) -> tuple[WorkflowExecutionPlan | None, str | None]:
    """Build an execution plan: DAG (layered) or reactive sequential (cycles)."""
    st, err = parse_workflow_structure(definition)
    if err or st is None:
        return None, err

    layers = compute_topological_layers(st)
    if layers is not None:
        return WorkflowExecutionPlan(mode="dag", layers=layers, structure=st), None

    err2 = validate_reactive_sequential_constraints(st)
    if err2:
        return None, err2
    return WorkflowExecutionPlan(mode="reactive", layers=[], structure=st), None


def validate_dag_definition(definition: dict) -> tuple[list[list[str]], str | None]:
    """Backward-compatible: layers only if acyclic; cycles return the historical error string."""
    plan, err = plan_workflow(definition)
    if err:
        return [], err
    if plan.mode != "dag":
        return [], "graph has a cycle or cannot be scheduled — remove cycles so Start can reach End"
    return plan.layers, None


def collect_agent_ids(definition: dict) -> list[str]:
    by_id = {str(n["id"]): n for n in (definition.get("nodes") or []) if "id" in n}
    out: list[str] = []
    for n in by_id.values():
        if _node_kind(n) in ("agent", "orchestrator"):
            aid = str((n.get("data") or {}).get("agent_id") or "").strip()
            if aid:
                out.append(aid)
    return sorted(set(out))
