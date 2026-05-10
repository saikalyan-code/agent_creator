from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import ChatMessage, RunEvent, WorkflowRun, WorkflowTemplate
from app.runtime.runner import execute_run_background
from app.schemas import ChatMessageOut, RunCreate, RunEventOut, WorkflowRunOut

router = APIRouter(prefix="/runs", tags=["runs"])


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


@router.post("", response_model=WorkflowRunOut)
async def create_run(payload: RunCreate, db: AsyncSession = Depends(get_db)):
    wf_res = await db.execute(select(WorkflowTemplate).where(WorkflowTemplate.id == payload.workflow_id))
    wf = wf_res.scalar_one_or_none()
    if not wf:
        raise HTTPException(404, "workflow not found")

    run_id = str(uuid.uuid4())
    run = WorkflowRun(
        id=run_id,
        workflow_id=payload.workflow_id,
        status="queued",
        input_text=payload.input_text,
        telegram_chat_id=payload.telegram_chat_id,
        tokens_prompt=0,
        tokens_completion=0,
        started_at=None,
        ended_at=None,
    )
    um = ChatMessage(
        id=str(uuid.uuid4()),
        run_id=run_id,
        role="user",
        agent_name=None,
        content=payload.input_text,
        channel=payload.channel,
        telegram_chat_id=payload.telegram_chat_id,
        created_at=_utcnow(),
    )
    db.add(run)
    db.add(um)
    await db.commit()
    await db.refresh(run)

    asyncio.create_task(execute_run_background(run_id))
    return run


@router.get("", response_model=list[WorkflowRunOut])
async def list_runs(db: AsyncSession = Depends(get_db)):
    res = await db.execute(select(WorkflowRun).order_by(WorkflowRun.id.desc()))
    return list(res.scalars().all())


@router.get("/{run_id}/events", response_model=list[RunEventOut])
async def list_events(run_id: str, db: AsyncSession = Depends(get_db)):
    res = await db.execute(select(WorkflowRun).where(WorkflowRun.id == run_id))
    if res.scalar_one_or_none() is None:
        raise HTTPException(404, "run not found")
    ev = await db.execute(select(RunEvent).where(RunEvent.run_id == run_id).order_by(RunEvent.created_at.asc()))
    return list(ev.scalars().all())


@router.get("/{run_id}/messages", response_model=list[ChatMessageOut])
async def list_messages(run_id: str, db: AsyncSession = Depends(get_db)):
    res = await db.execute(select(WorkflowRun).where(WorkflowRun.id == run_id))
    if res.scalar_one_or_none() is None:
        raise HTTPException(404, "run not found")
    q = await db.execute(select(ChatMessage).where(ChatMessage.run_id == run_id).order_by(ChatMessage.created_at.asc()))
    return list(q.scalars().all())


@router.get("/{run_id}", response_model=WorkflowRunOut)
async def get_run(run_id: str, db: AsyncSession = Depends(get_db)):
    res = await db.execute(select(WorkflowRun).where(WorkflowRun.id == run_id))
    r = res.scalar_one_or_none()
    if not r:
        raise HTTPException(404, "run not found")
    return r
