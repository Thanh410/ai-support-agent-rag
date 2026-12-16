from __future__ import annotations

from pydantic import BaseModel, Field

from app.schemas.documents import Citation
from app.schemas.tools import ToolCallRecord


class HandoffTicket(BaseModel):
    ticket_id: str
    session_id: str
    reason: str
    summary: str
    status: str = "open"
    priority: str = "normal"
    created_at: str


class ChatRequest(BaseModel):
    session_id: str | None = Field(default=None, max_length=128)
    message: str = Field(..., min_length=1, max_length=4000)


class ChatResponse(BaseModel):
    request_id: str
    session_id: str
    reply: str
    citations: list[Citation] = Field(default_factory=list)
    insufficient_evidence: bool = False
    tool_calls: list[ToolCallRecord] = Field(default_factory=list)
    handoff: HandoffTicket | None = None
    latency_ms: float
