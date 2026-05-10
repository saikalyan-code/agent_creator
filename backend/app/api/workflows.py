from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified

from app.database import get_db
from app.models import WorkflowAgentBinding, WorkflowRun, WorkflowTemplate
from app.runtime.dag_workflow import plan_workflow
from app.runtime.workflow_langgraph_export import remove_workflow_langgraph_export, write_workflow_langgraph_export
from app.schemas import WorkflowCreate, WorkflowPatch, WorkflowTemplateOut

router = APIRouter(prefix="/workflows", tags=["workflows"])

_PIPELINE_KINDS = frozenset({"pipeline", "custom_ui"})


def _kind_ok(kind: str) -> bool:
    return kind in _PIPELINE_KINDS


@router.get("", response_model=list[WorkflowTemplateOut])
async def list_workflows(db: AsyncSession = Depends(get_db)):
    res = await db.execute(select(WorkflowTemplate))
    return list(res.scalars().all())


@router.get("/{workflow_id}", response_model=WorkflowTemplateOut)
async def get_workflow(workflow_id: str, db: AsyncSession = Depends(get_db)):
    res = await db.execute(select(WorkflowTemplate).where(WorkflowTemplate.id == workflow_id))
    wf = res.scalar_one_or_none()
    if not wf:
        raise HTTPException(404, "workflow not found")
    return wf


@router.post("", response_model=WorkflowTemplateOut)
async def create_workflow(payload: WorkflowCreate, db: AsyncSession = Depends(get_db)):
    if payload.template_kind != "pipeline":
        raise HTTPException(400, "template_kind must be pipeline")

    taken = await db.execute(select(WorkflowTemplate).where(WorkflowTemplate.slug == payload.slug))
    if taken.scalar_one_or_none():
        raise HTTPException(409, "slug already exists")

    wf = WorkflowTemplate(
        slug=payload.slug.strip(),
        name=payload.name.strip(),
        description=payload.description.strip(),
        template_kind="pipeline",
        definition_json=payload.definition_json or {},
    )
    db.add(wf)
    await db.commit()
    await db.refresh(wf)
    write_workflow_langgraph_export(wf)
    return wf


@router.patch("/{workflow_id}", response_model=WorkflowTemplateOut)
async def patch_workflow(workflow_id: str, payload: WorkflowPatch, db: AsyncSession = Depends(get_db)):
    res = await db.execute(select(WorkflowTemplate).where(WorkflowTemplate.id == workflow_id))
    wf = res.scalar_one_or_none()
    if not wf:
        raise HTTPException(404, "workflow not found")

    data = payload.model_dump(exclude_unset=True)
    if "definition_json" in data and data["definition_json"] is not None:
        if not _kind_ok(wf.template_kind):
            raise HTTPException(400, "unsupported workflow kind")
        _, err = plan_workflow(data["definition_json"])
        if err:
            raise HTTPException(400, err)
        wf.definition_json = data["definition_json"]
        flag_modified(wf, "definition_json")
    if "name" in data and data["name"] is not None:
        wf.name = data["name"]
    if "description" in data and data["description"] is not None:
        wf.description = data["description"]

    await db.commit()
    await db.refresh(wf)
    write_workflow_langgraph_export(wf)
    return wf


@router.delete("/{workflow_id}")
async def delete_workflow(workflow_id: str, db: AsyncSession = Depends(get_db)):
    res = await db.execute(select(WorkflowTemplate).where(WorkflowTemplate.id == workflow_id))
    wf = res.scalar_one_or_none()
    if not wf:
        raise HTTPException(404, "workflow not found")

    r = await db.execute(select(WorkflowRun).where(WorkflowRun.workflow_id == wf.id).limit(1))
    if r.scalar_one_or_none():
        raise HTTPException(400, "workflow has runs; refusing delete")

    remove_workflow_langgraph_export(wf.id)
    await db.execute(delete(WorkflowAgentBinding).where(WorkflowAgentBinding.workflow_id == wf.id))
    await db.execute(delete(WorkflowTemplate).where(WorkflowTemplate.id == wf.id))
    await db.commit()
    return {"ok": True}
