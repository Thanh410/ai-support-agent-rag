from __future__ import annotations

import json
from pathlib import Path
import socket
import ssl
import threading

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import DEFAULT_DEMO_AUTH_SIGNING_SECRET, Settings
from app.main import create_app
from app.services import webhook as webhook_service


def _make_webhook_app_client(
    tmp_path: Path,
    *,
    webhook_http_transport: httpx.BaseTransport | None = None,
    webhook_dns_resolver=None,
    authenticate: bool = True,
) -> TestClient:
    settings = Settings(
        _env_file=None,
        DEMO_MODE=True,
        AUTH_SIGNING_SECRET=DEFAULT_DEMO_AUTH_SIGNING_SECRET,
        LLM_PROVIDER="mock",
        DATABASE_PATH=str(tmp_path / "v5_webhook.db"),
    )
    app = create_app(
        settings=settings,
        auto_seed=True,
        webhook_http_transport=webhook_http_transport,
        webhook_dns_resolver=webhook_dns_resolver,
    )
    client = TestClient(app)
    if authenticate:
        auth = client.post("/api/auth/session").json()
        client.headers.update({"Authorization": f"Bearer {auth['token']}"})
    return client


# ---------------------------------------------------------------------------
# 1. Vietnamese Bilingual RAG & Natural Vietnamese Mock Fallback
# ---------------------------------------------------------------------------


def test_vietnamese_rag_and_agent_replies_across_three_industries(client):
    # E-Commerce: Vietnamese order + return policy
    ec_resp = client.post(
        "/api/chat",
        json={
            "message": "Kiểm tra trạng thái đơn hàng ORD-1001 và cho biết chính sách đổi trả hoàn tiền trong 30 ngày.",
            "industry": "ecommerce",
        },
    )
    assert ec_resp.status_code == 200
    ec = ec_resp.json()
    assert "ORD-1001" in ec["reply"]
    assert "Dưới đây là thông tin mới nhất cho đơn hàng" in ec["reply"]
    assert "**Chính sách liên quan:**" in ec["reply"]
    assert "Dựa trên tài liệu hỗ trợ" in ec["reply"]
    assert ec["insufficient_evidence"] is False
    assert any(c["filename"] == "return_refund_policy.md" for c in ec["citations"])

    # Healthcare: Vietnamese appointment + rescheduling policy
    hc_resp = client.post(
        "/api/chat",
        json={
            "message": "Kiểm tra lịch khám APT-2001 và chính sách đổi lịch hoặc hủy lịch khám.",
            "industry": "healthcare",
        },
    )
    assert hc_resp.status_code == 200
    hc = hc_resp.json()
    assert "APT-2001" in hc["reply"]
    assert "lịch khám" in hc["reply"].lower()
    assert "$35" in hc["reply"]
    assert any(c["filename"] == "clinic_appointment_policy.md" for c in hc["citations"])

    # B2B SaaS: Vietnamese invoice + SLA/grace period policy
    saas_resp = client.post(
        "/api/chat",
        json={
            "message": "Tra cứu hóa đơn INV-3001 và giải thích thời gian ân hạn thanh toán quá hạn.",
            "industry": "b2b_saas",
        },
    )
    assert saas_resp.status_code == 200
    saas = saas_resp.json()
    assert "INV-3001" in saas["reply"]
    assert "hóa đơn" in saas["reply"].lower()
    assert "15" in saas["reply"]
    assert any(c["filename"] == "saas_sla_billing_policy.md" for c in saas["citations"])

    # Vietnamese out-of-scope question refuses safely in Vietnamese
    oos_vi = client.post(
        "/api/rag/query",
        json={
            "query": "Công thức nấu phở bò truyền thống Hà Nội gồm những gia vị gì?",
            "industry": "ecommerce",
        },
    )
    assert oos_vi.status_code == 200
    oos_body = oos_vi.json()
    assert oos_body["insufficient_evidence"] is True
    assert oos_body["citations"] == []
    assert "chưa có đủ bằng chứng" in oos_body["answer"].lower()


def test_vietnamese_handoff_creates_vietnamese_confirmation_and_draft(client):
    resp = client.post(
        "/api/chat",
        json={
            "message": "Đơn hàng ORD-1001 của tôi bị hư hỏng khi nhận, vui lòng kết nối tôi với nhân viên hỗ trợ.",
            "industry": "ecommerce",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["handoff"] is not None
    assert "chuyên viên hỗ trợ" in body["reply"].lower()
    assert "Chào bạn" in body["handoff"]["ai_draft_reply"]


def test_cloud_llm_system_prompt_enforces_language_matching(tmp_path: Path):
    captured_prompts: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        if request.url.host == "api.groq.com":
            captured_prompts.append(body["messages"][0]["content"])
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "message": {
                                "role": "assistant",
                                "content": "Bạn có thể đổi trả trong 30 ngày [return_refund_policy.md #0].",
                            }
                        }
                    ]
                },
            )
        raise AssertionError(f"Unexpected host: {request.url}")

    cfg = Settings(
        _env_file=None,
        DEMO_MODE=True,
        AUTH_SIGNING_SECRET=DEFAULT_DEMO_AUTH_SIGNING_SECRET,
        LLM_PROVIDER="groq",
        GROQ_API_KEY="gsk_test_key_lang_match",
        DATABASE_PATH=str(tmp_path / "groq_lang.db"),
    )
    app = create_app(
        settings=cfg,
        auto_seed=True,
        llm_http_transport=httpx.MockTransport(handler),
    )
    c = TestClient(app)
    token = c.post("/api/auth/session").json()["token"]
    resp = c.post(
        "/api/rag/query",
        headers={"Authorization": f"Bearer {token}"},
        json={"query": "Chính sách đổi trả hoàn tiền trong bao lâu?", "industry": "ecommerce"},
    )
    assert resp.status_code == 200
    assert len(captured_prompts) == 1
    assert "same language" in captured_prompts[0].lower()
    assert "vietnamese" in captured_prompts[0].lower()


# ---------------------------------------------------------------------------
# 2. Recent Sessions & CSAT Feedback (`GET /api/sessions`, `POST /api/sessions/{id}/feedback`)
# ---------------------------------------------------------------------------


def test_sessions_list_detail_and_csat_feedback_with_owner_isolation(make_client):
    anon = make_client(authenticate=False)
    auth_a = anon.post("/api/auth/session").json()
    auth_b = anon.post("/api/auth/session").json()
    headers_a = {"Authorization": f"Bearer {auth_a['token']}"}
    headers_b_spoofed = {
        "Authorization": f"Bearer {auth_b['token']}",
        "X-Client-Id": auth_a["principal_id"],
    }

    # Unauthenticated feedback must return 401
    assert (
        anon.post(
            "/api/sessions/sess_any/feedback",
            json={"rating": "up"},
        ).status_code
        == 401
    )

    # Principal A creates two sessions
    chat_a1 = anon.post(
        "/api/chat",
        headers=headers_a,
        json={"message": "Kiểm tra đơn hàng ORD-1001"},
    ).json()
    sess_a1 = chat_a1["session_id"]

    chat_a2 = anon.post(
        "/api/chat",
        headers=headers_a,
        json={"message": "Chính sách đổi trả hoàn tiền trong 30 ngày?"},
    ).json()
    sess_a2 = chat_a2["session_id"]

    # Principal B creates one session
    chat_b1 = anon.post(
        "/api/chat",
        headers=headers_b_spoofed,
        json={"message": "Check order ORD-1002"},
    ).json()
    sess_b1 = chat_b1["session_id"]

    # GET /api/sessions returns strictly each principal's own sessions
    list_a = anon.get("/api/sessions", headers=headers_a).json()["sessions"]
    list_b = anon.get("/api/sessions", headers=headers_b_spoofed).json()["sessions"]
    assert {s["session_id"] for s in list_a} == {sess_a1, sess_a2}
    assert {s["session_id"] for s in list_b} == {sess_b1}

    # Fetch assistant message ID from sess_a1
    detail_a1 = anon.get(f"/api/sessions/{sess_a1}", headers=headers_a).json()
    assistant_msg = next(m for m in detail_a1["messages"] if m["role"] == "assistant")

    # Principal A submits thumbs-up CSAT feedback with optional comment
    fb_resp = anon.post(
        f"/api/sessions/{sess_a1}/feedback",
        headers=headers_a,
        json={
            "rating": "up",
            "comment": "Trả lời nhanh và rõ ràng!",
            "message_id": assistant_msg["id"],
        },
    )
    assert fb_resp.status_code == 200
    fb_data = fb_resp.json()
    assert fb_data["session_id"] == sess_a1
    assert fb_data["rating"] == "up"
    assert fb_data["comment"] == "Trả lời nhanh và rõ ràng!"
    assert fb_data["message_id"] == assistant_msg["id"]

    # Updating rating on same message_id replaces cleanly without duplicate rows
    fb_update = anon.post(
        f"/api/sessions/{sess_a1}/feedback",
        headers=headers_a,
        json={
            "rating": "down",
            "comment": "Cần chi tiết hơn",
            "message_id": assistant_msg["id"],
        },
    )
    assert fb_update.status_code == 200
    assert fb_update.json()["rating"] == "down"

    # GET /api/sessions/{id} reflects persisted feedback & latest_feedback summary
    reloaded = anon.get(f"/api/sessions/{sess_a1}", headers=headers_a).json()
    assert len(reloaded["feedback"]) == 1
    assert reloaded["feedback"][0]["rating"] == "down"
    assert reloaded["session"]["latest_feedback"] == "down"

    # Invalid rating value rejected with 422
    bad_rating = anon.post(
        f"/api/sessions/{sess_a1}/feedback",
        headers=headers_a,
        json={"rating": "neutral"},
    )
    assert bad_rating.status_code == 422

    # Nonexistent session returns 404
    not_found = anon.post(
        "/api/sessions/sess_does_not_exist/feedback",
        headers=headers_a,
        json={"rating": "up"},
    )
    assert not_found.status_code == 404

    # Cross-principal isolation: Principal B cannot read or submit feedback to Principal A's session -> 403
    assert (
        anon.get(f"/api/sessions/{sess_a1}", headers=headers_b_spoofed).status_code
        == 403
    )
    assert (
        anon.post(
            f"/api/sessions/{sess_a1}/feedback",
            headers=headers_b_spoofed,
            json={"rating": "up", "comment": "Spoofed rating"},
        ).status_code
        == 403
    )

    # Confirm Principal A's feedback was untouched by Principal B
    reloaded_after = anon.get(f"/api/sessions/{sess_a1}", headers=headers_a).json()
    assert len(reloaded_after["feedback"]) == 1
    assert reloaded_after["feedback"][0]["rating"] == "down"


# ---------------------------------------------------------------------------
# 3. Document Chunk Viewer & Safe Delete (`GET /api/documents/{id}/chunks`, `DELETE /api/documents/{id}`)
# ---------------------------------------------------------------------------


def test_document_chunks_and_delete_enforce_seed_protection_and_owner_isolation(
    make_client,
):
    anon = make_client(authenticate=False)
    auth_a = anon.post("/api/auth/session").json()
    auth_b = anon.post("/api/auth/session").json()
    headers_a = {"Authorization": f"Bearer {auth_a['token']}"}
    headers_b_spoofed = {
        "Authorization": f"Bearer {auth_b['token']}",
        "X-Client-Id": auth_a["principal_id"],
    }

    # Unauthenticated calls rejected with 401
    assert anon.get("/api/documents/doc_any/chunks").status_code == 401
    assert anon.delete("/api/documents/doc_any").status_code == 401

    # Seed document: readable chunks for any authenticated caller, but DELETE is forbidden (403)
    seed_docs = anon.get("/api/documents", headers=headers_a).json()["documents"]
    seed_doc = next(d for d in seed_docs if d["is_custom"] is False)

    seed_chunks_a = anon.get(
        f"/api/documents/{seed_doc['id']}/chunks", headers=headers_a
    )
    assert seed_chunks_a.status_code == 200
    sc_body = seed_chunks_a.json()
    assert sc_body["document"]["id"] == seed_doc["id"]
    assert sc_body["total_chunks"] == len(sc_body["chunks"])
    assert sc_body["total_chunks"] >= 1
    assert sc_body["chunks"][0]["chunk_index"] == 0
    assert sc_body["chunks"][0]["content"]

    # Principal B can also read public seed document chunks
    assert (
        anon.get(
            f"/api/documents/{seed_doc['id']}/chunks", headers=headers_b_spoofed
        ).status_code
        == 200
    )

    # Nobody may delete a seed document -> 403
    del_seed = anon.delete(f"/api/documents/{seed_doc['id']}", headers=headers_a)
    assert del_seed.status_code == 403
    assert "read-only" in del_seed.json()["detail"].lower()

    # Principal A uploads a private custom document
    upload_a = anon.post(
        "/api/documents/upload",
        params={"industry": "ecommerce"},
        headers=headers_a,
        files={
            "file": (
                "chinh_sach_noi_bo.md",
                (
                    "# Chính sách nội bộ VIP\n\n"
                    "Khách hàng VIP Kim Cương được miễn phí giao hàng hỏa tốc toàn quốc và hỗ trợ riêng 24/7."
                ).encode("utf-8"),
                "text/markdown",
            )
        },
    )
    assert upload_a.status_code == 200
    custom_doc_id = upload_a.json()["document"]["id"]

    # Principal A can inspect chunks of their own uploaded document
    chunks_a = anon.get(
        f"/api/documents/{custom_doc_id}/chunks", headers=headers_a
    )
    assert chunks_a.status_code == 200
    assert chunks_a.json()["document"]["filename"] == "chinh_sach_noi_bo.md"
    assert any("VIP Kim Cương" in ch["content"] for ch in chunks_a.json()["chunks"])

    # Principal B CANNOT inspect chunks OR delete Principal A's uploaded document -> 403
    assert (
        anon.get(
            f"/api/documents/{custom_doc_id}/chunks", headers=headers_b_spoofed
        ).status_code
        == 403
    )
    assert (
        anon.delete(
            f"/api/documents/{custom_doc_id}", headers=headers_b_spoofed
        ).status_code
        == 403
    )

    # Nonexistent doc returns 404
    assert (
        anon.get("/api/documents/doc_missing/chunks", headers=headers_a).status_code
        == 404
    )
    assert (
        anon.delete("/api/documents/doc_missing", headers=headers_a).status_code == 404
    )

    # Principal A CAN delete their own uploaded document
    del_a = anon.delete(f"/api/documents/{custom_doc_id}", headers=headers_a)
    assert del_a.status_code == 200
    del_body = del_a.json()
    assert del_body["deleted"] is True
    assert del_body["doc_id"] == custom_doc_id
    assert del_body["deleted_chunks"] >= 1

    # Deleted document and its chunks are completely gone
    assert (
        anon.get(f"/api/documents/{custom_doc_id}/chunks", headers=headers_a).status_code
        == 404
    )
    docs_after = anon.get("/api/documents", headers=headers_a).json()["documents"]
    assert all(d["id"] != custom_doc_id for d in docs_after)


# ---------------------------------------------------------------------------
# 4. Handoff Webhook Export (`POST /api/handoffs/{ticket_id}/webhook`) — SSRF & Isolation
# ---------------------------------------------------------------------------


def test_handoff_webhook_sandbox_and_owner_isolation(tmp_path: Path):
    def fail_if_network_called(request: httpx.Request) -> httpx.Response:
        raise AssertionError(f"Sandbox mode must never make network calls: {request.url}")

    anon = _make_webhook_app_client(
        tmp_path,
        webhook_http_transport=httpx.MockTransport(fail_if_network_called),
        authenticate=False,
    )
    auth_a = anon.post("/api/auth/session").json()
    auth_b = anon.post("/api/auth/session").json()
    headers_a = {"Authorization": f"Bearer {auth_a['token']}"}
    headers_b_spoofed = {
        "Authorization": f"Bearer {auth_b['token']}",
        "X-Client-Id": auth_a["principal_id"],
    }

    # Unauthenticated call rejected with 401
    assert anon.post("/api/handoffs/HND-000000/webhook", json={}).status_code == 401

    # Principal A triggers a handoff ticket
    chat_a = anon.post(
        "/api/chat",
        headers=headers_a,
        json={"message": "My order ORD-1001 is damaged, connect me to a human agent."},
    ).json()
    ticket_id = chat_a["handoff"]["ticket_id"]

    # Default (no target_url) runs safe sandbox simulation without any HTTP calls
    sb_resp = anon.post(
        f"/api/handoffs/{ticket_id}/webhook",
        headers=headers_a,
        json={"target_type": "n8n"},
    )
    assert sb_resp.status_code == 200
    sb = sb_resp.json()
    assert sb["ticket_id"] == ticket_id
    assert sb["mode"] == "sandbox"
    assert sb["delivered"] is True
    assert sb["status_code"] == 200
    assert sb["target_url"] is None
    assert sb["payload"]["event"] == "support.handoff.exported"
    assert sb["payload"]["target_type"] == "n8n"
    assert sb["payload"]["ticket"]["ticket_id"] == ticket_id
    assert sb["payload"]["ticket"]["order_ref"] == "ORD-1001"

    # Principal B cannot dispatch webhook for Principal A's ticket -> 403
    assert (
        anon.post(
            f"/api/handoffs/{ticket_id}/webhook",
            headers=headers_b_spoofed,
            json={"target_type": "slack"},
        ).status_code
        == 403
    )

    # Nonexistent ticket returns 404
    assert (
        anon.post(
            "/api/handoffs/HND-NOTREAL/webhook",
            headers=headers_a,
            json={},
        ).status_code
        == 404
    )


@pytest.mark.parametrize(
    "blocked_url",
    [
        "http://hooks.example.com/webhook",  # non-HTTPS
        "ftp://hooks.example.com/webhook",  # non-HTTPS scheme
        "https://user:pass@hooks.example.com/webhook",  # embedded credentials
        "https://localhost/webhook",  # localhost
        "https://sub.localhost/webhook",  # .localhost suffix
        "https://service.internal/hook",  # .internal suffix
        "https://printer.local/hook",  # .local suffix
        "https://metadata.google.internal/computeMetadata/v1/",  # GCP metadata
        "https://127.0.0.1/hook",  # loopback IPv4
        "https://[::1]/hook",  # loopback IPv6
        "https://10.0.0.12/hook",  # RFC1918 10/8
        "https://172.16.5.10/hook",  # RFC1918 172.16/12
        "https://192.168.1.100/hook",  # RFC1918 192.168/16
        "https://169.254.169.254/latest/meta-data/",  # AWS/Cloud metadata IP
        "https://100.64.1.5/hook",  # CGNAT
        "https://[::ffff:127.0.0.1]/hook",  # IPv4-mapped loopback
        "https://[::ffff:169.254.169.254]/hook",  # IPv4-mapped metadata
        "https://0.0.0.0/hook",  # unspecified
    ],
)
def test_handoff_webhook_blocks_ssrf_and_non_https_urls(tmp_path: Path, blocked_url: str):
    def fail_if_network_called(request: httpx.Request) -> httpx.Response:
        raise AssertionError(f"SSRF blocked URL must never be contacted: {request.url}")

    client = _make_webhook_app_client(
        tmp_path,
        webhook_http_transport=httpx.MockTransport(fail_if_network_called),
        webhook_dns_resolver=lambda _host, _port: ["93.184.216.34"],
    )
    ticket_id = client.post(
        "/api/chat",
        json={"message": "Please connect me to a human specialist for ORD-1001."},
    ).json()["handoff"]["ticket_id"]

    resp = client.post(
        f"/api/handoffs/{ticket_id}/webhook",
        json={"target_url": blocked_url, "target_type": "custom"},
    )
    assert resp.status_code == 400


def test_handoff_webhook_blocks_dns_rebinding_to_private_ip_and_redirects_and_sanitizes_errors(
    tmp_path: Path,
):
    # 1. Hostname that DNS-resolves to a private/metadata IP must be blocked with 400 before HTTP call
    def fail_if_called(request: httpx.Request) -> httpx.Response:
        raise AssertionError(f"Must not send HTTP request to rebinding host: {request.url}")

    rebind_client = _make_webhook_app_client(
        tmp_path / "rebind",
        webhook_http_transport=httpx.MockTransport(fail_if_called),
        webhook_dns_resolver=lambda _host, _port: ["93.184.216.34", "169.254.169.254"],
    )
    ticket_id = rebind_client.post(
        "/api/chat",
        json={"message": "Connect me to a human agent for ORD-1001."},
    ).json()["handoff"]["ticket_id"]

    rebind_resp = rebind_client.post(
        f"/api/handoffs/{ticket_id}/webhook",
        json={"target_url": "https://sneaky-rebind.example.com/hook"},
    )
    assert rebind_resp.status_code == 400
    assert "disallowed" in rebind_resp.json()["detail"].lower()

    # 2. Live HTTPS delivery to public IP succeeds, 302 redirect is blocked, timeout is sanitized
    received_payloads: list[dict] = []

    def mock_public_transport(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/ok":
            received_payloads.append(json.loads(request.content.decode("utf-8")))
            return httpx.Response(202, text="accepted", request=request)
        if request.url.path == "/redirect":
            return httpx.Response(
                302,
                headers={"Location": "http://169.254.169.254/latest/meta-data/"},
                request=request,
            )
        if request.url.path == "/timeout":
            raise httpx.ReadTimeout(
                "Internal socket timeout on corp-proxy.internal:8443 token=SECRET_HOOK_TOKEN",
                request=request,
            )
        raise AssertionError(f"Unexpected path: {request.url}")

    live_client = _make_webhook_app_client(
        tmp_path / "live",
        webhook_http_transport=httpx.MockTransport(mock_public_transport),
        webhook_dns_resolver=lambda _host, _port: ["93.184.216.34"],
    )
    live_ticket_id = live_client.post(
        "/api/chat",
        json={"message": "Connect me to a human agent for ORD-1002."},
    ).json()["handoff"]["ticket_id"]

    # Public HTTPS succeeds
    ok_resp = live_client.post(
        f"/api/handoffs/{live_ticket_id}/webhook",
        json={"target_url": "https://hooks.example.com/ok", "target_type": "crm"},
    )
    assert ok_resp.status_code == 200
    ok_body = ok_resp.json()
    assert ok_body["mode"] == "live"
    assert ok_body["delivered"] is True
    assert ok_body["status_code"] == 202
    assert len(received_payloads) == 1
    assert received_payloads[0]["ticket"]["ticket_id"] == live_ticket_id
    assert received_payloads[0]["target_type"] == "crm"

    # 302 redirect blocked with 400
    redir_resp = live_client.post(
        f"/api/handoffs/{live_ticket_id}/webhook",
        json={"target_url": "https://hooks.example.com/redirect"},
    )
    assert redir_resp.status_code == 400
    assert "redirect" in redir_resp.json()["detail"].lower()

    # Timeout returns sanitized 502 with zero leakage of internal proxy or secret token
    timeout_resp = live_client.post(
        f"/api/handoffs/{live_ticket_id}/webhook",
        json={"target_url": "https://hooks.example.com/timeout"},
    )
    assert timeout_resp.status_code == 502
    assert "timed out" in timeout_resp.json()["detail"].lower()
    assert "SECRET_HOOK_TOKEN" not in timeout_resp.text
    assert "corp-proxy.internal" not in timeout_resp.text


def test_handoff_webhook_pins_validated_ip_against_toctou_dns_rebinding(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """Simulate TOCTOU DNS rebinding (public IP on check -> metadata IP on connect).

    Exercises the real _PinnedIPHTTPTransport + _PinnedIPNetworkBackend stack
    (no MockTransport) and verifies:
    - DNS is resolved once during validation and never re-queried on POST.
    - TCP connects strictly to the validated public IP (never 169.254.169.254 or env proxy).
    - TLS SNI + certificate verification target the original hostname.
    - HTTP Host header carries the original hostname.
    """
    dns_calls: list[tuple[str, int]] = []

    def rebinding_getaddrinfo(host, port, *args, **kwargs):
        dns_calls.append((str(host), int(port)))
        if len(dns_calls) == 1:
            # First lookup (validation): public IP
            return [
                (
                    socket.AF_INET,
                    socket.SOCK_STREAM,
                    socket.IPPROTO_TCP,
                    "",
                    ("93.184.216.34", int(port)),
                )
            ]
        # Subsequent lookup (if transport naively re-resolved DNS): cloud metadata IP!
        return [
            (
                socket.AF_INET,
                socket.SOCK_STREAM,
                socket.IPPROTO_TCP,
                "",
                ("169.254.169.254", int(port)),
            )
        ]

    # Set malicious proxy env vars to confirm trust_env=False ignores them
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:9999")
    monkeypatch.setenv("ALL_PROXY", "http://127.0.0.1:9999")
    monkeypatch.setattr(webhook_service.socket, "getaddrinfo", rebinding_getaddrinfo)

    connect_calls: list[tuple[int, tuple]] = []
    tls_handshakes: list[tuple[str | None, bool, ssl.VerifyMode]] = []
    captured_raw_request: list[bytes] = []

    class _InterceptedSocket:
        """Minimal socket wrapper backed by a local socketpair to observe connect() & wire bytes."""

        def __init__(self, family: int) -> None:
            self.family = family
            self._timeout: float | None = None
            self._client_sock: socket.socket | None = None
            self._server_thread: threading.Thread | None = None

        def settimeout(self, value: float | None) -> None:
            self._timeout = value
            if self._client_sock is not None:
                self._client_sock.settimeout(value)

        def setsockopt(self, *args, **kwargs) -> None:
            if self._client_sock is not None:
                self._client_sock.setsockopt(*args, **kwargs)

        def bind(self, address) -> None:
            pass

        def connect(self, address) -> None:
            connect_calls.append((self.family, address))
            # Fail loudly if anything ever attempts to touch private/metadata/proxy IPs
            assert address[0] == "93.184.216.34", f"Unexpected TCP target: {address}"
            client_sock, server_sock = socket.socketpair()
            if self._timeout is not None:
                client_sock.settimeout(self._timeout)
            self._client_sock = client_sock

            def _serve_once() -> None:
                try:
                    server_sock.settimeout(2.0)
                    chunks: list[bytes] = []
                    header_end = -1
                    content_length = 0
                    while True:
                        data = server_sock.recv(4096)
                        if not data:
                            break
                        chunks.append(data)
                        buf = b"".join(chunks)
                        if header_end == -1 and b"\r\n\r\n" in buf:
                            header_end = buf.index(b"\r\n\r\n") + 4
                            headers_text = buf[:header_end].decode("latin1")
                            for line in headers_text.split("\r\n"):
                                if line.lower().startswith("content-length:"):
                                    content_length = int(line.split(":", 1)[1].strip())
                        if header_end != -1 and len(buf) >= header_end + content_length:
                            captured_raw_request.append(buf)
                            break
                    server_sock.sendall(
                        b"HTTP/1.1 202 Accepted\r\n"
                        b"Content-Type: text/plain\r\n"
                        b"Content-Length: 2\r\n"
                        b"Connection: close\r\n\r\n"
                        b"ok"
                    )
                finally:
                    server_sock.close()

            self._server_thread = threading.Thread(target=_serve_once, daemon=True)
            self._server_thread.start()

        def send(self, data: bytes) -> int:
            assert self._client_sock is not None
            return self._client_sock.send(data)

        def recv(self, bufsize: int) -> bytes:
            assert self._client_sock is not None
            return self._client_sock.recv(bufsize)

        def close(self) -> None:
            if self._client_sock is not None:
                self._client_sock.close()
            if self._server_thread is not None:
                self._server_thread.join(timeout=2.0)

        def getsockname(self):
            return ("127.0.0.1", 54321)

        def getpeername(self):
            return ("93.184.216.34", 443)

    def spy_wrap_socket(
        self: ssl.SSLContext, sock, server_hostname=None, **kwargs
    ):
        tls_handshakes.append((server_hostname, self.check_hostname, self.verify_mode))
        return sock

    monkeypatch.setattr(webhook_service, "_create_tcp_socket", _InterceptedSocket)
    monkeypatch.setattr(ssl.SSLContext, "wrap_socket", spy_wrap_socket)

    client = _make_webhook_app_client(tmp_path / "toctou_rebind")
    ticket_id = client.post(
        "/api/chat",
        json={"message": "Connect me to a human agent for ORD-1001."},
    ).json()["handoff"]["ticket_id"]

    resp = client.post(
        f"/api/handoffs/{ticket_id}/webhook",
        json={
            "target_url": "https://rebind.example.com/hook?source=n8n",
            "target_type": "n8n",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["mode"] == "live"
    assert body["delivered"] is True
    assert body["status_code"] == 202
    assert body["target_url"] == "https://rebind.example.com/hook?source=n8n"

    # DNS resolved strictly ONCE (during validation); flipped metadata IP never touched
    assert dns_calls == [("rebind.example.com", 443)]
    assert connect_calls == [(socket.AF_INET, ("93.184.216.34", 443))]
    # TLS SNI & certificate hostname check targeted the original domain
    assert tls_handshakes == [("rebind.example.com", True, ssl.CERT_REQUIRED)]

    assert len(captured_raw_request) == 1
    raw_text = captured_raw_request[0].decode("utf-8")
    assert raw_text.startswith("POST /hook?source=n8n HTTP/1.1\r\n")
    assert "\r\nhost: rebind.example.com\r\n" in raw_text.lower()
    assert ticket_id in raw_text


def test_handoff_webhook_request_pins_ip_host_header_and_sni_for_ipv4_ipv6_and_custom_port(
    tmp_path: Path,
):
    captured_requests: list[httpx.Request] = []

    def spy_transport(request: httpx.Request) -> httpx.Response:
        captured_requests.append(request)
        return httpx.Response(200, text="ok", request=request)

    # 1. IPv4 + custom port
    v4_client = _make_webhook_app_client(
        tmp_path / "pin_v4",
        webhook_http_transport=httpx.MockTransport(spy_transport),
        webhook_dns_resolver=lambda _host, _port: ["93.184.216.34"],
    )
    v4_ticket = v4_client.post(
        "/api/chat",
        json={"message": "Connect me to a human agent for ORD-1001."},
    ).json()["handoff"]["ticket_id"]

    v4_resp = v4_client.post(
        f"/api/handoffs/{v4_ticket}/webhook",
        json={"target_url": "https://hooks.example.com:8443/custom?k=v"},
    )
    assert v4_resp.status_code == 200
    assert v4_resp.json()["target_url"] == "https://hooks.example.com:8443/custom?k=v"
    req_v4 = captured_requests[-1]
    assert req_v4.url.host == "93.184.216.34"
    assert req_v4.url.port == 8443
    assert req_v4.url.path == "/custom"
    assert req_v4.url.query == b"k=v"
    assert req_v4.headers["host"] == "hooks.example.com:8443"
    assert req_v4.extensions["sni_hostname"] == "hooks.example.com"

    # Port 0 is rejected as invalid
    port0_resp = v4_client.post(
        f"/api/handoffs/{v4_ticket}/webhook",
        json={"target_url": "https://hooks.example.com:0/custom"},
    )
    assert port0_resp.status_code == 400

    # 2. IPv6 public IP pinning
    v6_client = _make_webhook_app_client(
        tmp_path / "pin_v6",
        webhook_http_transport=httpx.MockTransport(spy_transport),
        webhook_dns_resolver=lambda _host, _port: ["2606:2800:220:1:248:1893:25c8:1946"],
    )
    v6_ticket = v6_client.post(
        "/api/chat",
        json={"message": "Connect me to a human agent for ORD-1002."},
    ).json()["handoff"]["ticket_id"]

    v6_resp = v6_client.post(
        f"/api/handoffs/{v6_ticket}/webhook",
        json={"target_url": "https://v6.example.com/ipv6"},
    )
    assert v6_resp.status_code == 200
    req_v6 = captured_requests[-1]
    assert req_v6.url.host == "2606:2800:220:1:248:1893:25c8:1946"
    assert req_v6.headers["host"] == "v6.example.com"
    assert req_v6.extensions["sni_hostname"] == "v6.example.com"


def test_pinned_ip_network_backend_blocks_unpinned_or_private_targets_and_supports_validated_fallback(
    monkeypatch: pytest.MonkeyPatch,
):
    # Constructing backend with a private/metadata IP is immediately rejected
    with pytest.raises(webhook_service.WebhookValidationError):
        webhook_service._PinnedIPNetworkBackend(("169.254.169.254",), 443)

    backend = webhook_service._PinnedIPNetworkBackend(
        ("93.184.216.34", "93.184.216.35"), 443
    )

    def fail_if_socket_created(*args, **kwargs):
        raise AssertionError("Socket must not be created for unpinned targets")

    monkeypatch.setattr(webhook_service, "_create_tcp_socket", fail_if_socket_created)

    for bad_host, bad_port in [
        ("169.254.169.254", 443),
        ("127.0.0.1", 443),
        ("hooks.example.com", 443),
        ("93.184.216.34", 8443),
    ]:
        with pytest.raises(webhook_service.WebhookValidationError):
            backend.connect_tcp(bad_host, bad_port)

    with pytest.raises(webhook_service.WebhookValidationError):
        backend.connect_unix_socket("/var/run/docker.sock")

    # Fallback across pre-validated public IPs without ever calling socket.getaddrinfo
    def fail_if_dns_called(*args, **kwargs):
        raise AssertionError("DNS must never be queried during connect_tcp")

    monkeypatch.setattr(webhook_service.socket, "getaddrinfo", fail_if_dns_called)
    attempted_ips: list[str] = []

    class _FallbackFakeSocket:
        def __init__(self, family: int) -> None:
            self.closed = False

        def settimeout(self, value) -> None:
            pass

        def setsockopt(self, *args, **kwargs) -> None:
            pass

        def connect(self, address) -> None:
            attempted_ips.append(address[0])
            if address[0] == "93.184.216.34":
                raise OSError("first IP unreachable")

        def close(self) -> None:
            self.closed = True

    monkeypatch.setattr(webhook_service, "_create_tcp_socket", _FallbackFakeSocket)
    stream = backend.connect_tcp("93.184.216.34", 443, timeout=1.0)
    stream.close()
    assert attempted_ips == ["93.184.216.34", "93.184.216.35"]
