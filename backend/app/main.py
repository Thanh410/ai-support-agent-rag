from __future__ import annotations

import json
import logging
from collections import deque
from contextlib import asynccontextmanager
from dataclasses import dataclass
from threading import Lock
import time
from typing import Any

import httpx
from fastapi import (
    APIRouter,
    Depends,
    FastAPI,
    File,
    HTTPException,
    Query,
    Request,
    Security,
    UploadFile,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.config import Settings, get_settings
from app.db import Database
from app.schemas.auth import AuthSessionResponse
from app.schemas.chat import (
    ChatRequest,
    ChatResponse,
    HandoffApproveRequest,
    HandoffListResponse,
    HandoffWebhookRequest,
    HandoffWebhookResponse,
)
from app.schemas.documents import (
    DocumentChunksResponse,
    DocumentDeleteResponse,
    DocumentListResponse,
    DocumentUploadResponse,
    RagQueryRequest,
    RagQueryResponse,
    SearchRequest,
    SearchResponse,
)
from app.schemas.eval import (
    EvalCompareResponse,
    EvalReportResponse,
    EvalSimulateRequest,
    EvalSimulateResponse,
)
from app.schemas.logs import RequestLogListResponse
from app.schemas.sessions import (
    HandoffActionResponse,
    SessionCreateRequest,
    SessionDetailResponse,
    SessionFeedbackRecord,
    SessionFeedbackRequest,
    SessionListResponse,
    SessionSummary,
)
from app.services.agent import SupportAgentService
from app.services.auth import AuthPrincipal, AuthService, AuthTokenError
from app.services.eval_service import build_compare_response, run_simulation
from app.services.llm import LLMProviderError, LLMService
from app.services.rag import (
    DocumentAccessDeniedError,
    DocumentNotFoundError,
    DocumentTooLargeError,
    DocumentValidationError,
    RAGService,
    read_upload_bounded,
)
from app.services.sessions import (
    HandoffAlreadyProcessedError,
    HandoffNotFoundError,
    SessionAccessDeniedError,
    SessionNotFoundError,
    SessionService,
)
from app.services.tools import OrderLookupHook, ToolExecutor
from app.services.webhook import (
    DNSResolver,
    WebhookDeliveryError,
    WebhookValidationError,
    dispatch_handoff_webhook,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)

bearer_scheme = HTTPBearer(auto_error=False)


class PrincipalRateLimiter:
    """Thread-safe per-principal sliding-window rate limiter (requests per 60s)."""

    def __init__(self, max_requests_per_minute: int, window_seconds: float = 60.0) -> None:
        self.max_requests = max_requests_per_minute
        self.window_seconds = window_seconds
        self._lock = Lock()
        self._buckets: dict[str, deque[float]] = {}

    def check(self, principal_id: str) -> None:
        if self.max_requests <= 0:
            return
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            bucket = self._buckets.setdefault(principal_id, deque())
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= self.max_requests:
                raise HTTPException(
                    status_code=429,
                    detail="Rate limit exceeded. Please wait before sending more messages.",
                )
            bucket.append(now)


@dataclass
class ServiceContainer:
    settings: Settings
    auth: AuthService
    db: Database
    llm: LLMService
    rag: RAGService
    sessions: SessionService
    tools: ToolExecutor
    agent: SupportAgentService
    webhook_http_transport: httpx.BaseTransport | None = None
    webhook_dns_resolver: DNSResolver | None = None


def build_services(
    settings: Settings | None = None,
    *,
    auto_seed: bool = True,
    order_lookup_override: OrderLookupHook | None = None,
    llm_http_transport: httpx.BaseTransport | None = None,
    webhook_http_transport: httpx.BaseTransport | None = None,
    webhook_dns_resolver: DNSResolver | None = None,
) -> ServiceContainer:
    cfg = settings or get_settings()
    cfg.validate_security_settings()
    auth = AuthService(
        signing_secret=cfg.auth_signing_secret,
        token_ttl_seconds=cfg.auth_token_ttl_seconds,
    )
    db = Database(cfg.resolved_db_path())
    llm = LLMService(cfg, http_transport=llm_http_transport)
    rag = RAGService(db=db, llm=llm, settings=cfg)
    sessions = SessionService(db=db)
    tools = ToolExecutor(
        db=db,
        rag=rag,
        sessions=sessions,
        timeout_seconds=cfg.tool_timeout_seconds,
        order_lookup_override=order_lookup_override,
    )
    agent = SupportAgentService(
        db=db,
        rag=rag,
        sessions=sessions,
        tools=tools,
        llm=llm,
        settings=cfg,
    )
    if auto_seed:
        db.seed_orders_if_empty()
        db.seed_industry_records_if_empty()
        rag.seed_sample_documents_if_empty()
    return ServiceContainer(
        settings=cfg,
        auth=auth,
        db=db,
        llm=llm,
        rag=rag,
        sessions=sessions,
        tools=tools,
        agent=agent,
        webhook_http_transport=webhook_http_transport,
        webhook_dns_resolver=webhook_dns_resolver,
    )


def create_app(
    settings: Settings | None = None,
    *,
    auto_seed: bool = True,
    order_lookup_override: OrderLookupHook | None = None,
    llm_http_transport: httpx.BaseTransport | None = None,
    webhook_http_transport: httpx.BaseTransport | None = None,
    webhook_dns_resolver: DNSResolver | None = None,
) -> FastAPI:
    cfg = settings or get_settings()
    container = build_services(
        cfg,
        auto_seed=auto_seed,
        order_lookup_override=order_lookup_override,
        llm_http_transport=llm_http_transport,
        webhook_http_transport=webhook_http_transport,
        webhook_dns_resolver=webhook_dns_resolver,
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        yield

    app = FastAPI(
        title="AI Customer Support Agent & RAG Knowledge Base",
        version="1.1.0",
        lifespan=lifespan,
    )
    app.state.container = container
    chat_rate_limiter = PrincipalRateLimiter(cfg.chat_rate_limit_per_minute)
    app.state.chat_rate_limiter = chat_rate_limiter

    @app.exception_handler(LLMProviderError)
    async def handle_llm_provider_error(_request: Request, exc: LLMProviderError):
        return JSONResponse(
            status_code=503,
            content={
                "detail": exc.public_message,
                "error_code": exc.error_code,
            },
        )

    @app.middleware("http")
    async def enforce_upload_size_limit(request: Request, call_next):
        if request.method == "POST" and request.url.path == "/api/documents/upload":
            try:
                app.state.container.auth.verify_authorization_header(
                    request.headers.get("authorization")
                )
            except AuthTokenError as exc:
                return JSONResponse(
                    status_code=401,
                    content={"detail": str(exc)},
                    headers={"WWW-Authenticate": "Bearer"},
                )
            raw_cl = request.headers.get("content-length")
            if raw_cl is not None:
                try:
                    content_length = int(raw_cl)
                except ValueError:
                    content_length = -1
                max_bytes = app.state.container.settings.max_upload_bytes
                if content_length > max_bytes:
                    return JSONResponse(
                        status_code=413,
                        content={
                            "detail": (
                                f"Uploaded file exceeds maximum allowed size of "
                                f"{max_bytes} bytes."
                            )
                        },
                    )
        return await call_next(request)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins_list(),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    def get_current_principal(
        request: Request,
        _credentials: HTTPAuthorizationCredentials | None = Security(bearer_scheme),
    ) -> AuthPrincipal:
        try:
            return app.state.container.auth.verify_authorization_header(
                request.headers.get("authorization")
            )
        except AuthTokenError as exc:
            raise HTTPException(
                status_code=401,
                detail=str(exc),
                headers={"WWW-Authenticate": "Bearer"},
            ) from exc

    @app.get("/health")
    def health_check() -> dict[str, Any]:
        stats = app.state.container.db.health_stats()
        return {
            "status": "ok",
            "database": stats["database"],
            "document_count": stats["document_count"],
            "total_document_count": stats["total_document_count"],
            "industry_document_counts": stats["industry_document_counts"],
            "chunk_count": stats["chunk_count"],
            "order_count": stats["order_count"],
            "appointment_count": stats["appointment_count"],
            "invoice_count": stats["invoice_count"],
            "session_count": stats["session_count"],
            "llm_provider": app.state.container.settings.llm_provider,
            "llm_fallback_providers": app.state.container.settings.resolved_fallback_providers(),
            "demo_mode": app.state.container.settings.demo_mode,
        }

    @app.post("/api/auth/session", response_model=AuthSessionResponse)
    def issue_auth_session() -> AuthSessionResponse:
        return app.state.container.auth.issue_session()

    api_router = APIRouter(
        prefix="/api", dependencies=[Depends(get_current_principal)]
    )

    @api_router.get("/tools")
    def list_tools() -> dict[str, Any]:
        return {"tools": app.state.container.tools.get_tool_schemas()}

    @api_router.get("/orders")
    def list_orders() -> dict[str, Any]:
        return {"orders": app.state.container.db.list_orders()}

    @api_router.get("/records")
    def list_industry_records(
        industry: str = Query(default="ecommerce"),
    ) -> dict[str, Any]:
        normalized = industry.strip().lower()
        if normalized == "healthcare":
            return {"industry": "healthcare", "records": app.state.container.db.list_appointments()}
        if normalized == "b2b_saas":
            return {"industry": "b2b_saas", "records": app.state.container.db.list_invoices()}
        return {"industry": "ecommerce", "records": app.state.container.db.list_orders()}

    # --- RAG Knowledge Base Endpoints (Principal-Isolated Custom Uploads) ---

    @api_router.post("/documents/upload", response_model=DocumentUploadResponse)
    async def upload_document(
        request: Request,
        file: UploadFile = File(...),
        industry: str = Query(default="ecommerce"),
        principal: AuthPrincipal = Depends(get_current_principal),
    ) -> DocumentUploadResponse:
        max_bytes = app.state.container.settings.max_upload_bytes
        raw_cl = request.headers.get("content-length")
        if raw_cl is not None:
            try:
                content_length = int(raw_cl)
            except ValueError:
                content_length = -1
            if content_length > max_bytes:
                raise HTTPException(
                    status_code=413,
                    detail=f"Uploaded file exceeds maximum allowed size of {max_bytes} bytes.",
                )

        try:
            raw_bytes = await read_upload_bounded(file, max_bytes=max_bytes)
            doc = app.state.container.rag.ingest_file(
                filename=file.filename or "",
                raw_bytes=raw_bytes,
                content_type=file.content_type or "application/octet-stream",
                industry=industry,
                owner_id=principal.principal_id,
            )
        except DocumentTooLargeError as exc:
            raise HTTPException(status_code=413, detail=str(exc)) from exc
        except DocumentValidationError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        return DocumentUploadResponse(
            document=doc,
            message=f"Indexed '{doc.filename}' into {doc.chunk_count} searchable chunks.",
        )

    @api_router.get("/documents", response_model=DocumentListResponse)
    def list_documents(
        industry: str | None = Query(default=None),
        principal: AuthPrincipal = Depends(get_current_principal),
    ) -> DocumentListResponse:
        return app.state.container.rag.list_documents(
            industry=industry, owner_id=principal.principal_id
        )

    @api_router.get("/documents/{doc_id}/chunks", response_model=DocumentChunksResponse)
    def get_document_chunks(
        doc_id: str,
        principal: AuthPrincipal = Depends(get_current_principal),
    ) -> DocumentChunksResponse:
        try:
            return app.state.container.rag.get_document_chunks(
                doc_id, owner_id=principal.principal_id
            )
        except DocumentNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except DocumentAccessDeniedError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc

    @api_router.delete("/documents/{doc_id}", response_model=DocumentDeleteResponse)
    def delete_document(
        doc_id: str,
        principal: AuthPrincipal = Depends(get_current_principal),
    ) -> DocumentDeleteResponse:
        try:
            return app.state.container.rag.delete_document(
                doc_id, owner_id=principal.principal_id
            )
        except DocumentNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except DocumentAccessDeniedError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc

    @api_router.post("/documents/search", response_model=SearchResponse)
    @api_router.post("/rag/search", response_model=SearchResponse)
    def search_documents(
        payload: SearchRequest,
        principal: AuthPrincipal = Depends(get_current_principal),
    ) -> SearchResponse:
        return app.state.container.rag.search(
            query=payload.query,
            top_k=payload.top_k,
            industry=payload.industry,
            owner_id=principal.principal_id,
        )

    @api_router.post("/rag/query", response_model=RagQueryResponse)
    def rag_query(
        payload: RagQueryRequest,
        principal: AuthPrincipal = Depends(get_current_principal),
    ) -> RagQueryResponse:
        return app.state.container.rag.query(
            query=payload.query,
            top_k=payload.top_k,
            industry=payload.industry,
            owner_id=principal.principal_id,
        )

    # --- Customer Support Agent & Multi-turn Sessions (Principal-Isolated) ---

    @api_router.post("/chat", response_model=ChatResponse)
    def chat(
        payload: ChatRequest,
        principal: AuthPrincipal = Depends(get_current_principal),
    ) -> ChatResponse:
        app.state.chat_rate_limiter.check(principal.principal_id)
        try:
            return app.state.container.agent.handle_chat(
                payload, owner_id=principal.principal_id
            )
        except SessionAccessDeniedError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc

    @api_router.post("/chat/stream")
    async def chat_stream(
        payload: ChatRequest,
        principal: AuthPrincipal = Depends(get_current_principal),
    ) -> StreamingResponse:
        app.state.chat_rate_limiter.check(principal.principal_id)
        try:
            app.state.container.sessions.verify_session_access(
                payload.session_id, owner_id=principal.principal_id
            )
        except SessionAccessDeniedError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc

        return StreamingResponse(
            app.state.container.agent.stream_chat(
                payload, owner_id=principal.principal_id
            ),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )

    @api_router.get("/sessions", response_model=SessionListResponse)
    def list_sessions(
        principal: AuthPrincipal = Depends(get_current_principal),
    ) -> SessionListResponse:
        return app.state.container.sessions.list_sessions(
            owner_id=principal.principal_id
        )

    @api_router.post("/sessions", response_model=SessionSummary)
    def create_session(
        payload: SessionCreateRequest | None = None,
        principal: AuthPrincipal = Depends(get_current_principal),
    ) -> SessionSummary:
        title = payload.title if payload else None
        try:
            return app.state.container.sessions.create_session(
                owner_id=principal.principal_id, title=title
            )
        except SessionAccessDeniedError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc

    @api_router.get("/sessions/{session_id}", response_model=SessionDetailResponse)
    def get_session(
        session_id: str,
        principal: AuthPrincipal = Depends(get_current_principal),
    ) -> SessionDetailResponse:
        try:
            detail = app.state.container.sessions.get_session_detail(
                session_id, owner_id=principal.principal_id
            )
        except SessionAccessDeniedError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        if detail is None:
            raise HTTPException(status_code=404, detail=f"Session '{session_id}' not found.")
        return detail

    @api_router.post("/sessions/{session_id}/feedback", response_model=SessionFeedbackRecord)
    def submit_session_feedback(
        session_id: str,
        payload: SessionFeedbackRequest,
        principal: AuthPrincipal = Depends(get_current_principal),
    ) -> SessionFeedbackRecord:
        try:
            return app.state.container.sessions.submit_feedback(
                session_id=session_id,
                owner_id=principal.principal_id,
                rating=payload.rating,
                comment=payload.comment,
                message_id=payload.message_id,
            )
        except SessionNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except SessionAccessDeniedError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc

    @api_router.get("/sessions/{session_id}/logs", response_model=RequestLogListResponse)
    def get_session_logs(
        session_id: str,
        limit: int = Query(default=50, ge=1, le=200),
        principal: AuthPrincipal = Depends(get_current_principal),
    ) -> RequestLogListResponse:
        try:
            return app.state.container.sessions.get_logs(
                owner_id=principal.principal_id, session_id=session_id, limit=limit
            )
        except SessionAccessDeniedError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except SessionNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @api_router.get("/logs", response_model=RequestLogListResponse)
    def get_recent_logs(
        session_id: str | None = Query(default=None),
        limit: int = Query(default=100, ge=1, le=500),
        principal: AuthPrincipal = Depends(get_current_principal),
    ) -> RequestLogListResponse:
        try:
            return app.state.container.sessions.get_logs(
                owner_id=principal.principal_id, session_id=session_id, limit=limit
            )
        except SessionAccessDeniedError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except SessionNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    # --- Human-in-the-Loop Support Inbox Endpoints (Principal-Isolated) ---

    @api_router.get("/handoffs", response_model=HandoffListResponse)
    def list_handoffs(
        status: str | None = Query(default=None),
        principal: AuthPrincipal = Depends(get_current_principal),
    ) -> HandoffListResponse:
        return app.state.container.sessions.list_handoffs(
            owner_id=principal.principal_id, status=status
        )

    @api_router.post("/handoffs/{ticket_id}/approve", response_model=HandoffActionResponse)
    def approve_handoff(
        ticket_id: str,
        payload: HandoffApproveRequest,
        principal: AuthPrincipal = Depends(get_current_principal),
    ) -> HandoffActionResponse:
        try:
            return app.state.container.sessions.approve_handoff_ticket(
                ticket_id=ticket_id,
                reply_text=payload.reply_text,
                owner_id=principal.principal_id,
            )
        except HandoffNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except HandoffAlreadyProcessedError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except SessionAccessDeniedError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @api_router.post("/handoffs/{ticket_id}/resolve", response_model=HandoffActionResponse)
    def resolve_handoff(
        ticket_id: str,
        principal: AuthPrincipal = Depends(get_current_principal),
    ) -> HandoffActionResponse:
        try:
            return app.state.container.sessions.resolve_handoff_ticket(
                ticket_id=ticket_id,
                owner_id=principal.principal_id,
            )
        except HandoffNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except SessionAccessDeniedError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc

    @api_router.post(
        "/handoffs/{ticket_id}/webhook", response_model=HandoffWebhookResponse
    )
    def trigger_handoff_webhook(
        ticket_id: str,
        payload: HandoffWebhookRequest | None = None,
        principal: AuthPrincipal = Depends(get_current_principal),
    ) -> HandoffWebhookResponse:
        try:
            ticket = app.state.container.sessions.get_handoff_ticket_for_owner(
                ticket_id=ticket_id,
                owner_id=principal.principal_id,
            )
        except HandoffNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except SessionAccessDeniedError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc

        req = payload or HandoffWebhookRequest()
        try:
            return dispatch_handoff_webhook(
                ticket,
                target_url=req.target_url,
                target_type=req.target_type,
                http_transport=app.state.container.webhook_http_transport,
                dns_resolver=app.state.container.webhook_dns_resolver,
            )
        except WebhookValidationError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except WebhookDeliveryError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    # --- RAG Evaluation, Prompt Versioning & Cost Observatory Endpoints ---

    @api_router.get("/eval/report", response_model=EvalReportResponse)
    def get_eval_report() -> EvalReportResponse:
        report_path = app.state.container.settings.resolved_eval_report_path()
        if not report_path.exists():
            raise HTTPException(
                status_code=404,
                detail="Evaluation report not generated yet. Run `backend\\.venv\\Scripts\\python eval/run_rag_eval.py`.",
            )
        data = json.loads(report_path.read_text(encoding="utf-8"))
        return EvalReportResponse(**data)

    @api_router.get("/eval/compare", response_model=EvalCompareResponse)
    def compare_eval_prompts() -> EvalCompareResponse:
        return build_compare_response()

    @api_router.post("/eval/simulate", response_model=EvalSimulateResponse)
    def simulate_eval_prompt(payload: EvalSimulateRequest) -> EvalSimulateResponse:
        return run_simulation(payload.prompt_version)

    app.include_router(api_router)
    return app


app = create_app()
