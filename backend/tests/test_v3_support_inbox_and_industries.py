from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import logging
import sqlite3
from pathlib import Path

import pytest

from app.db import Database
from app.services.eval_service import (
    GPT4O_MINI_INPUT_PER_1M,
    GPT4O_MINI_OUTPUT_PER_1M,
    calculate_cost_per_1k_chats,
)
from app.services.sessions import HandoffAlreadyProcessedError


# ---------------------------------------------------------------------------
# 1. Support Inbox (HITL) — Draft Generation, Approve, Resolve & Isolation
# ---------------------------------------------------------------------------


def test_handoff_generates_ai_draft_and_approve_pushes_human_agent_message(
    client, caplog
):
    # Trigger handoff with policy-relevant context so RAG populates draft_citations
    chat_resp = client.post(
        "/api/chat",
        json={
            "message": (
                "My order ORD-1001 arrived damaged and I need a return label; "
                "please connect me to a human agent."
            )
        },
    )
    assert chat_resp.status_code == 200
    body = chat_resp.json()
    sid = body["session_id"]
    ticket = body["handoff"]
    assert ticket is not None
    ticket_id = ticket["ticket_id"]
    assert ticket["ai_draft_reply"]
    assert len(ticket["ai_draft_reply"]) >= 30
    assert ticket["order_ref"] == "ORD-1001"
    assert len(ticket["draft_citations"]) >= 1
    assert ticket["draft_citations"][0]["filename"] == "return_refund_policy.md"

    # GET /api/handoffs?status=pending lists the new ticket
    pending_resp = client.get("/api/handoffs", params={"status": "pending"})
    assert pending_resp.status_code == 200
    pending_data = pending_resp.json()
    assert pending_data["pending_count"] == 1
    assert pending_data["resolved_count"] == 0
    assert len(pending_data["tickets"]) == 1
    assert pending_data["tickets"][0]["ticket_id"] == ticket_id

    # Blank reply_text must be rejected (422)
    blank_resp = client.post(
        f"/api/handoffs/{ticket_id}/approve",
        json={"reply_text": "    "},
    )
    assert blank_resp.status_code == 422

    # Approve & Send edited reply -> appends role='human_agent' to session & resolves ticket
    approved_text = (
        "Hi Minh, I have issued a prepaid FedEx return label for ORD-1001 and "
        "priority replacement shipment at zero cost."
    )
    with caplog.at_level(logging.INFO, logger="support_agent.handoffs"):
        approve_resp = client.post(
            f"/api/handoffs/{ticket_id}/approve",
            json={"reply_text": approved_text},
        )
    assert approve_resp.status_code == 200
    ab = approve_resp.json()
    assert ab["ticket"]["status"] == "resolved"
    assert ab["ticket"]["approved_reply"] == approved_text
    assert ab["ticket"]["resolved_at"] is not None
    assert ab["appended_message"] is not None
    assert ab["appended_message"]["role"] == "human_agent"
    assert ab["appended_message"]["content"] == approved_text

    # Structured log emitted
    log_text = "\n".join(r.getMessage() for r in caplog.records)
    assert "handoff_ticket_approved" in log_text
    assert ticket_id in log_text

    # Session detail contains the human_agent message
    sess_detail = client.get(f"/api/sessions/{sid}").json()
    assert any(
        m["role"] == "human_agent" and m["content"] == approved_text
        for m in sess_detail["messages"]
    )

    # Queue counts reflect pending=0, resolved=1
    resolved_list = client.get("/api/handoffs", params={"status": "resolved"}).json()
    assert resolved_list["pending_count"] == 0
    assert resolved_list["resolved_count"] == 1
    assert resolved_list["tickets"][0]["ticket_id"] == ticket_id


def test_handoff_resolve_without_sending_chat_message(client):
    chat_resp = client.post(
        "/api/chat",
        json={"message": "Please transfer me to a live agent right away."},
    )
    assert chat_resp.status_code == 200
    body = chat_resp.json()
    sid = body["session_id"]
    ticket_id = body["handoff"]["ticket_id"]

    before_msgs = client.get(f"/api/sessions/{sid}").json()["messages"]

    resolve_resp = client.post(f"/api/handoffs/{ticket_id}/resolve")
    assert resolve_resp.status_code == 200
    rb = resolve_resp.json()
    assert rb["ticket"]["status"] == "resolved"
    assert rb["ticket"]["resolved_at"] is not None
    assert rb["ticket"]["approved_reply"] is None
    assert rb["appended_message"] is None

    after_msgs = client.get(f"/api/sessions/{sid}").json()["messages"]
    assert len(after_msgs) == len(before_msgs)


def test_handoff_approve_rejects_already_resolved_ticket_and_is_atomic(client):
    chat_resp = client.post(
        "/api/chat",
        json={"message": "Please connect me to a human specialist for ORD-1001."},
    )
    assert chat_resp.status_code == 200
    body = chat_resp.json()
    sid = body["session_id"]
    ticket_id = body["handoff"]["ticket_id"]

    first_reply = "First approved specialist response for ORD-1001."
    first_resp = client.post(
        f"/api/handoffs/{ticket_id}/approve",
        json={"reply_text": first_reply},
    )
    assert first_resp.status_code == 200
    first_ticket = first_resp.json()["ticket"]
    first_resolved_at = first_ticket["resolved_at"]
    assert first_resolved_at is not None

    msgs_after_first = client.get(f"/api/sessions/{sid}").json()["messages"]
    human_msgs_after_first = [m for m in msgs_after_first if m["role"] == "human_agent"]
    assert len(human_msgs_after_first) == 1

    # Retrying approve on an already-resolved ticket must fail with 409 Conflict
    second_resp = client.post(
        f"/api/handoffs/{ticket_id}/approve",
        json={"reply_text": "Duplicate retry reply that must be rejected."},
    )
    assert second_resp.status_code == 409

    # Ticket fields and session messages must remain completely unchanged
    resolved_list = client.get("/api/handoffs", params={"status": "resolved"}).json()
    matched = [t for t in resolved_list["tickets"] if t["ticket_id"] == ticket_id]
    assert len(matched) == 1
    assert matched[0]["approved_reply"] == first_reply
    assert matched[0]["resolved_at"] == first_resolved_at

    msgs_after_retry = client.get(f"/api/sessions/{sid}").json()["messages"]
    assert len(msgs_after_retry) == len(msgs_after_first)
    human_msgs_after_retry = [m for m in msgs_after_retry if m["role"] == "human_agent"]
    assert len(human_msgs_after_retry) == 1
    assert human_msgs_after_retry[0]["content"] == first_reply


def test_handoff_approve_rejects_ticket_resolved_without_reply(client):
    chat_resp = client.post(
        "/api/chat",
        json={"message": "Please transfer me to a live agent right away."},
    )
    assert chat_resp.status_code == 200
    body = chat_resp.json()
    sid = body["session_id"]
    ticket_id = body["handoff"]["ticket_id"]

    resolve_resp = client.post(f"/api/handoffs/{ticket_id}/resolve")
    assert resolve_resp.status_code == 200
    resolved_at = resolve_resp.json()["ticket"]["resolved_at"]
    msgs_before = client.get(f"/api/sessions/{sid}").json()["messages"]

    approve_resp = client.post(
        f"/api/handoffs/{ticket_id}/approve",
        json={"reply_text": "Late specialist reply after already resolved."},
    )
    assert approve_resp.status_code == 409

    resolved_list = client.get("/api/handoffs", params={"status": "resolved"}).json()
    matched = [t for t in resolved_list["tickets"] if t["ticket_id"] == ticket_id]
    assert len(matched) == 1
    assert matched[0]["approved_reply"] is None
    assert matched[0]["resolved_at"] == resolved_at

    msgs_after = client.get(f"/api/sessions/{sid}").json()["messages"]
    assert len(msgs_after) == len(msgs_before)
    assert all(m["role"] != "human_agent" for m in msgs_after)


def test_handoff_approve_accepts_pending_and_enforces_concurrent_atomicity(client):
    chat_resp = client.post(
        "/api/chat",
        json={"message": "Please escalate my ORD-1002 inquiry to a human agent."},
    )
    assert chat_resp.status_code == 200
    body = chat_resp.json()
    sid = body["session_id"]
    ticket_id = body["handoff"]["ticket_id"]

    sessions_svc = client.app.state.container.sessions
    with sessions_svc.db.connection() as conn:
        conn.execute(
            "UPDATE handoff_tickets SET status = 'pending' WHERE ticket_id = ?",
            (ticket_id,),
        )
        owner_id = conn.execute(
            "SELECT owner_id FROM sessions WHERE session_id = ?",
            (sid,),
        ).fetchone()["owner_id"]

    def _try_approve(reply: str):
        try:
            res = sessions_svc.approve_handoff_ticket(
                ticket_id=ticket_id, reply_text=reply, owner_id=owner_id
            )
            return ("ok", res)
        except HandoffAlreadyProcessedError as exc:
            return ("conflict", str(exc))

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(
            pool.map(
                _try_approve,
                ["Concurrent reply A", "Concurrent reply B"],
            )
        )

    ok_outcomes = [o for o in outcomes if o[0] == "ok"]
    conflict_outcomes = [o for o in outcomes if o[0] == "conflict"]
    assert len(ok_outcomes) == 1
    assert len(conflict_outcomes) == 1

    msgs = client.get(f"/api/sessions/{sid}").json()["messages"]
    human_msgs = [m for m in msgs if m["role"] == "human_agent"]
    assert len(human_msgs) == 1
    assert human_msgs[0]["content"] == ok_outcomes[0][1].ticket.approved_reply


def test_handoff_cross_principal_isolation_and_auth_enforcement(make_client):
    anon = make_client(authenticate=False)

    # Unauthenticated calls must return 401
    for method, path, kwargs in [
        ("GET", "/api/handoffs", {}),
        ("POST", "/api/handoffs/HND-000000/approve", {"json": {"reply_text": "hi"}}),
        ("POST", "/api/handoffs/HND-000000/resolve", {}),
        ("GET", "/api/eval/compare", {}),
        ("POST", "/api/eval/simulate", {"json": {"prompt_version": "v2_strict_grounded"}}),
    ]:
        assert anon.request(method, path, **kwargs).status_code == 401

    auth_a = anon.post("/api/auth/session").json()
    auth_b = anon.post("/api/auth/session").json()
    headers_a = {"Authorization": f"Bearer {auth_a['token']}"}
    headers_b_spoofed = {
        "Authorization": f"Bearer {auth_b['token']}",
        "X-Client-Id": auth_a["principal_id"],
    }

    # Principal A creates a handoff ticket
    chat_a = anon.post(
        "/api/chat",
        headers=headers_a,
        json={"message": "Please connect me to a human support specialist."},
    )
    assert chat_a.status_code == 200
    ticket_a_id = chat_a.json()["handoff"]["ticket_id"]
    sess_a_id = chat_a.json()["session_id"]

    # Principal B sees 0 tickets in GET /api/handoffs
    b_list = anon.get("/api/handoffs", headers=headers_b_spoofed)
    assert b_list.status_code == 200
    assert b_list.json()["tickets"] == []
    assert b_list.json()["pending_count"] == 0

    # Principal B cannot approve or resolve Principal A's ticket -> 403
    assert (
        anon.post(
            f"/api/handoffs/{ticket_a_id}/approve",
            headers=headers_b_spoofed,
            json={"reply_text": "Spoofed specialist reply"},
        ).status_code
        == 403
    )
    assert (
        anon.post(
            f"/api/handoffs/{ticket_a_id}/resolve",
            headers=headers_b_spoofed,
        ).status_code
        == 403
    )

    # Nonexistent ticket returns 404
    assert (
        anon.post(
            "/api/handoffs/HND-DOESNOTEXIST/resolve",
            headers=headers_a,
        ).status_code
        == 404
    )

    # Principal A's ticket and session remain untouched
    a_list = anon.get("/api/handoffs", headers=headers_a).json()
    assert a_list["pending_count"] == 1
    assert a_list["tickets"][0]["status"] == "open"
    a_msgs = anon.get(f"/api/sessions/{sess_a_id}", headers=headers_a).json()["messages"]
    assert all(m["role"] != "human_agent" for m in a_msgs)


def test_legacy_sqlite_handoff_schema_migrates_gracefully(tmp_path: Path):
    db_path = tmp_path / "legacy.db"
    conn = sqlite3.connect(str(db_path))
    conn.executescript(
        """
        CREATE TABLE sessions (
            session_id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            active_order_id TEXT,
            status TEXT NOT NULL DEFAULT 'active',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE TABLE handoff_tickets (
            ticket_id TEXT PRIMARY KEY,
            session_id TEXT NOT NULL,
            reason TEXT NOT NULL,
            summary TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'open',
            priority TEXT NOT NULL DEFAULT 'normal',
            created_at TEXT NOT NULL
        );
        """
    )
    conn.commit()
    conn.close()

    db = Database(db_path)
    with db.connection() as check_conn:
        cols = {
            row["name"]
            for row in check_conn.execute("PRAGMA table_info(handoff_tickets)").fetchall()
        }
    assert {
        "ai_draft_reply",
        "draft_citations_json",
        "approved_reply",
        "resolved_at",
        "order_ref",
    }.issubset(cols)


# ---------------------------------------------------------------------------
# 2. Multi-Industry Support — Healthcare Clinic & B2B SaaS
# ---------------------------------------------------------------------------


def test_multi_industry_healthcare_appointment_lookup_and_rag_policy(client):
    # Industry-scoped documents list
    hc_docs = client.get("/api/documents", params={"industry": "healthcare"}).json()
    assert hc_docs["total_documents"] == 1
    assert hc_docs["documents"][0]["filename"] == "clinic_appointment_policy.md"

    # Lookup APT-2001 + check-in policy
    chat_apt = client.post(
        "/api/chat",
        json={
            "message": "Check appointment APT-2001 and tell me the insurance co-pay.",
            "industry": "healthcare",
        },
    )
    assert chat_apt.status_code == 200
    body = chat_apt.json()
    assert "APT-2001" in body["reply"]
    assert "Dr. Hannah Morales" in body["reply"]
    assert "BlueCross BlueShield" in body["reply"]
    assert body["tool_calls"][0]["tool_name"] == "lookup_order"
    assert body["tool_calls"][0]["status"] == "success"

    # Pure RAG policy query for clinic cancellation fee & insurance
    rag_hc = client.post(
        "/api/rag/query",
        json={
            "query": "What is the late cancellation fee if I cancel within 24 hours at NovaCare Clinic?",
            "industry": "healthcare",
        },
    )
    assert rag_hc.status_code == 200
    rag_body = rag_hc.json()
    assert rag_body["insufficient_evidence"] is False
    assert "$35" in rag_body["answer"]
    assert rag_body["citations"][0]["filename"] == "clinic_appointment_policy.md"


def test_multi_industry_b2b_saas_invoice_lookup_and_sla_rag_policy(client):
    saas_docs = client.get("/api/documents", params={"industry": "b2b_saas"}).json()
    assert saas_docs["total_documents"] == 1
    assert saas_docs["documents"][0]["filename"] == "saas_sla_billing_policy.md"

    # Lookup INV-3001 + grace period
    chat_inv = client.post(
        "/api/chat",
        json={
            "message": "Check invoice INV-3001 and explain the overdue grace period.",
            "industry": "b2b_saas",
        },
    )
    assert chat_inv.status_code == 200
    body = chat_inv.json()
    assert "INV-3001" in body["reply"]
    assert "Acme Robotics" in body["reply"]
    assert "overdue" in body["reply"]
    assert "$14,400.00" in body["reply"]
    assert body["tool_calls"][0]["tool_name"] == "lookup_order"
    assert body["tool_calls"][0]["status"] == "success"

    # Pure RAG query for Enterprise SLA & service credits (even without industry filter)
    rag_saas = client.post(
        "/api/rag/query",
        json={
            "query": "What is the NovaCloud Enterprise uptime SLA and service credit tier?",
        },
    )
    assert rag_saas.status_code == 200
    rag_body = rag_saas.json()
    assert rag_body["insufficient_evidence"] is False
    assert "99.95%" in rag_body["answer"]
    assert rag_body["citations"][0]["filename"] == "saas_sla_billing_policy.md"


# ---------------------------------------------------------------------------
# 3. Prompt Versioning & Cost Observatory
# ---------------------------------------------------------------------------


def test_eval_compare_returns_v1_vs_v2_kpis_and_transparent_cost_formula(client):
    resp = client.get("/api/eval/compare")
    assert resp.status_code == 200
    data = resp.json()

    assert data["dataset_version"] == "v1.2"
    assert data["total_cases"] == 15
    assert data["active_prompt_version"] == "v2_strict_grounded"
    assert len(data["kpis"]) == 4
    assert len(data["cases"]) == 15

    baseline = data["baseline"]
    prod = data["production"]

    # v2_strict_grounded must pass all >= 90% gates and clearly outperform v1_baseline
    assert prod["gate_status"] == "PASS"
    assert prod["metrics"]["recall_at_3"] >= 0.95
    assert prod["metrics"]["citation_accuracy"] >= 0.95
    assert prod["metrics"]["out_of_scope_refusal_rate"] >= 0.95

    assert baseline["gate_status"] == "BLOCKED"
    assert baseline["metrics"]["recall_at_3"] < prod["metrics"]["recall_at_3"]
    assert baseline["metrics"]["citation_accuracy"] < prod["metrics"]["citation_accuracy"]
    assert baseline["avg_tokens_per_request"] > prod["avg_tokens_per_request"]
    assert data["deltas"]["token_savings_pct"] > 0

    # Verify transparent cost formula math
    expected_cost = calculate_cost_per_1k_chats(
        prod["avg_input_tokens"],
        prod["avg_output_tokens"],
        input_per_1m=GPT4O_MINI_INPUT_PER_1M,
        output_per_1m=GPT4O_MINI_OUTPUT_PER_1M,
    )
    assert prod["estimated_cost_per_1k_chats_usd"] == pytest.approx(expected_cost, abs=1e-4)
    assert prod["local_ollama_cost_per_1k_chats_usd"] == 0.0
    assert "$0.00" in data["cost_model"]["local_ollama_note"]
    assert any(
        tier["estimated_cost_per_1k_chats_usd"] == 0.0
        for tier in data["cost_model"]["pricing_table"]
    )


def test_eval_simulate_pass_for_v2_and_blocked_for_v2_broken(client):
    # v2_strict_grounded -> PASS
    pass_resp = client.post(
        "/api/eval/simulate",
        json={"prompt_version": "v2_strict_grounded"},
    )
    assert pass_resp.status_code == 200
    pass_data = pass_resp.json()
    assert pass_data["gate_status"] == "PASS"
    assert pass_data["overall_status"] == "PASS"
    assert pass_data["failed_reasons"] == []
    assert pass_data["metrics"]["citation_accuracy"] >= 0.95
    assert pass_data["metrics"]["out_of_scope_refusal_rate"] >= 0.95

    # v2_broken -> BLOCKED with explicit reasons
    broken_resp = client.post(
        "/api/eval/simulate",
        json={"prompt_version": "v2_broken"},
    )
    assert broken_resp.status_code == 200
    broken_data = broken_resp.json()
    assert broken_data["gate_status"] == "BLOCKED"
    assert broken_data["overall_status"] == "FAIL"
    assert broken_data["metrics"]["citation_accuracy"] == 0.0
    assert broken_data["metrics"]["out_of_scope_refusal_rate"] == 0.0
    assert len(broken_data["failed_reasons"]) >= 2
    combined_reasons = " ".join(broken_data["failed_reasons"])
    assert "citation_accuracy" in combined_reasons
    assert "out_of_scope_refusal_rate" in combined_reasons
