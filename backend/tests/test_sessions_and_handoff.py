from __future__ import annotations


def test_multi_turn_session_context_and_two_session_isolation(client):
    # Session A asks about ORD-1002
    s_a_turn1 = client.post(
        "/api/chat",
        json={"message": "Hi, can you check order ORD-1002?"},
    )
    assert s_a_turn1.status_code == 200
    sess_a = s_a_turn1.json()["session_id"]
    assert "ORD-1002" in s_a_turn1.json()["reply"]

    # Session B asks about ORD-1003 (different customer & status)
    s_b_turn1 = client.post(
        "/api/chat",
        json={"message": "Please check my order ORD-1003"},
    )
    assert s_b_turn1.status_code == 200
    sess_b = s_b_turn1.json()["session_id"]
    assert sess_a != sess_b
    assert "ORD-1003" in s_b_turn1.json()["reply"]

    # Session A Turn 2: follow-up WITHOUT repeating order ID must resolve to ORD-1002
    s_a_turn2 = client.post(
        "/api/chat",
        json={"session_id": sess_a, "message": "When will it arrive and what is the tracking number?"},
    )
    assert s_a_turn2.status_code == 200
    body_a2 = s_a_turn2.json()
    assert "ORD-1002" in body_a2["reply"]
    assert "1Z999AA10123456784" in body_a2["reply"]
    assert "ORD-1003" not in body_a2["reply"]

    # Session B Turn 2: follow-up WITHOUT repeating order ID must resolve to ORD-1003
    s_b_turn2 = client.post(
        "/api/chat",
        json={"session_id": sess_b, "message": "Can I cancel it before it ships?"},
    )
    assert s_b_turn2.status_code == 200
    body_b2 = s_b_turn2.json()
    assert "ORD-1003" in body_b2["reply"]
    assert "processing" in body_b2["reply"]
    assert "ORD-1002" not in body_b2["reply"]

    # Verify session persistence & isolation in GET /api/sessions/{id}
    detail_a = client.get(f"/api/sessions/{sess_a}").json()
    detail_b = client.get(f"/api/sessions/{sess_b}").json()
    assert detail_a["session"]["active_order_id"] == "ORD-1002"
    assert detail_b["session"]["active_order_id"] == "ORD-1003"
    assert len(detail_a["messages"]) == 4  # 2 user + 2 assistant
    assert len(detail_b["messages"]) == 4
    assert all(m["session_id"] == sess_a for m in detail_a["messages"])
    assert all(m["session_id"] == sess_b for m in detail_b["messages"])


def test_self_service_resolution_and_human_handoff_flows(client):
    # 1. Self-service policy Q&A flow (no handoff)
    self_service = client.post(
        "/api/chat",
        json={"message": "What is the deductible for accidental damage under NovaTech Care+?"},
    )
    assert self_service.status_code == 200
    ss_body = self_service.json()
    assert ss_body["handoff"] is None
    assert ss_body["insufficient_evidence"] is False
    assert "$49" in ss_body["reply"]
    assert len(ss_body["citations"]) >= 1
    assert ss_body["citations"][0]["filename"] == "warranty_policy.md"

    # 2. Explicit human handoff flow
    sess_created = client.post("/api/sessions", json={"title": "Escalation Demo"}).json()
    sid = sess_created["session_id"]

    # First mention an order so summary captures context
    client.post("/api/chat", json={"session_id": sid, "message": "Check order ORD-1005"})
    handoff_resp = client.post(
        "/api/chat",
        json={"session_id": sid, "message": "I want to talk to a human agent about this delay."},
    )
    assert handoff_resp.status_code == 200
    hb = handoff_resp.json()
    assert hb["handoff"] is not None
    assert hb["handoff"]["ticket_id"].startswith("HND-")
    assert hb["handoff"]["status"] == "open"
    assert "human" in hb["handoff"]["reason"].lower()
    assert "ORD-1005" in hb["handoff"]["summary"]

    detail = client.get(f"/api/sessions/{sid}").json()
    assert detail["session"]["status"] == "handed_off"
    assert len(detail["handoff_tickets"]) == 1
    assert detail["handoff_tickets"][0]["ticket_id"] == hb["handoff"]["ticket_id"]

    # 3. Sensitive fraud / billing dispute handoff flow
    fraud_resp = client.post(
        "/api/chat",
        json={"message": "I see an unauthorized charge and possible fraud on my credit card!"},
    )
    assert fraud_resp.status_code == 200
    fb = fraud_resp.json()
    assert fb["handoff"] is not None
    assert fb["handoff"]["priority"] == "urgent"
    assert "fraud" in fb["handoff"]["reason"].lower() or "dispute" in fb["handoff"]["reason"].lower()
