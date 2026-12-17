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
    dataset_version: str = "v1.2"
    prompt_version: str = "v2_strict_grounded"
    llm_provider: str
    threshold: float
    top_k: int
    rerun_command: str
    overall_status: Literal["PASS", "FAIL"] = "PASS"
    gate_status: Literal["PASS", "BLOCKED"] = "PASS"
    thresholds: EvalThresholds | None = None
    gate_checks: list[EvalGateCheck] = Field(default_factory=list)
    metrics: EvalMetrics
    avg_latency_ms: float = 0.0
    avg_input_tokens: int = 0
    avg_output_tokens: int = 0
    avg_tokens_per_request: int = 0
    estimated_cost_per_1k_chats_usd: float = 0.0
    local_ollama_cost_per_1k_chats_usd: float = 0.0
    cases: list[EvalCaseResult]


class CostPricingTier(BaseModel):
    model: str
    provider: str
    input_per_1m_usd: float
    output_per_1m_usd: float
    estimated_cost_per_1k_chats_usd: float
    notes: str


class CostModelDetails(BaseModel):
    reference_model: str
    input_price_per_1m_usd: float
    output_price_per_1m_usd: float
    formula: str
    local_ollama_note: str
    pricing_table: list[CostPricingTier]


class PromptVersionSummary(BaseModel):
    prompt_version: Literal["v1_baseline", "v2_strict_grounded", "v2_broken"]
    label: str
    description: str
    system_prompt_preview: str
    gate_status: Literal["PASS", "BLOCKED"]
    overall_status: Literal["PASS", "FAIL"]
    failed_reasons: list[str] = Field(default_factory=list)
    metrics: EvalMetrics
    gate_checks: list[EvalGateCheck] = Field(default_factory=list)
    avg_latency_ms: float
    avg_input_tokens: int
    avg_output_tokens: int
    avg_tokens_per_request: int
    estimated_cost_per_1k_chats_usd: float
    local_ollama_cost_per_1k_chats_usd: float = 0.0


class EvalComparisonDeltas(BaseModel):
    recall_at_3_delta: float
    citation_accuracy_delta: float
    refusal_rate_delta: float
    token_savings_pct: float
    cost_savings_pct: float


class EvalKpiCard(BaseModel):
    id: str
    label: str
    value: str
    subtext: str
    status: Literal["pass", "warn", "fail", "info"]


class EvalCompareResponse(BaseModel):
    generated_at: str
    dataset_version: str
    total_cases: int
    active_prompt_version: str
    kpis: list[EvalKpiCard]
    baseline: PromptVersionSummary
    production: PromptVersionSummary
    deltas: EvalComparisonDeltas
    cost_model: CostModelDetails
    cases: list[EvalCaseResult]


class EvalSimulateRequest(BaseModel):
    prompt_version: Literal["v1_baseline", "v2_strict_grounded", "v2_broken"]


class EvalSimulateResponse(BaseModel):
    generated_at: str
    dataset_version: str
    prompt_version: Literal["v1_baseline", "v2_strict_grounded", "v2_broken"]
    prompt_label: str
    prompt_description: str
    gate_status: Literal["PASS", "BLOCKED"]
    overall_status: Literal["PASS", "FAIL"]
    failed_reasons: list[str] = Field(default_factory=list)
    thresholds: EvalThresholds
    gate_checks: list[EvalGateCheck]
    metrics: EvalMetrics
    avg_latency_ms: float
    avg_input_tokens: int
    avg_output_tokens: int
    avg_tokens_per_request: int
    estimated_cost_per_1k_chats_usd: float
    local_ollama_cost_per_1k_chats_usd: float = 0.0
    cost_model: CostModelDetails
    cases: list[EvalCaseResult]
