from __future__ import annotations

import concurrent.futures
import json
import logging
import time
from typing import Any, Callable, Sequence

from app.db import Database
from app.schemas.chat import HandoffTicket
from app.schemas.documents import Citation, RagQueryResponse
from app.schemas.tools import (
    EscalateToHumanArgs,
    LookupOrderArgs,
    SearchKnowledgeBaseArgs,
    ToolCallRecord,
)
from app.services.llm import LLMProviderError
from app.services.rag import RAGService
from app.services.sessions import SessionService

logger = logging.getLogger("support_agent.tools")


class ToolTimeoutError(Exception):
    """Raised when a tool exceeds its execution timeout."""


class ToolExecutionError(Exception):
    """Raised when an upstream tool encounters an unrecoverable error."""


OrderLookupHook = Callable[[str], dict[str, Any] | None]


class ToolExecutor:
    """Pydantic-validated tool calling registry and safe executor with timeout/error isolation."""

    def __init__(
        self,
        db: Database,
        rag: RAGService,
        sessions: SessionService,
        timeout_seconds: float = 3.0,
        order_lookup_override: OrderLookupHook | None = None,
    ) -> None:
        self.db = db
        self.rag = rag
        self.sessions = sessions
        self.timeout_seconds = timeout_seconds
        self.order_lookup_override = order_lookup_override

    @staticmethod
    def get_tool_schemas() -> list[dict[str, Any]]:
        return [
            {
                "name": "lookup_order",
                "description": "Look up customer order status, items, carrier, tracking number, and delivery ETA by order ID.",
                "parameters": LookupOrderArgs.model_json_schema(),
            },
            {
                "name": "search_knowledge_base",
                "description": "Semantic search over indexed support policies and FAQs returning grounded answer and citations.",
                "parameters": SearchKnowledgeBaseArgs.model_json_schema(),
            },
            {
                "name": "escalate_to_human",
                "description": "Create a human support handoff ticket with reason and conversation summary.",
                "parameters": EscalateToHumanArgs.model_json_schema(),
            },
        ]

    def _raw_order_lookup(self, order_id: str) -> dict[str, Any] | None:
        normalized = order_id.strip().upper()
        # Deterministic fault-injection order IDs for end-to-end demo & automated verification
        if normalized in {"ORD-TIMEOUT", "ORD-9998"}:
            raise ToolTimeoutError(
                f"Order service did not respond within {self.timeout_seconds:.1f}s for {normalized}."
            )
        if normalized in {"ORD-ERROR", "ORD-9999"}:
            raise ToolExecutionError(
                f"Order service returned upstream 503 Unavailable for {normalized}."
            )

        if self.order_lookup_override is not None:
            return self.order_lookup_override(normalized)

        return self.db.get_business_record(normalized)

    def lookup_order(
        self, args: LookupOrderArgs
    ) -> tuple[dict[str, Any] | None, ToolCallRecord]:
        validated = LookupOrderArgs.model_validate(args.model_dump())
        order_id = validated.order_id.strip().upper()
        started = time.perf_counter()

        executor = concurrent.futures.ThreadPoolExecutor(max_workers=1)
        future = executor.submit(self._raw_order_lookup, order_id)
        try:
            order = future.result(timeout=self.timeout_seconds)
        except (concurrent.futures.TimeoutError, TimeoutError, ToolTimeoutError) as exc:
            elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
            executor.shutdown(wait=False, cancel_futures=True)
            internal_msg = (
                f"{type(exc).__name__}: {exc}"
                if str(exc)
                else f"lookup_order timed out after {self.timeout_seconds:.1f}s"
            )
            logger.warning(
                json.dumps(
                    {
                        "event": "tool_execution_timeout",
                        "tool_name": "lookup_order",
                        "order_id": order_id,
                        "error_code": "TOOL_TIMEOUT",
                        "latency_ms": elapsed_ms,
                        "internal_error": internal_msg,
                    }
                )
            )
            return None, ToolCallRecord(
                tool_name="lookup_order",
                arguments={"order_id": order_id},
                status="timeout",
                latency_ms=elapsed_ms,
                result_summary="Order lookup timed out",
                error_code="TOOL_TIMEOUT",
                public_message="Order lookup timed out. A support specialist will assist you.",
                internal_error=internal_msg,
            )
        except Exception as exc:
            elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
            executor.shutdown(wait=False)
            internal_msg = f"{type(exc).__name__}: {exc}"
            logger.error(
                json.dumps(
                    {
                        "event": "tool_execution_error",
                        "tool_name": "lookup_order",
                        "order_id": order_id,
                        "error_code": "TOOL_ERROR",
                        "latency_ms": elapsed_ms,
                        "internal_error": internal_msg,
                    }
                )
            )
            return None, ToolCallRecord(
                tool_name="lookup_order",
                arguments={"order_id": order_id},
                status="error",
                latency_ms=elapsed_ms,
                result_summary="Order lookup failed with upstream error",
                error_code="TOOL_ERROR",
                public_message="Order service is temporarily unavailable. A support specialist will assist you.",
                internal_error=internal_msg,
            )
        else:
            elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
            executor.shutdown(wait=False)

        if order is None:
            return None, ToolCallRecord(
                tool_name="lookup_order",
                arguments={"order_id": order_id},
                status="not_found",
                latency_ms=elapsed_ms,
                result_summary=f"Record {order_id} was not found",
                error_code="ORDER_NOT_FOUND",
                public_message=f"No record matches ID '{order_id}'.",
            )

        record_type = order.get("record_type", "order")
        if record_type == "appointment":
            summary = (
                f"Found appointment {order['appointment_id']} "
                f"({order['status']}, {order['doctor_name']})"
            )
        elif record_type == "invoice":
            summary = (
                f"Found invoice {order['invoice_id']} "
                f"({order['status']}, ${order['amount']:.2f})"
            )
        else:
            summary = (
                f"Found {order['order_id']} "
                f"({order['status']}, ${order['total_amount']:.2f})"
            )

        return order, ToolCallRecord(
            tool_name="lookup_order",
            arguments={"order_id": order_id},
            status="success",
            latency_ms=elapsed_ms,
            result_summary=summary,
        )

    def search_knowledge_base(
        self,
        args: SearchKnowledgeBaseArgs,
        *,
        owner_id: str | None = None,
        raise_llm_errors: bool = False,
        retrieval_query: str | None = None,
        conversation_history: Sequence[dict[str, str]] | None = None,
        active_record_context: str | None = None,
    ) -> tuple[RagQueryResponse, ToolCallRecord]:
        validated = SearchKnowledgeBaseArgs.model_validate(args.model_dump())
        started = time.perf_counter()
        try:
            rag_res = self.rag.query(
                query=validated.query,
                top_k=validated.top_k,
                industry=validated.industry,
                owner_id=owner_id,
                retrieval_query=retrieval_query,
                conversation_history=conversation_history,
                active_record_context=active_record_context,
            )
            elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
            summary = (
                f"Insufficient evidence (top_score={rag_res.top_score:.3f} < {rag_res.threshold})"
                if rag_res.insufficient_evidence
                else f"Retrieved {len(rag_res.citations)} citations (top_score={rag_res.top_score:.3f})"
            )
            if rag_res.fallback_from and rag_res.provider_used:
                summary += f" [fallback: {rag_res.fallback_from} -> {rag_res.provider_used}]"
            call_args: dict[str, Any] = {
                "query": validated.query,
                "top_k": validated.top_k,
            }
            if validated.industry:
                call_args["industry"] = validated.industry
            return rag_res, ToolCallRecord(
                tool_name="search_knowledge_base",
                arguments=call_args,
                status="success",
                latency_ms=elapsed_ms,
                result_summary=summary,
            )
        except LLMProviderError:
            if raise_llm_errors:
                raise
            elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
            empty_res = RagQueryResponse(
                query=validated.query,
                answer="Knowledge base search is temporarily unavailable.",
                insufficient_evidence=True,
                citations=[],
                top_score=0.0,
                threshold=self.rag.settings.rag_similarity_threshold,
            )
            return empty_res, ToolCallRecord(
                tool_name="search_knowledge_base",
                arguments={"query": validated.query, "top_k": validated.top_k},
                status="error",
                latency_ms=elapsed_ms,
                result_summary="Knowledge base search failed",
                error_code="TOOL_ERROR",
                public_message="Knowledge base search is temporarily unavailable. Please try again shortly.",
            )
        except Exception as exc:
            elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
            internal_msg = f"{type(exc).__name__}: {exc}"
            logger.error(
                json.dumps(
                    {
                        "event": "tool_execution_error",
                        "tool_name": "search_knowledge_base",
                        "error_code": "TOOL_ERROR",
                        "latency_ms": elapsed_ms,
                        "internal_error": internal_msg,
                    }
                )
            )
            empty_res = RagQueryResponse(
                query=validated.query,
                answer="Knowledge base search is temporarily unavailable.",
                insufficient_evidence=True,
                citations=[],
                top_score=0.0,
                threshold=self.rag.settings.rag_similarity_threshold,
            )
            return empty_res, ToolCallRecord(
                tool_name="search_knowledge_base",
                arguments={"query": validated.query, "top_k": validated.top_k},
                status="error",
                latency_ms=elapsed_ms,
                result_summary="Knowledge base search failed",
                error_code="TOOL_ERROR",
                public_message="Knowledge base search is temporarily unavailable. Please try again shortly.",
                internal_error=internal_msg,
            )

    def escalate_to_human(
        self, session_id: str, args: EscalateToHumanArgs
    ) -> tuple[HandoffTicket, ToolCallRecord]:
        validated = EscalateToHumanArgs.model_validate(args.model_dump())
        started = time.perf_counter()
        draft_cites = [Citation(**c) for c in validated.draft_citations]
        ticket = self.sessions.create_handoff_ticket(
            session_id=session_id,
            reason=validated.reason,
            summary=validated.summary,
            priority=validated.priority,
            ai_draft_reply=validated.ai_draft_reply,
            draft_citations=draft_cites,
            order_ref=validated.order_ref,
        )
        elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
        return ticket, ToolCallRecord(
            tool_name="escalate_to_human",
            arguments={
                "reason": validated.reason,
                "priority": validated.priority,
            },
            status="success",
            latency_ms=elapsed_ms,
            result_summary=f"Created handoff ticket {ticket.ticket_id} ({ticket.priority})",
        )
