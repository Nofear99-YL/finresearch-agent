"""Agent 任务相关 Schema。"""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class AgentTaskCreate(BaseModel):
    query: str = Field(..., min_length=1, max_length=500)


class AgentStepInfo(BaseModel):
    node_name: str
    status: str = "pending"          # pending/running/succeeded/failed/skipped
    tool_name: str = ""
    input_summary: str | None = None
    output_summary: str | None = None
    duration_ms: int | None = None
    retried: int = 0
    error: str | None = None
    seq: int = 0
    created_at: datetime | None = None


class AgentTaskInfo(BaseModel):
    id: str
    query: str
    intent: str = "screen"
    status: str = "pending"
    parsed_query: dict | None = None
    result: dict | None = None
    report: str | None = None
    error: str | None = None
    data_mode: str = "mock"
    duration_ms: int | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class AgentTraceResponse(BaseModel):
    task: AgentTaskInfo
    steps: list[AgentStepInfo] = Field(default_factory=list)
