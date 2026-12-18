# Support Copilot — AI Customer Support Agent & RAG Knowledge Base

Production-ready full-stack **Minimalist SaaS Support Copilot** combining an **AI Document Assistant (RAG Knowledge Base)**, **Multi-Industry Customer Support Agent**, **Human-in-the-Loop Support Inbox**, and **Eval & Cost Observatory** — built with **Python 3.11 + FastAPI**, **SQLite (WAL)**, **Next.js App Router + TypeScript + Tailwind CSS**, and **Docker Compose**.

> **Tóm tắt tiếng Việt:** Nền tảng **Minimalist SaaS Support Copilot** (bật tắt song ngữ EN/VI) hỗ trợ **3 ngành hàng** (*E-Commerce*, *Healthcare*, *B2B SaaS*), kết hợp kho tri thức **RAG** (kéo-thả tải lên `.txt`/`.md`/`.pdf` tối đa 2 MB, tách đoạn có overlap, cô lập hoàn toàn theo `owner_id` để chống rò dữ liệu cross-principal), **AI Support Agent** (gọi tool theo schema Pydantic, **Guided 3-Step Flow**, **X-Ray Live Execution Trace**, **Website Widget Preview**), **Support Inbox (HITL)** (bản nháp AI Draft Reply kèm trích dẫn nguồn, bấm `Approve & Send` đẩy trực tiếp phản hồi nhân viên vào chat), và **Eval & Cost Observatory** (so sánh Prompt v1 vs v2, mô phỏng chặn regression gate, tính chi phí/1K chat). Đạt **62/62 automated pytest tests** và **100% RAG Eval Gate** hoàn toàn offline ở chế độ `LLM_PROVIDER=mock`, hỗ trợ chuyển đổi mượt sang Local AI (`ollama`) hoặc cloud (`openai`, `gemini`).

---

## UI Screenshots (Minimalist SaaS Copilot)

### 1. Support Chat, Guided 3-Step Flow & Grounded Citations
Clean light-mode chat canvas with interactive **Try 3-Step Flow** guide, industry switcher (*E-Commerce / Healthcare / B2B SaaS*), real-time record lookup + cited RAG policy grounding, **X-Ray** execution trace toggle, and floating **Website Widget Preview** toggle.

![Support Copilot Minimalist Chat](docs/screenshots/chat-minimal.png)

### 2. Support Inbox (Human-in-the-Loop Escalation Queue)
Escalated conversations automatically generate an editable **AI Draft Reply** grounded in cited RAG policies. Support specialists review the conversation stream, inspect cited sources, and click **Approve & Send** (atomically pushing a `human_agent` reply into the customer session) or **Resolve**.

![Support Inbox HITL Queue](docs/screenshots/support-inbox.png)

### 3. Eval & Cost Observatory + Principal-Isolated Knowledge Base Upload
Side-by-side **Prompt v1 vs v2** latency, cost per 1K chats (`$0.0911` GPT-4o-mini reference · `$0.00` Local Ollama), one-click **Simulate Bad Prompt** regression gate blocker, and a drag-and-drop **Knowledge Base** uploader (`.txt`, `.md`, `.pdf`, max 2 MB) scoped to the active industry and isolated to the caller's HMAC session.

![Eval and Docs Observatory](docs/screenshots/eval-and-docs.png)

---

## Key Capabilities

### 1. Minimalist SaaS Copilot UX (EN / VI)
- **3 Industry Verticals Out of the Box**:
  - **E-Commerce** (`ORD-1001`..`ORD-1005` + shipping, return/refund, warranty, payment policies)
  - **Healthcare** (`APT-2001`..`APT-2002` + NovaCare Clinic appointment, co-pay, telehealth & HIPAA policy)
  - **B2B SaaS** (`INV-3001`..`INV-3002` + NovaCloud Enterprise SLA, service credits, seat proration & Net-30 policy)
- **Guided 3-Step Flow (`Try 3-Step Flow`)**: Compact interactive strip at the top of Chat guiding evaluators through: (1) Ask refund/complaint → (2) Open `Inbox` & click `Approve & Send` → (3) Toggle `X-Ray` to inspect HMAC auth, tool latency, RAG scores, and guardrails.
- **Website Widget Preview (`Widget`)**: One-click floating bottom-right embeddable chat launcher + popup calling the exact same authenticated session API so business stakeholders can preview embedding on their website.
- **X-Ray Live Execution Trace (`X-Ray`)**: Toggleable right-hand inspector showing HMAC-SHA256 verification, Pydantic tool arguments & latency, cosine similarity bars against the `0.22` threshold, and guardrail status.

### 2. AI Document Assistant (RAG Knowledge Base)
- **Drag-and-Drop Document Upload (`POST /api/documents/upload`)**: Supports `.txt`, `.md`, and `.pdf` (via `pypdf`) with strict HTTP 400 validation (empty files, unsupported extensions, binary NUL payloads, invalid UTF-8, corrupt/blank PDFs), cross-platform filename sanitization, and streaming 64 KB chunk-bounded reads + early `Content-Length` enforcement returning **HTTP 413 Payload Too Large** above `MAX_UPLOAD_BYTES` (default **2 MB**).
- **Strict Principal Isolation (`owner_id`)**: Uploaded documents and chunks are tagged with the verified HMAC token `sub` (`owner_id`) and scoped to the selected `industry`. Seeded sample policies remain shared (`owner_id = 'system'`), while custom uploads are strictly invisible across principals across `/api/documents`, `/api/documents/search`, `/api/rag/query`, `/api/chat`, handoff draft citations, and public `/health`.
- **Overlapping Chunking & Multi-Provider Embeddings (`LLM_PROVIDER=mock|ollama|openai|gemini`)**:
  - `mock` (default): Deterministic 512-dim normalized dense vectors + cosine similarity — 100% reproducible offline without API keys.
  - `ollama` (Local AI): 100% private local inference (`llama3.2` + `nomic-embed-text` or local embeddings fallback), supporting Bearer auth proxy headers (`OLLAMA_API_KEY`).
  - `openai` / `gemini`: Cloud chat + embeddings via `.env`.
- **Verifiable Citations & Grounded Refusal**: Every answer cites `[filename #chunk_index]` with similarity score and exact excerpt. Queries below `RAG_SIMILARITY_THRESHOLD` (`0.22`) safely return `insufficient_evidence: true`.

### 3. Human-in-the-Loop Support Inbox & Agent Orchestration
- **Server-Issued HMAC-SHA256 Signed Bearer Auth**:
  - Public `POST /api/auth/session` issues signed `{ token, principal_id, expires_at }` tokens verified via constant-time `hmac.compare_digest` + `exp` check.
  - `DEMO_MODE=false` fails closed at startup if `AUTH_SIGNING_SECRET` is missing, `< 32` characters, or equal to the demo default.
  - All protected `/api/*` routes derive `owner_id` strictly from the verified token `sub` claim (ignoring spoofed headers such as `X-Client-Id`); cross-principal access returns HTTP 403.
- **Pydantic-Schema Tool Calling & Error Sanitization**:
  - `lookup_order(order_id)` — looks up orders (`ORD-*`), appointments (`APT-*`), and invoices (`INV-*`), handles `ORDER_NOT_FOUND`, and isolates `TOOL_TIMEOUT` / `TOOL_ERROR` (`ORD-TIMEOUT`, `ORD-ERROR`) without leaking internal errors.
  - `search_knowledge_base(query, top_k, industry)` — principal- and industry-scoped RAG Q&A.
  - `escalate_to_human(reason, summary, priority)` — creates a persisted `HND-XXXXXX` handoff ticket with an auto-generated **AI Draft Reply** and policy `draft_citations`.
- **Atomic HITL Resolution (`GET /api/handoffs`, `POST /api/handoffs/{id}/approve`, `POST /api/handoffs/{id}/resolve`)**: Approving a ticket atomically transitions `open`/`pending` → `resolved` (returning `409 Conflict` on duplicate/concurrent retries) and appends the specialist's `human_agent` reply directly into the customer's chat timeline.

### 4. Eval & Cost Observatory (`backend/eval/`)
- **15-Case Automated Benchmark (`eval/run_rag_eval.py`)**: Measures **Recall@3**, **Citation Accuracy** (verified strictly on cited chunks), **Out-of-scope Refusal Rate**, **Avg Latency**, **Avg Tokens / Request**, and **Estimated Cost / 1K Chats** with automated `>= 90%` regression gates.
- **Prompt Versioning & Regression Simulation (`GET /api/eval/compare`, `POST /api/eval/simulate`)**: Compares `v1_baseline` (`BLOCKED`) vs `v2_strict_grounded` (`PASS`, 55%+ token/cost reduction) and lets evaluators trigger `v2_broken` live to observe the regression gate blocking deployment.

---

## System Architecture

```mermaid
flowchart TB
    User["User Browser (Next.js Minimalist Copilot :3000)"]

    subgraph Frontend["Frontend (Next.js App Router + Tailwind CSS)"]
        ChatUI["Support Chat Tab<br/>3-Step Guided Flow, Citations, X-Ray Trace"]
        InboxUI["Support Inbox Tab (HITL)<br/>AI Draft Reply, Approve & Send, Resolve"]
        EvalUI["Eval & Docs Tab<br/>Prompt v1 vs v2 Observatory & Drag-Drop Upload"]
        WidgetUI["Website Widget Preview<br/>Floating Launcher + Live Session Popup"]
    end

    subgraph Backend["Backend (FastAPI :8000)"]
        API["FastAPI REST Layer (HMAC-SHA256 Bearer Auth)<br/>/health, /api/auth/session, /api/chat, /api/handoffs/*, /api/documents/*, /api/eval/*"]
        Agent["SupportAgentService<br/>Intent Routing, Multi-Industry Context, HITL Drafts"]
        Tools["ToolExecutor (Pydantic Schemas)<br/>lookup_order | search_knowledge_base | escalate_to_human"]
        RAG["RAGService (owner_id & industry scoped)<br/>2 MB Upload Validation, Chunker, Cosine Search"]
        LLM["LLMService<br/>LLM_PROVIDER = mock | ollama | openai | gemini"]
        Sess["SessionService<br/>Principal-Isolated Sessions, Handoff Tickets, Logs"]
    end

    DB[("SQLite (WAL, Parameterized)<br/>documents, chunks, orders, appointments, invoices, sessions, messages, handoff_tickets, request_logs")]
    Eval["RAG Eval & Cost Observatory<br/>eval_dataset.json -> eval_report.json / EVAL_REPORT.md"]

    User --> Frontend
    ChatUI --> API
    InboxUI --> API
    EvalUI --> API
    WidgetUI --> API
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

## Quick Start

### Option 1: Docker Compose (Recommended)

```bash
cp .env.example .env
docker compose up --build
```

- **Frontend UI:** `http://localhost:3000`
- **Backend API & Swagger Docs:** `http://localhost:8000/docs`
- **Health Check:** `http://localhost:8000/health`

Docker Compose waits for backend `/health` before starting the frontend (`depends_on: condition: service_healthy`).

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

Run completely private, `$0.00` local inference and embeddings with [Ollama](https://ollama.com):

```bash
# 1. Pull chat & embedding models
ollama pull llama3.2
ollama pull nomic-embed-text

# 2. Configure .env
LLM_PROVIDER=ollama
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=llama3.2
OLLAMA_EMBEDDING_MODEL=nomic-embed-text
OLLAMA_TIMEOUT_SECONDS=15.0
```

---

## Testing & RAG Evaluation

### Automated Backend Test Suite (`62 passed` via `.venv`)
```powershell
# From repository root (Windows PowerShell):
.\backend\.venv\Scripts\pytest.exe -v
```

Covers:
- Document upload (`.txt`, `.md`, `.pdf`), 2 MB streaming size limit (`413`), malformed/binary/corrupt PDF validation (`400`), industry scoping, and strict cross-principal `owner_id` isolation
- HMAC-SHA256 Bearer auth, tampered/expired tokens (`401`), `DEMO_MODE=false` fail-closed startup, and cross-principal session/log/handoff isolation (`403`)
- Multi-industry lookups (`E-Commerce`, `Healthcare`, `B2B SaaS`), tool timeouts/errors & zero secret leakage
- Support Inbox HITL drafts, atomic `Approve & Send` concurrency guard (`409` on retry), and `Resolve`
- Prompt v1 vs v2 Eval & Cost Observatory + `v2_broken` regression gate blocking
- Ollama local provider, Bearer auth headers, and local embedding fallback

### RAG Evaluation Benchmark (via `.venv`)
```powershell
cd backend
.\.venv\Scripts\python.exe eval/run_rag_eval.py
```

#### Actual Evaluation Results (`LLM_PROVIDER=mock`, `prompt=v2_strict_grounded`, `threshold=0.22`, `top_k=3`)

| Metric | Result | Min Threshold | Gate Status | Details |
| --- | --- | --- | --- | --- |
| **Total Evaluation Cases** | **15** | — | **INFO** | 12 in-scope + 3 out-of-scope |
| **Recall@3** | **100.0%** | `>= 90.0%` | **PASS** | All 12 in-scope queries retrieved the expected policy document in top-3 |
| **Citation Accuracy** | **100.0%** | `>= 90.0%` | **PASS** | Top citation matched expected source & keywords strictly within cited chunks |
| **Out-of-scope Refusal Rate** | **100.0%** | `>= 90.0%` | **PASS** | All 3 out-of-scope queries returned `insufficient_evidence: true` with 0 fabricated citations |
| **Avg Top Score (In-Scope)** | `0.3791` | `>= 0.22` | **INFO** | Strong retrieval separation above `0.22` |
| **Avg Top Score (Out-of-Scope)** | `0.1258` | `< 0.22` | **INFO** | Cleanly below refusal threshold `0.22` |
| **Est. Cost / 1K Chats** | `$0.0911` | — | **INFO** | GPT-4o-mini reference (`337 tok/req`) · **`$0.00` on Local Ollama** |
| **Overall Regression Gate** | **PASS** | All >= 90% | **PASS** | Zero failed cases (`eval_report.json` & `EVAL_REPORT.md` up to date) |

Full per-case breakdown is stored in [backend/eval/EVAL_REPORT.md](backend/eval/EVAL_REPORT.md).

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
| `AUTH_SIGNING_SECRET` | `dev-demo-hmac-signing-secret-change-me` | Server-side HMAC-SHA256 secret signing `Authorization: Bearer <token>` principal tokens from `POST /api/auth/session` |
| `AUTH_TOKEN_TTL_SECONDS` | `86400` | Lifetime in seconds (default 24h) for server-issued principal session tokens |
| `MAX_UPLOAD_BYTES` | `2097152` | Maximum upload payload size in bytes (2 MB default; enforced via early `Content-Length` + 64 KB streaming chunks, HTTP 413 on overflow) |
| `LLM_PROVIDER` | `mock` | `mock` (offline deterministic), `ollama` (local AI), `openai`, or `gemini` |
| `OPENAI_API_KEY` | `""` | Required only when `LLM_PROVIDER=openai` |
| `GEMINI_API_KEY` | `""` | Required only when `LLM_PROVIDER=gemini` |
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Local Ollama server base URL (used when `LLM_PROVIDER=ollama`) |
| `OLLAMA_API_KEY` | `""` | Optional Bearer token for authenticated Ollama reverse proxies |
| `OLLAMA_MODEL` | `llama3.2` | Ollama chat model for grounded RAG synthesis |
| `OLLAMA_EMBEDDING_MODEL` | `nomic-embed-text` | Ollama embedding model (or `local` for offline deterministic embeddings) |
| `OLLAMA_TIMEOUT_SECONDS` | `15.0` | HTTP timeout budget in seconds for Ollama API requests |
| `DATABASE_PATH` | `./data/support_agent.db` | SQLite database file path |
| `RAG_SIMILARITY_THRESHOLD` | `0.22` | Minimum top cosine similarity score before returning `insufficient_evidence` |
| `TOOL_TIMEOUT_SECONDS` | `3.0` | Timeout budget for `lookup_order` tool execution |
| `NEXT_PUBLIC_API_BASE_URL` | `http://localhost:8000` | Backend base URL used by the Next.js frontend |
