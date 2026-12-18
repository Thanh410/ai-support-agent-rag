import type {
  AuthSession,
  ChatResponse,
  DocumentChunksResponse,
  DocumentDeleteResponse,
  DocumentListResponse,
  DocumentUploadResponse,
  EvalCompareResponse,
  EvalReportResponse,
  EvalSimulateResponse,
  HandoffActionResponse,
  HandoffListResponse,
  HandoffWebhookResponse,
  HealthStatus,
  IndustryId,
  PromptVersionId,
  RequestLogListResponse,
  SearchResponse,
  SessionDetailResponse,
  SessionFeedbackRecord,
  SessionSummary,
  WebhookTargetType,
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

export interface ChatStreamErrorEvent {
  error_code: string;
  message: string;
}

export interface ChatStreamCallbacks {
  onDelta?: (deltaText: string) => void;
  onDone?: (response: ChatResponse) => void;
  onError?: (error: ChatStreamErrorEvent) => void;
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

  submitSessionFeedback: (
    sessionId: string,
    rating: "up" | "down",
    options?: { comment?: string; messageId?: string }
  ) =>
    requestJson<SessionFeedbackRecord>(
      `/api/sessions/${encodeURIComponent(sessionId)}/feedback`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          rating,
          comment: options?.comment || null,
          message_id: options?.messageId || null,
        }),
      }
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

  sendChatStream: async (
    message: string,
    sessionId?: string | null,
    industry?: IndustryId,
    callbacks?: ChatStreamCallbacks,
    signal?: AbortSignal
  ): Promise<ChatResponse> => {
    const res = await authorizedFetch("/api/chat/stream", () => ({
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Accept: "text/event-stream",
      },
      body: JSON.stringify({
        message,
        session_id: sessionId || null,
        industry: industry || null,
      }),
      signal,
    }));

    if (!res.ok) {
      throw new Error(await parseError(res));
    }

    if (!res.body) {
      throw new Error("Streaming response body is unavailable.");
    }

    const reader = res.body.getReader();
    const decoder = new TextDecoder("utf-8");
    let buffer = "";
    let doneResponse: ChatResponse | null = null;
    let streamError: ChatStreamErrorEvent | null = null;

    const processFrame = (rawFrame: string) => {
      const trimmed = rawFrame.trim();
      if (!trimmed) return;

      let eventName = "message";
      const dataLines: string[] = [];
      for (const line of trimmed.split("\n")) {
        if (line.startsWith(":")) continue;
        if (line.startsWith("event:")) {
          eventName = line.slice(6).trim();
        } else if (line.startsWith("data:")) {
          const rawVal = line.slice(5);
          dataLines.push(rawVal.startsWith(" ") ? rawVal.slice(1) : rawVal);
        }
      }

      if (dataLines.length === 0) return;
      const dataStr = dataLines.join("\n");

      if (eventName === "delta") {
        const parsed = JSON.parse(dataStr) as { text?: unknown };
        if (typeof parsed?.text === "string" && parsed.text.length > 0) {
          callbacks?.onDelta?.(parsed.text);
        }
      } else if (eventName === "done") {
        const parsed = JSON.parse(dataStr) as ChatResponse;
        doneResponse = parsed;
        callbacks?.onDone?.(parsed);
      } else if (eventName === "error") {
        const parsed = JSON.parse(dataStr) as Partial<ChatStreamErrorEvent>;
        const errEvt: ChatStreamErrorEvent = {
          error_code:
            typeof parsed?.error_code === "string"
              ? parsed.error_code
              : "STREAM_ERROR",
          message:
            typeof parsed?.message === "string"
              ? parsed.message
              : "An error occurred while streaming the response.",
        };
        streamError = errEvt;
        callbacks?.onError?.(errEvt);
      }
    };

    try {
      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true }).replace(/\r\n/g, "\n");
        let boundary = buffer.indexOf("\n\n");
        while (boundary !== -1) {
          const frame = buffer.slice(0, boundary);
          buffer = buffer.slice(boundary + 2);
          processFrame(frame);
          boundary = buffer.indexOf("\n\n");
        }
      }

      buffer += decoder.decode().replace(/\r\n/g, "\n");
      if (buffer.trim()) {
        processFrame(buffer);
      }
    } finally {
      reader.releaseLock();
    }

    if (streamError) {
      throw new Error((streamError as ChatStreamErrorEvent).message);
    }
    if (!doneResponse) {
      throw new Error("Stream ended before receiving a final response.");
    }
    return doneResponse;
  },

  listDocuments: (industry?: IndustryId | "all") => {
    const query = industry
      ? `/api/documents?industry=${encodeURIComponent(industry)}`
      : "/api/documents";
    return requestJson<DocumentListResponse>(query);
  },

  getDocumentChunks: (docId: string) =>
    requestJson<DocumentChunksResponse>(
      `/api/documents/${encodeURIComponent(docId)}/chunks`
    ),

  deleteDocument: (docId: string) =>
    requestJson<DocumentDeleteResponse>(
      `/api/documents/${encodeURIComponent(docId)}`,
      {
        method: "DELETE",
      }
    ),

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

  listHandoffs: (status?: "all" | "pending" | "resolved") => {
    const query =
      status && status !== "all"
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

  sendHandoffWebhook: (
    ticketId: string,
    options?: { targetUrl?: string; targetType?: WebhookTargetType }
  ) =>
    requestJson<HandoffWebhookResponse>(
      `/api/handoffs/${encodeURIComponent(ticketId)}/webhook`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          target_url: options?.targetUrl?.trim() || null,
          target_type: options?.targetType || "n8n",
        }),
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
