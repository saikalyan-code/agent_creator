from __future__ import annotations

import pprint
from pathlib import Path
from typing import TYPE_CHECKING

from app.runtime.custom_ui_workflow import _node_kind
from app.runtime.dag_workflow import plan_workflow

if TYPE_CHECKING:
    from app.models import WorkflowTemplate

EXPORT_ROOT = Path(__file__).resolve().parent.parent.parent / "generated_langgraph"


def workflow_export_path(workflow_id: str) -> Path:
    return EXPORT_ROOT / f"workflow_{workflow_id}.py"


def remove_workflow_langgraph_export(workflow_id: str) -> None:
    p = workflow_export_path(workflow_id)
    try:
        p.unlink(missing_ok=True)
    except TypeError:
        try:
            p.unlink()
        except FileNotFoundError:
            pass


def _edge_comment_lines(definition: dict) -> list[str]:
    edges = definition.get("edges") or []
    if not edges:
        return ["# (no edges)"]
    lines = ["# Edges (source -> target):"]
    for e in edges:
        lines.append(f"#   {str(e.get('source'))!r} -> {str(e.get('target'))!r}")
    return lines


def _render_file(wf: WorkflowTemplate) -> str:
    definition = wf.definition_json or {}
    plan, verr = plan_workflow(definition)
    mode = plan.mode if plan else ""
    layers = plan.layers if plan and plan.mode == "dag" else []

    header = [
        "# -*- coding: utf-8 -*-",
        f"# Auto-generated workflow export ({mode or 'invalid'} workflow)",
        f"# workflow_id: {wf.id}",
        f"# slug: {wf.slug}",
        f"# template_kind: {wf.template_kind}",
        f"# name: {wf.name.replace(chr(10), ' ')}",
        "",
    ]
    if wf.description.strip():
        d = wf.description.strip().replace("\n", "\n# ")
        header.append(f"# description: {d}")
        header.append("")

    if verr:
        header.append(f"# Validation note: {verr}")
        header.append("# Fix the workflow graph in the UI and save again to refresh this file.")
        header.append("")

    agent_bindings: list[tuple[str, str]] = []
    if not verr and plan:
        by_id = plan.structure.by_id
        if plan.mode == "dag":
            for layer in plan.layers:
                for nid in layer:
                    node = by_id.get(nid)
                    if not node:
                        continue
                    k = _node_kind(node)
                    if k in ("agent", "orchestrator"):
                        aid = str((node.get("data") or {}).get("agent_id") or "").strip()
                        if aid:
                            agent_bindings.append((nid, aid))
        else:
            for nid in sorted(by_id.keys()):
                node = by_id[nid]
                k = _node_kind(node)
                if k in ("agent", "orchestrator"):
                    aid = str((node.get("data") or {}).get("agent_id") or "").strip()
                    if aid:
                        agent_bindings.append((nid, aid))

    lines = header
    lines.extend(
        [
            '"""',
            "Regenerated when the workflow is created or saved.",
            "",
            "Runtime execution: app.runtime.runner uses DAG layers when acyclic; cyclic graphs run in",
            '"reactive" mode (single thread, orchestrator JSON routing when it has multiple outgoing edges).',
            "Each Agent / Orchestrator node runs invoke_agent_step with the growing transcript.",
            "",
            "This file is a snapshot for review / tooling — not required at runtime.",
            '"""',
            "",
            "from __future__ import annotations",
            "",
            "from typing_extensions import TypedDict",
            "",
            "",
            "class WorkflowState(TypedDict, total=False):",
            '    """Shared state keys while agents run (see runner.execute_run)."""',
            "    user_input: str",
            "    transcript: str",
            "    last_output: str",
            "    agg_prompt_tokens: int",
            "    agg_completion_tokens: int",
            "",
            "",
        ]
    )

    wf_def = pprint.pformat(definition, width=100, compact=False, sort_dicts=False)
    lines.append(f"WORKFLOW_DEFINITION: dict = {wf_def}")
    lines.append("")
    layers_repr = pprint.pformat(layers, width=100) if layers else "[]"
    lines.append(f"EXECUTION_MODE: str = {mode!r}")
    lines.append(f"EXECUTION_LAYERS: list[list[str]] = {layers_repr}")
    lines.append("")
    lines.append("# DAG: layers are topological batches. Reactive: layers empty; runner walks edges until End.")
    lines.append("")
    lines.append(f"AGENT_NODE_BINDINGS_IN_ORDER: list[tuple[str, str]] = {repr(agent_bindings)}")
    lines.append("")
    lines.append("# (graph_node_id, agents.id UUID)")
    lines.append("")
    lines.extend(_edge_comment_lines(definition))
    lines.append("")
    lines.append("")
    lines.append("# --- See ---")
    lines.append("# app.runtime.dag_workflow.plan_workflow")
    lines.append("# app.runtime.runner.execute_run")

    return "\n".join(lines) + "\n"


def write_workflow_langgraph_export(wf: WorkflowTemplate) -> Path:
    """Write or overwrite generated workflow snapshot file for this workflow."""
    path = workflow_export_path(wf.id)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(_render_file(wf), encoding="utf-8")
    return path
