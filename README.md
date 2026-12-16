# AI Customer Support Agent & RAG Knowledge Base

Production-ready full-stack portfolio project combining **Project 1 (AI Document Assistant - RAG)** and **Project 2 (AI Customer Support Agent)** into a single cohesive platform built with **Python 3.11 + FastAPI**, **SQLite**, **Next.js App Router + TypeScript + Tailwind CSS**, and **Docker Compose**.

> **Tóm tắt tiếng Việt:** Hệ thống trợ lý CSKH thông minh kết hợp kho tri thức **RAG** (upload `.md`/`.txt`/`.pdf`, tách đoạn có overlap, tạo vector embedding, tìm kiếm ngữ nghĩa, trích dẫn nguồn kiểm chứng được và từ chối khi thiếu bằng chứng) cùng **AI Customer Support Agent** (gọi tool theo schema Pydantic để tra cứu đơn hàng, xử lý timeout/lỗi an toàn, lưu lịch sử hội thoại cô lập theo session, tự động chuyển nhân viên **Human Handoff** kèm ticket/lý do/tóm tắt và ghi log có cấu trúc theo `request_id`/`session_id`). Mặc định chạy hoàn toàn offline ở chế độ `LLM_PROVIDER=mock` (không cần API key), hỗ trợ chuyển đổi sang `openai` hoặc `gemini`.

---

## Key Capabilities

### 1. AI Document Assistant (RAG Knowledge Base)
- **Document Ingestion (`POST /api/documents/upload`)**: Supports `.md`, `.txt`, and `.pdf` (via `pypdf`), with strict HTTP 400 validation for empty files, unsupported extensions, binary garbage, and corrupt/blank PDFs.
- **Overlapping Chunking & Vector Indexing**: Splits documents into overlapping chunks tracking exact `doc_id`, `filename`, `chunk_index`, `char_start`, and `char_end`.
- **Multi-mode Embeddings (`LLM_PROVIDER=mock|openai|gemini`)**:
  - `mock` (default): Deterministic 512-dim normalized dense vectors (signed feature hashing of canonicalized unigrams, bigrams, and character 4-grams) + cosine similarity — 100% reproducible offline without API keys.
  - `openai` / `gemini`: Switches seamlessly to OpenAI or Google Gemini embeddings and chat completion APIs via `.env`.
- **Verifiable Citations & Grounded Refusal**: Every answer cites `[filename #chunk_index]` with similarity score and exact excerpt. Queries below `RAG_SIMILARITY_THRESHOLD` return `insufficient_evidence: true` without hallucinating.
- **Reproducible RAG Evaluation (`backend/eval/`)**: 15-case benchmark measuring **Recall@3**, **Citation Accuracy**, and **Out-of-scope Refusal Rate**, exposed both as Markdown/JSON reports and live in the UI via `GET /api/eval/report`.

### 2. AI Customer Support Agent
- **Pydantic-Schema Tool Calling**:
  - `lookup_order(order_id)` — queries parameterized SQLite orders (`ORD-1001`..`ORD-1005`), handles `ORDER_NOT_FOUND`, and isolates `TOOL_TIMEOUT` / `TOOL_ERROR` (with both deterministic demo IDs `ORD-TIMEOUT`, `ORD-ERROR` and injectable hooks for unit tests).
  - `search_knowledge_base(query, top_k)` — grounded policy Q&A with verifiable citations.
  - `escalate_to_human(reason, summary, priority)` — creates a persisted `HND-XXXXXX` handoff ticket.
- **Multi-turn Session Persistence & Isolation**: Persists messages and `active_order_id` per `session_id` in SQLite; follow-up questions resolve within the active session with strict isolation across concurrent sessions.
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
        API["FastAPI REST Layer<br/>/health, /api/chat, /api/documents/*, /api/sessions/*, /api/logs, /api/eval/report"]
        Agent["SupportAgentService<br/>Intent Routing, Context Resolution, Handoff Policy"]
        Tools["ToolExecutor (Pydantic Schemas)<br/>lookup_order | search_knowledge_base | escalate_to_human"]
        RAG["RAGService<br/>Validation, Overlapping Chunker, Cosine Search, Citations"]
        LLM["LLMService<br/>LLM_PROVIDER = mock | openai | gemini"]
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

---

## Testing & RAG Evaluation

### Run Automated Backend Test Suite (`pytest`)
```bash
cd backend
pytest -v
```

### Run RAG Evaluation Benchmark
```bash
cd backend
python eval/run_rag_eval.py
```

This indexes `backend/sample_data/` (`shipping_policy.md`, `return_refund_policy.md`, `warranty_policy.md`, `payment_account_faq.md`) into an isolated temporary SQLite DB, evaluates all 15 questions in `backend/eval/eval_dataset.json`, and regenerates `backend/eval/eval_report.json` and `backend/eval/EVAL_REPORT.md`.

### Actual Evaluation Results (`LLM_PROVIDER=mock`, `threshold=0.22`, `top_k=3`)

| Metric | Result | Details |
| --- | --- | --- |
| **Total Evaluation Cases** | **15** | 12 in-scope + 3 out-of-scope |
| **Recall@3** | **100.0%** | All 12 in-scope queries retrieved the expected policy document in top-3 |
| **Citation Accuracy** | **100.0%** | Top citation matched expected source & grounded keywords on all 12 cases |
| **Out-of-scope Refusal Rate** | **100.0%** | All 3 out-of-scope queries returned `insufficient_evidence: true` with 0 fabricated citations |
| **Avg Top Score (In-Scope)** | `0.3791` | Strong retrieval separation above `0.22` |
| **Avg Top Score (Out-of-Scope)** | `0.1258` | Cleanly below refusal threshold `0.22` |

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
| `LLM_PROVIDER` | `mock` | `mock` (offline deterministic), `openai`, or `gemini` |
| `OPENAI_API_KEY` | `""` | Required only when `LLM_PROVIDER=openai` |
| `GEMINI_API_KEY` | `""` | Required only when `LLM_PROVIDER=gemini` |
| `DATABASE_PATH` | `./data/support_agent.db` | SQLite database file path |
| `RAG_SIMILARITY_THRESHOLD` | `0.22` | Minimum top cosine similarity score before returning `insufficient_evidence` |
| `TOOL_TIMEOUT_SECONDS` | `3.0` | Timeout budget for `lookup_order` tool execution |
| `NEXT_PUBLIC_API_BASE_URL` | `http://localhost:8000` | Backend base URL used by the Next.js frontend |
