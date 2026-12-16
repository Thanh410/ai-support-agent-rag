from __future__ import annotations

import json
import logging
import re
import time
import uuid
from typing import Any

from app.config import Settings
from app.db import Database
from app.schemas.chat import ChatRequest, ChatResponse, HandoffTicket
from app.schemas.documents import Citation
from app.schemas.sessions import MessageRecord
from app.schemas.tools import (
    EscalateToHumanArgs,
    LookupOrderArgs,
    SearchKnowledgeBaseArgs,
    ToolCallRecord,
)
from app.services.llm import LLMService
from app.services.rag import RAGService
from app.services.sessions import SessionService
from app.services.tools import ToolExecutor

logger = logging.getLogger("support_agent.requests")

ORDER_ID_PATTERN = re.compile(r"\bORD-[A-Z0-9]+\b", re.IGNORECASE)

EXPLICIT_HUMAN_PATTERNS = [
    r"\b(human|real person|live agent|support agent|representative|supervisor|manager)\b",
    r"\b(speak|talk|connect|transfer|escalate)\b.{0,25}\b(human|agent|person|specialist|someone|manager)\b",
    r"\bnhân viên\b|\bngười thật\b|\bgặp tư vấn\b",
]

SENSITIVE_ESCALATION_PATTERNS = [
    r"\b(fraud|fraudulent|stolen card|unauthorized charge|chargeback|scam|lawsuit|legal action|attorney|lawyer|sue)\b",
    r"\b(billing dispute|dispute this charge|report to bank|formal complaint|unacceptable service)\b",
]

ORDER_FOLLOWUP_PATTERNS = [
    r"\b(my order|that order|this order|the order|the package|the shipment|my package)\b",
    r"\b(when will it arrive|where is it|tracking number|tracking|carrier|eta|delivery date|estimated delivery)\b",
    r"\b(what items|what did i order|what is in it|how much was it|total amount|order status|status of it)\b",
    r"\b(is it delayed|why is it delayed|can i cancel it|change the address|change shipping address)\b",
]

POLICY_HINT_PATTERNS = [
    r"\b(return|refund|warranty|care\+|shipping|express|overnight|international|customs|fee|restocking|payment|invoice|password|2fa|privacy|gdpr|ccpa|policy|cancel|exchange|lost package|address)\b"
]


class SupportAgentService:
    """Multi-turn Customer Support Agent coordinating RAG, order tools, sessions, and handoff."""

    def __init__(
        self,
        db: Database,
        rag: RAGService,
        sessions: SessionService,
        tools: ToolExecutor,
        llm: LLMService,
        settings: Settings,
    ) -> None:
        self.db = db
        self.rag = rag
        self.sessions = sessions
        self.tools = tools
        self.llm = llm
        self.settings = settings

    @staticmethod
    def _matches_any(text: str, patterns: list[str]) -> bool:
        lowered = text.lower()
        return any(re.search(pat, lowered) for pat in patterns)

    @staticmethod
    def _build_handoff_summary(
        history: list[MessageRecord],
        current_message: str,
        active_order_id: str | None,
        extra_context: str = "",
    ) -> str:
        recent_user_turns = [
            m.content.strip() for m in history if m.role == "user"
        ][-3:]
        recent_user_turns.append(current_message.strip())
        turns_preview = " | ".join(
            t[:140] + ("..." if len(t) > 140 else "") for t in recent_user_turns
        )
        parts = [f"Recent customer messages: {turns_preview}."]
        if active_order_id:
            parts.append(f"Referenced order: {active_order_id}.")
        if extra_context:
            parts.append(extra_context)
        return " ".join(parts)

    @staticmethod
    def _format_order_details(order: dict[str, Any], message: str) -> str:
        items_str = ", ".join(
            f"{it['qty']}x {it['name']} (${it['unit_price']:.2f})"
            for it in order["items"]
        )
        lowered = message.lower()

        lines = [
            f"Here are the latest details for order **{order['order_id']}** ({order['customer_name']}):",
            f"- **Status:** `{order['status']}`",
            f"- **Items:** {items_str} (Total: ${order['total_amount']:.2f} {order['currency']})",
        ]
        if order.get("carrier"):
            tracking = order.get("tracking_number") or "Pending carrier pickup"
            lines.append(f"- **Carrier & Tracking:** {order['carrier']} (`{tracking}`)")
        if order.get("estimated_delivery"):
            label = "Delivered on" if order["status"] == "delivered" else "Estimated delivery"
            lines.append(f"- **{label}:** {order['estimated_delivery']}")
        if order.get("notes"):
            lines.append(f"- **Latest update:** {order['notes']}")

        # Targeted contextual note based on follow-up question
        if "cancel" in lowered:
            if order["status"] == "processing":
                lines.append(
                    "\nBecause this order is still in `processing` status, it is eligible for free cancellation before shipment."
                )
            elif order["status"] == "cancelled":
                lines.append("\nThis order is already cancelled and the refund has been initiated.")
            else:
                lines.append(
                    f"\nBecause this order is currently `{order['status']}`, it can no longer be cancelled directly and must follow our standard return process after delivery."
                )
        elif "address" in lowered:
            if order["status"] == "processing":
                lines.append(
                    "\nBecause this order is still in `processing` status, the shipping address can still be updated before carrier pickup."
                )
            else:
                lines.append(
                    f"\nBecause this order is already `{order['status']}`, address rerouting is subject to carrier availability and a $15 carrier intercept fee."
                )

        return "\n".join(lines)

    def handle_chat(self, request: ChatRequest, *, owner_id: str) -> ChatResponse:
        started = time.perf_counter()
        request_id = f"req_{uuid.uuid4().hex[:12]}"
        user_text = request.message.strip()

        session = self.sessions.get_or_create_session(
            owner_id=owner_id,
            session_id=request.session_id,
            first_message=user_text,
        )
        self.sessions.update_session_state(
            session.session_id, title_if_default=user_text
        )
        detail = self.sessions.get_session_detail(
            session.session_id, owner_id=owner_id
        )
        history = detail.messages if detail else []
        active_order_id = session.active_order_id

        # Persist incoming user message
        self.sessions.append_message(
            session_id=session.session_id,
            role="user",
            content=user_text,
            request_id=request_id,
        )

        tool_calls: list[ToolCallRecord] = []
        citations: list[Citation] = []
        insufficient_evidence = False
        handoff_ticket: HandoffTicket | None = None
        reply = ""
        log_status = "ok"
        log_error_code: str | None = None
        log_public_message: str | None = None

        explicit_order_match = ORDER_ID_PATTERN.search(user_text)
        explicit_order_id = explicit_order_match.group(0).upper() if explicit_order_match else None
        is_sensitive = self._matches_any(user_text, SENSITIVE_ESCALATION_PATTERNS)
        is_explicit_human = self._matches_any(user_text, EXPLICIT_HUMAN_PATTERNS)
        is_order_followup = (
            active_order_id is not None
            and self._matches_any(user_text, ORDER_FOLLOWUP_PATTERNS)
        )
        has_policy_question = self._matches_any(user_text, POLICY_HINT_PATTERNS)

        # 1. Explicit human handoff or sensitive dispute/fraud escalation
        if is_sensitive or is_explicit_human:
            target_order = explicit_order_id or active_order_id
            if explicit_order_id:
                self.sessions.update_session_state(
                    session.session_id, active_order_id=explicit_order_id
                )
            reason = (
                "Sensitive billing dispute, fraud, or legal escalation"
                if is_sensitive
                else "Customer explicitly requested a human support agent"
            )
            priority = "urgent" if is_sensitive else "high"
            summary = self._build_handoff_summary(
                history=history,
                current_message=user_text,
                active_order_id=target_order,
                extra_context="Escalated immediately per support handoff policy.",
            )
            handoff_ticket, esc_record = self.tools.escalate_to_human(
                session.session_id,
                EscalateToHumanArgs(reason=reason, summary=summary, priority=priority),
            )
            tool_calls.append(esc_record)
            reply = (
                f"I have escalated your conversation to a human support specialist "
                f"(Ticket **{handoff_ticket.ticket_id}**, priority: `{handoff_ticket.priority}`).\n\n"
                f"**Reason:** {handoff_ticket.reason}\n"
                f"**Summary shared with specialist:** {handoff_ticket.summary}\n\n"
                "A team member will follow up with you shortly."
            )
            log_status = "handed_off"

        # 2. Order lookup (explicit ID or multi-turn follow-up referencing session's active_order_id)
        elif explicit_order_id or is_order_followup:
            target_order_id = explicit_order_id or active_order_id or ""
            order, order_record = self.tools.lookup_order(
                LookupOrderArgs(order_id=target_order_id)
            )
            tool_calls.append(order_record)

            if order_record.status == "success" and order is not None:
                self.sessions.update_session_state(
                    session.session_id, active_order_id=order["order_id"]
                )
                active_order_id = order["order_id"]
                reply = self._format_order_details(order, user_text)

                # If user also asks a policy question (e.g., return/warranty/cancel/address policy), enrich with cited RAG
                if has_policy_question:
                    rag_res, rag_record = self.tools.search_knowledge_base(
                        SearchKnowledgeBaseArgs(
                            query=user_text, top_k=self.settings.rag_top_k
                        )
                    )
                    tool_calls.append(rag_record)
                    if not rag_res.insufficient_evidence:
                        citations = rag_res.citations
                        reply += f"\n\n**Relevant Policy:**\n{rag_res.answer}"

            elif order_record.status == "not_found":
                reply = (
                    f"I checked our order system for **{target_order_id}**, but no matching order was found "
                    f"(`ORDER_NOT_FOUND`). Please verify your order number (for example `ORD-1001`) "
                    "or let me know if you would like me to connect you with a human support agent."
                )
                log_status = "order_not_found"

            else:
                # Unrecoverable tool timeout or upstream error -> safe fallback + automatic human handoff
                err_code = order_record.error_code or "TOOL_ERROR"
                public_msg = (
                    order_record.public_message
                    or "Order service encountered a temporary issue. A support specialist will assist you."
                )
                log_error_code = err_code
                log_public_message = public_msg
                log_status = "tool_timeout_handoff" if err_code == "TOOL_TIMEOUT" else "tool_error_handoff"
                reason = (
                    f"Automatic escalation due to order service timeout ({err_code}) for {target_order_id}"
                    if err_code == "TOOL_TIMEOUT"
                    else f"Automatic escalation due to order service error ({err_code}) for {target_order_id}"
                )
                summary = self._build_handoff_summary(
                    history=history,
                    current_message=user_text,
                    active_order_id=target_order_id,
                    extra_context=f"lookup_order failed with {err_code}: {public_msg}",
                )
                handoff_ticket, esc_record = self.tools.escalate_to_human(
                    session.session_id,
                    EscalateToHumanArgs(reason=reason, summary=summary, priority="high"),
                )
                tool_calls.append(esc_record)
                reply = (
                    f"I attempted to look up order **{target_order_id}**, but our order service "
                    f"encountered a temporary issue (`{err_code}`). Rather than guessing your order status, "
                    f"I have created priority handoff ticket **{handoff_ticket.ticket_id}** so a human "
                    "specialist can verify your order right away."
                )

        # 3. Knowledge base / RAG self-service Q&A
        else:
            rag_res, rag_record = self.tools.search_knowledge_base(
                SearchKnowledgeBaseArgs(query=user_text, top_k=self.settings.rag_top_k)
            )
            tool_calls.append(rag_record)
            insufficient_evidence = rag_res.insufficient_evidence
            citations = rag_res.citations
            reply = rag_res.answer
            if rag_record.status == "error":
                log_status = "tool_error"
                log_error_code = rag_record.error_code
                log_public_message = rag_record.public_message
            elif insufficient_evidence:
                log_status = "insufficient_evidence"

        latency_ms = round((time.perf_counter() - started) * 1000, 2)

        # Persist assistant turn (client-safe fields only; internal_error is excluded from serialization)
        self.sessions.append_message(
            session_id=session.session_id,
            role="assistant",
            content=reply,
            citations=citations,
            tool_calls=tool_calls,
            insufficient_evidence=insufficient_evidence,
            handoff=handoff_ticket,
            request_id=request_id,
        )

        # Persist structured request log in SQLite (client-safe fields only)
        self.sessions.record_request_log(
            owner_id=owner_id,
            request_id=request_id,
            session_id=session.session_id,
            endpoint="/api/chat",
            input_message=user_text,
            tool_calls=tool_calls,
            handoff_triggered=handoff_ticket is not None,
            handoff_ticket_id=handoff_ticket.ticket_id if handoff_ticket else None,
            insufficient_evidence=insufficient_evidence,
            status=log_status,
            error_code=log_error_code,
            public_message=log_public_message,
            latency_ms=latency_ms,
        )

        # Emit structured JSON log to server stdout (includes server-only internal_errors)
        internal_errors = [
            {
                "tool_name": t.tool_name,
                "error_code": t.error_code,
                "internal_error": t.internal_error,
            }
            for t in tool_calls
            if t.internal_error
        ]
        logger.info(
            json.dumps(
                {
                    "event": "chat_request_completed",
                    "request_id": request_id,
                    "session_id": session.session_id,
                    "owner_id": owner_id,
                    "status": log_status,
                    "latency_ms": latency_ms,
                    "insufficient_evidence": insufficient_evidence,
                    "handoff_ticket_id": handoff_ticket.ticket_id if handoff_ticket else None,
                    "tool_calls": [t.model_dump() for t in tool_calls],
                    "error_code": log_error_code,
                    "public_message": log_public_message,
                    "internal_errors": internal_errors,
                }
            )
        )

        return ChatResponse(
            request_id=request_id,
            session_id=session.session_id,
            reply=reply,
            citations=citations,
            insufficient_evidence=insufficient_evidence,
            tool_calls=tool_calls,
            handoff=handoff_ticket,
            latency_ms=latency_ms,
        )
