from __future__ import annotations

import asyncio
import json
import logging
import re
import time
import uuid
from typing import Any, AsyncIterator

from app.config import Settings
from app.db import Database
from app.schemas.chat import ChatRequest, ChatResponse, HandoffTicket, XRayTrace
from app.schemas.documents import Citation
from app.schemas.sessions import MessageRecord
from app.schemas.tools import (
    EscalateToHumanArgs,
    LookupOrderArgs,
    SearchKnowledgeBaseArgs,
    ToolCallRecord,
)
from app.services.llm import LLMProviderError, LLMService, is_vietnamese_text
from app.services.rag import RAGService
from app.services.sessions import SessionService
from app.services.tools import ToolExecutor

logger = logging.getLogger("support_agent.requests")

ORDER_ID_PATTERN = re.compile(r"\b(?:ORD|APT|INV)-[A-Z0-9]+\b", re.IGNORECASE)

EXPLICIT_HUMAN_PATTERNS = [
    r"\b(human|real person|live agent|support agent|representative|supervisor|manager)\b",
    r"\b(speak|talk|connect|transfer|escalate)\b.{0,25}\b(human|agent|person|specialist|someone|manager|nurse|billing)\b",
    r"\b(nhân viên|người thật|gặp tư vấn|hỗ trợ viên|chuyên viên|gặp cskh|tổng đài|chuyển nhân viên|kết nối nhân viên|nhan vien|nguoi that)\b",
]

SENSITIVE_ESCALATION_PATTERNS = [
    r"\b(fraud|fraudulent|stolen card|unauthorized charge|chargeback|scam|lawsuit|legal action|attorney|lawyer|sue)\b",
    r"\b(billing dispute|dispute this charge|report to bank|formal complaint|unacceptable service)\b",
    r"\b(khiếu nại|lừa đảo|gian lận|giao dịch trái phép|tranh chấp thanh toán|bị trừ tiền oan|khieu nai|lua dao)\b",
]

ORDER_FOLLOWUP_PATTERNS = [
    r"\b(my order|that order|this order|the order|the package|the shipment|my package)\b",
    r"\b(my appointment|that appointment|this appointment|the appointment|my visit|my invoice|that invoice|this invoice|the invoice|my subscription)\b",
    r"\b(when will it arrive|where is it|tracking number|tracking|carrier|eta|delivery date|estimated delivery)\b",
    r"\b(what items|what did i order|what is in it|how much was it|total amount|order status|status of it)\b",
    r"\b(is it delayed|why is it delayed|can i cancel it|change the address|change shipping address|due date|copay|doctor|telehealth|seats)\b",
    r"\b(đơn hàng đó|đơn hàng này|đơn này|lịch khám này|hóa đơn này|khi nào giao|khi nào tới|mã vận đơn|hủy đơn|đổi địa chỉ)\b",
]

POLICY_HINT_PATTERNS = [
    r"\b(return|refund|warranty|care\+|shipping|express|overnight|international|customs|fee|restocking|payment|invoice|password|2fa|privacy|gdpr|ccpa|policy|cancel|exchange|lost package|address|insurance|copay|co-pay|telehealth|reschedule|no-show|hipaa|lab|sla|uptime|credit|prorat|soc 2|net-30|renewal|seat|grace period)\b",
    r"\b(đổi trả|hoàn tiền|bảo hành|vận chuyển|giao hàng|phí|thanh toán|mật khẩu|bảo mật|chính sách|hủy lịch|đổi lịch|hẹn khám|bảo hiểm|đồng chi trả|khám từ xa|xét nghiệm|hồ sơ|tín dụng|ân hạn|gia hạn|người dùng|hóa đơn|hoan tien|doi tra|doi lich|bao hanh)\b",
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
            parts.append(f"Referenced record: {active_order_id}.")
        if extra_context:
            parts.append(extra_context)
        return " ".join(parts)

    def _build_handoff_draft(
        self,
        *,
        user_text: str,
        history: list[MessageRecord],
        active_order_id: str | None,
        reason: str,
        industry: str | None = None,
        owner_id: str | None = None,
    ) -> tuple[str, list[Citation]]:
        """Generate a polite, concise AI draft reply with RAG policy citations for HITL review."""
        recent_context = " ".join(
            [m.content.strip() for m in history if m.role == "user"][-2:]
            + [user_text.strip()]
        )
        draft_citations: list[Citation] = []
        policy_snippet = ""
        try:
            search_res = self.rag.search(
                query=recent_context,
                top_k=2,
                industry=industry,
                owner_id=owner_id,
            )
            if not search_res.insufficient_evidence and search_res.results:
                min_score = max(search_res.threshold * 0.75, 0.14)
                matched = [
                    c for c in search_res.results if c.score >= min_score
                ] or [search_res.results[0]]
                draft_citations = [
                    Citation(
                        doc_id=c.doc_id,
                        filename=c.filename,
                        chunk_index=c.chunk_index,
                        char_start=c.char_start,
                        char_end=c.char_end,
                        score=c.score,
                        excerpt=c.excerpt,
                    )
                    for c in matched[:2]
                ]
                top = matched[0]
                policy_snippet = (
                    f"Per our policy ({top.excerpt}) "
                    f"[{top.filename} #{top.chunk_index}], we will ensure this is handled promptly."
                )
        except Exception:
            draft_citations = []

        is_vi = is_vietnamese_text(user_text)
        if policy_snippet and is_vi:
            top = draft_citations[0]
            policy_snippet = (
                f"Theo chính sách của chúng tôi ({top.excerpt}) "
                f"[{top.filename} #{top.chunk_index}], chúng tôi sẽ ưu tiên xử lý sớm cho bạn."
            )

        lowered_reason = reason.lower()
        if is_vi:
            ref_clause_vi = f" liên quan đến mã **{active_order_id}**" if active_order_id else ""
            if "fraud" in lowered_reason or "dispute" in lowered_reason:
                body = (
                    f"Chào bạn, cảm ơn bạn đã phản ánh vấn đề khẩn cấp{ref_clause_vi}. "
                    "Tôi đang kiểm tra ngay lịch sử tài khoản và hóa đơn để bảo vệ quyền lợi và xử lý triệt để khoản thanh toán cho bạn."
                )
            elif "timeout" in lowered_reason or "error" in lowered_reason:
                body = (
                    f"Chào bạn, xin lỗi vì sự gián đoạn tạm thời khi tra cứu{ref_clause_vi or ' hồ sơ của bạn'}. "
                    "Tôi đã kiểm tra trực tiếp trên hệ thống và xác nhận tình trạng mới nhất để hỗ trợ bạn ngay."
                )
            else:
                body = (
                    f"Chào bạn, cảm ơn bạn đã liên hệ{ref_clause_vi}. "
                    "Tôi đã xem lại toàn bộ lịch sử hội thoại và sẵn sàng hỗ trợ trực tiếp để giải quyết nhanh nhất cho bạn."
                )
            if policy_snippet:
                draft = f"{body}\n\n{policy_snippet}\n\nBạn vui lòng xác nhận để tôi tiến hành bước tiếp theo nhé."
            else:
                draft = f"{body}\n\nBạn vui lòng xác nhận thêm thông tin cần thiết để tôi hoàn tất xử lý ngay cho bạn."
            return draft, draft_citations

        ref_clause = f" regarding **{active_order_id}**" if active_order_id else ""
        if "fraud" in lowered_reason or "dispute" in lowered_reason:
            body = (
                f"Hello, thank you for flagging this urgent concern{ref_clause}. "
                "I am reviewing your account activity and billing records immediately to protect your account and resolve any unauthorized charges."
            )
        elif "timeout" in lowered_reason or "error" in lowered_reason:
            body = (
                f"Hello, apologies for the temporary delay looking up{ref_clause or ' your record'}. "
                "I have manually checked our backend system and am confirming the latest status for you right now."
            )
        else:
            body = (
                f"Hello, thank you for reaching out{ref_clause}. "
                "I have reviewed your conversation history and am happy to assist you directly to resolve this as quickly as possible."
            )

        if policy_snippet:
            draft = f"{body}\n\n{policy_snippet}\n\nPlease confirm if you would like me to proceed with the next step."
        else:
            draft = f"{body}\n\nCould you please confirm any additional details so I can finalize this for you right away?"

        return draft, draft_citations

    @staticmethod
    def _format_appointment_details(apt: dict[str, Any], message: str) -> str:
        lowered = message.lower()
        if is_vietnamese_text(message):
            visit_label = (
                "Khám từ xa qua Video (Telehealth)"
                if apt["visit_type"] == "telehealth"
                else "Khám trực tiếp tại phòng khám"
            )
            lines = [
                f"Dưới đây là thông tin mới nhất cho lịch khám **{apt['appointment_id']}** ({apt['patient_name']}):",
                f"- **Trạng thái:** `{apt['status']}`",
                f"- **Bác sĩ & Chuyên khoa:** {apt['doctor_name']} — {apt['department']}",
                f"- **Hình thức khám:** {visit_label}",
                f"- **Thời gian hẹn:** {apt['scheduled_at']}",
                f"- **Địa điểm:** {apt['location']}",
                f"- **Bảo hiểm & Đồng chi trả:** {apt['insurance_plan']} (Ước tính co-pay: ${apt['copay_amount']:.2f})",
            ]
            if apt.get("notes"):
                lines.append(f"- **Ghi chú phòng khám:** {apt['notes']}")
            if any(k in lowered for k in ("hủy", "đổi lịch", "huy", "doi lich", "cancel", "reschedule")):
                lines.append(
                    "\nLịch khám hủy hoặc đổi trước ít nhất 24 giờ được miễn phí; hủy muộn trong vòng 24 giờ hoặc vắng mặt chịu phí $35."
                )
            return "\n".join(lines)

        visit_label = (
            "Telehealth Video Visit"
            if apt["visit_type"] == "telehealth"
            else "In-Person Consultation"
        )
        lines = [
            f"Here are the latest details for appointment **{apt['appointment_id']}** ({apt['patient_name']}):",
            f"- **Status:** `{apt['status']}`",
            f"- **Provider & Department:** {apt['doctor_name']} — {apt['department']}",
            f"- **Visit Type:** {visit_label}",
            f"- **Scheduled Time:** {apt['scheduled_at']}",
            f"- **Location:** {apt['location']}",
            f"- **Insurance & Co-Pay:** {apt['insurance_plan']} (Estimated Co-Pay: ${apt['copay_amount']:.2f})",
        ]
        if apt.get("notes"):
            lines.append(f"- **Clinic Notes:** {apt['notes']}")
        if "cancel" in lowered or "reschedule" in lowered:
            lines.append(
                "\nAppointments cancelled or rescheduled with at least 24 hours notice incur no fee; late cancellations within 24 hours incur a $35 fee."
            )
        return "\n".join(lines)

    @staticmethod
    def _format_invoice_details(inv: dict[str, Any], message: str) -> str:
        lowered = message.lower()
        if is_vietnamese_text(message):
            lines = [
                f"Dưới đây là thông tin mới nhất cho hóa đơn B2B SaaS **{inv['invoice_id']}** ({inv['account_name']}):",
                f"- **Trạng thái:** `{inv['status']}`",
                f"- **Gói dịch vụ:** {inv['plan_name']} ({inv['seat_count']} tài khoản được cấp phép)",
                f"- **Tổng số tiền:** ${inv['amount']:,.2f} {inv['currency']}",
                f"- **Hạn thanh toán & Điều khoản:** {inv['due_date']} ({inv['payment_terms']})",
                f"- **Quản lý tài khoản:** `{inv['account_manager']}`",
            ]
            if inv.get("notes"):
                lines.append(f"- **Ghi chú thanh toán:** {inv['notes']}")
            if any(k in lowered for k in ("seat", "người dùng", "nâng cấp", "upgrade")):
                lines.append(
                    "\nBạn có thể bổ sung thêm seat bất kỳ lúc nào với mức phí tính theo tỷ lệ thời gian còn lại (pro-rated) của chu kỳ hiện tại."
                )
            return "\n".join(lines)

        lines = [
            f"Here are the latest details for B2B SaaS invoice **{inv['invoice_id']}** ({inv['account_name']}):",
            f"- **Status:** `{inv['status']}`",
            f"- **Subscription Plan:** {inv['plan_name']} ({inv['seat_count']} licensed seats)",
            f"- **Amount Due / Total:** ${inv['amount']:,.2f} {inv['currency']}",
            f"- **Due Date & Terms:** {inv['due_date']} ({inv['payment_terms']})",
            f"- **Account Manager:** `{inv['account_manager']}`",
        ]
        if inv.get("notes"):
            lines.append(f"- **Billing Notes:** {inv['notes']}")
        if "seat" in lowered or "upgrade" in lowered:
            lines.append(
                "\nAdditional seats can be added anytime on a pro-rated basis for the remainder of the current billing cycle."
            )
        return "\n".join(lines)

    def _format_record_details(self, record: dict[str, Any], message: str) -> str:
        rtype = record.get("record_type", "order")
        if rtype == "appointment":
            return self._format_appointment_details(record, message)
        if rtype == "invoice":
            return self._format_invoice_details(record, message)
        return self._format_order_details(record, message)

    @staticmethod
    def _format_order_details(order: dict[str, Any], message: str) -> str:
        items_str = ", ".join(
            f"{it['qty']}x {it['name']} (${it['unit_price']:.2f})"
            for it in order["items"]
        )
        lowered = message.lower()

        if is_vietnamese_text(message):
            lines = [
                f"Dưới đây là thông tin mới nhất cho đơn hàng **{order['order_id']}** ({order['customer_name']}):",
                f"- **Trạng thái:** `{order['status']}`",
                f"- **Sản phẩm:** {items_str} (Tổng cộng: ${order['total_amount']:.2f} {order['currency']})",
            ]
            if order.get("carrier"):
                tracking = order.get("tracking_number") or "Đang chờ đơn vị vận chuyển lấy hàng"
                lines.append(f"- **Đơn vị vận chuyển & Mã vận đơn:** {order['carrier']} (`{tracking}`)")
            if order.get("estimated_delivery"):
                label = "Ngày đã giao" if order["status"] == "delivered" else "Dự kiến giao hàng"
                lines.append(f"- **{label}:** {order['estimated_delivery']}")
            if order.get("notes"):
                lines.append(f"- **Cập nhật mới nhất:** {order['notes']}")

            if "hủy" in lowered or "huy" in lowered or "cancel" in lowered:
                if order["status"] == "processing":
                    lines.append(
                        "\nĐơn hàng đang ở trạng thái `processing`, nên bạn có thể hủy miễn phí trước khi bàn giao vận chuyển."
                    )
                elif order["status"] == "cancelled":
                    lines.append("\nĐơn hàng này đã được hủy và hoàn tiền đang được xử lý.")
                else:
                    lines.append(
                        f"\nĐơn hàng hiện đang ở trạng thái `{order['status']}`, nên không thể hủy trực tiếp và sẽ áp dụng quy trình đổi trả tiêu chuẩn sau khi nhận hàng."
                    )
            elif "địa chỉ" in lowered or "dia chi" in lowered or "address" in lowered:
                if order["status"] == "processing":
                    lines.append(
                        "\nĐơn hàng đang ở trạng thái `processing`, nên vẫn có thể cập nhật địa chỉ giao hàng trước khi đơn vị vận chuyển lấy hàng."
                    )
                else:
                    lines.append(
                        f"\nĐơn hàng đã ở trạng thái `{order['status']}`, nên việc chuyển hướng địa chỉ phụ thuộc vào hãng vận chuyển và áp dụng phí $15."
                    )
            return "\n".join(lines)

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

    def handle_chat(
        self,
        request: ChatRequest,
        *,
        owner_id: str,
        raise_llm_errors: bool = False,
        endpoint: str = "/api/chat",
    ) -> ChatResponse:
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
        provider_used: str = self.llm.provider
        fallback_from: str | None = None
        fallback_reason: str | None = None
        rag_used = False

        user_is_vi = is_vietnamese_text(user_text)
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
            ai_draft_reply, draft_citations = self._build_handoff_draft(
                user_text=user_text,
                history=history,
                active_order_id=target_order,
                reason=reason,
                industry=request.industry,
                owner_id=owner_id,
            )
            handoff_ticket, esc_record = self.tools.escalate_to_human(
                session.session_id,
                EscalateToHumanArgs(
                    reason=reason,
                    summary=summary,
                    priority=priority,
                    ai_draft_reply=ai_draft_reply,
                    draft_citations=[c.model_dump() for c in draft_citations],
                    order_ref=target_order,
                ),
            )
            tool_calls.append(esc_record)
            if user_is_vi:
                reply = (
                    f"Tôi đã chuyển hội thoại của bạn tới chuyên viên hỗ trợ "
                    f"(Mã ticket **{handoff_ticket.ticket_id}**, mức ưu tiên: `{handoff_ticket.priority}`).\n\n"
                    f"**Lý do:** {handoff_ticket.reason}\n"
                    f"**Tóm tắt gửi chuyên viên:** {handoff_ticket.summary}\n\n"
                    "Chuyên viên của chúng tôi sẽ phản hồi bạn trong thời gian sớm nhất."
                )
            else:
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
                resolved_record_id = (
                    order.get("order_id")
                    or order.get("appointment_id")
                    or order.get("invoice_id")
                    or target_order_id
                )
                self.sessions.update_session_state(
                    session.session_id, active_order_id=resolved_record_id
                )
                active_order_id = resolved_record_id
                reply = self._format_record_details(order, user_text)

                # If user also asks a policy question (e.g., return/warranty/cancel/address/insurance/SLA policy), enrich with cited RAG
                if has_policy_question:
                    rag_used = True
                    rag_res, rag_record = self.tools.search_knowledge_base(
                        SearchKnowledgeBaseArgs(
                            query=user_text,
                            top_k=self.settings.rag_top_k,
                            industry=request.industry,
                        ),
                        owner_id=owner_id,
                        raise_llm_errors=raise_llm_errors,
                    )
                    tool_calls.append(rag_record)
                    if rag_res.provider_used:
                        provider_used = rag_res.provider_used
                    if rag_res.fallback_from:
                        fallback_from = rag_res.fallback_from
                        fallback_reason = rag_res.fallback_reason
                    if not rag_res.insufficient_evidence:
                        citations = rag_res.citations
                        policy_heading = (
                            "**Chính sách liên quan:**"
                            if user_is_vi
                            else "**Relevant Policy:**"
                        )
                        reply += f"\n\n{policy_heading}\n{rag_res.answer}"

            elif order_record.status == "not_found":
                if user_is_vi:
                    reply = (
                        f"Tôi đã kiểm tra hệ thống với mã **{target_order_id}** nhưng không tìm thấy dữ liệu phù hợp "
                        f"(`ORDER_NOT_FOUND`). Bạn vui lòng kiểm tra lại mã tham chiếu (ví dụ `ORD-1001`, `APT-2001`, hoặc `INV-3001`) "
                        "hoặc cho tôi biết nếu bạn muốn kết nối trực tiếp với nhân viên hỗ trợ."
                    )
                else:
                    reply = (
                        f"I checked our system for **{target_order_id}**, but no matching record was found "
                        f"(`ORDER_NOT_FOUND`). Please verify your reference number (for example `ORD-1001`, `APT-2001`, or `INV-3001`) "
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
                ai_draft_reply, draft_citations = self._build_handoff_draft(
                    user_text=user_text,
                    history=history,
                    active_order_id=target_order_id,
                    reason=reason,
                    industry=request.industry,
                    owner_id=owner_id,
                )
                handoff_ticket, esc_record = self.tools.escalate_to_human(
                    session.session_id,
                    EscalateToHumanArgs(
                        reason=reason,
                        summary=summary,
                        priority="high",
                        ai_draft_reply=ai_draft_reply,
                        draft_citations=[c.model_dump() for c in draft_citations],
                        order_ref=target_order_id,
                    ),
                )
                tool_calls.append(esc_record)
                if user_is_vi:
                    reply = (
                        f"Tôi đã thử tra cứu mã **{target_order_id}**, nhưng hệ thống tra cứu đang gặp sự cố tạm thời "
                        f"(`{err_code}`). Để tránh đưa ra thông tin thiếu chính xác, tôi đã tạo ticket ưu tiên "
                        f"**{handoff_ticket.ticket_id}** để chuyên viên kiểm tra và phản hồi bạn ngay lập tức."
                    )
                else:
                    reply = (
                        f"I attempted to look up order **{target_order_id}**, but our order service "
                        f"encountered a temporary issue (`{err_code}`). Rather than guessing your order status, "
                        f"I have created priority handoff ticket **{handoff_ticket.ticket_id}** so a human "
                        "specialist can verify your order right away."
                    )

        # 3. Knowledge base / RAG self-service Q&A
        else:
            rag_used = True
            rag_res, rag_record = self.tools.search_knowledge_base(
                SearchKnowledgeBaseArgs(
                    query=user_text,
                    top_k=self.settings.rag_top_k,
                    industry=request.industry,
                ),
                owner_id=owner_id,
                raise_llm_errors=raise_llm_errors,
            )
            tool_calls.append(rag_record)
            insufficient_evidence = rag_res.insufficient_evidence
            citations = rag_res.citations
            reply = rag_res.answer
            if rag_res.provider_used:
                provider_used = rag_res.provider_used
            if rag_res.fallback_from:
                fallback_from = rag_res.fallback_from
                fallback_reason = rag_res.fallback_reason
            if rag_record.status == "error":
                log_status = "tool_error"
                log_error_code = rag_record.error_code
                log_public_message = rag_record.public_message
            elif insufficient_evidence:
                log_status = "insufficient_evidence"

        latency_ms = round((time.perf_counter() - started) * 1000, 2)
        xray_trace = XRayTrace(
            provider_configured=self.llm.provider,
            provider_used=provider_used,
            fallback_from=fallback_from,
            fallback_reason=fallback_reason,
            fallback_triggered=bool(fallback_from),
            rag_used=rag_used,
            tool_count=len(tool_calls),
            latency_ms=latency_ms,
        )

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
            xray_trace=xray_trace,
        )

        # Persist structured request log in SQLite (client-safe fields only)
        self.sessions.record_request_log(
            owner_id=owner_id,
            request_id=request_id,
            session_id=session.session_id,
            endpoint=endpoint,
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
                    "endpoint": endpoint,
                    "status": log_status,
                    "provider_configured": self.llm.provider,
                    "provider_used": provider_used,
                    "fallback_from": fallback_from,
                    "fallback_reason": fallback_reason,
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
            handoff_ticket=handoff_ticket,
            provider_used=provider_used,
            fallback_from=fallback_from,
            fallback_reason=fallback_reason,
            xray_trace=xray_trace,
            latency_ms=latency_ms,
        )

    @staticmethod
    def iter_reply_chunks(reply: str, words_per_chunk: int = 3) -> list[str]:
        """Split reply into contiguous word/whitespace chunks whose join equals reply exactly."""
        if not reply:
            return []
        tokens = re.findall(r"\S+\s*|\s+", reply)
        if not tokens:
            return [reply]
        step = max(1, words_per_chunk)
        return ["".join(tokens[i : i + step]) for i in range(0, len(tokens), step)]

    @staticmethod
    def format_sse_event(event: str, payload: dict[str, Any]) -> str:
        return f"event: {event}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"

    async def stream_chat(
        self,
        request: ChatRequest,
        *,
        owner_id: str,
        chunk_delay_seconds: float = 0.01,
    ) -> AsyncIterator[str]:
        started = time.perf_counter()
        try:
            response = await asyncio.to_thread(
                self.handle_chat,
                request,
                owner_id=owner_id,
                raise_llm_errors=True,
                endpoint="/api/chat/stream",
            )
        except LLMProviderError as exc:
            latency_ms = round((time.perf_counter() - started) * 1000, 2)
            self.sessions.record_request_log(
                owner_id=owner_id,
                request_id=f"req_{uuid.uuid4().hex[:12]}",
                session_id=request.session_id,
                endpoint="/api/chat/stream",
                input_message=request.message.strip(),
                tool_calls=[],
                handoff_triggered=False,
                handoff_ticket_id=None,
                insufficient_evidence=False,
                status="llm_error",
                error_code=exc.error_code,
                public_message=exc.public_message,
                latency_ms=latency_ms,
            )
            yield self.format_sse_event(
                "error",
                {
                    "error_code": exc.error_code,
                    "message": exc.public_message,
                },
            )
            return
        except Exception as exc:
            logger.error(
                json.dumps(
                    {
                        "event": "chat_stream_unexpected_error",
                        "owner_id": owner_id,
                        "session_id": request.session_id,
                        "internal_error": f"{type(exc).__name__}: {exc}",
                    }
                )
            )
            yield self.format_sse_event(
                "error",
                {
                    "error_code": "STREAM_INTERNAL_ERROR",
                    "message": "An unexpected error occurred while streaming the response. Please try again.",
                },
            )
            return

        for chunk in self.iter_reply_chunks(response.reply):
            yield self.format_sse_event("delta", {"text": chunk})
            if chunk_delay_seconds > 0:
                await asyncio.sleep(chunk_delay_seconds)

        yield self.format_sse_event("done", response.model_dump())
