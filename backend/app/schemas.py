from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class AgentCreate(BaseModel):
    name: str
    role: str = "assistant"
    system_prompt: str = ""
    model: str = "llama3.2:1b"
    tools_json: list | dict = Field(default_factory=list)
    channels_json: list | dict = Field(default_factory=list)
    schedule_cron: str | None = None
    memory_profile: str | None = None
    skills_json: list | dict = Field(default_factory=list)
    interaction_rules: str | None = None
    guardrails: str | None = None


class AgentUpdate(BaseModel):
    name: str | None = None
    role: str | None = None
    system_prompt: str | None = None
    model: str | None = None
    tools_json: list | dict | None = None
    channels_json: list | dict | None = None
    schedule_cron: str | None = None
    memory_profile: str | None = None
    skills_json: list | dict | None = None
    interaction_rules: str | None = None
    guardrails: str | None = None


class AgentOut(BaseModel):
    id: str
    name: str
    role: str
    system_prompt: str
    model: str
    tools_json: list | dict
    channels_json: list | dict
    schedule_cron: str | None
    memory_profile: str | None
    skills_json: list | dict
    interaction_rules: str | None
    guardrails: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


class WorkflowTemplateOut(BaseModel):
    id: str
    slug: str
    name: str
    description: str
    template_kind: str
    definition_json: dict

    model_config = {"from_attributes": True}


class WorkflowCreate(BaseModel):
    slug: str = Field(min_length=2, max_length=64)
    name: str = Field(min_length=1, max_length=255)
    description: str = ""
    template_kind: str = "pipeline"
    definition_json: dict = Field(default_factory=dict)


class WorkflowPatch(BaseModel):
    name: str | None = None
    description: str | None = None
    definition_json: dict | None = None


class RunCreate(BaseModel):
    workflow_id: str
    input_text: str
    channel: str = "web"
    telegram_chat_id: str | None = None


class WorkflowRunOut(BaseModel):
    id: str
    workflow_id: str
    status: str
    input_text: str
    output_text: str | None
    tokens_prompt: int
    tokens_completion: int
    started_at: datetime | None
    ended_at: datetime | None

    model_config = {"from_attributes": True}


class RunEventOut(BaseModel):
    id: str
    run_id: str
    kind: str
    agent_name: str | None
    payload_json: dict | list | None
    created_at: datetime

    model_config = {"from_attributes": True}


class ChatMessageOut(BaseModel):
    id: str
    run_id: str | None
    role: str
    agent_name: str | None
    content: str
    channel: str
    created_at: datetime

    model_config = {"from_attributes": True}
