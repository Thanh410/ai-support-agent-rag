from __future__ import annotations

import json
import uuid

from app.db import Database, utc_now_iso
from app.schemas.chat import HandoffTicket
from app.schemas.documents import Citation
from app.schemas.logs import RequestLogEntry, RequestLogListResponse
from app.schemas.sessions import (
    MessageRecord,
    SessionDetailResponse,
    SessionListResponse,
    SessionSummary,
)
from app.schemas.tools import ToolCallRecord


class SessionAccessDeniedError(Exception):
    """Raised when a client attempts to read or write another client's session."""


class SessionNotFoundError(Exception):
    """Raised when a referenced session does not exist."""


class SessionService:
    """Multi-turn session persistence, handoff tickets, and structured request logs."""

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
        return SessionSummary(
            session_id=row["session_id"],
            title=row["title"],
            active_order_id=row["active_order_id"],
            status=row["status"],
            message_count=int(msg_count),
            handoff_count=int(handoff_count),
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

        messages = [
            MessageRecord(
                id=m["id"],
                session_id=m["session_id"],
                role=m["role"],
                content=m["content"],
                citations=[Citation(**c) for c in json.loads(m["citations_json"])],
                tool_calls=[ToolCallRecord(**t) for t in json.loads(m["tool_calls_json"])],
                insufficient_evidence=bool(m["insufficient_evidence"]),
                handoff=HandoffTicket(**json.loads(m["handoff_json"]))
                if m["handoff_json"]
                else None,
                request_id=m["request_id"],
                created_at=m["created_at"],
            )
            for m in msg_rows
        ]
        tickets = [
            HandoffTicket(
                ticket_id=t["ticket_id"],
                session_id=t["session_id"],
                reason=t["reason"],
                summary=t["summary"],
                status=t["status"],
                priority=t["priority"],
                created_at=t["created_at"],
            )
            for t in ticket_rows
        ]
        return SessionDetailResponse(
            session=summary, messages=messages, handoff_tickets=tickets
        )

    def update_session_state(
        self,
        session_id: str,
        *,
        active_order_id: str | None = None,
        status: str | None = None,
        title_if_default: str | None = None,
    ) -> None:
        now = utc_now_iso()
        with self.db.connection() as conn:
            if active_order_id is not None:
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
    ) -> MessageRecord:
        msg_id = f"msg_{uuid.uuid4().hex[:12]}"
        now = utc_now_iso()
        citations_list = citations or []
        tool_calls_list = tool_calls or []

        with self.db.connection() as conn:
            conn.execute(
                """
                INSERT INTO messages (
                    id, session_id, role, content, citations_json, tool_calls_json,
                    insufficient_evidence, handoff_json, request_id, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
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
                    now,
                ),
            )
            conn.execute(
                "UPDATE sessions SET updated_at = ? WHERE session_id = ?",
                (now, session_id),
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
            created_at=now,
        )

    def create_handoff_ticket(
        self,
        session_id: str,
        reason: str,
        summary: str,
        priority: str = "normal",
    ) -> HandoffTicket:
        ticket_id = f"HND-{uuid.uuid4().hex[:6].upper()}"
        now = utc_now_iso()
        with self.db.connection() as conn:
            conn.execute(
                """
                INSERT INTO handoff_tickets (
                    ticket_id, session_id, reason, summary, status, priority, created_at
                ) VALUES (?, ?, ?, ?, 'open', ?, ?)
                """,
                (ticket_id, session_id, reason, summary, priority, now),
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
            created_at=now,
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
