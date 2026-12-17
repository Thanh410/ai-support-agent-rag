from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class LookupOrderArgs(BaseModel):
    order_id: str = Field(
        ...,
        min_length=3,
        max_length=64,
        description="Customer order identifier, e.g. ORD-1001",
    )


class SearchKnowledgeBaseArgs(BaseModel):
    query: str = Field(
        ...,
        min_length=1,
        max_length=1000,
        description="Natural language query to search policy and FAQ documents",
    )
    top_k: int = Field(default=3, ge=1, le=10)
    industry: str | None = None


class EscalateToHumanArgs(BaseModel):
    reason: str = Field(..., min_length=3, max_length=240)
    summary: str = Field(..., min_length=5, max_length=2000)
    priority: Literal["low", "medium", "normal", "high", "urgent"] = Field(
        default="medium"
    )
    ai_draft_reply: str = ""
    draft_citations: list[dict[str, Any]] = Field(default_factory=list)
    order_ref: str | None = None


class ToolCallRecord(BaseModel):
    tool_name: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    status: Literal["success", "not_found", "timeout", "error"]
    latency_ms: float
    result_summary: str
    error_code: str | None = None
    public_message: str | None = None
    internal_error: str | None = Field(default=None, exclude=True)
