from __future__ import annotations

import uuid
from collections.abc import Awaitable, Callable
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import AsyncSessionLocal
from app.models import Agent, RunEvent, WorkflowRun, WorkflowTemplate
from app.runtime.agent_invoke import invoke_agent_step
from app.runtime.custom_ui_workflow import _node_kind, initial_custom_ui_state
from app.runtime.dag_workflow import WorkflowExecutionPlan, collect_agent_ids, plan_workflow
from app.runtime.workflow_routing import parse_workflow_route
from app.runtime.events_hub import hub
from app.telegram.outbound import notify_run_finished

MAX_REACTIVE_STEPS = 256


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


async def _emit(
    db: AsyncSession,
    run_id: str,
    kind: str,
    agent_name: str | None,
    payload: dict[str, Any] | None,
) -> None:
    ev = RunEvent(
        id=str(uuid.uuid4()),
        run_id=run_id,
        kind=kind,
        agent_name=agent_name,
        payload_json=payload or {},
        created_at=_utcnow(),
    )
    db.add(ev)
    await db.commit()
    await hub.broadcast(
        run_id,
        {
            "kind": kind,
            "agent_name": agent_name,
            "payload": payload or {},
            "created_at": ev.created_at.isoformat(),
        },
    )


async def _execute_dag_layers(
    exec_plan: WorkflowExecutionPlan,
    by_id: dict[str, dict],
    agents_by_id: dict[str, Agent],
    acc: dict[str, Any],
    db: AsyncSession,
    run_id: str,
    emit_step_trace: Callable[[list[Any]], Awaitable[None]],
) -> None:
    for layer in exec_plan.layers:
        for node_id in layer:
            node = by_id[node_id]
            kind = _node_kind(node)

            if kind == "start":
                await _emit(db, run_id, "dag_node", node_id, {"phase": "start"})
                await _emit(
                    db,
                    run_id,
                    "agent_step",
                    node_id,
                    {
                        "keys": ["start"],
                        "prompt_tokens": acc.get("agg_prompt_tokens"),
                        "completion_tokens": acc.get("agg_completion_tokens"),
                    },
                )
                continue

            if kind == "end":
                await _emit(db, run_id, "dag_node", node_id, {"phase": "end"})
                await _emit(
                    db,
                    run_id,
                    "agent_step",
                    node_id,
                    {
                        "keys": ["end"],
                        "prompt_tokens": acc.get("agg_prompt_tokens"),
                        "completion_tokens": acc.get("agg_completion_tokens"),
                    },
                )
                continue

            if kind in ("agent", "orchestrator"):
                agent_id = str((node.get("data") or {}).get("agent_id") or "").strip()
                agent = agents_by_id[agent_id]
                content, pt, ct, step_trace = await invoke_agent_step(
                    agent, acc["user_input"], acc.get("transcript") or ""
                )
                await emit_step_trace(step_trace)
                block = f"[{agent.name}]\n{content}"
                transcript = (acc.get("transcript") or "").strip()
                acc["transcript"] = f"{transcript}\n\n---\n{block}".strip()
                acc["last_output"] = content
                acc["agg_prompt_tokens"] = int(acc.get("agg_prompt_tokens", 0)) + pt
                acc["agg_completion_tokens"] = int(acc.get("agg_completion_tokens", 0)) + ct
                await _emit(
                    db,
                    run_id,
                    "agent_step",
                    node_id,
                    {
                        "keys": ["transcript", "last_output", "agg_prompt_tokens", "agg_completion_tokens"],
                        "prompt_tokens": acc.get("agg_prompt_tokens"),
                        "completion_tokens": acc.get("agg_completion_tokens"),
                    },
                )
                continue

            raise RuntimeError(f"unhandled node kind {kind!r} on {node_id}")


async def _execute_reactive(
    exec_plan: WorkflowExecutionPlan,
    by_id: dict[str, dict],
    agents_by_id: dict[str, Agent],
    acc: dict[str, Any],
    db: AsyncSession,
    run_id: str,
    emit_step_trace: Callable[[list[Any]], Awaitable[None]],
) -> None:
    st = exec_plan.structure
    succs = st.succs
    cur = st.start_id
    visits = 0

    while True:
        visits += 1
        if visits > MAX_REACTIVE_STEPS:
            raise ValueError(
                f"reactive workflow exceeded {MAX_REACTIVE_STEPS} node visits — "
                "route to End when finished or tighten orchestrator prompts"
            )

        node = by_id[cur]
        kind = _node_kind(node)

        if kind == "end" or cur == st.end_id:
            await _emit(db, run_id, "dag_node", cur, {"phase": "end"})
            await _emit(
                db,
                run_id,
                "agent_step",
                cur,
                {
                    "keys": ["end"],
                    "prompt_tokens": acc.get("agg_prompt_tokens"),
                    "completion_tokens": acc.get("agg_completion_tokens"),
                },
            )
            return

        if kind == "start":
            await _emit(db, run_id, "dag_node", cur, {"phase": "start"})
            await _emit(
                db,
                run_id,
                "agent_step",
                cur,
                {
                    "keys": ["start"],
                    "prompt_tokens": acc.get("agg_prompt_tokens"),
                    "completion_tokens": acc.get("agg_completion_tokens"),
                },
            )
            outs = succs.get(cur, [])
            if len(outs) != 1:
                raise RuntimeError("internal error: reactive mode requires Start to have exactly one outgoing edge")
            cur = outs[0]
            continue

        if kind in ("agent", "orchestrator"):
            agent_id = str((node.get("data") or {}).get("agent_id") or "").strip()
            agent = agents_by_id[agent_id]
            content, pt, ct, step_trace = await invoke_agent_step(
                agent, acc["user_input"], acc.get("transcript") or ""
            )
            await emit_step_trace(step_trace)
            block = f"[{agent.name}]\n{content}"
            transcript = (acc.get("transcript") or "").strip()
            acc["transcript"] = f"{transcript}\n\n---\n{block}".strip()
            acc["last_output"] = content
            acc["agg_prompt_tokens"] = int(acc.get("agg_prompt_tokens", 0)) + pt
            acc["agg_completion_tokens"] = int(acc.get("agg_completion_tokens", 0)) + ct
            await _emit(
                db,
                run_id,
                "agent_step",
                cur,
                {
                    "keys": ["transcript", "last_output", "agg_prompt_tokens", "agg_completion_tokens"],
                    "prompt_tokens": acc.get("agg_prompt_tokens"),
                    "completion_tokens": acc.get("agg_completion_tokens"),
                },
            )
            outs = succs.get(cur, [])
            if not outs:
                raise RuntimeError(f"node `{cur}` has no outgoing edge — wire to End or another node")
            if len(outs) == 1:
                cur = outs[0]
            else:
                cur = parse_workflow_route(acc.get("last_output") or "", outs, st.end_id)
            continue

        raise RuntimeError(f"unhandled node kind {kind!r} on {cur}")


async def execute_run(db: AsyncSession, run_id: str) -> None:
    res = await db.execute(select(WorkflowRun).where(WorkflowRun.id == run_id))
    run = res.scalar_one_or_none()
    if not run:
        return
    wf_res = await db.execute(select(WorkflowTemplate).where(WorkflowTemplate.id == run.workflow_id))
    wf = wf_res.scalar_one()

    run.status = "running"
    run.started_at = _utcnow()
    await db.commit()

    await _emit(db, run_id, "run_started", None, {"workflow_slug": wf.slug})

    try:
        if wf.template_kind not in ("pipeline", "custom_ui"):
            raise RuntimeError(f"unsupported workflow kind: {wf.template_kind}")

        definition = wf.definition_json or {}
        exec_plan, verr = plan_workflow(definition)
        if verr or exec_plan is None:
            raise ValueError(verr or "invalid workflow")

        agent_ids = collect_agent_ids(definition)
        ares = await db.execute(select(Agent).where(Agent.id.in_(agent_ids)))
        agents_list = list(ares.scalars().all())
        agents_by_id = {a.id: a for a in agents_list}
        if len(agents_by_id) != len(agent_ids):
            missing = sorted(set(agent_ids) - set(agents_by_id))
            raise ValueError(f"missing agents: {missing}")

        by_id: dict[str, dict] = {str(n["id"]): n for n in (definition.get("nodes") or []) if "id" in n}

        async def emit_step_trace(trace: list[Any]) -> None:
            if not isinstance(trace, list):
                return
            for entry in trace:
                if not isinstance(entry, dict):
                    continue
                ek = str(entry.get("kind") or "").strip()
                if not ek:
                    continue
                await _emit(
                    db,
                    run_id,
                    ek,
                    entry.get("agent_name"),
                    entry.get("payload") if isinstance(entry.get("payload"), dict) else {},
                )

        acc: dict[str, Any] = dict(initial_custom_ui_state(run.input_text))

        if exec_plan.mode == "dag":
            await _execute_dag_layers(
                exec_plan,
                by_id,
                agents_by_id,
                acc,
                db,
                run_id,
                emit_step_trace,
            )
        else:
            await _execute_reactive(
                exec_plan,
                by_id,
                agents_by_id,
                acc,
                db,
                run_id,
                emit_step_trace,
            )

        run.output_text = acc.get("last_output") or acc.get("transcript") or ""
        run.tokens_prompt = int(acc.get("agg_prompt_tokens") or 0)
        run.tokens_completion = int(acc.get("agg_completion_tokens") or 0)

        run.status = "completed"

    except Exception as e:
        run.status = "failed"
        run.output_text = str(e)
        await _emit(db, run_id, "run_failed", None, {"error": str(e)})
    finally:
        run.ended_at = _utcnow()
        await db.commit()
        await hub.broadcast(run_id, {"kind": "run_finished", "status": run.status})
        await notify_run_finished(
            run.telegram_chat_id,
            run_id,
            run.status or "",
            run.output_text or "",
        )


async def execute_run_background(run_id: str) -> None:
    async with AsyncSessionLocal() as session:
        await execute_run(session, run_id)
