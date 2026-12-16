export interface AuthSession {
  token: string;
  principal_id: string;
  expires_at: string;
}

export interface HealthStatus {
  status: string;
  database: string;
  document_count: number;
  chunk_count: number;
  order_count: number;
  session_count: number;
  llm_provider: string;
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
  created_at: string;
}

export interface ChatResponse {
  request_id: string;
  session_id: string;
  reply: string;
  citations: Citation[];
  insufficient_evidence: boolean;
  tool_calls: ToolCallRecord[];
  handoff: HandoffTicket | null;
  latency_ms: number;
}

export interface SessionSummary {
  session_id: string;
  title: string;
  active_order_id: string | null;
  status: string;
  message_count: number;
  handoff_count: number;
  created_at: string;
  updated_at: string;
}

export interface MessageRecord {
  id: string;
  session_id: string;
  role: "user" | "assistant";
  content: string;
  citations: Citation[];
  tool_calls: ToolCallRecord[];
  insufficient_evidence: boolean;
  handoff: HandoffTicket | null;
  request_id: string | null;
  created_at: string;
}

export interface SessionDetailResponse {
  session: SessionSummary;
  messages: MessageRecord[];
  handoff_tickets: HandoffTicket[];
}

export interface DocumentInfo {
  id: string;
  filename: string;
  content_type: string;
  file_size: number;
  chunk_count: number;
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
  llm_provider: string;
  threshold: number;
  top_k: number;
  rerun_command: string;
  overall_status?: "PASS" | "FAIL";
  thresholds?: EvalThresholds | null;
  gate_checks?: EvalGateCheck[];
  metrics: EvalMetrics;
  cases: EvalCaseResult[];
}
