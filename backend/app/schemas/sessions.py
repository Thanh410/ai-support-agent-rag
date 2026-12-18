from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.chat import HandoffTicket, XRayTrace
from app.schemas.documents import Citation
from app.schemas.tools import ToolCallRecord


class SessionCreateRequest(BaseModel):
    title: str | None = Field(default=None, max_length=120)


class SessionFeedbackRequest(BaseModel):
    rating: Literal["up", "down"]
    comment: str | None = Field(default=None, max_length=1000)
    message_id: str | None = Field(default=None, max_length=128)


class SessionFeedbackRecord(BaseModel):
    id: str
    session_id: str
    message_id: str | None = None
    rating: Literal["up", "down"]
    comment: str | None = None
    created_at: str


class SessionSummary(BaseModel):
    session_id: str
    title: str
    active_order_id: str | None = None
    status: str
    message_count: int = 0
    handoff_count: int = 0
    latest_feedback: Literal["up", "down"] | None = None
    created_at: str
    updated_at: str


class SessionListResponse(BaseModel):
    sessions: list[SessionSummary]


class MessageRecord(BaseModel):
    id: str
    session_id: str
    role: str
    content: str
    citations: list[Citation] = Field(default_factory=list)
    tool_calls: list[ToolCallRecord] = Field(default_factory=list)
    insufficient_evidence: bool = False
    handoff: HandoffTicket | None = None
    request_id: str | None = None
    provider_used: str | None = None
    fallback_from: str | None = None
    fallback_reason: str | None = None
    xray_trace: XRayTrace | None = None
    created_at: str


class SessionDetailResponse(BaseModel):
    session: SessionSummary
    messages: list[MessageRecord]
    handoff_tickets: list[HandoffTicket]
    feedback: list[SessionFeedbackRecord] = Field(default_factory=list)


class HandoffActionResponse(BaseModel):
    ticket: HandoffTicket
    appended_message: MessageRecord | None = None
