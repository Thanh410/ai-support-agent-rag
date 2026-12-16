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

const DEFAULT_DEMO_API_KEY = "demo-support-agent-key-2026";
const API_KEY = process.env.NEXT_PUBLIC_API_KEY || DEFAULT_DEMO_API_KEY;
const CLIENT_ID_STORAGE_KEY = "novatech_support_client_id";

let memoryClientId: string | null = null;

function generateClientId(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  return `client-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`;
}

export function getClientId(): string {
  if (typeof window === "undefined") {
    if (!memoryClientId) {
      memoryClientId = generateClientId();
    }
    return memoryClientId;
  }

  try {
    const existing = window.localStorage.getItem(CLIENT_ID_STORAGE_KEY);
    if (existing && existing.trim().length > 0) {
      return existing.trim();
    }
    const created = generateClientId();
    window.localStorage.setItem(CLIENT_ID_STORAGE_KEY, created);
    return created;
  } catch {
    if (!memoryClientId) {
      memoryClientId = generateClientId();
    }
    return memoryClientId;
  }
}

function buildAuthHeaders(extra?: HeadersInit): Headers {
  const headers = new Headers(extra);
  headers.set("X-API-Key", API_KEY);
  headers.set("X-Client-Id", getClientId());
  return headers;
}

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

async function requestJson<T>(
  path: string,
  init?: RequestInit,
  options?: { authenticated?: boolean }
): Promise<T> {
  const authenticated = options?.authenticated ?? true;
  const headers = authenticated
    ? buildAuthHeaders(init?.headers)
    : new Headers(init?.headers);

  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers,
    cache: "no-store",
  });
  if (!res.ok) {
    throw new Error(await parseError(res));
  }
  return (await res.json()) as T;
}

export const api = {
  baseUrl: API_BASE,

  getHealth: () =>
    requestJson<HealthStatus>("/health", undefined, { authenticated: false }),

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
      headers: buildAuthHeaders(),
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
