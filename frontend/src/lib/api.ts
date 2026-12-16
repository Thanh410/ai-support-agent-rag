import type {
  ChatResponse,
  DocumentListResponse,
  DocumentUploadResponse,
  EvalReportResponse,
  HealthStatus,
  RequestLogListResponse,
  SearchResponse,
  SessionDetailResponse,
  SessionSummary,
} from "@/types/api";

const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE_URL?.replace(/\/+$/, "") ||
  "http://localhost:8000";

async function parseError(res: Response): Promise<string> {
  try {
    const body = await res.json();
    if (typeof body?.detail === "string") return body.detail;
    if (Array.isArray(body?.detail) && body.detail[0]?.msg) {
      return body.detail[0].msg;
    }
    return JSON.stringify(body);
  } catch {
    return `${res.status} ${res.statusText}`;
  }
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    cache: "no-store",
  });
  if (!res.ok) {
    throw new Error(await parseError(res));
  }
  return (await res.json()) as T;
}

export const api = {
  baseUrl: API_BASE,

  getHealth: () => requestJson<HealthStatus>("/health"),

  listSessions: () =>
    requestJson<{ sessions: SessionSummary[] }>("/api/sessions"),

  createSession: (title?: string) =>
    requestJson<SessionSummary>("/api/sessions", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ title: title || null }),
    }),

  getSessionDetail: (sessionId: string) =>
    requestJson<SessionDetailResponse>(
      `/api/sessions/${encodeURIComponent(sessionId)}`
    ),

  sendChat: (message: string, sessionId?: string | null) =>
    requestJson<ChatResponse>("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        message,
        session_id: sessionId || null,
      }),
    }),

  listDocuments: () => requestJson<DocumentListResponse>("/api/documents"),

  uploadDocument: async (file: File): Promise<DocumentUploadResponse> => {
    const form = new FormData();
    form.append("file", file);
    const res = await fetch(`${API_BASE}/api/documents/upload`, {
      method: "POST",
      body: form,
    });
    if (!res.ok) {
      throw new Error(await parseError(res));
    }
    return (await res.json()) as DocumentUploadResponse;
  },

  searchDocuments: (query: string, topK = 3) =>
    requestJson<SearchResponse>("/api/documents/search", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query, top_k: topK }),
    }),

  getLogs: (sessionId?: string | null, limit = 100) => {
    const query = sessionId
      ? `/api/sessions/${encodeURIComponent(sessionId)}/logs?limit=${limit}`
      : `/api/logs?limit=${limit}`;
    return requestJson<RequestLogListResponse>(query);
  },

  getEvalReport: () => requestJson<EvalReportResponse>("/api/eval/report"),
};
