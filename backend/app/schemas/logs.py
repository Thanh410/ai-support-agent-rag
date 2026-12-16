from __future__ import annotations

from pydantic import BaseModel, Field

from app.schemas.tools import ToolCallRecord


class RequestLogEntry(BaseModel):
    id: str
    request_id: str
    session_id: str | None = None
    endpoint: str
    input_message: str | None = None
    tool_calls: list[ToolCallRecord] = Field(default_factory=list)
    handoff_triggered: bool = False
    handoff_ticket_id: str | None = None
    insufficient_evidence: bool = False
    status: str
    error_code: str | None = None
    public_message: str | None = None
    latency_ms: float
    created_at: str


class RequestLogListResponse(BaseModel):
    logs: list[RequestLogEntry]
    total: int
