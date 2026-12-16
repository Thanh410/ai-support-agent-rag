from __future__ import annotations

import hmac
import json
import logging
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any

from fastapi import (
    APIRouter,
    Depends,
    FastAPI,
    File,
    Header,
    HTTPException,
    Query,
    Request,
    Security,
    UploadFile,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.security import APIKeyHeader

from app.config import Settings, get_settings
from app.db import Database
from app.schemas.chat import ChatRequest, ChatResponse
from app.schemas.documents import (
    DocumentListResponse,
    DocumentUploadResponse,
    RagQueryRequest,
    RagQueryResponse,
    SearchRequest,
    SearchResponse,
)
from app.schemas.eval import EvalReportResponse
from app.schemas.logs import RequestLogListResponse
from app.schemas.sessions import (
    SessionCreateRequest,
    SessionDetailResponse,
    SessionListResponse,
    SessionSummary,
)
from app.services.agent import SupportAgentService
from app.services.llm import LLMService
from app.services.rag import (
    DocumentTooLargeError,
    DocumentValidationError,
    RAGService,
    read_upload_bounded,
)
from app.services.sessions import (
    SessionAccessDeniedError,
    SessionNotFoundError,
    SessionService,
)
from app.services.tools import OrderLookupHook, ToolExecutor

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)

api_key_header_scheme = APIKeyHeader(name="X-API-Key", auto_error=False)


def _is_valid_api_key(provided_key: str | None, expected_key: str) -> bool:
    if not provided_key or not expected_key:
        return False
    return hmac.compare_digest(provided_key.strip(), expected_key)


@dataclass
class ServiceContainer:
    settings: Settings
    db: Database
    llm: LLMService
    rag: RAGService
    sessions: SessionService
    tools: ToolExecutor
    agent: SupportAgentService


def build_services(
    settings: Settings | None = None,
    *,
    auto_seed: bool = True,
    order_lookup_override: OrderLookupHook | None = None,
) -> ServiceContainer:
    cfg = settings or get_settings()
    cfg.validate_security_settings()
    db = Database(cfg.resolved_db_path())
    llm = LLMService(cfg)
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
        rag.seed_sample_documents_if_empty()
    return ServiceContainer(
        settings=cfg,
        db=db,
        llm=llm,
        rag=rag,
        sessions=sessions,
        tools=tools,
        agent=agent,
    )


def create_app(
    settings: Settings | None = None,
    *,
    auto_seed: bool = True,
    order_lookup_override: OrderLookupHook | None = None,
) -> FastAPI:
    cfg = settings or get_settings()
    container = build_services(
        cfg, auto_seed=auto_seed, order_lookup_override=order_lookup_override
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

    @app.middleware("http")
    async def enforce_upload_size_limit(request: Request, call_next):
        if request.method == "POST" and request.url.path == "/api/documents/upload":
            expected_key = app.state.container.settings.app_api_key
            if not _is_valid_api_key(request.headers.get("x-api-key"), expected_key):
                return JSONResponse(
                    status_code=401,
                    content={"detail": "Invalid or missing X-API-Key header."},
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

    def verify_api_key(
        api_key: str | None = Security(api_key_header_scheme),
    ) -> None:
        expected_key = app.state.container.settings.app_api_key
        if not _is_valid_api_key(api_key, expected_key):
            raise HTTPException(
                status_code=401,
                detail="Invalid or missing X-API-Key header.",
            )

    def get_client_id(
        x_client_id: str | None = Header(default=None, alias="X-Client-Id"),
    ) -> str:
        cleaned = (x_client_id or "").strip()
        if not cleaned or len(cleaned) > 128:
            raise HTTPException(
                status_code=400,
                detail="Missing or invalid X-Client-Id header.",
            )
        return cleaned

    @app.get("/health")
    def health_check() -> dict[str, Any]:
        stats = app.state.container.db.health_stats()
        return {
            "status": "ok",
            "database": stats["database"],
            "document_count": stats["document_count"],
            "chunk_count": stats["chunk_count"],
            "order_count": stats["order_count"],
            "session_count": stats["session_count"],
            "llm_provider": app.state.container.settings.llm_provider,
            "demo_mode": app.state.container.settings.demo_mode,
        }

    api_router = APIRouter(prefix="/api", dependencies=[Depends(verify_api_key)])

    @api_router.get("/tools")
    def list_tools() -> dict[str, Any]:
        return {"tools": app.state.container.tools.get_tool_schemas()}

    @api_router.get("/orders")
    def list_orders() -> dict[str, Any]:
        return {"orders": app.state.container.db.list_orders()}

    # --- RAG Knowledge Base Endpoints ---

    @api_router.post("/documents/upload", response_model=DocumentUploadResponse)
    async def upload_document(
        request: Request, file: UploadFile = File(...)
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
    def list_documents() -> DocumentListResponse:
        return app.state.container.rag.list_documents()

    @api_router.post("/documents/search", response_model=SearchResponse)
    @api_router.post("/rag/search", response_model=SearchResponse)
    def search_documents(payload: SearchRequest) -> SearchResponse:
        return app.state.container.rag.search(
            query=payload.query, top_k=payload.top_k
        )

    @api_router.post("/rag/query", response_model=RagQueryResponse)
    def rag_query(payload: RagQueryRequest) -> RagQueryResponse:
        return app.state.container.rag.query(
            query=payload.query, top_k=payload.top_k
        )

    # --- Customer Support Agent & Multi-turn Sessions (Client-Isolated) ---

    @api_router.post("/chat", response_model=ChatResponse)
    def chat(
        payload: ChatRequest, client_id: str = Depends(get_client_id)
    ) -> ChatResponse:
        try:
            return app.state.container.agent.handle_chat(payload, owner_id=client_id)
        except SessionAccessDeniedError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc

    @api_router.get("/sessions", response_model=SessionListResponse)
    def list_sessions(
        client_id: str = Depends(get_client_id),
    ) -> SessionListResponse:
        return app.state.container.sessions.list_sessions(owner_id=client_id)

    @api_router.post("/sessions", response_model=SessionSummary)
    def create_session(
        payload: SessionCreateRequest | None = None,
        client_id: str = Depends(get_client_id),
    ) -> SessionSummary:
        title = payload.title if payload else None
        try:
            return app.state.container.sessions.create_session(
                owner_id=client_id, title=title
            )
        except SessionAccessDeniedError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc

    @api_router.get("/sessions/{session_id}", response_model=SessionDetailResponse)
    def get_session(
        session_id: str, client_id: str = Depends(get_client_id)
    ) -> SessionDetailResponse:
        try:
            detail = app.state.container.sessions.get_session_detail(
                session_id, owner_id=client_id
            )
        except SessionAccessDeniedError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        if detail is None:
            raise HTTPException(status_code=404, detail=f"Session '{session_id}' not found.")
        return detail

    @api_router.get("/sessions/{session_id}/logs", response_model=RequestLogListResponse)
    def get_session_logs(
        session_id: str,
        limit: int = Query(default=50, ge=1, le=200),
        client_id: str = Depends(get_client_id),
    ) -> RequestLogListResponse:
        try:
            return app.state.container.sessions.get_logs(
                owner_id=client_id, session_id=session_id, limit=limit
            )
        except SessionAccessDeniedError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except SessionNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @api_router.get("/logs", response_model=RequestLogListResponse)
    def get_recent_logs(
        session_id: str | None = Query(default=None),
        limit: int = Query(default=100, ge=1, le=500),
        client_id: str = Depends(get_client_id),
    ) -> RequestLogListResponse:
        try:
            return app.state.container.sessions.get_logs(
                owner_id=client_id, session_id=session_id, limit=limit
            )
        except SessionAccessDeniedError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except SessionNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    # --- RAG Evaluation Report Endpoint ---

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

    app.include_router(api_router)
    return app


app = create_app()
