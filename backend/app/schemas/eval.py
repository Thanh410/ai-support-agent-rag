from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class EvalMetrics(BaseModel):
    total_cases: int
    in_scope_cases: int
    out_of_scope_cases: int
    recall_at_3: float
    citation_accuracy: float
    out_of_scope_refusal_rate: float
    avg_top_score_in_scope: float
    avg_top_score_out_of_scope: float


class EvalThresholds(BaseModel):
    min_recall_at_k: float
    min_citation_accuracy: float
    min_refusal_rate: float


class EvalGateCheck(BaseModel):
    metric: str
    value: float
    threshold: float
    status: Literal["PASS", "FAIL"]


class EvalCaseResult(BaseModel):
    id: str
    question: str
    category: str
    expected_in_scope: bool
    expected_source: str | None = None
    expected_keywords: list[str] = Field(default_factory=list)
    retrieved_sources: list[str] = Field(default_factory=list)
    top_score: float
    insufficient_evidence: bool
    recall_hit: bool | None = None
    citation_accurate: bool | None = None
    refusal_correct: bool | None = None
    passed: bool
    notes: str = ""


class EvalReportResponse(BaseModel):
    generated_at: str
    llm_provider: str
    threshold: float
    top_k: int
    rerun_command: str
    overall_status: Literal["PASS", "FAIL"] = "PASS"
    thresholds: EvalThresholds | None = None
    gate_checks: list[EvalGateCheck] = Field(default_factory=list)
    metrics: EvalMetrics
    cases: list[EvalCaseResult]
