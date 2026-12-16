# AI Customer Support Agent & RAG Knowledge Base

Production-ready full-stack portfolio project combining **Project 1 (AI Document Assistant - RAG)** and **Project 2 (AI Customer Support Agent)** into a single cohesive platform built with **Python 3.11 + FastAPI**, **SQLite**, **Next.js App Router + TypeScript + Tailwind CSS**, and **Docker Compose**.

> **Tóm tắt tiếng Việt:** Hệ thống trợ lý CSKH thông minh kết hợp kho tri thức **RAG** (upload `.md`/`.txt`/`.pdf`, tách đoạn có overlap, tạo vector embedding, tìm kiếm ngữ nghĩa, trích dẫn nguồn kiểm chứng được và từ chối khi thiếu bằng chứng) cùng **AI Customer Support Agent** (gọi tool theo schema Pydantic để tra cứu đơn hàng, xử lý timeout/lỗi an toàn, lưu lịch sử hội thoại cô lập theo session, tự động chuyển nhân viên **Human Handoff** kèm ticket/lý do/tóm tắt và ghi log có cấu trúc theo `request_id`/`session_id`). Mặc định chạy hoàn toàn offline ở chế độ `LLM_PROVIDER=mock` (không cần API key), hỗ trợ chuyển đổi sang Local AI (`ollama`) hoặc cloud (`openai`, `gemini`).

---

## Key Capabilities

### 1. AI Document Assistant (RAG Knowledge Base)
- **Document Ingestion (`POST /api/documents/upload`)**: Supports `.md`, `.txt`, and `.pdf` (via `pypdf`), with strict HTTP 400 validation for empty files, unsupported extensions, binary garbage, and corrupt/blank PDFs, plus streaming 64 KB chunk-bounded reads and early `Content-Length` checks returning **HTTP 413 Payload Too Large** above `MAX_UPLOAD_BYTES` (default `10 MB`).
- **Overlapping Chunking & Vector Indexing**: Splits documents into overlapping chunks tracking exact `doc_id`, `filename`, `chunk_index`, `char_start`, and `char_end`.
- **Multi-mode Embeddings & Chat (`LLM_PROVIDER=mock|ollama|openai|gemini`)**:
  - `mock` (default): Deterministic 512-dim normalized dense vectors (signed feature hashing of canonicalized unigrams, bigrams, and character 4-grams) + cosine similarity — 100% reproducible offline without API keys.
  - `ollama` (Local AI): Runs 100% locally via Ollama (`POST /api/chat` with `llama3.2` + `POST /api/embeddings` with `nomic-embed-text`), with strict HTTP timeouts and sanitized error handling so internal endpoints never leak to clients.
  - `openai` / `gemini`: Switches seamlessly to OpenAI or Google Gemini embeddings and chat completion APIs via `.env`.
- **Verifiable Citations & Grounded Refusal**: Every answer cites `[filename #chunk_index]` with similarity score and exact excerpt. Queries below `RAG_SIMILARITY_THRESHOLD` return `insufficient_evidence: true` without hallucinating.
- **Reproducible RAG Evaluation (`backend/eval/`)**: 15-case benchmark measuring **Recall@3**, **Citation Accuracy** (verified strictly against cited chunks without counting answer text), and **Out-of-scope Refusal Rate** with automated regression gates (`>= 90%` each, non-zero exit on failure), exposed both as Markdown/JSON reports and live in the UI via `GET /api/eval/report`.

### 2. AI Customer Support Agent
- **Server-Issued HMAC-SHA256 Signed Bearer Token & Principal Isolation**:
  - Clients obtain a signed principal token from public `POST /api/auth/session` (returning `{ token, principal_id, expires_at }`, signed with HMAC-SHA256 using `AUTH_SIGNING_SECRET` and verified via constant-time `hmac.compare_digest` + `exp` check). `GET /health` and `POST /api/auth/session` remain public; all protected `/api/*` endpoints require `Authorization: Bearer <token>` and return **HTTP 401** on missing, malformed, tampered, or expired tokens.
  - `DEMO_MODE=true` provides a local demo signing secret, while `DEMO_MODE=false` fails closed at startup if `AUTH_SIGNING_SECRET` is missing, shorter than 32 characters, or set to the default demo secret.
  - Session & log endpoints (`/api/chat`, `/api/sessions`, `/api/sessions/{session_id}`, `/api/sessions/{session_id}/logs`, `/api/logs`) derive `owner_id` strictly from the verified token `sub` claim (ignoring any client-supplied headers such as `X-Client-Id`); cross-principal reads or writes return HTTP 403.
- **Pydantic-Schema Tool Calling & Safe Error Sanitization**:
  - `lookup_order(order_id)` — queries parameterized SQLite orders (`ORD-1001`..`ORD-1005`), handles `ORDER_NOT_FOUND`, and isolates `TOOL_TIMEOUT` / `TOOL_ERROR` (with both deterministic demo IDs `ORD-TIMEOUT`, `ORD-ERROR` and injectable hooks for unit tests).
  - `search_knowledge_base(query, top_k)` — grounded policy Q&A with verifiable citations.
  - `escalate_to_human(reason, summary, priority)` — creates a persisted `HND-XXXXXX` handoff ticket.
  - Client responses expose only sanitized `error_code` + `public_message`; raw `internal_error` details are written exclusively to structured server-side JSON logs.
- **Multi-turn Session Persistence & Isolation**: Persists messages and `active_order_id` per `session_id` and `owner_id` in SQLite; follow-up questions resolve within the active session with strict isolation across concurrent sessions and clients.
- **Human Handoff & Structured Telemetry**: Automatically escalates explicit human requests, sensitive fraud/dispute complaints, and unrecoverable tool failures. Every turn logs `request_id`, `session_id`, `tool_calls`, latency, error codes, and handoff state to SQLite and structured JSON logs.

---

## System Architecture

```mermaid
flowchart TB
    User["User Browser (Next.js Blueprint Console :3000)"]

    subgraph Frontend["Frontend (Next.js App Router + Tailwind CSS)"]
        ChatUI["Support Chat Tab<br/>Multi-session, Tool Traces, Citations, Handoff Card"]
        KBUI["Knowledge Base Tab<br/>Upload .md/.txt/.pdf & Semantic Search Tester"]
        EvalUI["Logs & RAG Eval Tab<br/>Telemetry Logs & Recall@3 Dashboard"]
    end

    subgraph Backend["Backend (FastAPI :8000)"]
        API["FastAPI REST Layer<br/>/health, /api/auth/session, /api/chat, /api/documents/*, /api/sessions/*, /api/logs, /api/eval/report"]
        Agent["SupportAgentService<br/>Intent Routing, Context Resolution, Handoff Policy"]
        Tools["ToolExecutor (Pydantic Schemas)<br/>lookup_order | search_knowledge_base | escalate_to_human"]
        RAG["RAGService<br/>Validation, Overlapping Chunker, Cosine Search, Citations"]
        LLM["LLMService<br/>LLM_PROVIDER = mock | ollama | openai | gemini"]
        Sess["SessionService<br/>Sessions, Messages, Handoff Tickets, Request Logs"]
    end

    DB[("SQLite (WAL, Parameterized)<br/>documents, chunks, orders, sessions, messages, handoff_tickets, request_logs")]
    Eval["RAG Eval Harness<br/>eval_dataset.json -> eval_report.json / EVAL_REPORT.md"]

    User --> Frontend
    ChatUI --> API
    KBUI --> API
    EvalUI --> API
    API --> Agent
    API --> RAG
    API --> Sess
    Agent --> Tools
    Agent --> Sess
    Tools --> RAG
    Tools --> DB
    Tools --> Sess
    RAG --> LLM
    RAG --> DB
    Sess --> DB
    Eval --> RAG
```

---

## Agent & Data Workflow

```mermaid
sequenceDiagram
    participant U as Customer
    participant API as FastAPI /api/chat
    participant A as SupportAgentService
    participant T as ToolExecutor (Pydantic)
    participant DB as SQLite / RAG Index

    U->>API: POST /api/chat {session_id?, message}
    API->>A: Load/create session + active_order_id + history
    alt Explicit human request or sensitive dispute
        A->>T: escalate_to_human(reason, summary, priority)
        T->>DB: INSERT handoff_tickets (HND-XXXXXX)
    else Order ID or multi-turn order follow-up
        A->>T: lookup_order(order_id) [timeout-guarded]
        T->>DB: Parameterized SELECT orders
        alt TOOL_TIMEOUT or TOOL_ERROR
            A->>T: escalate_to_human(reason, summary)
            T->>DB: INSERT handoff_tickets
        else Valid Order + Policy question
            A->>T: search_knowledge_base(query)
            T->>DB: Cosine similarity over chunks
        end
    else Policy / General Support Q&A
        A->>T: search_knowledge_base(query)
        T->>DB: Cosine similarity vs RAG_SIMILARITY_THRESHOLD
    end
    A->>DB: Save assistant message + structured request_logs
    A-->>U: ChatResponse {request_id, reply, citations, tool_calls, handoff, insufficient_evidence}
```

---

## Quick Start

### Option 1: Docker Compose (Recommended)

```bash
cp .env.example .env
docker compose up --build
```

- **Frontend UI:** `http://localhost:3000`
- **Backend API & Swagger Docs:** `http://localhost:8000/docs`
- **Health Check:** `http://localhost:8000/health`

Docker Compose automatically checks backend `/health` before starting the frontend (`depends_on: condition: service_healthy`).

### Option 2: Local Development

#### Backend (Python 3.11+)
```bash
cd backend
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# macOS / Linux:
# source .venv/bin/activate

pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

#### Frontend (Node.js 20+)
```bash
cd frontend
npm install
npm run dev
```

### Option 3: Local AI with Ollama (`LLM_PROVIDER=ollama`)

Run completely private, zero-cost local inference and embeddings with [Ollama](https://ollama.com):

```bash
# 1. Pull the default chat & embedding models
ollama pull llama3.2
ollama pull nomic-embed-text

# 2. Configure .env
LLM_PROVIDER=ollama
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=llama3.2
OLLAMA_EMBEDDING_MODEL=nomic-embed-text
OLLAMA_TIMEOUT_SECONDS=15.0
```

Then start the backend & frontend normally. Note: when switching embedding providers on an existing SQLite database, clear `backend/data/support_agent.db` so documents are re-indexed with matching vector dimensions.

---

## Testing & RAG Evaluation

### Run Automated Backend Test Suite (`pytest` via `.venv`)
```powershell
# From repository root (Windows PowerShell):
.\backend\.venv\Scripts\pytest -v

# Or from backend/:
cd backend
.\.venv\Scripts\pytest -v
```

### Run RAG Evaluation Benchmark (via `.venv`)
```powershell
cd backend
.\.venv\Scripts\python eval/run_rag_eval.py
```

This indexes `backend/sample_data/` (`shipping_policy.md`, `return_refund_policy.md`, `warranty_policy.md`, `payment_account_faq.md`) into an isolated temporary SQLite DB, evaluates all 15 questions in `backend/eval/eval_dataset.json` (verifying `citation_accuracy` keywords strictly on cited chunks and enforcing regression thresholds `MIN_RECALL_AT_K = 0.9`, `MIN_CITATION_ACCURACY = 0.9`, `MIN_REFUSAL_RATE = 0.9`), and regenerates `backend/eval/eval_report.json` and `backend/eval/EVAL_REPORT.md`. The runner exits with code `1` if any regression gate fails.

### Actual Evaluation Results (`LLM_PROVIDER=mock`, `threshold=0.22`, `top_k=3`)

| Metric | Result | Min Threshold | Gate Status | Details |
| --- | --- | --- | --- | --- |
| **Total Evaluation Cases** | **15** | — | **INFO** | 12 in-scope + 3 out-of-scope |
| **Recall@3** | **100.0%** | `>= 90.0%` | **PASS** | All 12 in-scope queries retrieved the expected policy document in top-3 |
| **Citation Accuracy** | **100.0%** | `>= 90.0%` | **PASS** | Top citation matched expected source & expected keywords strictly within cited chunks |
| **Out-of-scope Refusal Rate** | **100.0%** | `>= 90.0%` | **PASS** | All 3 out-of-scope queries returned `insufficient_evidence: true` with 0 fabricated citations |
| **Avg Top Score (In-Scope)** | `0.3791` | `>= 0.22` | **INFO** | Strong retrieval separation above `0.22` |
| **Avg Top Score (Out-of-Scope)** | `0.1258` | `< 0.22` | **INFO** | Cleanly below refusal threshold `0.22` |
| **Overall Regression Gate** | **PASS** | All >= 90% | **PASS** | Zero failed cases (`eval_report.json` & `EVAL_REPORT.md` up to date) |

Full per-case breakdown and edge-case notes are stored in [backend/eval/EVAL_REPORT.md](backend/eval/EVAL_REPORT.md).

### Frontend Verification
```bash
cd frontend
npm run lint
npm run build
```

---

## Environment Variables

See `.env.example` for all supported variables:

| Variable | Default | Description |
| --- | --- | --- |
| `DEMO_MODE` | `true` | Uses local demo signing secret when `true`; fails closed if `false` and `AUTH_SIGNING_SECRET` is missing, `< 32` chars, or equal to the default demo secret |
| `AUTH_SIGNING_SECRET` | `dev-demo-hmac-signing-secret-change-me` | Server-side HMAC-SHA256 secret used to sign and verify `Authorization: Bearer <token>` principal tokens issued by `POST /api/auth/session` |
| `AUTH_TOKEN_TTL_SECONDS` | `86400` | Lifetime in seconds (default 24h) for server-issued principal session tokens |
| `MAX_UPLOAD_BYTES` | `10485760` | Maximum upload payload size in bytes (10 MB default; enforced via early `Content-Length` + 64 KB streaming chunks, HTTP 413 on overflow) |
| `LLM_PROVIDER` | `mock` | `mock` (offline deterministic), `ollama` (local AI), `openai`, or `gemini` |
| `OPENAI_API_KEY` | `""` | Required only when `LLM_PROVIDER=openai` |
| `GEMINI_API_KEY` | `""` | Required only when `LLM_PROVIDER=gemini` |
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Local Ollama server base URL (used when `LLM_PROVIDER=ollama`) |
| `OLLAMA_MODEL` | `llama3.2` | Ollama chat model for grounded RAG synthesis |
| `OLLAMA_EMBEDDING_MODEL` | `nomic-embed-text` | Ollama embedding model for vector indexing & search |
| `OLLAMA_TIMEOUT_SECONDS` | `15.0` | HTTP timeout budget in seconds for Ollama API requests |
| `DATABASE_PATH` | `./data/support_agent.db` | SQLite database file path |
| `RAG_SIMILARITY_THRESHOLD` | `0.22` | Minimum top cosine similarity score before returning `insufficient_evidence` |
| `TOOL_TIMEOUT_SECONDS` | `3.0` | Timeout budget for `lookup_order` tool execution |
| `NEXT_PUBLIC_API_BASE_URL` | `http://localhost:8000` | Backend base URL used by the Next.js frontend (auto-acquires and refreshes server-issued Bearer tokens via `POST /api/auth/session`) |
