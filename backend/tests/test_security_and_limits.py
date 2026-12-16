from __future__ import annotations

import logging
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.config import DEFAULT_DEMO_API_KEY, Settings
from app.main import create_app
from app.schemas.documents import Citation
from app.schemas.eval import EvalMetrics
from app.services.rag import DocumentTooLargeError, read_upload_bounded
from eval.run_rag_eval import evaluate_citation_keywords, evaluate_regression_gates


# ---------------------------------------------------------------------------
# 1. API Key Auth & Startup Validation
# ---------------------------------------------------------------------------


def test_health_endpoint_remains_public_without_api_key(make_client):
    anon = make_client(default_api_key="", default_client_id=None)
    resp = anon.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


@pytest.mark.parametrize(
    ("method", "path", "kwargs"),
    [
        ("GET", "/api/tools", {}),
        ("GET", "/api/orders", {}),
        ("GET", "/api/documents", {}),
        ("POST", "/api/documents/search", {"json": {"query": "shipping"}}),
        ("POST", "/api/rag/search", {"json": {"query": "shipping"}}),
        ("POST", "/api/rag/query", {"json": {"query": "shipping"}}),
        ("POST", "/api/documents/upload", {"files": {"file": ("a.txt", b"hello", "text/plain")}}),
        ("POST", "/api/chat", {"json": {"message": "hello"}}),
        ("GET", "/api/sessions", {}),
        ("POST", "/api/sessions", {"json": {"title": "Test"}}),
        ("GET", "/api/sessions/sess_nonexistent", {}),
        ("GET", "/api/sessions/sess_nonexistent/logs", {}),
        ("GET", "/api/logs", {}),
        ("GET", "/api/eval/report", {}),
    ],
)
def test_all_api_endpoints_reject_missing_and_invalid_api_key(
    make_client, method: str, path: str, kwargs: dict
):
    anon = make_client(default_api_key="", default_client_id="client-a")
    resp_missing = anon.request(method, path, **kwargs)
    assert resp_missing.status_code == 401

    wrong_key = make_client(default_api_key="wrong-key-xyz", default_client_id="client-a")
    resp_wrong = wrong_key.request(method, path, **kwargs)
    assert resp_wrong.status_code == 401


def test_demo_mode_false_without_api_key_refuses_startup(tmp_path: Path, monkeypatch):
    monkeypatch.delenv("APP_API_KEY", raising=False)
    monkeypatch.setenv("DEMO_MODE", "false")

    with pytest.raises((ValidationError, ValueError), match="APP_API_KEY"):
        Settings(
            _env_file=None,
            DEMO_MODE=False,
            APP_API_KEY="",
            DATABASE_PATH=str(tmp_path / "fail.db"),
        )


def test_demo_mode_false_with_explicit_api_key_works_and_rejects_demo_key(make_client):
    prod_key = "prod-super-strong-api-key-987654"
    prod_client = make_client(
        demo_mode=False,
        app_api_key=prod_key,
        default_api_key=prod_key,
        default_client_id="prod-user",
    )
    ok_resp = prod_client.get("/api/orders")
    assert ok_resp.status_code == 200

    # Demo key must be rejected when DEMO_MODE=false uses a custom APP_API_KEY
    demo_attempt = prod_client.get(
        "/api/orders", headers={"X-API-Key": DEFAULT_DEMO_API_KEY}
    )
    assert demo_attempt.status_code == 401


# ---------------------------------------------------------------------------
# 2. Client / Owner Session Isolation (X-Client-Id)
# ---------------------------------------------------------------------------


def test_session_and_log_endpoints_require_client_id(make_client):
    no_cid = make_client(default_client_id=None)
    assert no_cid.get("/api/sessions").status_code == 400
    assert no_cid.post("/api/sessions", json={"title": "No CID"}).status_code == 400
    assert no_cid.post("/api/chat", json={"message": "hello"}).status_code == 400
    assert no_cid.get("/api/logs").status_code == 400


def test_cross_client_session_isolation_blocks_read_and_write(make_client):
    client = make_client(default_client_id="client-a")
    headers_a = {"X-API-Key": DEFAULT_DEMO_API_KEY, "X-Client-Id": "client-a"}
    headers_b = {"X-API-Key": DEFAULT_DEMO_API_KEY, "X-Client-Id": "client-b"}

    # Client A creates a session and sends a chat message
    chat_a = client.post(
        "/api/chat",
        headers=headers_a,
        json={"message": "Check order ORD-1002"},
    )
    assert chat_a.status_code == 200
    sess_a = chat_a.json()["session_id"]

    # Client B creates their own session
    chat_b = client.post(
        "/api/chat",
        headers=headers_b,
        json={"message": "Check order ORD-1003"},
    )
    assert chat_b.status_code == 200
    sess_b = chat_b.json()["session_id"]
    assert sess_a != sess_b

    # GET /api/sessions returns only caller's own sessions
    list_a = client.get("/api/sessions", headers=headers_a).json()["sessions"]
    list_b = client.get("/api/sessions", headers=headers_b).json()["sessions"]
    assert [s["session_id"] for s in list_a] == [sess_a]
    assert [s["session_id"] for s in list_b] == [sess_b]

    # GET /api/logs returns only caller's own logs
    logs_a = client.get("/api/logs", headers=headers_a).json()["logs"]
    logs_b = client.get("/api/logs", headers=headers_b).json()["logs"]
    assert all(entry["session_id"] == sess_a for entry in logs_a)
    assert all(entry["session_id"] == sess_b for entry in logs_b)

    # Client B attempts to read Client A's session detail -> 403
    assert client.get(f"/api/sessions/{sess_a}", headers=headers_b).status_code == 403

    # Client B attempts to read Client A's session logs -> 403
    assert client.get(f"/api/sessions/{sess_a}/logs", headers=headers_b).status_code == 403
    assert (
        client.get("/api/logs", params={"session_id": sess_a}, headers=headers_b).status_code
        == 403
    )

    # Client B attempts to write into Client A's session via POST /api/chat -> 403
    hijack = client.post(
        "/api/chat",
        headers=headers_b,
        json={"session_id": sess_a, "message": "Hijack attempt"},
    )
    assert hijack.status_code == 403

    # Verify Client A's session was NOT mutated by Client B
    detail_a = client.get(f"/api/sessions/{sess_a}", headers=headers_a).json()
    assert len(detail_a["messages"]) == 2
    assert all("Hijack" not in m["content"] for m in detail_a["messages"])


# ---------------------------------------------------------------------------
# 3. Upload Size Limit & Streaming DoS Protection (HTTP 413)
# ---------------------------------------------------------------------------


def test_upload_exceeding_max_bytes_returns_413(make_client):
    limit = 2048
    limited_client = make_client(max_upload_bytes=limit)

    # Small valid upload succeeds
    ok_resp = limited_client.post(
        "/api/documents/upload",
        files={"file": ("small.txt", b"Valid short policy text for testing.", "text/plain")},
    )
    assert ok_resp.status_code == 200

    # Oversized upload returns HTTP 413 Payload Too Large
    oversized = b"A" * (limit + 512)
    too_large_resp = limited_client.post(
        "/api/documents/upload",
        files={"file": ("huge.txt", oversized, "text/plain")},
    )
    assert too_large_resp.status_code == 413
    assert "exceeds maximum allowed size" in too_large_resp.json()["detail"].lower()


def test_upload_early_content_length_header_returns_413(make_client):
    limit = 1024
    limited_client = make_client(max_upload_bytes=limit)

    # Explicitly send oversized Content-Length header
    resp = limited_client.post(
        "/api/documents/upload",
        headers={"Content-Length": str(limit * 100)},
        content=b"short-body",
    )
    assert resp.status_code == 413


@pytest.mark.asyncio
async def test_read_upload_bounded_stops_streaming_early():
    class CountingAsyncFile:
        def __init__(self, chunk_bytes: bytes, total_chunks: int) -> None:
            self._chunk = chunk_bytes
            self._total = total_chunks
            self.reads = 0

        async def read(self, size: int = -1) -> bytes:
            assert size > 0, "Must read in bounded chunks, never unbounded file.read()"
            if self.reads >= self._total:
                return b""
            self.reads += 1
            return self._chunk[:size]

    fake_stream = CountingAsyncFile(b"x" * 65536, total_chunks=50)
    with pytest.raises(DocumentTooLargeError):
        await read_upload_bounded(fake_stream, max_bytes=120_000, chunk_size=65536)

    # Stopped immediately on chunk #2 (131072 > 120000), never read the remaining 48 chunks
    assert fake_stream.reads == 2


# ---------------------------------------------------------------------------
# 4. Error Leakage Sanitization
# ---------------------------------------------------------------------------


def test_internal_exception_details_never_leak_to_client_responses(make_client, caplog):
    sensitive_url = "https://internal-orders.corp.local:8443/v2/orders?api_key=TOP_SECRET_TOKEN_999"
    sensitive_trace = "Traceback: sqlalchemy.exc.OperationalError pgpass=s3cr3t!"

    def leaky_order_provider(_order_id: str):
        raise RuntimeError(f"Upstream failure calling {sensitive_url} | {sensitive_trace}")

    err_client = make_client(order_lookup_override=leaky_order_provider)

    with caplog.at_level(logging.INFO, logger="support_agent"):
        chat_resp = err_client.post(
            "/api/chat",
            json={"message": "Please check my order ORD-1002"},
        )

    assert chat_resp.status_code == 200
    body = chat_resp.json()
    sid = body["session_id"]

    # Client-facing structured fields are present and safe
    assert body["tool_calls"][0]["error_code"] == "TOOL_ERROR"
    assert body["tool_calls"][0]["public_message"]
    assert "internal_error" not in body["tool_calls"][0]
    assert "error_message" not in body["tool_calls"][0]

    # Check ALL client-facing endpoints for zero leakage
    session_resp = err_client.get(f"/api/sessions/{sid}")
    session_logs_resp = err_client.get(f"/api/sessions/{sid}/logs")
    all_logs_resp = err_client.get("/api/logs")

    for resp in (chat_resp, session_resp, session_logs_resp, all_logs_resp):
        assert resp.status_code == 200
        raw_text = resp.text
        assert sensitive_url not in raw_text
        assert "TOP_SECRET_TOKEN_999" not in raw_text
        assert "internal-orders.corp.local" not in raw_text
        assert "s3cr3t!" not in raw_text
        assert "sqlalchemy" not in raw_text
        assert "internal_error" not in raw_text

    # Confirm server-side structured logs DID capture the internal error for operators
    server_logs_text = "\n".join(record.getMessage() for record in caplog.records)
    assert "internal-orders.corp.local" in server_logs_text
    assert "TOP_SECRET_TOKEN_999" in server_logs_text


# ---------------------------------------------------------------------------
# 5. Eval Citation Keyword Strictness & Regression Gates
# ---------------------------------------------------------------------------


def test_eval_citation_keywords_ignores_answer_and_gates_enforce_thresholds():
    citation = Citation(
        doc_id="doc_1",
        filename="shipping_policy.md",
        chunk_index=0,
        char_start=0,
        char_end=100,
        score=0.45,
        excerpt="Standard shipping takes 3 to 5 business days.",
    )
    chunk_map = {("doc_1", 0): "Standard shipping takes 3 to 5 business days."}

    # Keyword only in a hypothetical answer ("$75") is NOT in cited chunk -> must NOT match
    hits = evaluate_citation_keywords(
        [citation],
        chunk_map,
        expected_keywords=["$75", "3 to 5 business days"],
        expected_source="shipping_policy.md",
    )
    assert hits == ["3 to 5 business days"]

    # Regression gate fails when any metric is below 0.9
    failing_metrics = EvalMetrics(
        total_cases=15,
        in_scope_cases=12,
        out_of_scope_cases=3,
        recall_at_3=0.8333,
        citation_accuracy=1.0,
        out_of_scope_refusal_rate=1.0,
        avg_top_score_in_scope=0.35,
        avg_top_score_out_of_scope=0.12,
    )
    _, checks, overall = evaluate_regression_gates(failing_metrics)
    assert overall == "FAIL"
    assert next(c for c in checks if c.metric == "recall_at_3").status == "FAIL"
