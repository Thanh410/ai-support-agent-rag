from __future__ import annotations

import json
import logging
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any

from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware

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
from app.services.rag import DocumentValidationError, RAGService
from app.services.sessions import SessionService
from app.services.tools import OrderLookupHook, ToolExecutor

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)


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
        version="1.0.0",
        lifespan=lifespan,
    )
    app.state.container = container

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins_list(),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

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
        }

    @app.get("/api/tools")
    def list_tools() -> dict[str, Any]:
        return {"tools": app.state.container.tools.get_tool_schemas()}

    @app.get("/api/orders")
    def list_orders() -> dict[str, Any]:
        return {"orders": app.state.container.db.list_orders()}

    # --- RAG Knowledge Base Endpoints ---

    @app.post("/api/documents/upload", response_model=DocumentUploadResponse)
    async def upload_document(file: UploadFile = File(...)) -> DocumentUploadResponse:
        raw_bytes = await file.read()
        try:
            doc = app.state.container.rag.ingest_file(
                filename=file.filename or "",
                raw_bytes=raw_bytes,
                content_type=file.content_type or "application/octet-stream",
            )
        except DocumentValidationError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        return DocumentUploadResponse(
            document=doc,
            message=f"Indexed '{doc.filename}' into {doc.chunk_count} searchable chunks.",
        )

    @app.get("/api/documents", response_model=DocumentListResponse)
    def list_documents() -> DocumentListResponse:
        return app.state.container.rag.list_documents()

    @app.post("/api/documents/search", response_model=SearchResponse)
    @app.post("/api/rag/search", response_model=SearchResponse)
    def search_documents(payload: SearchRequest) -> SearchResponse:
        return app.state.container.rag.search(
            query=payload.query, top_k=payload.top_k
        )

    @app.post("/api/rag/query", response_model=RagQueryResponse)
    def rag_query(payload: RagQueryRequest) -> RagQueryResponse:
        return app.state.container.rag.query(
            query=payload.query, top_k=payload.top_k
        )

    # --- Customer Support Agent & Multi-turn Sessions ---

    @app.post("/api/chat", response_model=ChatResponse)
    def chat(payload: ChatRequest) -> ChatResponse:
        return app.state.container.agent.handle_chat(payload)

    @app.get("/api/sessions", response_model=SessionListResponse)
    def list_sessions() -> SessionListResponse:
        return app.state.container.sessions.list_sessions()

    @app.post("/api/sessions", response_model=SessionSummary)
    def create_session(payload: SessionCreateRequest | None = None) -> SessionSummary:
        title = payload.title if payload else None
        return app.state.container.sessions.create_session(title=title)

    @app.get("/api/sessions/{session_id}", response_model=SessionDetailResponse)
    def get_session(session_id: str) -> SessionDetailResponse:
        detail = app.state.container.sessions.get_session_detail(session_id)
        if detail is None:
            raise HTTPException(status_code=404, detail=f"Session '{session_id}' not found.")
        return detail

    @app.get("/api/sessions/{session_id}/logs", response_model=RequestLogListResponse)
    def get_session_logs(
        session_id: str, limit: int = Query(default=50, ge=1, le=200)
    ) -> RequestLogListResponse:
        return app.state.container.sessions.get_logs(session_id=session_id, limit=limit)

    @app.get("/api/logs", response_model=RequestLogListResponse)
    def get_recent_logs(
        session_id: str | None = Query(default=None),
        limit: int = Query(default=100, ge=1, le=500),
    ) -> RequestLogListResponse:
        return app.state.container.sessions.get_logs(session_id=session_id, limit=limit)

    # --- RAG Evaluation Report Endpoint ---

    @app.get("/api/eval/report", response_model=EvalReportResponse)
    def get_eval_report() -> EvalReportResponse:
        report_path = app.state.container.settings.resolved_eval_report_path()
        if not report_path.exists():
            raise HTTPException(
                status_code=404,
                detail="Evaluation report not generated yet. Run `python eval/run_rag_eval.py`.",
            )
        data = json.loads(report_path.read_text(encoding="utf-8"))
        return EvalReportResponse(**data)

    return app


app = create_app()
