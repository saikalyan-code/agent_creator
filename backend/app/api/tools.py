from __future__ import annotations

from fastapi import APIRouter

from app.runtime.tools.registry import list_tool_defs

router = APIRouter(prefix="/tools", tags=["tools"])


@router.get("")
async def list_tools():
    return list_tool_defs()
