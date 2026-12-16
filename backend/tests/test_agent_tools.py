from __future__ import annotations

import time


def test_lookup_order_valid_order(client):
    resp = client.post(
        "/api/chat",
        json={"message": "Can you check the status of order ORD-1002?"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["handoff"] is None
    assert "ORD-1002" in body["reply"]
    assert "in_transit" in body["reply"]
    assert "1Z999AA10123456784" in body["reply"]
    assert len(body["tool_calls"]) == 1
    assert body["tool_calls"][0]["tool_name"] == "lookup_order"
    assert body["tool_calls"][0]["status"] == "success"
    assert body["tool_calls"][0]["arguments"]["order_id"] == "ORD-1002"


def test_lookup_order_not_found(client):
    resp = client.post(
        "/api/chat",
        json={"message": "Where is my order ORD-9900?"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["handoff"] is None
    assert "ORDER_NOT_FOUND" in body["reply"]
    assert len(body["tool_calls"]) == 1
    assert body["tool_calls"][0]["tool_name"] == "lookup_order"
    assert body["tool_calls"][0]["status"] == "not_found"
    assert body["tool_calls"][0]["error_code"] == "ORDER_NOT_FOUND"


def test_lookup_order_tool_timeout_deterministic_and_injected(client, make_client):
    # 1. Built-in fault-injection ID
    resp = client.post(
        "/api/chat",
        json={"message": "Please check order ORD-TIMEOUT"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["handoff"] is not None
    assert body["handoff"]["ticket_id"].startswith("HND-")
    assert "TOOL_TIMEOUT" in body["reply"]
    assert body["tool_calls"][0]["tool_name"] == "lookup_order"
    assert body["tool_calls"][0]["status"] == "timeout"
    assert body["tool_calls"][0]["error_code"] == "TOOL_TIMEOUT"
    assert body["tool_calls"][1]["tool_name"] == "escalate_to_human"

    # 2. Real thread timeout via injected slow provider
    def slow_order_provider(_order_id: str):
        time.sleep(0.5)
        return None

    slow_client = make_client(
        auto_seed=True,
        order_lookup_override=slow_order_provider,
        tool_timeout_seconds=0.1,
    )
    resp2 = slow_client.post(
        "/api/chat",
        json={"message": "Check order ORD-1001 please"},
    )
    assert resp2.status_code == 200
    body2 = resp2.json()
    assert body2["tool_calls"][0]["status"] == "timeout"
    assert body2["tool_calls"][0]["error_code"] == "TOOL_TIMEOUT"
    assert body2["handoff"] is not None


def test_lookup_order_tool_error_deterministic_and_injected(client, make_client):
    # 1. Built-in fault-injection ID
    resp = client.post(
        "/api/chat",
        json={"message": "Check status of ORD-ERROR"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["tool_calls"][0]["status"] == "error"
    assert body["tool_calls"][0]["error_code"] == "TOOL_ERROR"
    assert body["handoff"] is not None
    assert body["tool_calls"][1]["tool_name"] == "escalate_to_human"

    # 2. Injected upstream exception must NOT leak raw internal error text to client
    def failing_order_provider(_order_id: str):
        raise RuntimeError("Database connection reset by peer at internal-orders.corp:5432")

    err_client = make_client(
        auto_seed=True,
        order_lookup_override=failing_order_provider,
    )
    resp2 = err_client.post(
        "/api/chat",
        json={"message": "What is happening with ORD-1003?"},
    )
    assert resp2.status_code == 200
    body2 = resp2.json()
    assert body2["tool_calls"][0]["status"] == "error"
    assert body2["tool_calls"][0]["error_code"] == "TOOL_ERROR"
    assert body2["tool_calls"][0]["public_message"]
    assert "error_message" not in body2["tool_calls"][0]
    assert "internal_error" not in body2["tool_calls"][0]
    assert "connection reset" not in (body2["tool_calls"][0]["public_message"] or "").lower()
    assert "internal-orders.corp" not in resp2.text
    assert body2["handoff"] is not None
