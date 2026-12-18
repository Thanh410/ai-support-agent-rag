export type IndustryId = "ecommerce" | "healthcare" | "b2b_saas";
export type ViewMode = "business" | "engineer";
export type PromptVersionId = "v1_baseline" | "v2_strict_grounded" | "v2_broken";

export interface AuthSession {
  token: string;
  principal_id: string;
  expires_at: string;
}

export interface HealthStatus {
  status: string;
  database: string;
  document_count: number;
  total_document_count?: number;
  industry_document_counts?: Record<string, number>;
  chunk_count: number;
  order_count: number;
  appointment_count?: number;
  invoice_count?: number;
  session_count: number;
  llm_provider: string;
  llm_fallback_providers?: string[];
  demo_mode?: boolean;
}

export interface Citation {
  doc_id: string;
  filename: string;
  chunk_index: number;
  char_start: number;
  char_end: number;
  score: number;
  excerpt: string;
}

export interface ToolCallRecord {
  tool_name: string;
  arguments: Record<string, unknown>;
  status: "success" | "not_found" | "timeout" | "error";
  latency_ms: number;
  result_summary: string;
  error_code?: string | null;
  public_message?: string | null;
}

export interface HandoffTicket {
  ticket_id: string;
  session_id: string;
  reason: string;
  summary: string;
  status: string;
  priority: string;
  ai_draft_reply?: string;
  draft_citations?: Citation[];
  approved_reply?: string | null;
  resolved_at?: string | null;
  order_ref?: string | null;
  session_title?: string | null;
  created_at: string;
}

export interface HandoffListResponse {
  tickets: HandoffTicket[];
  total: number;
  pending_count: number;
  resolved_count: number;
}

export interface HandoffActionResponse {
  ticket: HandoffTicket;
  appended_message: MessageRecord | null;
}

export type WebhookTargetType = "n8n" | "crm" | "slack" | "custom";

export interface HandoffWebhookResponse {
  ticket_id: string;
  mode: "sandbox" | "live";
  delivered: boolean;
  status_code: number | null;
  target_url: string | null;
  message: string;
  payload: Record<string, unknown>;
  sent_at: string;
}

export interface XRayTrace {
  provider_configured: string;
  provider_used: string;
  fallback_from?: string | null;
  fallback_reason?: string | null;
  fallback_triggered: boolean;
  rag_used: boolean;
  tool_count: number;
  latency_ms: number;
}

export interface ChatResponse {
  request_id: string;
  session_id: string;
  reply: string;
  citations: Citation[];
  insufficient_evidence: boolean;
  escalation_suggested?: boolean;
  tool_calls: ToolCallRecord[];
  handoff: HandoffTicket | null;
  handoff_ticket?: HandoffTicket | null;
  provider_used?: string | null;
  fallback_from?: string | null;
  fallback_reason?: string | null;
  xray_trace?: XRayTrace | null;
  latency_ms: number;
}

export interface SessionFeedbackRecord {
  id: string;
  session_id: string;
  message_id: string | null;
  rating: "up" | "down";
  comment: string | null;
  created_at: string;
}

export interface SessionSummary {
  session_id: string;
  title: string;
  active_order_id: string | null;
  status: string;
  message_count: number;
  handoff_count: number;
  latest_feedback?: "up" | "down" | null;
  created_at: string;
  updated_at: string;
}

export interface MessageRecord {
  id: string;
  session_id: string;
  role: "user" | "assistant" | "human_agent";
  content: string;
  citations: Citation[];
  tool_calls: ToolCallRecord[];
  insufficient_evidence: boolean;
  escalation_suggested?: boolean;
  handoff: HandoffTicket | null;
  request_id: string | null;
  provider_used?: string | null;
  fallback_from?: string | null;
  fallback_reason?: string | null;
  xray_trace?: XRayTrace | null;
  created_at: string;
}

export interface SessionDetailResponse {
  session: SessionSummary;
  messages: MessageRecord[];
  handoff_tickets: HandoffTicket[];
  feedback?: SessionFeedbackRecord[];
}

export interface DocumentInfo {
  id: string;
  filename: string;
  content_type: string;
  file_size: number;
  chunk_count: number;
  industry?: string;
  is_custom?: boolean;
  created_at: string;
}

export interface DocumentListResponse {
  documents: DocumentInfo[];
  total_documents: number;
  total_chunks: number;
}

export interface DocumentUploadResponse {
  document: DocumentInfo;
  message: string;
}

export interface DocumentChunkItem {
  id: string;
  doc_id: string;
  chunk_index: number;
  char_start: number;
  char_end: number;
  content: string;
}

export interface DocumentChunksResponse {
  document: DocumentInfo;
  chunks: DocumentChunkItem[];
  total_chunks: number;
}

export interface DocumentDeleteResponse {
  deleted: boolean;
  doc_id: string;
  filename: string;
  deleted_chunks: number;
  message: string;
}

export interface SearchChunkResult {
  doc_id: string;
  filename: string;
  chunk_index: number;
  char_start: number;
  char_end: number;
  score: number;
  content: string;
  excerpt: string;
}

export interface SearchResponse {
  query: string;
  top_k: number;
  threshold: number;
  insufficient_evidence: boolean;
  results: SearchChunkResult[];
}

export interface RequestLogEntry {
  id: string;
  request_id: string;
  session_id: string | null;
  endpoint: string;
  input_message: string | null;
  tool_calls: ToolCallRecord[];
  handoff_triggered: boolean;
  handoff_ticket_id: string | null;
  insufficient_evidence: boolean;
  status: string;
  error_code: string | null;
  public_message: string | null;
  latency_ms: number;
  created_at: string;
}

export interface RequestLogListResponse {
  logs: RequestLogEntry[];
  total: number;
}

export interface EvalMetrics {
  total_cases: number;
  in_scope_cases: number;
  out_of_scope_cases: number;
  recall_at_3: number;
  citation_accuracy: number;
  out_of_scope_refusal_rate: number;
  avg_top_score_in_scope: number;
  avg_top_score_out_of_scope: number;
}

export interface EvalThresholds {
  min_recall_at_k: number;
  min_citation_accuracy: number;
  min_refusal_rate: number;
}

export interface EvalGateCheck {
  metric: string;
  value: number;
  threshold: number;
  status: "PASS" | "FAIL";
}

export interface EvalCaseResult {
  id: string;
  question: string;
  category: string;
  expected_in_scope: boolean;
  expected_source: string | null;
  expected_keywords: string[];
  retrieved_sources: string[];
  top_score: number;
  insufficient_evidence: boolean;
  recall_hit: boolean | null;
  citation_accurate: boolean | null;
  refusal_correct: boolean | null;
  passed: boolean;
  notes: string;
}

export interface EvalReportResponse {
  generated_at: string;
  dataset_version?: string;
  prompt_version?: string;
  llm_provider: string;
  threshold: number;
  top_k: number;
  rerun_command: string;
  overall_status?: "PASS" | "FAIL";
  gate_status?: "PASS" | "BLOCKED";
  thresholds?: EvalThresholds | null;
  gate_checks?: EvalGateCheck[];
  metrics: EvalMetrics;
  avg_latency_ms?: number;
  avg_input_tokens?: number;
  avg_output_tokens?: number;
  avg_tokens_per_request?: number;
  estimated_cost_per_1k_chats_usd?: number;
  local_ollama_cost_per_1k_chats_usd?: number;
  cases: EvalCaseResult[];
}

export interface CostPricingTier {
  model: string;
  provider: string;
  input_per_1m_usd: number;
  output_per_1m_usd: number;
  estimated_cost_per_1k_chats_usd: number;
  notes: string;
}

export interface CostModelDetails {
  reference_model: string;
  input_price_per_1m_usd: number;
  output_price_per_1m_usd: number;
  formula: string;
  local_ollama_note: string;
  pricing_table: CostPricingTier[];
}

export interface PromptVersionSummary {
  prompt_version: PromptVersionId;
  label: string;
  description: string;
  system_prompt_preview: string;
  gate_status: "PASS" | "BLOCKED";
  overall_status: "PASS" | "FAIL";
  failed_reasons: string[];
  metrics: EvalMetrics;
  gate_checks: EvalGateCheck[];
  avg_latency_ms: number;
  avg_input_tokens: number;
  avg_output_tokens: number;
  avg_tokens_per_request: number;
  estimated_cost_per_1k_chats_usd: number;
  local_ollama_cost_per_1k_chats_usd: number;
}

export interface EvalComparisonDeltas {
  recall_at_3_delta: number;
  citation_accuracy_delta: number;
  refusal_rate_delta: number;
  token_savings_pct: number;
  cost_savings_pct: number;
}

export interface EvalKpiCard {
  id: string;
  label: string;
  value: string;
  subtext: string;
  status: "pass" | "warn" | "fail" | "info";
}

export interface EvalCompareResponse {
  generated_at: string;
  dataset_version: string;
  total_cases: number;
  active_prompt_version: string;
  kpis: EvalKpiCard[];
  baseline: PromptVersionSummary;
  production: PromptVersionSummary;
  deltas: EvalComparisonDeltas;
  cost_model: CostModelDetails;
  cases: EvalCaseResult[];
}

export interface EvalSimulateResponse {
  generated_at: string;
  dataset_version: string;
  prompt_version: PromptVersionId;
  prompt_label: string;
  prompt_description: string;
  gate_status: "PASS" | "BLOCKED";
  overall_status: "PASS" | "FAIL";
  failed_reasons: string[];
  thresholds: EvalThresholds;
  gate_checks: EvalGateCheck[];
  metrics: EvalMetrics;
  avg_latency_ms: number;
  avg_input_tokens: number;
  avg_output_tokens: number;
  avg_tokens_per_request: number;
  estimated_cost_per_1k_chats_usd: number;
  local_ollama_cost_per_1k_chats_usd: number;
  cost_model: CostModelDetails;
  cases: EvalCaseResult[];
}
