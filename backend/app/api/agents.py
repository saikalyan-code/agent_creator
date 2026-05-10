from __future__ import annotations

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import Agent
from app.runtime.tools.registry import normalize_tool_ids
from app.schemas import AgentCreate, AgentOut, AgentUpdate

router = APIRouter(prefix="/agents", tags=["agents"])


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


@router.get("", response_model=list[AgentOut])
async def list_agents(db: AsyncSession = Depends(get_db)):
    res = await db.execute(select(Agent).order_by(Agent.created_at.desc()))
    return list(res.scalars().all())


@router.post("", response_model=AgentOut)
async def create_agent(payload: AgentCreate, db: AsyncSession = Depends(get_db)):
    a = Agent(
        id=str(uuid.uuid4()),
        name=payload.name,
        role=payload.role,
        system_prompt=payload.system_prompt,
        model=payload.model,
        tools_json=normalize_tool_ids(payload.tools_json),
        channels_json=payload.channels_json,
        schedule_cron=payload.schedule_cron,
        memory_profile=payload.memory_profile,
        skills_json=payload.skills_json,
        interaction_rules=payload.interaction_rules,
        guardrails=payload.guardrails,
        created_at=_utcnow(),
    )
    db.add(a)
    await db.commit()
    await db.refresh(a)
    return a


@router.get("/{agent_id}", response_model=AgentOut)
async def get_agent(agent_id: str, db: AsyncSession = Depends(get_db)):
    res = await db.execute(select(Agent).where(Agent.id == agent_id))
    a = res.scalar_one_or_none()
    if not a:
        raise HTTPException(404, "agent not found")
    return a


@router.patch("/{agent_id}", response_model=AgentOut)
async def update_agent(agent_id: str, payload: AgentUpdate, db: AsyncSession = Depends(get_db)):
    res = await db.execute(select(Agent).where(Agent.id == agent_id))
    a = res.scalar_one_or_none()
    if not a:
        raise HTTPException(404, "agent not found")
    data = payload.model_dump(exclude_unset=True)
    if "tools_json" in data and data["tools_json"] is not None:
        data["tools_json"] = normalize_tool_ids(data["tools_json"])
    for k, v in data.items():
        setattr(a, k, v)
    await db.commit()
    await db.refresh(a)
    return a


@router.delete("/{agent_id}")
async def delete_agent(agent_id: str, db: AsyncSession = Depends(get_db)):
    res = await db.execute(select(Agent).where(Agent.id == agent_id))
    if res.scalar_one_or_none() is None:
        raise HTTPException(404, "agent not found")
    await db.execute(delete(Agent).where(Agent.id == agent_id))
    await db.commit()
    return {"ok": True}
