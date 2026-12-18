from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import DEFAULT_DEMO_AUTH_SIGNING_SECRET, Settings
from app.main import create_app
from app.schemas.documents import SearchChunkResult
from app.services.auth import AuthService
from app.services.llm import LLMProviderError, LLMService


def _sample_chunk() -> SearchChunkResult:
    return SearchChunkResult(
        doc_id="doc_return",
        filename="return_refund_policy.md",
        chunk_index=0,
        char_start=0,
        char_end=120,
        score=0.88,
        content="Customers can return unused items within 30 days of delivery for a full refund.",
        excerpt="Customers can return unused items within 30 days of delivery for a full refund.",
    )


def _parse_sse_events(raw_text: str) -> list[tuple[str, dict]]:
    events: list[tuple[str, dict]] = []
    normalized = raw_text.replace("\r\n", "\n")
    for block in normalized.split("\n\n"):
        block = block.strip()
        if not block:
            continue
        event_name = "message"
        data_lines: list[str] = []
        for line in block.split("\n"):
            if line.startswith("event:"):
                event_name = line[len("event:") :].strip()
            elif line.startswith("data:"):
                val = line[len("data:") :]
                data_lines.append(val[1:] if val.startswith(" ") else val)
        if data_lines:
            events.append((event_name, json.loads("\n".join(data_lines))))
    return events


def _make_authenticated_client(
    tmp_path: Path,
    *,
    settings_kwargs: dict,
    transport: httpx.MockTransport | None = None,
    auto_seed: bool = False,
) -> TestClient:
    cfg = Settings(
        _env_file=None,
        DEMO_MODE=True,
        AUTH_SIGNING_SECRET=DEFAULT_DEMO_AUTH_SIGNING_SECRET,
        DATABASE_PATH=str(tmp_path / "test_app.db"),
        **settings_kwargs,
    )
    app = create_app(
        settings=cfg,
        auto_seed=auto_seed,
        llm_http_transport=transport,
    )
    client = TestClient(app)
    auth_resp = client.post("/api/auth/session")
    assert auth_resp.status_code == 200
    token = auth_resp.json()["token"]
    client.headers.update({"Authorization": f"Bearer {token}"})
    return client


def _upload_return_policy(client: TestClient) -> None:
    resp = client.post(
        "/api/documents/upload",
        files={
            "file": (
                "return_policy.md",
                b"# Return Policy\nUnused items may be returned within 30 days of delivery for a full refund.",
                "text/markdown",
            )
        },
    )
    assert resp.status_code == 200


# ---------------------------------------------------------------------------
# 1. Auto-Fallback Configuration & Chain (Gemini -> Groq -> Mock)
# ---------------------------------------------------------------------------


def test_fallback_provider_resolution_rules(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("LLM_FALLBACK_PROVIDERS", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)

    # Gemini defaults to groq,mock -> skips groq when GROQ_API_KEY is empty
    cfg_no_groq_key = Settings(
        _env_file=None,
        LLM_PROVIDER="gemini",
        GEMINI_API_KEY="gem-key-1",
        GROQ_API_KEY="",
        DATABASE_PATH=str(tmp_path / "f1.db"),
    )
    assert cfg_no_groq_key.resolved_fallback_providers() == ["mock"]

    # Gemini with GROQ_API_KEY set -> resolves ["groq", "mock"]
    cfg_with_groq_key = Settings(
        _env_file=None,
        LLM_PROVIDER="gemini",
        GEMINI_API_KEY="gem-key-1",
        GROQ_API_KEY="groq-key-1",
        DATABASE_PATH=str(tmp_path / "f2.db"),
    )
    assert cfg_with_groq_key.resolved_fallback_providers() == ["groq", "mock"]

    # Explicitly disabling fallback via empty string -> []
    cfg_disabled = Settings(
        _env_file=None,
        LLM_PROVIDER="gemini",
        GEMINI_API_KEY="gem-key-1",
        GROQ_API_KEY="groq-key-1",
        LLM_FALLBACK_PROVIDERS="",
        DATABASE_PATH=str(tmp_path / "f3.db"),
    )
    assert cfg_disabled.resolved_fallback_providers() == []

    # Explicit groq-only fallback does NOT include mock
    cfg_groq_only = Settings(
        _env_file=None,
        LLM_PROVIDER="gemini",
        GEMINI_API_KEY="gem-key-1",
        GROQ_API_KEY="groq-key-1",
        LLM_FALLBACK_PROVIDERS="groq",
        DATABASE_PATH=str(tmp_path / "f4.db"),
    )
    assert cfg_groq_only.resolved_fallback_providers() == ["groq"]

    # Non-gemini providers default to no fallback (preserving existing 503 behavior)
    cfg_groq_primary = Settings(
        _env_file=None,
        LLM_PROVIDER="groq",
        GROQ_API_KEY="groq-key-1",
        DATABASE_PATH=str(tmp_path / "f5.db"),
    )
    assert cfg_groq_primary.resolved_fallback_providers() == []


def test_auto_fallback_gemini_429_to_groq_records_xray_and_sanitizes_secrets(
    tmp_path: Path,
):
    gemini_secret = "AIzaSy-SUPER-SECRET-GEMINI-KEY-12345"
    groq_secret = "gsk_SUPER_SECRET_GROQ_KEY_67890"
    seen_hosts: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_hosts.append(request.url.host)
        if request.url.host == "generativelanguage.googleapis.com":
            return httpx.Response(
                429,
                text=f"Quota exceeded for key={gemini_secret} on internal-gemini-edge.corp",
                request=request,
            )
        if request.url.host == "api.groq.com":
            body = json.loads(request.content.decode("utf-8"))
            assert body["model"] == "llama-3.1-8b-instant"
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "message": {
                                "role": "assistant",
                                "content": "Unused items can be returned within 30 days [return_policy.md #0].",
                            }
                        }
                    ]
                },
            )
        raise AssertionError(f"Unexpected host: {request.url}")

    client = _make_authenticated_client(
        tmp_path,
        settings_kwargs={
            "LLM_PROVIDER": "gemini",
            "GEMINI_API_KEY": gemini_secret,
            "GEMINI_EMBEDDING_MODEL": "local",
            "GROQ_API_KEY": groq_secret,
        },
        transport=httpx.MockTransport(handler),
    )
    _upload_return_policy(client)

    health = client.get("/health").json()
    assert health["llm_provider"] == "gemini"
    assert health["llm_fallback_providers"] == ["groq", "mock"]

    resp = client.post(
        "/api/chat",
        json={"message": "What is the return and refund policy?"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert seen_hosts == ["generativelanguage.googleapis.com", "api.groq.com"]
    assert "30 days" in body["reply"]
    assert body["provider_used"] == "groq"
    assert body["fallback_from"] == "gemini"
    assert body["fallback_reason"] and "LLM_RATE_LIMIT" in body["fallback_reason"]
    assert body["xray_trace"]["provider_configured"] == "gemini"
    assert body["xray_trace"]["provider_used"] == "groq"
    assert body["xray_trace"]["fallback_from"] == "gemini"
    assert body["xray_trace"]["fallback_triggered"] is True
    assert "[fallback: gemini -> groq]" in body["tool_calls"][0]["result_summary"]

    # Zero leakage of API keys or internal upstream details
    assert gemini_secret not in resp.text
    assert groq_secret not in resp.text
    assert "internal-gemini-edge.corp" not in resp.text

    # Reloading session preserves persisted X-Ray fallback telemetry
    detail = client.get(f"/api/sessions/{body['session_id']}").json()
    assistant_msg = [m for m in detail["messages"] if m["role"] == "assistant"][-1]
    assert assistant_msg["provider_used"] == "groq"
    assert assistant_msg["fallback_from"] == "gemini"
    assert assistant_msg["xray_trace"]["fallback_triggered"] is True


def test_auto_fallback_gemini_timeout_to_groq_error_to_mock(tmp_path: Path):
    gemini_secret = "AIzaSy-TIMEOUT-SECRET-111"
    groq_secret = "gsk_UPSTREAM_FAIL_SECRET_222"
    seen_hosts: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_hosts.append(request.url.host)
        if request.url.host == "generativelanguage.googleapis.com":
            raise httpx.ReadTimeout(
                f"Read timeout on gemini-edge.internal key={gemini_secret}",
                request=request,
            )
        if request.url.host == "api.groq.com":
            return httpx.Response(
                502,
                text=f"Groq gateway crash token={groq_secret}",
                request=request,
            )
        raise AssertionError(f"Unexpected request: {request.url}")

    client = _make_authenticated_client(
        tmp_path,
        settings_kwargs={
            "LLM_PROVIDER": "gemini",
            "GEMINI_API_KEY": gemini_secret,
            "GEMINI_EMBEDDING_MODEL": "local",
            "GROQ_API_KEY": groq_secret,
            "LLM_FALLBACK_PROVIDERS": "groq,mock",
        },
        transport=httpx.MockTransport(handler),
    )
    _upload_return_policy(client)

    resp = client.post(
        "/api/chat",
        json={"message": "What is the 30 day return and refund policy?"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert seen_hosts == ["generativelanguage.googleapis.com", "api.groq.com"]
    assert body["provider_used"] == "mock"
    assert body["fallback_from"] == "gemini"
    assert body["fallback_reason"] and "LLM_TIMEOUT" in body["fallback_reason"]
    assert body["xray_trace"]["provider_used"] == "mock"
    assert body["xray_trace"]["fallback_from"] == "gemini"
    assert body["xray_trace"]["fallback_triggered"] is True
    assert "30 days" in body["reply"]
    assert gemini_secret not in resp.text
    assert groq_secret not in resp.text
    assert "gemini-edge.internal" not in resp.text


def test_fallback_disabled_preserves_sanitized_503_on_gemini_errors(tmp_path: Path):
    gemini_secret = "AIzaSy-NO-FALLBACK-SECRET-999"

    def rate_limit_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            429,
            text=f"Rate limit exceeded on internal-gemini.local key={gemini_secret}",
            request=request,
        )

    settings = Settings(
        _env_file=None,
        LLM_PROVIDER="gemini",
        GEMINI_API_KEY=gemini_secret,
        GEMINI_EMBEDDING_MODEL="local",
        LLM_FALLBACK_PROVIDERS="",
        DATABASE_PATH=str(tmp_path / "no_fb_unit.db"),
    )
    svc = LLMService(settings, http_transport=httpx.MockTransport(rate_limit_handler))
    with pytest.raises(LLMProviderError) as exc_info:
        svc.generate_rag_answer("What is the return policy?", [_sample_chunk()])
    assert exc_info.value.error_code == "LLM_RATE_LIMIT"
    assert gemini_secret not in str(exc_info.value)
    assert "internal-gemini.local" not in str(exc_info.value)

    client = _make_authenticated_client(
        tmp_path / "http",
        settings_kwargs={
            "LLM_PROVIDER": "gemini",
            "GEMINI_API_KEY": gemini_secret,
            "GEMINI_EMBEDDING_MODEL": "local",
            "LLM_FALLBACK_PROVIDERS": "",
        },
        transport=httpx.MockTransport(rate_limit_handler),
    )
    _upload_return_policy(client)

    rag_resp = client.post(
        "/api/rag/query",
        json={"query": "What is the return and refund policy?"},
    )
    assert rag_resp.status_code == 503
    assert rag_resp.json()["error_code"] == "LLM_RATE_LIMIT"
    assert gemini_secret not in rag_resp.text
    assert "internal-gemini.local" not in rag_resp.text


def test_auto_fallback_gemini_missing_key_falls_back_to_groq_and_mock(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("LLM_FALLBACK_PROVIDERS", raising=False)

    # 1. Primary Gemini without key -> falls back directly to Groq without calling Gemini
    groq_secret = "gsk_FALLBACK_WHEN_GEMINI_KEY_EMPTY"
    seen_hosts: list[str] = []

    def groq_handler(request: httpx.Request) -> httpx.Response:
        seen_hosts.append(request.url.host)
        if request.url.host == "api.groq.com":
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "message": {
                                "role": "assistant",
                                "content": "Unused items may be returned within 30 days [return_policy.md #0].",
                            }
                        }
                    ]
                },
            )
        raise AssertionError(f"Unexpected host called: {request.url}")

    client_groq = _make_authenticated_client(
        tmp_path / "to_groq",
        settings_kwargs={
            "LLM_PROVIDER": "gemini",
            "GEMINI_API_KEY": "",
            "GEMINI_EMBEDDING_MODEL": "local",
            "GROQ_API_KEY": groq_secret,
        },
        transport=httpx.MockTransport(groq_handler),
    )
    _upload_return_policy(client_groq)

    resp_groq = client_groq.post(
        "/api/chat",
        json={"message": "What is the return and refund policy?"},
    )
    assert resp_groq.status_code == 200
    body_groq = resp_groq.json()
    assert seen_hosts == ["api.groq.com"]
    assert "30 days" in body_groq["reply"]
    assert body_groq["provider_used"] == "groq"
    assert body_groq["fallback_from"] == "gemini"
    assert (
        body_groq["fallback_reason"]
        and "LLM_NOT_CONFIGURED" in body_groq["fallback_reason"]
    )
    assert body_groq["xray_trace"]["provider_configured"] == "gemini"
    assert body_groq["xray_trace"]["provider_used"] == "groq"
    assert body_groq["xray_trace"]["fallback_from"] == "gemini"
    assert body_groq["xray_trace"]["fallback_triggered"] is True
    assert "GEMINI_API_KEY" not in resp_groq.text
    assert groq_secret not in resp_groq.text

    # 2. Primary Gemini without key AND no Groq key -> falls back cleanly to Mock
    def fail_if_any_http(request: httpx.Request) -> httpx.Response:
        raise AssertionError(f"Unexpected network call to {request.url}")

    client_mock = _make_authenticated_client(
        tmp_path / "to_mock",
        settings_kwargs={
            "LLM_PROVIDER": "gemini",
            "GEMINI_API_KEY": "   ",
            "GEMINI_EMBEDDING_MODEL": "local",
            "GROQ_API_KEY": "",
        },
        transport=httpx.MockTransport(fail_if_any_http),
    )
    _upload_return_policy(client_mock)

    resp_mock = client_mock.post(
        "/api/chat",
        json={"message": "What is the 30 day return and refund policy?"},
    )
    assert resp_mock.status_code == 200
    body_mock = resp_mock.json()
    assert "30 days" in body_mock["reply"]
    assert body_mock["provider_used"] == "mock"
    assert body_mock["fallback_from"] == "gemini"
    assert (
        body_mock["fallback_reason"]
        and "LLM_NOT_CONFIGURED" in body_mock["fallback_reason"]
    )
    assert body_mock["xray_trace"]["fallback_triggered"] is True
    assert "GEMINI_API_KEY" not in resp_mock.text


def test_missing_credentials_return_sanitized_503_when_fallback_disabled(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    def fail_if_called(request: httpx.Request) -> httpx.Response:
        raise AssertionError(f"Unexpected network call to {request.url}")

    # 1. Gemini missing key + fallback disabled -> 503 on /api/rag/query & SSE error on /api/chat/stream
    client_gemini = _make_authenticated_client(
        tmp_path / "gemini_no_fb",
        settings_kwargs={
            "LLM_PROVIDER": "gemini",
            "GEMINI_API_KEY": "",
            "GEMINI_EMBEDDING_MODEL": "local",
            "LLM_FALLBACK_PROVIDERS": "",
        },
        transport=httpx.MockTransport(fail_if_called),
    )
    _upload_return_policy(client_gemini)

    rag_resp = client_gemini.post(
        "/api/rag/query",
        json={"query": "What is the return and refund policy?"},
    )
    assert rag_resp.status_code == 503
    assert rag_resp.json()["error_code"] == "LLM_NOT_CONFIGURED"
    assert "GEMINI_API_KEY" not in rag_resp.text

    stream_resp = client_gemini.post(
        "/api/chat/stream",
        json={"message": "What is the return and refund policy?"},
    )
    assert stream_resp.status_code == 200
    stream_events = _parse_sse_events(stream_resp.text)
    assert len(stream_events) == 1
    assert stream_events[0][0] == "error"
    assert stream_events[0][1]["error_code"] == "LLM_NOT_CONFIGURED"
    assert "GEMINI_API_KEY" not in stream_resp.text

    # 2. Groq missing key (default fallback disabled) -> sanitized 503
    client_groq = _make_authenticated_client(
        tmp_path / "groq_no_key",
        settings_kwargs={
            "LLM_PROVIDER": "groq",
            "GROQ_API_KEY": "",
        },
        transport=httpx.MockTransport(fail_if_called),
    )
    _upload_return_policy(client_groq)

    groq_rag_resp = client_groq.post(
        "/api/rag/query",
        json={"query": "What is the return and refund policy?"},
    )
    assert groq_rag_resp.status_code == 503
    assert groq_rag_resp.json()["error_code"] == "LLM_NOT_CONFIGURED"
    assert "GROQ_API_KEY" not in groq_rag_resp.text

    # 3. OpenAI missing key (embed & generate) -> sanitized LLMProviderError & 503 on upload
    openai_settings = Settings(
        _env_file=None,
        LLM_PROVIDER="openai",
        OPENAI_API_KEY="",
        DATABASE_PATH=str(tmp_path / "openai_unit.db"),
    )
    openai_svc = LLMService(
        openai_settings, http_transport=httpx.MockTransport(fail_if_called)
    )
    with pytest.raises(LLMProviderError) as openai_embed_exc:
        openai_svc.embed_text("return policy")
    assert openai_embed_exc.value.error_code == "LLM_NOT_CONFIGURED"
    assert "OPENAI_API_KEY" not in str(openai_embed_exc.value)

    with pytest.raises(LLMProviderError) as openai_chat_exc:
        openai_svc.generate_rag_answer("What is the return policy?", [_sample_chunk()])
    assert openai_chat_exc.value.error_code == "LLM_NOT_CONFIGURED"
    assert "OPENAI_API_KEY" not in str(openai_chat_exc.value)

    client_openai = _make_authenticated_client(
        tmp_path / "openai_upload",
        settings_kwargs={
            "LLM_PROVIDER": "openai",
            "OPENAI_API_KEY": "",
        },
        transport=httpx.MockTransport(fail_if_called),
    )
    upload_openai = client_openai.post(
        "/api/documents/upload",
        files={
            "file": (
                "return_policy.md",
                b"# Return Policy\nUnused items may be returned within 30 days.",
                "text/markdown",
            )
        },
    )
    assert upload_openai.status_code == 503
    assert upload_openai.json()["error_code"] == "LLM_NOT_CONFIGURED"
    assert "OPENAI_API_KEY" not in upload_openai.text

    # 4. Gemini remote embedding missing key -> sanitized 503 on upload
    client_gemini_remote = _make_authenticated_client(
        tmp_path / "gemini_remote_embed",
        settings_kwargs={
            "LLM_PROVIDER": "gemini",
            "GEMINI_API_KEY": "",
            "GEMINI_EMBEDDING_MODEL": "text-embedding-004",
        },
        transport=httpx.MockTransport(fail_if_called),
    )
    upload_gemini = client_gemini_remote.post(
        "/api/documents/upload",
        files={
            "file": (
                "return_policy.md",
                b"# Return Policy\nUnused items may be returned within 30 days.",
                "text/markdown",
            )
        },
    )
    assert upload_gemini.status_code == 503
    assert upload_gemini.json()["error_code"] == "LLM_NOT_CONFIGURED"
    assert "GEMINI_API_KEY" not in upload_gemini.text


# ---------------------------------------------------------------------------
# 2. SSE Streaming Endpoint (`POST /api/chat/stream`)
# ---------------------------------------------------------------------------


def test_chat_stream_auth_and_owner_isolation_enforced(make_client):
    anon = make_client(authenticate=False)
    auth_a = anon.post("/api/auth/session").json()
    auth_b = anon.post("/api/auth/session").json()

    # 1. Missing and invalid auth -> 401
    assert (
        anon.post("/api/chat/stream", json={"message": "hello"}).status_code == 401
    )
    assert (
        anon.post(
            "/api/chat/stream",
            headers={"Authorization": f"Token {auth_a['token']}"},
            json={"message": "hello"},
        ).status_code
        == 401
    )

    # Expired token -> 401
    auth_svc: AuthService = anon.app.state.container.auth
    expired_token, _, _ = auth_svc.create_token(
        now=datetime.now(timezone.utc) - timedelta(hours=2), ttl_seconds=60
    )
    assert (
        anon.post(
            "/api/chat/stream",
            headers={"Authorization": f"Bearer {expired_token}"},
            json={"message": "hello"},
        ).status_code
        == 401
    )

    # 2. Principal A creates a session via /api/chat/stream
    headers_a = {"Authorization": f"Bearer {auth_a['token']}"}
    resp_a = anon.post(
        "/api/chat/stream",
        headers=headers_a,
        json={"message": "Check order ORD-1002"},
    )
    assert resp_a.status_code == 200
    events_a = _parse_sse_events(resp_a.text)
    done_a = next(payload for name, payload in events_a if name == "done")
    sess_a = done_a["session_id"]

    # 3. Principal B tries to hijack Principal A's session (even with spoofed X-Client-Id) -> 403
    headers_b_spoofed = {
        "Authorization": f"Bearer {auth_b['token']}",
        "X-Client-Id": auth_a["principal_id"],
    }
    hijack = anon.post(
        "/api/chat/stream",
        headers=headers_b_spoofed,
        json={"session_id": sess_a, "message": "Hijack via stream"},
    )
    assert hijack.status_code == 403

    # Verify Principal A's session was NOT modified
    detail_a = anon.get(f"/api/sessions/{sess_a}", headers=headers_a).json()
    assert len(detail_a["messages"]) == 2
    assert all("Hijack" not in m["content"] for m in detail_a["messages"])


def test_chat_stream_rate_limit_enforced_with_429(tmp_path: Path):
    client = _make_authenticated_client(
        tmp_path,
        settings_kwargs={
            "LLM_PROVIDER": "mock",
            "CHAT_RATE_LIMIT_PER_MINUTE": 2,
        },
        auto_seed=True,
    )
    r1 = client.post("/api/chat", json={"message": "Check order ORD-1001"})
    assert r1.status_code == 200
    r2 = client.post("/api/chat/stream", json={"message": "Check order ORD-1002"})
    assert r2.status_code == 200
    r3 = client.post("/api/chat/stream", json={"message": "Check order ORD-1003"})
    assert r3.status_code == 429
    assert "rate limit" in r3.json()["detail"].lower()


def test_chat_stream_emits_delta_and_done_events_with_exact_reply_and_xray(client):
    resp = client.post(
        "/api/chat/stream",
        json={"message": "What is the 30-day return and refund policy?"},
    )
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/event-stream")

    events = _parse_sse_events(resp.text)
    delta_texts = [payload["text"] for name, payload in events if name == "delta"]
    done_events = [payload for name, payload in events if name == "done"]
    error_events = [payload for name, payload in events if name == "error"]

    assert len(error_events) == 0
    assert len(delta_texts) >= 2
    assert len(done_events) == 1

    done = done_events[0]
    assert "".join(delta_texts) == done["reply"]
    assert done["insufficient_evidence"] is False
    assert len(done["citations"]) >= 1
    assert len(done["tool_calls"]) == 1
    assert done["tool_calls"][0]["tool_name"] == "search_knowledge_base"
    assert done["provider_used"] == "mock"
    assert done["xray_trace"]["provider_used"] == "mock"
    assert done["xray_trace"]["fallback_triggered"] is False
    assert done["handoff"] is None
    assert done["handoff_ticket"] is None

    # Handoff via stream includes handoff_ticket in done payload
    handoff_resp = client.post(
        "/api/chat/stream",
        json={
            "session_id": done["session_id"],
            "message": "My package arrived damaged, please connect me to a human agent.",
        },
    )
    assert handoff_resp.status_code == 200
    handoff_events = _parse_sse_events(handoff_resp.text)
    handoff_deltas = [p["text"] for n, p in handoff_events if n == "delta"]
    handoff_done = next(p for n, p in handoff_events if n == "done")
    assert "".join(handoff_deltas) == handoff_done["reply"]
    assert handoff_done["handoff"] is not None
    assert handoff_done["handoff_ticket"] is not None
    assert handoff_done["handoff_ticket"]["ticket_id"] == handoff_done["handoff"]["ticket_id"]


def test_chat_stream_auto_fallback_gemini_to_groq(tmp_path: Path):
    gemini_secret = "AIzaSy-STREAM-FALLBACK-SECRET"
    groq_secret = "gsk_STREAM_GROQ_SECRET"

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "generativelanguage.googleapis.com":
            return httpx.Response(
                429,
                text=f"Quota exceeded key={gemini_secret}",
                request=request,
            )
        if request.url.host == "api.groq.com":
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "message": {
                                "role": "assistant",
                                "content": "You may return unused items within 30 days of delivery [return_policy.md #0].",
                            }
                        }
                    ]
                },
            )
        raise AssertionError(f"Unexpected host: {request.url}")

    client = _make_authenticated_client(
        tmp_path,
        settings_kwargs={
            "LLM_PROVIDER": "gemini",
            "GEMINI_API_KEY": gemini_secret,
            "GEMINI_EMBEDDING_MODEL": "local",
            "GROQ_API_KEY": groq_secret,
        },
        transport=httpx.MockTransport(handler),
    )
    _upload_return_policy(client)

    resp = client.post(
        "/api/chat/stream",
        json={"message": "What is the return and refund policy?"},
    )
    assert resp.status_code == 200
    events = _parse_sse_events(resp.text)
    deltas = [p["text"] for n, p in events if n == "delta"]
    done = next(p for n, p in events if n == "done")
    assert "".join(deltas) == done["reply"]
    assert "30 days" in done["reply"]
    assert done["provider_used"] == "groq"
    assert done["fallback_from"] == "gemini"
    assert done["xray_trace"]["fallback_triggered"] is True
    assert gemini_secret not in resp.text
    assert groq_secret not in resp.text


def test_chat_stream_emits_sanitized_error_event_when_fallback_disabled(tmp_path: Path):
    gemini_secret = "AIzaSy-SSE-ERROR-SECRET-XYZ"

    def timeout_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout(
            f"Upstream read timed out on secret-host.corp.local key={gemini_secret}",
            request=request,
        )

    client = _make_authenticated_client(
        tmp_path,
        settings_kwargs={
            "LLM_PROVIDER": "gemini",
            "GEMINI_API_KEY": gemini_secret,
            "GEMINI_EMBEDDING_MODEL": "local",
            "LLM_FALLBACK_PROVIDERS": "",
        },
        transport=httpx.MockTransport(timeout_handler),
    )
    _upload_return_policy(client)

    resp = client.post(
        "/api/chat/stream",
        json={"message": "What is the return and refund policy?"},
    )
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/event-stream")

    events = _parse_sse_events(resp.text)
    assert len(events) == 1
    event_name, payload = events[0]
    assert event_name == "error"
    assert payload["error_code"] == "LLM_TIMEOUT"
    assert "timed out" in payload["message"].lower()

    # Ensure zero leakage of secret keys, internal hostnames, or exception class names
    assert gemini_secret not in resp.text
    assert "secret-host.corp.local" not in resp.text
    assert "ReadTimeout" not in resp.text
    assert "Traceback" not in resp.text
