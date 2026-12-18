from __future__ import annotations

import base64
import json
import logging
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.config import DEFAULT_DEMO_AUTH_SIGNING_SECRET, Settings
from app.schemas.documents import Citation
from app.schemas.eval import EvalMetrics
from app.services.auth import AuthService
from app.services.rag import DocumentTooLargeError, read_upload_bounded
from eval.run_rag_eval import evaluate_citation_keywords, evaluate_regression_gates


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(segment: str) -> bytes:
    padding = "=" * (-len(segment) % 4)
    return base64.urlsafe_b64decode((segment + padding).encode("ascii"))


# ---------------------------------------------------------------------------
# 1. Server-Issued HMAC-SHA256 Signed Bearer Token Auth & Fail-Closed Config
# ---------------------------------------------------------------------------


def test_public_health_and_auth_session_issue_distinct_principals(make_client):
    anon = make_client(authenticate=False)

    health_resp = anon.get("/health")
    assert health_resp.status_code == 200
    assert health_resp.json()["status"] == "ok"

    s1_resp = anon.post("/api/auth/session")
    s2_resp = anon.post("/api/auth/session")
    assert s1_resp.status_code == 200
    assert s2_resp.status_code == 200

    s1 = s1_resp.json()
    s2 = s2_resp.json()

    assert set(s1.keys()) == {"token", "principal_id", "expires_at"}
    uuid.UUID(s1["principal_id"])
    uuid.UUID(s2["principal_id"])
    assert s1["principal_id"] != s2["principal_id"]
    assert s1["token"] != s2["token"]

    expires_at = datetime.fromisoformat(s1["expires_at"].replace("Z", "+00:00"))
    assert expires_at > datetime.now(timezone.utc)


@pytest.mark.parametrize(
    ("method", "path", "kwargs"),
    [
        ("GET", "/api/tools", {}),
        ("GET", "/api/orders", {}),
        ("GET", "/api/documents", {}),
        ("POST", "/api/documents/search", {"json": {"query": "shipping"}}),
        ("POST", "/api/rag/search", {"json": {"query": "shipping"}}),
        ("POST", "/api/rag/query", {"json": {"query": "shipping"}}),
        (
            "POST",
            "/api/documents/upload",
            {"files": {"file": ("a.txt", b"hello", "text/plain")}},
        ),
        ("POST", "/api/chat", {"json": {"message": "hello"}}),
        ("POST", "/api/chat/stream", {"json": {"message": "hello"}}),
        ("GET", "/api/sessions", {}),
        ("POST", "/api/sessions", {"json": {"title": "Test"}}),
        ("GET", "/api/sessions/sess_nonexistent", {}),
        ("GET", "/api/sessions/sess_nonexistent/logs", {}),
        ("GET", "/api/logs", {}),
        ("GET", "/api/eval/report", {}),
    ],
)
def test_all_protected_endpoints_reject_missing_and_wrong_scheme_auth(
    make_client, method: str, path: str, kwargs: dict
):
    anon = make_client(authenticate=False)
    valid_token = anon.post("/api/auth/session").json()["token"]

    # Missing Authorization header
    resp_missing = anon.request(method, path, **kwargs)
    assert resp_missing.status_code == 401

    # Wrong auth scheme (Basic / Token / empty Bearer)
    for bad_header in (
        "Basic dXNlcjpwYXNz",
        f"Token {valid_token}",
        "Bearer",
        "Bearer   ",
    ):
        resp_wrong_scheme = anon.request(
            method, path, headers={"Authorization": bad_header}, **kwargs
        )
        assert resp_wrong_scheme.status_code == 401


def test_tampered_payload_or_invalid_signature_token_rejected_with_401(make_client):
    anon = make_client(authenticate=False)
    auth_a = anon.post("/api/auth/session").json()
    auth_b = anon.post("/api/auth/session").json()

    # Principal A creates a session
    sess_a = anon.post(
        "/api/chat",
        headers={"Authorization": f"Bearer {auth_a['token']}"},
        json={"message": "Check order ORD-1002"},
    ).json()["session_id"]

    # 1. Tamper Principal B's token payload so `sub` points to Principal A
    payload_b64, sig_b64 = auth_b["token"].split(".")
    payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
    payload["sub"] = auth_a["principal_id"]
    tampered_payload_b64 = _b64url_encode(
        json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    )
    tampered_token = f"{tampered_payload_b64}.{sig_b64}"

    assert (
        anon.get(
            "/api/sessions", headers={"Authorization": f"Bearer {tampered_token}"}
        ).status_code
        == 401
    )
    assert (
        anon.get(
            f"/api/sessions/{sess_a}",
            headers={"Authorization": f"Bearer {tampered_token}"},
        ).status_code
        == 401
    )

    # 2. Mutate signature character
    flipped_char = "A" if sig_b64[0] != "A" else "B"
    bad_sig_token = f"{payload_b64}.{flipped_char}{sig_b64[1:]}"
    assert (
        anon.get(
            "/api/sessions", headers={"Authorization": f"Bearer {bad_sig_token}"}
        ).status_code
        == 401
    )

    # 3. Forged token signed with an attacker's secret claiming Principal A
    attacker_auth = AuthService(
        signing_secret="attacker-forged-secret-0123456789abcdef"
    )
    forged_token, _, _ = attacker_auth.create_token(principal_id=auth_a["principal_id"])
    assert (
        anon.get(
            f"/api/sessions/{sess_a}",
            headers={"Authorization": f"Bearer {forged_token}"},
        ).status_code
        == 401
    )

    # 4. Malformed token structures
    for malformed in ("not-a-valid-token", "a.b.c", ".onlysig", "onlypayload."):
        assert (
            anon.get(
                "/api/orders", headers={"Authorization": f"Bearer {malformed}"}
            ).status_code
            == 401
        )


def test_expired_token_rejected_with_401(make_client):
    anon = make_client(authenticate=False)
    auth_service: AuthService = anon.app.state.container.auth

    past = datetime.now(timezone.utc) - timedelta(hours=2)
    expired_token, _, _ = auth_service.create_token(now=past, ttl_seconds=60)

    headers = {"Authorization": f"Bearer {expired_token}"}
    assert anon.get("/api/sessions", headers=headers).status_code == 401
    assert (
        anon.post("/api/chat", headers=headers, json={"message": "hello"}).status_code
        == 401
    )
    assert (
        anon.post(
            "/api/documents/upload",
            headers=headers,
            files={"file": ("doc.txt", b"hello", "text/plain")},
        ).status_code
        == 401
    )


def test_demo_mode_false_fail_closed_on_missing_default_or_short_secret(
    tmp_path: Path, monkeypatch
):
    monkeypatch.delenv("AUTH_SIGNING_SECRET", raising=False)
    monkeypatch.setenv("DEMO_MODE", "false")

    # 1. Missing / empty secret
    with pytest.raises((ValidationError, ValueError), match="AUTH_SIGNING_SECRET"):
        Settings(
            _env_file=None,
            DEMO_MODE=False,
            AUTH_SIGNING_SECRET="",
            DATABASE_PATH=str(tmp_path / "fail_empty.db"),
        )

    # 2. Equal to default demo secret
    with pytest.raises((ValidationError, ValueError), match="default demo secret"):
        Settings(
            _env_file=None,
            DEMO_MODE=False,
            AUTH_SIGNING_SECRET=DEFAULT_DEMO_AUTH_SIGNING_SECRET,
            DATABASE_PATH=str(tmp_path / "fail_default.db"),
        )

    # 3. Too short (< 32 chars)
    with pytest.raises((ValidationError, ValueError), match="at least 32"):
        Settings(
            _env_file=None,
            DEMO_MODE=False,
            AUTH_SIGNING_SECRET="too-short-production-secret",
            DATABASE_PATH=str(tmp_path / "fail_short.db"),
        )


def test_demo_mode_false_with_strong_secret_works_and_rejects_demo_signed_token(
    make_client,
):
    prod_secret = "prod-super-strong-hmac-signing-secret-2026-9876543210"
    prod_client = make_client(
        demo_mode=False,
        auth_signing_secret=prod_secret,
        authenticate=True,
    )
    ok_resp = prod_client.get("/api/orders")
    assert ok_resp.status_code == 200

    # Token signed with the demo default secret must be rejected when DEMO_MODE=false
    demo_auth = AuthService(signing_secret=DEFAULT_DEMO_AUTH_SIGNING_SECRET)
    demo_token, _, _ = demo_auth.create_token()
    demo_attempt = prod_client.get(
        "/api/orders", headers={"Authorization": f"Bearer {demo_token}"}
    )
    assert demo_attempt.status_code == 401


# ---------------------------------------------------------------------------
# 2. Principal Session Isolation & Anti-Spoofing (X-Client-Id Ignored)
# ---------------------------------------------------------------------------


def test_cross_principal_isolation_blocks_read_write_logs_even_with_spoofed_client_id(
    make_client,
):
    anon = make_client(authenticate=False)
    auth_a = anon.post("/api/auth/session").json()
    auth_b = anon.post("/api/auth/session").json()

    headers_a = {"Authorization": f"Bearer {auth_a['token']}"}
    # Principal B sends valid token of B PLUS a spoofed X-Client-Id claiming to be A
    headers_b_spoofed = {
        "Authorization": f"Bearer {auth_b['token']}",
        "X-Client-Id": auth_a["principal_id"],
    }

    # Principal A creates a session and sends a chat message
    chat_a = anon.post(
        "/api/chat",
        headers=headers_a,
        json={"message": "Check order ORD-1002"},
    )
    assert chat_a.status_code == 200
    sess_a = chat_a.json()["session_id"]

    # Principal B creates their own session (even with spoofed X-Client-Id=A, owner must be B)
    chat_b = anon.post(
        "/api/chat",
        headers=headers_b_spoofed,
        json={"message": "Check order ORD-1003"},
    )
    assert chat_b.status_code == 200
    sess_b = chat_b.json()["session_id"]
    assert sess_a != sess_b

    # GET /api/sessions returns only each principal's own sessions
    list_a = anon.get("/api/sessions", headers=headers_a).json()["sessions"]
    list_b = anon.get("/api/sessions", headers=headers_b_spoofed).json()["sessions"]
    assert [s["session_id"] for s in list_a] == [sess_a]
    assert [s["session_id"] for s in list_b] == [sess_b]

    # GET /api/logs returns only each principal's own logs
    logs_a = anon.get("/api/logs", headers=headers_a).json()["logs"]
    logs_b = anon.get("/api/logs", headers=headers_b_spoofed).json()["logs"]
    assert all(entry["session_id"] == sess_a for entry in logs_a)
    assert all(entry["session_id"] == sess_b for entry in logs_b)

    # Principal B attempts to read Principal A's session detail -> 403
    assert (
        anon.get(f"/api/sessions/{sess_a}", headers=headers_b_spoofed).status_code
        == 403
    )

    # Principal B attempts to read Principal A's session logs -> 403
    assert (
        anon.get(f"/api/sessions/{sess_a}/logs", headers=headers_b_spoofed).status_code
        == 403
    )
    assert (
        anon.get(
            "/api/logs",
            params={"session_id": sess_a},
            headers=headers_b_spoofed,
        ).status_code
        == 403
    )

    # Principal B attempts to write into Principal A's session via POST /api/chat -> 403
    hijack = anon.post(
        "/api/chat",
        headers=headers_b_spoofed,
        json={"session_id": sess_a, "message": "Hijack attempt"},
    )
    assert hijack.status_code == 403

    # Verify Principal A's session was NOT mutated by Principal B
    detail_a = anon.get(f"/api/sessions/{sess_a}", headers=headers_a).json()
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
        files={
            "file": (
                "small.txt",
                b"Valid short policy text for testing.",
                "text/plain",
            )
        },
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

    # Explicitly send oversized Content-Length header with valid Bearer token
    resp = limited_client.post(
        "/api/documents/upload",
        headers={"Content-Length": str(limit * 100)},
        content=b"short-body",
    )
    assert resp.status_code == 413

    # Without auth, even an oversized Content-Length is rejected with 401 first
    anon = make_client(max_upload_bytes=limit, authenticate=False)
    unauth_resp = anon.post(
        "/api/documents/upload",
        headers={"Content-Length": str(limit * 100)},
        content=b"short-body",
    )
    assert unauth_resp.status_code == 401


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
    sensitive_url = (
        "https://internal-orders.corp.local:8443/v2/orders?api_key=TOP_SECRET_TOKEN_999"
    )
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
