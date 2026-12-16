from __future__ import annotations


def test_health_check_returns_expected_fields(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["database"] == "connected"
    assert body["document_count"] == 4
    assert body["chunk_count"] >= 8
    assert body["order_count"] == 5
    assert body["llm_provider"] == "mock"


def test_structured_request_and_session_logs(client):
    # Turn 1: Valid order
    r1 = client.post("/api/chat", json={"message": "Check order ORD-1001"}).json()
    sid = r1["session_id"]

    # Turn 2: Tool error triggering handoff
    r2 = client.post(
        "/api/chat",
        json={"session_id": sid, "message": "Also check ORD-ERROR"},
    ).json()

    logs_resp = client.get(f"/api/sessions/{sid}/logs")
    assert logs_resp.status_code == 200
    logs_data = logs_resp.json()
    assert logs_data["total"] == 2

    # Logs are sorted newest-first
    latest = logs_data["logs"][0]
    earlier = logs_data["logs"][1]

    assert latest["request_id"] == r2["request_id"]
    assert latest["session_id"] == sid
    assert latest["handoff_triggered"] is True
    assert latest["handoff_ticket_id"] == r2["handoff"]["ticket_id"]
    assert latest["status"] == "tool_error_handoff"
    assert latest["error_code"] == "TOOL_ERROR"
    assert latest["public_message"] is not None
    assert "error_message" not in latest
    assert latest["latency_ms"] >= 0
    assert len(latest["tool_calls"]) == 2

    assert earlier["request_id"] == r1["request_id"]
    assert earlier["handoff_triggered"] is False
    assert earlier["status"] == "ok"
    assert earlier["tool_calls"][0]["tool_name"] == "lookup_order"

    # Global recent logs endpoint includes the session logs
    all_logs = client.get("/api/logs").json()
    assert all_logs["total"] >= 2
    assert any(entry["request_id"] == r1["request_id"] for entry in all_logs["logs"])


def test_chat_out_of_scope_logs_insufficient_evidence_and_metadata_endpoints(client):
    oos_chat = client.post(
        "/api/chat",
        json={"message": "What is the weather forecast on Jupiter next Tuesday?"},
    )
    assert oos_chat.status_code == 200
    body = oos_chat.json()
    assert body["insufficient_evidence"] is True
    assert body["citations"] == []
    assert body["handoff"] is None

    logs = client.get(f"/api/sessions/{body['session_id']}/logs").json()
    assert logs["total"] == 1
    assert logs["logs"][0]["insufficient_evidence"] is True
    assert logs["logs"][0]["status"] == "insufficient_evidence"

    tools_resp = client.get("/api/tools")
    assert tools_resp.status_code == 200
    tool_names = {t["name"] for t in tools_resp.json()["tools"]}
    assert tool_names == {"lookup_order", "search_knowledge_base", "escalate_to_human"}

    orders_resp = client.get("/api/orders")
    assert orders_resp.status_code == 200
    assert len(orders_resp.json()["orders"]) == 5

    eval_resp = client.get("/api/eval/report")
    assert eval_resp.status_code == 200
    eval_body = eval_resp.json()
    assert eval_body["metrics"]["total_cases"] == 15
    assert eval_body["metrics"]["recall_at_3"] >= 0.8

