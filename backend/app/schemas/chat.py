from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

from app.schemas.documents import Citation
from app.schemas.tools import ToolCallRecord


class HandoffTicket(BaseModel):
    ticket_id: str
    session_id: str
    reason: str
    summary: str
    status: str = "open"
    priority: str = "medium"
    ai_draft_reply: str = ""
    draft_citations: list[Citation] = Field(default_factory=list)
    approved_reply: str | None = None
    resolved_at: str | None = None
    order_ref: str | None = None
    session_title: str | None = None
    created_at: str


class HandoffListResponse(BaseModel):
    tickets: list[HandoffTicket]
    total: int
    pending_count: int
    resolved_count: int


class HandoffApproveRequest(BaseModel):
    reply_text: str = Field(..., min_length=1, max_length=6000)

    @field_validator("reply_text")
    @classmethod
    def validate_non_empty(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("reply_text must not be empty or whitespace only.")
        return cleaned


class HandoffWebhookRequest(BaseModel):
    target_url: str | None = Field(default=None, max_length=1000)
    target_type: Literal["n8n", "crm", "slack", "custom"] = "n8n"


class HandoffWebhookResponse(BaseModel):
    ticket_id: str
    mode: Literal["sandbox", "live"]
    delivered: bool
    status_code: int | None = None
    target_url: str | None = None
    message: str
    payload: dict[str, Any]
    sent_at: str


class XRayTrace(BaseModel):
    provider_configured: str
    provider_used: str
    fallback_from: str | None = None
    fallback_reason: str | None = None
    fallback_triggered: bool = False
    rag_used: bool = False
    tool_count: int = 0
    latency_ms: float = 0.0


class ChatRequest(BaseModel):
    session_id: str | None = Field(default=None, max_length=128)
    message: str = Field(..., min_length=1, max_length=4000)
    industry: Literal["ecommerce", "healthcare", "b2b_saas"] | None = None


class ChatResponse(BaseModel):
    request_id: str
    session_id: str
    reply: str
    citations: list[Citation] = Field(default_factory=list)
    insufficient_evidence: bool = False
    escalation_suggested: bool = False
    tool_calls: list[ToolCallRecord] = Field(default_factory=list)
    handoff: HandoffTicket | None = None
    handoff_ticket: HandoffTicket | None = None
    provider_used: str | None = None
    fallback_from: str | None = None
    fallback_reason: str | None = None
    xray_trace: XRayTrace | None = None
    latency_ms: float
