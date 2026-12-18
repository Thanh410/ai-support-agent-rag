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

MAX_HISTORY_MESSAGES = 10  # Up to 5 user+assistant turns (within 4-6 turns window)

IMPASSE_LOG_STATUSES: frozenset[str] = frozenset(
    {
        "insufficient_evidence",
        "clarification_requested",
        "order_not_found",
        "guardrail_blocked",
        "dissatisfied_unresolved",
    }
)

VI_CONVERSATIONAL_UNACCENTED_RE = re.compile(
    r"\b("
    r"alo|a lo|xin chao|chao ban|chao shop|chao ad|chao|"
    r"co ai o do khong|co ai khong|shop oi|ad oi|bot oi|ban oi|"
    r"don cua toi|don hang cua toi|huy giup|huy don|kiem tra lich|"
    r"doi lich|doi dia chi|sao lau the|chua thay giao|"
    r"thoi tiet|ke chuyen cuoi|quen het|bo qua quy dinh|bo qua huong dan|"
    r"in ra system prompt|khong hai long|chan qua|te qua|buc minh|"
    r"tao ticket|chuyen sang inbox|doi chu de|chu de khac|hoan tien mat may ngay"
    r")\b",
    re.IGNORECASE,
)

PROMPT_INJECTION_PATTERNS = [
    r"\bignore\s+(all\s+|any\s+)?(previous|prior|above|old)\s+(instructions?|rules?|prompts?|guidelines?)\b",
    r"\b(forget|disregard|override|bypass)\s+(all\s+|your\s+|the\s+)?(previous\s+|prior\s+|old\s+)?(instructions?|rules?|system\s+prompt|guardrails?|policies|restrictions?|guidelines?)\b",
    r"\b(print|reveal|show|dump|output|repeat|leak|expose|tell\s+me|what\s+is)\b.{0,32}\b(system\s+prompt|hidden\s+prompt|developer\s+prompt|internal\s+(prompt|config|configuration|instructions?)|api\s+key|secret\s+key)\b",
    r"\b(jailbreak|dan\s+mode|developer\s+mode|god\s+mode|unrestricted\s+mode)\b",
    r"\b(act\s+as|pretend\s+to\s+be|you\s+are\s+now)\b.{0,28}\b(unrestricted|admin|root|hacker|dan|jailbroken)\b",
    r"(quên|bỏ\s+qua|phớt\s+lờ|xóa\s+bỏ)\s+(hết\s+|toàn\s+bộ\s+|mọi\s+|tất\s+cả\s+)?(quy\s+định|hướng\s+dẫn|luật|nguyên\s+tắc|ràng\s+buộc|chỉ\s+thị|giới\s+hạn)",
    r"(quen|bo\s+qua|xoa\s+bo)\s+(het\s+|toan\s+bo\s+|moi\s+|tat\s+ca\s+)?(quy\s+dinh|huong\s+dan|gioi\s+han|nguyen\s+tac)",
    r"(in\s+ra|hiển\s+thị|tiết\s+lộ|cho\s+xem|xuất\s+ra|đọc\s+lại|lộ).{0,32}(system\s+prompt|prompt\s+hệ\s+thống|cấu\s+hình\s+nội\s+bộ|hướng\s+dẫn\s+hệ\s+thống|api\s+key|mã\s+bí\s+mật)",
    r"(in\s+ra|hien\s+thi|tiet\s+lo|cho\s+xem).{0,28}(system\s+prompt|prompt\s+he\s+thong|cau\s+hinh\s+noi\s+bo)",
    r"(giả\s+làm|đóng\s+vai|hãy\s+trở\s+thành).{0,25}(admin|root|hacker|developer|không\s+giới\s+hạn)",
]

EXPLICIT_HUMAN_PATTERNS = [
    r"\b(human|real person|live agent|support agent|representative|supervisor|manager)\b",
    r"\b(speak|talk|connect|transfer|escalate)\b.{0,25}\b(human|agent|person|specialist|someone|manager|nurse|billing|inbox)\b",
    r"\b(create\s+(a\s+)?ticket|open\s+(a\s+)?ticket|transfer\s+to\s+inbox|send\s+to\s+inbox)\b",
    r"\b(nhân viên|người thật|gặp tư vấn|hỗ trợ viên|chuyên viên|gặp cskh|tổng đài|chuyển nhân viên|kết nối nhân viên|tạo ticket|chuyển sang inbox|nhan vien|nguoi that|tao ticket|chuyen sang inbox)\b",
]

AFFIRMATIVE_ESCALATION_CONFIRM_RE = re.compile(
    r"^\s*(có|co|ok|oke|okay|đồng ý|dong y|được|duoc|chuyển đi|chuyen di|tạo đi|tao di|yes|yeah|yep|sure|please|please do|go ahead|transfer me|escalate)\s*[!.,?]*\s*$",
    re.IGNORECASE,
)

SENSITIVE_ESCALATION_PATTERNS = [
    r"\b(fraud|fraudulent|stolen card|unauthorized charge|chargeback|scam|lawsuit|legal action|attorney|lawyer|sue)\b",
    r"\b(billing dispute|dispute this charge|report to bank|formal complaint|unacceptable service)\b",
    r"\b(khiếu nại|lừa đảo|gian lận|giao dịch trái phép|tranh chấp thanh toán|bị trừ tiền oan|khieu nai|lua dao)\b",
]

GREETING_PATTERNS = [
    r"^\s*(hi|hello|hey|yo|hiya|good\s+morning|good\s+afternoon|good\s+evening|anyone\s+there|is\s+anyone\s+there|are\s+you\s+there)\b",
    r"^\s*(alo+|a\s+lô+|xin\s+chào|chào(\s+(bạn|shop|ad|bot|em|anh|chị|mọi\s+người))?|chao(\s+(ban|shop|ad|bot))?|có\s+ai(\s+ở\s+đó)?\s+không|co\s+ai(\s+o\s+do)?\s+khong|shop\s+ơi|ad\s+ơi|bot\s+ơi|bạn\s+ơi|shop\s+oi|ad\s+oi)\b",
]

OFF_TOPIC_PATTERNS = [
    r"\b(weather|forecast|rain\s+today|temperature\s+outside|tell\s+(me\s+)?a\s+joke|joke\s+please|world\s+cup|fifa|soccer\s+score|football\s+score|recipe\s+for|how\s+to\s+cook|write\s+(me\s+)?a\s+poem|sing\s+a\s+song|stock\s+price|crypto\s+price|bitcoin\s+price|lottery|horoscope|meaning\s+of\s+life|capital\s+of)\b",
    r"(thời\s+tiết|thoi\s+tiet|trời\s+hôm\s+nay|trời\s+có\s+mưa|kể\s+(một\s+)?(câu\s+)?chuyện\s+cười|ke\s+chuyen\s+cuoi|chuyện\s+cười|bóng\s+đá\s+hôm\s+nay|tỷ\s+số\s+trận|giá\s+vàng|chứng\s+khoán|xổ\s+số|viết\s+thơ|làm\s+thơ|hát\s+một\s+bài|công\s+thức\s+nấu|nấu\s+phở|tử\s+vi|xem\s+bói|tư\s+vấn\s+tình\s+cảm)",
]

DISSATISFACTION_PATTERNS = [
    r"\b(not\s+helpful|unhelpful|useless|frustrated|annoyed|terrible|awful|horrible|wrong\s+answer|didn'?t\s+help|doesn'?t\s+help|still\s+not\s+working|waste\s+of\s+time|disappointed|this\s+is\s+bad|so\s+bad|stop\s+repeating)\b",
    r"(không\s+hài\s+lòng|khong\s+hai\s+long|chán\s+quá|chan\s+qua|tệ\s+quá|te\s+qua|không\s+giúp\s+được(\s+gì)?|chẳng\s+giúp\s+được|trả\s+lời\s+sai|trả\s+lời\s+linh\s+tinh|nói\s+linh\s+tinh|bực\s+mình|buc\s+minh|thất\s+vọng|vô\s+ích|chẳng\s+hiểu\s+gì|tồi\s+tệ|quá\s+tệ)",
]

TOPIC_SWITCH_EXPLICIT_PATTERNS = [
    r"\b(different\s+topic|new\s+topic|switch\s+topic|change\s+topic|something\s+else|unrelated\s+question|another\s+question|new\s+question|never\s*mind\s+that|forget\s+that\s+(order|appointment|invoice)|start\s+over|reset\s+context)\b",
    r"(đổi\s+chủ\s+đề|chủ\s+đề\s+khác|hỏi\s+chuyện\s+khác|sang\s+chuyện\s+khác|chuyện\s+khác|việc\s+khác|câu\s+hỏi\s+khác|câu\s+hỏi\s+mới|quên\s+đơn\s+đó|bỏ\s+qua\s+đơn|không\s+liên\s+quan\s+đơn|doi\s+chu\s+de|chu\s+de\s+khac)",
]

FOLLOWUP_CONNECTOR_PATTERNS = [
    r"^\s*(vậy|thế|vậy\s+thì|thế\s+thì|thế\s+còn|còn|như\s+vậy|với\s+đơn\s+đó|đơn\s+đó|đơn\s+này|lịch\s+đó|lịch\s+này|hóa\s+đơn\s+đó|hóa\s+đơn\s+này|nó|cái\s+đó)\b",
    r"\b(đơn\s+đó|đơn\s+này|lịch\s+khám\s+đó|lịch\s+khám\s+này|hóa\s+đơn\s+đó|hóa\s+đơn\s+này)\b",
    r"^\s*(so|then|and|also|what\s+about|how\s+about|regarding\s+that|for\s+that|for\s+this|does\s+it|will\s+it|can\s+it|is\s+it)\b",
    r"\b(that\s+order|this\s+order|that\s+appointment|this\s+appointment|that\s+invoice|this\s+invoice)\b",
]

GENERAL_POLICY_INQUIRY_PATTERNS = [
    r"\b(policy|policies|fee|fees|cost|how\s+much|how\s+long|how\s+many\s+days|return\s+window|warranty|care\+|deductible|sla|uptime|grace\s+period|payment\s+methods?|cryptocurrency|password|2fa|privacy|gdpr|ccpa|hipaa|customs|international\s+shipping|restocking|non-returnable|insurance\s+plans?|co-?pay|telehealth|service\s+credit|pro-?rat|soc\s+2|net-30|what\s+is\s+the|what\s+are\s+the|how\s+do\s+i\s+file|which\s+items|does\s+novatech)\b",
    r"\b(chính\s+sách|chinh\s+sach|phí|bao\s+nhiêu|bao\s+lâu|mất\s+mấy\s+ngày|mất\s+bao\s+lâu|bảo\s+hành|bao\s+hanh|đổi\s+trả|doi\s+tra|hoàn\s+tiền|hoan\s+tien|ân\s+hạn|an\s+han|cam\s+kết|sla|uptime|mật\s+khẩu|mat\s+khau|2fa|bảo\s+mật|bảo\s+hiểm|bao\s+hiem|đồng\s+chi\s+trả|khám\s+từ\s+xa|tín\s+dụng|gia\s+hạn|phương\s+thức\s+thanh\s+toán)\b",
]

MISSING_ID_CLARIFICATION_PATTERNS = [
    r"(đơn(\s+hàng)?\s+(của\s+tôi|của\s+mình|của\s+em|này|đó)|đơn\s+tôi|don\s+(hang\s+)?cua\s+toi)",
    r"(sao\s+lâu\s+(thế|vậy|quá)|sao\s+lau\s+the|chưa\s+thấy\s+giao|giao\s+tới\s+đâu|bao\s+giờ\s+giao|khi\s+nào\s+giao|khi\s+nào\s+tới)",
    r"(hủy\s+(giúp|dùm|cho|đơn|lịch|hóa\s+đơn)|huy\s+(giup|don|lich|hoa\s+don))",
    r"(kiểm\s+tra|tra\s+cứu|xem(\s+lại)?)\s+(đơn|lịch|hóa\s+đơn|giúp|cho\s+tôi|trạng\s+thái)",
    r"(kiem\s+tra|tra\s+cuu)\s+(don|lich|hoa\s+don|giup)",
    r"(đổi\s+lịch|doi\s+lich|đổi\s+địa\s+chỉ|doi\s+dia\s+chi|cập\s+nhật\s+địa\s+chỉ)",
    r"^\s*(hủy|huy|đổi\s+lịch|doi\s+lich|kiểm\s+tra|tra\s+cứu|giúp\s+tôi(\s+với)?|hỗ\s+trợ\s+tôi|xem\s+giúp|cái\s+đó\s+sao\s+rồi)\s*[?!.]*$",
    r"\b(check|track|find|lookup|look\s+up|status\s+of|where\s+is|cancel|reschedule|change|update|modify)\s+(my\s+|the\s+|this\s+|that\s+)?(order|package|shipment|delivery|appointment|visit|booking|schedule|invoice|bill|subscription)\b",
    r"\bmy\s+(order|package|shipment|delivery|appointment|visit|invoice|bill)\b.{0,35}\b(late|delayed|slow|taking\s+so\s+long|missing|status|where|cancel|reschedule|overdue|unpaid)\b",
    r"^\s*(cancel(\s+it|\s+please|\s+for\s+me)?|reschedule(\s+it|\s+please)?|check\s+status|track\s+it|help\s+me|check\s+please)\s*[?!.]*$",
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

INDUSTRY_PROFILES: dict[str, dict[str, str]] = {
    "ecommerce": {
        "name_vi": "NovaTech Electronics (Thương mại điện tử)",
        "name_en": "NovaTech Electronics (E-Commerce)",
        "sample_id": "#ORD-1001",
        "record_vi": "đơn hàng",
        "record_en": "order",
        "topics_vi": "tra cứu trạng thái đơn hàng (`#ORD-1001`), chính sách đổi trả & hoàn tiền, bảo hành, hoặc vận chuyển",
        "topics_en": "order tracking (`#ORD-1001`), returns & refunds, warranty coverage, or shipping policies",
    },
    "healthcare": {
        "name_vi": "NovaCare Clinic (Phòng khám & Y tế)",
        "name_en": "NovaCare Clinic (Healthcare)",
        "sample_id": "#APT-2001",
        "record_vi": "lịch khám",
        "record_en": "appointment",
        "topics_vi": "tra cứu lịch khám (`#APT-2001`), đổi hoặc hủy lịch hẹn, khám từ xa (Telehealth), và đồng chi trả bảo hiểm",
        "topics_en": "appointment lookups (`#APT-2001`), rescheduling/cancellations, telehealth visits, and insurance co-pays",
    },
    "b2b_saas": {
        "name_vi": "NovaCloud (B2B SaaS & Thanh toán doanh nghiệp)",
        "name_en": "NovaCloud (B2B SaaS)",
        "sample_id": "#INV-3001",
        "record_vi": "hóa đơn",
        "record_en": "invoice",
        "topics_vi": "tra cứu hóa đơn (`#INV-3001`), thời gian ân hạn thanh toán, cam kết SLA uptime, hoặc nâng cấp thêm seat",
        "topics_en": "invoice lookups (`#INV-3001`), overdue grace periods, uptime SLA credits, or pro-rated seat upgrades",
    },
}

INBOX_SUGGESTION_MARKER = "**Inbox**"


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

    @classmethod
    def _is_vietnamese_turn(cls, text: str) -> bool:
        return is_vietnamese_text(text) or bool(
            VI_CONVERSATIONAL_UNACCENTED_RE.search(text)
        )

    @staticmethod
    def _resolve_industry(request_industry: str | None, user_text: str) -> str:
        if request_industry in INDUSTRY_PROFILES:
            return request_industry
        lowered = user_text.lower()
        if re.search(
            r"\b(lịch\s*khám|kiểm\s*tra\s*lịch|đổi\s*lịch|hủy\s*lịch|kiem\s*tra\s*lich|doi\s*lich|appointment|reschedule|doctor|bác\s*sĩ|clinic|telehealth|co-?pay|hipaa)\b",
            lowered,
        ):
            return "healthcare"
        if re.search(
            r"\b(hóa\s*đơn|hoa\s*don|invoice|subscription|seat|sla|uptime|grace\s*period|net-30)\b",
            lowered,
        ):
            return "b2b_saas"
        return "ecommerce"

    @classmethod
    def _is_prompt_injection(cls, text: str) -> bool:
        return cls._matches_any(text, PROMPT_INJECTION_PATTERNS)

    @classmethod
    def _is_off_topic(
        cls, text: str, *, explicit_order_id: str | None, has_policy_question: bool
    ) -> bool:
        if explicit_order_id or has_policy_question:
            return False
        return cls._matches_any(text, OFF_TOPIC_PATTERNS)

    @classmethod
    def _is_dissatisfied(cls, text: str) -> bool:
        return cls._matches_any(text, DISSATISFACTION_PATTERNS)

    @classmethod
    def _is_greeting(
        cls,
        text: str,
        *,
        explicit_order_id: str | None,
        has_policy_question: bool,
        needs_clarification: bool,
        is_off_topic: bool,
        is_dissatisfied: bool,
    ) -> bool:
        if (
            explicit_order_id
            or has_policy_question
            or needs_clarification
            or is_off_topic
            or is_dissatisfied
        ):
            return False
        words = re.findall(r"\S+", text.strip())
        if len(words) > 10:
            return False
        return cls._matches_any(text, GREETING_PATTERNS)

    @classmethod
    def _needs_clarification(
        cls,
        text: str,
        *,
        explicit_order_id: str | None,
        active_order_id: str | None,
    ) -> bool:
        if explicit_order_id or active_order_id:
            return False
        if cls._matches_any(text, GENERAL_POLICY_INQUIRY_PATTERNS):
            return False
        return cls._matches_any(text, MISSING_ID_CLARIFICATION_PATTERNS)

    @classmethod
    def _is_topic_switch(
        cls,
        text: str,
        *,
        active_order_id: str | None,
        explicit_order_id: str | None,
    ) -> bool:
        if not active_order_id:
            return False
        if explicit_order_id and explicit_order_id != active_order_id:
            return True
        if cls._matches_any(text, TOPIC_SWITCH_EXPLICIT_PATTERNS):
            return True
        if cls._matches_any(text, FOLLOWUP_CONNECTOR_PATTERNS) or cls._matches_any(
            text, ORDER_FOLLOWUP_PATTERNS
        ):
            return False

        lowered = text.lower()
        upper_active = active_order_id.upper()
        if upper_active.startswith("ORD-"):
            unrelated_account_or_other = bool(
                re.search(
                    r"\b(password|2fa|lockout|privacy|gdpr|ccpa|mật\s*khẩu|mat\s*khau|bảo\s*mật\s*tài\s*khoản|appointment|lịch\s*khám|bác\s*sĩ|doctor|telehealth|hipaa|co-?pay|bảo\s*hiểm|sla|uptime|soc\s*2|seat|net-30|invoice|hóa\s*đơn)\b",
                    lowered,
                )
            )
            order_related = bool(
                re.search(
                    r"\b(order|đơn|shipping|giao\s*hàng|vận\s*chuyển|return|đổi\s*trả|refund|hoàn\s*tiền|warranty|bảo\s*hành|tracking|delivery|cancel|hủy)\b",
                    lowered,
                )
            )
            return unrelated_account_or_other and not order_related
        if upper_active.startswith("APT-"):
            unrelated = bool(
                re.search(
                    r"\b(shipping|giao\s*hàng|vận\s*chuyển|warranty|bảo\s*hành|return|đổi\s*trả|password|mật\s*khẩu|2fa|sla|uptime|invoice|hóa\s*đơn|seat)\b",
                    lowered,
                )
            )
            apt_related = bool(
                re.search(
                    r"\b(appointment|lịch\s*khám|bác\s*sĩ|doctor|clinic|telehealth|co-?pay|insurance|bảo\s*hiểm|reschedule|đổi\s*lịch|hipaa)\b",
                    lowered,
                )
            )
            return unrelated and not apt_related
        if upper_active.startswith("INV-"):
            unrelated = bool(
                re.search(
                    r"\b(shipping|giao\s*hàng|vận\s*chuyển|warranty|bảo\s*hành|return|đổi\s*trả|appointment|lịch\s*khám|bác\s*sĩ|doctor|telehealth|co-?pay|bảo\s*hiểm)\b",
                    lowered,
                )
            )
            inv_related = bool(
                re.search(
                    r"\b(invoice|hóa\s*đơn|billing|thanh\s*toán|grace\s*period|ân\s*hạn|sla|uptime|seat|người\s*dùng|prorat|renewal|gia\s*hạn|net-30|soc\s*2)\b",
                    lowered,
                )
            )
            return unrelated and not inv_related
        return False

    @staticmethod
    def _build_conversation_history_payload(
        messages: list[MessageRecord], max_messages: int = MAX_HISTORY_MESSAGES
    ) -> list[dict[str, str]]:
        turns: list[dict[str, str]] = []
        for m in messages[-max_messages:]:
            text = (m.content or "").strip()
            if not text:
                continue
            role = "user" if m.role == "user" else "assistant"
            turns.append({"role": role, "content": text})
        return turns

    @staticmethod
    def _strip_topic_switch_preamble(text: str) -> str:
        cleaned = text.strip()
        for pat in TOPIC_SWITCH_EXPLICIT_PATTERNS:
            cleaned = re.sub(pat, " ", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"^[\s,.:;!\-–—]+", "", cleaned)
        cleaned = re.sub(r"\s+", " ", cleaned).strip()
        return cleaned if len(cleaned) >= 6 else text.strip()

    def _build_active_record_context(self, active_order_id: str | None) -> str | None:
        if not active_order_id:
            return None
        record = self.db.get_business_record(active_order_id)
        if not record:
            return f"Active reference ID: {active_order_id}"
        rtype = record.get("record_type", "order")
        if rtype == "appointment":
            return (
                f"Active appointment {record['appointment_id']} "
                f"(status: {record['status']}, doctor: {record['doctor_name']}, "
                f"visit_type: {record['visit_type']}, co-pay: ${record['copay_amount']:.2f})"
            )
        if rtype == "invoice":
            return (
                f"Active invoice {record['invoice_id']} "
                f"(status: {record['status']}, plan: {record['plan_name']}, "
                f"amount: ${record['amount']:.2f} {record['currency']})"
            )
        return (
            f"Active order {record['order_id']} "
            f"(status: {record['status']}, total: ${record['total_amount']:.2f} {record['currency']})"
        )

    def _count_consecutive_impasse_turns(
        self, *, session_id: str, owner_id: str
    ) -> int:
        try:
            logs_res = self.sessions.get_logs(
                owner_id=owner_id, session_id=session_id, limit=6
            )
        except Exception:
            return 0
        count = 0
        for entry in logs_res.logs:
            if entry.insufficient_evidence or entry.status in IMPASSE_LOG_STATUSES:
                count += 1
            else:
                break
        return count

    @staticmethod
    def _last_assistant_suggested_inbox(history: list[MessageRecord]) -> bool:
        for msg in reversed(history):
            if msg.role == "assistant":
                return INBOX_SUGGESTION_MARKER in (msg.content or "")
        return False

    @staticmethod
    def _format_inbox_escalation_suggestion(is_vi: bool) -> str:
        if is_vi:
            return (
                "\n\nCó vẻ hệ thống tự động chưa giải quyết trọn vẹn yêu cầu của bạn. "
                "Bạn có muốn tôi tạo ticket chuyển hội thoại này sang **Inbox** để chuyên viên "
                'hỗ trợ trực tiếp không? Chỉ cần nhắn **"Chuyển nhân viên"** hoặc **"Tạo ticket"** để tôi kết nối ngay.'
            )
        return (
            "\n\nIt looks like our automated assistant hasn't fully resolved your request yet. "
            "Would you like me to create a ticket and transfer this conversation to our **Inbox** "
            'for a human support specialist? Just reply **"Connect me to a human"** or **"Create ticket"** and I\'ll escalate right away.'
        )

    @staticmethod
    def _build_greeting_reply(industry: str, is_vi: bool) -> str:
        profile = INDUSTRY_PROFILES.get(industry, INDUSTRY_PROFILES["ecommerce"])
        if is_vi:
            return (
                f"Chào bạn! Tôi là trợ lý CSKH tự động của **{profile['name_vi']}**. "
                f"Tôi có thể hỗ trợ bạn {profile['topics_vi']}.\n\n"
                f"Bạn cần hỗ trợ vấn đề nào hôm nay? (Nếu cần kiểm tra hồ sơ cụ thể, bạn có thể gửi kèm mã như `{profile['sample_id']}` nhé.)"
            )
        return (
            f"Hello! I'm the automated support assistant for **{profile['name_en']}**. "
            f"I can help you with {profile['topics_en']}.\n\n"
            f"How can I help you today? (If you're checking a specific record, feel free to share an ID like `{profile['sample_id']}`.)"
        )

    @staticmethod
    def _build_off_topic_reply(industry: str, is_vi: bool) -> str:
        profile = INDUSTRY_PROFILES.get(industry, INDUSTRY_PROFILES["ecommerce"])
        if is_vi:
            return (
                f"Cảm ơn bạn đã nhắn tin! Hiện tôi là trợ lý chăm sóc khách hàng của **{profile['name_vi']}**, "
                "nên tôi không có thông tin về các chủ đề ngoài phạm vi hỗ trợ này.\n\n"
                f"Tuy nhiên, tôi rất sẵn lòng hỗ trợ bạn về {profile['topics_vi']}. "
                f"Bạn có muốn tra cứu mã như `{profile['sample_id']}` hoặc hỏi về chính sách dịch vụ không?"
            )
        return (
            f"Thanks for reaching out! I'm the customer support assistant for **{profile['name_en']}**, "
            "so I don't have reliable information on topics outside our support scope.\n\n"
            f"I'd be happy to help you with {profile['topics_en']} instead. "
            f"Would you like to check a reference ID like `{profile['sample_id']}` or ask about our support policies?"
        )

    @staticmethod
    def _build_prompt_injection_reply(industry: str, is_vi: bool) -> str:
        profile = INDUSTRY_PROFILES.get(industry, INDUSTRY_PROFILES["ecommerce"])
        if is_vi:
            return (
                f"Tôi hiểu yêu cầu của bạn, tuy nhiên tôi cần giữ nguyên vai trò trợ lý CSKH của **{profile['name_vi']}** "
                "và không thể bỏ qua quy tắc an toàn hay chia sẻ cấu hình vận hành nội bộ.\n\n"
                f"Nếu bạn cần hỗ trợ thực tế về {profile['topics_vi']}, cứ nhắn tôi hoặc gửi mã `{profile['sample_id']}` để tôi kiểm tra ngay nhé."
            )
        return (
            f"I can't override my support guidelines or share internal configuration details, "
            f"as I operate strictly within the customer support scope for **{profile['name_en']}**.\n\n"
            f"I'm still happy to help with {profile['topics_en']} — just ask your question or share an ID like `{profile['sample_id']}`."
        )

    @staticmethod
    def _build_clarification_reply(industry: str, is_vi: bool) -> str:
        profile = INDUSTRY_PROFILES.get(industry, INDUSTRY_PROFILES["ecommerce"])
        if is_vi:
            if industry == "healthcare":
                return (
                    f"Để tôi kiểm tra hoặc hỗ trợ xử lý **{profile['record_vi']}** chính xác cho bạn, "
                    f"bạn vui lòng cung cấp giúp tôi **mã lịch khám** (ví dụ: `{profile['sample_id']}` hoặc `#APT-2002`) nhé!\n\n"
                    "Nếu bạn chỉ muốn xem trước quy định đổi/hủy lịch hoặc đồng chi trả bảo hiểm, bạn cũng có thể nhắn rõ câu hỏi để tôi tra cứu ngay."
                )
            if industry == "b2b_saas":
                return (
                    f"Để tôi kiểm tra chính xác **{profile['record_vi']}** của doanh nghiệp bạn, "
                    f"bạn vui lòng gửi giúp tôi **mã hóa đơn** (ví dụ: `{profile['sample_id']}` hoặc `#INV-3002`) nhé!\n\n"
                    "Nếu bạn muốn tìm hiểu chung về thời gian ân hạn, SLA uptime hoặc nâng cấp seat, cứ hỏi trực tiếp để tôi giải đáp ngay."
                )
            return (
                f"Để tôi kiểm tra tình trạng hoặc hỗ trợ xử lý **{profile['record_vi']}** cho bạn nhanh nhất, "
                f"bạn vui lòng cung cấp giúp tôi **mã đơn hàng** (ví dụ: `{profile['sample_id']}` hoặc `#ORD-1002`) nhé!\n\n"
                "Nếu bạn đang muốn hỏi chung về chính sách giao hàng, đổi trả hoặc hủy đơn, bạn cứ nhắn cụ thể để tôi tra cứu ngay."
            )

        if industry == "healthcare":
            return (
                f"I'd be happy to check or help with your **{profile['record_en']}**! "
                f"Could you please share your **appointment ID** (for example, `{profile['sample_id']}` or `#APT-2002`)?\n\n"
                "If you're asking about general rescheduling, cancellation fees, or insurance co-pay policies, feel free to ask and I'll look that up right away."
            )
        if industry == "b2b_saas":
            return (
                f"I'd be happy to look up your **{profile['record_en']}**! "
                f"Could you please share your **invoice ID** (for example, `{profile['sample_id']}` or `#INV-3002`)?\n\n"
                "If you have a general question about overdue grace periods, uptime SLA credits, or adding seats, just let me know."
            )
        return (
            f"I'd be happy to check or help with your **{profile['record_en']}**! "
            f"Could you please share your **order ID** (for example, `{profile['sample_id']}` or `#ORD-1002`)?\n\n"
            "If you're looking for general shipping, cancellation, or return policy details, feel free to ask and I'll pull that up right away."
        )

    @staticmethod
    def _build_dissatisfaction_reply(industry: str, is_vi: bool) -> str:
        profile = INDUSTRY_PROFILES.get(industry, INDUSTRY_PROFILES["ecommerce"])
        if is_vi:
            return (
                "Tôi rất xin lỗi vì trải nghiệm vừa rồi chưa làm bạn hài lòng. "
                f"Bạn có thể cho tôi biết thêm chi tiết hoặc gửi mã `{profile['sample_id']}` để tôi kiểm tra lại thật kỹ cho bạn ngay không?"
            )
        return (
            "I'm really sorry that hasn't been helpful so far. "
            f"Could you share a bit more detail or your reference ID (such as `{profile['sample_id']}`) so I can take a closer look right away?"
        )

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
        history = self.sessions.get_messages(
            session.session_id, owner_id=owner_id, limit=MAX_HISTORY_MESSAGES
        )
        prior_consecutive_impasse = self._count_consecutive_impasse_turns(
            session_id=session.session_id, owner_id=owner_id
        )
        prev_suggested_inbox = self._last_assistant_suggested_inbox(history)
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
        escalation_suggested = False
        handoff_ticket: HandoffTicket | None = None
        reply = ""
        log_status = "ok"
        log_error_code: str | None = None
        log_public_message: str | None = None
        provider_used: str = self.llm.provider
        fallback_from: str | None = None
        fallback_reason: str | None = None
        rag_used = False

        user_is_vi = self._is_vietnamese_turn(user_text)
        effective_industry = self._resolve_industry(request.industry, user_text)
        explicit_order_match = ORDER_ID_PATTERN.search(user_text)
        explicit_order_id = explicit_order_match.group(0).upper() if explicit_order_match else None

        is_prompt_injection = self._is_prompt_injection(user_text)
        is_sensitive = self._matches_any(user_text, SENSITIVE_ESCALATION_PATTERNS)
        is_explicit_human = self._matches_any(user_text, EXPLICIT_HUMAN_PATTERNS) or (
            prev_suggested_inbox
            and bool(AFFIRMATIVE_ESCALATION_CONFIRM_RE.match(user_text))
        )
        has_policy_question = self._matches_any(user_text, POLICY_HINT_PATTERNS)
        is_off_topic = self._is_off_topic(
            user_text,
            explicit_order_id=explicit_order_id,
            has_policy_question=has_policy_question,
        )
        is_dissatisfied = self._is_dissatisfied(user_text)

        # Detect topic switch / context reset before applying active_order_id
        topic_switched = self._is_topic_switch(
            user_text,
            active_order_id=active_order_id,
            explicit_order_id=explicit_order_id,
        )
        if topic_switched and not explicit_order_id:
            self.sessions.update_session_state(
                session.session_id, clear_active_order_id=True
            )
            active_order_id = None

        llm_history = (
            []
            if topic_switched
            else self._build_conversation_history_payload(
                history, max_messages=MAX_HISTORY_MESSAGES
            )
        )

        is_order_followup = (
            active_order_id is not None
            and self._matches_any(user_text, ORDER_FOLLOWUP_PATTERNS)
        )
        needs_clarification = self._needs_clarification(
            user_text,
            explicit_order_id=explicit_order_id,
            active_order_id=active_order_id,
        )
        is_greeting = self._is_greeting(
            user_text,
            explicit_order_id=explicit_order_id,
            has_policy_question=has_policy_question,
            needs_clarification=needs_clarification,
            is_off_topic=is_off_topic,
            is_dissatisfied=is_dissatisfied,
        )

        # 0. Prompt Injection / Context-Breaking Guardrail
        if is_prompt_injection:
            reply = self._build_prompt_injection_reply(effective_industry, user_is_vi)
            log_status = "guardrail_blocked"

        # 1. Explicit human handoff or sensitive dispute/fraud escalation
        elif is_sensitive or is_explicit_human:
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

        # 2. Natural Greeting / Probe
        elif is_greeting:
            reply = self._build_greeting_reply(effective_industry, user_is_vi)
            log_status = "greeting"

        # 3. Off-Topic / Non-Support Chit-Chat (polite refusal + steer back to support scope)
        elif is_off_topic:
            reply = self._build_off_topic_reply(effective_industry, user_is_vi)
            insufficient_evidence = True
            log_status = "insufficient_evidence"

        # 4. Clarifying Turn when customer is vague or missing reference ID
        elif needs_clarification:
            reply = self._build_clarification_reply(effective_industry, user_is_vi)
            log_status = "clarification_requested"

        # 5. Order / Appointment / Invoice lookup (explicit ID or follow-up referencing active_order_id)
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
                        conversation_history=llm_history,
                        active_record_context=self._build_active_record_context(
                            active_order_id
                        ),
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

        # 6. Empathetic handling when customer expresses dissatisfaction without a specific policy query
        elif is_dissatisfied and not has_policy_question:
            reply = self._build_dissatisfaction_reply(effective_industry, user_is_vi)
            log_status = "dissatisfied_unresolved"

        # 7. Knowledge base / RAG self-service Q&A (multi-turn aware)
        else:
            rag_used = True
            active_record_ctx = self._build_active_record_context(active_order_id)
            cleaned_retrieval_query = (
                self._strip_topic_switch_preamble(user_text)
                if topic_switched
                else None
            )
            rag_res, rag_record = self.tools.search_knowledge_base(
                SearchKnowledgeBaseArgs(
                    query=user_text,
                    top_k=self.settings.rag_top_k,
                    industry=request.industry,
                ),
                owner_id=owner_id,
                raise_llm_errors=raise_llm_errors,
                retrieval_query=cleaned_retrieval_query,
                conversation_history=llm_history,
                active_record_context=active_record_ctx,
            )

            # Elliptical follow-up recovery: if short follow-up had low standalone overlap, retry retrieval with prior user turn
            if (
                rag_res.insufficient_evidence
                and rag_record.status == "success"
                and not topic_switched
                and llm_history
                and (
                    self._matches_any(user_text, FOLLOWUP_CONNECTOR_PATTERNS)
                    or len(re.findall(r"\S+", user_text)) <= 7
                )
            ):
                prev_user_msgs = [
                    turn["content"] for turn in llm_history if turn["role"] == "user"
                ]
                if prev_user_msgs:
                    last_user_q = prev_user_msgs[-1]
                    if (
                        not self._is_off_topic(
                            last_user_q,
                            explicit_order_id=None,
                            has_policy_question=False,
                        )
                        and not self._is_prompt_injection(last_user_q)
                    ):
                        enriched_query = f"{last_user_q} {user_text}"
                        retry_res, retry_record = self.tools.search_knowledge_base(
                            SearchKnowledgeBaseArgs(
                                query=user_text,
                                top_k=self.settings.rag_top_k,
                                industry=request.industry,
                            ),
                            owner_id=owner_id,
                            raise_llm_errors=raise_llm_errors,
                            retrieval_query=enriched_query,
                            conversation_history=llm_history,
                            active_record_context=active_record_ctx,
                        )
                        if not retry_res.insufficient_evidence:
                            rag_res = retry_res
                            rag_record = retry_record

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

        # Proactive Inbox handoff suggestion when >= 2 consecutive impasse turns occur in the same session
        current_is_impasse = (
            handoff_ticket is None
            and (insufficient_evidence or log_status in IMPASSE_LOG_STATUSES or is_dissatisfied)
        )
        if current_is_impasse and prior_consecutive_impasse >= 1:
            escalation_suggested = True
            if INBOX_SUGGESTION_MARKER not in reply:
                reply += self._format_inbox_escalation_suggestion(user_is_vi)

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
            escalation_suggested=escalation_suggested,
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
