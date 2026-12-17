import type {
  AuthSession,
  ChatResponse,
  DocumentListResponse,
  DocumentUploadResponse,
  EvalCompareResponse,
  EvalReportResponse,
  EvalSimulateResponse,
  HandoffActionResponse,
  HandoffListResponse,
  HealthStatus,
  IndustryId,
  PromptVersionId,
  RequestLogListResponse,
  SearchResponse,
  SessionDetailResponse,
  SessionSummary,
} from "@/types/api";

const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE_URL?.replace(/\/+$/, "") ||
  "http://localhost:8000";

const AUTH_SESSION_STORAGE_KEY = "novatech_support_auth_session";
const TOKEN_REFRESH_BUFFER_MS = 60_000;

let memorySession: AuthSession | null = null;
let pendingSessionPromise: Promise<AuthSession> | null = null;

function isSessionValid(session: AuthSession | null): session is AuthSession {
  if (!session || typeof session.token !== "string" || !session.token.trim()) {
    return false;
  }
  const expiresAtMs = Date.parse(session.expires_at);
  if (!Number.isFinite(expiresAtMs)) {
    return false;
  }
  return expiresAtMs - Date.now() > TOKEN_REFRESH_BUFFER_MS;
}

function loadStoredSession(): AuthSession | null {
  if (typeof window === "undefined") {
    return memorySession;
  }
  try {
    const raw = window.localStorage.getItem(AUTH_SESSION_STORAGE_KEY);
    if (!raw) {
      return memorySession;
    }
    const parsed = JSON.parse(raw) as Partial<AuthSession>;
    if (
      typeof parsed?.token === "string" &&
      typeof parsed?.principal_id === "string" &&
      typeof parsed?.expires_at === "string"
    ) {
      const session: AuthSession = {
        token: parsed.token,
        principal_id: parsed.principal_id,
        expires_at: parsed.expires_at,
      };
      memorySession = session;
      return session;
    }
    window.localStorage.removeItem(AUTH_SESSION_STORAGE_KEY);
    memorySession = null;
    return null;
  } catch {
    return memorySession;
  }
}

function saveStoredSession(session: AuthSession): void {
  memorySession = session;
  if (typeof window === "undefined") {
    return;
  }
  try {
    window.localStorage.setItem(
      AUTH_SESSION_STORAGE_KEY,
      JSON.stringify(session)
    );
  } catch {
    // Fallback to in-memory session when localStorage is unavailable.
  }
}

function clearStoredSession(): void {
  memorySession = null;
  if (typeof window === "undefined") {
    return;
  }
  try {
    window.localStorage.removeItem(AUTH_SESSION_STORAGE_KEY);
  } catch {
    // Ignore storage removal errors.
  }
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

async function fetchAuthSession(): Promise<AuthSession> {
  if (pendingSessionPromise) {
    return pendingSessionPromise;
  }
  pendingSessionPromise = (async () => {
    const res = await fetch(`${API_BASE}/api/auth/session`, {
      method: "POST",
      cache: "no-store",
    });
    if (!res.ok) {
      throw new Error(await parseError(res));
    }
    const session = (await res.json()) as AuthSession;
    saveStoredSession(session);
    return session;
  })().finally(() => {
    pendingSessionPromise = null;
  });
  return pendingSessionPromise;
}

async function getValidAccessToken(): Promise<string> {
  const stored = loadStoredSession();
  if (isSessionValid(stored)) {
    return stored.token;
  }
  if (stored) {
    clearStoredSession();
  }
  const fresh = await fetchAuthSession();
  return fresh.token;
}

async function refreshTokenAfterUnauthorized(
  failedToken: string
): Promise<string> {
  const current = loadStoredSession();
  if (current && current.token !== failedToken && isSessionValid(current)) {
    return current.token;
  }
  clearStoredSession();
  const fresh = await fetchAuthSession();
  return fresh.token;
}

async function authorizedFetch(
  path: string,
  buildInit: () => RequestInit
): Promise<Response> {
  const performRequest = (token: string): Promise<Response> => {
    const init = buildInit();
    const headers = new Headers(init.headers);
    headers.set("Authorization", `Bearer ${token}`);
    return fetch(`${API_BASE}${path}`, {
      ...init,
      headers,
      cache: "no-store",
    });
  };

  const token = await getValidAccessToken();
  const res = await performRequest(token);
  if (res.status !== 401) {
    return res;
  }

  const refreshedToken = await refreshTokenAfterUnauthorized(token);
  return performRequest(refreshedToken);
}

async function requestJson<T>(
  path: string,
  init?: RequestInit,
  options?: { authenticated?: boolean }
): Promise<T> {
  const authenticated = options?.authenticated ?? true;
  const res = authenticated
    ? await authorizedFetch(path, () => init ?? {})
    : await fetch(`${API_BASE}${path}`, {
        ...init,
        headers: new Headers(init?.headers),
        cache: "no-store",
      });

  if (!res.ok) {
    throw new Error(await parseError(res));
  }
  return (await res.json()) as T;
}

export const api = {
  baseUrl: API_BASE,

  getCurrentPrincipalId: (): string | null => {
    const stored = loadStoredSession();
    return isSessionValid(stored) ? stored.principal_id : null;
  },

  ensureAuthPrincipal: async (): Promise<string> => {
    const stored = loadStoredSession();
    if (isSessionValid(stored)) {
      return stored.principal_id;
    }
    const fresh = await fetchAuthSession();
    return fresh.principal_id;
  },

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

  sendChat: (
    message: string,
    sessionId?: string | null,
    industry?: IndustryId
  ) =>
    requestJson<ChatResponse>("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        message,
        session_id: sessionId || null,
        industry: industry || null,
      }),
    }),

  listDocuments: (industry?: IndustryId | "all") => {
    const query = industry
      ? `/api/documents?industry=${encodeURIComponent(industry)}`
      : "/api/documents";
    return requestJson<DocumentListResponse>(query);
  },

  uploadDocument: async (
    file: File,
    industry: IndustryId = "ecommerce"
  ): Promise<DocumentUploadResponse> => {
    const res = await authorizedFetch(
      `/api/documents/upload?industry=${encodeURIComponent(industry)}`,
      () => {
        const form = new FormData();
        form.append("file", file);
        return {
          method: "POST",
          body: form,
        };
      }
    );
    if (!res.ok) {
      throw new Error(await parseError(res));
    }
    return (await res.json()) as DocumentUploadResponse;
  },

  searchDocuments: (
    query: string,
    topK = 3,
    industry?: IndustryId | "all"
  ) =>
    requestJson<SearchResponse>("/api/documents/search", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        query,
        top_k: topK,
        industry: industry && industry !== "all" ? industry : null,
      }),
    }),

  listHandoffs: (status?: "pending" | "resolved") => {
    const query = status
      ? `/api/handoffs?status=${encodeURIComponent(status)}`
      : "/api/handoffs";
    return requestJson<HandoffListResponse>(query);
  },

  approveHandoff: (ticketId: string, replyText: string) =>
    requestJson<HandoffActionResponse>(
      `/api/handoffs/${encodeURIComponent(ticketId)}/approve`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ reply_text: replyText }),
      }
    ),

  resolveHandoff: (ticketId: string) =>
    requestJson<HandoffActionResponse>(
      `/api/handoffs/${encodeURIComponent(ticketId)}/resolve`,
      {
        method: "POST",
      }
    ),

  getLogs: (sessionId?: string | null, limit = 100) => {
    const query = sessionId
      ? `/api/sessions/${encodeURIComponent(sessionId)}/logs?limit=${limit}`
      : `/api/logs?limit=${limit}`;
    return requestJson<RequestLogListResponse>(query);
  },

  getEvalReport: () => requestJson<EvalReportResponse>("/api/eval/report"),

  getEvalCompare: () => requestJson<EvalCompareResponse>("/api/eval/compare"),

  simulateEval: (promptVersion: PromptVersionId) =>
    requestJson<EvalSimulateResponse>("/api/eval/simulate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ prompt_version: promptVersion }),
    }),
};
