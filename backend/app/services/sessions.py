from __future__ import annotations

import json
import logging
from typing import Literal
import uuid

from app.db import Database, utc_now_iso
from app.schemas.chat import HandoffListResponse, HandoffTicket, XRayTrace
from app.schemas.documents import Citation
from app.schemas.logs import RequestLogEntry, RequestLogListResponse
from app.schemas.sessions import (
    HandoffActionResponse,
    MessageRecord,
    SessionDetailResponse,
    SessionFeedbackRecord,
    SessionListResponse,
    SessionSummary,
)
from app.schemas.tools import ToolCallRecord

logger = logging.getLogger("support_agent.handoffs")


class SessionAccessDeniedError(Exception):
    """Raised when a client attempts to read or write another client's session."""


class SessionNotFoundError(Exception):
    """Raised when a referenced session does not exist."""


class HandoffNotFoundError(Exception):
    """Raised when a referenced handoff ticket does not exist."""


class HandoffAlreadyProcessedError(Exception):
    """Raised when a handoff ticket is no longer in an approvable state."""


class SessionService:
    """Multi-turn session persistence, handoff tickets, and structured request logs."""

    _APPROVABLE_HANDOFF_STATUSES = ("open", "pending")

    def __init__(self, db: Database) -> None:
        self.db = db

    def create_session(
        self,
        *,
        owner_id: str,
        title: str | None = None,
        session_id: str | None = None,
    ) -> SessionSummary:
        sid = session_id.strip() if session_id and session_id.strip() else f"sess_{uuid.uuid4().hex[:10]}"
        clean_title = (title or "New Support Session").strip()[:120]
        now = utc_now_iso()

        with self.db.connection() as conn:
            existing = conn.execute(
                "SELECT * FROM sessions WHERE session_id = ?", (sid,)
            ).fetchone()
            if existing is not None:
                if existing["owner_id"] != owner_id:
                    raise SessionAccessDeniedError(
                        f"Access denied to session '{sid}'."
                    )
                return self._row_to_summary(conn, existing)

            conn.execute(
                """
                INSERT INTO sessions (session_id, owner_id, title, active_order_id, status, created_at, updated_at)
                VALUES (?, ?, ?, NULL, 'active', ?, ?)
                """,
                (sid, owner_id, clean_title, now, now),
            )
            row = conn.execute(
                "SELECT * FROM sessions WHERE session_id = ?", (sid,)
            ).fetchone()
            return self._row_to_summary(conn, row)

    def get_or_create_session(
        self,
        *,
        owner_id: str,
        session_id: str | None = None,
        first_message: str | None = None,
    ) -> SessionSummary:
        if session_id and session_id.strip():
            sid = session_id.strip()
            with self.db.connection() as conn:
                row = conn.execute(
                    "SELECT * FROM sessions WHERE session_id = ?", (sid,)
                ).fetchone()
                if row is not None:
                    if row["owner_id"] != owner_id:
                        raise SessionAccessDeniedError(
                            f"Access denied to session '{sid}'."
                        )
                    return self._row_to_summary(conn, row)
            title = self._derive_title(first_message)
            return self.create_session(owner_id=owner_id, title=title, session_id=sid)

        title = self._derive_title(first_message)
        return self.create_session(owner_id=owner_id, title=title)

    def verify_session_access(self, session_id: str | None, *, owner_id: str) -> None:
        """Raise SessionAccessDeniedError if session_id exists and belongs to another principal."""
        if not session_id or not session_id.strip():
            return
        sid = session_id.strip()
        with self.db.connection() as conn:
            row = conn.execute(
                "SELECT owner_id FROM sessions WHERE session_id = ?", (sid,)
            ).fetchone()
            if row is not None and row["owner_id"] != owner_id:
                raise SessionAccessDeniedError(
                    f"Access denied to session '{sid}'."
                )

    @staticmethod
    def _derive_title(message: str | None) -> str:
        if not message:
            return "New Support Session"
        compact = " ".join(message.strip().split())
        if len(compact) <= 48:
            return compact
        return compact[:45].rstrip() + "..."

    def _row_to_summary(self, conn, row) -> SessionSummary:
        msg_count = conn.execute(
            "SELECT COUNT(*) FROM messages WHERE session_id = ?",
            (row["session_id"],),
        ).fetchone()[0]
        handoff_count = conn.execute(
            "SELECT COUNT(*) FROM handoff_tickets WHERE session_id = ?",
            (row["session_id"],),
        ).fetchone()[0]
        fb_row = conn.execute(
            """
            SELECT rating FROM session_feedback
            WHERE session_id = ?
            ORDER BY created_at DESC, rowid DESC
            LIMIT 1
            """,
            (row["session_id"],),
        ).fetchone()
        latest_feedback = fb_row["rating"] if fb_row is not None else None
        return SessionSummary(
            session_id=row["session_id"],
            title=row["title"],
            active_order_id=row["active_order_id"],
            status=row["status"],
            message_count=int(msg_count),
            handoff_count=int(handoff_count),
            latest_feedback=latest_feedback,
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    def list_sessions(self, *, owner_id: str) -> SessionListResponse:
        with self.db.connection() as conn:
            rows = conn.execute(
                """
                SELECT * FROM sessions
                WHERE owner_id = ?
                ORDER BY updated_at DESC, created_at DESC
                """,
                (owner_id,),
            ).fetchall()
            summaries = [self._row_to_summary(conn, r) for r in rows]
        return SessionListResponse(sessions=summaries)

    def get_session_detail(
        self, session_id: str, *, owner_id: str
    ) -> SessionDetailResponse | None:
        with self.db.connection() as conn:
            row = conn.execute(
                "SELECT * FROM sessions WHERE session_id = ?", (session_id,)
            ).fetchone()
            if row is None:
                return None
            if row["owner_id"] != owner_id:
                raise SessionAccessDeniedError(
                    f"Access denied to session '{session_id}'."
                )

            summary = self._row_to_summary(conn, row)
            msg_rows = conn.execute(
                """
                SELECT * FROM messages
                WHERE session_id = ?
                ORDER BY created_at ASC, rowid ASC
                """,
                (session_id,),
            ).fetchall()
            ticket_rows = conn.execute(
                """
                SELECT * FROM handoff_tickets
                WHERE session_id = ?
                ORDER BY created_at DESC
                """,
                (session_id,),
            ).fetchall()
            feedback_rows = conn.execute(
                """
                SELECT id, session_id, message_id, rating, comment, created_at
                FROM session_feedback
                WHERE session_id = ? AND owner_id = ?
                ORDER BY created_at ASC, rowid ASC
                """,
                (session_id, owner_id),
            ).fetchall()

        messages = []
        for m in msg_rows:
            raw_xray = m["xray_trace_json"] if "xray_trace_json" in m.keys() else None
            xray_obj: XRayTrace | None = None
            if raw_xray:
                try:
                    xray_obj = XRayTrace(**json.loads(raw_xray))
                except Exception:
                    xray_obj = None
            messages.append(
                MessageRecord(
                    id=m["id"],
                    session_id=m["session_id"],
                    role=m["role"],
                    content=m["content"],
                    citations=[Citation(**c) for c in json.loads(m["citations_json"])],
                    tool_calls=[
                        ToolCallRecord(**t) for t in json.loads(m["tool_calls_json"])
                    ],
                    insufficient_evidence=bool(m["insufficient_evidence"]),
                    handoff=HandoffTicket(**json.loads(m["handoff_json"]))
                    if m["handoff_json"]
                    else None,
                    request_id=m["request_id"],
                    provider_used=xray_obj.provider_used if xray_obj else None,
                    fallback_from=xray_obj.fallback_from if xray_obj else None,
                    fallback_reason=xray_obj.fallback_reason if xray_obj else None,
                    xray_trace=xray_obj,
                    created_at=m["created_at"],
                )
            )
        tickets = [self._row_to_handoff_ticket(t, row) for t in ticket_rows]
        feedback = [
            SessionFeedbackRecord(
                id=f["id"],
                session_id=f["session_id"],
                message_id=f["message_id"],
                rating=f["rating"],
                comment=f["comment"],
                created_at=f["created_at"],
            )
            for f in feedback_rows
        ]
        return SessionDetailResponse(
            session=summary,
            messages=messages,
            handoff_tickets=tickets,
            feedback=feedback,
        )

    def get_messages(
        self,
        session_id: str,
        *,
        owner_id: str,
        limit: int = 12,
    ) -> list[MessageRecord]:
        """Return the most recent `limit` messages for a session (chronological, owner-isolated)."""
        safe_limit = max(1, min(int(limit), 50))
        with self.db.connection() as conn:
            sess_row = conn.execute(
                "SELECT owner_id FROM sessions WHERE session_id = ?", (session_id,)
            ).fetchone()
            if sess_row is None:
                return []
            if sess_row["owner_id"] != owner_id:
                raise SessionAccessDeniedError(
                    f"Access denied to session '{session_id}'."
                )
            msg_rows = conn.execute(
                """
                SELECT * FROM messages
                WHERE session_id = ?
                ORDER BY created_at DESC, rowid DESC
                LIMIT ?
                """,
                (session_id, safe_limit),
            ).fetchall()

        messages: list[MessageRecord] = []
        for m in reversed(msg_rows):
            raw_xray = m["xray_trace_json"] if "xray_trace_json" in m.keys() else None
            xray_obj: XRayTrace | None = None
            if raw_xray:
                try:
                    xray_obj = XRayTrace(**json.loads(raw_xray))
                except Exception:
                    xray_obj = None
            messages.append(
                MessageRecord(
                    id=m["id"],
                    session_id=m["session_id"],
                    role=m["role"],
                    content=m["content"],
                    citations=[Citation(**c) for c in json.loads(m["citations_json"])],
                    tool_calls=[
                        ToolCallRecord(**t) for t in json.loads(m["tool_calls_json"])
                    ],
                    insufficient_evidence=bool(m["insufficient_evidence"]),
                    handoff=HandoffTicket(**json.loads(m["handoff_json"]))
                    if m["handoff_json"]
                    else None,
                    request_id=m["request_id"],
                    provider_used=xray_obj.provider_used if xray_obj else None,
                    fallback_from=xray_obj.fallback_from if xray_obj else None,
                    fallback_reason=xray_obj.fallback_reason if xray_obj else None,
                    xray_trace=xray_obj,
                    created_at=m["created_at"],
                )
            )
        return messages

    def submit_feedback(
        self,
        *,
        session_id: str,
        owner_id: str,
        rating: Literal["up", "down"],
        comment: str | None = None,
        message_id: str | None = None,
    ) -> SessionFeedbackRecord:
        cleaned_comment = comment.strip() if comment and comment.strip() else None
        cleaned_msg_id = message_id.strip() if message_id and message_id.strip() else None
        now = utc_now_iso()

        with self.db.connection() as conn:
            sess_row = conn.execute(
                "SELECT owner_id FROM sessions WHERE session_id = ?",
                (session_id,),
            ).fetchone()
            if sess_row is None:
                raise SessionNotFoundError(f"Session '{session_id}' not found.")
            if sess_row["owner_id"] != owner_id:
                raise SessionAccessDeniedError(
                    f"Access denied to session '{session_id}'."
                )

            existing = None
            if cleaned_msg_id:
                existing = conn.execute(
                    """
                    SELECT id FROM session_feedback
                    WHERE session_id = ? AND owner_id = ? AND message_id = ?
                    """,
                    (session_id, owner_id, cleaned_msg_id),
                ).fetchone()

            if existing is not None:
                fb_id = existing["id"]
                conn.execute(
                    """
                    UPDATE session_feedback
                    SET rating = ?, comment = ?, created_at = ?
                    WHERE id = ?
                    """,
                    (rating, cleaned_comment, now, fb_id),
                )
            else:
                fb_id = f"fb_{uuid.uuid4().hex[:12]}"
                conn.execute(
                    """
                    INSERT INTO session_feedback (
                        id, session_id, owner_id, message_id, rating, comment, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (fb_id, session_id, owner_id, cleaned_msg_id, rating, cleaned_comment, now),
                )

        return SessionFeedbackRecord(
            id=fb_id,
            session_id=session_id,
            message_id=cleaned_msg_id,
            rating=rating,
            comment=cleaned_comment,
            created_at=now,
        )

    def get_handoff_ticket_for_owner(
        self, *, ticket_id: str, owner_id: str
    ) -> HandoffTicket:
        with self.db.connection() as conn:
            row = conn.execute(
                """
                SELECT ht.*, s.owner_id AS session_owner_id, s.title AS session_title,
                       s.active_order_id AS session_active_order_id
                FROM handoff_tickets ht
                JOIN sessions s ON s.session_id = ht.session_id
                WHERE ht.ticket_id = ?
                """,
                (ticket_id,),
            ).fetchone()
            if row is None:
                raise HandoffNotFoundError(f"Handoff ticket '{ticket_id}' not found.")
            if row["session_owner_id"] != owner_id:
                raise SessionAccessDeniedError(
                    f"Access denied to handoff ticket '{ticket_id}'."
                )
        ticket = self._row_to_handoff_ticket(row)
        if not ticket.order_ref and row["session_active_order_id"]:
            ticket.order_ref = row["session_active_order_id"]
        return ticket

    @staticmethod
    def _row_to_handoff_ticket(row, session_row=None) -> HandoffTicket:
        raw_cites = row["draft_citations_json"] if "draft_citations_json" in row.keys() else "[]"
        try:
            parsed_cites = [Citation(**c) for c in json.loads(raw_cites or "[]")]
        except Exception:
            parsed_cites = []
        order_ref = row["order_ref"] if "order_ref" in row.keys() else None
        if not order_ref and session_row is not None and "active_order_id" in session_row.keys():
            order_ref = session_row["active_order_id"]
        session_title = None
        if "session_title" in row.keys():
            session_title = row["session_title"]
        elif session_row is not None and "title" in session_row.keys():
            session_title = session_row["title"]
        return HandoffTicket(
            ticket_id=row["ticket_id"],
            session_id=row["session_id"],
            reason=row["reason"],
            summary=row["summary"],
            status=row["status"],
            priority=row["priority"],
            ai_draft_reply=row["ai_draft_reply"] if "ai_draft_reply" in row.keys() else "",
            draft_citations=parsed_cites,
            approved_reply=row["approved_reply"] if "approved_reply" in row.keys() else None,
            resolved_at=row["resolved_at"] if "resolved_at" in row.keys() else None,
            order_ref=order_ref,
            session_title=session_title,
            created_at=row["created_at"],
        )

    def update_session_state(
        self,
        session_id: str,
        *,
        active_order_id: str | None = None,
        clear_active_order_id: bool = False,
        status: str | None = None,
        title_if_default: str | None = None,
    ) -> None:
        now = utc_now_iso()
        with self.db.connection() as conn:
            if clear_active_order_id:
                conn.execute(
                    "UPDATE sessions SET active_order_id = NULL, updated_at = ? WHERE session_id = ?",
                    (now, session_id),
                )
            elif active_order_id is not None:
                conn.execute(
                    "UPDATE sessions SET active_order_id = ?, updated_at = ? WHERE session_id = ?",
                    (active_order_id, now, session_id),
                )
            if status is not None:
                conn.execute(
                    "UPDATE sessions SET status = ?, updated_at = ? WHERE session_id = ?",
                    (status, now, session_id),
                )
            if title_if_default is not None:
                conn.execute(
                    """
                    UPDATE sessions
                    SET title = ?, updated_at = ?
                    WHERE session_id = ? AND title = 'New Support Session'
                    """,
                    (self._derive_title(title_if_default), now, session_id),
                )

    def _insert_message(
        self,
        conn,
        *,
        session_id: str,
        role: str,
        content: str,
        citations: list[Citation] | None = None,
        tool_calls: list[ToolCallRecord] | None = None,
        insufficient_evidence: bool = False,
        handoff: HandoffTicket | None = None,
        request_id: str | None = None,
        xray_trace: XRayTrace | None = None,
        now: str | None = None,
    ) -> MessageRecord:
        msg_id = f"msg_{uuid.uuid4().hex[:12]}"
        created_at = now or utc_now_iso()
        citations_list = citations or []
        tool_calls_list = tool_calls or []

        conn.execute(
            """
            INSERT INTO messages (
                id, session_id, role, content, citations_json, tool_calls_json,
                insufficient_evidence, handoff_json, request_id, xray_trace_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                msg_id,
                session_id,
                role,
                content,
                json.dumps([c.model_dump() for c in citations_list]),
                json.dumps([t.model_dump() for t in tool_calls_list]),
                1 if insufficient_evidence else 0,
                json.dumps(handoff.model_dump()) if handoff else None,
                request_id,
                json.dumps(xray_trace.model_dump()) if xray_trace else None,
                created_at,
            ),
        )
        conn.execute(
            "UPDATE sessions SET updated_at = ? WHERE session_id = ?",
            (created_at, session_id),
        )

        return MessageRecord(
            id=msg_id,
            session_id=session_id,
            role=role,
            content=content,
            citations=citations_list,
            tool_calls=tool_calls_list,
            insufficient_evidence=insufficient_evidence,
            handoff=handoff,
            request_id=request_id,
            provider_used=xray_trace.provider_used if xray_trace else None,
            fallback_from=xray_trace.fallback_from if xray_trace else None,
            fallback_reason=xray_trace.fallback_reason if xray_trace else None,
            xray_trace=xray_trace,
            created_at=created_at,
        )

    def append_message(
        self,
        session_id: str,
        role: str,
        content: str,
        *,
        citations: list[Citation] | None = None,
        tool_calls: list[ToolCallRecord] | None = None,
        insufficient_evidence: bool = False,
        handoff: HandoffTicket | None = None,
        request_id: str | None = None,
        xray_trace: XRayTrace | None = None,
    ) -> MessageRecord:
        with self.db.connection() as conn:
            return self._insert_message(
                conn,
                session_id=session_id,
                role=role,
                content=content,
                citations=citations,
                tool_calls=tool_calls,
                insufficient_evidence=insufficient_evidence,
                handoff=handoff,
                request_id=request_id,
                xray_trace=xray_trace,
            )

    def create_handoff_ticket(
        self,
        session_id: str,
        reason: str,
        summary: str,
        priority: str = "medium",
        *,
        ai_draft_reply: str = "",
        draft_citations: list[Citation] | None = None,
        order_ref: str | None = None,
    ) -> HandoffTicket:
        ticket_id = f"HND-{uuid.uuid4().hex[:6].upper()}"
        now = utc_now_iso()
        cites_list = draft_citations or []
        with self.db.connection() as conn:
            sess_row = conn.execute(
                "SELECT title, active_order_id FROM sessions WHERE session_id = ?",
                (session_id,),
            ).fetchone()
            resolved_order_ref = order_ref or (
                sess_row["active_order_id"] if sess_row is not None else None
            )
            session_title = sess_row["title"] if sess_row is not None else None
            conn.execute(
                """
                INSERT INTO handoff_tickets (
                    ticket_id, session_id, reason, summary, status, priority,
                    ai_draft_reply, draft_citations_json, approved_reply,
                    resolved_at, order_ref, created_at
                ) VALUES (?, ?, ?, ?, 'open', ?, ?, ?, NULL, NULL, ?, ?)
                """,
                (
                    ticket_id,
                    session_id,
                    reason,
                    summary,
                    priority,
                    ai_draft_reply,
                    json.dumps([c.model_dump() for c in cites_list]),
                    resolved_order_ref,
                    now,
                ),
            )
            conn.execute(
                "UPDATE sessions SET status = 'handed_off', updated_at = ? WHERE session_id = ?",
                (now, session_id),
            )

        return HandoffTicket(
            ticket_id=ticket_id,
            session_id=session_id,
            reason=reason,
            summary=summary,
            status="open",
            priority=priority,
            ai_draft_reply=ai_draft_reply,
            draft_citations=cites_list,
            approved_reply=None,
            resolved_at=None,
            order_ref=resolved_order_ref,
            session_title=session_title,
            created_at=now,
        )

    def list_handoffs(
        self, *, owner_id: str, status: str | None = None
    ) -> HandoffListResponse:
        with self.db.connection() as conn:
            pending_count = conn.execute(
                """
                SELECT COUNT(*)
                FROM handoff_tickets ht
                JOIN sessions s ON s.session_id = ht.session_id
                WHERE s.owner_id = ? AND ht.status IN ('open', 'pending')
                """,
                (owner_id,),
            ).fetchone()[0]
            resolved_count = conn.execute(
                """
                SELECT COUNT(*)
                FROM handoff_tickets ht
                JOIN sessions s ON s.session_id = ht.session_id
                WHERE s.owner_id = ? AND ht.status = 'resolved'
                """,
                (owner_id,),
            ).fetchone()[0]

            normalized_status = (status or "").strip().lower()
            if normalized_status in {"pending", "open"}:
                rows = conn.execute(
                    """
                    SELECT ht.*, s.title AS session_title, s.active_order_id AS session_active_order_id
                    FROM handoff_tickets ht
                    JOIN sessions s ON s.session_id = ht.session_id
                    WHERE s.owner_id = ? AND ht.status IN ('open', 'pending')
                    ORDER BY ht.created_at DESC, ht.rowid DESC
                    """,
                    (owner_id,),
                ).fetchall()
            elif normalized_status == "resolved":
                rows = conn.execute(
                    """
                    SELECT ht.*, s.title AS session_title, s.active_order_id AS session_active_order_id
                    FROM handoff_tickets ht
                    JOIN sessions s ON s.session_id = ht.session_id
                    WHERE s.owner_id = ? AND ht.status = 'resolved'
                    ORDER BY ht.resolved_at DESC, ht.created_at DESC
                    """,
                    (owner_id,),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT ht.*, s.title AS session_title, s.active_order_id AS session_active_order_id
                    FROM handoff_tickets ht
                    JOIN sessions s ON s.session_id = ht.session_id
                    WHERE s.owner_id = ?
                    ORDER BY ht.created_at DESC, ht.rowid DESC
                    """,
                    (owner_id,),
                ).fetchall()

        tickets: list[HandoffTicket] = []
        for r in rows:
            ticket = self._row_to_handoff_ticket(r)
            if not ticket.order_ref and r["session_active_order_id"]:
                ticket.order_ref = r["session_active_order_id"]
            tickets.append(ticket)

        return HandoffListResponse(
            tickets=tickets,
            total=len(tickets),
            pending_count=int(pending_count),
            resolved_count=int(resolved_count),
        )

    def approve_handoff_ticket(
        self, *, ticket_id: str, reply_text: str, owner_id: str
    ) -> HandoffActionResponse:
        cleaned_reply = reply_text.strip()
        if not cleaned_reply:
            raise ValueError("reply_text must not be empty.")

        now = utc_now_iso()
        request_id = f"req_{uuid.uuid4().hex[:12]}"

        with self.db.connection() as conn:
            row = conn.execute(
                """
                SELECT ht.*, s.owner_id AS session_owner_id, s.title AS session_title,
                       s.active_order_id AS session_active_order_id
                FROM handoff_tickets ht
                JOIN sessions s ON s.session_id = ht.session_id
                WHERE ht.ticket_id = ?
                """,
                (ticket_id,),
            ).fetchone()
            if row is None:
                raise HandoffNotFoundError(f"Handoff ticket '{ticket_id}' not found.")
            if row["session_owner_id"] != owner_id:
                raise SessionAccessDeniedError(
                    f"Access denied to handoff ticket '{ticket_id}'."
                )

            current_status = (row["status"] or "").strip().lower()
            if current_status not in self._APPROVABLE_HANDOFF_STATUSES:
                raise HandoffAlreadyProcessedError(
                    f"Handoff ticket '{ticket_id}' is already '{row['status']}' and cannot be approved again."
                )

            existing_ticket = self._row_to_handoff_ticket(row)
            session_id = row["session_id"]

            cursor = conn.execute(
                """
                UPDATE handoff_tickets
                SET status = 'resolved', approved_reply = ?, resolved_at = ?
                WHERE ticket_id = ? AND LOWER(TRIM(status)) IN ('open', 'pending')
                """,
                (cleaned_reply, now, ticket_id),
            )
            if cursor.rowcount != 1:
                raise HandoffAlreadyProcessedError(
                    f"Handoff ticket '{ticket_id}' has already been processed."
                )

            conn.execute(
                "UPDATE sessions SET status = 'resolved', updated_at = ? WHERE session_id = ?",
                (now, session_id),
            )
            appended_msg = self._insert_message(
                conn,
                session_id=session_id,
                role="human_agent",
                content=cleaned_reply,
                citations=existing_ticket.draft_citations,
                request_id=request_id,
                now=now,
            )
            updated_row = conn.execute(
                """
                SELECT ht.*, s.title AS session_title, s.active_order_id AS session_active_order_id
                FROM handoff_tickets ht
                JOIN sessions s ON s.session_id = ht.session_id
                WHERE ht.ticket_id = ?
                """,
                (ticket_id,),
            ).fetchone()

        updated_ticket = self._row_to_handoff_ticket(updated_row)
        if not updated_ticket.order_ref and updated_row["session_active_order_id"]:
            updated_ticket.order_ref = updated_row["session_active_order_id"]

        self.record_request_log(
            owner_id=owner_id,
            request_id=request_id,
            session_id=session_id,
            endpoint=f"/api/handoffs/{ticket_id}/approve",
            input_message=f"[HITL Approve] {ticket_id}",
            tool_calls=[],
            handoff_triggered=False,
            handoff_ticket_id=ticket_id,
            insufficient_evidence=False,
            status="handoff_approved",
            error_code=None,
            public_message=None,
            latency_ms=1.0,
        )

        logger.info(
            json.dumps(
                {
                    "event": "handoff_ticket_approved",
                    "request_id": request_id,
                    "ticket_id": ticket_id,
                    "session_id": session_id,
                    "owner_id": owner_id,
                    "reply_length": len(cleaned_reply),
                    "resolved_at": now,
                }
            )
        )

        return HandoffActionResponse(
            ticket=updated_ticket,
            appended_message=appended_msg,
        )

    def resolve_handoff_ticket(
        self, *, ticket_id: str, owner_id: str
    ) -> HandoffActionResponse:
        now = utc_now_iso()
        request_id = f"req_{uuid.uuid4().hex[:12]}"

        with self.db.connection() as conn:
            row = conn.execute(
                """
                SELECT ht.*, s.owner_id AS session_owner_id, s.title AS session_title,
                       s.active_order_id AS session_active_order_id
                FROM handoff_tickets ht
                JOIN sessions s ON s.session_id = ht.session_id
                WHERE ht.ticket_id = ?
                """,
                (ticket_id,),
            ).fetchone()
            if row is None:
                raise HandoffNotFoundError(f"Handoff ticket '{ticket_id}' not found.")
            if row["session_owner_id"] != owner_id:
                raise SessionAccessDeniedError(
                    f"Access denied to handoff ticket '{ticket_id}'."
                )

            session_id = row["session_id"]
            conn.execute(
                """
                UPDATE handoff_tickets
                SET status = 'resolved', resolved_at = ?
                WHERE ticket_id = ?
                """,
                (now, ticket_id),
            )
            conn.execute(
                "UPDATE sessions SET status = 'resolved', updated_at = ? WHERE session_id = ?",
                (now, session_id),
            )
            updated_row = conn.execute(
                """
                SELECT ht.*, s.title AS session_title, s.active_order_id AS session_active_order_id
                FROM handoff_tickets ht
                JOIN sessions s ON s.session_id = ht.session_id
                WHERE ht.ticket_id = ?
                """,
                (ticket_id,),
            ).fetchone()

        updated_ticket = self._row_to_handoff_ticket(updated_row)
        if not updated_ticket.order_ref and updated_row["session_active_order_id"]:
            updated_ticket.order_ref = updated_row["session_active_order_id"]

        logger.info(
            json.dumps(
                {
                    "event": "handoff_ticket_resolved",
                    "request_id": request_id,
                    "ticket_id": ticket_id,
                    "session_id": session_id,
                    "owner_id": owner_id,
                    "resolved_at": now,
                }
            )
        )

        return HandoffActionResponse(
            ticket=updated_ticket,
            appended_message=None,
        )

    def record_request_log(
        self,
        *,
        owner_id: str,
        request_id: str,
        session_id: str | None,
        endpoint: str,
        input_message: str | None,
        tool_calls: list[ToolCallRecord],
        handoff_triggered: bool,
        handoff_ticket_id: str | None,
        insufficient_evidence: bool,
        status: str,
        error_code: str | None,
        public_message: str | None,
        latency_ms: float,
    ) -> RequestLogEntry:
        log_id = f"log_{uuid.uuid4().hex[:12]}"
        now = utc_now_iso()
        with self.db.connection() as conn:
            conn.execute(
                """
                INSERT INTO request_logs (
                    id, request_id, session_id, owner_id, endpoint, input_message, tool_calls_json,
                    handoff_triggered, handoff_ticket_id, insufficient_evidence,
                    status, error_code, public_message, error_message, latency_ms, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, ?, ?)
                """,
                (
                    log_id,
                    request_id,
                    session_id,
                    owner_id,
                    endpoint,
                    input_message,
                    json.dumps([t.model_dump() for t in tool_calls]),
                    1 if handoff_triggered else 0,
                    handoff_ticket_id,
                    1 if insufficient_evidence else 0,
                    status,
                    error_code,
                    public_message,
                    round(latency_ms, 2),
                    now,
                ),
            )

        return RequestLogEntry(
            id=log_id,
            request_id=request_id,
            session_id=session_id,
            endpoint=endpoint,
            input_message=input_message,
            tool_calls=tool_calls,
            handoff_triggered=handoff_triggered,
            handoff_ticket_id=handoff_ticket_id,
            insufficient_evidence=insufficient_evidence,
            status=status,
            error_code=error_code,
            public_message=public_message,
            latency_ms=round(latency_ms, 2),
            created_at=now,
        )

    def get_logs(
        self,
        *,
        owner_id: str,
        session_id: str | None = None,
        limit: int = 100,
    ) -> RequestLogListResponse:
        with self.db.connection() as conn:
            if session_id:
                sess_row = conn.execute(
                    "SELECT owner_id FROM sessions WHERE session_id = ?",
                    (session_id,),
                ).fetchone()
                if sess_row is None:
                    raise SessionNotFoundError(f"Session '{session_id}' not found.")
                if sess_row["owner_id"] != owner_id:
                    raise SessionAccessDeniedError(
                        f"Access denied to session '{session_id}'."
                    )
                rows = conn.execute(
                    """
                    SELECT * FROM request_logs
                    WHERE session_id = ? AND owner_id = ?
                    ORDER BY created_at DESC, rowid DESC
                    LIMIT ?
                    """,
                    (session_id, owner_id, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT * FROM request_logs
                    WHERE owner_id = ?
                    ORDER BY created_at DESC, rowid DESC
                    LIMIT ?
                    """,
                    (owner_id, limit),
                ).fetchall()

        entries = [
            RequestLogEntry(
                id=r["id"],
                request_id=r["request_id"],
                session_id=r["session_id"],
                endpoint=r["endpoint"],
                input_message=r["input_message"],
                tool_calls=[ToolCallRecord(**t) for t in json.loads(r["tool_calls_json"])],
                handoff_triggered=bool(r["handoff_triggered"]),
                handoff_ticket_id=r["handoff_ticket_id"],
                insufficient_evidence=bool(r["insufficient_evidence"]),
                status=r["status"],
                error_code=r["error_code"],
                public_message=r["public_message"],
                latency_ms=r["latency_ms"],
                created_at=r["created_at"],
            )
            for r in rows
        ]
        return RequestLogListResponse(logs=entries, total=len(entries))
